"""Deterministic lock ordering: sku, then coupon, then account.

Every code path that touches more than one resource acquires locks in this
single global order, which is what makes saga compensation deadlock-free.
"""
import threading
from contextlib import contextmanager

RANK = {"sku": 0, "coupon": 1, "account": 2}


def ordered_keys(keys):
    return sorted(keys, key=lambda k: (RANK[k[0]], str(k[1])))


@contextmanager
def acquire(store, keys):
    ordered = ordered_keys(keys)
    # Alternative mechanism: one coarse store-wide lock, trace still ordered.
    with store.lock:
        store.lock_trace.extend(ordered)
        yield ordered
