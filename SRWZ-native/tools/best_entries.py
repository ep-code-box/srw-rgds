"""Find indirect entry points against the first-pass The Best function map."""
import overlays, subprocess,sys
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'local/best-kr'
mapping=overlays.recomp_names((base/'output/register_functions.cpp').read_text())
csv=base/'initial.csv'
csv.write_text('Start,End\n'+''.join(f'{pc:x},{v[0]:x}\n' for pc,v in sorted(mapping.items())))
subprocess.run([sys.executable,Path(__file__).with_name('codeptrs.py'),base/'game/SLPS_732.70',csv,'--code-range','0x100008-0x3ef880','--out',base/'entries.txt','--callers',*sorted((base/'game/elf').glob('*.elf'))],check=True)
