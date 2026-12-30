#!/usr/bin/env bash
# Compare reference execution and optimized execution of identical CPU snapshots.
# The private disc, snapshot and runner stay read-only. Only logs and hashes leave /work.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root/SRWZ-native/local"
bin=${SRWZ_BIN:-$root/artifacts/srwz-display/roms/ports/srwz-kr/srwz-display}
ticks=${TICKS:-40}
[[ $ticks =~ ^[0-9]+$ && $ticks -ge 16 ]] && test -x "$bin" || exit 2
out=$(mktemp -d "$PWD/best-kr/smoke/verify.XXXXXX")
echo "$out"
if [[ $# == 0 ]]; then set -- 7910 10405 15000 29400 33000 36003; fi
for start; do
    case "$start" in
        15000) snap="$PWD/claude-opt/repro.BMw8bi/s15000.bin";;
        7910|10405) snap="$(head -1 rgds-tuned/episode.log)/ps2x_snapshot_$start.bin";;
        29400|33000) snap="$(head -1 rgds-tuned/nextmap.log)/ps2x_snapshot_$start.bin";;
        36003) snap="$(head -1 rgds-tuned/battle.log)/ps2x_snapshot_$start.bin";;
        *) echo "No snapshot configured for $start" >&2; exit 2;;
    esac
    test -s "$snap"
    end=$((start+ticks))
    echo "Checking $start..$end"
    docker run --rm --platform linux/arm64 --tmpfs /work:size=256m,mode=1777 -w /work \
      -v "$PWD/best-kr/sd/roms/ports/srwz-kr:/port:ro" -v "$bin:/runner:ro" \
      -v "$snap:/resume.bin:ro" -v "$out:/test" \
      -e PS2X_GS_BACKEND=cpu -e PS2X_GS_ASYNC=0 -e PS2X_GS_THREADS=1 -e PS2X_DETERMINISTIC=1 \
      -e PS2X_VU1_STATS=1 -e SRWZ_VU_AUDIT=1 -e PS2X_FRAME_HASH=frames -e PS2X_PERF_LOG=2 \
      -e PS2X_HEADLESS=1 -e PS2X_NO_AUDIO=1 -e PS2X_MUTE=1 -e SRWZ_STABLE_Y=1 \
      -e PS2X_SNAPSHOT_LOAD=/resume.bin -e PS2X_SNAPSHOT_AT="$end" -e PS2X_SNAPSHOT_EXIT=1 \
      -e PS2X_GS_DUMP="$((start+10)),$((end-4))" -e PS2X_GS_DUMP_DIR=. -e START="$start" \
      srwz-mesa-test:24.04 bash -euc '
        for i in 0 1; do
            mkdir "$i"; cd "$i"
            SRWZ_VU_STRICT=$i SRWZ_VU_AOT=$i timeout -k 3 200 /runner /port/disc/SLPS_732.70 /port/srwz-kr.iso >boot.log 2>&1 || { tail -15 boot.log; exit 1; }
            grep -q "PS2X_SNAPSHOT_EXIT: stopping" boot.log
            if grep -Eq "missing-target|\[crash\]|\[ee:thread-end\]|unresolved request|\[aot-budget\]|\[aot\] unmapped" boot.log; then exit 1; fi
            test -s vu-audit.bin
            test -s "ps2x_snapshot_${PS2X_SNAPSHOT_AT}.bin"
            cp boot.log /test/"$START-$i.log"
            cp frames /test/"$START-$i.frames"
            cd ..
        done
        cmp 0/vu-audit.bin 1/vu-audit.bin
        cmp 0/frames 1/frames
        test "$(wc -l <1/frames)" -eq "$((PS2X_SNAPSHOT_AT-START))"
        for f in 0/gsdump_*.rgba; do cmp "$f" "1/${f#0/}"; done
        test "$(ls 0/gsdump_*.rgba | wc -l)" -eq 2
        echo "Matched $(( $(wc -c <1/vu-audit.bin) /32 )) VU/packet records, $(wc -l <1/frames) RAM/VRAM/GS/cycle hashes and 2 RGBA captures"
        grep "^\[aot\]" 1/boot.log | tail -1
        sha256sum 1/vu-audit.bin 1/gsdump_*.rgba > /test/"$START.sha256"
      '
done
