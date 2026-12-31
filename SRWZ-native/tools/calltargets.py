"""Every direct call or tail jump (jal/j) in the main program and the overlays whose target the build does not
register: at run time each one parks the calling thread ([guest-branch:missing-target]).
  python3 tools/calltargets.py <game elf> <overlay elf dir> <main register_functions.cpp> <overlay_build dir> [stable stg_001.cpp]
Prints the missing targets as JSON {program: [addr, ...]}; `main` = the boot program."""
import json, re, struct, sys
from pathlib import Path

def segments(path):
    raw = Path(path).read_bytes()
    phoff, = struct.unpack_from('<I', raw, 28); phnum, = struct.unpack_from('<H', raw, 44)
    for i in range(phnum):
        kind, off, vaddr, _, size = struct.unpack_from('<5I', raw, phoff + 32 * i)
        if kind == 1 and size: yield vaddr, raw[off:off + size]

def calls(segs, lo, hi):
    """(source, target, is_jal) of the jal/j words in [lo, hi)."""
    for vaddr, data in segs:
        for i in range(max(0, lo - vaddr), min(len(data) - 3, hi - vaddr), 4):
            w, = struct.unpack_from('<I', data, i)
            if w >> 26 in (2, 3): yield vaddr + i, ((vaddr + i + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2), w >> 26 == 3

def built(segs, lo, hi):
    """(source, address) of the addresses code in [lo, hi) builds with lui + addiu/ori."""
    for vaddr, data in segs:
        high = {}
        for i in range(max(0, lo - vaddr), min(len(data) - 3, hi - vaddr), 4):
            w, = struct.unpack_from('<I', data, i); op, rs, rt, imm = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xFFFF
            if op == 15: high[rt] = (imm << 16, i)
            elif op in (9, 13) and rs in high and i - high[rs][1] <= 128:
                yield vaddr + i, (high[rs][0] + (imm - 0x10000 if op == 9 and imm & 0x8000 else imm)) & 0xFFFFFFFF
                if rt == rs: del high[rs]

def pointers(segs):
    for vaddr, data in segs:
        for i in range(0, len(data) - 3, 4): yield vaddr + i, struct.unpack_from('<I', data, i)[0]

def table(path):
    return {int(x, 16) for x in re.findall(r'\{0x([0-9a-f]+)u, &', Path(path).read_text().split('kEntries[] = {', 1)[1].split('};', 1)[0])}

def main(game, elfdir, regfile, build, stable=None):
    code = (0x100008, 0x3ef880)
    # The boot program's table: {first slot, last slot, function} (one slot per instruction, last exclusive).
    text = Path(regfile).read_text()
    first = int(re.search(r'FunctionTableBase = 0x([0-9a-f]+)u', text)[1], 16)
    known = {'main': {first + 4 * i for a, b in re.findall(r'^\s*\{(\d+), (\d+), ', text, re.M) for i in range(int(a), int(b))}}
    segs, span = {'main': list(segments(game))}, {'main': code}
    for elf in sorted(Path(elfdir).glob('*.elf')):
        hdr = elf.read_bytes()[0x100:0x140]
        if hdr[:4] != b'MWo3': continue
        base, text = struct.unpack_from('<II', hdr, 8); n = elf.stem
        segs[n], span[n] = list(segments(elf)), (base + 0x40, base + 0x40 + text)
        known[n] = table(stable if stable and n == 'stg_001' else Path(build) / f'ov_{n}.cpp')
    words = {n: {v + i: struct.unpack_from('<I', d, i)[0] for v, d in s for i in range(0, len(d) - 3, 4)} for n, s in segs.items()}
    def starts(n, a):
        """a follows the end of a function in overlay n (or is its first code word)."""
        if n != 'main' and a == span[n][0] + 0x40: return True
        m = words[n]
        for k in range(8, 44, 4):
            w = m.get(a - k)
            if w is None: return False
            if w == 0x03e00008 or w >> 26 == 2: return all(m.get(a - j) == 0 for j in range(4, k - 4, 4))
        return False
    missing, why = {}, {}
    def need(n, a, src, frm):
        if a not in known[n]: missing.setdefault(n, set()).add(a); why.setdefault((n, a), f'{frm}:{src:#x}')
    for frm in segs:
        for src, t, jal in calls(segs[frm], *span[frm]):
            if code[0] <= t < code[1]: need('main', t, src, frm)
            elif frm != 'main' and span[frm][0] <= t < span[frm][1]:
                need(frm, t, src, frm)
            else:
                # Into another overlay: only those where the address really starts a function count.
                for n in segs:
                    if n != 'main' and n != frm and span[n][0] != span.get(frm, (0,))[0] and span[n][0] <= t < span[n][1] and (n == 'compdata' or starts(n, t)): need(n, t, src, frm)
    # Function pointers: only addresses that follow the end of a function count, the rest is data.
    for frm in segs:
        for kind, found in (('code', built(segs[frm], *span[frm])), ('data', pointers(segs[frm]))):
            for src, t in found:
                if t & 3: continue
                for n in ([frm] if frm != 'main' and span[frm][0] <= t < span[frm][1] else [n for n in segs if n == 'main' or frm == 'main' or n == 'compdata']):
                    if span[n][0] <= t < span[n][1] and t not in known[n] and words[n].get(t) and starts(n, t): need(n, t, src, f'{kind}:{frm}')
    for (n, a), s in sorted(why.items()): print(f'{n} {a:#x} from {s}', file=sys.stderr)
    print(json.dumps({n: sorted(v) for n, v in sorted(missing.items())}, indent=1))

if __name__ == '__main__': main(*sys.argv[1:])
