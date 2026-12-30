#!/usr/bin/env bash
# Usage: SRWZ_BIN=/absolute/path/to/runner bash tools/srwz-story-test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
report=$(mktemp)
trap 'rm -f "$report"' EXIT
TICKS=5300 SRWZ_ENV='SRWZ_STABLE_Y=1 PS2X_PAD_SCRIPT=1350:START+35,1700:START+35,2050:START+35,2400:START+35,2800:START+35,3100:START+35,3500:CIRCLE+35,3900:CIRCLE+30,4400:CIRCLE+35,4900:CIRCLE+35 PS2X_GS_DUMP=3300,3700,4100,4600,5200' bash tools/srwz-mesa-test.sh | tee "$report"
python3 - "$report" <<'PY'
from pathlib import Path
import sys, re
log = Path(sys.argv[1]).read_text()
run = Path(log.splitlines()[0])
if not re.search(r'buttons=CIRCLE', log) or '[srwz] normalized' not in log:
    raise SystemExit("Expected scripted confirmation and GPU field normalization")
frames = [p for p in run.glob("gsdump_*.rgba") if int(p.stem.split('_')[1]) >= 4000]
if len(frames)<2 or not any(len(set(p.read_bytes()[:640*448*4:4]))>8 for p in frames):
    raise SystemExit("No detailed frames after scenario selection")
print("Inspect the scenario screenshots in", run)
PY
