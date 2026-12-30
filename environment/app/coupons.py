"""Coupon catalogue projections and campaign reporting.

Redemption itself happens inside the checkout flow. Operators use these
helpers to see how much discount a campaign has granted and how many
codes remain in circulation.
"""


def coupon_view(coupon_id, row):
    discount, used_by = row
    return {
        "coupon_id": coupon_id,
        "discount_cents": discount,
        "used_by_order_id": used_by,
        "redeemed": used_by is not None,
    }


def list_coupons(store, redeemed=None):
    views = []
    for coupon_id in sorted(store.coupons):
        view = coupon_view(coupon_id, store.coupons[coupon_id])
        if redeemed is not None and view["redeemed"] != redeemed:
            continue
        views.append(view)
    return views


def campaign_summary(store):
    issued = len(store.coupons)
    redeemed = sum(1 for row in store.coupons.values() if row[1] is not None)
    face_value = sum(row[0] for row in store.coupons.values())
    granted = sum(row[0] for row in store.coupons.values()
                  if row[1] is not None)
    return {
        "issued": issued,
        "redeemed": redeemed,
        "outstanding": issued - redeemed,
        "face_value_cents": face_value,
        "granted_cents": granted,
        "redemption_rate": round(redeemed / issued, 6) if issued else 0.0,
    }


def largest_outstanding(store, count=5):
    views = list_coupons(store, redeemed=False)
    views.sort(key=lambda v: (-v["discount_cents"], v["coupon_id"]))
    return views[:count]


def discount_for_order(store, order):
    coupon_id = order.get("coupon_id")
    if not coupon_id:
        return 0
    row = store.coupons.get(coupon_id)
    return row[0] if row else 0


def effective_discount(store, order):
    sku = store.skus.get(order["sku_id"])
    if sku is None:
        return 0
    gross = sku[2] * order["qty"]
    return max(0, gross - order["total"])


def coupon_tier(discount_cents):
    if discount_cents < 500:
        return "small"
    if discount_cents < 2000:
        return "medium"
    if discount_cents < 5000:
        return "large"
    return "headline"


def tier_counts(store):
    counts = {"small": 0, "medium": 0, "large": 0, "headline": 0}
    for row in store.coupons.values():
        counts[coupon_tier(row[0])] += 1
    return counts


def orders_using_coupons(store):
    return sorted(order["order_id"] for order in store.orders.values()
                  if order.get("coupon_id"))
