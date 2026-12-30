"""Live integration checks against real Postgres, Redis and HTTP.

These checks run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, for
example inside the compose verify service or against locally started
PostgreSQL and Redis processes. They talk to the database with the
native pg8000 driver, to the cache with redis-py, and to the api
service with urllib over real TCP. Offline runs skip the class.
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8080")


def http_json(method, path, body=None):
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        API_BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class TestLiveIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis

        cls.pg8000 = pg8000
        cls.redis_module = redis
        cls.suffix = uuid.uuid4().hex[:10]

    def pg_connect(self):
        return self.pg8000.dbapi.connect(
            host=os.environ["PGHOST"],
            port=int(os.environ.get("PGPORT", "5432")),
            database=os.environ.get("PGDATABASE", "checkout"),
            user=os.environ.get("PGUSER", "checkout"),
            password=os.environ.get("PGPASSWORD", "checkout"),
            timeout=10)

    def redis_client(self):
        return self.redis_module.Redis(
            host=os.environ["REDIS_HOST"],
            port=int(os.environ.get("REDIS_PORT", "6379")),
            decode_responses=True, socket_timeout=10)

    def pg_one(self, sql, params=()):
        conn = self.pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                return cursor.fetchone()
            finally:
                cursor.close()
        finally:
            conn.close()

    def seed(self, tag, stock=10, price=500, balance=100000,
             discount=200):
        ids = {
            "sku_id": "live-sku-%s-%s" % (tag, self.suffix),
            "account_id": "live-acct-%s-%s" % (tag, self.suffix),
            "coupon_id": "live-cpn-%s-%s" % (tag, self.suffix),
        }
        status, body = http_json("POST", "/seed", dict(
            ids, stock=stock, price_cents=price,
            balance_cents=balance, discount_cents=discount))
        self.assertEqual(status, 200, body)
        return ids

    def checkout(self, order_id, ids, qty=1, coupon=True, account=None):
        return http_json("POST", "/checkout", {
            "order_id": order_id,
            "sku_id": ids["sku_id"],
            "qty": qty,
            "account_id": account or ids["account_id"],
            "coupon_id": ids["coupon_id"] if coupon else None,
        })

    def state(self):
        status, body = http_json("GET", "/state")
        self.assertEqual(status, 200, body)
        return body

    def test_a_health_schema_and_cache_command_growth(self):
        status, body = http_json("GET", "/health")
        self.assertEqual(status, 200, body)
        self.assertTrue(body["ok"], body)
        self.assertIs(body["postgres"], True)
        self.assertIs(body["redis"], True)
        row = self.pg_one("SELECT 1")
        self.assertEqual(row[0], 1)
        tables = self.pg_one(
            "SELECT COUNT(*) FROM information_schema.tables"
            " WHERE table_schema = 'public' AND table_name IN"
            " ('skus', 'accounts', 'coupons', 'orders', 'sagas',"
            " 'payments', 'outbox')")
        self.assertEqual(tables[0], 7)
        columns = self.pg_one(
            "SELECT COUNT(*) FROM information_schema.columns"
            " WHERE table_name = 'orders' AND column_name IN"
            " ('order_id', 'sku_id', 'account_id', 'coupon_id', 'qty',"
            " 'total_cents', 'paid_amount_cents', 'status')")
        self.assertEqual(columns[0], 8)
        client = self.redis_client()
        try:
            self.assertTrue(client.ping())
            before = client.info("stats")["total_commands_processed"]
            ids = self.seed("growth")
            status, order = self.checkout(
                "live-ord-growth-%s" % self.suffix, ids)
            self.assertEqual(status, 200, order)
            after = client.info("stats")["total_commands_processed"]
            self.assertGreater(after - before, 3)
        finally:
            client.close()

    def test_b_checkout_persists_to_postgres_and_redis(self):
        ids = self.seed("persist", stock=7, price=500, discount=200)
        order_id = "live-ord-persist-%s" % self.suffix
        status, order = self.checkout(order_id, ids, qty=2)
        self.assertEqual(status, 200, order)
        self.assertEqual(order["total"], 800)
        row = self.pg_one(
            "SELECT sku_id, account_id, coupon_id, qty, total_cents,"
            " paid_amount_cents, status FROM orders WHERE order_id = %s",
            (order_id,))
        self.assertIsNotNone(row)
        self.assertEqual(row[3], 2)
        self.assertEqual(row[4], 800)
        self.assertEqual(row[6], "reserved")
        sku = self.pg_one(
            "SELECT available_qty FROM skus WHERE sku_id = %s",
            (ids["sku_id"],))
        self.assertEqual(sku[0], 5)
        account = self.pg_one(
            "SELECT balance_cents FROM accounts WHERE account_id = %s",
            (ids["account_id"],))
        self.assertEqual(account[0], 100000 - 800)
        coupon = self.pg_one(
            "SELECT used_by_order_id FROM coupons WHERE coupon_id = %s",
            (ids["coupon_id"],))
        self.assertEqual(coupon[0], order_id)
        client = self.redis_client()
        try:
            raw = client.get("checkout:order:" + order_id)
            self.assertIsNotNone(raw)
            self.assertEqual(json.loads(raw)["total"], 800)
            ttl = client.ttl("checkout:order:" + order_id)
            self.assertGreater(ttl, 0)
            self.assertTrue(client.sismember("checkout:orders", order_id))
            stock_raw = client.get("checkout:stock:" + ids["sku_id"])
            self.assertEqual(json.loads(stock_raw)["available"], 5)
        finally:
            client.close()

    def test_c_failed_checkout_is_atomic_over_http(self):
        ids = self.seed("atomic", stock=5, price=500, balance=100)
        status, body = self.checkout(
            "live-ord-poor-%s" % self.suffix, ids)
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"], "insufficient_funds")
        state = self.state()
        self.assertEqual(state["skus"][ids["sku_id"]][0], 5)
        self.assertEqual(state["accounts"][ids["account_id"]][0], 100)
        self.assertIsNone(state["coupons"][ids["coupon_id"]][1])
        rich = "live-acct-rich-%s" % self.suffix
        status, body = http_json("POST", "/seed", {
            "account_id": rich, "balance_cents": 100000})
        self.assertEqual(status, 200, body)
        status, order = self.checkout(
            "live-ord-rich-%s" % self.suffix, ids, account=rich)
        self.assertEqual(status, 200, order)
        self.assertEqual(order["total"], 300)

    def test_d_webhook_replay_captures_once_over_http(self):
        ids = self.seed("webhook")
        order_id = "live-ord-webhook-%s" % self.suffix
        status, order = self.checkout(order_id, ids, coupon=False)
        self.assertEqual(status, 200, order)
        tx_id = "live-tx-%s" % self.suffix
        payload = {"provider_tx_id": tx_id, "order_id": order_id,
                   "amount_cents": order["total"]}
        status, first = http_json("POST", "/webhook", payload)
        self.assertEqual(status, 200, first)
        self.assertEqual(first["status"], "captured")
        for _ in range(3):
            status, replay = http_json("POST", "/webhook", payload)
            self.assertEqual(status, 200, replay)
            self.assertEqual(replay["status"], "duplicate")
        row = self.pg_one(
            "SELECT paid_amount_cents, status FROM orders"
            " WHERE order_id = %s", (order_id,))
        self.assertEqual(row[0], order["total"])
        self.assertEqual(row[1], "paid")
        payments = self.pg_one(
            "SELECT COUNT(*) FROM payments WHERE provider_tx_id = %s",
            (tx_id,))
        self.assertEqual(payments[0], 1)

    def test_e_saga_compensation_restores_over_http(self):
        ids = self.seed("saga", stock=5, price=500)
        order_id = "live-ord-saga-%s" % self.suffix
        status, order = self.checkout(order_id, ids, qty=2)
        self.assertEqual(status, 200, order)
        status, body = http_json(
            "POST", "/admin/saga-pending", {"order_id": order_id})
        self.assertEqual(status, 200, body)
        status, body = http_json("POST", "/recover", {})
        self.assertEqual(status, 200, body)
        self.assertGreaterEqual(body["recovered"], 1)
        state = self.state()
        self.assertEqual(state["skus"][ids["sku_id"]][0], 5)
        self.assertEqual(state["accounts"][ids["account_id"]][0], 100000)
        self.assertIsNone(state["coupons"][ids["coupon_id"]][1])
        self.assertEqual(state["orders"][order_id]["status"],
                         "compensated")
        sku = self.pg_one(
            "SELECT available_qty FROM skus WHERE sku_id = %s",
            (ids["sku_id"],))
        self.assertEqual(sku[0], 5)
        status, body = http_json("POST", "/recover", {})
        self.assertEqual(body["recovered"], 0)

    def test_f_relay_delivers_stalled_events_over_http(self):
        ids = self.seed("relay")
        order_ids = []
        for index in range(2):
            order_id = "live-ord-relay-%d-%s" % (index, self.suffix)
            status, order = self.checkout(
                order_id, ids, coupon=(index == 0))
            self.assertEqual(status, 200, order)
            order_ids.append(order_id)
        state = self.state()
        seqs = [event["seq"] for event in state["outbox"]
                if event["payload"].get("order_id") in order_ids]
        self.assertEqual(len(seqs), 2)
        status, body = http_json(
            "POST", "/admin/outbox-stall", {"seq": seqs[0]})
        self.assertEqual(status, 200, body)
        status, body = http_json("POST", "/relay", {})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["delivered"], sorted(body["delivered"]))
        for seq in seqs:
            self.assertIn(seq, body["delivered"])
        status, body = http_json("POST", "/relay", {})
        self.assertEqual(body["delivered"], [])
        relayed = self.pg_one(
            "SELECT COUNT(*) FROM outbox WHERE seq IN (%s, %s)"
            " AND relayed = TRUE", (seqs[0], seqs[1]))
        self.assertEqual(relayed[0], 2)

    def test_g_lock_trace_order_over_http(self):
        ids = self.seed("locks")
        order_id = "live-ord-locks-%s" % self.suffix
        status, order = self.checkout(order_id, ids)
        self.assertEqual(status, 200, order)
        trace = self.state()["lock_trace"][-3:]
        self.assertEqual([item[0] for item in trace],
                         ["sku", "coupon", "account"])

    def test_h_concurrent_http_checkout_never_oversells(self):
        ids = self.seed("race", stock=5, price=100)
        accounts = []
        for index in range(12):
            account_id = "live-acct-race-%d-%s" % (index, self.suffix)
            status, body = http_json("POST", "/seed", {
                "account_id": account_id, "balance_cents": 100000})
            self.assertEqual(status, 200, body)
            accounts.append(account_id)
        results = []

        def buy(index):
            results.append(self.checkout(
                "live-ord-race-%d-%s" % (index, self.suffix),
                ids, coupon=False, account=accounts[index]))

        threads = [threading.Thread(target=buy, args=(i,))
                   for i in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        ok = [item for item in results if item[0] == 200]
        rejected = [item for item in results if item[0] == 400]
        self.assertEqual(len(ok), 5, results)
        self.assertEqual(len(rejected), 7, results)
        for _status, body in rejected:
            self.assertEqual(body["error"], "out_of_stock")
        sku = self.pg_one(
            "SELECT available_qty FROM skus WHERE sku_id = %s",
            (ids["sku_id"],))
        self.assertEqual(sku[0], 0)


if __name__ == "__main__":
    unittest.main()
