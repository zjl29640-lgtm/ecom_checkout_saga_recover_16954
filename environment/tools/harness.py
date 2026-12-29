"""Small handcrafted scenario store shared by tests and audit scripts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.store import Store  # noqa: E402


def make_store(stock=10, price=500, balance=100000, coupon_discount=200):
    store = Store()
    store.add_sku("sku-flash", stock, price)
    store.add_sku("sku-side", 50, 300)
    for i in range(40):
        store.add_account("acct-%02d" % i, balance)
    store.add_coupon("cpn-1", coupon_discount)
    store.add_coupon("cpn-2", coupon_discount)
    return store
