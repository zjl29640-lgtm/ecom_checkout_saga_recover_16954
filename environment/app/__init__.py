"""Flash-sale checkout hub application package.

Submodules cover checkout, payment callbacks, saga recovery, the
outbox relay and the operator read models built over the store.
"""

__all__ = [
    "accounts",
    "cache_adapter",
    "catalog",
    "checkout_api",
    "config",
    "coupons",
    "db_adapter",
    "events",
    "health",
    "http_service",
    "inventory_lock",
    "main",
    "metrics",
    "money",
    "orders",
    "outbox_relay",
    "pagination",
    "payment_webhook",
    "rate_limit",
    "reconciliation",
    "reporting",
    "saga_orchestrator",
    "search",
    "serialization",
    "store",
    "validation",
]
