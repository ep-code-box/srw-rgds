#!/usr/bin/env bash
# Private SRW Z KR input generated locally. Only write under the selected stage.
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
sdk=$PWD/local/sdk
std=$sdk/aarch64-buildroot-linux-gnu/include/c++/14.3.0
gcc=$sdk/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
export PATH=/opt/homebrew/opt/llvm/bin:$PATH
kr="$PWD/local/claude-opt/kr"
overlays=${SRWZ_OVERLAY_DIR:-$kr/overlay_build}
flavor=${SRWZ_FLAVOR:-fast}
flags="-O3 -mcpu=cortex-a55"
ldflags=""
ar=()
case "$flavor" in
    fast)
        cc=clang
        lld=$(ls "$HOME"/Library/Android/sdk/ndk/*/toolchains/llvm/prebuilt/*/bin/ld.lld | tail -1)
        ;;
    pgo)
        ndk=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
        profile=${SRWZ_PROFILE:-$PWD/local/claude-opt/pgo/srwz.profdata}
        test -s "$profile" && test -x "$ndk/clang++" || { echo 'Missing local PGO data or NDK 28' >&2; exit 2; }
        cc=$ndk/clang
        lld=$ndk/ld.lld
        ar=("-DCMAKE_AR=$ndk/llvm-ar" "-DCMAKE_RANLIB=$ndk/llvm-ranlib")
        flags+=" -fprofile-instr-use=$profile -Wno-profile-instr-unprofiled -flto=thin"
        # Nothing else tells ninja that the profile changed, and objects of two profiles do not link.
        flags+=" -DSRWZ_PROFILE_ID=$(cksum < "$profile" | cut -d" " -f1)"
        ldflags="-flto=thin -Wl,--thinlto-jobs=${SRWZ_JOBS:-4}"
        ;;
    train) # instrumented, for tools/srwz-train.sh: writes the profile the pgo flavor uses
        ndk=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
        rt=$PWD/local/claude-opt/pgo
        test -s "$rt/shim.o" && test -x "$ndk/clang++" || { echo 'Missing profile runtime or NDK 28' >&2; exit 2; }
        cc=$ndk/clang
        lld=$ndk/ld.lld
        ar=("-DCMAKE_AR=$ndk/llvm-ar" "-DCMAKE_RANLIB=$ndk/llvm-ranlib")
        flags="-O2 -mcpu=cortex-a55 -fprofile-instr-generate"
        ldflags="-fprofile-instr-generate -resource-dir=$rt/rt $rt/shim.o"
        ;;
    *) echo 'SRWZ_FLAVOR must be fast, pgo or train' >&2; exit 2;;
esac
stage=${SRWZ_STAGE:-local/rgds-display-$flavor}
build=$stage/build target=ps2EntryRunner made=ps2EntryRunner out=srwz-display split=OFF
# SRWZ_SPLIT=1: the game's code alone, for the engine of tools/srw-engine.sh
[[ -z ${SRWZ_SPLIT:-} ]] || { build=$stage/build-split target=srw_game made=srw_game.so out=srwz-display.so split=ON; }
mkdir -p "$stage"
tmp=$(mktemp -d "$stage/init.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
cp -R local/rgds-tuned/base "$tmp/runtime"
patch -s -d "$tmp/runtime" -p1 -F0 -f < ../tools/srwz-display.patch
mkdir "$tmp/src"
cp -R local/rgds-tuned/src/{CMakeLists.txt,ps2xIOP} "$tmp/src/"
patch -s -d "$tmp/src/ps2xIOP" -p1 -F0 -f < ../tools/srwz-display-iop.patch
ln -s ../runtime "$tmp/src/ps2xRuntime"
if [[ ! -e $stage/src && ! -e $stage/runtime ]]; then
    mv "$tmp/runtime" "$tmp/src" "$stage/"
elif ! diff -qr "$tmp/runtime" "$stage/runtime" || ! diff -qr "$tmp/src" "$stage/src"; then
    echo 'Build tree differs from current patches. Select an empty SRWZ_STAGE to keep local edits.' >&2
    exit 2
fi
mkdir -p "$build/ps2xRuntime"
if [[ $# == 0 ]]; then set -- "$kr/full"; fi
if [[ $split = OFF ]]; then
    python3 "$stage/runtime/srwz_aot.py" "$tmp/blocks" "$@"
    inc="$build/ps2xRuntime/srwz_blocks.inc"
    cmp -s "$tmp/blocks" "$inc" || mv "$tmp/blocks" "$inc"
fi
cmake -G Ninja -S "$stage/src" -B "$build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_SYSROOT="$sdk" \
 -DCMAKE_C_COMPILER="$cc" -DCMAKE_CXX_COMPILER="$cc++" ${ar[@]+"${ar[@]}"} \
 -DCMAKE_C_COMPILER_TARGET=aarch64-linux-gnu -DCMAKE_CXX_COMPILER_TARGET=aarch64-linux-gnu \
 -DCMAKE_C_FLAGS="-I$sdk/usr/include/libdrm" \
 -DCMAKE_CXX_FLAGS="-nostdinc++ -isystem $std -isystem $std/aarch64-buildroot-linux-gnu -mtune=cortex-a55" \
 -DCMAKE_EXE_LINKER_FLAGS="$ldflags --ld-path=$lld -B$gcc -L$gcc" \
 -DCMAKE_SHARED_LINKER_FLAGS="$ldflags --ld-path=$lld -B$gcc -L$gcc" -DPS2X_SPLIT=$split \
 -DFETCHCONTENT_SOURCE_DIR_RAYLIB="$PWD/local/raylib" \
 -DPS2X_CHD_SOURCE_DIR="$PWD/../ARMSX2/3rdparty" \
 -DPS2X_ZSTD_SOURCE_DIR="$PWD/../ARMSX2/platforms/android/app/src/main/cpp/3rdparty/zstd/lib" \
 -DFETCHCONTENT_SOURCE_DIR_SSE2NEON="$PWD/local/host/_deps/sse2neon-src" \
 -DPLATFORM=DRM -DPS2X_BUILD_ANALYZER=OFF -DPS2X_BUILD_RECOMP=OFF -DPS2X_BUILD_TEST=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=OFF \
 -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_ENABLE_RUNTIME_LOGS=OFF \
 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="${SRWZ_OPT:-$flags} -DNDEBUG" \
 -DPS2X_GAME_DIR="$PWD/local/best-kr/output" -DPS2X_OVERLAY_DIR="$overlays"
python3 - "$kr/entries.json" "$overlays" "$build/ps2xRuntime/stable_stg_001.cpp" <<'PY'
import json, re, sys
from pathlib import Path
manifest, directory, stage1 = map(Path, sys.argv[1:])
entries = json.loads(manifest.read_text())
if len(entries) != 186 or sum(map(len, entries.values())) != 554 or len(list(directory.glob('ov_*.cpp'))) != 206:
    raise SystemExit("Unexpected overlay set")
for name, expected in entries.items():
    path = stage1 if name == 'stg_001' else directory/f'ov_{name}.cpp'
    table = path.read_text().split('kEntries[] = {',1)[1].split('};',1)[0]
    missing = set(expected) - {int(x,16) for x in re.findall(r'\{0x([0-9a-f]+)u, &',table)}
    if missing: raise SystemExit(f'{name}: missing targets {list(map(hex,missing))}')
print('Display verified 554 overlay entries in 186 overlays')
PY
ninja -C "$build" -j"${SRWZ_JOBS:-4}" $target
llvm-strip --strip-debug -o "$tmp/$out" "$build/ps2xRuntime/$made"
mv "$tmp/$out" "$stage/$out"
