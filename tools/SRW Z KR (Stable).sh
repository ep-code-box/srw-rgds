#!/bin/bash
# BananaOS Ports entry. Keep disc files and the private build on the card.
set -eu
cd "$(dirname "$0")/srwz-kr"
base=$PWD
mkdir -p logs
if [ -f logs/stable.log ]; then mv -f logs/stable.log logs/stable-previous.log; fi
exec >logs/stable.log 2>&1
for file in srwz-stable disc/SLPS_732.70 srwz-kr.iso; do
    [ -s "$file" ] || { echo "Missing $file"; exit 2; }
done
echo '3b11d66357f4ab30ce5a48293f60dafe6e76aeefb41cdccc65aafb1baa96aa4e  disc/SLPS_732.70' | sha256sum -c -
# BananaOS leases the top panel to a port (BANANA_DRM_LEASE_FD) while its menu keeps the bottom one and DRM master.
# raylib opens /dev/dri/card0 itself and was not master there: every drmModeSetCrtc failed (-13) and nothing drew.
# BananaOS's shim hands raylib a copy of the lease when it opens card0.
if [ -n "${BANANA_DRM_LEASE_FD:-}" ] && [ -f /usr/lib/banana/banana-leaseshim.so ]; then
    export LD_PRELOAD="/usr/lib/banana/banana-leaseshim.so${LD_PRELOAD:+ $LD_PRELOAD}"
    echo "drm lease fd $BANANA_DRM_LEASE_FD through banana-leaseshim"
fi
export PS2X_STOP_FILE="$base/logs/stable-stop"
export PS2X_CRASH_DUMP="$base/logs/stable-crash"
export PS2X_MUTE=${PS2X_MUTE:-0}
# GS raster backend: gpu (OpenGL ES 3, default) or cpu ("SRW Z KR (CPU).sh"). [perf] lines in
# logs/stable.log every 2 s: fps (game frames), vblank/s, host fps, gs=gpu|cpu, GS thread load.
export PS2X_GS_BACKEND=gpu
export PS2X_PERF_LOG=${PS2X_PERF_LOG:-2}
export SRWZ_STABLE_Y=1
export SRWZ_PARTIAL_TEX=${SRWZ_PARTIAL_TEX:-1}
echo "stable partial=$SRWZ_PARTIAL_TEX"
echo "gs backend request: $PS2X_GS_BACKEND"
cd disc
exec "$base/srwz-stable" "$PWD/SLPS_732.70" "$base/srwz-kr.iso"
