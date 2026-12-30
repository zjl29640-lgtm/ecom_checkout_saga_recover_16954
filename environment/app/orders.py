"""Order lifecycle vocabulary and aggregate views over placed orders.

Status names are shared with the Postgres schema. The transition table
documents which moves the fulfilment pipeline is allowed to record.
"""

STATUSES = ("reserved", "paid", "compensated", "fulfilled", "cancelled")

TRANSITIONS = {
    "reserved": ("paid", "compensated", "cancelled"),
    "paid": ("fulfilled", "compensated"),
    "compensated": (),
    "fulfilled": (),
    "cancelled": (),
}


def can_transition(current, target):
    return target in TRANSITIONS.get(current, ())


def order_view(order):
    return {
        "order_id": order["order_id"],
        "sku_id": order["sku_id"],
        "qty": order["qty"],
        "account_id": order["account_id"],
        "coupon_id": order.get("coupon_id"),
        "total_cents": order["total"],
        "paid_cents": order.get("paid_amount", 0),
        "outstanding_cents": order["total"] - order.get("paid_amount", 0),
        "status": order["status"],
    }


def list_orders(store, status=None, account_id=None, sku_id=None):
    views = []
    for order_id in sorted(store.orders):
        order = store.orders[order_id]
        if status is not None and order["status"] != status:
            continue
        if account_id is not None and order["account_id"] != account_id:
            continue
        if sku_id is not None and order["sku_id"] != sku_id:
            continue
        views.append(order_view(order))
    return views


def status_counts(store):
    counts = {status: 0 for status in STATUSES}
    for order in store.orders.values():
        counts[order["status"]] = counts.get(order["status"], 0) + 1
    return counts


def revenue_by_sku(store):
    totals = {}
    for order in store.orders.values():
        if order["status"] == "compensated":
            continue
        totals[order["sku_id"]] = totals.get(order["sku_id"], 0) + order["total"]
    return dict(sorted(totals.items()))


def units_by_sku(store):
    totals = {}
    for order in store.orders.values():
        if order["status"] == "compensated":
            continue
        totals[order["sku_id"]] = totals.get(order["sku_id"], 0) + order["qty"]
    return dict(sorted(totals.items()))


def average_order_value(store):
    live = [o["total"] for o in store.orders.values()
            if o["status"] != "compensated"]
    if not live:
        return 0
    return (sum(live) + len(live) // 2) // len(live)


def unpaid_orders(store):
    return [view for view in list_orders(store)
            if view["status"] != "compensated"
            and view["outstanding_cents"] > 0]


def largest_orders(store, count=5):
    views = list_orders(store)
    views.sort(key=lambda v: (-v["total_cents"], v["order_id"]))
    return views[:count]
