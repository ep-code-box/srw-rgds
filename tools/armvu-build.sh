#!/usr/bin/env bash
# Cross-builds ARMSX2's PCSX2 core (AArch64 microVU) for the RG DS from a private copy of the
# ARMSX2 tree (SRWZ-native/local/armvu/src), with the same clang + BananaOS sysroot as srwz-mac.sh.
# Target defaults to pcsx2-vurunner; ARMVU_TARGET=armvu builds the VU1 library for the SRW Z port.
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
sdk=$PWD/local/sdk
std=$sdk/aarch64-buildroot-linux-gnu/include/c++/14.3.0
gcc=$sdk/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
lld=$(ls "$HOME"/Library/Android/sdk/ndk/*/toolchains/llvm/prebuilt/*/bin/ld.lld | tail -1)
export PATH=/opt/homebrew/opt/llvm/bin:$PATH
src=$PWD/local/armvu/src
build=${ARMVU_BUILD_DIR:-$PWD/local/armvu/build}
export PKG_CONFIG_SYSROOT_DIR=$sdk PKG_CONFIG_LIBDIR=$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig PKG_CONFIG_PATH=
if [ ! -f "$build/build.ninja" ]; then
cmake -G Ninja -S "$src" -B "$build" \
 -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_SYSROOT="$sdk" \
 -DCMAKE_FIND_ROOT_PATH="$sdk" -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER \
 -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY \
 -DPKG_CONFIG_EXECUTABLE=/opt/homebrew/bin/pkg-config \
 -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
 -DCMAKE_C_COMPILER_TARGET=aarch64-linux-gnu -DCMAKE_CXX_COMPILER_TARGET=aarch64-linux-gnu \
 -DCMAKE_C_FLAGS="-mcpu=cortex-a55" \
 -DCMAKE_CXX_FLAGS="-nostdinc++ -isystem $std -isystem $std/aarch64-buildroot-linux-gnu -mcpu=cortex-a55" \
 -DCMAKE_EXE_LINKER_FLAGS="--ld-path=$lld -B$gcc -L$gcc" \
 -DCMAKE_SHARED_LINKER_FLAGS="--ld-path=$lld -B$gcc -L$gcc" \
 -DCMAKE_BUILD_TYPE=Release \
 -DENABLE_QT_UI=OFF -DENABLE_TESTS=OFF -DENABLE_RECOMPILER_TEST_HOOKS=ON -DENABLE_VURUNNER=ON \
 -DENABLE_LIBRETRO=ON -DENABLE_SDL_FRONTEND=OFF -DLTO_PCSX2_CORE=OFF \
 -DUSE_VULKAN=OFF -DUSE_GLES=ON -DARMSX2_RGDS=ON -DX11_API=OFF -DWAYLAND_API=OFF -DUSE_BACKTRACE=OFF \
 -DBUNDLE_EMOJI_FONT=OFF -DARMSX2_EMBED_PATCHES=OFF -DENABLE_MOBILE_GAMEDB_OVERLAY=OFF
fi
ninja -C "$build" -j8 ${ARMVU_TARGET:-pcsx2-vurunner}
