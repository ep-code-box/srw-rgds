#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
git submodule update --init --depth 1
patch=$PWD/../tools/srwz-runtime.patch
if ! git -C third_party/PS2Recomp apply --check --reverse "$patch" 2>/dev/null; then
    git -C third_party/PS2Recomp apply "$patch"
fi
mkdir -p local
test -d local/raylib || git clone --depth 1 -b 5.5 https://github.com/raysan5/raylib.git local/raylib
cmake -S third_party/PS2Recomp -B local/host -G Ninja -DPS2X_BUILD_RUNTIME=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_BUILD_TEST=OFF -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build local/host -j 4 --target ps2_analyzer ps2_recomp
if ! test -d local/sdk; then
    sdk=$(mktemp -d "$PWD/local/sdk.XXXXXX")
    docker run --rm --platform linux/amd64 -v rgds-armsx2-work:/work:ro rgds-armsx2-builder:24.04 bash -ec '
    host=/work/output/rgds/host
    tar cf - -C "$host/aarch64-buildroot-linux-gnu/sysroot" usr/include usr/lib lib \
      -C "$host/opt/ext-toolchain" aarch64-buildroot-linux-gnu/include/c++ lib/gcc/aarch64-buildroot-linux-gnu/14.3.0
    ' | tar xf - -C "$sdk"
    ln -s lib "$sdk/lib64"
    ln -s lib "$sdk/usr/lib64"
    mkdir -p "$sdk/usr/bin"
    mv "$sdk" local/sdk
fi
if ! test -d local/best-kr/game; then
    python3.12 tools/prepare_best_kr.py "${1:?original ISO}" "${2:?Korean xdelta}"
fi
if ! test -f local/best-kr/entries.txt; then
    python3.12 tools/recompile_best.py main
    python3.12 tools/best_entries.py
fi
python3.12 tools/recompile_best.py
bash ../tools/srwz-mac.sh
python3.12 tools/stage_best.py --disc --runner
