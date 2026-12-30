#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local/best-kr"
mkdir -p smoke
run=$(mktemp -d "$PWD/smoke/test.XXXXXX")
echo "$run"
# SRWZ_BIN: another runner binary (default: the staged one); SRWZ_ENV: extra "K=V K=V" settings.
bin=${SRWZ_BIN:-$PWD/../rgds-tuned/build/ps2xRuntime/ps2EntryRunner}
# The VU1 recompiler is loaded from beside the runner, as on the device.
jit=()
if [[ -s $(dirname "$bin")/libarmvu.so ]]; then jit=(-v "$(dirname "$bin")/libarmvu.so:/bin-test/libarmvu.so:ro"); fi
docker run --rm --platform linux/arm64 ${jit[@]+"${jit[@]}"} \
    -v "$PWD/sd/roms/ports/srwz-kr:/port:ro" -v "$bin:/bin-test/srwz:ro" -v "$run:/run-test" \
    -e "TICKS=${TICKS:-2900}" -e "SRWZ_ENV=${SRWZ_ENV:-}" -e "SMOKE_TIMEOUT=${SMOKE_TIMEOUT:-180}" \
    srwz-mesa-test:24.04 bash -ec '
cd /run-test
export PS2X_GS_BACKEND=gpu PS2X_PERF_LOG=1
export PS2X_HEADLESS=1 PS2X_NO_AUDIO=1 PS2X_MUTE=1 PS2X_STOP_FILE=/run-test/stop
export PS2X_FRAME_HASH=/run-test/frames PS2X_FRAME_HASH_UNTIL=$TICKS
export PS2X_GS_DUMP=140,300,500,900,1200,1500,1800,2100,2400,2600,2850,3200,3700,4100,5000 PS2X_GS_DUMP_DIR=/run-test PS2X_FASTFORWARD=1 PS2X_WATCHDOG=2 PS2X_WATCHDOG_GUEST_EVERY=2 PS2X_PAD_SCRIPT="1900:START+8,2200:START+8"
if [ -n "$SRWZ_ENV" ]; then export $SRWZ_ENV; fi
timeout -k 3 ${SMOKE_TIMEOUT:-180} /bin-test/srwz /port/disc/SLPS_732.70 /port/srwz-kr.iso
' 2>&1 | tee "$run/boot.log"
grep -q "tick ${TICKS:-2900} reached" "$run/boot.log"
if grep -Eq 'missing-target|\[crash\]|\[ee:thread-end\]|unresolved request' "$run/boot.log"; then exit 1; fi
