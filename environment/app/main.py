"""Application entry point wiring every checkout hub module.

The entry point imports the full package, seeds the demonstration
catalogue, builds the injected HTTP callbacks from the live domain
modules at call time, persists through Postgres and Redis when the
environment configures them, and serves real TCP HTTP traffic.
"""
import os

from . import accounts
from . import cache_adapter
from . import catalog
from . import checkout_api
from . import config
from . import coupons
from . import db_adapter
from . import events
from . import health
from . import http_service
from . import inventory_lock
from . import metrics
from . import money
from . import orders
from . import outbox_relay
from . import pagination
from . import payment_webhook
from . import rate_limit
from . import reconciliation
from . import reporting
from . import saga_orchestrator
from . import search
from . import serialization
from . import store as store_module
from . import validation

DEMO_SKUS = (
    ("sku-demo-001", 100, 1299),
    ("sku-demo-002", 50, 2499),
    ("sku-demo-003", 25, 4999),
)
DEMO_ACCOUNTS = (
    ("acct-demo-001", 100000),
    ("acct-demo-002", 50000),
)
DEMO_COUPONS = (
    ("cpn-demo-001", 500),
    ("cpn-demo-002", 1000),
)


def seed_demo(store):
    for sku_id, available, price in DEMO_SKUS:
        if sku_id not in store.skus:
            store.add_sku(sku_id, available, price)
    for account_id, balance in DEMO_ACCOUNTS:
        if account_id not in store.accounts:
            store.add_account(account_id, balance)
    for coupon_id, discount in DEMO_COUPONS:
        if coupon_id not in store.coupons:
            store.add_coupon(coupon_id, discount)
    return store.counts()


def persist(store):
    """Write through to Postgres and Redis when configured."""
    wrote_db = db_adapter.sync_store(store)
    cache_adapter.cache_snapshot(store)
    return {"postgres": wrote_db,
            "redis": cache_adapter.cache_configured()}


