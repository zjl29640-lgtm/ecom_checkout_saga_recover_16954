"""Verifier. Each test names the instruction clause it enforces.
Run: python3 -m unittest discover -s tests -v   (or pytest tests/)"""
import os
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = os.environ.get("CHECKOUT_APP_PARENT", str(ROOT / "environment"))
sys.path.insert(0, PARENT)
sys.path.insert(0, str(ROOT / "environment" / "tools"))
sys.path.insert(0, str(ROOT / "environment" / "fixtures"))

from app.checkout_api import CheckoutService  # noqa: E402
from app.inventory_lock import RANK, ordered_keys  # noqa: E402
from app.outbox_relay import relay  # noqa: E402
from app.payment_webhook import handle_webhook  # noqa: E402
from app.saga_orchestrator import recover_stuck  # noqa: E402
from app.store import CheckoutError  # noqa: E402
from harness import make_store  # noqa: E402
from seed_data import build_store  # noqa: E402


class TestCheckoutSagaRecovery(unittest.TestCase):
    def test_c1_zero_oversell_under_32_way_race(self):
        store = make_store(stock=10)
        barrier = threading.Barrier(32)
        store.race_hook = lambda: barrier.wait(timeout=5)
        svc = CheckoutService(store)
        results, errors = [], []

        def buy(i):
            try:
                results.append(svc.checkout("ord-%02d" % i, "sku-flash", 1,
                                            "acct-%02d" % i))
            except CheckoutError as exc:
                errors.append(exc.code)
            except Exception as exc:  # barrier timeout etc counts as failure
                errors.append(type(exc).__name__)

        threads = [threading.Thread(target=buy, args=(i,)) for i in range(32)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(len(results), 10)
        self.assertEqual(errors.count("out_of_stock"), 22)
        self.assertEqual(store.skus["sku-flash"][0], 0)
        self.assertGreaterEqual(store.skus["sku-flash"][0], 0)

    def test_c2_lock_order_is_sku_coupon_account(self):
        keys = [("account", "a1"), ("coupon", "c1"), ("sku", "s1"),
                ("sku", "s0"), ("account", "a0")]
        ordered = ordered_keys(keys)
        ranks = [RANK[k] for k, _ in ordered]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(ordered[0], ("sku", "s0"))
        store = make_store()
        CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00", "cpn-1")
        trace_ranks = [RANK[k] for k, _ in store.lock_trace]
        self.assertEqual(trace_ranks, sorted(trace_ranks))

    def test_c3_failed_checkout_is_atomic(self):
        store = make_store(stock=5, price=500, balance=100)
        svc = CheckoutService(store)
        with self.assertRaises(CheckoutError) as ctx:
            svc.checkout("o-poor", "sku-flash", 1, "acct-00", "cpn-1")
        self.assertEqual(ctx.exception.code, "insufficient_funds")
        self.assertEqual(store.skus["sku-flash"][0], 5)
        self.assertEqual(store.accounts["acct-00"][0], 100)
        self.assertIsNone(store.coupons["cpn-1"][1])
        self.assertNotIn("o-poor", store.orders)

    def test_c3b_coupon_single_use_and_discount_math(self):
        store = make_store(stock=5, price=500)
        svc = CheckoutService(store)
        order = svc.checkout("o1", "sku-flash", 2, "acct-00", "cpn-1")
        self.assertEqual(order["total"], 800)
        self.assertEqual(store.accounts["acct-00"][0], 100000 - 800)
        with self.assertRaises(CheckoutError) as ctx:
            svc.checkout("o2", "sku-flash", 1, "acct-01", "cpn-1")
        self.assertEqual(ctx.exception.code, "coupon_unavailable")
        self.assertEqual(store.skus["sku-flash"][0], 3)
        store.add_coupon("cpn-big", 99999)
        free = svc.checkout("o3", "sku-flash", 1, "acct-02", "cpn-big")
        self.assertEqual(free["total"], 0)

    def test_c3c_bad_qty_and_duplicate_order_rejected(self):
        store = make_store()
        svc = CheckoutService(store)
        with self.assertRaises(CheckoutError):
            svc.checkout("o0", "sku-flash", 0, "acct-00")
        svc.checkout("o1", "sku-flash", 1, "acct-00")
        with self.assertRaises(CheckoutError) as ctx:
            svc.checkout("o1", "sku-flash", 1, "acct-00")
        self.assertEqual(ctx.exception.code, "duplicate_order")
        self.assertEqual(store.skus["sku-flash"][0], 9)

    def test_c4_stuck_saga_compensated_exactly_and_idempotent(self):
        store = make_store(stock=5, price=500)
        svc = CheckoutService(store)
        svc.checkout("o1", "sku-flash", 2, "acct-00", "cpn-1")
        store.sagas["o1"]["state"] = "pending"  # crash before completion mark
        self.assertEqual(recover_stuck(store), 1)
        self.assertEqual(store.skus["sku-flash"][0], 5)
        self.assertEqual(store.accounts["acct-00"][0], 100000)
        self.assertIsNone(store.coupons["cpn-1"][1])
        self.assertEqual(store.orders["o1"]["status"], "compensated")
        self.assertEqual(recover_stuck(store), 0)
        self.assertEqual(store.skus["sku-flash"][0], 5)

    def test_c5_webhook_replay_never_double_captures(self):
        store = make_store()
        order = CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00")
        first = handle_webhook(store, "tx-1", "o1", order["total"])
        self.assertEqual(first["status"], "captured")
        for _ in range(4):
            replay = handle_webhook(store, "tx-1", "o1", order["total"])
            self.assertEqual(replay["status"], "duplicate")
            self.assertEqual(replay["http"], 200)
        self.assertEqual(store.orders["o1"]["paid_amount"], order["total"])
        self.assertEqual(len(store.payments), 1)
        with self.assertRaises(CheckoutError):
            handle_webhook(store, "tx-2", "o1", order["total"] + 1)

    def test_c6_outbox_relay_recovers_stalled_in_sequence(self):
        store = make_store()
        svc = CheckoutService(store)
        for i in range(5):
            svc.checkout("o%d" % i, "sku-side", 1, "acct-%02d" % i)
        store.outbox[1]["stalled"] = True
        store.outbox[3]["stalled"] = True
        sink = []
        delivered = relay(store, sink)
        self.assertEqual(delivered, [1, 2, 3, 4, 5])
        self.assertEqual(sink, [1, 2, 3, 4, 5])
        self.assertEqual(relay(store, sink), [])
        self.assertTrue(store.verify_chain())

    def test_c6b_tampered_chain_rejected(self):
        store = make_store()
        CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00")
        store.outbox[0]["payload"]["total"] = 1
        self.assertFalse(store.verify_chain())
        with self.assertRaises(CheckoutError):
            relay(store, [])

    def test_c7_seed_parity_816954(self):
        a, b = build_store(), build_store()
        self.assertEqual((len(a.skus), len(a.accounts), len(a.coupons),
                          len(a.outbox)), (120, 400, 200, 3600))
        self.assertTrue(a.verify_chain())
        self.assertEqual(a.snapshot_hash(), b.snapshot_hash())
        self.assertEqual(a.outbox[-1]["hash"], b.outbox[-1]["hash"])

    def test_c8_ledger_parity_after_mixed_workload(self):
        store = make_store(stock=20, price=500)
        svc = CheckoutService(store)
        spent = 0
        for i in range(6):
            order = svc.checkout("o%d" % i, "sku-flash", 2, "acct-%02d" % i,
                                 "cpn-1" if i == 0 else None)
            spent += order["total"]
            handle_webhook(store, "tx-%d" % i, "o%d" % i, order["total"])
        store.sagas["o5"]["state"] = "pending"
        recover_stuck(store)
        sink = []
        relay(store, sink)
        self.assertEqual(sink, list(range(1, len(store.outbox) + 1)))
        debited = sum(100000 - v[0] for v in store.accounts.values())
        self.assertEqual(debited, spent - store.orders["o5"]["total"])
        self.assertEqual(store.skus["sku-flash"][0], 20 - 12 + 2)
        self.assertTrue(store.verify_chain())


if __name__ == "__main__":
    unittest.main()
