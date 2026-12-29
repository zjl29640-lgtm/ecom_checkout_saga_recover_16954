"""Saga recovery: a stuck pending saga is compensated exactly, restoring
stock, wallet and coupon, never silently dropped. Re-running recovery is a
no-op, so an operator can safely retry it after a crash.
"""
from .inventory_lock import acquire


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
                store.skus[order["sku_id"]][0] += order["qty"]
                store.accounts[order["account_id"]][0] += order["total"]
                if order["coupon_id"]:
                    store.coupons[order["coupon_id"]][1] = None
                order["status"] = "compensated"
                saga["state"] = "compensated"
                store.append_outbox("saga_compensated",
                                    {"order_id": order_id,
                                     "total": order["total"]})
                recovered += 1
    return recovered
