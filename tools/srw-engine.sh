#!/usr/bin/env bash
# The engine of all the PS2 games, without any game's code: SRWZ-native/local/engine/srw-engine (and .full, with the names of
# its functions, for crash reports). Games: tools/srw-game.sh <game> split, SRWZ_SPLIT=1 tools/srwz-display.sh.
#   tools/srw-engine.sh [profile]     profile: only merge the games' profiles again
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
L=$PWD/local E=$PWD/local/engine root=$(cd .. && pwd)
sdk=$L/sdk std=$L/sdk/aarch64-buildroot-linux-gnu/include/c++/14.3.0 gcc=$L/sdk/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
ndk=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
export PATH=/opt/homebrew/opt/llvm/bin:$PATH
mkdir -p "$E"
# Each game counts about the same; its own recompiled functions are left out. Games without a profile are not counted.
if [ ! -s "$E/engine.profdata" ] || [ "${1:-}" = profile ]; then
    with=(); for p in 10,claude-opt/pgo/srwz 27,alpha2/alpha2 17,alpha3/alpha3 12,impact/impact 18,ogg/ogg 12,ogs/ogs; do
        [ ! -s "$L/${p#*,}.profdata" ] || with+=("--weighted-input=${p%%,*},$L/${p#*,}.profdata")
    done
    [ ${#with[@]} = 0 ] || "$ndk/llvm-profdata" merge --sparse --no-function='ps2x_group_|(^|[:;])ov_|^_ZN[0-9]+ov_|register_functions|0x[0-9a-f]+PhP12R5900Context' \
        "${with[@]}" -o "$E/engine.profdata"
    [ "${1:-}" != profile ] || exit 0
fi
map="-ffile-prefix-map=$root=. -ffile-prefix-map=$HOME=~"
flags="-O3 -mcpu=cortex-a55 -flto=thin"
if [ -s "$E/engine.profdata" ]; then flags+=" -fprofile-instr-use=$E/engine.profdata -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date -DSRWZ_PROFILE_ID=$(cksum < "$E/engine.profdata" | cut -d' ' -f1)"
else echo "no profile (tools/srw-game-train.sh): the engine will be slower"; fi
ldflags="-flto=thin -Wl,--thinlto-jobs=${SRWZ_JOBS:-4}"
cmake -G Ninja -S "$L/rgds-display-fast/src" -B "$E/build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_SYSROOT="$sdk" \
 -DCMAKE_C_COMPILER="$ndk/clang" -DCMAKE_CXX_COMPILER="$ndk/clang++" -DCMAKE_AR="$ndk/llvm-ar" -DCMAKE_RANLIB="$ndk/llvm-ranlib" \
 -DCMAKE_C_COMPILER_TARGET=aarch64-linux-gnu -DCMAKE_CXX_COMPILER_TARGET=aarch64-linux-gnu \
 -DCMAKE_C_FLAGS="-I$sdk/usr/include/libdrm $map" \
 -DCMAKE_CXX_FLAGS="-nostdinc++ -isystem $std -isystem $std/aarch64-buildroot-linux-gnu -mtune=cortex-a55 $map" \
 -DCMAKE_EXE_LINKER_FLAGS="$ldflags --ld-path=$ndk/ld.lld -B$gcc -L$gcc" -DPS2X_SPLIT=ON \
 -DFETCHCONTENT_SOURCE_DIR_RAYLIB="$L/raylib" -DFETCHCONTENT_SOURCE_DIR_SSE2NEON="$L/host/_deps/sse2neon-src" \
 -DPS2X_CHD_SOURCE_DIR="$root/ARMSX2/3rdparty" \
 -DPS2X_ZSTD_SOURCE_DIR="$root/ARMSX2/platforms/android/app/src/main/cpp/3rdparty/zstd/lib" \
 -DPLATFORM=DRM -DPS2X_BUILD_ANALYZER=OFF -DPS2X_BUILD_RECOMP=OFF -DPS2X_BUILD_TEST=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=OFF -DPS2X_SRWZ_FIXUPS=OFF \
 -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_ENABLE_RUNTIME_LOGS=OFF \
 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="$flags -DNDEBUG" > "$E/cmake.log" 2>&1 || { tail -20 "$E/cmake.log"; exit 1; }
ninja -C "$E/build" -j"${SRWZ_JOBS:-4}" ps2EntryRunner > "$E/build.log" 2>&1 || { grep -E "error|FAILED" "$E/build.log" | head; exit 1; }
llvm-strip --strip-debug -o "$E/srw-engine.full" "$E/build/ps2xRuntime/ps2EntryRunner"
llvm-strip --strip-all -o "$E/srw-engine" "$E/srw-engine.full"
ls -la "$E/srw-engine" "$E/srw-engine.full"
