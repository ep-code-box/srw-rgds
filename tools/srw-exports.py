#!/usr/bin/env python3
"""srw-exports.py <llvm-nm> <engine archive> <folder of a game's objects>... > engine_exports.txt

The engine shows exactly the functions that some game's code calls. One name too many costs speed: a function that
others could call is no longer merged into its only caller (the VU1 loop and the GS thread lost 2-3% that way)."""
import glob, re, subprocess, sys

nm, archive, folders = sys.argv[1], sys.argv[2], sys.argv[3:]
def names(what, *files):
    out = set()
    for i in range(0, len(files), 200):
        for line in subprocess.run([nm, what, *files[i:i + 200]], capture_output=True, text=True).stdout.splitlines():
            p = line.split()
            if len(p) >= 2 and not line.endswith(':'): out.add((p[-2], p[-1]))
    return out
have = {n for kind, n in names('--defined-only', archive) if kind in 'TDBR'}  # not the inline ones (W): each side has its own
# A one-piece build's objects may hold main.cpp too: what only the engine's own main calls stays inside.
have -= {n for _, n in names('--undefined-only', archive.rsplit('/', 1)[0] + '/CMakeFiles/ps2EntryRunner.dir/src/main.cpp.o')}
want = set()
for f in folders:
    objects = [o for o in glob.glob(f + '/**/*.o', recursive=True) if not re.search(r'/(main|drm_keep_maps|game_module)\.cpp\.o$', o)]
    calls = {n for _, n in names('--undefined-only', *objects)} & have
    print(f'{f}: {len(objects)} objects, {len(calls)} names', file=sys.stderr)
    if not calls: sys.exit('no calls into the engine there')
    want |= calls
print('{\n    mmap64; munmap; ioctl; srw_abi_*;')
for n in sorted(want): print(f'    {n};')
print('};')
