"""Shared in-memory store for the checkout hub.

Rows mirror the Postgres tables in environment/db/schema.sql. Sku rows
are [available, initial, price_cents], account rows are
[balance_cents, initial_cents] and coupon rows are
[discount_cents, used_by_order_id]. Orders, sagas and payments are
dictionaries keyed by their identifiers, and the outbox is an ordered
list of hash chained event dictionaries.
"""
import hashlib
import json
import threading


class CheckoutError(Exception):
    """Business rejection carrying a stable machine readable code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Store:
    def __init__(self):
        self.lock = threading.RLock()
        self.skus = {}
        self.accounts = {}
        self.coupons = {}
        self.orders = {}
        self.sagas = {}
        self.payments = {}
        self.outbox = []
        self.lock_trace = []
        self.resource_locks = {}
        self.race_hook = None
        self.seq = 0

    def add_sku(self, sku_id, available, price_cents):
        self.skus[sku_id] = [available, available, price_cents]

    def add_account(self, account_id, balance_cents):
        self.accounts[account_id] = [balance_cents, balance_cents]

    def add_coupon(self, coupon_id, discount_cents):
        self.coupons[coupon_id] = [discount_cents, None]

    def append_outbox(self, event_type, payload):
        self.seq += 1
        prev = self.outbox[-1]["hash"] if self.outbox else "0" * 64
        body = json.dumps(
            {"seq": self.seq, "type": event_type, "payload": payload},
            sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256((prev + body).encode()).hexdigest()
        event = {"seq": self.seq, "type": event_type, "payload": payload,
                 "prev_hash": prev, "hash": digest,
                 "relayed": False, "stalled": False}
        self.outbox.append(event)
        return event

    def verify_chain(self):
        prev = "0" * 64
        for expected, event in enumerate(self.outbox, start=1):
            if event["seq"] != expected or event["prev_hash"] != prev:
                return False
            body = json.dumps(
                {"seq": event["seq"], "type": event["type"],
                 "payload": event["payload"]},
                sort_keys=True, separators=(",", ":"))
            if hashlib.sha256((prev + body).encode()).hexdigest() != event["hash"]:
                return False
            prev = event["hash"]
        return True

    def snapshot_hash(self):
        canon = {
            "skus": {k: v[0] for k, v in sorted(self.skus.items())},
            "accounts": {k: v[0] for k, v in sorted(self.accounts.items())},
            "coupons": {k: v[1] for k, v in sorted(self.coupons.items())},
            "orders": {k: [v["status"], v["total"], v["paid_amount"]]
                       for k, v in sorted(self.orders.items())},
            "outbox_tail": self.outbox[-1]["hash"] if self.outbox else None,
            "outbox_len": len(self.outbox),
        }
        blob = json.dumps(canon, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode()).hexdigest()

    def counts(self):
        return {
            "skus": len(self.skus),
            "accounts": len(self.accounts),
            "coupons": len(self.coupons),
            "orders": len(self.orders),
            "sagas": len(self.sagas),
            "payments": len(self.payments),
            "outbox": len(self.outbox),
        }

    def get_order(self, order_id):
        order = self.orders.get(order_id)
        return dict(order) if order is not None else None

    def pending_sagas(self):
        return sorted(order_id for order_id, saga in self.sagas.items()
                      if saga["state"] == "pending")

    def unrelayed_events(self):
        return [event for event in self.outbox if not event["relayed"]]

    def clear_lock_trace(self):
        del self.lock_trace[:]
