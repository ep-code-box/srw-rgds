"""Do two games share code, and does a disc need a build of its own? One table for any number of boot files.

    python tools/compare_games.py <boot ELF>...

same: functions equal in every byte at the same address (only these could run from another game's build).
shape: functions equal once addresses and offsets into data are left out (the same source, linked elsewhere).
Both are shares of the row's code, counted in instructions; functions of fewer than 8 are left out.
"""
import struct, sys, zlib
from collections import defaultdict
from pathlib import Path
RET = 0x03e00008


def code(path):
    raw = Path(path).read_bytes()
    off, n = struct.unpack_from('<I', raw, 28)[0], struct.unpack_from('<H', raw, 44)[0]
    for s in (struct.unpack_from('<8I', raw, off + i * 32) for i in range(n)):
        if s[0] == 1 and s[4]: yield s[2], struct.unpack_from(f'<{s[4] // 4}I', raw, s[1])


def mask(w):
    op, rs = w >> 26, w >> 21 & 31
    if op in (2, 3): return op << 26
    if op == 15: return w & 0xffff0000
    if rs != 29 and (op in (9, 13, 25, 26, 27, 30, 31) or op >= 32): return w & 0xffff0000
    return w


def functions(path):
    out = []
    for base, w in code(path):
        start = 0
        for i, x in enumerate(w):
            if x != RET: continue
            while start < i and w[start] == 0: start += 1
            body = w[start:i + 2]
            if 8 <= len(body) <= 20000 and all(x >> 26 not in (0x13, 0x3b, 0x1d) for x in body):  # not data
                out.append((base + start * 4, body, tuple(map(mask, body))))
            start = i + 2
    return out


if __name__ == '__main__':
    games = {Path(p).name: functions(p) for p in sys.argv[1:]}
    exact = {g: {(a, b) for a, b, _ in f} for g, f in games.items()}
    shape = {g: {m for _, _, m in f} for g, f in games.items()}
    for g, f in games.items():
        total = sum(len(b) for _, b, _ in f)
        print(f'{g}  functions {len(f)}  instructions {total}')
        for o in games:
            if o == g: continue
            same = sum(len(b) for a, b, _ in f if (a, b) in exact[o]) / total * 100
            like = sum(len(b) for _, b, m in f if m in shape[o]) / total * 100
            print(f'    against {o}: same {same:5.1f}%  shape {like:5.1f}%')
        others = set().union(*(shape[o] for o in games if o != g))
        print(f'    against all others: shape {sum(len(b) for _, b, m in f if m in others) / total * 100:5.1f}%')
