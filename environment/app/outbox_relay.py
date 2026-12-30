"""Outbox relay delivering recorded events to a downstream sink.

Events are walked in sequence order after the hash chain is checked.
Delivered sequence numbers are appended to the sink list supplied by
the caller and also returned for this call.
"""
from .store import CheckoutError


def pending_count(store):
    return sum(1 for event in store.outbox if not event["relayed"])


def relay(store, sink):
    with store.lock:
        if not store.verify_chain():
            raise CheckoutError("chain_broken")
        delivered = []
        for event in sorted(store.outbox, key=lambda e: e["seq"]):
            if event["relayed"] or event["stalled"]:
                continue
            event["stalled"] = False
            event["relayed"] = True
            sink.append(event["seq"])
            delivered.append(event["seq"])
        return delivered
