#!/usr/bin/env bash
set -u
script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$script_dir/../../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/repo"
cp -r "$repo_root/." "$tmp/repo/"
rm -rf "$tmp/repo/.git" "$tmp/repo/audit"
find "$tmp/repo" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
cd "$tmp/repo"
python3 environment/fixtures/seed_data.py
python3 -m unittest discover -s tests -k test_c7_seed_parity_816954
seed_code=$?
python3 -m unittest discover -s tests -k TestMoney >/dev/null 2>&1
python3 -m unittest discover -s tests -k test_c1_zero_oversell >/dev/null 2>&1
race_code=$?
echo "checkpoint M1 seed_exit=$seed_code starting_race_exit=$race_code"
[ "$seed_code" -eq 0 ] && [ "$race_code" -ne 0 ]
