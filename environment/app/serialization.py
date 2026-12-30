"""Snapshot export and import for store state.

Operators capture a snapshot before a sale event and diff it against
the state afterwards. The exported shape mirrors the store rows and
round-trips through plain JSON.
"""
import copy
import json


def export_store(store):
    return {
        "skus": {key: list(row) for key, row in sorted(store.skus.items())},
        "accounts": {key: list(row)
                     for key, row in sorted(store.accounts.items())},
        "coupons": {key: list(row)
                    for key, row in sorted(store.coupons.items())},
        "orders": copy.deepcopy(store.orders),
        "sagas": copy.deepcopy(store.sagas),
        "payments": copy.deepcopy(store.payments),
        "outbox": copy.deepcopy(store.outbox),
        "seq": store.seq,
    }


def import_store(store, snapshot):
    store.skus = {key: list(row) for key, row in snapshot["skus"].items()}
    store.accounts = {key: list(row)
                      for key, row in snapshot["accounts"].items()}
    store.coupons = {key: list(row)
                     for key, row in snapshot["coupons"].items()}
    store.orders = copy.deepcopy(snapshot["orders"])
    store.sagas = copy.deepcopy(snapshot["sagas"])
    store.payments = copy.deepcopy(snapshot["payments"])
    store.outbox = copy.deepcopy(snapshot["outbox"])
    store.seq = snapshot["seq"]
    return store


def snapshot_json(store):
    return json.dumps(export_store(store), sort_keys=True,
                      separators=(",", ":"))


def diff_snapshots(before, after):
    changes = {}
    for section in ("skus", "accounts", "coupons"):
        section_changes = {}
        keys = set(before[section]) | set(after[section])
        for key in sorted(keys):
            if before[section].get(key) != after[section].get(key):
                section_changes[key] = {
                    "before": before[section].get(key),
                    "after": after[section].get(key),
                }
        if section_changes:
            changes[section] = section_changes
    for section in ("orders", "sagas", "payments"):
        added = sorted(set(after[section]) - set(before[section]))
        removed = sorted(set(before[section]) - set(after[section]))
        if added or removed:
            changes[section] = {"added": added, "removed": removed}
    if len(before["outbox"]) != len(after["outbox"]):
        changes["outbox"] = {
            "before": len(before["outbox"]),
            "after": len(after["outbox"]),
        }
    return changes


def snapshot_counts(snapshot):
    return {
        "skus": len(snapshot["skus"]),
        "accounts": len(snapshot["accounts"]),
        "coupons": len(snapshot["coupons"]),
        "orders": len(snapshot["orders"]),
        "payments": len(snapshot["payments"]),
        "outbox": len(snapshot["outbox"]),
    }
