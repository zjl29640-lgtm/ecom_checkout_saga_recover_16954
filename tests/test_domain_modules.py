"""Coverage for the operator read models and shared helpers.

These modules sit beside the checkout flow: pricing arithmetic, input
shape checks, catalogue and wallet projections, pagination, rate
limiting, metrics, configuration, snapshots and search.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = os.environ.get("CHECKOUT_APP_PARENT", str(ROOT / "environment"))
sys.path.insert(0, PARENT)
sys.path.insert(0, str(ROOT / "environment" / "tools"))

from app import accounts, catalog, config, coupons, events, health  # noqa: E402
from app import metrics, money, orders, pagination, rate_limit  # noqa: E402
from app import reconciliation, reporting, search, serialization  # noqa: E402
from app import validation  # noqa: E402
from app.checkout_api import CheckoutService  # noqa: E402
from app.payment_webhook import handle_webhook  # noqa: E402
from app.store import Store  # noqa: E402
from harness import make_store  # noqa: E402


def stocked_store():
    store = make_store(stock=20, price=500)
    svc = CheckoutService(store)
    first = svc.checkout("o1", "sku-flash", 2, "acct-00", "cpn-1")
    svc.checkout("o2", "sku-side", 3, "acct-01")
    handle_webhook(store, "tx-1", "o1", first["total"])
    return store


class TestMoney(unittest.TestCase):
    def test_compute_total_floors_at_zero(self):
        self.assertEqual(money.compute_total(500, 2, 200), 800)
        self.assertEqual(money.compute_total(500, 1, 900), 0)
        self.assertEqual(money.compute_total(500, 3), 1500)

    def test_percent_discount_rounding(self):
        self.assertEqual(money.apply_percent_discount(1000, 10), 900)
        self.assertEqual(money.apply_percent_discount(999, 50), 499)
        self.assertEqual(money.apply_percent_discount(1000, 0), 1000)
        self.assertEqual(money.apply_percent_discount(1000, 150), 0)

    def test_tax_and_split(self):
        self.assertEqual(money.tax_component(10000, 825), 825)
        self.assertEqual(money.tax_component(0, 825), 0)
        self.assertEqual(money.split_evenly(100, 3), [34, 33, 33])
        self.assertEqual(sum(money.split_evenly(101, 7)), 101)
        with self.assertRaises(ValueError):
            money.split_evenly(100, 0)

    def test_allocate_discount_sums_exactly(self):
        shares = money.allocate_discount([300, 500, 200], 150)
        self.assertEqual(sum(shares), 150)
        self.assertEqual(money.allocate_discount([0, 0], 50), [0, 0])
        self.assertEqual(sum(money.allocate_discount([100], 500)), 100)

    def test_format_and_parse_round_trip(self):
        self.assertEqual(money.format_cents(12345), "USD 123.45")
        self.assertEqual(money.format_cents(-50), "-USD 0.50")
        self.assertEqual(money.parse_cents("123.45"), 12345)
        self.assertEqual(money.parse_cents("7"), 700)
        self.assertEqual(money.parse_cents("-0.50"), -50)
        with self.assertRaises(ValueError):
            money.parse_cents("not money")

    def test_clamp_and_weighted_average_and_basket(self):
        self.assertEqual(money.clamp_discount(900, 500), 500)
        self.assertEqual(money.clamp_discount(900, 5000, 300), 300)
        self.assertEqual(money.weighted_average_price([(100, 1), (200, 3)]), 175)
        summary = money.basket_summary([(500, 2, 200), (300, 1, 0)])
        self.assertEqual(summary["gross_cents"], 1300)
        self.assertEqual(summary["net_cents"], 1100)
        self.assertEqual(summary["unit_count"], 3)


class TestValidation(unittest.TestCase):
    def test_identifier_rules(self):
        self.assertEqual(validation.check_identifier("sku-1_A", "sku_id"),
                         "sku-1_A")
        for bad in ("", "-lead", "has space", "x" * 65, None, 7):
            with self.assertRaises(validation.ValidationError):
                validation.check_identifier(bad, "sku_id")
        self.assertTrue(validation.is_identifier("acct-01"))
        self.assertFalse(validation.is_identifier("acct 01"))

    def test_quantity_and_amount(self):
        self.assertEqual(validation.check_quantity(3), 3)
        for bad in (0, -1, True, 1.5, "2"):
            with self.assertRaises(validation.ValidationError):
                validation.check_quantity(bad)
        self.assertEqual(validation.check_amount(0), 0)
        with self.assertRaises(validation.ValidationError):
            validation.check_amount(-5)

    def test_payload_cleaning(self):
        cleaned = validation.validate_checkout_payload({
            "order_id": "o1", "sku_id": "sku-1", "account_id": "acct-1",
            "qty": 2, "coupon_id": "  cpn-1 "})
        self.assertEqual(cleaned["coupon_id"], "cpn-1")
        cleaned, errors = validation.collect_errors(
            {"order_id": "bad id"}, validation.validate_checkout_payload)
        self.assertIsNone(cleaned)
        self.assertEqual(errors[0]["field"], "order_id")
        hook = validation.validate_webhook_payload({
            "provider_tx_id": "tx-1", "order_id": "o1",
            "amount_cents": 800})
        self.assertEqual(hook["amount_cents"], 800)
        self.assertIn("max_qty_per_order", validation.describe_limits())


class TestReadModels(unittest.TestCase):
    def test_catalog_projections(self):
        store = stocked_store()
        self.assertEqual(catalog.price_band(100), "budget")
        self.assertEqual(catalog.price_band(50000), "flagship")
        self.assertEqual(catalog.availability_label(0, 10), "sold_out")
        self.assertEqual(catalog.availability_label(1, 100), "low_stock")
        views = catalog.list_skus(store, only_available=True)
        self.assertEqual(len(views), 2)
        self.assertEqual(catalog.search_skus(store, "FLASH")[0]["sku_id"],
                         "sku-flash")
        self.assertEqual(sum(catalog.band_counts(store).values()), 2)
        through = catalog.sell_through(store)
        self.assertEqual(through["sold"], 5)
        self.assertEqual(catalog.cheapest_available(store)[0]["sku_id"],
                         "sku-side")
        self.assertGreater(catalog.catalogue_value_cents(store), 0)
        self.assertEqual(catalog.scarcest(store)[0]["sku_id"], "sku-flash")

    def test_account_and_coupon_projections(self):
        store = stocked_store()
        view = accounts.account_view(store, "acct-00")
        self.assertEqual(view["spent_cents"], 800)
        self.assertIsNone(accounts.account_view(store, "missing"))
        statement = accounts.statement(store, "acct-00")
        self.assertEqual(statement["projected_balance_cents"],
                         view["balance_cents"])
        self.assertEqual(accounts.top_spenders(store)[0]["account_id"],
                         "acct-01")
        self.assertIn("acct-05", accounts.dormant_accounts(store))
        self.assertEqual(sum(accounts.balance_distribution(store).values()),
                         40)
        self.assertEqual(accounts.total_initial_cents(store), 40 * 100000)
        summary = coupons.campaign_summary(store)
        self.assertEqual(summary["redeemed"], 1)
        self.assertEqual(summary["outstanding"], 1)
        self.assertEqual(coupons.coupon_tier(100), "small")
        self.assertEqual(sum(coupons.tier_counts(store).values()), 2)
        self.assertEqual(coupons.orders_using_coupons(store), ["o1"])
        order = store.orders["o1"]
        self.assertEqual(coupons.effective_discount(store, order), 200)
        self.assertEqual(coupons.discount_for_order(store, order), 200)

    def test_order_event_and_report_projections(self):
        store = stocked_store()
        self.assertTrue(orders.can_transition("reserved", "paid"))
        self.assertFalse(orders.can_transition("compensated", "paid"))
        self.assertEqual(orders.status_counts(store)["paid"], 1)
        self.assertEqual(orders.revenue_by_sku(store)["sku-flash"], 800)
        self.assertEqual(orders.units_by_sku(store)["sku-side"], 3)
        self.assertEqual(orders.average_order_value(store), 850)
        self.assertEqual([o["order_id"] for o in orders.unpaid_orders(store)],
                         ["o2"])
        self.assertEqual(orders.largest_orders(store)[0]["order_id"], "o2")
        self.assertEqual(events.type_counts(store)["order_created"], 2)
        self.assertEqual(len(events.events_for_order(store, "o1")), 2)
        self.assertEqual(events.relay_backlog(store)["pending"], 3)
        self.assertEqual(events.sequence_gaps(store), [])
        self.assertEqual(events.last_event(store)["type"],
                         "payment_captured")
        self.assertIn('"seq":1', events.serialise_event(store.outbox[0]))
        report = reporting.sale_report(store)
        self.assertEqual(report["headline"]["revenue_cents"], 1700)
        self.assertTrue(report["headline"]["chain_ok"])
        self.assertIn("orders 2", reporting.render_text_report(store))
        self.assertEqual(reporting.payment_summary(store)["captures"], 1)

    def test_health_search_and_reconciliation_views(self):
        store = stocked_store()
        self.assertTrue(health.liveness(store)["ok"])
        self.assertTrue(health.readiness(store)["chain_ok"])
        self.assertTrue(health.overall_ok(store))
        self.assertEqual(len(health.component_status(store)), 4)
        found = search.search_all(store, "o1")
        self.assertIn("o1", found["orders"])
        self.assertGreater(search.hit_count(found), 0)
        self.assertEqual(search.exact_lookup(store, "sku-flash"), ["sku"])
        self.assertEqual(search.search_all(store, "")["orders"], [])
        report = reconciliation.reconcile(store)
        self.assertTrue(report["ok"], report)
        names = [check["name"] for check in report["checks"]]
        self.assertIn("wallet_debits_match_live_orders", names)


class TestPlatformHelpers(unittest.TestCase):
    def test_pagination_cursor_round_trip(self):
        items = [{"id": "i-%02d" % i} for i in range(30)]
        first = pagination.paginate(items, key=lambda x: x["id"], page_size=10)
        self.assertEqual(first["returned"], 10)
        second = pagination.paginate(
            items, key=lambda x: x["id"], page_size=10,
            cursor=first["next_cursor"])
        self.assertEqual(second["items"][0]["id"], "i-10")
        self.assertEqual(pagination.decode_cursor(first["next_cursor"]),
                         "i-09")
        self.assertEqual(pagination.page_count(30, 10), 3)
        window = pagination.offset_page(items, offset=25, limit=10)
        self.assertEqual(len(window["items"]), 5)
        self.assertFalse(window["has_more"])
        with self.assertRaises(ValueError):
            pagination.paginate(items, key=lambda x: x["id"], page_size=0)

    def test_rate_limit_bucket(self):
        bucket = rate_limit.TokenBucket(capacity=2, refill_per_second=1)
        self.assertTrue(bucket.allow(now=100.0))
        self.assertTrue(bucket.allow(now=100.0))
        self.assertFalse(bucket.allow(now=100.0))
        self.assertAlmostEqual(bucket.retry_after(now=100.0), 1.0)
        self.assertTrue(bucket.allow(now=101.5))
        limiter = rate_limit.AccountRateLimiter(1, 0.5)
        self.assertTrue(limiter.allow("acct-1", now=0.0))
        self.assertFalse(limiter.allow("acct-1", now=0.0))
        self.assertTrue(limiter.allow("acct-2", now=0.0))
        self.assertEqual(limiter.tracked_accounts(), ["acct-1", "acct-2"])
        limiter.reset("acct-1")
        self.assertEqual(limiter.tracked_accounts(), ["acct-2"])

    def test_metrics_snapshot(self):
        registry = metrics.Metrics()
        metrics.record_checkout(registry, None, 3.0)
        metrics.record_checkout(registry, "out_of_stock", 40.0)
        snapshot = registry.snapshot()
        self.assertEqual(snapshot["counters"]["checkout_succeeded"], 1)
        self.assertEqual(
            snapshot["counters"]["checkout_rejected_out_of_stock"], 1)
        self.assertEqual(snapshot["latency_samples"], 2)
        registry.reset()
        self.assertEqual(registry.counter("checkout_succeeded"), 0)

    def test_config_loading(self):
        settings = config.load_settings({
            "PGHOST": "db.internal", "PGPORT": "5544",
            "RELAY_BATCH_SIZE": "50", "HTTP_PORT": "not-a-port"})
        self.assertEqual(settings.pg_host, "db.internal")
        self.assertEqual(settings.pg_port, 5544)
        self.assertEqual(settings.relay_batch_size, 50)
        self.assertEqual(settings.http_port, 8000)
        summary = config.public_summary(settings)
        self.assertIn("db.internal", summary["database"])
        self.assertEqual(settings.cache_label(), "cache:6379")

    def test_serialization_round_trip_and_diff(self):
        store = stocked_store()
        snapshot = serialization.export_store(store)
        clone = Store()
        serialization.import_store(clone, snapshot)
        self.assertEqual(clone.snapshot_hash(), store.snapshot_hash())
        self.assertEqual(serialization.snapshot_counts(snapshot)["orders"], 2)
        self.assertIn('"orders"', serialization.snapshot_json(store))
        CheckoutService(store).checkout("o3", "sku-side", 1, "acct-02")
        changes = serialization.diff_snapshots(
            snapshot, serialization.export_store(store))
        self.assertEqual(changes["orders"]["added"], ["o3"])
        self.assertIn("skus", changes)


if __name__ == "__main__":
    unittest.main()
