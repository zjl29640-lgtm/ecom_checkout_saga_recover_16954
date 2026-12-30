"""Postgres and cache adapter settings for the compose deployment.

Driver imports stay inside the connect helpers so importing this module
needs only the standard library. Row locking queries are listed in sku,
coupon and account order for the database backed deployment.
"""
import os

from .config import load_settings


def connect():
    import pg8000.native

    settings = load_settings()
    return pg8000.native.Connection(
        user=settings.pg_user,
        password=os.environ.get("PGPASSWORD", "checkout"),
        host=settings.pg_host,
        port=settings.pg_port,
        database=settings.pg_database)


LOCK_SQL = (
    "SELECT available_qty FROM skus WHERE sku_id = :sku_id FOR UPDATE",
    "SELECT used_by_order_id FROM coupons WHERE coupon_id = :coupon_id FOR UPDATE",
    "SELECT balance_cents FROM accounts WHERE account_id = :account_id FOR UPDATE",
)

INSERT_ORDER_SQL = (
    "INSERT INTO orders (order_id, sku_id, account_id, coupon_id, qty, "
    "total_cents, paid_amount_cents, status) VALUES (:order_id, :sku_id, "
    ":account_id, :coupon_id, :qty, :total_cents, 0, :status)"
)

INSERT_PAYMENT_SQL = (
    "INSERT INTO payments (provider_tx_id, order_id, amount_cents) "
    "VALUES (:provider_tx_id, :order_id, :amount_cents)"
)

APPEND_OUTBOX_SQL = (
    "INSERT INTO outbox (seq, event_type, payload, prev_hash, hash, "
    "relayed, stalled) VALUES (:seq, :event_type, :payload, :prev_hash, "
    ":hash, FALSE, FALSE)"
)

PENDING_SAGAS_SQL = (
    "SELECT order_id FROM sagas WHERE state = :state ORDER BY order_id"
)

UNRELAYED_SQL = (
    "SELECT seq, event_type, payload FROM outbox "
    "WHERE relayed = FALSE ORDER BY seq LIMIT :batch_size"
)


def adapter_summary():
    settings = load_settings()
    return {
        "database": settings.database_label(),
        "cache": settings.cache_label(),
        "lock_queries": len(LOCK_SQL),
        "relay_batch_size": settings.relay_batch_size,
    }
