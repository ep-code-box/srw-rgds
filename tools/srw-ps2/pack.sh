#!/usr/bin/env bash
# Lays out one set of the engine in SRWZ-native/local/engine/sets/<N> and packs it for a release:
#   tools/srw-ps2/pack.sh <N>             -> local/engine/release/srw-ps2-rgds-abi<abi>.zip
# The tag is ps2-<N>; what stands under "## 바뀐 것" in the release's notes is shown on the device, six points at most.
# Only the engine goes in. No game file (games/*.so), disc, save, picture or log: the check below stops at anything else.
set -euo pipefail
N=${1:?number}; [[ $N =~ ^[1-9][0-9]*$ ]]; cd "$(dirname "$0")/../.."; R=$PWD L=$PWD/SRWZ-native/local C=$PWD/SRWZ-native/config T=$PWD/tools/srw-ps2
E=$L/engine S=$L/engine/sets/$N; mkdir -p "$E/sets"   # this one and the one before it stay
find "$E/sets" -mindepth 1 -maxdepth 1 ! -name $((N - 1)) -exec rm -rf {} +; rm -rf "$E/release"; mkdir -p "$S"/{settings,programs,licenses} "$E/release"
abi=$(sed -n 's/^#define PS2X_GAME_ABI \([0-9]*\)$/\1/p' "$L/rgds-display-fast/runtime/include/ps2_game_module.h")
cp "$E/srw-engine" "$E/libarmvu.so" "$T/launch.sh" "$T/update.py" "$S/"; cp "$R/vita/build/pick" "$S/pick"
echo "$abi" > "$S/abi"; echo "$N" > "$S/version"
for g in srw-impact:impact srw-alpha2:alpha2 srw-alpha3:alpha3 srw-ogs:ogs srw-ogg:ogg srwz-display:srwz; do
    f=$C/${g#*:}-settings.txt   # without the remarks, and without what names places in a game's code (games/<name>.conf, install.sh)
    [ ! -f "$f" ] || grep -E '^(SRWZ|PS2X)_[A-Z0-9_]+=[0-9.]+$' "$f" > "$S/settings/${g%%:*}.conf" || true
    [ ! -s "$E/programs/${g%%:*}.txt" ] || cp "$E/programs/${g%%:*}.txt" "$S/programs/"
done
A=$R/ARMSX2 P=$R/ARMSX2/platforms/android/app/src/main/cpp/3rdparty D=$S/licenses
cp "$R/LICENSE" "$D/srw-rgds-GPL-3.txt"; cp "$R/SRWZ-native/third_party/PS2Recomp/LICENSE" "$D/PS2Recomp-GPL-3.txt"; cp "$A/COPYING.GPLv3" "$D/PCSX2-ARMSX2-GPL-3.txt"
cp "$L/raylib/LICENSE" "$D/raylib.txt"; cp "$T/licenses/qoa-qoi.txt" "$D/"; cp "$L/host/_deps/sse2neon-src/LICENSE" "$D/sse2neon.txt"; cp "$P/zstd/LICENSE" "$D/zstd.txt"
cp "$A/bin/docs/ThirdPartyLicenses.html" "$D/PCSX2-ThirdPartyLicenses.html"   # also of the parts without a file of their own
cp "$P/sdl3/LICENSE.txt" "$D/SDL3.txt"
for l in $(grep -- '-o bin/libarmvu.so' "$L/vujit/lib/cmds" | grep -oE '3rdparty/[A-Za-z0-9_-]+/lib' | cut -d/ -f2 | sort -u); do   # all that is linked into libarmvu.so
    for f in "$A/3rdparty/$l"/{LICENSE,LICENSE.txt,LICENCE,LICENCE.txt,COPYING.TXT,GPL.txt,DemanglerLicenseGPL.txt} "$T/licenses/$l.txt"; do
        if [ -f "$f" ]; then cp "$f" "$D/$l.txt"; continue 2; fi
    done
    [ "$l" = sdl3 ] || { echo "no licence for $l"; exit 1; }
done
cp "$T/README.txt" "$S/README.txt"
chmod 755 "$S"/{srw-engine,pick,launch.sh,update.py}
# What must not be in there
if LC_ALL=C grep -rl -e "$HOME" -e "/Users/" -e "$(id -un)" "$S"; then echo "this Mac's names are in the files above"; exit 1; fi
mail=$(git config user.email || true)
if LC_ALL=C grep -rlE 'BEGIN [A-Z ]*PRIVATE KEY' "$S" || { [ -n "$mail" ] && LC_ALL=C grep -rlF "$mail" "$S"; }; then echo "private things are in the files above"; exit 1; fi
# Addresses of a home network; 192.168.1.42 is an example in a text of PCSX2's.
if LC_ALL=C grep -rhoaE '192\.168\.[0-9]+\.[0-9]+' "$S" | grep -vxF 192.168.1.42; then echo "addresses of a network, above"; exit 1; fi
if grep -rlE 'GREY_STORE' "$S/settings"; then echo "a place in a game's code"; exit 1; fi
python3 "$T/pack_check.py" "$S" "$L"
(cd "$S" && zip -qr -X "$E/release/srw-ps2-rgds-abi$abi.zip" . -x '.*')
unzip -l "$E/release/srw-ps2-rgds-abi$abi.zip"; ls -la "$E/release"
