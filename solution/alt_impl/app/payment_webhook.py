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
    from .transaction_engine import capture_payment

    return capture_payment(store, provider_tx_id, order_id, amount_cents)
