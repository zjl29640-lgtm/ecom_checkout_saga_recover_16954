#!/bin/sh
# Full offline audit. Writes audit result files, exits non-zero if any
# acceptance clause fails. Live compose verification is separate:
# docker compose run --rm verify
set -u
export PYTHONDONTWRITEBYTECODE=1
unset PGHOST REDIS_HOST REQUIRE_LIVE_INFRA API_BASE_URL
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"
fail=0

run_case() {
  label="$1"
  setup="$2"
  expected="$3"
  log="$4"
  tmp="$(mktemp -d)"
  mkdir -p "$tmp/repo"
  cp -r "$ROOT/." "$tmp/repo/"
  rm -rf "$tmp/repo/.git" "$tmp/repo/audit"
  find "$tmp/repo" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
  ( cd "$tmp/repo" && eval "$setup" && python3 -B -m unittest discover -s tests -v ) > "$log" 2>&1
  code=$?
  echo "exit_code=$code expected=$expected" >> "$log"
  if [ "$expected" = pass ] && [ "$code" -ne 0 ]; then
    echo "FAIL $label exit=$code expected=$expected"
    fail=1
  elif [ "$expected" = fail ] && [ "$code" -eq 0 ]; then
    echo "FAIL $label exit=$code expected=$expected"
    fail=1
  else
    echo "OK $label exit=$code expected=$expected"
  fi
  rm -rf "$tmp"
}

run_case nop "true" fail audit/nop_result.txt
run_case oracle "bash solution/solve.sh" pass audit/oracle_result.txt
run_case alt_impl "ALT=1 bash solution/solve.sh" pass audit/alt_impl_result.txt

python3 -B - <<'PY' > audit/negative_controls.txt 2>&1
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT = Path.cwd()
CONTROLS = [
    ("drop-stuck-sagas", "saga_orchestrator.py",
     'sku_row[0] += order["qty"]', "pass"),
    ("skip-webhook-dedup", "payment_webhook.py",
     "if provider_tx_id in store.payments:", "if False:"),
    ("skip-stalled-outbox", "outbox_relay.py",
     'if event["relayed"]:', 'if event["relayed"] or event["stalled"]:'),
]
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
for name, fname, old, new in CONTROLS:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "audit"))
        subprocess.run(["bash", "solution/solve.sh"], cwd=work,
                       capture_output=True, text=True, timeout=60,
                       check=True, env=env)
        target = work / "environment" / "app" / fname
        text = target.read_text()
        assert old in text, name
        target.write_text(text.replace(old, new, 1))
        if name == "drop-stuck-sagas":
            t = target.read_text()
            t = t.replace('account_row[0] += order["total"]', "pass")
            target.write_text(t)
        proc = subprocess.run([sys.executable, "-B", "-m", "unittest",
                               "discover", "-s", "tests"], cwd=work,
                              capture_output=True, text=True, timeout=120,
                              env=env)
        print("%s exit_code=%d rejected=%s" % (
            name, proc.returncode, proc.returncode != 0))
PY
neg_code=$?
cat audit/negative_controls.txt
if [ "$neg_code" -ne 0 ]; then fail=1; fi
grep -q "rejected=False" audit/negative_controls.txt && fail=1

python3 -B audit/run_mutants.py > /tmp/mutants_16954.log 2>&1
mut_code=$?
cat /tmp/mutants_16954.log
if [ "$mut_code" -ne 0 ]; then fail=1; fi

python3 -B audit/verify_milestones.py > /tmp/milestones_16954.log 2>&1
ms_code=$?
cat /tmp/milestones_16954.log
if [ "$ms_code" -ne 0 ]; then fail=1; fi

python3 -B environment/fixtures/seed_data.py > audit/repro_hashes.txt 2>&1
seed_code=$?
python3 -B environment/fixtures/seed_data.py >> audit/repro_hashes.txt 2>&1
seed_code2=$?
cat audit/repro_hashes.txt
if [ "$seed_code" -ne 0 ] || [ "$seed_code2" -ne 0 ]; then fail=1; fi
uniq_count="$(sort -u audit/repro_hashes.txt | wc -l)"
if [ "$uniq_count" -ne 1 ]; then
  echo "FAIL repro hash drift"
  fail=1
fi

python3 -B audit/compliance_scan.py --out-dir audit > /tmp/compliance_16954.log 2>&1
comp_code=$?
cat /tmp/compliance_16954.log
if [ "$comp_code" -ne 0 ]; then fail=1; fi

python3 -B audit/write_replay_report.py > /tmp/replay_16954.log 2>&1
replay_code=$?
cat /tmp/replay_16954.log
if [ "$replay_code" -ne 0 ]; then fail=1; fi

find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
find . -type f -not -path "./.git/*" -not -name SHA256SUMS | sort | xargs sha256sum > audit/SHA256SUMS
sha256sum -c audit/SHA256SUMS > /tmp/sha_check_16954.txt 2>&1
sha_code=$?
if [ "$sha_code" -eq 0 ]; then
  ok_count="$(grep -c ': OK' /tmp/sha_check_16954.txt)"
  echo "sha256sum -c audit/SHA256SUMS: $ok_count files OK"
else
  echo "FAIL sha256sum -c"
  cat /tmp/sha_check_16954.txt
  fail=1
fi
echo "verify_all fail=$fail"
exit $fail
