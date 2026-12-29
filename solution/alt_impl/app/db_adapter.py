"""Postgres adapter for the compose deployment, lazily importing pg8000 so
the offline verifier stays standard-library only. Locking queries follow
the same sku, coupon, account order as inventory_lock."""
import os


def connect():
    import pg8000.native
    return pg8000.native.Connection(
        user=os.environ.get("PGUSER", "checkout"),
        password=os.environ.get("PGPASSWORD", "checkout"),
        host=os.environ.get("PGHOST", "db"),
        database=os.environ.get("PGDATABASE", "checkout"))


LOCK_SQL = (
    "SELECT available_qty FROM skus WHERE sku_id = :sku_id FOR UPDATE",
    "SELECT used_by_order_id FROM coupons WHERE coupon_id = :coupon_id FOR UPDATE",
    "SELECT balance_cents FROM accounts WHERE account_id = :account_id FOR UPDATE",
)
