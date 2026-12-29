#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cp solution/reference/app/*.py environment/app/
echo "reference solution applied"
