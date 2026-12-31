"""Finds the MWo3 code overlays inside disc files and writes each as an ELF for the recompiler.

    python tools/extract_overlays.py --out local/<game>/game/elf <file>...

A name that comes back with the same content is written once; with another content it is an error.
Records at a base the game never loads to (left over from an older link) are left out with --base.
"""
import argparse, struct
from pathlib import Path
from mwo3_to_elf import build_elf

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('files', nargs='+'); p.add_argument('--out', required=True); p.add_argument('--base', action='append', type=lambda x: int(x, 0))
    a = p.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    seen, left = {}, 0
    for file in a.files:
        b, at = Path(file).read_bytes(), 0
        while (at := b.find(b'MWo3', at)) >= 0:
            base, text, data = struct.unpack_from('<3I', b, at + 8)
            size = 0x40 + text + data
            if at % 16 or not 0x100000 <= base < 0x2000000 or at + size > len(b): at += 4; continue
            if a.base and base not in a.base: left += 1; at += 4; continue
            name = b[at + 32:at + 64].split(b'\0')[0].decode('ascii').rsplit('.', 1)[0]
            blob = b[at:at + size]
            if seen.setdefault(name, blob) != blob: raise ValueError(f'{name} twice, not the same')
            at += size
    for name, blob in seen.items(): (out / f'{name}.elf').write_bytes(build_elf(blob)[1])
    print(len(seen), 'overlays,', left, 'left out')
