#!/usr/bin/env bash
# Profile for tools/srw-game.sh <game> pgo: plays the scenes of <game>/scenes.txt with the train build in the container.
#   tools/srw-game-train.sh <game> <disc image>
# scenes.txt: name|snapshot in <game>/snapshots, or - for power on|end tick|pad script, or mash (CIRCLE every 45 ticks)[|live]
# live: on the wall clock; a movie's feeding loop hardly moves the deterministic one.
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local"; game=$1; export IMAGE=$2 L=$PWD
export BIN=$L/$game/build-train/srw-$game LIMIT=${LIMIT:-420}; test -x "$BIN"
N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
rm -rf vujit/runs/train; mkdir -p vujit/runs/train
scene() { # <name> <snapshot> <end> <pad> [live]
    local snap=$2 pad=$4 from=0 fixed=1; [ "${5:-}" != live ] || fixed=0; [ "$snap" = - ] || { snap=$L/$game/snapshots/$snap; from=$(basename "$snap" .bin | sed 's/.*_//'); }
    [ "$pad" != mash ] || pad=$(seq $((from + 45)) 45 "$3" | sed 's/$/:CIRCLE+6/' | paste -sd, -)
    bash vujit/isorun.sh "train/$1" "$snap" "$3" iso -e PS2X_VU1_JIT=1 -e PS2X_GS_ASYNC=force -e PS2X_VIF1_THREAD=1 -e PS2X_GS_BACKEND=gpu \
        -e PS2X_BATCH_TIMING=4096 -e PS2X_GS_GPU_PRESENT=offscreen -e LLVM_PROFILE_FILE=/out/p.profraw -e PS2X_PAD_SCRIPT="$pad" -e PS2X_DETERMINISTIC=$fixed | sed "s/^/$1: /" | cut -c1-140
    test -s "vujit/runs/train/$1/p.profraw" || { echo "$1: no profile"; tail -3 "vujit/runs/train/$1/log"; return 1; }
}
pids=()
while IFS='|' read -r name snap end pad live; do
    [ -n "$name" ] || continue
    scene "$name" "$snap" "$end" "$pad" "$live" < /dev/null & pids+=($!)
    [ ${#pids[@]} -lt 3 ] || { wait "${pids[0]}"; pids=("${pids[@]:1}"); }
done < "$game/scenes.txt"
for p in ${pids[@]+"${pids[@]}"}; do wait "$p"; done
"$N/llvm-profdata" merge --sparse -o "$game/$game.profdata" vujit/runs/train/*/p.profraw
"$N/llvm-profdata" show "$game/$game.profdata" | tail -4; rm -rf vujit/runs/train
