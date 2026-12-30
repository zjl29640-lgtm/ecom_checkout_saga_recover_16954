"""Deeper invariant checks: randomized workload against a model oracle,
concurrent idempotency, incremental relay, and static alignment between
the SQL schema, Dockerfile pins and compose network shape."""
import os
import random
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = os.environ.get("CHECKOUT_APP_PARENT", str(ROOT / "environment"))
sys.path.insert(0, PARENT)
sys.path.insert(0, str(ROOT / "environment" / "tools"))

from app.checkout_api import CheckoutService  # noqa: E402
from app.outbox_relay import relay  # noqa: E402
from app.payment_webhook import handle_webhook  # noqa: E402
from app.saga_orchestrator import recover_stuck  # noqa: E402
from app.store import CheckoutError  # noqa: E402
from harness import make_store  # noqa: E402


class TestExtraInvariants(unittest.TestCase):
    def test_randomized_workload_keeps_ledger_parity(self):
        rng = random.Random(816954)
        store = make_store(stock=60, price=400)
        svc = CheckoutService(store)
        sold_qty = 0
        compensated_qty = 0
        for step in range(120):
            action = rng.randrange(4)
            order_id = "r-%03d" % step
            if action in (0, 1):
                try:
                    order = svc.checkout(
                        order_id, "sku-flash", rng.randint(1, 3),
                        "acct-%02d" % rng.randrange(40),
                        "cpn-1" if step == 0 else None)
                    sold_qty += order["qty"]
                    if rng.random() < 0.7:
                        handle_webhook(store, "rtx-%03d" % step, order_id,
                                       order["total"])
                        handle_webhook(store, "rtx-%03d" % step, order_id,
                                       order["total"])
                    if rng.random() < 0.25:
                        store.sagas[order_id]["state"] = "pending"
                except CheckoutError:
                    pass
            elif action == 2:
                before = {k: v["qty"] for k, v in store.orders.items()
                          if store.sagas[k]["state"] == "pending"}
                if recover_stuck(store):
                    compensated_qty += sum(before.values())
            else:
                sink = []
                relay(store, sink)
                self.assertEqual(sink, sorted(sink))
            self.assertGreaterEqual(store.skus["sku-flash"][0], 0)
            self.assertTrue(store.verify_chain())
            for order in store.orders.values():
                self.assertLessEqual(order["paid_amount"], order["total"])
        recover_stuck(store)
        sink = []
        relay(store, sink)
        self.assertTrue(all(e["relayed"] for e in store.outbox))
        debited = sum(100000 - v[0] for v in store.accounts.values())
        expected = sum(o["total"] for o in store.orders.values()
                       if o["status"] != "compensated")
        self.assertEqual(debited, expected)
        self.assertEqual(store.skus["sku-flash"][0],
                         60 - sum(o["qty"] for o in store.orders.values()
                                  if o["status"] != "compensated"))

    def test_concurrent_webhook_replay_captures_once(self):
        store = make_store()
        order = CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00")
        results = []
        threads = [threading.Thread(
            target=lambda: results.append(
                handle_webhook(store, "tx-race", "o1", order["total"])["status"]))
            for _ in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(results.count("captured"), 1)
        self.assertEqual(results.count("duplicate"), 15)
        self.assertEqual(store.orders["o1"]["paid_amount"], order["total"])

    def test_concurrent_recovery_restores_exactly_once(self):
        store = make_store(stock=5, price=500)
        CheckoutService(store).checkout("o1", "sku-flash", 2, "acct-00", "cpn-1")
        store.sagas["o1"]["state"] = "pending"
        counts = []
        threads = [threading.Thread(
            target=lambda: counts.append(recover_stuck(store)))
            for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(sum(counts), 1)
        self.assertEqual(store.skus["sku-flash"][0], 5)
        self.assertEqual(store.accounts["acct-00"][0], 100000)

    def test_incremental_relay_only_delivers_new_events(self):
        store = make_store()
        svc = CheckoutService(store)
        svc.checkout("o1", "sku-flash", 1, "acct-00")
        sink = []
        self.assertEqual(relay(store, sink), [1])
        svc.checkout("o2", "sku-flash", 1, "acct-01")
        store.outbox[-1]["stalled"] = True
        self.assertEqual(relay(store, sink), [2])
        self.assertEqual(sink, [1, 2])

    def test_exact_stock_boundary_and_coupon_equals_price(self):
        store = make_store(stock=3, price=200)
        svc = CheckoutService(store)
        order = svc.checkout("o1", "sku-flash", 3, "acct-00", "cpn-1")
        self.assertEqual(order["total"], 400)
        self.assertEqual(store.skus["sku-flash"][0], 0)
        with self.assertRaises(CheckoutError):
            svc.checkout("o2", "sku-flash", 1, "acct-01")

    def test_schema_mirrors_store_constraints(self):
        schema = (ROOT / "db" / "init" / "001_init.sql").read_text()
        for token in ["provider_tx_id TEXT PRIMARY KEY",
                      "available_qty INTEGER NOT NULL CHECK (available_qty >= 0)",
                      "used_by_order_id TEXT UNIQUE",
                      "state IN ('pending', 'completed', 'compensated')",
                      "hash TEXT NOT NULL UNIQUE"]:
            self.assertIn(token, schema)

    def test_compose_and_dockerfile_alignment(self):
        compose = (ROOT / "docker-compose.yml").read_text()
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertIn("internal: true", compose)
        self.assertIn("driver: bridge", compose)
        self.assertNotIn("network_mode", compose)
        self.assertIn("postgres:16.4-alpine", compose)
        self.assertIn("redis:7.2-alpine", compose)
        self.assertIn("pg_isready", compose)
        self.assertIn("redis-cli", compose)
        self.assertIn("REQUIRE_LIVE_INFRA", compose)
        self.assertIn("API_BASE_URL: http://api:8080", compose)
        for service in ["db:", "cache:", "api:", "solve:", "verify:"]:
            self.assertIn(service, compose)
        self.assertIn("python:3.12-slim", dockerfile)
        self.assertIn("requirements.lock", dockerfile)
        lockfile = (ROOT / "requirements.lock").read_text()
        for pin in ["pg8000==1.31.2", "redis==5.2.1"]:
            self.assertIn(pin, lockfile)


if __name__ == "__main__":
    unittest.main()