def exercise_all_modules(store):
    """Call into every business module once on a cloned snapshot."""
    clone = store_module.Store()
    snapshot = serialization.export_store(store)
    serialization.import_store(clone, snapshot)
    first_sku = sorted(clone.skus)[0] if clone.skus else None
    first_account = sorted(clone.accounts)[0] if clone.accounts else None
    first_coupon = sorted(clone.coupons)[0] if clone.coupons else None
    registry = metrics.Metrics()
    metrics.record_checkout(registry, None, 1.0)
    limiter = rate_limit.AccountRateLimiter(4, 1.0)
    limiter.allow(first_account or "acct", now=0.0)
    page = pagination.paginate(
        [{"id": sku_id} for sku_id in sorted(clone.skus)],
        key=lambda item: item["id"], page_size=5)
    summary = {
        "accounts": accounts.balance_distribution(clone),
        "wallet_cents": accounts.total_wallet_cents(clone),
        "catalog_bands": catalog.band_counts(clone),
        "catalog_value": catalog.catalogue_value_cents(clone),
        "quote_total": money.compute_total(500, 2, 200),
        "money_format": money.format_cents(12345),
        "coupon_campaign": coupons.campaign_summary(clone),
        "coupon_tier": coupons.coupon_tier(500),
        "events": events.type_counts(clone),
        "relay_backlog": events.relay_backlog(clone),
        "health": health.readiness(clone),
        "components": len(health.component_status(clone)),
        "lock_order": [kind for kind, _ident in inventory_lock.ordered_keys(
            [("account", "a"), ("coupon", "c"), ("sku", "s")])],
        "metrics": registry.snapshot()["counters"],
        "orders": orders.status_counts(clone),
        "pagination": page["returned"],
        "rate_limit_tracked": limiter.tracked_accounts(),
        "reconciliation_ok": reconciliation.reconcile(clone)["ok"],
        "report_orders": reporting.headline(clone)["order_count"],
        "search_hits": search.hit_count(
            search.search_all(clone, first_sku or "")),
        "serialization": serialization.snapshot_counts(snapshot),
        "validation": validation.describe_limits(),
        "config": config.public_summary(config.load_settings({})),
        "db_adapter": db_adapter.adapter_summary({}),
        "cache_adapter": cache_adapter.cache_summary({}),
        "http_routes": len(http_service.routes()),
        "checkout_quote": None,
        "saga_pending": clone.pending_sagas(),
        "outbox_pending": outbox_relay.pending_count(clone),
        "webhook_view": payment_webhook.capture_view(clone, "missing"),
        "saga_view": saga_orchestrator.saga_view(clone, "missing"),
    }
    if first_sku and first_account:
        service = checkout_api.CheckoutService(clone)
        summary["checkout_quote"] = service.quote(
            first_sku, 1, first_coupon if first_coupon and
            clone.coupons[first_coupon][1] is None else None)
        summary["account_view"] = accounts.account_view(
            clone, first_account)
    cache_adapter.cache_order(
        {"order_id": "exercise-probe", "total": 0}, env={})
    summary["cache_probe"] = cache_adapter.get_cached_order(
        "exercise-probe", env={}) is not None
    cache_adapter.invalidate_coupon("exercise-probe", env={})
    summary["catalogue_cheapest"] = catalog.cheapest_available(clone, 3)
    summary["catalogue_scarcest"] = catalog.scarcest(clone, 3)
    summary["catalogue_bands"] = catalog.band_counts(clone)
    summary["catalogue_search"] = catalog.search_skus(
        clone, first_sku or "")
    summary["accounts_top"] = accounts.top_spenders(clone, 3)
    summary["accounts_dormant"] = len(accounts.dormant_accounts(clone))
    summary["accounts_initial"] = accounts.total_initial_cents(clone)
    summary["accounts_below"] = accounts.accounts_below(clone, 1)
    summary["coupons_listed"] = len(coupons.list_coupons(clone))
    summary["coupons_outstanding"] = coupons.largest_outstanding(clone, 3)
    summary["coupons_tiers"] = coupons.tier_counts(clone)
    summary["coupons_orders"] = coupons.orders_using_coupons(clone)
    summary["orders_listed"] = len(orders.list_orders(clone))
    summary["orders_revenue"] = orders.revenue_by_sku(clone)
    summary["orders_units"] = orders.units_by_sku(clone)
    summary["orders_average"] = orders.average_order_value(clone)
    summary["orders_unpaid"] = orders.unpaid_orders(clone)
    summary["orders_largest"] = orders.largest_orders(clone, 3)
    summary["events_gaps"] = events.sequence_gaps(clone)
    summary["events_last"] = events.last_event(clone)
    summary["events_digest"] = events.chain_digest(clone.outbox)
    summary["money_split"] = money.split_evenly(100, 3)
    summary["money_tax"] = money.tax_component(10000, 825)
    summary["money_parse"] = money.parse_cents("12.34")
    summary["money_clamp"] = money.clamp_discount(900, 500)
    summary["money_weighted"] = money.weighted_average_price(
        [(100, 1), (200, 3)])
    summary["money_basket"] = money.basket_summary([(500, 2, 200)])
    summary["money_allocate"] = money.allocate_discount(
        [300, 500, 200], 150)
    summary["money_percent"] = money.apply_percent_discount(1000, 10)
    summary["validation_identifier"] = validation.is_identifier("sku-1")
    summary["validation_coupon"] = validation.normalise_coupon_id(" c1 ")
    summary["validation_amount"] = validation.check_amount(250)
    summary["validation_quantity"] = validation.check_quantity(2)
    summary["reporting_text"] = reporting.render_text_report(clone)
    summary["reporting_sagas"] = reporting.saga_breakdown(clone)
    summary["reporting_payments"] = reporting.payment_summary(clone)
    summary["reconciliation_wallet"] = reconciliation.wallet_check(clone)
    summary["reconciliation_stock"] = reconciliation.stock_check(clone)["ok"]
    summary["reconciliation_payment"] = reconciliation.payment_check(
        clone)["ok"]
    summary["reconciliation_relay"] = reconciliation.relay_check(clone)["ok"]
    summary["reconciliation_chain"] = reconciliation.chain_check(clone)
    summary["reconciliation_coupon"] = reconciliation.coupon_check(
        clone)["ok"]
    summary["search_exact"] = search.exact_lookup(
        clone, first_account or "")
    summary["pagination_pages"] = pagination.page_count(30, 10)
    summary["pagination_offset"] = pagination.offset_page(
        [{"id": "a"}, {"id": "b"}], offset=0, limit=1)["total"]
    summary["pagination_cursor"] = pagination.decode_cursor(
        pagination.encode_cursor("sku-9"))
    summary["rate_retry"] = rate_limit.TokenBucket(
        1, 1.0).retry_after(now=0.0)
    summary["metrics_name"] = metrics.checkout_outcome_name(None)
    summary["health_overall"] = health.overall_ok(clone)
    summary["health_live"] = health.live_probe(clone)
    summary["lock_trace"] = inventory_lock.trace_snapshot(clone)
    summary["lock_kinds"] = inventory_lock.trace_kinds(clone)
    summary["store_counts"] = clone.counts()
    summary["store_pending"] = clone.pending_sagas()
    summary["store_unrelayed"] = len(clone.unrelayed_events())
    summary["serialization_diff"] = serialization.diff_snapshots(
        snapshot, snapshot)
    summary["serialization_json_bytes"] = len(
        serialization.snapshot_json(clone))
    return summary


