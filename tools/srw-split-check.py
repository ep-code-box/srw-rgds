#!/usr/bin/env python3
"""srw-split-check.py <engine> <game.so>...: does each game file fit the engine?

Stops (exit 1) if a game file needs something the engine does not export, shows more than srw_game, or calls its own
functions the long way; and if the engine holds recompiled game code. Needs llvm-readelf on PATH."""
import re, subprocess, sys

LIBS = re.compile(r'^(_ZT|_ZS|_ZNS|_ZNKS|_Zn|_Zd|__cxa|__gxx|_Unwind|__stack_chk|__cxx)')
GAME = re.compile(r'_0x[0-9a-f]+PhP12R5900Context|^_ZN?\d*ov_|_GLOBAL__sub_I_ov_')

def run(*a): return subprocess.run(['llvm-readelf', *a], capture_output=True, text=True, check=True).stdout
def symbols(f, *a):
    for line in run(*(a or ('-s',)), '-W', f).splitlines():
        p = line.split()
        if len(p) >= 8 and p[0].endswith(':') and p[0][:-1].isdigit(): yield p[7].split('@')[0], p[6] != 'UND', p[4], int(p[2], 0)

engine, games, bad = sys.argv[1], sys.argv[2:], 0
exported = {n for n, here, bind, _ in symbols(engine, '--dyn-syms') if here}
inside = [n for n, here, _, size in symbols(engine) if here and size and GAME.search(n)]
if inside: bad = 1; print(f'{engine}: holds game code: {inside[:5]}')
for g in games:
    dyn = list(symbols(g, '--dyn-syms'))
    shown = [n for n, here, _, _ in dyn if here and n]
    need = [n for n, here, bind, _ in dyn if not here and n and bind != 'WEAK']
    missing = [n for n in need if n not in exported and not LIBS.match(n) and not re.match(r'^(mem|str|std|ab|sqrt|fputs|f?printf|exit|sin|cos|floor|ceil|trunc|__)', n)]
    jumps = [l.split()[4] for l in run('-rW', g).splitlines() if 'JUMP_SLOT' in l and len(l.split()) > 4]
    own = [n for n in jumps if GAME.search(n)]
    print(f'{g}: {len(need)} names from outside, {len([n for n in need if n in exported])} of them from the engine, {len(jumps)} called through the table')
    for what, l in (('shows more than srw_game', [n for n in shown if n != 'srw_game']), ('the engine does not have', missing), ('calls itself through the table', own)):
        if l: bad = 1; print(f'  {what}: {len(l)}, {l[:8]}')
sys.exit(bad)
