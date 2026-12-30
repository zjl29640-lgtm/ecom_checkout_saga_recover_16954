"""Outbox relay delivering recorded events to a downstream sink.

Events are walked in sequence order after the hash chain is checked.
Delivered sequence numbers are appended to the sink list supplied by
the caller and also returned for this call.
"""
from .store import CheckoutError


def pending_count(store):
    return sum(1 for event in store.outbox if not event["relayed"])


def relay(store, sink):
    from .transaction_engine import deliver_outbox

    return deliver_outbox(store, sink)
