"""Lossless outbox relay. Stalled events are recovered, not skipped: the
relay walks the hash chain in sequence order, verifies it, and delivers
every unrelayed event exactly once. A second relay delivers nothing.
"""
from .store import CheckoutError


def relay(store, sink):
    with store.lock:
        if not store.verify_chain():
            raise CheckoutError("chain_broken")
        delivered = []
        pending = [e for e in store.outbox if not e["relayed"]]
        pending.sort(key=lambda e: e["seq"])
        while pending:
            event = pending.pop(0)
            event["stalled"] = False
            event["relayed"] = True
            sink.append(event["seq"])
            delivered.append(event["seq"])
        return delivered
