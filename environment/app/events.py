"""Outbox event envelope helpers for downstream consumers.

Consumers receive sequence numbers from the relay and then read the
event bodies through these projections, grouped by type or by order.
"""
import hashlib
import json

EVENT_TYPES = (
    "historical_order",
    "order_created",
    "payment_captured",
    "saga_compensated",
)


def event_view(event):
    return {
        "seq": event["seq"],
        "type": event["type"],
        "payload": dict(event["payload"]),
        "relayed": event["relayed"],
        "stalled": event["stalled"],
        "hash_prefix": event["hash"][:12],
    }


def events_of_type(store, event_type):
    return [event_view(e) for e in store.outbox if e["type"] == event_type]


def events_for_order(store, order_id):
    return [event_view(e) for e in store.outbox
            if e["payload"].get("order_id") == order_id]


def type_counts(store):
    counts = {}
    for event in store.outbox:
        counts[event["type"]] = counts.get(event["type"], 0) + 1
    return dict(sorted(counts.items()))


def relay_backlog(store):
    pending = [e for e in store.outbox if not e["relayed"]]
    return {
        "pending": len(pending),
        "stalled": sum(1 for e in pending if e["stalled"]),
        "oldest_seq": pending[0]["seq"] if pending else None,
        "newest_seq": pending[-1]["seq"] if pending else None,
    }


def chain_digest(events):
    digest = hashlib.sha256()
    for event in events:
        digest.update(event["hash"].encode("ascii"))
    return digest.hexdigest()


def serialise_event(event):
    body = {
        "seq": event["seq"],
        "type": event["type"],
        "payload": event["payload"],
        "prev_hash": event["prev_hash"],
        "hash": event["hash"],
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def sequence_gaps(store):
    seen = [event["seq"] for event in store.outbox]
    expected = list(range(1, len(seen) + 1))
    return [seq for seq in expected if seq not in set(seen)]


def last_event(store):
    if not store.outbox:
        return None
    return event_view(store.outbox[-1])
