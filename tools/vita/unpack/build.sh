#!/bin/sh
# Builds vita/build/vitaunpack for this Mac: opens a Vita game package with its licence (see unpack.cpp).
# build.sh rgds: vita/build/rgds/vitaunpack, for the RG DS itself (the NDK's clang and SRWZ-native/local/sdk).
# The decryption code and keys are Vita3K's (GPL-2.0-or-later) and psvpfstools', fetched here at fixed versions into vita/ref.
# Needs git, the Xcode command line tools and Homebrew's openssl@3 and fmt.
set -eu; cd "$(dirname "$0")/../../.."; T=$PWD/tools/vita/unpack; mkdir -p vita/ref vita/build; cd vita/ref
get() { # folder, address, commit, the paths needed (all if none)
  D=$1; U=$2; C=$3; shift 3
  if [ "$(git -C "$D" rev-parse HEAD 2>/dev/null || true)" != "$C" ]; then
    rm -rf "$D"; git init -q "$D"; git -C "$D" remote add origin "$U"
    if [ $# -gt 0 ]; then git -C "$D" sparse-checkout set --cone "$@"; fi
    git -C "$D" fetch -q --depth 1 --filter=blob:none origin "$C"; git -C "$D" checkout -q FETCH_HEAD
  fi; }
get Vita3K https://github.com/Vita3K/Vita3K.git 51b2c0be542a3367ff73aa56a885900555b58578 vita3k/packages vita3k/util external/miniz
get libfat16 https://github.com/Vita3K/libfat16.git d9a890b712dcdb46d3d33230997efc59f5ad8d62
get vita-toolchain https://github.com/vitasdk/vita-toolchain.git 43fc1e3c686a1fc035eca583fdfeaa5e6419a61a src
get psvpfsparser https://github.com/Vita3K/psvpfsparser.git f737c47be333c411ef5474e9f89b564a4ba8919f
get libzrif https://github.com/KorewaWatchful/libzrif.git 7d1e69bee7d2f08ea5754eff4463c041aacd49af
get libb64 https://github.com/KorewaWatchful/libb64.git 3896b7a74c70baed0e2f6039a1dbd723e5d5cc8f
B=$(brew --prefix); R=$(cd ../..; pwd); O=$(mktemp -d); trap 'rm -rf "$O"' EXIT; trap 'exit 143' TERM INT HUP
ln -s "$T" "$O/own"   # no spaces in the names below
# psvpfsparser does not notice a full disk: it closes the file it wrote and goes on.
sed "s/^\( *\)outputStream\.close();/\1outputStream.close(); if(!outputStream) return -1;/" psvpfsparser/PfsFile.cpp > "$O/PfsFile.cpp"
[ "$(grep -c "if(!outputStream) return -1;" "$O/PfsFile.cpp")" = 2 ] || { echo "PfsFile.cpp is not as expected"; exit 1; }
I="-I$O/own/shim -IVita3K/vita3k/packages/include -IVita3K/vita3k/util/include -IVita3K/external/miniz -Ilibfat16/include -Ivita-toolchain/src -Ipsvpfsparser -Ilibzrif/include -Ilibb64/include"
CC=clang CXX=clang++
if [ "${1:-}" = rgds ]; then
  K=$R/SRWZ-native/local/sdk; G=$(ls -d "$K"/lib/gcc/aarch64-buildroot-linux-gnu/*); C=$K/aarch64-buildroot-linux-gnu/include/c++/$(basename "$G")
  N=${SRWZ_NDK:-$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin}
  X="--target=aarch64-linux-gnu --sysroot=$K -mcpu=cortex-a55 -ffile-prefix-map=$R=. -B$G"
  CC="$N/clang $X" CXX="$N/clang++ $X -nostdinc++ -isystem $C -isystem $C/aarch64-buildroot-linux-gnu"
  mkdir "$O/fmt"; ln -s "$B/opt/fmt/include/fmt" "$O/fmt/fmt"; I="$I -I$O/fmt -DFMT_HEADER_ONLY"   # not /opt/homebrew/include, which has more than fmt
else I="$I -I$B/opt/openssl@3/include -I$B/opt/fmt/include"; fi
for f in Vita3K/external/miniz/miniz.c $(find libb64/src libzrif/src libfat16/src psvpfsparser -maxdepth 1 -name '*.c'); do echo "$CC -O2 -w $I -c $f -o $O/$(echo "$f" | tr / _).o"; done > "$O/jobs"
for f in "$O/own/unpack.cpp" "$O/PfsFile.cpp" Vita3K/vita3k/packages/src/sce_utils.cpp $(find libb64/src libzrif/src libfat16/src psvpfsparser -maxdepth 1 \( -name '*.cpp' -o -name '*.cc' \) ! -name PfsFile.cpp); do
  W=-w; [ "$f" = "$O/own/unpack.cpp" ] && W=-Wall; echo "$CXX -std=c++23 -O2 $W $I -c $f -o $O/$(echo "$f" | tr / _).o"; done >> "$O/jobs"
tr '\n' '\0' < "$O/jobs" | xargs -0 -n 1 -P "${JOBS:-2}" nice -n 15 sh -c 'eval "$0" || exit 255'
if [ "${1:-}" = rgds ]; then
  mkdir -p ../build/rgds
  $CXX -s -L"$G" --ld-path="$N/ld.lld" -static-libgcc -o ../build/rgds/vitaunpack "$O"/*.o -lcrypto -lz -Wl,--allow-shlib-undefined
  $CC -s -O2 -Wall -L"$G" --ld-path="$N/ld.lld" -o ../build/rgds/xdec "$R/tools/vita/port/xdec.c" -llzma
  ls -la ../build/rgds; exit
fi
clang++ -o ../build/vitaunpack.new "$O"/*.o "$B/opt/openssl@3/lib/libcrypto.a" -L"$B/opt/fmt/lib" -lfmt -lz && mv ../build/vitaunpack.new ../build/vitaunpack
