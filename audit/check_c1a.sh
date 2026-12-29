#!/bin/sh
# Run from the repository root.
set -eu
./audit/check.sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=corda_lab
"${PYTHON:-python3}" audit/c1a.py --check
echo "ALL C1a OFFLINE CHECKS PASSED"
