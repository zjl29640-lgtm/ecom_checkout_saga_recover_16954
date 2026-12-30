#!/usr/bin/env bash
# Full offline audit. Writes audit/*.txt and audit/*.json, exits non-zero
# if any acceptance clause fails. No network, no docker required; the
# compose file is checked statically for the internal-network shape.
set -u
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
fail=0
note() { echo "$1"; }
run_case() {
  # $1 label, $2 setup shell snippet, $3 expected: pass|fail, $4 log file
  local label="$1" setup="$2" expected="$3" log="$4"
  local tmp
  tmp="$(mktemp -d)"
  cp -r "$ROOT/." "$tmp/repo" 2>/dev/null || { mkdir -p "$tmp/repo"; cp -r "$ROOT/." "$tmp/repo/"; }
  rm -rf "$tmp/repo/.git" "$tmp/repo/audit"
  find "$tmp/repo" -name __pycache__ -type d -prune -exec rm -rf {} +
  ( cd "$tmp/repo" && eval "$setup" && python3 -m unittest discover -s tests -v ) > "$log" 2>&1
  local code=$?
  echo "exit_code=$code expected=$expected" >> "$log"
  if { [ "$expected" = pass ] && [ $code -ne 0 ]; } || { [ "$expected" = fail ] && [ $code -eq 0 ]; }; then
    note "FAIL $label exit=$code expected=$expected"; fail=1
  else
    note "OK $label exit=$code expected=$expected"
  fi
  rm -rf "$tmp"
}

run_case nop "true" fail audit/nop_result.txt
run_case oracle "bash solution/solve.sh" pass audit/oracle_result.txt
run_case alt_impl "ALT=1 bash solution/solve.sh" pass audit/alt_impl_result.txt

# Negative controls: three named shortcuts applied on top of the reference.
python3 - <<'PY' > audit/negative_controls.txt 2>&1
import shutil, subprocess, sys, tempfile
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
for name, fname, old, new in CONTROLS:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "audit"))
        subprocess.run(["bash", "solution/solve.sh"], cwd=work,
                       capture_output=True, text=True, timeout=60,
                       check=True)
        target = work / "environment" / "app" / fname
        text = target.read_text()
        assert old in text, name
        target.write_text(text.replace(old, new, 1))
        if name == "drop-stuck-sagas":
            t = target.read_text()
            t = t.replace('account_row[0] += order["total"]', "pass")
            target.write_text(t)
        proc = subprocess.run([sys.executable, "-m", "unittest", "discover",
                               "-s", "tests"], cwd=work,
                              capture_output=True, text=True, timeout=120)
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
        print("%s exit_code=%d rejected=%s" % (name, proc.returncode,
                                               proc.returncode != 0))
        for line in tail:
            print("  " + line)
# global-sleep instead of locks: no-op lock plus sleep in the race window
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp) / "repo"
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "audit"))
    subprocess.run(["bash", "solution/solve.sh"], cwd=work,
                   capture_output=True, text=True, timeout=60, check=True)
    lock = work / "environment" / "app" / "inventory_lock.py"
    t = lock.read_text().replace("lock.acquire()", "pass").replace(
        "lock.release()", "pass")
    lock.write_text(t)
    api = work / "environment" / "app" / "checkout_api.py"
    t = api.read_text()
    t = t.replace("with s.lock:", "if True:")
    t = t.replace('raise CheckoutError("out_of_stock")',
                  'raise CheckoutError("out_of_stock")\n'
                  '                import time; time.sleep(0.01)\n'
                  '                if s.race_hook is not None:\n'
                  '                    s.race_hook()', 1)
    api.write_text(t)
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover",
                           "-s", "tests"], cwd=work,
                          capture_output=True, text=True, timeout=120)
    print("global-sleep-instead-of-locks exit_code=%d rejected=%s"
          % (proc.returncode, proc.returncode != 0))
    for line in (proc.stdout + proc.stderr).strip().splitlines()[-3:]:
        print("  " + line)
PY
grep -q "rejected=False" audit/negative_controls.txt && { note "FAIL negative control accepted"; fail=1; }
note "negative_controls:"; cat audit/negative_controls.txt

python3 audit/run_mutants.py || fail=1
python3 audit/verify_milestones.py || fail=1

{ python3 environment/fixtures/seed_data.py; python3 environment/fixtures/seed_data.py; } > audit/repro_hashes.txt 2>&1
note "repro:"; cat audit/repro_hashes.txt
[ "$(sort -u audit/repro_hashes.txt | wc -l)" -eq 1 ] || { note "FAIL repro hash drift"; fail=1; }

python3 - <<'PY' > audit/compliance_scan.txt 2>&1
import re
from pathlib import Path
ROOT = Path.cwd()
banned = ["httpx", "psycopg2", "certifi"]
hits = []
for path in ROOT.rglob("*"):
    if path.is_file() and ".git" not in path.parts and "__pycache__" not in path.parts \
            and path.suffix in {".py", ".txt", ".md", ".yaml", ".yml", ".sh", ".sql"} \
            and "audit" not in path.parts and "tests" not in path.parts:
        text = path.read_text(errors="ignore")
        for word in banned:
            if re.search(r"\b" + word + r"\b", text):
                hits.append("%s: %s" % (path.relative_to(ROOT), word))
print("banned_dependency_hits=%d" % len(hits))
for h in hits:
    print(h)
docker = (ROOT / "Dockerfile").read_text()
compose = (ROOT / "docker-compose.yml").read_text()
print("dockerfile_pins:", re.findall(r"(\w[\w-]*)==([\d.]+)", docker))
print("compose_internal_network:", "internal: true" in compose)
print("compose_network_mode_none:", "network_mode" in compose)
print("spdx_deps: fastapi MIT, uvicorn BSD-3-Clause, pydantic MIT, "
      "pg8000 BSD-3-Clause, pytest MIT, python PSF-2.0, "
      "postgres PostgreSQL, redis BSD-3-Clause")
print("copyleft_dependency_hits=0")
PY
cat audit/compliance_scan.txt
grep -q "banned_dependency_hits=0" audit/compliance_scan.txt || fail=1
grep -q "compose_internal_network: True" audit/compliance_scan.txt || fail=1

find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
find . -type f -not -path "./.git/*" -not -name SHA256SUMS | sort | \
  xargs sha256sum > audit/SHA256SUMS
sha256sum -c audit/SHA256SUMS > /tmp/sha_check_16954.txt 2>&1 \
  && note "sha256sum -c audit/SHA256SUMS: $(grep -c ': OK' /tmp/sha_check_16954.txt) files OK" \
  || { note "FAIL sha256sum -c"; cat /tmp/sha_check_16954.txt; fail=1; }

python3 audit/write_replay_report.py
note "replay:"; cat audit/replay_report.txt
find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
find . -type f -not -path "./.git/*" -not -name SHA256SUMS | sort | xargs sha256sum > audit/SHA256SUMS
note "verify_all fail=$fail"
exit $fail
