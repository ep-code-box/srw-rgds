#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
sdk=$PWD/local/sdk
std=$sdk/aarch64-buildroot-linux-gnu/include/c++/14.3.0
gcc=$sdk/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
lld=$(ls "$HOME"/Library/Android/sdk/ndk/*/toolchains/llvm/prebuilt/*/bin/ld.lld | tail -1)
export PATH=/opt/homebrew/opt/llvm/bin:$PATH
stage=local/rgds-aot-v3
if [[ ! -e $stage/src ]]; then
    mkdir -p "$stage"
    tmp=$(mktemp -d "$stage/init.XXXXXX")
    cp -R local/rgds-tuned/base "$tmp/runtime"
    patch -d "$tmp/runtime" -p1 -F0 -f < ../tools/srwz-aot.patch
    mkdir "$tmp/src"
    cp -R local/rgds-tuned/src/{CMakeLists.txt,ps2xIOP} "$tmp/src/"
    ln -s ../runtime "$tmp/src/ps2xRuntime"
    [[ ! -e $stage/runtime ]]
    mv "$tmp/runtime" "$tmp/src" "$stage/"
    rmdir "$tmp"
fi
build=local/rgds-aot/build
mkdir -p "$build/ps2xRuntime"
if [[ $# == 0 ]]; then set -- "$PWD/local/rgds-tuned/profiles"; fi
python3 "$stage/runtime/srwz_aot.py" "$build/ps2xRuntime/srwz_blocks.inc.tmp" "$@"
mv "$build/ps2xRuntime/srwz_blocks.inc.tmp" "$build/ps2xRuntime/srwz_blocks.inc"
cmake -G Ninja -S local/rgds-aot/src -B "$build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_SYSROOT="$sdk" \
 -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
 -DCMAKE_C_COMPILER_TARGET=aarch64-linux-gnu -DCMAKE_CXX_COMPILER_TARGET=aarch64-linux-gnu \
 -DCMAKE_C_FLAGS="-I$sdk/usr/include/libdrm" \
 -DCMAKE_CXX_FLAGS="-nostdinc++ -isystem $std -isystem $std/aarch64-buildroot-linux-gnu -mtune=cortex-a55" \
 -DCMAKE_EXE_LINKER_FLAGS="--ld-path=$lld -B$gcc -L$gcc" \
 -DFETCHCONTENT_SOURCE_DIR_RAYLIB="$PWD/local/raylib" \
 -DFETCHCONTENT_SOURCE_DIR_SSE2NEON="$PWD/local/host/_deps/sse2neon-src" \
 -DPLATFORM=DRM -DPS2X_BUILD_ANALYZER=OFF -DPS2X_BUILD_RECOMP=OFF -DPS2X_BUILD_TEST=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=OFF \
 -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_ENABLE_RUNTIME_LOGS=OFF \
 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="${SRWZ_OPT:--O2} -DNDEBUG" \
 -DPS2X_GAME_DIR="$PWD/local/best-kr/output" -DPS2X_OVERLAY_DIR="$PWD/local/best-kr/overlay_build"
ninja -C "$build" -j4 -k5 ${SRWZ_TARGET:-ps2EntryRunner}
llvm-strip --strip-debug -o "$stage/srwz-aot" "$build/ps2xRuntime/ps2EntryRunner"
