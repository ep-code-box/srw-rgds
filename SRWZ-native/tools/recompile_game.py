"""Recompiler inputs for another game that runs on SRW Z's runtime, from local/<game>/game: the (patched)
boot file and elf/ with the overlays (tools/extract_overlays.py). GAMES below says where each one's code is.
The boot files have no usable section headers: an analysis copy gets its own, so that only code is
read as code. The boot file itself is never changed.

    python tools/recompile_game.py <game> [main] [overlays]
"""
import functools, re, os, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import overlays as ov
from compact_table import compact
root = Path(__file__).resolve().parents[1]
GAMES = {
    # text_end: after the last jr ra and its delay slot; VU code and data follow.
    # symbols: the boot file still has its sections and symbol table, so it is analysed as it is.
    # guest: C library functions that stay the game's own code: these take doubles in 64-bit a0, the runtime's handlers floats in f12.
    # general: more settings of the translator (ps2recomp/types.h says what they do).
    # patch: what the Korean patch put into the data area, or (ogs, ogg) the static initialisers behind the data. segment: and behind the largest overlay.
    'alpha3': dict(boot='SLPS_255.37', text_end=0x396aa8, patch=(0x505100, 0x5055b0), segment=0x84be00),
    'alpha2': dict(boot='SLPS_252.28', text_end=0x2dd388, patch=(0x454000, 0x454b00)),
    'ogs': dict(boot='SLPS_257.33', text_end=0x490ff4, patch=(0x55b280, 0x579e3c), general='direct_calls = true\nfuse_vu0_transform = true\n'),
    'ogg': dict(boot='SLPS_258.36', text_end=0x2a5638, patch=(0x2f6280, 0x30aec0)),
    'best-kr': dict(boot='SLPS_732.70', text_end=0x3ef870),  # SRW Z itself: translated by recompile_best.py, which uses the rules here
    'impact': dict(boot='SLPS_251.04', text_end=0x24f3cc, symbols=True),
}
if len(sys.argv) < 2 or sys.argv[1] not in GAMES: sys.exit(__doc__)
name = sys.argv[1]
game = GAMES[name]
work = root / 'local' / name
BOOT = 'game/' + game['boot']
host = root / 'local/host'
recomp = host / 'ps2xRecomp/ps2_recomp'
os.chdir(work)
ov.OVERLAYS, ov.BUILD = str(work / 'overlays'), str(work / 'overlay_build')
TEXT_END = game['text_end']


def info(name):
    with open(work / 'game/elf' / f'{name}.elf', 'rb') as f:
        f.seek(0x100)
        b = f.read()
    if b[:4] != b'MWo3': raise ValueError(name)
    addr, text = struct.unpack_from('<II', b, 8)
    _, end = initialisers(b)
    return b[32:64].split(b'\0')[0].decode('ascii'), addr, max(addr + 64 + text, end)


def initialisers(b):
    """Static initialisers of an overlay behind its data: (first address, end), or (0, 0). The header
    names the table of pointers to them, which follows their code."""
    addr, text, _, _, table, end = struct.unpack_from('<6I', b, 8)
    behind = [a for a in struct.unpack_from(f'<{(end - table) // 4}I', b, table - addr) if a >= addr + 64 + text] if table < end else []
    return (min(behind), table) if behind else (0, 0)


ov.mwo3_info = info


def segments(raw):
    off, n = struct.unpack_from('<I', raw, 28)[0], struct.unpack_from('<H', raw, 44)[0]
    return [struct.unpack_from('<8I', raw, off + i * 32) for i in range(n)]


def code_range(raw, seg, lo, hi):
    """lo..hi cut to end after the last jr ra or j (and its delay slot) in it."""
    at = seg[1] + lo - seg[2]
    words = struct.unpack_from(f'<{(hi - lo) // 4}I', raw, at)
    last = max(i for i, w in enumerate(words) if w == 0x03e00008 or (w >> 26 == 2 and 0x100000 <= (w & 0x3ffffff) * 4 < TEXT_END))
    return lo, lo + (last + 2) * 4


