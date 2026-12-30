"""Operator search across orders, accounts, skus and payments.

A single text box in the console searches every identifier space. Hits
are grouped by kind and capped so a broad fragment stays readable.
"""


def _matches(fragment, value):
    return fragment.lower() in str(value).lower()


def search_all(store, fragment, limit_per_kind=10):
    if not fragment:
        return {"orders": [], "accounts": [], "skus": [], "payments": []}
    orders = [order_id for order_id in sorted(store.orders)
              if _matches(fragment, order_id)
              or _matches(fragment, store.orders[order_id]["account_id"])
              or _matches(fragment, store.orders[order_id]["sku_id"])]
    accounts = [acct for acct in sorted(store.accounts)
                if _matches(fragment, acct)]
    skus = [sku for sku in sorted(store.skus) if _matches(fragment, sku)]
    payments = [tx for tx in sorted(store.payments)
                if _matches(fragment, tx)
                or _matches(fragment, store.payments[tx]["order_id"])]
    return {
        "orders": orders[:limit_per_kind],
        "accounts": accounts[:limit_per_kind],
        "skus": skus[:limit_per_kind],
        "payments": payments[:limit_per_kind],
    }


def hit_count(results):
    return sum(len(group) for group in results.values())


def exact_lookup(store, identifier):
    found = []
    if identifier in store.orders:
        found.append("order")
    if identifier in store.accounts:
        found.append("account")
    if identifier in store.skus:
        found.append("sku")
    if identifier in store.coupons:
        found.append("coupon")
    if identifier in store.payments:
        found.append("payment")
    return found
