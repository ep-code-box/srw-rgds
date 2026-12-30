#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TARGET=${1:-libretro-armsx2-rgds}
case "$TARGET" in
    libretro-armsx2-rgds|libretro-armsx2-rebuild-rgds|libretro-armsx2-reconfigure-rgds|libretro-armsx2-dirclean-rgds|configure|rgds) ;;
    *) echo "Usage: $0 [rgds|libretro-armsx2-rgds|libretro-armsx2-rebuild-rgds|libretro-armsx2-reconfigure-rgds|libretro-armsx2-dirclean-rgds|configure]" >&2; exit 2 ;;
esac
docker info >/dev/null
docker build --platform linux/amd64 -t rgds-armsx2-builder:24.04 -f "$ROOT/tools/Dockerfile.rgds" "$ROOT/tools"
mkdir -p "$ROOT/artifacts"
{
    for repo in BananaLinux ARMSX2; do
        printf '%s ' "$repo"
        git -C "$ROOT/$repo" rev-parse HEAD
        git -C "$ROOT/$repo" status --short
    done
} > "$ROOT/artifacts/source-versions.txt"
# Linux's case-sensitive volume holds sources, toolchain and incremental output.
# The Bootlin SDK in the board defconfig requires an x86_64 Linux host.
if docker container inspect rgds-armsx2-build >/dev/null 2>&1; then
    if [ "$(docker inspect -f '{{.State.Running}}' rgds-armsx2-build)" = true ]; then
        echo 'A build is already running. Follow it with: docker logs -f rgds-armsx2-build' >&2
        exit 1
    fi
    docker rm rgds-armsx2-build >/dev/null
fi
# Detached execution keeps the build alive if the terminal/chat disconnects.
docker run --detach --platform linux/amd64 --name rgds-armsx2-build \
    -v rgds-armsx2-work:/work \
    -v "$ROOT:/source:ro" -v "$ROOT/artifacts:/export" \
    -e "RGDS_TARGET=$TARGET" -e "RGDS_JOBS=${RGDS_JOBS:-3}" \
    rgds-armsx2-builder:24.04 bash /source/tools/build-rgds-container.sh
docker logs --follow rgds-armsx2-build
BUILD_STATUS=$(docker wait rgds-armsx2-build)
exit "$BUILD_STATUS"
