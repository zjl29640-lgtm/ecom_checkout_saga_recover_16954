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
python3 -m unittest discover -s tests -k test_c5_webhook
python3 -m unittest discover -s tests -k test_replay_wins
python3 -m unittest discover -s tests -k test_concurrent_webhook
python3 -m unittest discover -s tests -k test_wrong_amount
echo "checkpoint M3 ok"
