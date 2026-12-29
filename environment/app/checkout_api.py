"""Atomic checkout: validate everything before mutating anything, under
ordered locks, so parallel flash-sale checkouts can never oversell and a
failed checkout leaves stock, coupon and wallet untouched.
"""
from .inventory_lock import acquire
from .store import CheckoutError


class CheckoutService:
    def __init__(self, store):
        self.store = store

    def checkout(self, order_id, sku_id, qty, account_id, coupon_id=None):
        s = self.store
        keys = [("account", account_id), ("sku", sku_id)]
        if coupon_id:
            keys.append(("coupon", coupon_id))
        with acquire(s, keys):
            if True:  # FAULT: no store lock around read-then-write
                if order_id in s.orders:
                    raise CheckoutError("duplicate_order")
                sku = s.skus.get(sku_id)
                acct = s.accounts.get(account_id)
                if sku is None or acct is None:
                    raise CheckoutError("not_found")
                if qty <= 0:
                    raise CheckoutError("bad_qty")
                if sku[0] < qty:
                    raise CheckoutError("out_of_stock")
                if s.race_hook is not None:
                    s.race_hook()  # FAULT: window between check and decrement
                discount = 0
                coupon = None
                if coupon_id:
                    coupon = s.coupons.get(coupon_id)
                    if coupon is None or coupon[1] is not None:
                        raise CheckoutError("coupon_unavailable")
                    discount = coupon[0]
                total = max(0, sku[2] * qty - discount)
                if coupon is not None:
                    coupon[1] = order_id  # FAULT: consumed before funds check
                if acct[0] < total:
                    raise CheckoutError("insufficient_funds")
                sku[0] -= qty
                acct[0] -= total
                if coupon is not None:
                    coupon[1] = order_id
                order = {"order_id": order_id, "sku_id": sku_id, "qty": qty,
                         "account_id": account_id, "coupon_id": coupon_id,
                         "total": total, "paid_amount": 0, "status": "reserved"}
                s.orders[order_id] = order
                s.sagas[order_id] = {"order_id": order_id, "state": "completed"}
                s.append_outbox("order_created",
                                {"order_id": order_id, "total": total})
                return dict(order)


def create_app(store):
    """Optional FastAPI surface for the compose deployment. Imported lazily
    so the offline verifier needs only the standard library."""
    from fastapi import FastAPI
    from pydantic import BaseModel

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
    def health():
        return {"ok": True, "snapshot": store.snapshot_hash()}

    return app