def patch_pieces(raw, segs):
    """The patch's own code: (segment, first address, end)."""
    out = []
    if 'patch' in game: out.append((segs[0], *code_range(raw, segs[0], *game['patch'])))
    if 'segment' in game:
        extra = next(s for s in segs if s[2] == game['segment'])
        out.append((extra, *code_range(raw, extra, extra[2], extra[2] + extra[4])))
    return out


def analysis_copy():
    raw = bytearray(Path(BOOT).read_bytes())
    if game.get('symbols'):
        Path('analysis.elf').write_bytes(raw)
        return
    segs = segments(raw)
    main = segs[0]
    if struct.unpack_from('<I', raw, main[1] + TEXT_END - 8 - main[2])[0] != 0x03e00008: raise ValueError('unknown text boundary')
    patch = patch_pieces(raw, segs)
    code = [(main, main[2], TEXT_END), *patch]
    data, at = [], TEXT_END
    for seg, lo, hi in patch:
        if seg is main:
            data.append((main, at, lo))
            at = hi
        else: data.append((seg, hi, seg[2] + seg[4]))
    data.insert(sum(s is main for s, _, _ in patch), (main, at, main[2] + main[4]))
    names, sections = bytearray(b'\0'), [(0,) * 10]
    def section(name, kind, flags, lo, off, size, align):
        sections.append((len(names), kind, flags, lo, off, size, 0, 0, align, 0))
        names.extend(name.encode() + b'\0')
    for n, (seg, lo, hi) in enumerate(code): section('.krtext%d' % n if n else '.text', 1, 6, lo, seg[1] + lo - seg[2], hi - lo, 16)
    for n, (seg, lo, hi) in enumerate(data): section('.data%d' % n if n else '.data', 1, 3, lo, seg[1] + lo - seg[2], hi - lo, 16)
    # Only the loaded segments: empty ones stand for the overlays.
    keep = [main, *(s for s, _, _ in patch if s is not main)]
    phoff = struct.unpack_from('<I', raw, 28)[0]
    for i, s in enumerate(keep): struct.pack_into('<8I', raw, phoff + i * 32, *s)
    struct.pack_into('<H', raw, 44, len(keep))
    raw += bytes(-len(raw) % 16)
    at = len(raw)
    section('.shstrtab', 3, 0, 0, at, 0, 1)
    sections[-1] = (*sections[-1][:5], len(names), *sections[-1][6:])
    raw += names + bytes(-len(names) % 16)
    struct.pack_into('<I', raw, 32, len(raw))
    struct.pack_into('<3H', raw, 46, 40, len(sections), len(sections) - 1)
    for s in sections: raw += struct.pack('<10I', *s)
    Path('analysis.elf').write_bytes(raw)
    print('code', [(hex(a), hex(b)) for _, a, b in code])


