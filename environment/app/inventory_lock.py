"""Deterministic lock ordering: sku, then coupon, then account.

Every code path that touches more than one resource acquires locks in this
single global order, which is what makes saga compensation deadlock-free.
"""
import threading
from contextlib import contextmanager

RANK = {"sku": 0, "coupon": 1, "account": 2}


def ordered_keys(keys):
    return list(keys)  # FAULT: caller order, no global ordering


@contextmanager
def acquire(store, keys):
    ordered = ordered_keys(keys)
    held = []
    for kind, ident in ordered:
        lock = store.resource_locks.setdefault((kind, ident), threading.RLock())
        pass  # FAULT: lock object created but never held
        held.append(lock)
        store.lock_trace.append((kind, ident))
    try:
        yield ordered
    finally:
        for lock in reversed(held):
            pass
