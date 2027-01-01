#!/bin/sh
# Exercise the pinned host without opening MIDI or audio hardware.
set -eu
case "${2:-}" in
    ""|--offline) ;;
    *) echo "Usage: $0 HOST [--offline]" >&2; exit 2 ;;
esac
host=$(cd "${1:-../grafite}" && pwd)
./audit/check_grafite.sh "$host"
git -C "$host" diff --quiet HEAD -- apps src || {
    echo "GRAFITE application or source files have local changes." >&2
    exit 1
}
build=develop/output/daemon
cmake -S "$host" -B "$build" -DCMAKE_BUILD_TYPE=Release \
    -DGRAFITE_BUILD_TESTS=OFF -DGRAFITE_BUILD_DAEMON=ON \
    -DGRAFITE_CORDA_SOURCE="$PWD"
cmake --build "$build" --config Release --target grafited --parallel 4
"${PYTHON:-python3}" -B tests/test_stopped_bank.py "$build/grafited" \
    develop/output/grafite-node/corda_session
if [ "${2:-}" = --offline ]; then
    PYTHONPATH="$host/python" "${PYTHON:-python3}" -B \
        tests/test_performance.py MeterAccessTests -v
    git diff --check
    git diff --cached --check
    echo "ALL OFFLINE DAEMON CHECKS PASSED"
    exit 0
fi
"${PYTHON:-python3}" -B tests/test_daemon.py "$build/grafited" \
    develop/output/grafite-node/corda_session
PYTHONPATH="$host/python" "${PYTHON:-python3}" -B tests/test_performance.py -v
git diff --check
git diff --cached --check
echo "ALL DAEMON CHECKS PASSED"
