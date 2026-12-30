-- Lookup indexes for operator reporting and relay sweeps.
CREATE INDEX IF NOT EXISTS orders_account_idx ON orders (account_id);
CREATE INDEX IF NOT EXISTS orders_sku_idx ON orders (sku_id);
CREATE INDEX IF NOT EXISTS orders_status_idx ON orders (status);
CREATE INDEX IF NOT EXISTS sagas_state_idx ON sagas (state);
CREATE INDEX IF NOT EXISTS payments_order_idx ON payments (order_id);
CREATE INDEX IF NOT EXISTS outbox_unrelayed_idx
    ON outbox (seq) WHERE relayed = FALSE;
CREATE INDEX IF NOT EXISTS coupons_unused_idx
    ON coupons (coupon_id) WHERE used_by_order_id IS NULL;
