#!/bin/sh
# The bridge (64-bit server, 32-bit stand-in SDL2) and its test, with the NDK's clang.  tools/vita/bridge.sh
set -eu; cd "$(dirname "$0")/../../vita"; V=$PWD; D=$V/dragonscrown-r36s/tools/dcgl; S64=$V/../SRWZ-native/local/sdk; S32=$V/sysroot32
N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
G=$S64/lib/gcc/aarch64-buildroot-linux-gnu/14.3.0; mkdir -p build/gen build/inc; [ -e build/inc/SDL2 ] || ln -s "$S32/usr/include/SDL2" build/inc/SDL2; python3 "$D/gen.py" build/gen
"$N/clang" --target=aarch64-linux-gnu --sysroot="$S64" -B"$G" -L"$G" --ld-path="$N/ld.lld" -O3 -ffast-math -mcpu=cortex-a55 -s -Wall -Wno-unused-function -Ibuild/gen -I"$D" -I../tools/vita -o build/dcgl-server "$D/server.c" -ldl -lpthread
A="--target=arm-linux-gnueabihf --sysroot=$S32 -mcpu=cortex-a55 -mfpu=neon -mfloat-abi=hard -O2 -isystem $S32/usr/include/arm-linux-gnueabihf -Ibuild/inc --ld-path=$N/ld.lld -nostdlib -L$S32/usr/lib/arm-linux-gnueabihf -s"
C=$S32/usr/lib/arm-linux-gnueabihf; X="$C/libgcc_s.so.1 -lc"
"$N/clang" $A -Wall -Wno-unused-function -fPIC -shared -fvisibility=hidden -Ibuild/gen -I"$D" -Wl,-soname,libdcglshim.so -o build/libdcglshim.so "$D/client.c" $X
"$N/clang" $A -no-pie -o build/hello32 $C/crt1.o $C/crti.o ../tools/vita/hello32.c $X -lm $C/crtn.o
ls -la build
