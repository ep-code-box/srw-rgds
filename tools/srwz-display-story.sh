#!/usr/bin/env bash
# Real-time GPU smoke routes. Check the captured screens after the run since
# a successful stop by itself cannot distinguish a menu from a dialogue.
set -euo pipefail
cd "$(dirname "$0")/.."
export SRWZ_BIN=${SRWZ_BIN:-$PWD/artifacts/srwz-display/roms/ports/srwz-kr/srwz-display}
common='1350:START+35,1700:START+35,2050:START+35,2400:START+35,2800:START+35,3100:START+35,3900:CIRCLE+20'
confirm='4900:CIRCLE+15,5400:UP+8,5700:CIRCLE+15,6080:CIRCLE+15,6550:START+15,7150:CIRCLE+12,7740:CIRCLE+12,8240:CIRCLE+12'
case "${1:-female}" in
    female)
        export TICKS=8650 SMOKE_TIMEOUT=295
        pad="$common,4520:RIGHT+12,$confirm"
        shots=3800,4370,4800,5600,5900,6350,7350,8530
        ;;
    male)
        export TICKS=12000 SMOKE_TIMEOUT=380
        pad="$common,$confirm,8800:CIRCLE+12,9300:CIRCLE+12,9800:CIRCLE+12,10300:CIRCLE+12,10800:CIRCLE+12,11300:CIRCLE+12"
        shots=4370,5900,7350,8530,10000,11900
        ;;
    *) echo 'Usage: srwz-display-story.sh [female|male]' >&2; exit 2;;
esac
export SRWZ_ENV="SRWZ_STABLE_Y=1 SRWZ_PARTIAL_TEX=1 PS2X_VU1_STATS=1 PS2X_PAD_SCRIPT=$pad PS2X_GS_DUMP=$shots"
exec bash tools/srwz-mesa-test.sh
