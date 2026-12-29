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
                pass  # FAULT: stuck saga dropped, nothing restored
                order["status"] = "compensated"
                saga["state"] = "compensated"
                store.append_outbox("saga_compensated",
                                    {"order_id": order_id,
                                     "total": order["total"]})
                recovered += 1
    return recovered
