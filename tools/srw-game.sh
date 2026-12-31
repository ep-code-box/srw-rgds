#!/usr/bin/env bash
# Build the RG DS executable of another game with SRW Z's runtime (the fast stage's sources).
#   tools/srw-game.sh <game> [fast|train|pgo]     game = a folder of SRWZ-native/local with output/ and overlay_build/
# fast: -O3. train: counts what runs (tools/srw-game-train.sh plays it and writes <game>/<game>.profdata). pgo: uses those counts.
# Writes <game>/srw-<game> (train: <game>/build-train/srw-<game>).
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native/local"
game=$1 flavor=${2:-fast} L=$PWD sdk=$PWD/sdk
std=$sdk/aarch64-buildroot-linux-gnu/include/c++/14.3.0 gcc=$sdk/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
export PATH=/opt/homebrew/opt/llvm/bin:$PATH DEVELOPER_DIR=${DEVELOPER_DIR:-/Library/Developer/CommandLineTools}
ndk=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
flags="-O3 -mcpu=cortex-a55" ldflags="" build=$game/build out=$game/srw-$game
case "$flavor" in
    fast) ;;
    train) rt=$L/claude-opt/pgo; build=$game/build-train out=$game/build-train/srw-$game
        flags="-O2 -mcpu=cortex-a55 -fprofile-instr-generate"; ldflags="-fprofile-instr-generate -resource-dir=$rt/rt $rt/shim.o" ;;
    pgo) profile=$L/$game/$game.profdata; test -s "$profile"; build=$game/build-pgo
        flags+=" -fprofile-instr-use=$profile -Wno-profile-instr-unprofiled -flto=thin -DSRWZ_PROFILE_ID=$(cksum < "$profile" | cut -d" " -f1)"
        ldflags="-flto=thin -Wl,--thinlto-jobs=${SRWZ_JOBS:-4}" ;;
    *) echo 'flavor: fast, train or pgo' >&2; exit 2 ;;
esac
cmake -G Ninja -S rgds-display-fast/src -B "$build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_SYSROOT="$sdk" \
 -DCMAKE_C_COMPILER="$ndk/clang" -DCMAKE_CXX_COMPILER="$ndk/clang++" -DCMAKE_AR="$ndk/llvm-ar" -DCMAKE_RANLIB="$ndk/llvm-ranlib" \
 -DCMAKE_C_COMPILER_TARGET=aarch64-linux-gnu -DCMAKE_CXX_COMPILER_TARGET=aarch64-linux-gnu \
 -DCMAKE_C_FLAGS="-I$sdk/usr/include/libdrm" \
 -DCMAKE_CXX_FLAGS="-nostdinc++ -isystem $std -isystem $std/aarch64-buildroot-linux-gnu -mtune=cortex-a55" \
 -DCMAKE_EXE_LINKER_FLAGS="$ldflags --ld-path=$ndk/ld.lld -B$gcc -L$gcc" \
 -DFETCHCONTENT_SOURCE_DIR_RAYLIB="$L/raylib" -DFETCHCONTENT_SOURCE_DIR_SSE2NEON="$L/host/_deps/sse2neon-src" \
 -DPS2X_CHD_SOURCE_DIR="$L/../../ARMSX2/3rdparty" \
 -DPS2X_ZSTD_SOURCE_DIR="$L/../../ARMSX2/platforms/android/app/src/main/cpp/3rdparty/zstd/lib" \
 -DPLATFORM=DRM -DPS2X_BUILD_ANALYZER=OFF -DPS2X_BUILD_RECOMP=OFF -DPS2X_BUILD_TEST=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=OFF -DPS2X_SRWZ_FIXUPS=OFF \
 -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_ENABLE_RUNTIME_LOGS=OFF \
 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="$flags -DNDEBUG" \
 -DPS2X_GAME_DIR="$L/$game/output" -DPS2X_OVERLAY_DIR="$L/$game/overlay_build" > "$game/cmake.log" 2>&1 || { tail -20 "$game/cmake.log"; exit 1; }
ninja -C "$build" -j"${SRWZ_JOBS:-7}" ps2EntryRunner > "$game/build.log" 2>&1 || { grep -E "error|FAILED" "$game/build.log" | head; exit 1; }
llvm-strip --strip-debug -o "$out" "$build/ps2xRuntime/ps2EntryRunner"
ls -la "$out"
