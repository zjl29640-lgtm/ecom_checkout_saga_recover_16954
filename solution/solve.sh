#!/usr/bin/env bash
set -euo pipefail
script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$script_dir/.." && pwd)"
target="${1:-$repo_root}"
case "$target" in
  /*) ;;
  *) target="$(pwd)/$target" ;;
esac
if [ "${ALT:-0}" = "1" ]; then
  patch_file="$script_dir/alt_impl.patch"
  label="alternative"
else
  patch_file="$script_dir/reference.patch"
  label="reference"
fi
if git -C "$target" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git -C "$target" apply --check "$patch_file" 2>/dev/null; then
    git -C "$target" apply "$patch_file"
  elif git -C "$target" apply --reverse --check "$patch_file" 2>/dev/null; then
    echo "$label solution already applied"
    exit 0
  else
    git -C "$target" apply "$patch_file"
  fi
else
  if patch --dry-run -d "$target" -p1 < "$patch_file" >/dev/null 2>&1; then
    patch -d "$target" -p1 < "$patch_file"
  elif patch --dry-run -R -d "$target" -p1 < "$patch_file" >/dev/null 2>&1; then
    echo "$label solution already applied"
    exit 0
  else
    patch -d "$target" -p1 < "$patch_file"
  fi
fi
echo "$label solution applied"
