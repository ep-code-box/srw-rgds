#!/usr/bin/env bash
# Resume a local test snapshot. Only the new temporary directory is writable.
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local"
bin=${SRWZ_BIN:-$PWD/rgds-tuned/srwz-fmac}
snap=${1:?absolute snapshot file}
end=${2:?stop and save at tick}
pad=${3:-}
shots=${4:?comma-separated dump ticks}
test -f "$snap" && test -x "$bin" && [[ "$end" =~ ^[0-9]+$ ]] || exit 2
run=$(mktemp -d "$PWD/best-kr/smoke/branch.XXXXXX")
echo "$run"
docker run --rm --platform linux/arm64 \
  -v "$PWD/best-kr/sd/roms/ports/srwz-kr:/port:ro" -v "$bin:/runner:ro" \
  -v "$snap:/resume.bin:ro" -v "$run:/test" -w /test \
  -e PS2X_GS_BACKEND="${GS:-cpu}" -e PS2X_PAD_SCRIPT="$pad" \
  -e SRWZ_DISPLAY_TRACE -e SRWZ_VU_REPLAY -e SRWZ_VU_PACKED -e SRWZ_VU_AUDIT -e SRWZ_VU_DUMP -e SRWZ_VU_AOT -e SRWZ_VU_STRICT -e PS2X_FRAME_HASH -e PS2X_GS_ASYNC -e PS2X_GS_THREADS -e SRWZ_VU_COMPARE -e SRWZ_VU_WIDE \
  -e PS2X_DETERMINISTIC="${DET:-0}" -e PS2X_VU1_STATS="${VU_STATS:-0}" \
  -e PS2X_FASTFORWARD="${FF:-max}" -e PS2X_HEADLESS=1 -e PS2X_NO_AUDIO=1 -e PS2X_MUTE=1 \
  -e PS2X_SNAPSHOT_LOAD=/resume.bin -e PS2X_SNAPSHOT_AT="${EXTRA_SAVES:+$EXTRA_SAVES,}$end" \
  -e PS2X_SNAPSHOT_EXIT=1 -e PS2X_GS_DUMP="$shots" -e PS2X_GS_DUMP_DIR=/test \
  -e PS2X_STOP_FILE=/test/stop -e SRWZ_STABLE_Y=1 -e PS2X_PERF_LOG=2 \
  srwz-mesa-test:24.04 timeout -k 3 "${LIMIT:-180}" /runner /port/disc/SLPS_732.70 /port/srwz-kr.iso 2>&1 | tee "$run/boot.log"
grep -q 'PS2X_SNAPSHOT_EXIT: stopping' "$run/boot.log"
! grep -Eq 'missing-target|\[crash\]|\[ee:thread-end\]|unresolved request' "$run/boot.log"
