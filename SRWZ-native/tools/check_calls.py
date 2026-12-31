"""Every direct call (jal, or j to code that opens a stack frame) of a recompiled game must land on a function the
runner knows: lists those that do not.
A call to a missing one parks the game ([guest-branch:missing-target]). Exit code 1 when any is missing.

    python tools/check_calls.py <work folder> <boot ELF name> <end of the main code, hex>
"""
import bisect, re, struct, sys
from pathlib import Path

work, boot, text_end = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3], 16)
raw = (work / 'game' / boot).read_bytes()
phoff, = struct.unpack_from('<I', raw, 28)
offset, base = struct.unpack_from('<2I', raw, phoff + 4)
main = set()  # addresses of the runner's own table (compact_table.py), not of its list of names
table = (work / 'output/register_functions.cpp').read_text()
first = int(re.search(r'FunctionTableBase = (0x[0-9a-f]+)u', table)[1], 16)
for a, b in re.findall(r'^            \{(\d+), (\d+), \w+\},$', table, re.M):
    main.update(range(first + int(a) * 4, first + int(b) * 4, 4))
owners = sorted((int(a, 16), int(b, 16)) for a, b in re.findall(r'\{(0x[0-9a-f]+)u, (0x[0-9a-f]+)u, "', table))
missing, overlays = {}, {}
for elf in sorted((work / 'game/elf').glob('*.elf')):
    b = elf.read_bytes()
    lo, text = struct.unpack_from('<2I', b, 0x108)
    table = (work / f'overlay_build/ov_{elf.stem}.cpp').read_text()
    overlays[elf.stem] = b, lo, lo + 0x40 + text, {int(a, 16) for a in re.findall(r'\{0x([0-9a-f]+)u, &', table)}


def elsewhere(to, who):
    """A function of another overlay that can be loaded together with this one."""
    at = overlays[who][1]
    return any(to in own for _, lo, hi, own in overlays.values() if lo != at)


def within(pc, to):
    """A jump inside one function is a goto in its code and needs no entry."""
    lo, hi = owners[max(bisect.bisect_right(owners, (pc, 1 << 32)) - 1, 0)]
    return lo <= pc < hi and lo <= to < hi


def calls(b, at, lo, hi, own, own_lo, own_hi, who):
    for pc, w in zip(range(lo, hi, 4), struct.unpack_from(f'<{(hi - lo) // 4}I', b, at)):
        to = (w & 0x3ffffff) * 4
        if w >> 26 != 3 and not (w >> 26 == 2 and base <= to < text_end and struct.unpack_from('<I', raw, offset + to - base)[0] >> 15 == 0x27bd8000 >> 15): continue
        if w >> 26 == 2 and who == 'main' and within(pc, to): continue
        known = own if own_lo <= to < own_hi else main
        if who == 'main' and not base <= to < text_end: continue  # into an overlay: looked up when it runs
        if to not in known and not (known is main and not base <= to < text_end and elsewhere(to, who)): missing.setdefault(to, set()).add(who)


calls(raw, offset, base, text_end, set(), 0, 0, 'main')
# The main program's calls into an overlay: one that loads at the same place may have something else there, so only
# an overlay whose code has just ended before the address (a return or a plain jump, its delay slot, padding) counts.
into = {(w & 0x3ffffff) * 4 for w in struct.unpack_from(f'<{(text_end - base) // 4}I', raw, offset) if w >> 26 in (2, 3)}
for name, (b, lo, hi, own) in overlays.items():
    word = lambda a: struct.unpack_from('<I', b, 0x100 + a - lo)[0]
    for to in into:
        if not lo + 0x48 <= to < hi or to in own or word(to) == 0: continue
        at = to - 4
        while at > lo + 0x40 and word(at) == 0: at -= 4
        ends = lambda w: w == 0x03e00008 or w >> 26 == 2 or w >> 16 == 0x1000
        if to - at > 4 and ends(word(at)) or to - at == 4 and ends(word(at - 4)): missing.setdefault(to, set()).add('main > ' + name)
for name, (b, lo, hi, own) in overlays.items(): calls(b, 0x100 + 0x40, lo + 0x40, hi, own, lo, hi, name)
for to, who in sorted(missing.items()): print(hex(to), len(who), ' '.join(sorted(who)[:4]))
print(len(missing), 'call targets without a function')
sys.exit(bool(missing))
