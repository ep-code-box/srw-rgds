#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../SRWZ-native"
docker run --rm --platform linux/amd64 -v rgds-armsx2-work:/work -v "$PWD:/srw:ro" -v "$PWD/local/best-kr:/private-build" rgds-armsx2-builder:24.04 bash -ec '
export PATH="/work/output/rgds/host/bin:$PATH"
cd /work
cmake -S /srw/third_party/PS2Recomp -B srw-build -G Ninja \
 -DCMAKE_TOOLCHAIN_FILE=/work/output/rgds/host/share/buildroot/toolchainfile.cmake \
 -DFETCHCONTENT_SOURCE_DIR_RAYLIB=/srw/local/raylib \
 -DFETCHCONTENT_SOURCE_DIR_SSE2NEON=/srw/local/host/_deps/sse2neon-src \
 -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O2 -DNDEBUG -I/work/output/rgds/host/aarch64-buildroot-linux-gnu/sysroot/usr/include/libdrm" \
 -DPLATFORM=DRM -DGRAPHICS=GRAPHICS_API_OPENGL_ES2 \
 -DPS2X_BUILD_ANALYZER=OFF -DPS2X_BUILD_RECOMP=OFF -DPS2X_BUILD_TEST=OFF \
 -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=OFF \
 -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_ENABLE_RUNTIME_LOGS=OFF \
 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O2 -DNDEBUG -mtune=cortex-a55" \
 -DPS2X_GAME_DIR=/private-build/output -DPS2X_OVERLAY_DIR=/private-build/overlay_build
cmake --build srw-build -j4 --target "${1:-ps2_runtime}"
' bash "${1:-ps2_runtime}"
