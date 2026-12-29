"""Deterministic synthetic fixture, seed 816954. No real shoppers, gateways
or warehouses: 120 SKUs, 400 accounts, 200 coupons, 3600 historical outbox
events forming one continuous SHA-256 hash chain."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.store import Store  # noqa: E402

SEED = 816954


def build_store(seed=SEED):
    rng = random.Random(seed)
    store = Store()
    for i in range(120):
        store.add_sku("sku-%03d" % i, rng.randint(5, 200), rng.randint(199, 9999))
    for i in range(400):
        store.add_account("acct-%03d" % i, rng.randint(1000, 200000))
    for i in range(200):
        store.add_coupon("cpn-%03d" % i, rng.randint(100, 3000))
    for i in range(3600):
        store.append_outbox("historical_order", {
            "order_id": "hist-%04d" % i,
            "sku_id": "sku-%03d" % rng.randrange(120),
            "account_id": "acct-%03d" % rng.randrange(400),
            "total": rng.randint(199, 9999)})
    return store


if __name__ == "__main__":
    s = build_store()
    print("skus=%d accounts=%d coupons=%d events=%d chain_ok=%s snapshot=%s"
          % (len(s.skus), len(s.accounts), len(s.coupons), len(s.outbox),
             s.verify_chain(), s.snapshot_hash()))
