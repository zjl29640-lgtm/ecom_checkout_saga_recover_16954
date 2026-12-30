"""Checkout service and the optional HTTP surface.

A checkout reserves stock, applies an optional coupon, debits the
shopper wallet and records the order, its saga row and an outbox event.
The FastAPI application is built lazily so the core service runs on the
standard library alone.
"""
from .inventory_lock import acquire
from .money import compute_total
from .store import CheckoutError


class CheckoutService:
    def __init__(self, store):
        self.store = store

    def quote(self, sku_id, qty, coupon_id=None):
        s = self.store
        sku = s.skus.get(sku_id)
        if sku is None:
            raise CheckoutError("not_found")
        discount = 0
        if coupon_id:
            coupon = s.coupons.get(coupon_id)
            if coupon is None or coupon[1] is not None:
                raise CheckoutError("coupon_unavailable")
            discount = coupon[0]
        return {
            "sku_id": sku_id,
            "qty": qty,
            "unit_price_cents": sku[2],
            "discount_cents": discount,
            "total_cents": compute_total(sku[2], qty, discount),
            "available": sku[0],
        }

    def checkout(self, order_id, sku_id, qty, account_id, coupon_id=None):
        from .transaction_engine import place_order

        return place_order(self.store, order_id, sku_id, qty,
                           account_id, coupon_id)


def create_app(store):
    """Build the FastAPI application for the compose deployment."""
    from fastapi import FastAPI
    from pydantic import BaseModel

    from . import health, reporting

    class CheckoutIn(BaseModel):
        order_id: str
        sku_id: str
        qty: int
        account_id: str
        coupon_id: str | None = None

    app = FastAPI(title="checkout-hub")
    service = CheckoutService(store)

    @app.post("/checkout")
    def checkout(body: CheckoutIn):
        try:
            return service.checkout(body.order_id, body.sku_id, body.qty,
                                    body.account_id, body.coupon_id)
        except CheckoutError as exc:
            return {"error": exc.code}

    @app.get("/health")
    def health_view():
        return health.liveness(store)

    @app.get("/ready")
    def readiness_view():
        return health.readiness(store)

    @app.get("/report")
    def report_view():
        return reporting.sale_report(store)

    return app
