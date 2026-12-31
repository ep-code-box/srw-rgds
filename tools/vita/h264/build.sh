#!/bin/sh
# Builds vita/build/h264/{include,libavcodec.a,libavutil.a}: FFmpeg's H.264 decoder alone (LGPL-2.1-or-later), 32-bit ARM, for the
# games' films (srwz3.c). The source is ffmpeg.org's release, checked against its known sum, kept in vita/ref. build.sh runs this once.
set -eu; cd "$(dirname "$0")/../../.."; R=$PWD; V=9.1; SUM=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
F=$R/vita/ref/ffmpeg-$V; S=$R/vita/sysroot32; L=$S/usr/lib/arm-linux-gnueabihf; O=$R/vita/build/h264; J=${JOBS:-2}; renice -n 15 -p $$ > /dev/null   # other work runs on this Mac too: JOBS=8 for more at once
N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
if [ ! -f "$F/configure" ]; then
  mkdir -p "$R/vita/ref"; W=$(mktemp -d "$R/vita/ref/get.XXXXXX"); trap 'rm -rf "$W"' EXIT
  curl -fsSL -o "$W/a.tar.xz" "https://ffmpeg.org/releases/ffmpeg-$V.tar.xz"
  echo "$SUM  $W/a.tar.xz" | shasum -a 256 -c - > /dev/null || { echo "the FFmpeg source is not the expected one"; exit 1; }
  tar -C "$W" -xJf "$W/a.tar.xz"; rm -rf "$F"; mv "$W/ffmpeg-$V" "$F"
fi
B=$(mktemp -d); trap 'rm -rf "$B" "${W:-$B}"' EXIT; cd "$B"; unset CPPFLAGS CFLAGS LDFLAGS PKG_CONFIG_PATH   # this Mac's own
M="--target=arm-linux-gnueabihf -marm -mcpu=cortex-a55 -mfpu=neon -mfloat-abi=hard --sysroot=$S -isystem $S/usr/include/arm-linux-gnueabihf"
"$F/configure" --prefix="$B/out" --enable-cross-compile --target-os=linux --arch=arm --cc="$N/clang" --ar="$N/llvm-ar" --ranlib="$N/llvm-ranlib" --nm="$N/llvm-nm" --strip="$N/llvm-strip" \
  --extra-cflags="$M" --extra-ldflags="--target=arm-linux-gnueabihf --sysroot=$S --ld-path=$N/ld.lld -no-pie -nostdlib -L$L $L/crt1.o $L/crti.o $L/crtn.o" --extra-libs="-lc $L/libgcc_s.so.1" \
  --disable-everything --disable-autodetect --disable-programs --disable-doc --disable-network --disable-avdevice --disable-avformat --disable-avfilter --disable-swscale --disable-swresample \
  --enable-pthreads --disable-debug --disable-iconv --enable-decoder=h264 --enable-static --disable-shared > configure.log 2>&1 || { tail -5 configure.log; tail -20 ffbuild/config.log; exit 1; }
make -j"$J" install > make.log 2>&1 || { grep -iE 'error|\*\*\*' make.log | head -20; exit 1; }
grep -E '^(ARCH_ARM|HAVE_NEON|HAVE_NEON_EXTERNAL|HAVE_ARMV6)=|HAVE_NEON ' ffbuild/config.mak config.h | tr '\n' ' '; echo
rm -rf "$O.new"; mkdir -p "$O.new"; cp out/lib/*.a "$O.new/"; cp -R out/include "$O.new/include"; rm -rf "$O"; mv "$O.new" "$O"; ls -la "$O"
