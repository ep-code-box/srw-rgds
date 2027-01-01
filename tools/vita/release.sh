#!/bin/sh
# Packs what goes on a card: vita/build/release/srw-vita-rgds.zip, to be unpacked in roms/ports.  tools/vita/release.sh <version> [own]
# No game, licence or translation goes in: the player puts those into srw-vita/install (port/README.txt).
# What is given away has nothing that decrypts: the player opens the game with Vita3K. "own" makes srw-vita-rgds-own.zip, which
# has vitaunpack and takes packages; it holds keys and code without a licence (psvpfstools, libzrif): not to be given away.
# Cards update themselves from the release (port/update.py): its tag is vita-<version>, the version numbers and dots only, the zip's
# name stays as it is, and what stands under "## 바뀐 것" in its notes is shown to the player, six points at most.
# Needs what tools/vita/build.sh needs; builds what is missing or older than its source.
set -eu; cd "$(dirname "$0")/../.."; R=$PWD; T=$R/tools/vita; O=$R/vita/build; V=${1:?version}; W=$O/release; N=srw-vita-rgds
case "${2:-}" in "") OWN=;; own) OWN=1; N=$N-own;; *) echo "the second word is own, or nothing"; exit 1;; esac
newer() { [ ! -f "$1" ] || [ -n "$(find $2 -newer "$1" -type f ! -name '.*' | head -1)" ]; }
if newer "$O/dcgl-server" "$T/bridge.sh $T/capture.c $R/vita/dragonscrown-r36s/tools/dcgl"; then sh "$T/bridge.sh"; fi
if newer "$O/dcrt/dcrt" "$T/build.sh $T/dcrt.patch $(ls "$T"/*.c | grep -v -e hello32 -e capture | tr '\n' ' ')"; then sh "$T/build.sh"; fi
if newer "$O/pick" "$T/port/pick.c"; then sh "$T/port/build.sh"; fi
if newer "$O/rgds/xdec" "$T/unpack $T/port/xdec.c"; then sh "$T/unpack/build.sh" rgds; fi
rm -rf "$W/srw-vita" "$W/SRW Vita.sh" "$W/$N.zip"; mkdir -p "$W/srw-vita/install" "$W/srw-vita/lib32" "$W/srw-vita/licenses"; S=$W/srw-vita
cp "$O/dcrt/dcrt" "$O/dcrt/libsdlmini.so" "$O/dcgl-server" "$O/libdcglshim.so" "$O/pick" "$O/rgds/xdec" "$S/"; [ -z "$OWN" ] || cp "$O/rgds/vitaunpack" "$S/"
python3 "$T/port/frames.py" "$R/vita/ref/PlayStation-Vita-1101-FL.png" "$S/frames"
cp "$T/port/play.sh" "$T/port/menu.sh" "$T/port/setup.py" "$T/port/update.py" "$T/port/vita3k.py" "$T/port/selfelf.py" "$T/server.sh" "$S/"; sed "s/root@[0-9.]*:/root@rgds:/" "$T/install.py" > "$S/install.py"   # its functions; setup.py uses them
for f in "$R"/vita/lib32/*.so*; do cp -L "$f" "$S/lib32/"; done
printf '#!/bin/sh\nexec "$(dirname "$0")/srw-vita/menu.sh"\n' > "$W/SRW Vita.sh"   # as install.py writes it
printf '%s\n' "$V" > "$S/VERSION"
text() { { printf '\357\273\277'; sed "s/@VERSION@/$V/"; } | sed 's/$/\r/'; }   # for Windows' Notepad too
{ [ -z "$OWN" ] || printf '이 묶음은 본인용입니다. 아래 2번의 방법 대신 게임 pkg, work.bin, 업데이트 pkg, 한글 패치 zip을\n그대로 srw-vita/install 폴더에 넣어도 설치됩니다. 남에게 나누어 주지 마세요.\n\n\n'; cat "$T/port/README.txt"; } | text > "$S/README.txt"
text > "$S/install/README.txt" <<'END'
이 폴더에 Vita3K로 푼 게임(zip, 7z, 폴더)과 한글 패치 zip을 넣고 RG DS에서 SRW Vita를 실행하세요.
자세한 내용은 위 폴더의 README.txt에 있습니다.
END
L=$S/licenses; D=$R/vita/dragonscrown-r36s; P=$D/third_party
cp "$R/LICENSE" "$L/srw-rgds-GPL-3.txt"; cp "$D/LICENSE" "$L/dragonscrown-r36s-GPL-3.txt"; cp "$D"/licenses/*.txt "$L/"
cp "$P/SPIRV-Cross/LICENSE" "$L/SPIRV-Cross.txt"; cp "$P/glslang/LICENSE.txt" "$L/glslang.txt"; cp "$P/fmt/LICENSE" "$L/fmt.txt"; cp "$P/etcpak/LICENSE.txt" "$L/etcpak.txt"
cp "$T/h264/COPYING.LGPLv2.1" "$L/FFmpeg-LGPL-2.1.txt"
if [ -n "$OWN" ]; then cp "$R/vita/ref/libfat16/LICENSE" "$L/libfat16.txt"; cp "$R/vita/ref/libb64/LICENSE" "$L/libb64.txt"; cp "$R/vita/ref/vita-toolchain/COPYING" "$L/vita-toolchain.txt"; fi
for p in libfreetype6 libpng16-16t64 libbz2-1.0 libbrotli1; do   # Ubuntu's libraries of lib32
  ar p "$R/vita/deb/$p.deb" data.tar.zst | zstd -dq | tar -xO "./usr/share/doc/$p/copyright" > "$L/$p.txt"; done
sed -n '/Copyright (C)/,/^\*\//p' "$O/dcrt/inc/zlib.h" | sed '/^\*\//d' > "$L/zlib.txt"; grep -q "provided 'as-is'" "$L/zlib.txt"
if grep -rIl -e "$(id -un)" -e "$HOME" "$W" || LC_ALL=C grep -rl -e "$HOME" "$W"; then echo "this Mac's names are in the files above"; exit 1; fi
if find "$W" \( -name '*.pkg' -o -name '*.rif' -o -name '*.bin' -o -name '*.elf' -o -name '*.xdelta' -o -name '*.cpk' \) | grep .; then echo "these are not ours to give"; exit 1; fi
if [ -z "$OWN" ] && { [ -e "$S/vitaunpack" ] || LC_ALL=C grep -rlE 'F00D|PfsFile|psvpfs|sce_ng_pfs' "$S" --exclude-dir=licenses; }; then echo "something that decrypts is in there"; exit 1; fi
find "$W" -name '.DS_Store' -delete; chmod 755 "$W/SRW Vita.sh" "$S"/*.sh "$S"/*.py "$S/dcrt" "$S/dcgl-server" "$S/pick" "$S/xdec"
(cd "$W" && COPYFILE_DISABLE=1 zip -qrX9 $N.zip "SRW Vita.sh" srw-vita); rm -rf "$S" "$W/SRW Vita.sh"
unzip -l "$W/$N.zip" | tail -60; shasum -a 256 "$W/$N.zip"; ls -la "$W"
