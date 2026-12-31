"""SDK functions the analyzer missed in a game, found by their shape in the games that already run.

    python tools/find_bindings.py <game>        (after one tools/recompile_game.py <game> main)

Prints `name@address` for every function whose code, addresses left out, equals that of a function bound to
the runtime in SRW Z or Alpha 3 but which this game's configuration leaves as its own code.
"""
import re, sys
from collections import defaultdict
from pathlib import Path
from compare_games import code, mask
local = Path(__file__).resolve().parents[1] / 'local'
KNOWN = [('best-kr', 'SLPS_732.70', 'best.toml'), ('alpha3', 'SLPS_255.37', 'alpha3.toml')]
N = 24


def stubs(toml):
    text = Path(toml).read_text()
    block = text[text.index('stubs = ['):]; block = block[:block.index(']')]
    return {int(a, 16): n for n, a in re.findall(r'"([^"@]+)@0x([0-9a-fA-F]+)"', block)}


def at(segs, a, n=N):
    for base, w in segs:
        i = (a - base) // 4
        if 0 <= i < len(w) - n: return tuple(map(mask, w[i:i + n]))


if __name__ == '__main__':
    game = sys.argv[1]
    folder = local / game
    boot = next((folder / 'game').glob('SLPS_*'))
    segs, bound = list(code(boot)), stubs(folder / f'{game}.toml')
    where = defaultdict(set)
    for g, b, t in KNOWN:
        if g == game: continue
        ref = list(code(local / g / 'game' / b))
        for a, n in stubs(local / g / t).items():
            if s := at(ref, a): where[s].add(n)
    base, w = segs[0]
    m = [mask(x) for x in w]
    first = defaultdict(list)
    for s, n in where.items(): first[s[:4]].append((s, n))
    names = set(bound.values())
    for i in range(len(m) - N):
        for s, n in first.get(tuple(m[i:i + 4]), ()):
            a = base + i * 4
            if tuple(m[i:i + N]) == s and a not in bound and not n & {bound.get(a)}:
                print(f'{"/".join(sorted(n))}@0x{a:08x}' + ('   # name already bound at ' + ', '.join(hex(x) for x, y in bound.items() if y in n) if n & names else ''))
