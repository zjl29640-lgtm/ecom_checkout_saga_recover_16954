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
python3 -B environment/fixtures/seed_data.py > "$tmp/seed.log" 2>&1
seed_code=$?
if [ "$seed_code" -ne 0 ]; then cat "$tmp/seed.log"; exit 1; fi
cat "$tmp/seed.log"
python3 -B -m unittest discover -s tests -k test_c7_seed_parity_816954 > "$tmp/check0.log" 2>&1
code=$?
if [ "$code" -ne 0 ]; then cat "$tmp/check0.log"; exit 1; fi
grep -E "^Ran |^OK" "$tmp/check0.log" || true
python3 -B -m unittest discover -s tests -k test_c1_zero_oversell > "$tmp/gradient.log" 2>&1
gradient_code=$?
echo "checkpoint M1 starting_gradient_exit=$gradient_code"
if [ "$gradient_code" -eq 0 ]; then exit 1; fi
echo "checkpoint M1 ok"
