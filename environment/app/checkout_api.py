"""Checkout service and the HTTP surface factory.

A checkout reserves stock, applies an optional coupon, debits the
shopper wallet and records the order, its saga row and an outbox event.
The HTTP server is built through the application entry point so the
endpoints execute the live domain modules over real TCP.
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
        s = self.store
        keys = [("account", account_id), ("sku", sku_id)]
        if coupon_id:
            keys.append(("coupon", coupon_id))
        with acquire(s, keys):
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
                s.race_hook()
            discount = 0
            coupon = None
            if coupon_id:
                coupon = s.coupons.get(coupon_id)
                if coupon is None or coupon[1] is not None:
                    raise CheckoutError("coupon_unavailable")
                discount = coupon[0]
            total = max(0, sku[2] * qty - discount)
            if coupon is not None:
                coupon[1] = order_id
            if acct[0] < total:
                raise CheckoutError("insufficient_funds")
            sku[0] -= qty
            acct[0] -= total
            order = {"order_id": order_id, "sku_id": sku_id, "qty": qty,
                     "account_id": account_id, "coupon_id": coupon_id,
                     "total": total, "paid_amount": 0, "status": "reserved"}
            s.orders[order_id] = order
            s.sagas[order_id] = {"order_id": order_id, "state": "completed"}
            s.append_outbox("order_created",
                            {"order_id": order_id, "total": total})
            return dict(order)



def create_app(store, host="127.0.0.1", port=0):
    """Build the ThreadingHTTPServer for this store.

    The entry point injects callbacks that resolve the current
    domain modules at call time. The caller owns serve_forever and
    server_close on the returned server object.
    """
    from . import main as entry_point

    return entry_point.build_server(store, host=host, port=port)
