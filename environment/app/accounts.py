"""Wallet read models and balance projections for shopper accounts.

Balances live on the store rows. This module derives statements and
spending summaries from orders and payments without mutating anything.
"""


def account_view(store, account_id):
    row = store.accounts.get(account_id)
    if row is None:
        return None
    balance, initial = row
    return {
        "account_id": account_id,
        "balance_cents": balance,
        "initial_cents": initial,
        "spent_cents": initial - balance,
    }


def orders_for_account(store, account_id):
    owned = [order for order in store.orders.values()
             if order["account_id"] == account_id]
    owned.sort(key=lambda order: order["order_id"])
    return owned


def statement(store, account_id):
    view = account_view(store, account_id)
    if view is None:
        return None
    lines = []
    running = view["initial_cents"]
    for order in orders_for_account(store, account_id):
        if order["status"] == "compensated":
            lines.append({
                "order_id": order["order_id"],
                "kind": "compensated",
                "amount_cents": 0,
                "balance_after_cents": running,
            })
            continue
        running -= order["total"]
        lines.append({
            "order_id": order["order_id"],
            "kind": "checkout",
            "amount_cents": -order["total"],
            "balance_after_cents": running,
        })
    view["lines"] = lines
    view["projected_balance_cents"] = running
    return view


def top_spenders(store, count=10):
    totals = {}
    for order in store.orders.values():
        if order["status"] == "compensated":
            continue
        totals[order["account_id"]] = (
            totals.get(order["account_id"], 0) + order["total"])
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return [{"account_id": acct, "spent_cents": total}
            for acct, total in ranked[:count]]


def dormant_accounts(store):
    active = {order["account_id"] for order in store.orders.values()}
    return sorted(acct for acct in store.accounts if acct not in active)


def balance_distribution(store):
    buckets = {"empty": 0, "small": 0, "medium": 0, "large": 0}
    for balance, _initial in store.accounts.values():
        if balance <= 0:
            buckets["empty"] += 1
        elif balance < 10000:
            buckets["small"] += 1
        elif balance < 100000:
            buckets["medium"] += 1
        else:
            buckets["large"] += 1
    return buckets


def total_wallet_cents(store):
    return sum(row[0] for row in store.accounts.values())


def total_initial_cents(store):
    return sum(row[1] for row in store.accounts.values())


def accounts_below(store, threshold_cents):
    return sorted(acct for acct, row in store.accounts.items()
                  if row[0] < threshold_cents)
