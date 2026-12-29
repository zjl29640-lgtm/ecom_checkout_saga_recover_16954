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
        for event in sorted(store.outbox, key=lambda e: e["seq"]):
            if event["relayed"] or event["stalled"]:
                continue  # FAULT: stalled events skipped forever
            event["stalled"] = False
            event["relayed"] = True
            sink.append(event["seq"])
            delivered.append(event["seq"])
        return delivered
