#!/bin/sh
# dcrt (dragonscrown-r36s) for Vita games on the RG DS, with the NDK's clang.  tools/vita/build.sh
# Needs vita/dragonscrown-r36s (github.com/AeolusUX/dragonscrown-r36s b16ad23, with its submodules), vita/sysroot32
# (Ubuntu 24.04 armhf: libc6, libc6-dev, linux-libc-dev, libgcc-s1, libsdl2-dev, libstdc++-13-dev) and SRWZ-native/local/sdk.
set -eu; cd "$(dirname "$0")/../.."; R=$PWD; T=$R/tools/vita; D=$R/vita/dragonscrown-r36s; O=$R/vita/build/dcrt; S=$R/vita/sysroot32; K=$R/SRWZ-native/local/sdk/usr/include
N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}; J=${JOBS:-2}; renice -n 15 -p $$ > /dev/null   # other work runs on this Mac too: JOBS=8 for more at once
if git -C "$D" diff --quiet; then git -C "$D" apply "$T/dcrt.patch"
elif ! git -C "$D" diff | cmp -s - "$T/dcrt.patch"; then echo "note: $D differs from dcrt.patch; if you edited it: git -C $D diff > $T/dcrt.patch"; fi
rm -rf "$O"; mkdir -p "$O/inc"; for h in zlib.h zconf.h GLES2 GLES3 KHR freetype2 EGL; do ln -s "$K/$h" "$O/inc/$h"; done
L=$S/usr/lib/arm-linux-gnueabihf; G=$S/usr/lib/gcc/arm-linux-gnueabihf/13; P=$D/third_party; V=$P/vita3k; Q=$R/vita/build/shader32
M="--target=arm-linux-gnueabihf -marm -mcpu=cortex-a55 -mfpu=neon -mfloat-abi=hard -O2 -D_FILE_OFFSET_BITS=64 --sysroot=$S"
H="-isystem $S/usr/include/arm-linux-gnueabihf -I$D/src -I$T -I$O/inc -I$O/inc/freetype2 -I$S/usr/include/SDL2"
A="$M $H"
X="$M -std=c++23 -nostdinc++ -isystem $S/usr/include/c++/13 -isystem $S/usr/include/arm-linux-gnueabihf/c++/13 -isystem $S/usr/include/c++/13/backward $H"
export A X N O Q
# The shader translator: Vita3K's recompiler, glslang's SPIR-V builder, SPIRV-Cross and fmt. Built again when it or this script changed.
VI="-I$D/src/vita3k_shim -I$V/shader/include -I$V/gxm/include -I$V/features/include -I$V/util/include -I$V/renderer/include -I$P/fmt/include -I$P/glslang -I$P/glslang/SPIRV -I$P/SPIRV-Cross"
if [ ! -f "$Q/shader.a" ] || [ -n "$(find "$T/build.sh" "$V" "$D/src/vita3k_shim" "$P/glslang/SPIRV" "$P/SPIRV-Cross" -newer "$Q/shader.a" -type f | head -1)" ]; then
  rm -rf "$Q"; mkdir -p "$Q"; export VI
  { ls "$V"/shader/src/*.cpp "$V"/shader/src/translator/*.cpp "$V"/gxm/src/*.cpp "$V"/renderer/src/texture/format.cpp "$V"/renderer/src/texture/pvrt-dec.cpp "$P"/fmt/src/format.cc
    for f in SpvBuilder SpvPostProcess InReadableOrder Logger doc disassemble; do echo "$P/glslang/SPIRV/$f.cpp"; done
    for f in spirv_cross spirv_parser spirv_cross_parsed_ir spirv_cfg spirv_glsl; do echo "$P/SPIRV-Cross/$f.cpp"; done; } |
  xargs -P "$J" -I{} sh -c '"$N/clang++" $X $VI -w -DNDEBUG -include cassert -DDCRT_GLES=1 -DDCRT_GLSL_ES_VERSION=310 -c "$1" -o "$Q/$(echo "$1" | sed "s/.*third_party.//; s/[^A-Za-z0-9]/_/g").o"' _ {}
  "$N/llvm-ar" rcs "$Q/shader.a" "$Q"/*.o; rm -f "$Q"/*.o
fi
export VI
for f in gxm/gxm gxm/texture gxm/etc2_cache gxm/gl shader/gxp_glsl; do echo "$D/src/$f.cpp"; done |
  xargs -P "$J" -I{} sh -c '"$N/clang++" $X $VI -DNDEBUG -Wall -Wno-unused-parameter -Wno-missing-field-initializers -c "$1" -o "$O/cxx_$(basename "$1" .cpp).o"' _ {}
for f in main loader hle hle_kernel hle_libc hle_io savemgr zipread menutext hle_misc guest_patch hle_ngs hle_ult hle_audio hle_pvf hle_net hle_adhoc hle_rudp osk ime video vita_elf nid_lookup nid_db reloc; do echo "$D/src/$f.c"; done |
  xargs -P "$J" -I{} sh -c '"$N/clang" $A -std=gnu11 -Wall "-DDCRT_VERSION=\"rgds\"" -c "$1" -o "$O/$(basename "$1" .c).o"' _ {}
"$N/clang" $A -c "$D/src/thunk.S" -o "$O/thunk.o"
F=$R/vita/build/h264   # the films' decoder
if [ ! -f "$F/libavcodec.a" ] || [ "$T/h264/build.sh" -nt "$F/libavcodec.a" ]; then sh "$T/h264/build.sh"; fi
"$N/clang" $A -I"$F/include" -std=gnu11 -Wall -c "$T/h264/film.c" -o "$O/film.o"
for f in extra libc_host srwz3 gxm_null settings savedlg zoom; do "$N/clang" $A -std=gnu11 -Wall -Wno-incompatible-pointer-types -c "$T/$f.c" -o "$O/$f.o"; done
for f in "$D"/third_party/libatrac9/*.c; do "$N/clang" $A -w -c "$f" -o "$O/at9_$(basename "$f" .c).o"; done
"$N/clang" $M -no-pie -rdynamic -Wl,--gc-sections --ld-path="$N/ld.lld" -nostdlib -L"$L" -o "$O/dcrt" "$L/crt1.o" "$L/crti.o" "$O"/*.o "$Q/shader.a" "$F/libavcodec.a" "$F/libavutil.a" "$G/libstdc++.a" "$R/vita/lib32/libz.so.1" -lm -lc "$L/libgcc_s.so.1" "$L/crtn.o"
"$N/clang" $M -isystem "$S/usr/include/arm-linux-gnueabihf" -fPIC -shared -Wl,-soname,libsdlmini.so --ld-path="$N/ld.lld" -nostdlib -L"$L" -s -o "$O/libsdlmini.so" "$T/sdlmini.c" -lc "$L/libgcc_s.so.1"
ls -la "$O/dcrt" "$O/libsdlmini.so"
