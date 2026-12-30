#!/usr/bin/env bash
# Profile for the pgo flavor: plays local snapshots with the instrumented build (SRWZ_FLAVOR=train)
# in the container and merges the counts into local/claude-opt/pgo/srwz.profdata. Add a scene that
# runs slowly on the device to `scenes` and run this again: code no scene ever ran is left out of
# the profile (--sparse) and gets the ordinary optimisation instead of the one for cold code.
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local"
P=$PWD/claude-opt/pgo; N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
export BIN=${BIN:-$PWD/rgds-display-train/srwz-display}; test -x "$BIN"
S=best-kr/smoke; mash() { python3 -c "print(','.join(f'{t}:CIRCLE+6' for t in range($1,$2,90)))"; }
common="-e PS2X_VU1_JIT=1 -e PS2X_GS_ASYNC=force -e PS2X_VIF1_THREAD=1 -e PS2X_GS_BACKEND=gpu -e PS2X_BATCH_TIMING=4096 -e PS2X_GS_GPU_PRESENT=offscreen"
rm -rf "$PWD/vujit/runs/train"; mkdir -p "$PWD/vujit/runs/train"
run() # <name> <snapshot> <end tick> <pad script> [docker args]
{
    bash vujit/run.sh "train/$1" "$2" "$3" $common -e LLVM_PROFILE_FILE=/out/p.profraw -e PS2X_PAD_SCRIPT="$4" "${@:5}" | tail -1 | cut -c1-90
    test -s "vujit/runs/train/$1/p.profraw" || { echo "$1: no profile"; tail -3 "vujit/runs/train/$1/log"; return 1; }
}
attack="$(python3 -c "print(','.join(f'{t}:CIRCLE+6' for t in range(40200,41291,90)))"),41480:CIRCLE+6,41600:DOWN+6,41720:CIRCLE+6,41840:CIRCLE+6,41960:R1+6,$(python3 -c "print(','.join(f'{t}:CIRCLE+6' for t in range(42080,43900,120)))")"
run attack "$PWD/$S/branch.DkrFPy/ps2x_snapshot_40103.bin" 43800 "$attack"
# The longest attack animations of the game, played in the same battle (vujit/heavy.py).
for a in 937 634 843 440; do
    run "heavy$a" "$PWD/$S/branch.DkrFPy/ps2x_snapshot_40103.bin" 44600 "$attack" -e SRWZ_DISC_PATCH="$(python3 vujit/heavy.py patch $a)"
done
run rand "$PWD/vujit/usersave/map_rand.bin" 9200 ""
run setsuko "$PWD/vujit/usersave/map_setsuko.bin" 9200 ""
run load "$PWD/vujit/usersave/t2900.bin" 4200 "2940:CROSS+6,3240:DOWN+6,3280:DOWN+6,3320:CIRCLE+6"
for s in test.X8tjSe:4420 test.X8tjSe:7910 test.X8tjSe:13100 branch.JYEbBE:25600 branch.JYEbBE:33000 branch.DkrFPy:36003; do
    t=${s#*:}; run "s$t" "$PWD/$S/${s%:*}/ps2x_snapshot_$t.bin" $((t + 900)) "$(mash $((t + 60)) $((t + 880)))"
done
"$N/llvm-profdata" merge --sparse -o "$P/new.profdata" vujit/runs/train/*/p.profraw
rm -rf "$PWD/vujit/runs/train"
mv "$P/new.profdata" "$P/srwz.profdata"
"$N/llvm-profdata" show "$P/srwz.profdata" | tail -4
