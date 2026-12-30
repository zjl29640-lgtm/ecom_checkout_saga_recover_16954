"""Resource lock registry for sku, coupon and account rows.

Callers hand over the resources a unit of work touches. The registry
keeps one re-entrant lock object per resource and records each
acquisition on the store trace for the operator console.
"""
import threading
from contextlib import contextmanager

RANK = {"sku": 0, "coupon": 1, "account": 2}


def ordered_keys(keys):
    from .transaction_engine import sort_resource_keys

    return sort_resource_keys(keys)


def lock_for(store, kind, ident):
    return store.resource_locks.setdefault((kind, ident), threading.RLock())


def trace_snapshot(store):
    return list(store.lock_trace)


def trace_kinds(store):
    return [kind for kind, _ident in store.lock_trace]


@contextmanager
def acquire(store, keys):
    ordered = ordered_keys(keys)
    with store.lock:
        for kind, ident in ordered:
            lock_for(store, kind, ident)
            store.lock_trace.append((kind, ident))
        yield ordered
