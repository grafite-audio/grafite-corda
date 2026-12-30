#!/bin/sh
# Build the standalone reader and renderer without changing the lab environment.
set -eu
build=develop/output/native
python=$("${PYTHON:-python3}" -c 'import sys; print(sys.executable)')
cmake -S . -B "$build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
    -DPython3_EXECUTABLE="$python"
cmake --build "$build" --config Release
ctest --test-dir "$build" -C Release --no-tests=error --output-on-failure
git diff --check
git diff --cached --check
echo "ALL NATIVE CHECKS PASSED"
