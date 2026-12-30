"""Health and readiness projections for the compose deployment.

The liveness view is intentionally shallow. Readiness also reports the
outbox backlog and saga states so an operator can see whether the hub
is caught up before opening the next sale window.
"""
from . import events as event_views
from . import reporting


def liveness(store):
    return {"ok": True, "snapshot": store.snapshot_hash()}


def readiness(store):
    backlog = event_views.relay_backlog(store)
    sagas = reporting.saga_breakdown(store)
    return {
        "ok": store.verify_chain(),
        "chain_ok": store.verify_chain(),
        "outbox_pending": backlog["pending"],
        "outbox_stalled": backlog["stalled"],
        "sagas": sagas,
        "orders": len(store.orders),
        "payments": len(store.payments),
    }


def component_status(store):
    return [
        {"component": "store", "ok": True,
         "detail": "%d skus" % len(store.skus)},
        {"component": "outbox", "ok": store.verify_chain(),
         "detail": "%d events" % len(store.outbox)},
        {"component": "payments", "ok": True,
         "detail": "%d captures" % len(store.payments)},
        {"component": "sagas", "ok": True,
         "detail": "%d tracked" % len(store.sagas)},
    ]


def overall_ok(store):
    return all(item["ok"] for item in component_status(store))


def live_probe(store):
    """Probe configured Postgres and Redis alongside the store."""
    from . import cache_adapter, db_adapter

    postgres = db_adapter.ping() if db_adapter.db_configured() else None
    redis_ok = (cache_adapter.ping_cache()
                if cache_adapter.cache_configured() else None)
    return {
        "ok": bool(store.verify_chain() and postgres is not False
                   and redis_ok is not False),
        "postgres": postgres,
        "redis": redis_ok,
        "chain_ok": store.verify_chain(),
    }
