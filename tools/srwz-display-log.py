#!/usr/bin/env python3
"""Summarize a single BananaOS Display run. Do not infer guest speed from host Hz."""
import argparse
import collections
from pathlib import Path
import re
import statistics

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("log", type=Path)
parser.add_argument("--start", type=float, default=0, help="first perf interval end time (seconds)")
parser.add_argument("--end", type=float, default=float("inf"), help="last perf interval end time")
args = parser.parse_args()
if args.end < args.start:
    parser.error("--end precedes --start")
lines = args.log.read_text(errors="replace").splitlines()
numbers = re.compile(r'([a-zA-Z0-9/]+)=([0-9]+(?:\.[0-9]+)?)')
perf = []
last = {}
entries = collections.Counter()
problems = []
for line in lines:
    if "display build=" in line:
        print(line)
    if any(x in line for x in ("missing-target", "[crash]", "[ee:thread-end]", "[aot-budget]", "unresolved request", "[aot] unmapped")):
        problems.append(line[:120])
    if "[perf]" in line:
        sample = {k:float(v) for k,v in numbers.findall(line)}
        if "fps" in sample and args.start <= sample.get("t",0) <= args.end:
            perf.append(sample)
    elif "[aot] compiled=" in line:
        last = {k:int(v) for k,v in numbers.findall(line)}
    elif "[srwz:vu1]" in line:
        entry = re.search(r'image=([0-9a-f]+) pc=([0-9a-f]+).* pairs=(\d+)',line)
        if entry:
            entries[entry[1] + "/" + entry[2]] = int(entry[3])
if perf:
    print(f"Perf intervals ending at {perf[0]['t']:g}–{perf[-1]['t']:g}s ({len(perf)} samples)")
    for field in ("fps", "vblank/s", "host", "vuWall", "gsbusy", "readback"):
        values = [sample[field] for sample in perf if field in sample]
        if values:
            print(f"{field:>10}  median {statistics.median(values):6.1f}  min {min(values):6.1f}  max {max(values):6.1f}")
else:
    print("No perf intervals in this window")
if last:
    total = last["compiled"] + last.get("fallback",0)
    print("Last cumulative AOT sample, entire run",last)
    if total:
        for field in ("packed", "reused", "fallback"):
            if field in last:
                print(f"{field:>10}  {100*last[field]/total:.2f}% of guest pairs")
if entries:
    print("Largest cumulative VU1 entries, including reused work")
    for name,count in entries.most_common(4):
        print(f"{name}  {count} pairs")
if problems:
    print(f"Runtime problems ({len(problems)})")
    print(*problems[:5],sep="\n")
    raise SystemExit(1)
if not perf:
    raise SystemExit(2)
