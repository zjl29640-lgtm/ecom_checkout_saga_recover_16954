"""Saga tracking and recovery sweep for interrupted checkouts.

Checkout writes a saga row beside each order. The sweep walks rows
left in the pending state, closes them out and records an outbox event
so downstream consumers can follow the outcome.
"""
from .inventory_lock import acquire


def saga_view(store, order_id):
    saga = store.sagas.get(order_id)
    return dict(saga) if saga is not None else None


def recover_stuck(store):
    from .transaction_engine import compensate_pending

    return compensate_pending(store)
