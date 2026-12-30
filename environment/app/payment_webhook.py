"""Payment provider callback handling.

The provider transaction identifier is recorded on the payments table
alongside the order it settled, mirroring the unique constraint in
environment/db/schema.sql.
"""
from .store import CheckoutError


def capture_view(store, provider_tx_id):
    payment = store.payments.get(provider_tx_id)
    return dict(payment) if payment is not None else None


def handle_webhook(store, provider_tx_id, order_id, amount_cents):
    with store.lock:
        order = store.orders.get(order_id)
        if order is None:
            raise CheckoutError("not_found")
        if amount_cents != order["total"]:
            raise CheckoutError("amount_mismatch")
        existing = store.payments.get(provider_tx_id)
        if existing is not None and existing["order_id"] != order_id:
            return {"status": "duplicate", "http": 200,
                    "provider_tx_id": provider_tx_id}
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
