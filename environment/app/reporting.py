"""Operator reporting over the live store snapshot.

Reports are read-only projections assembled for the sale-event console:
headline counters, payment capture totals and saga state breakdowns.
"""
from . import accounts as account_views
from . import catalog
from . import coupons as coupon_views
from . import events as event_views
from . import orders as order_views


def headline(store):
    live_orders = [o for o in store.orders.values()
                   if o["status"] != "compensated"]
    return {
        "sku_count": len(store.skus),
        "account_count": len(store.accounts),
        "order_count": len(store.orders),
        "live_order_count": len(live_orders),
        "revenue_cents": sum(o["total"] for o in live_orders),
        "captured_cents": sum(p["amount"] for p in store.payments.values()),
        "wallet_cents": account_views.total_wallet_cents(store),
        "outbox_events": len(store.outbox),
        "chain_ok": store.verify_chain(),
    }


def saga_breakdown(store):
    counts = {}
    for saga in store.sagas.values():
        counts[saga["state"]] = counts.get(saga["state"], 0) + 1
    return dict(sorted(counts.items()))


def payment_summary(store):
    captured = sum(p["amount"] for p in store.payments.values())
    orders_paid = sum(1 for o in store.orders.values()
                      if o.get("paid_amount", 0) > 0)
    return {
        "captures": len(store.payments),
        "captured_cents": captured,
        "orders_with_payment": orders_paid,
        "average_capture_cents": (
            captured // len(store.payments) if store.payments else 0),
    }


def sale_report(store):
    return {
        "headline": headline(store),
        "catalogue": catalog.sell_through(store),
        "bands": catalog.band_counts(store),
        "coupons": coupon_views.campaign_summary(store),
        "order_statuses": order_views.status_counts(store),
        "sagas": saga_breakdown(store),
        "payments": payment_summary(store),
        "event_types": event_views.type_counts(store),
        "relay_backlog": event_views.relay_backlog(store),
    }


def render_text_report(store):
    report = sale_report(store)
    head = report["headline"]
    lines = [
        "orders %d live %d revenue_cents %d" % (
            head["order_count"], head["live_order_count"],
            head["revenue_cents"]),
        "captures %d captured_cents %d" % (
            report["payments"]["captures"],
            report["payments"]["captured_cents"]),
        "outbox %d pending %d chain_ok %s" % (
            head["outbox_events"], report["relay_backlog"]["pending"],
            head["chain_ok"]),
    ]
    return "\n".join(lines)
