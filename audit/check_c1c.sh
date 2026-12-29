#!/bin/sh
# Run from the repository root. Each worker renders one preset at a time.
set -eu
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=corda_lab
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python=${PYTHON:-python3}
"$python" audit/test_c1c.py -v
"$python" audit/c1c.py --jobs "${CORDA_JOBS:-2}"
"$python" audit/report_c1c.py --check
./audit/check_c1b.sh
git diff --check
git diff --cached --check
echo "ALL C1c OFFLINE CHECKS PASSED"
