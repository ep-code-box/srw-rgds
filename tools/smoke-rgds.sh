#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'This loader check requires an ARM64 Linux Docker host (such as Colima on Apple Silicon).' >&2; exit 2 ;;
esac
mkdir -p "$ROOT/artifacts"
docker run --rm --platform linux/amd64 \
    -v rgds-armsx2-work:/work -v "$ROOT:/source:ro" \
    rgds-armsx2-builder:24.04 bash -c '
set -euo pipefail
SDK=/work/output/rgds/host
SYSROOT=$SDK/aarch64-buildroot-linux-gnu/sysroot
CORE=/work/output/rgds/target/usr/lib/libretro/armsx2_libretro.so
"$SDK/bin/aarch64-linux-gcc" -Wall -Wextra -Werror -O2 \
    -I/source/ARMSX2/3rdparty/libretro /source/tools/smoke-libretro.c \
    -ldl -o /work/smoke-libretro
"$SYSROOT/lib/ld-linux-aarch64.so.1" \
    --library-path "$SYSROOT/lib:$SYSROOT/usr/lib" /work/smoke-libretro "$CORE"
' | tee "$ROOT/artifacts/smoke-libretro.txt"
