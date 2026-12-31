#!/bin/sh
# Builds vita/build/pick, the 64-bit chooser of the Ports entry (pick.c), with the NDK's clang and SRWZ-native/local/sdk.
set -eu; cd "$(dirname "$0")/../../.."; K=$PWD/SRWZ-native/local/sdk
N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
G=$(ls -d "$K"/lib/gcc/aarch64-buildroot-linux-gnu/*); mkdir -p vita/build
nice -n 15 "$N/clang" --target=aarch64-linux-gnu --sysroot="$K" -mcpu=cortex-a55 -O2 -s -Wall -Wno-format-truncation --ld-path="$N/ld.lld" -B"$G" -L"$G" \
  -I"$K/usr/include/SDL2" -D_GNU_SOURCE=1 -D_REENTRANT -o vita/build/pick tools/vita/port/pick.c -lSDL2_image -lSDL2_ttf -lSDL2 -Wl,--allow-shlib-undefined
ls -la vita/build/pick
