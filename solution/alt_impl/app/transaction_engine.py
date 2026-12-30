"""Single-writer transaction engine for checkout hub mutations.

Every mutating operation is funnelled through this module and runs
under the store-wide lock. Checkout validates a staged snapshot of the
touched rows and only writes back once every check has passed, payment
capture consults the payments registry first, compensation replays the
recorded order figures, and relay drains a sequence ordered queue.
"""
import copy
import heapq

from .store import CheckoutError

_KIND_ORDER = ("sku", "coupon", "account")


def sort_resource_keys(keys):
    def rank_of(item):
        kind, ident = item
        return (_KIND_ORDER.index(kind), str(ident))

    return sorted(keys, key=rank_of)


def _record_trace(store, keys):
    store.lock_trace.extend(sort_resource_keys(keys))


def place_order(store, order_id, sku_id, qty, account_id, coupon_id=None):
    keys = [("account", account_id), ("sku", sku_id)]
    if coupon_id:
        keys.append(("coupon", coupon_id))
    with store.lock:
        _record_trace(store, keys)
        staged_sku = copy.deepcopy(store.skus.get(sku_id))
        staged_account = copy.deepcopy(store.accounts.get(account_id))
        staged_coupon = (copy.deepcopy(store.coupons.get(coupon_id))
                         if coupon_id else None)
        if order_id in store.orders:
            raise CheckoutError("duplicate_order")
        if staged_sku is None or staged_account is None:
            raise CheckoutError("not_found")
        if qty <= 0:
            raise CheckoutError("bad_qty")
        if staged_sku[0] < qty:
            raise CheckoutError("out_of_stock")
        discount = 0
        if coupon_id:
            if staged_coupon is None or staged_coupon[1] is not None:
                raise CheckoutError("coupon_unavailable")
            discount = staged_coupon[0]
        total = staged_sku[2] * qty - discount
        if total < 0:
            total = 0
        if staged_account[0] < total:
            raise CheckoutError("insufficient_funds")
        staged_sku[0] -= qty
        staged_account[0] -= total
        if staged_coupon is not None:
            staged_coupon[1] = order_id
        store.skus[sku_id] = staged_sku
        store.accounts[account_id] = staged_account
        if coupon_id:
            store.coupons[coupon_id] = staged_coupon
        record = {
            "order_id": order_id,
            "sku_id": sku_id,
            "qty": qty,
            "account_id": account_id,
            "coupon_id": coupon_id,
            "total": total,
            "paid_amount": 0,
            "status": "reserved",
        }
        store.orders[order_id] = record
        store.sagas[order_id] = {"order_id": order_id, "state": "completed"}
        store.append_outbox("order_created",
                            {"order_id": order_id, "total": total})
        return dict(record)


def capture_payment(store, provider_tx_id, order_id, amount_cents):
    with store.lock:
        if provider_tx_id in store.payments:
            return {"status": "duplicate", "http": 200,
                    "provider_tx_id": provider_tx_id}
        order = store.orders.get(order_id)
        if order is None:
            raise CheckoutError("not_found")
        if amount_cents != order["total"]:
            raise CheckoutError("amount_mismatch")
        store.payments[provider_tx_id] = {
            "provider_tx_id": provider_tx_id,
            "order_id": order_id,
            "amount": amount_cents,
        }
        order["paid_amount"] = order.get("paid_amount", 0) + amount_cents
        order["status"] = "paid"
        store.append_outbox(
            "payment_captured",
            {"order_id": order_id, "provider_tx_id": provider_tx_id,
             "amount": amount_cents})
        return {"status": "captured", "http": 200,
                "provider_tx_id": provider_tx_id}


def compensate_pending(store):
    with store.lock:
        pending = [oid for oid in sorted(store.sagas)
                   if store.sagas[oid]["state"] == "pending"]
        done = 0
        for order_id in pending:
            saga = store.sagas[order_id]
            order = store.orders.get(order_id)
            if order is None:
                saga["state"] = "compensated"
                done += 1
                continue
            keys = [("account", order["account_id"]),
                    ("sku", order["sku_id"])]
            if order.get("coupon_id"):
                keys.append(("coupon", order["coupon_id"]))
            _record_trace(store, keys)
            if order["sku_id"] in store.skus:
                store.skus[order["sku_id"]][0] += order["qty"]
            if order["account_id"] in store.accounts:
                store.accounts[order["account_id"]][0] += order["total"]
            coupon_id = order.get("coupon_id")
            if coupon_id and coupon_id in store.coupons:
                store.coupons[coupon_id][1] = None
            order["status"] = "compensated"
            saga["state"] = "compensated"
            store.append_outbox("saga_compensated",
                                {"order_id": order_id,
                                 "total": order["total"]})
            done += 1
        return done


def deliver_outbox(store, sink):
    with store.lock:
        if not store.verify_chain():
            raise CheckoutError("chain_broken")
        queue = [(event["seq"], event) for event in store.outbox
                 if not event["relayed"]]
        heapq.heapify(queue)
        delivered = []
        while queue:
            seq, event = heapq.heappop(queue)
            event["stalled"] = False
            event["relayed"] = True
            sink.append(seq)
            delivered.append(seq)
        return delivered
