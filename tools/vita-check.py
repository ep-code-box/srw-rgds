#!/usr/bin/env python3
"""Is a dumped PS Vita game ready for porting, and which system functions does it need?

    python3 tools/vita-check.py <app folder or eboot.bin> [--ref owner/repo] [--all]

Reads eboot.bin and sce_module/*.suprx: encrypted or not, then the functions each imports. --ref compares them
with what a reference runtime on GitHub implements (its source is only read, through gh). Changes nothing.
"""
import argparse, collections, re, struct, subprocess, sys, zlib
from pathlib import Path


def segments(b):
    """(problem or None, [(address, bytes)], entry) of a SELF or plain ELF."""
    if b[:4] == b'SCE\0':
        elf, ph, _, info = struct.unpack_from('<4Q', b, 0x40)
        packed = True
    elif b[:4] == b'\x7fELF': elf, ph, info, packed = 0, struct.unpack_from('<I', b, 28)[0], 0, False
    else: return 'not a Vita program', [], 0
    entry, n = struct.unpack_from('<I', b, elf + 24)[0], struct.unpack_from('<H', b, elf + 44)[0]
    out = []
    for i in range(n):
        kind, off, addr, _, size, *_ = struct.unpack_from('<8I', b, ph + 32 * i)
        data = b[off:off + size]
        if packed:
            at, length, squeezed, locked = struct.unpack_from('<4Q', b, info + 32 * i)
            data = b[at:at + length]
            if locked == 1: return 'ENCRYPTED: dump it again with FAGDec (a NoNpDrm copy is not enough)', [], 0
            if squeezed == 2 and data: data = zlib.decompress(data)
        out.append((kind, addr, data))
    return None, out, entry


def imports(segs, entry):
    """{library: {function id}}"""
    base, code = segs[entry >> 30][1:]
    def at(addr, n):
        for kind, lo, d in segs:
            if kind == 1 and lo <= addr and addr + n <= lo + len(d): return d[addr - lo:addr - lo + n]
        raise ValueError(f'address {addr:#x} outside the program')
    head = entry & 0x3fffffff
    pos, end = struct.unpack_from('<2I', code, head + 0x2c)
    found = collections.defaultdict(set)
    while pos < end:
        size, = struct.unpack_from('<H', code, pos)
        if size not in (0x24, 0x34): raise ValueError(f'import record of {size} bytes')
        count, = struct.unpack_from('<H', code, pos + 6)
        name, ids = struct.unpack_from('<I', code, pos + (0x14 if size == 0x34 else 0x10))[0], struct.unpack_from('<I', code, pos + (0x1c if size == 0x34 else 0x14))[0]
        text = at(name, 1)
        while text[-1]: text += at(name + len(text), 1)
        found[text[:-1].decode()].update(struct.unpack(f'<{count}I', at(ids, 4 * count)) if count else ())
        pos += size
    return found


def reference(repo):
    """({id: name}, {names it implements}) of a runtime that keeps src/nid_db.c and HLE(...) tables."""
    def gh(path, raw=True):
        r = subprocess.run(['gh', 'api', f'repos/{repo}/contents/{path}'] + (['-H', 'Accept: application/vnd.github.raw'] if raw else ['--jq', '.[].path']), capture_output=True, text=True)
        if r.returncode: sys.exit(f'{repo}/{path}: {r.stderr.strip()[:200]}')
        return r.stdout
    names, have = {}, set()
    for path in gh('src', False).split() + gh('src/gxm', False).split():
        if not re.search(r'\.(c|cpp)$', path): continue
        text = gh(path)
        for nid, _, name in re.findall(r'\{(0x[0-9A-F]+)U, "([^"]*)", "([^"]*)"\}', text): names[int(nid, 16)] = name
        have.update(re.findall(r'\bHLE\w*\(\s*"[^"]*",\s*"?(\w+)', text))
    return names, have


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('path', type=Path); p.add_argument('--ref'); p.add_argument('--all', action='store_true', help='list every missing function')
    a = p.parse_args()
    files = [a.path] if a.path.is_file() else [a.path / 'eboot.bin', *sorted((a.path / 'sce_module').glob('*.suprx'))]
    need, own, bad = collections.defaultdict(set), set(), 0
    for f in files:
        problem, segs, entry = segments(f.read_bytes()) if f.exists() else ('MISSING', [], 0)
        if problem: print(f'{f.name}: {problem}'); bad += 1; continue
        try: found = imports(segs, entry)
        except (ValueError, struct.error, IndexError) as e: print(f'{f.name}: readable, imports not understood ({e})'); bad += 1; continue
        print(f'{f.name}: ok, {sum(map(len, found.values()))} functions from {len(found)} libraries')
        for lib, ids in found.items(): need[lib] |= ids
    if a.ref and need:
        names, have = reference(a.ref)
        if not names or not have: sys.exit(f'{a.ref}: no function tables found')
        total = miss = 0
        print(f'\nlibrary: needed / not in {a.ref}')
        for lib, ids in sorted(need.items(), key=lambda x: -len([i for i in x[1] if names.get(i) not in have])):
            gone = sorted(names.get(i, f'{i:#010x}') for i in ids if names.get(i) not in have)
            total += len(ids); miss += len(gone)
            if gone: print(f'  {lib}: {len(ids)} / {len(gone)}  ' + ' '.join(gone if a.all else gone[:4]) + ('' if a.all or len(gone) < 5 else ' ...'))
        print(f'{total} needed, {miss} missing (libraries a game brings itself in sce_module count as missing here)')
    sys.exit(bool(bad))
