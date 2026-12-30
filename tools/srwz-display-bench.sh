#!/usr/bin/env bash
# Timed in a single AArch64 container. Do not set PS2X_FRAME_HASH, even to "0".
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local"
snapshot=${1:?absolute CPU snapshot}
end=${2:?end tick}
shift 2
test "$#" -gt 0 && test -s "$snapshot" && [[ "$end" =~ ^[1-9][0-9]*$ ]] || exit 2
runs=${RUNS:-3}
[[ $runs =~ ^[1-9][0-9]*$ ]] || exit 2
args=()
i=0
for path in "$@"; do
    test -x "$path"
    echo "runner $i $(basename "$path") $(shasum -a 256 "$path" | cut -d' ' -f1)"
    args+=(-v "$path:/runner$i:ro")
    i=$((i+1))
done
docker run --rm --platform linux/arm64 --cpus=4 --tmpfs /work:size=256m,mode=1777 -w /work \
    -v "$PWD/best-kr/sd/roms/ports/srwz-kr:/port:ro" -v "$snapshot:/resume:ro" "${args[@]}" \
    -e PS2X_DETERMINISTIC=1 -e PS2X_GS_BACKEND=cpu -e PS2X_GS_ASYNC=0 -e PS2X_GS_THREADS=1 \
    -e PS2X_HEADLESS=1 -e PS2X_NO_AUDIO=1 -e PS2X_MUTE=1 -e SRWZ_STABLE_Y=1 \
    -e PS2X_SNAPSHOT_LOAD=/resume -e PS2X_SNAPSHOT_AT="$end" -e PS2X_SNAPSHOT_EXIT=1 \
    -e SRWZ_VU_STRICT=1 -e PS2X_PERF_LOG=1 -e COUNT="$i" -e RUNS="$runs" \
    srwz-mesa-test:24.04 bash -euc '
for ((r=0; r<RUNS; ++r)); do
    for ((j=0; j<COUNT; ++j)); do
        id=$(( (j+r)%COUNT ))
        mkdir "run-$r-$id"
        cd "run-$r-$id"
        start=$(date +%s%N)
        timeout -k 3 180 "/runner$id" /port/disc/SLPS_732.70 /port/srwz-kr.iso >log 2>&1 || { tail -15 log; exit 1; }
        stop=$(date +%s%N)
        grep -q "PS2X_SNAPSHOT_EXIT: stopping" log && test -s "ps2x_snapshot_${PS2X_SNAPSHOT_AT}.bin" || { tail -15 log; exit 1; }
        if grep -Eq "missing-target|\[crash\]|\[ee:thread-end\]|unresolved request|\[aot\] unmapped" log; then exit 1; fi
        echo "run=$r id=$id end=$PS2X_SNAPSHOT_AT elapsed_ms=$(( (stop-start)/1000000 ))"
        grep "^\[perf\]" log | tail -2
        rm "ps2x_snapshot_${PS2X_SNAPSHOT_AT}.bin"
        cd ..
    done
done'
