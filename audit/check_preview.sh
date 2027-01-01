#!/bin/sh
# Full offline acceptance, including v2 regression and browser DSP parity.
set -eu
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=corda_lab
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python=${PYTHON:-python3}
mkdir -p develop/output
node --check corda_lab/web/app.js
node --check corda_lab/web/performance.js
node tests/test_performance.cjs
node tests/test_audition.cjs
node tests/test_picker.cjs
node tests/test_meter.cjs
"$python" audit/test_meter.py -v
"$python" audit/test_picker.py -v
"$python" audit/test_preview.py -v
"$python" audit/preview_scan.py --jobs "${CORDA_JOBS:-2}" \
    > develop/output/preview-scan.tmp
mv develop/output/preview-scan.tmp develop/output/preview-scan.json
./audit/check_c1c.sh > develop/output/preview-regression.log 2>&1 || {
    tail -40 develop/output/preview-regression.log
    exit 1
}
tail -4 develop/output/preview-regression.log
git diff --check
git diff --cached --check
echo "ALL PREVIEW OFFLINE CHECKS PASSED"
