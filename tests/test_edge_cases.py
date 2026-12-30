"""Boundary and precedence checks around the instruction clauses.

Each case pins one observable contract: error precedence when several
failures apply, replay handling, ghost saga rows, relay flags and the
exact figures a compensation restores.
"""
import copy
import os
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = os.environ.get("CHECKOUT_APP_PARENT", str(ROOT / "environment"))
sys.path.insert(0, PARENT)
sys.path.insert(0, str(ROOT / "environment" / "tools"))

from app.checkout_api import CheckoutService  # noqa: E402
from app.inventory_lock import RANK, acquire, ordered_keys  # noqa: E402
from app.outbox_relay import relay  # noqa: E402
from app.payment_webhook import handle_webhook  # noqa: E402
from app.reconciliation import reconcile  # noqa: E402
from app.saga_orchestrator import recover_stuck  # noqa: E402
from app.store import CheckoutError, Store  # noqa: E402
from harness import make_store  # noqa: E402


def state_of(store):
    return {
        "skus": copy.deepcopy(store.skus),
        "accounts": copy.deepcopy(store.accounts),
        "coupons": copy.deepcopy(store.coupons),
        "orders": copy.deepcopy(store.orders),
        "sagas": copy.deepcopy(store.sagas),
        "payments": copy.deepcopy(store.payments),
        "outbox_len": len(store.outbox),
    }


class TestErrorPrecedence(unittest.TestCase):
    def assert_code(self, code, fn):
        with self.assertRaises(CheckoutError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, code)

    def test_duplicate_wins_over_everything(self):
        store = make_store(stock=1)
        svc = CheckoutService(store)
        svc.checkout("o1", "sku-flash", 1, "acct-00")
        before = state_of(store)
        self.assert_code("duplicate_order", lambda: svc.checkout(
            "o1", "missing-sku", 0, "missing-acct", "missing-cpn"))
        self.assertEqual(state_of(store), before)

    def test_not_found_wins_over_bad_qty(self):
        store = make_store()
        svc = CheckoutService(store)
        self.assert_code("not_found", lambda: svc.checkout(
            "o1", "missing-sku", 0, "acct-00"))
        self.assert_code("not_found", lambda: svc.checkout(
            "o2", "sku-flash", 0, "missing-acct"))

    def test_bad_qty_wins_over_stock_and_coupon(self):
        store = make_store(stock=0)
        svc = CheckoutService(store)
        self.assert_code("bad_qty", lambda: svc.checkout(
            "o1", "sku-flash", -2, "acct-00", "missing-cpn"))

    def test_stock_wins_over_coupon_and_funds(self):
        store = make_store(stock=1, balance=0)
        svc = CheckoutService(store)
        self.assert_code("out_of_stock", lambda: svc.checkout(
            "o1", "sku-flash", 5, "acct-00", "missing-cpn"))

    def test_coupon_wins_over_funds(self):
        store = make_store(stock=5, balance=0)
        svc = CheckoutService(store)
        store.accounts["acct-01"][0] = 100000
        svc.checkout("seed", "sku-side", 1, "acct-01", "cpn-1")
        self.assert_code("coupon_unavailable", lambda: svc.checkout(
            "o1", "sku-flash", 1, "acct-00", "cpn-1"))
        self.assert_code("coupon_unavailable", lambda: svc.checkout(
            "o2", "sku-flash", 1, "acct-00", "missing-cpn"))

    def test_every_failure_leaves_state_untouched(self):
        store = make_store(stock=2, price=500, balance=100)
        svc = CheckoutService(store)
        attempts = [
            ("a", "missing", 1, "acct-00", None),
            ("b", "sku-flash", 0, "acct-00", None),
            ("c", "sku-flash", 9, "acct-00", None),
            ("d", "sku-flash", 1, "acct-00", "missing"),
            ("e", "sku-flash", 1, "acct-00", "cpn-1"),
        ]
        for args in attempts:
            before = state_of(store)
            with self.assertRaises(CheckoutError):
                svc.checkout(*args)
            self.assertEqual(state_of(store), before, args)

    def test_lock_trace_records_failed_checkout_in_order(self):
        store = make_store(stock=0)
        svc = CheckoutService(store)
        self.assert_code("out_of_stock", lambda: svc.checkout(
            "o1", "sku-flash", 1, "acct-00", "cpn-1"))
        self.assertEqual(store.lock_trace, [
            ("sku", "sku-flash"), ("coupon", "cpn-1"),
            ("account", "acct-00")])

    def test_ordered_keys_string_tie_break(self):
        keys = [("account", "a10"), ("sku", "s2"), ("account", "a2"),
                ("coupon", "c1"), ("sku", "s10")]
        self.assertEqual(ordered_keys(keys), [
            ("sku", "s10"), ("sku", "s2"), ("coupon", "c1"),
            ("account", "a10"), ("account", "a2")])
        self.assertEqual([RANK[k] for k, _ in ordered_keys(keys)],
                         [0, 0, 1, 2, 2])

    def test_acquire_yields_ordered_keys(self):
        store = make_store()
        with acquire(store, [("account", "a1"), ("sku", "s1")]) as ordered:
            self.assertEqual(ordered, [("sku", "s1"), ("account", "a1")])

    def test_quote_does_not_mutate(self):
        store = make_store()
        svc = CheckoutService(store)
        before = state_of(store)
        quote = svc.quote("sku-flash", 2, "cpn-1")
        self.assertEqual(quote["total_cents"], 800)
        self.assertEqual(state_of(store), before)


