"""Saga tracking and recovery sweep for interrupted checkouts.

Checkout writes a saga row beside each order. The sweep walks rows
left in the pending state, closes them out and records an outbox event
so downstream consumers can follow the outcome.
"""
from .inventory_lock import acquire


def saga_view(store, order_id):
    saga = store.sagas.get(order_id)
    return dict(saga) if saga is not None else None


def recover_stuck(store):
    recovered = 0
    for order_id in sorted(store.sagas):
        saga = store.sagas[order_id]
        if saga["state"] != "pending":
            continue
        order = store.orders.get(order_id)
        if order is None:
            saga["state"] = "compensated"
            recovered += 1
            continue
        keys = [("account", order["account_id"]), ("sku", order["sku_id"])]
        if order["coupon_id"]:
            keys.append(("coupon", order["coupon_id"]))
        with acquire(store, keys):
            with store.lock:
                if saga["state"] != "pending":
                    continue
                sku_row = store.skus.get(order["sku_id"])
                if sku_row is not None:
                    sku_row[0] += order["qty"]
                account_row = store.accounts.get(order["account_id"])
                if account_row is not None:
                    account_row[0] += order["total"]
                if order["coupon_id"]:
                    coupon_row = store.coupons.get(order["coupon_id"])
                    if coupon_row is not None:
                        coupon_row[1] = None
                order["status"] = "compensated"
                saga["state"] = "compensated"
                store.append_outbox("saga_compensated",
                                    {"order_id": order_id,
                                     "total": order["total"]})
                recovered += 1
    return recovered
