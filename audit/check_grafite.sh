#!/bin/sh
# Check the adapter against a local checkout without changing the host.
set -eu
host=${1:-../grafite}
pin=1d4f0fc77eeda4c6cc52bc978bf118607470afd3
host=$(cd "$host" && pwd)
if [ "$(git -C "$host" rev-parse HEAD)" != "$pin" ]; then
    echo "Expected GRAFITE $pin. See docs/C10.md." >&2
    exit 1
fi
git -C "$host" diff --quiet HEAD -- include CMakeLists.txt cmake || {
    echo "GRAFITE headers or build files have local changes." >&2
    exit 1
}
build=develop/output/grafite-node
python=$("${PYTHON:-python3}" -c 'import sys; print(sys.executable)')
cmake -S . -B "$build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
    -DCORDA_BUILD_GRAFITE_NODE=ON -DCORDA_BUILD_GRAFITE_SESSION=ON \
    -DCORDA_GRAFITE_SOURCE="$host" \
    -DPython3_EXECUTABLE="$python"
cmake --build "$build" --config Release --parallel 4
ctest --test-dir "$build" -C Release --no-tests=error --output-on-failure
git diff --check
git diff --cached --check
echo "ALL GRAFITE NODE AND SESSION CHECKS PASSED"
