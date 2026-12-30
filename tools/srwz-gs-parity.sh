#!/usr/bin/env bash
# Run CPU/GPU raster and direct-presentation comparisons on Mesa GLES.
set -euo pipefail
cd "$(dirname "$0")/.."
build=${SRWZ_GS_BUILD:-SRWZ-native/local/rgds-tuned/build}
ninja -C "$build" -j4 srwzGsParity
runner="$(cd "$build/ps2xRuntime" && pwd)/srwzGsParity"
docker run --rm --platform linux/arm64 -v "$runner:/gs-parity:ro" srwz-mesa-test:24.04 /gs-parity
docker run --rm --platform linux/arm64 -v "$runner:/gs-parity:ro" srwz-mesa-test:24.04 /gs-parity direct
