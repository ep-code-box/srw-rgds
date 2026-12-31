"""Generate private ARM runner inputs for SLPS-73270. No 1.04 addresses."""
import os, re, subprocess, tomllib, sys, struct
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import overlays as ov
args, sys.argv = sys.argv, [sys.argv[0], "best-kr"]
import recompile_game as rules
sys.argv = args
root=Path(__file__).resolve().parents[1]
work=root/'local/best-kr'
os.chdir(work)
host=root/'local/host'
recomp=host/'ps2xRecomp/ps2_recomp'
ov.OVERLAYS=str(work/'overlays')
ov.BUILD=str(work/'overlay_build')
def info(name):
    with open(work/'game/elf'/f'{name}.elf','rb') as f:
        f.seek(0x100)
        b=f.read(64)
    if b[:4]!=b'MWo3': raise ValueError(name)
    addr,text=struct.unpack_from('<II',b,8)
    return b[32:].split(b'\0')[0].decode('ascii'),addr,addr+64+text
ov.mwo3_info=info

def generate(elf):
    overlay=elf.suffix=='.elf'
    folder=work/'overlays'/elf.stem if overlay else work
    folder.mkdir(parents=True,exist_ok=True)
    config=folder/'best.toml'
    if overlay:
        text=f'[general]\ninput = "{elf}"\noutput = "{folder}/output"\nsingle_file_output = true\noutput_worker_threads = 1\nstubs = []\nentry_points = ['+', '.join(f'"fn_{x:x}@0x{x:08x}"' for x in rules.beginnings(elf))+']\nskip = []\n'
    else:
        # Last jr ra at 0x3ef868, followed by its delay slot, padding, VU code and data.
        # Narrow only the analyzer's executable section. Keep PT_LOAD and the boot file intact.
        raw=bytearray(elf.read_bytes())
        section=struct.unpack_from('<I',raw,32)[0]+4*40
        off=struct.unpack_from('<I',raw,section+16)[0]
        if raw[off+0x2ef868:off+0x2ef870]!=bytes.fromhex('0800e0033000bd27'):
            raise ValueError('unknown text boundary')
        struct.pack_into('<I',raw,section+20,0x2ef880)
        # Translation patch redirects 0x13a5f8 to a small routine in the data area.
        # Expose it via an otherwise empty section in the analysis copy only.
        if struct.unpack_from('<I',raw,off+0x3a5f8)[0] != 0x081092df: raise ValueError('hook changed')
        struct.pack_into('<10I',raw,section+40,0,1,6,0x424b7c,off+0x324b7c,0x38,0,0,4,0)
        elf=work/'analysis.elf'
        elf.write_bytes(raw)
        with open('analysis.log','w') as log:
            subprocess.run([host/'ps2xAnalyzer/ps2_analyzer',elf,'analyzer.toml'],stdout=log,stderr=subprocess.STDOUT,check=True)
        text=Path('analyzer.toml').read_text().split('[patches]')[0].replace('[general]','[general]\noutput_group_bytes = 0x2000')
        # SDK wrappers retain their addresses here. Newlib moved by 0x3a0.
        text=text.replace('  "setlocale@0x0019D3F8",','')
        text=text.replace('stubs = [',"""stubs = [
  "memalign@0x0019D3F8",
  "realloc_r@0x0019FEC8",
  "sceSifLoadModuleBuffer@0x00124180",
  "sceSifFreeIopHeap@0x00123688",
  "sceSifFreeSysMemory@0x00123610",""")
        text=text.replace('entry_points = [', 'entry_points = [\n  "kr_space@0x00424b7c",\n  "kr_resume@0x0013a600",\n  "kr_skip@0x0013a390",')
        # SDK functions that stay the game's own code (config/guest.txt): the runtime's sceSdRemote
        # drops the reverb setup and the movie's sound. Same addresses in this build.
        for line in (root/'config/guest.txt').read_text().splitlines():
            if not line.strip() or line[0]=='#': continue
            name,_,addr=line.split()[0].partition('@')
            found=[l for l in text.splitlines() if l.strip().lower().startswith(f'"{name}@{addr}'.lower())]
            if not found: continue
            if len(found)!=1: raise ValueError(line)
            addr=found[0].split('@')[1].split('"')[0]
            text=text.replace(found[0]+'\n','',1).replace('entry_points = [',f'entry_points = [\n  "{name}@{addr}",',1)
        entries=work/'entries.txt'
        if entries.exists():
            targets=[line.split()[0] for line in entries.read_text().splitlines() if line.startswith('fn_')]
            text=text.replace('entry_points = [', 'entry_points = [\n'+''.join(f'  "{t}",\n' for t in targets))
    # The boot file's own gaps are filled at build time (srwz_callbacks.py, srwz_entries.txt).
    text=text.replace('[general]' ,'[general]\nresume_into_owner = true\nlean_codegen = true')
    tomllib.loads(text)
    config.write_text(text)
    with (folder/'recomp.log').open('w') as log:
        subprocess.run([recomp,config],stdout=log,stderr=subprocess.STDOUT,check=True)
    if overlay: ov.link(elf.stem)
    else:
        from compact_table import compact
        compact(folder/'output/register_functions.cpp')
    print(elf.name,flush=True)
if __name__=='__main__':
    files=sorted((work/'game/elf').glob('*.elf'))
    if len(files)!=206: raise ValueError('expected 206 overlays')
    if 'overlays' not in sys.argv: generate(work/'game/SLPS_732.70')
    if 'main' not in sys.argv:
        with ThreadPoolExecutor(4) as pool: list(pool.map(generate,files))
