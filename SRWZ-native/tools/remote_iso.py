"""Lists or extracts files of a disc image on the device without copying the image.

    python tools/remote_iso.py <image on the device> [--extract NAME ... --out DIR]
"""
import argparse, os, shlex, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
from iso9660 import Iso, SECTOR
HOST = os.environ.get('RGDS', 'root@192.168.29.226')
SSH = ['ssh', '-i', os.path.expanduser('~/.ssh/rgds_ed25519'), '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', HOST]


class Remote:
    def __init__(self, path): self.path, self.at = path, 0
    def seek(self, at): self.at = at
    def read(self, n):
        first, last = self.at // SECTOR, (self.at + n + SECTOR - 1) // SECTOR
        b = subprocess.run(SSH + [f'dd if={shlex.quote(self.path)} bs={SECTOR} skip={first} count={last - first} 2>/dev/null'], stdout=subprocess.PIPE, check=True).stdout
        b = b[self.at - first * SECTOR:][:n]
        self.at += n
        return b


def image(path):
    import builtins, iso9660
    iso9660.open = lambda p, mode: Remote(p) if p == path else builtins.open(p, mode)
    return Iso(path)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('image'); p.add_argument('--extract', nargs='*'); p.add_argument('--out', default='.')
    a = p.parse_args()
    iso = image(a.image)
    for path, r in sorted(iso.walk(), key=lambda x: x[1]['lba']):
        if a.extract is None:
            print(f"{r['lba']:8d} {r['size']:12d} {path}")
        elif any(path.upper() == n.upper() for n in a.extract):
            iso.extract(r, os.path.join(a.out, path)); print('extracted', path, r['size'])
