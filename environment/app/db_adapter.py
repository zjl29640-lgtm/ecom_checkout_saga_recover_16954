"""Postgres persistence for the checkout hub through pg8000.

When PGHOST is present in the environment the store snapshot is
written to a real PostgreSQL server with the pg8000 DB-API driver
inside one transaction. Offline unit runs without PGHOST skip the
write and keep working against the in-memory store only.
"""
import json
import os

from .config import load_settings

LOCK_SQL = (
    "SELECT available_qty FROM skus WHERE sku_id = %s FOR UPDATE",
    "SELECT used_by_order_id FROM coupons WHERE coupon_id = %s FOR UPDATE",
    "SELECT balance_cents FROM accounts WHERE account_id = %s FOR UPDATE",
)

TABLES = ("skus", "accounts", "coupons", "orders", "sagas",
          "payments", "outbox")


def db_configured(env=None):
    source = os.environ if env is None else env
    return bool(source.get("PGHOST"))


def connect(env=None):
    """Open a pg8000.dbapi connection from the environment settings."""
    import pg8000.dbapi

    settings = load_settings(env)
    return pg8000.dbapi.connect(
        host=settings.pg_host,
        port=settings.pg_port,
        database=settings.pg_database,
        user=settings.pg_user,
        password=settings.pg_password,
        timeout=10,
    )


def ping(env=None):
    if not db_configured(env):
        return False
    try:
        conn = connect(env)
    except Exception:
        return False
    try:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
            return bool(row and row[0] == 1)
        except Exception:
            return False
        finally:
            cursor.close()
    finally:
        conn.close()


def _upsert_rows(cursor, store):
    for sku_id in sorted(store.skus):
        available, initial, price = store.skus[sku_id]
        cursor.execute(
            "INSERT INTO skus (sku_id, available_qty, initial_qty,"
            " price_cents) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (sku_id) DO UPDATE SET"
            " available_qty = EXCLUDED.available_qty,"
            " initial_qty = EXCLUDED.initial_qty,"
            " price_cents = EXCLUDED.price_cents",
            (sku_id, available, initial, price))
    for account_id in sorted(store.accounts):
        balance, initial = store.accounts[account_id]
        cursor.execute(
            "INSERT INTO accounts (account_id, balance_cents,"
            " initial_balance_cents) VALUES (%s, %s, %s)"
            " ON CONFLICT (account_id) DO UPDATE SET"
            " balance_cents = EXCLUDED.balance_cents,"
            " initial_balance_cents = EXCLUDED.initial_balance_cents",
            (account_id, balance, initial))
    for coupon_id in sorted(store.coupons):
        discount, used_by = store.coupons[coupon_id]
        cursor.execute(
            "INSERT INTO coupons (coupon_id, discount_cents,"
            " used_by_order_id) VALUES (%s, %s, %s)"
            " ON CONFLICT (coupon_id) DO UPDATE SET"
            " discount_cents = EXCLUDED.discount_cents,"
            " used_by_order_id = EXCLUDED.used_by_order_id",
            (coupon_id, discount, used_by))
    for order_id in sorted(store.orders):
        order = store.orders[order_id]
        cursor.execute(
            "INSERT INTO orders (order_id, sku_id, account_id,"
            " coupon_id, qty, total_cents, paid_amount_cents, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (order_id) DO UPDATE SET"
            " paid_amount_cents = EXCLUDED.paid_amount_cents,"
            " status = EXCLUDED.status",
            (order_id, order["sku_id"], order["account_id"],
             order["coupon_id"], order["qty"], order["total"],
             order["paid_amount"], order["status"]))
    for order_id in sorted(store.sagas):
        saga = store.sagas[order_id]
        cursor.execute(
            "INSERT INTO sagas (order_id, state) VALUES (%s, %s)"
            " ON CONFLICT (order_id) DO UPDATE SET"
            " state = EXCLUDED.state",
            (order_id, saga["state"]))
    for provider_tx_id in sorted(store.payments):
        payment = store.payments[provider_tx_id]
        cursor.execute(
            "INSERT INTO payments (provider_tx_id, order_id,"
            " amount_cents) VALUES (%s, %s, %s)"
            " ON CONFLICT (provider_tx_id) DO NOTHING",
            (provider_tx_id, payment["order_id"], payment["amount"]))
    for event in store.outbox:
        cursor.execute(
            "INSERT INTO outbox (seq, event_type, payload, prev_hash,"
            " hash, relayed, stalled)"
            " VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s)"
            " ON CONFLICT (seq) DO UPDATE SET"
            " relayed = EXCLUDED.relayed, stalled = EXCLUDED.stalled",
            (event["seq"], event["type"],
             json.dumps(event["payload"], sort_keys=True),
             event["prev_hash"], event["hash"],
             bool(event["relayed"]), bool(event["stalled"])))


def sync_store(store, env=None):
    """Persist the whole store snapshot in one transaction.

    Returns False when no database is configured. Any driver error
    rolls the transaction back and propagates to the caller so the
    HTTP layer can surface it instead of pretending to persist.
    """
    if not db_configured(env):
        return False
    conn = connect(env)
    try:
        cursor = conn.cursor()
        try:
            _upsert_rows(cursor, store)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
        return True
    finally:
        conn.close()


def fetch_counts(env=None):
    conn = connect(env)
    try:
        cursor = conn.cursor()
        try:
            counts = {}
            for table in TABLES:
                cursor.execute("SELECT COUNT(*) FROM " + table)
                counts[table] = int(cursor.fetchone()[0])
            return counts
        finally:
            cursor.close()
    finally:
        conn.close()


def fetch_order(order_id, env=None):
    conn = connect(env)
    try:
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT order_id, sku_id, account_id, coupon_id, qty,"
                " total_cents, paid_amount_cents, status FROM orders"
                " WHERE order_id = %s", (order_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            keys = ("order_id", "sku_id", "account_id", "coupon_id",
                    "qty", "total_cents", "paid_amount_cents", "status")
            return dict(zip(keys, row))
        finally:
            cursor.close()
    finally:
        conn.close()


def adapter_summary(env=None):
    settings = load_settings(env)
    return {
        "database": settings.database_label(),
        "cache": settings.cache_label(),
        "configured": db_configured(env),
        "lock_queries": len(LOCK_SQL),
        "relay_batch_size": settings.relay_batch_size,
        "tables": list(TABLES),
    }