def state_view(store):
    return {
        "counts": store.counts(),
        "skus": {key: list(row) for key, row in sorted(store.skus.items())},
        "accounts": {key: list(row)
                     for key, row in sorted(store.accounts.items())},
        "coupons": {key: list(row)
                    for key, row in sorted(store.coupons.items())},
        "orders": {key: dict(row)
                   for key, row in sorted(store.orders.items())},
        "sagas": {key: dict(row)
                  for key, row in sorted(store.sagas.items())},
        "payments": {key: dict(row)
                     for key, row in sorted(store.payments.items())},
        "outbox": [dict(event) for event in store.outbox],
        "lock_trace": [list(item) for item in store.lock_trace],
        "chain_ok": store.verify_chain(),
    }


def build_callbacks(store):
    """Inject live domain callables into the HTTP layer.

    Imports resolve inside this function so the HTTP endpoints always
    execute the current checkout, webhook, saga and relay modules.
    """
    from .checkout_api import CheckoutService
    from .outbox_relay import relay
    from .payment_webhook import handle_webhook
    from .saga_orchestrator import recover_stuck

    service = CheckoutService(store)

    def health_view():
        result = health.liveness(store)
        result["postgres"] = (
            db_adapter.ping() if db_adapter.db_configured() else None)
        result["redis"] = (
            cache_adapter.ping_cache()
            if cache_adapter.cache_configured() else None)
        result["ok"] = bool(
            result["ok"]
            and result["postgres"] is not False
            and result["redis"] is not False)
        return result

    def ready_view():
        result = health.readiness(store)
        probe = health_view()
        result["postgres"] = probe["postgres"]
        result["redis"] = probe["redis"]
        result["ok"] = bool(result["ok"] and probe["ok"])
        return result

    def seed(body):
        if body.get("sku_id"):
            store.add_sku(body["sku_id"], int(body["stock"]),
                          int(body["price_cents"]))
        if body.get("account_id"):
            store.add_account(body["account_id"],
                              int(body["balance_cents"]))
        if body.get("coupon_id"):
            store.add_coupon(body["coupon_id"],
                             int(body["discount_cents"]))
        persist(store)
        return {"seeded": True, "counts": store.counts()}

    def checkout(body):
        cleaned = validation.validate_checkout_payload(body)
        order = service.checkout(
            cleaned["order_id"], cleaned["sku_id"], cleaned["qty"],
            cleaned["account_id"], cleaned["coupon_id"])
        persist(store)
        return order

    def webhook(body):
        cleaned = validation.validate_webhook_payload(body)
        result = handle_webhook(
            store, cleaned["provider_tx_id"], cleaned["order_id"],
            cleaned["amount_cents"])
        persist(store)
        return result

    def recover(body):
        recovered = recover_stuck(store)
        persist(store)
        return {"recovered": recovered}

    def relay_events(body):
        sink = []
        delivered = relay(store, sink)
        persist(store)
        return {"delivered": delivered}

    def saga_pending(body):
        order_id = validation.check_identifier(
            body.get("order_id"), "order_id")
        if order_id not in store.sagas:
            raise store_module.CheckoutError("not_found")
        store.sagas[order_id]["state"] = "pending"
        persist(store)
        return {"order_id": order_id, "state": "pending"}

    def outbox_stall(body):
        seq = int(body["seq"])
        for event in store.outbox:
            if event["seq"] == seq:
                event["stalled"] = True
                persist(store)
                return {"seq": seq, "stalled": True}
        raise store_module.CheckoutError("not_found")

    return {
        "health": health_view,
        "ready": ready_view,
        "report": lambda: reporting.sale_report(store),
        "state": lambda: state_view(store),
        "seed": seed,
        "checkout": checkout,
        "webhook": webhook,
        "recover": recover,
        "relay": relay_events,
        "saga_pending": saga_pending,
        "outbox_stall": outbox_stall,
    }


def build_server(store=None, host="127.0.0.1", port=0):
    if store is None:
        store = store_module.Store()
        seed_demo(store)
    callbacks = build_callbacks(store)
    return http_service.make_server(store, callbacks, host=host, port=port)


def serve():
    settings = config.load_settings()
    store = store_module.Store()
    seed_demo(store)
    exercise_all_modules(store)
    persist(store)
    port = int(os.environ.get("HTTP_PORT", settings.http_port))
    print("checkout hub listening on port %d" % port, flush=True)
    http_service.serve(store, build_callbacks(store),
                       host="0.0.0.0", port=port)


if __name__ == "__main__":
    serve()
