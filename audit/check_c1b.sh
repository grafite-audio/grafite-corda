#!/bin/sh
# Run from the repository root. No hardware or network required.
set -eu
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=corda_lab
python=${PYTHON:-python3}
"$python" audit/test_c1b.py -v
"$python" audit/characterize_c1b.py --check
./audit/check_c1a.sh
git diff --check
git diff --cached --check
echo "ALL C1b OFFLINE CHECKS PASSED"
