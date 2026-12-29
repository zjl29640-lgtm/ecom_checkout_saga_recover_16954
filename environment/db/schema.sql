-- Postgres 16 mirror of the store tables. The unique constraint on
-- provider_tx_id is the database-level half of webhook idempotency, and
-- SELECT ... FOR UPDATE in sku_id, coupon_id, account_id order is the
-- database-level half of the ordered-lock rule.
CREATE TABLE skus (
    sku_id TEXT PRIMARY KEY,
    available_qty INTEGER NOT NULL CHECK (available_qty >= 0),
    price_cents INTEGER NOT NULL
);
CREATE TABLE accounts (
    account_id TEXT PRIMARY KEY,
    balance_cents INTEGER NOT NULL CHECK (balance_cents >= 0)
);
CREATE TABLE coupons (
    coupon_id TEXT PRIMARY KEY,
    discount_cents INTEGER NOT NULL,
    used_by_order_id TEXT UNIQUE
);
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    sku_id TEXT NOT NULL REFERENCES skus(sku_id),
    account_id TEXT NOT NULL REFERENCES accounts(account_id),
    coupon_id TEXT REFERENCES coupons(coupon_id),
    qty INTEGER NOT NULL CHECK (qty > 0),
    total_cents INTEGER NOT NULL,
    paid_amount_cents INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL
);
CREATE TABLE sagas (
    order_id TEXT PRIMARY KEY REFERENCES orders(order_id),
    state TEXT NOT NULL CHECK (state IN ('pending', 'completed', 'compensated'))
);
CREATE TABLE payments (
    provider_tx_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    amount_cents INTEGER NOT NULL
);
CREATE TABLE outbox (
    seq BIGINT PRIMARY KEY,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL UNIQUE,
    relayed BOOLEAN NOT NULL DEFAULT FALSE,
    stalled BOOLEAN NOT NULL DEFAULT FALSE
);
