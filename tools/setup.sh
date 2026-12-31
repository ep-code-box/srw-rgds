#!/usr/bin/env bash
# From a fresh clone to a game's RG DS executable. Your own disc image is the only thing not fetched.
#   tools/setup.sh <game> <disc.iso>      game: alpha2 alpha3 impact ogs ogg (addresses are those of the Korean patches)
# Needs: macOS or Linux with git, cmake, ninja, python3.12, a C++20 compiler and the Android NDK 28
# (its clang does the cross build; SRWZ_NDK=<.../toolchains/llvm/prebuilt/<host>/bin> if it is elsewhere).
# Result: SRWZ-native/local/<game>/srw-<game>. A .chd: chdman extractdvd -i x.chd -o x.iso first.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD game=${1:?game} iso=$(cd "$(dirname "${2:?disc image}")" && pwd)/$(basename "$2")
case $game in alpha2) boot=SLPS_252.28 ;; alpha3) boot=SLPS_255.37 ;; impact) boot=SLPS_251.04 ;; ogs) boot=SLPS_257.33 ;; ogg) boot=SLPS_258.36 ;; *) sed -n 3p "$0"; exit 2 ;; esac
[ -d SRWZ-native/third_party/PS2Recomp/ps2xRecomp ] || git submodule update -q --init SRWZ-native/third_party/PS2Recomp
if [ ! -d ARMSX2 ]; then # only its copies of libchdr, lzma and zstd are compiled here
    git clone -q --filter=blob:none --no-checkout https://github.com/ARMSX2/ARMSX2 ARMSX2
    git -C ARMSX2 sparse-checkout set 3rdparty/libchdr 3rdparty/lzma platforms/android/app/src/main/cpp/3rdparty/zstd
    git -C ARMSX2 checkout -q 3df0d59f0d7d6efe66521c7c2b9ff9b10fc96a15
fi
cd SRWZ-native; L=$PWD/local ps2=$PWD/third_party/PS2Recomp; mkdir -p local
[ -d local/raylib ] || git clone -q --depth 1 -b 5.5 https://github.com/raysan5/raylib.git local/raylib
git -C local/raylib apply --check --reverse "$root/tools/raylib.patch" 2>/dev/null || git -C local/raylib apply "$root/tools/raylib.patch"
if [ ! -d local/sdk ]; then # the device's C/C++ and graphics libraries and headers
    mkdir local/sdk.new
    curl -fsSL https://github.com/ep-code-box/srw-rgds/releases/download/sdk-1/rgds-sdk.tar.xz | tar xJf - -C local/sdk.new
    mv local/sdk.new local/sdk
fi
if [ ! -d local/rgds-display-fast/src ]; then # the runtime: the public one and our three patches
    mkdir -p local/rgds-tuned/src local/rgds-display-fast
    git -C "$ps2" archive HEAD ps2xRuntime ps2xIOP CMakeLists.txt | tar xf - -C local/rgds-tuned/src
    mv local/rgds-tuned/src/ps2xRuntime local/rgds-tuned/base
    patch -s -d local/rgds-tuned/base -p1 -F0 -f < ../tools/srwz-base.patch
    cp -R local/rgds-tuned/base local/rgds-display-fast/runtime
    patch -s -d local/rgds-display-fast/runtime -p1 -F0 -f < ../tools/srwz-display.patch
    cp -R local/rgds-tuned/src local/rgds-display-fast/src.new
    patch -s -d local/rgds-display-fast/src.new/ps2xIOP -p1 -F0 -f < ../tools/srwz-display-iop.patch
    ln -s ../runtime local/rgds-display-fast/src.new/ps2xRuntime
    mv local/rgds-display-fast/src.new local/rgds-display-fast/src
fi
if [ ! -x local/host/ps2xRecomp/ps2_recomp ]; then # the translator, for this computer
    git -C "$ps2" apply --check --reverse "$root/tools/srw-recomp.patch" 2>/dev/null || git -C "$ps2" apply "$root/tools/srw-recomp.patch"
    cmake -S "$ps2" -B local/host -G Ninja -DPS2X_BUILD_RUNTIME=OFF -DPS2X_BUILD_STUDIO=OFF -DPS2X_BUILD_TEST=OFF \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 > local/host.log
    cmake --build local/host --target ps2_analyzer ps2_recomp >> local/host.log
fi
py=$(command -v python3.12 || command -v python3)
if [ ! -d "local/$game/output" ]; then
    mkdir -p "local/$game/game/elf"
    "$py" tools/iso9660.py "$iso" --extract "$boot" SYSTEM.CNF --out "local/$game/game" > /dev/null
    case $game in # where each game keeps its overlays
        alpha2) "$py" tools/extract_overlays.py --out "local/$game/game/elf" "$iso" ;;
        alpha3) mkdir -p "local/$game/tmp"; "$py" tools/iso9660.py "$iso" --extract DATA/STAGE.BIN --out "local/$game/tmp" > /dev/null
                "$py" tools/extract_overlays.py --out "local/$game/game/elf" "local/$game/tmp/DATA/STAGE.BIN"; rm -r "local/$game/tmp" ;;
        ogg) mkdir -p "local/$game/tmp"; "$py" tools/iso9660.py "$iso" --extract OL/{MPOL,EXOL,MMOL,SBOL,W1OL,W2OL,W3OL}.BIN --out "local/$game/tmp" > /dev/null
             "$py" tools/extract_overlays.py --out "local/$game/game/elf" "local/$game"/tmp/OL/*.BIN; rm -r "local/$game/tmp" ;;
    esac
    "$py" tools/recompile_game.py "$game"
fi
bash ../tools/srw-game.sh "$game" fast
