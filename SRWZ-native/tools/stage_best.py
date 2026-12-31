"""Prepare a private BananaOS Ports folder, with loose files and sector access."""
from pathlib import Path
import os, shutil, sys, hashlib
from iso9660 import Iso

root=Path(__file__).resolve().parents[1]
work=root/'local/best-kr'
ports=work/'sd/roms/ports'
game=ports/'srwz-kr'
disc=work/'game/srwz-kr.iso'
game.mkdir(parents=True, exist_ok=True)
if '--disc' in sys.argv:
    iso=Iso(disc)
    for path,record in iso.walk():
        target=game/'disc'/path
        if not target.resolve().is_relative_to((game/'disc').resolve()):
            raise ValueError(path)
        target.parent.mkdir(parents=True,exist_ok=True)
        iso.extract(record,str(target))
    iso.f.close()
    # APFS copy-on-write when supported. The ISO remains outside the public OS image.
    import subprocess
    if not (game/disc.name).exists():
        subprocess.run(['cp','-c',disc,game/disc.name],check=True)
boot=game/'disc/SLPS_732.70'
if hashlib.sha256(boot.read_bytes()).hexdigest()!='3b11d66357f4ab30ce5a48293f60dafe6e76aeefb41cdccc65aafb1baa96aa4e':
    raise ValueError('wrong boot file')
if '--runner' in sys.argv:
    binary=root/(os.getenv('SRWZ_BUILD_DIR') or 'local/arm-gpu')/'ps2xRuntime/ps2EntryRunner'
    if binary.read_bytes()[:4]!=b'\x7fELF': raise ValueError('not ELF')
    shutil.copy2(binary,game/'srwz')
    for name in ('SRW Z KR.sh','SRW Z KR (CPU).sh'):
        shutil.copy2(root.parent/'BananaLinux/tools/srwz'/name,ports)
    print(ports)