class TestWebhookEdges(unittest.TestCase):
    def test_replay_wins_over_amount_and_order_checks(self):
        store = make_store()
        order = CheckoutService(store).checkout(
            "o1", "sku-flash", 1, "acct-00")
        handle_webhook(store, "tx-1", "o1", order["total"])
        replay = handle_webhook(store, "tx-1", "missing-order", 999999)
        self.assertEqual(replay["status"], "duplicate")
        self.assertEqual(replay["http"], 200)
        self.assertEqual(store.orders["o1"]["paid_amount"], order["total"])

    def test_wrong_amount_records_nothing(self):
        store = make_store()
        order = CheckoutService(store).checkout(
            "o1", "sku-flash", 1, "acct-00")
        before = state_of(store)
        with self.assertRaises(CheckoutError) as ctx:
            handle_webhook(store, "tx-9", "o1", order["total"] - 1)
        self.assertEqual(ctx.exception.code, "amount_mismatch")
        self.assertEqual(state_of(store), before)

    def test_distinct_transaction_is_distinct_capture(self):
        store = make_store()
        svc = CheckoutService(store)
        one = svc.checkout("o1", "sku-flash", 1, "acct-00")
        two = svc.checkout("o2", "sku-flash", 1, "acct-01")
        handle_webhook(store, "tx-1", "o1", one["total"])
        result = handle_webhook(store, "tx-2", "o2", two["total"])
        self.assertEqual(result["status"], "captured")
        self.assertEqual(len(store.payments), 2)

    def test_unknown_order_first_delivery(self):
        store = make_store()
        with self.assertRaises(CheckoutError) as ctx:
            handle_webhook(store, "tx-1", "missing", 100)
        self.assertEqual(ctx.exception.code, "not_found")
        self.assertEqual(store.payments, {})


class TestSagaAndRelayEdges(unittest.TestCase):
    def test_ghost_saga_counted_without_event(self):
        store = make_store()
        store.sagas["ghost"] = {"order_id": "ghost", "state": "pending"}
        events_before = len(store.outbox)
        self.assertEqual(recover_stuck(store), 1)
        self.assertEqual(store.sagas["ghost"]["state"], "compensated")
        self.assertEqual(len(store.outbox), events_before)
        self.assertEqual(recover_stuck(store), 0)

    def test_compensation_restores_each_balance_exactly(self):
        store = make_store(stock=7, price=450, balance=5000)
        svc = CheckoutService(store)
        order = svc.checkout("o1", "sku-flash", 3, "acct-00", "cpn-2")
        self.assertEqual(order["total"], 1150)
        store.sagas["o1"]["state"] = "pending"
        self.assertEqual(recover_stuck(store), 1)
        self.assertEqual(store.skus["sku-flash"][0], 7)
        self.assertEqual(store.accounts["acct-00"][0], 5000)
        self.assertIsNone(store.coupons["cpn-2"][1])
        self.assertEqual(store.outbox[-1]["type"], "saga_compensated")
        self.assertTrue(reconcile(store)["ok"])

    def test_completed_sagas_are_left_alone(self):
        store = make_store()
        CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00")
        before = state_of(store)
        self.assertEqual(recover_stuck(store), 0)
        self.assertEqual(state_of(store), before)

    def test_relay_clears_flags_and_returns_sink_values(self):
        store = make_store()
        svc = CheckoutService(store)
        for i in range(3):
            svc.checkout("o%d" % i, "sku-side", 1, "acct-%02d" % i)
        store.outbox[0]["stalled"] = True
        store.outbox[2]["stalled"] = True
        sink = []
        delivered = relay(store, sink)
        self.assertEqual(delivered, [1, 2, 3])
        self.assertEqual(sink, delivered)
        self.assertTrue(all(e["relayed"] and not e["stalled"]
                            for e in store.outbox))
        self.assertEqual(relay(store, sink), [])
        self.assertEqual(sink, [1, 2, 3])

    def test_tampered_chain_delivers_nothing(self):
        store = make_store()
        CheckoutService(store).checkout("o1", "sku-flash", 1, "acct-00")
        store.outbox[0]["payload"]["total"] = 1
        sink = []
        with self.assertRaises(CheckoutError) as ctx:
            relay(store, sink)
        self.assertEqual(ctx.exception.code, "chain_broken")
        self.assertEqual(sink, [])
        self.assertFalse(store.outbox[0]["relayed"])


class TestConcurrencyEdges(unittest.TestCase):
    def test_parallel_distinct_skus_all_succeed(self):
        store = Store()
        for i in range(16):
            store.add_sku("sku-%02d" % i, 1, 100)
            store.add_account("acct-%02d" % i, 1000)
        svc = CheckoutService(store)
        errors = []

        def buy(i):
            try:
                svc.checkout("o-%02d" % i, "sku-%02d" % i, 1,
                             "acct-%02d" % i)
            except CheckoutError as exc:
                errors.append(exc.code)

        threads = [threading.Thread(target=buy, args=(i,))
                   for i in range(16)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertEqual(errors, [])
        self.assertEqual(len(store.orders), 16)
        self.assertTrue(store.verify_chain())

    def test_coupon_race_grants_discount_once(self):
        store = make_store(stock=50, price=500)
        svc = CheckoutService(store)
        outcomes = []

        def buy(i):
            try:
                order = svc.checkout("c-%02d" % i, "sku-flash", 1,
                                     "acct-%02d" % i, "cpn-1")
                outcomes.append(order["total"])
            except CheckoutError as exc:
                outcomes.append(exc.code)

        threads = [threading.Thread(target=buy, args=(i,))
                   for i in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertEqual(outcomes.count(300), 1)
        self.assertEqual(outcomes.count("coupon_unavailable"), 11)
        self.assertTrue(reconcile(store)["ok"])


if __name__ == "__main__":
    unittest.main()
