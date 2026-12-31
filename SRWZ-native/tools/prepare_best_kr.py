"""Prepare a private The Best Korean build, keeping 1.04 maps separate."""
from pathlib import Path
import hashlib, subprocess, sys, tempfile
from unpack import Iso, decompress, irx_modules, stage_overlays, mwo3
from mwo3_to_elf import build_elf

def prepare(source, patch):
    out = Path(__file__).resolve().parents[1]/'local'/'best-kr'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        base = Path(tmp)
        disc = base/'srwz-kr.iso'
        subprocess.run(['xdelta3','-d','-s',source,patch,disc],check=True)
        iso = Iso(disc)
        files = dict(iso.walk())
        def read(name):
            r = files[name]
            return iso.read(r['lba'], r['size'])
        boot = 'SLPS_732.70'
        elf = read(boot)
        if hashlib.sha256(elf).hexdigest() != '3b11d66357f4ab30ce5a48293f60dafe6e76aeefb41cdccc65aafb1baa96aa4e':
            raise ValueError('unexpected Korean boot ELF')
        (base/boot).write_bytes(elf)
        (base/'IOPRP310.IMG').write_bytes(read('IOPRP310.IMG'))
        for sub in ('elf','iop'):
            (base/sub).mkdir()
        def save(sub,name,data):
            if not name or Path(name).name != name:
                raise ValueError(name)
            with (base/sub/name).open('xb') as f:
                f.write(data)
        def overlay(blob,addr):
            h = mwo3(blob)
            if h['addr'] != addr:
                raise ValueError(h)
            save('elf',h['name'].removesuffix('.bin')+'.elf',build_elf(blob)[1])
        overlay(decompress(read('DATA/COMPDATA.BN'))[0],0x6d7000)
        for blob in stage_overlays(read('DATA/STAGE.BIN')):
            overlay(blob,0x756f00)
        for name,data in irx_modules(decompress(read('MODULES/MODULE.BN'))[0]):
            save('iop',name+'.irx',data)
        if len(list((base/'elf').glob('*.elf'))) != 206 or len(list((base/'iop').glob('*.irx'))) != 12:
            raise ValueError('incomplete input')
        iso.f.close()
        if (out/'game').exists():
            raise FileExistsError(out/'game')
        base.rename(out/'game')
    print(out/'game')

if __name__ == '__main__':
    prepare(*sys.argv[1:])
