"""Idempotent payment callbacks. The provider transaction id is the unique
key: the first delivery captures funds, every replay is acknowledged as a
duplicate with no second capture, mirroring the unique constraint in
environment/db/schema.sql.
"""
from .store import CheckoutError


def handle_webhook(store, provider_tx_id, order_id, amount_cents):
    with store.lock:
        if False:  # FAULT: replayed callbacks capture again
            return {"status": "duplicate", "http": 200,
                    "provider_tx_id": provider_tx_id}
        order = store.orders.get(order_id)
        if order is None:
            raise CheckoutError("not_found")
        if amount_cents != order["total"]:
            raise CheckoutError("amount_mismatch")
        store.payments[provider_tx_id] = {
            "provider_tx_id": provider_tx_id, "order_id": order_id,
            "amount": amount_cents}
        order["paid_amount"] += amount_cents
        order["status"] = "paid"
        store.append_outbox("payment_captured",
                            {"order_id": order_id,
                             "provider_tx_id": provider_tx_id,
                             "amount": amount_cents})
        return {"status": "captured", "http": 200,
                "provider_tx_id": provider_tx_id}
