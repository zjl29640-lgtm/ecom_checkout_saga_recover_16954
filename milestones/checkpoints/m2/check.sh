#!/usr/bin/env bash
set -eu
script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$script_dir/../../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/repo"
cp -r "$repo_root/." "$tmp/repo/"
rm -rf "$tmp/repo/.git" "$tmp/repo/audit"
find "$tmp/repo" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
cd "$tmp/repo"
bash solution/solve.sh
python3 -m unittest discover -s tests -k test_c1_zero_oversell
python3 -m unittest discover -s tests -k test_c2_lock_order
python3 -m unittest discover -s tests -k test_c3
python3 -m unittest discover -s tests -k test_lock_trace_records
echo "checkpoint M2 ok"
