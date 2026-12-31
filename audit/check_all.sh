#!/bin/sh
# Run all offline checks from the repository root.
set -eu
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=corda_lab
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"${PYTHON:-python3}" audit/test_reference.py -v
"${PYTHON:-python3}" audit/test_acoustics.py -v
"${PYTHON:-python3}" audit/test_voicing.py -v
./audit/check_preview.sh
echo "ALL CHECKS PASSED"
