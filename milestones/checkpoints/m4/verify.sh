#!/bin/sh
set -u
export PYTHONDONTWRITEBYTECODE=1
script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$script_dir/../../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/repo"
cp -r "$repo_root/." "$tmp/repo/"
rm -rf "$tmp/repo/.git" "$tmp/repo/audit"
find "$tmp/repo" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
cd "$tmp/repo" || exit 1
bash solution/solve.sh > "$tmp/setup.log" 2>&1
setup_code=$?
if [ "$setup_code" -ne 0 ]; then cat "$tmp/setup.log"; exit 1; fi
python3 -B -m unittest discover -s tests -k test_c4_stuck_saga > "$tmp/check0.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check0.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check0.log" || true
python3 -B -m unittest discover -s tests -k test_c6 > "$tmp/check1.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check1.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check1.log" || true
python3 -B -m unittest discover -s tests -k test_c8_ledger > "$tmp/check2.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check2.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check2.log" || true
python3 -B -m unittest discover -s tests -k test_ghost_saga > "$tmp/check3.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check3.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check3.log" || true
python3 -B -m unittest discover -s tests -k test_compensation_restores > "$tmp/check4.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check4.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check4.log" || true
echo "checkpoint M4 ok"
