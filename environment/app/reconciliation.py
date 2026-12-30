"""Ledger reconciliation checks run by operators after a sale event.

Each check recomputes an expected figure from the order and payment
records and compares it with the live rows, returning a plain report
the console can render without further interpretation.
"""


def wallet_check(store):
    debited = sum(initial - balance
                  for balance, initial in store.accounts.values())
    expected = sum(order["total"] for order in store.orders.values()
                   if order["status"] != "compensated")
    return {
        "name": "wallet_debits_match_live_orders",
        "expected_cents": expected,
        "actual_cents": debited,
        "ok": debited == expected,
    }


def stock_check(store):
    rows = []
    ok = True
    for sku_id in sorted(store.skus):
        available, initial, _price = store.skus[sku_id]
        sold = sum(order["qty"] for order in store.orders.values()
                   if order["sku_id"] == sku_id
                   and order["status"] != "compensated")
        expected = initial - sold
        rows.append({
            "sku_id": sku_id,
            "expected_available": expected,
            "actual_available": available,
            "ok": expected == available,
        })
        ok = ok and expected == available
    return {"name": "stock_matches_live_orders", "ok": ok, "skus": rows}


def payment_check(store):
    captured = sum(payment["amount"] for payment in store.payments.values())
    paid = sum(order.get("paid_amount", 0)
               for order in store.orders.values())
    return {
        "name": "captures_match_order_payments",
        "expected_cents": paid,
        "actual_cents": captured,
        "ok": captured == paid,
    }


def relay_check(store):
    relayed = sorted(event["seq"] for event in store.outbox
                     if event["relayed"])
    contiguous = relayed == list(range(1, len(relayed) + 1))
    return {
        "name": "relayed_sequences_contiguous",
        "relayed": relayed,
        "ok": contiguous,
    }


def chain_check(store):
    return {"name": "outbox_hash_chain", "ok": store.verify_chain()}


def coupon_check(store):
    problems = []
    for coupon_id, row in sorted(store.coupons.items()):
        used_by = row[1]
        if used_by is None:
            continue
        order = store.orders.get(used_by)
        if order is None or order.get("coupon_id") != coupon_id:
            problems.append(coupon_id)
        elif order["status"] == "compensated":
            problems.append(coupon_id)
    return {
        "name": "coupon_redemptions_match_orders",
        "problems": problems,
        "ok": not problems,
    }


def reconcile(store):
    checks = [
        wallet_check(store),
        stock_check(store),
        payment_check(store),
        relay_check(store),
        chain_check(store),
        coupon_check(store),
    ]
    return {"ok": all(check["ok"] for check in checks), "checks": checks}
