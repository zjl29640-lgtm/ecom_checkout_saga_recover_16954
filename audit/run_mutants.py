#!/usr/bin/env python3
"""Semantic mutants of the reference solution. Each mutant is one small
meaning-changing edit; it is detected when the verifier suite fails on it.
Writes audit/mutation_report.json. Standard library only."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MUTANTS = [
    ("checkout_api.py", "if sku[0] < qty:", "if sku[0] <= qty:"),
    ("checkout_api.py", "sku[0] -= qty", "sku[0] -= qty - 1"),
    ("checkout_api.py", "acct[0] -= total", "acct[0] -= total - 1"),
    ("checkout_api.py", "sku[2] * qty - discount", "sku[2] * qty + discount"),
    ("checkout_api.py", "total = max(0,", "total = max(-10**9,"),
    ("checkout_api.py", "coupon[1] = order_id", "coupon[1] = None"),
    ("checkout_api.py", "if acct[0] < total:", "if acct[0] < 0:"),
    ("checkout_api.py", "if qty <= 0:", "if qty < 0:"),
    ("checkout_api.py", "if order_id in s.orders:", "if False:"),
    ("checkout_api.py", "if coupon is None or coupon[1] is not None:",
     "if coupon is None:"),
    ("checkout_api.py", '"state": "completed"', '"state": "pending"'),
    ("inventory_lock.py", 'RANK = {"sku": 0, "coupon": 1, "account": 2}',
     'RANK = {"sku": 2, "coupon": 1, "account": 0}'),
    ("inventory_lock.py", "return sorted(keys, key=",
     "return sorted(keys, reverse=True, key="),
    ("inventory_lock.py", "str(k[1])", "''"),
    ("saga_orchestrator.py", 'store.skus[order["sku_id"]][0] += order["qty"]',
     'store.skus[order["sku_id"]][0] += order["qty"] - 1'),
    ("saga_orchestrator.py",
     'store.accounts[order["account_id"]][0] += order["total"]',
     'store.accounts[order["account_id"]][0] += order["total"] - 1'),
    ("saga_orchestrator.py", 'store.coupons[order["coupon_id"]][1] = None',
     "pass"),
    ("saga_orchestrator.py", "recovered += 1\n    return recovered",
     "recovered += 0\n    return recovered"),
    ("saga_orchestrator.py", 'if saga["state"] != "pending":\n            continue',
     'if saga["state"] == "pending":\n            continue'),
    ("payment_webhook.py", "if provider_tx_id in store.payments:",
     "if False:"),
    ("payment_webhook.py", 'order["paid_amount"] += amount_cents',
     'order["paid_amount"] += amount_cents + 1'),
    ("payment_webhook.py", 'if amount_cents != order["total"]:',
     'if amount_cents == order["total"]:'),
    ("payment_webhook.py", 'return {"status": "duplicate"',
     'return {"status": "captured"'),
    ("payment_webhook.py", "store.payments[provider_tx_id] = {",
     'store.payments[provider_tx_id + "x"] = {'),
    ("outbox_relay.py", 'if event["relayed"]:\n                continue',
     'if event["relayed"] or event["stalled"]:\n                continue'),
    ("outbox_relay.py", 'sorted(store.outbox, key=lambda e: e["seq"])',
     'sorted(store.outbox, key=lambda e: e["seq"], reverse=True)'),
    ("outbox_relay.py", 'event["relayed"] = True', 'event["relayed"] = False'),
    ("outbox_relay.py", "if not store.verify_chain():", "if False:"),
    ("store.py", "enumerate(self.outbox, start=1)",
     "enumerate(self.outbox, start=0)"),
    ("store.py", "self.seq += 1", "self.seq += 2"),
    ("store.py", 'prev = self.outbox[-1]["hash"] if self.outbox else "0" * 64',
     'prev = "0" * 64'),
]


def run_one(index, filename, old, new):
    with tempfile.TemporaryDirectory(prefix="mutant16954_") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "audit"))
        for src in (work / "solution" / "reference" / "app").glob("*.py"):
            shutil.copy(src, work / "environment" / "app" / src.name)
        target = work / "environment" / "app" / filename
        text = target.read_text()
        if old not in text:
            return {"id": index, "file": filename, "edit": old,
                    "status": "not_applied"}
        target.write_text(text.replace(old, new, 1))
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=work, capture_output=True, text=True, timeout=120)
        return {"id": index, "file": filename, "edit": old,
                "status": "detected" if proc.returncode != 0 else "survived",
                "exit_code": proc.returncode}


def main():
    results = [run_one(i + 1, f, old, new)
               for i, (f, old, new) in enumerate(MUTANTS)]
    detected = sum(1 for r in results if r["status"] == "detected")
    report = {"mutants_total": len(results), "detected": detected,
              "detection_rate": round(detected / len(results), 4), "results": results}
    out = ROOT / "audit" / "mutation_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print("mutants=%d detected=%d detection_rate=%.4f"
          % (len(results), detected, report["detection_rate"]))
    for r in results:
        if r["status"] != "detected":
            print("SURVIVED", r["id"], r["file"], r["edit"])
    return 0 if report["detection_rate"] >= 0.85 else 1


if __name__ == "__main__":
    sys.exit(main())
