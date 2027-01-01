#!/usr/bin/env python3
"""pack_check.py <set> <SRWZ-native/local>: stops if a set holds a file that does not belong there, recompiled game code, or any
32 bytes in a row of a game's boot program, overlays or modules (padding and simple patterns apart)."""
import glob, hashlib, os, re, subprocess, sys
S, L = sys.argv[1:3]; bad = []
MAY = re.compile(r"srw-engine|libarmvu\.so|pick|launch\.sh|update\.py|abi|version|README\.txt|(settings|programs|licenses)/[A-Za-z0-9][A-Za-z0-9._-]*")
files = [os.path.relpath(os.path.join(d, f), S) for d, _, fs in os.walk(S) for f in fs]
bad += [f"{f}: no business here" for f in files if not MAY.fullmatch(f)]
nm = subprocess.run(["/opt/homebrew/opt/llvm/bin/llvm-nm", f"{L}/engine/srw-engine.full"], capture_output=True, text=True).stdout
bad += [f"recompiled code: {x}" for x in re.findall(r"\S*_0x[0-9a-f]+PhP12R5900Context\S*|\S*\d+ov_\S*", nm)[:5]]
boots = [p for g in ("impact", "alpha2", "alpha3", "ogs", "ogg", "best-kr") for p in glob.glob(f"{L}/{g}/game/S[LC]*_*") + glob.glob(f"{L}/{g}/game/**/*.IRX", recursive=True) + glob.glob(f"{L}/{g}/game/elf/*.elf")]
if len([b for b in boots if re.search(r"/S[LC]", b)]) < 6: bad.append(f"not all the boot programs are here to compare with: {[os.path.relpath(b, L) for b in boots][:12]}")
blocks = {}
for b in boots:
    d = open(b, "rb").read()
    for i in range(0, len(d) - 31, 32):
        k = d[i:i + 32]
        if len(set(k)) >= 12: blocks.setdefault(k, (b, i))
print(f"{len(boots)} game files, {len(blocks)} blocks of 32 bytes to look for")
# A hit is followed to both sides: how long the same bytes go on is what tells a copied piece from a table that every program has
# (counting numbers, powers of ten, names of the C++ library). Those that were looked at are in pack_known.txt, by their hash.
known = {l.split()[0] for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pack_known.txt")) if l.strip() and l[0] != "#"} if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pack_known.txt")) else set()
data = {}
for f in files:
    d, i, n = open(f"{S}/{f}", "rb").read(), 0, 0
    while i < len(d) - 31:
        hit = blocks.get(d[i:i + 32])
        if not hit: i += 1; continue
        b, at = hit; g = data.setdefault(b, open(b, "rb").read()); lo, hi = 0, 32
        while i - lo > 0 and at - lo > 0 and d[i - lo - 1] == g[at - lo - 1]: lo += 1
        while i + hi < len(d) and at + hi < len(g) and d[i + hi] == g[at + hi]: hi += 1
        same = d[i - lo:i + hi]; key = hashlib.sha256(same).hexdigest()[:16]
        if key not in known: n += 1; print(f"  {key} {len(same):5} bytes  {f} at {i - lo:#x} = {os.path.relpath(b, L)} at {at - lo:#x}: {same[:44]!r}")
        i += hi
    if n: bad.append(f"{f}: {n} pieces that a game has too")
print("\n".join(bad) or "nothing of a game in there"); sys.exit(bool(bad))