def patch_entries():
    """Where the patch's code and the game's jump to each other (j, jal, and code pointers to the
    patch's code): the middle of a function as often as not, so each needs an entry of its own."""
    raw = Path(BOOT).read_bytes()
    segs = segments(raw)
    main, pieces = segs[0], patch_pieces(raw, segs)
    patch = [(lo, hi) for _, lo, hi in pieces]
    inside = lambda a: any(lo <= a < hi for lo, hi in patch)
    def words(b, at, lo, hi): return zip(range(lo, hi, 4), struct.unpack_from(f'<{(hi - lo) // 4}I', b, at))
    pieces = [(raw, main[1], main[2], TEXT_END), *((raw, s[1] + lo - s[2], lo, hi) for s, lo, hi in pieces)]
    for elf in sorted((work / 'game/elf').glob('*.elf')):
        b = elf.read_bytes()
        lo, text = struct.unpack_from('<II', b, 0x108)
        pieces.append((b, 0x100, lo, lo + 64 + text))
    found = set()
    for b, at, lo, hi in pieces:
        hi = min(hi, lo + (len(b) - at) // 4 * 4)
        for pc, w in words(b, at, lo, hi):
            to = (w & 0x3ffffff) * 4
            if w >> 26 in (2, 3) and inside(to) != inside(pc) and (inside(to) or 0x100000 <= to < TEXT_END): found.add(to)
            if w >> 26 == 3 and inside(pc) and not inside(to): found.add(pc + 8)
    data = main[1] + TEXT_END - main[2]
    found.update(w for _, w in words(raw, data, TEXT_END, main[2] + main[4] & ~3) if inside(w) and w % 4 == 0)
    return sorted(found)


def pointed_entries(taken):
    """Functions of the main program that only data or a register pair names (virtual tables, callbacks),
    in it or in an overlay, where the code before them has ended; and all that an overlay calls."""
    raw = Path(BOOT).read_bytes()
    main = segments(raw)[0]
    lo, end = main[2], main[2] + main[4] & ~3
    w = struct.unpack_from(f'<{(end - lo) // 4}I', raw, main[1])

    def begins(a):
        i = (a - lo) // 4
        if a % 4 or not lo < a < TEXT_END or w[i] == 0: return False
        j = i - 1
        while j >= 0 and w[j] == 0: j -= 1
        ends = lambda x: x == 0x03e00008 or x >> 26 == 2 or x >> 16 == 0x1000 or x & 0xfc1fffff == 8  # jr ra, j, b, jr
        return j < 1 or w[j] == 0x03e00008 or ends(w[j - 1]) and not ends(w[i - 1])

    found = {x for x in w[(TEXT_END - lo) // 4:] if begins(x)}
    for x in w[:(TEXT_END - lo) // 4]:  # a call as the last act of a function is a plain jump
        to = (x & 0x3ffffff) * 4
        if x >> 26 == 2 and begins(to) and w[(to - lo) // 4] >> 15 == 0x27bd8000 >> 15: found.add(to)
    code = [w[:(TEXT_END - lo) // 4]]
    for elf in sorted((work / 'game/elf').glob('*.elf')):
        b = elf.read_bytes()
        code.append(struct.unpack_from(f'<{(len(b) - 0x100) // 4}I', b, 0x100))
        found.update(x for x in code[-1] if lo < x < TEXT_END and begins(x))
        text, = struct.unpack_from('<I', b, 0x10c)
        for x in code[-1][16:(0x40 + text) // 4]:  # calls from a stage: some functions have no other caller
            to = (x & 0x3ffffff) * 4
            if x >> 26 in (2, 3) and lo <= to < TEXT_END: found.add(to)
    for words in code:
        high = {}
        for x in words:
            if x >> 26 == 15: high[x >> 16 & 31] = (x & 0xffff) << 16
            elif x >> 26 == 9 and x >> 21 & 31 in high:
                a = high[x >> 21 & 31] + ((x & 0xffff) ^ 0x8000) - 0x8000 & 0xffffffff
                if begins(a): found.add(a)
    # Functions nothing seems to call: after a return, and no branch goes there. A call that only the
    # running game works out would otherwise park it.
    text = w[:(TEXT_END - lo) // 4]
    targets = {i + 1 + ((x & 0xffff) ^ 0x8000) - 0x8000 for i, x in enumerate(text)
               if x >> 26 in (1, 4, 5, 6, 7, 20, 21, 22, 23) or x >> 26 in (16, 17, 18) and x >> 21 & 31 == 8}
    for i in range(4, len(text)):
        if text[i] == 0 or i in targets: continue
        j = i - 1
        while text[j] == 0: j -= 1
        if j < i - 1 and text[j] == 0x03e00008 or text[j - 1] == 0x03e00008 or i - j > 2 and text[j] >> 26 == 2 and text[i] >> 15 == 0x27bd8000 >> 15: found.add(lo + i * 4)
    return sorted(found - taken)


def run(config, folder):
    with (folder / 'recomp.log').open('w') as log:
        subprocess.run([recomp, config], stdout=log, stderr=subprocess.STDOUT, check=True)


def boot():
    analysis_copy()
    with open('analysis.log', 'w') as log:
        subprocess.run([host / 'ps2xAnalyzer/ps2_analyzer', work / 'analysis.elf', 'analyzer.toml'], stdout=log, stderr=subprocess.STDOUT, check=True)
    text = Path('analyzer.toml').read_text().split('[patches]')[0]
    text = text.replace('[general]', '[general]\noutput_group_bytes = 0x2000\nresume_into_owner = true\nlean_codegen = true\nsplit_bound_functions = true\n' + game.get('general', ''), 1)
    hand = root / f'config/{name}-bindings.txt'  # name@0xADDRESS lines
    if hand.exists():
        names = [l.split()[0] for l in hand.read_text().splitlines() if l.strip() and l[0] != '#']
        text = text.replace('stubs = [', 'stubs = [\n' + ''.join(f'  "{n}",\n' for n in names), 1)
    # What config/guest.txt names stays the game's own code here too, wherever this program has it.
    for line in (root / 'config/guest.txt').read_text().splitlines() + list(game.get('guest', ())):
        if not line.strip() or line[0] == '#': continue
        found = [l for l in text.splitlines() if l.strip().startswith(f'"{line.split("@")[0]}@0x')]
        if not found: print('not in this game:', line.split('@')[0]); continue
        if len(found) != 1: raise ValueError(line)
        text = text.replace(found[0] + '\n', '', 1).replace('entry_points = [', 'entry_points = [\n' + found[0], 1)
    changed = root / f'config/{name}-patches.txt'  # address, new instruction word
    if changed.exists():
        pairs = [l.split()[:2] for l in changed.read_text().splitlines() if l.strip() and l[0] != '#']
        text += '\n[patches]\ninstructions = [\n' + ''.join(f'  {{ address = "{a}", value = "{v}" }},\n' for a, v in pairs) + ']\n'
    entries = work / 'entries.txt'
    if entries.exists():
        names = [l.split()[0] for l in entries.read_text().splitlines() if l.startswith('fn_')]
        text = text.replace('entry_points = [', 'entry_points = [\n' + ''.join(f'  "{n}",\n' for n in names), 1)
    jumps = patch_entries()
    print(len(jumps), 'jumps between the patch and the game')
    text = text.replace('entry_points = [', 'entry_points = [\n' + ''.join(f'  "kr_{a:x}@0x{a:08x}",\n' for a in jumps), 1)
    pointed = pointed_entries({int(a, 16) for a in re.findall(r'@0x([0-9a-fA-F]+)"', text)})
    print(len(pointed), 'functions named only by pointers')
    text = text.replace('entry_points = [', 'entry_points = [\n' + ''.join(f'  "fn_{a:x}@0x{a:08x}",\n' for a in pointed), 1)
    Path(f'{name}.toml').write_text(text)
    run(f'{name}.toml', work)
    compact(work / 'output/register_functions.cpp')


@functools.cache
def main_calls():
    """All that the main program calls directly, its overlays' functions among them."""
    raw = Path(BOOT).read_bytes()
    main = segments(raw)[0]
    return {(x & 0x3ffffff) * 4 for x in struct.unpack_from(f'<{(TEXT_END - main[2]) // 4}I', raw, main[1]) if x >> 26 in (2, 3)}


def beginnings(elf):
    """Where a function of an overlay can begin: where the code before it has ended. Many are named
    only by tables of callbacks, some of them in the main program's memory, so all get an entry."""
    b = elf.read_bytes()
    lo, text, data = struct.unpack_from('<3I', b, 0x108)
    end = min((len(b) - 0x100) // 4, (0x40 + text + data) // 4)
    w = struct.unpack_from(f'<{end}I', b, 0x100)
    first, last = 16, (0x40 + text) // 4
    called = main_calls()
    inner = {i + 1 + ((x & 0xffff) ^ 0x8000) - 0x8000 for i, x in enumerate(w[:last])
             if x >> 26 in (1, 4, 5, 6, 7, 20, 21, 22, 23) or x >> 26 in (16, 17, 18) and x >> 21 & 31 == 8}
    inner |= {((x & 0x3ffffff) * 4 - lo) // 4 for x in w[:last] if x >> 26 == 2}

    def begins(a):
        i = (a - lo) // 4
        if a % 4 or not first <= i < last or w[i] == 0: return False
        j = i - 1
        while j >= first and w[j] == 0: j -= 1
        ends = lambda x: x == 0x03e00008 or x >> 26 == 2 or x >> 16 == 0x1000  # jr ra, j, b
        opens = w[i] >> 15 == 0x27bd8000 >> 15 and w[i - 1] == 0  # padding, then a stack frame
        if w[i - 1] == 0x03e00008: return False  # its delay slot
        # a last call's plain jump with nothing in its delay slot, then padding (or a caller in the main program)
        last_jump = ends(w[j]) and i - j > 1 and (a in called or i - j > 2 and i not in inner)
        return j < first or w[j] == 0x03e00008 or ends(w[j - 1]) or opens or last_jump

    found = [a for a in range(lo + 0x40, lo + last * 4, 4) if begins(a)]
    start, stop = initialisers(b[0x100:])
    if start:
        first, last = (start - lo) // 4, (stop - lo) // 4
        table, end = struct.unpack_from('<2I', b, 0x118)
        named = struct.unpack_from(f'<{(end - table) // 4}I', b, 0x100 + table - lo)
        found += [a for a in range(start, stop, 4) if a in named or begins(a)]
    return found


def with_initialisers(elf, folder):
    """The overlay, or a copy of it whose section table also names its initialisers behind the data as code."""
    raw = bytearray(elf.read_bytes())
    start, stop = initialisers(raw[0x100:])
    if not start: return elf
    base, = struct.unpack_from('<I', raw, 0x108)
    at, (size, count, names) = struct.unpack_from('<I', raw, 32)[0], struct.unpack_from('<3H', raw, 46)
    sections = [struct.unpack_from('<10I', raw, at + i * size) for i in range(count)]
    n = next(i for i, s in enumerate(sections) if s[3] <= start and stop <= s[3] + s[5] and s[1] == 1)
    s = sections[n]
    part = lambda lo, hi, flags: (s[0], 1, flags, lo, lo - base + 0x100, hi - lo, 0, 0, 4, 0)
    sections[n:n + 1] = [part(s[3], start, s[2]), part(start, stop, 6), part(stop, s[3] + s[5], s[2])]
    raw += bytes(-len(raw) % 16)
    struct.pack_into('<I', raw, 32, len(raw))
    struct.pack_into('<3H', raw, 46, 40, len(sections), names + 2)
    for x in sections: raw += struct.pack('<10I', *x)
    copy = folder / 'analysis.elf'
    copy.write_bytes(raw)
    return copy


def overlay(elf):
    folder = work / 'overlays' / elf.stem
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / f'{name}.toml'
    entries = ''.join(f'"fn_{a:x}@0x{a:08x}", ' for a in beginnings(elf))
    config.write_text(f'[general]\nresume_into_owner = true\nlean_codegen = true\ninput = "{with_initialisers(elf, folder)}"\noutput = "{folder}/output"\n'
                      f'single_file_output = true\noutput_worker_threads = 1\nstubs = []\nentry_points = [{entries}]\nskip = []\n')
    run(config, folder)
    ov.link(elf.stem)


if __name__ == '__main__':
    if 'overlays' not in sys.argv: boot()
    if 'main' not in sys.argv:
        with ThreadPoolExecutor(4) as pool: list(pool.map(overlay, sorted((work / 'game/elf').glob('*.elf'))))
