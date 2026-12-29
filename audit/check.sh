#!/bin/sh
# Run from the repository root with a Python environment containing NumPy.
set -eu
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=corda_lab
python=${PYTHON:-python3}
"$python" -m unittest -v test_corda.EngineTests test_corda.BankTests
"$python" audit/offline.py
"$python" audit/c0.py --check
git diff --check
git diff --cached --check
echo "ALL C0 OFFLINE CHECKS PASSED"
