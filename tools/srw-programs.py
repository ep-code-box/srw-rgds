#!/usr/bin/env python3
"""Shader lists for the PS2 ports: what one game has met, its sister game's too, and what the blender kinds of
gs_gpu_backend.cpp (hwBlendFor, plainByTexels) make of them, so that a scene seen for the first time finds its
shaders built. A list holds packed ShaderKeys, nothing of the game.
  tools/srw-programs.py <out> <list>..."""
import sys
F = [('tme',1),('tfx',2),('tcc',1),('fmt',3),('linear',1),('fst',1),('iip',1),('fge',1),('atst',3),('afail',2),('apass',2),
     ('date',1),('datm',1),('abe',1),('a',2),('b',2),('c',2),('d',2),('pabe',1),('fba',1),('rtfmt',2),('fbmsk',1),
     ('needDst',1),('wms',2),('wmt',2),('limit',1),('native',1),('hw',3)]


def unpack(k):
    d = {}
    for n, b in F:
        d[n] = k & ((1 << b) - 1)
        k >>= b
    return d


def pack(d):
    k = s = 0
    for n, b in F:
        k |= d[n] << s
        s += b
    return k


def kinds():
    """The numbers of kHwOpaque, kHwAdd and kHwSubtract as the source has them."""
    import pathlib, re
    p = pathlib.Path(__file__).resolve().parent.parent / 'SRWZ-native/local/rgds-display-fast/runtime/src/lib/gs/gs_gpu_backend.cpp'
    t = p.read_text()
    return {m[0]: int(m[1]) for m in re.findall(r'(kHw\w+) = (\d+)', t)}


def blend(k, K, fix, free):
    """hwBlendFor, with the switches at their defaults."""
    mixed = K['kHwAlpha'] if free else K['kHwDual']
    if k['rtfmt'] == 2 or k['c'] == 1:
        return 0
    s1, t1 = (k['a'] == 0) - (k['b'] == 0), (k['a'] == 1) - (k['b'] == 1)
    s0, t0, fixed = k['d'] == 0, k['d'] == 1, k['c'] >= 2
    if k['pabe']:
        add = t1 == 0 and s1 > 0 and t0
        mix = fixed and fix <= 128 and t1 != 0 and (t1 > 0) != t0 and (s1 >= 0 or s0)
        return mixed if add or mix else 0
    if t1 == 0 and s1 >= 0:
        return K['kHwAdd'] if t0 else K['kHwOpaque']
    if t1 == 0:
        return K['kHwSubtract'] if t0 else 0
    if fixed and fix <= 128 and s1 < 0 and not s0 and t1 > 0 and not t0:
        return K['kHwConstSub']
    if (t1 > 0) == t0 or (fixed and fix > 128) or (s1 < 0 and not s0):
        return 0
    return K['kHwConst'] if fixed else mixed


def mixes(k, K):
    return k['hw'] in (K['kHwDual'], K['kHwAlpha']) and (k['a'], k['b'], k['c'], k['d']) == (0, 1, 0, 1)


def twins(v):
    """A new texture is drawn through its palette (fmt 1) in its first picture and with its colours in place (native)
    from the next on (expandedTexture), so the two come together."""
    k = unpack(v)
    if not k['tme'] or k['limit'] or not (k['native'] or k['fmt'] == 1) or 3 in (k['wms'], k['wmt']):
        return []
    if k['native']:
        way = [(2,) if k[w] == 2 else (0, 1) for w in ('wms', 'wmt')]
        return [pack(dict(k, fmt=1, native=0, wms=s, wmt=t)) for s in way[0] for t in way[1]]
    return [pack(dict(k, fmt=0, native=1, wms=k['wms'] & 2, wmt=k['wmt'] & 2))]


def grow(v, K):
    """Every key the runtime may ask for once it has asked for this one: the likely ones, and the rare."""
    k = unpack(v)
    likely, rare = set(), set()
    if k['c'] == 0 and k['hw'] in (K['kHwDual'], K['kHwAlpha']) and not (k['tme'] and k['tcc'] and k['tfx'] == 1):
        rare.add(pack(dict(k, hw=0, needDst=1)))  # shaderBlend: an alpha over one
    if k['apass']:  # a draw in two passes (setup): one never comes without the other
        n = dict(k)
        if k['hw']:  # an older build's: what this one blends it by
            n['hw'] = blend(k, K, 64, k['rtfmt'] == 1 or k['hw'] == K['kHwAlpha'])
            n['needDst'] = int(n['hw'] == 0)
        for way in (k, n):
            likely.update(pack(dict(way, apass=i)) for i in (1, 2))
        return likely, rare
    if k['date'] or k['fbmsk']:
        return likely, rare
    kept = k['needDst'] and k['atst'] != 1 and k['afail'] >= 2  # the alpha test needs the target
    base = [k]
    if k['abe'] and not kept:
        n = dict(k, hw=blend(k, K, 64, k['rtfmt'] == 1 or k['hw'] == K['kHwAlpha']))
        n['needDst'] = int(n['hw'] == 0)
        base.append(n)
        if k['c'] >= 2 and n['hw']:
            rare.add(pack(dict(n, hw=0, needDst=1)))  # a fixed factor over one
        if k['c'] == 2 and k['rtfmt'] != 2 and not k['pabe'] and (k['a'], k['b'], k['d']) == (0, 1, 1):
            base.append(dict(n, hw=K['kHwOpaque'], needDst=0))  # a fixed factor of one
        if k['pabe'] and k['tme'] and k['tcc'] and k['tfx'] <= 1 and k['native'] and not k['fba'] and (
                k['atst'] == 1 or k['atst'] not in (2, 3, 4) and k['afail'] == 0):  # plainByTexels
            for free in {k['rtfmt'] == 1, True}:
                n = dict(k, pabe=0)
                n['hw'] = blend(n, K, 64, free)
                n['needDst'] = 0
                if n['hw']:
                    likely.add(pack(n))
    for n in base:
        likely.add(pack(n))
        if n['needDst'] or n['pabe'] or n['fba'] or n['atst'] == 0 or n['tme'] and n['tcc'] and n['fmt'] == 1 and not n['native']:
            continue
        # plainProgram and plainByTexels: a test that every pixel passes is none, an alpha of one is no blend.
        for hw in {n['hw'], K['kHwOpaque'] if mixes(n, K) else n['hw']}:
            likely.add(pack(dict(n, hw=hw, atst=1, afail=0)))
    return likely, rare


if __name__ == '__main__':
    head, seen = None, []
    for f in sys.argv[2:]:
        lines = open(f).read().split('\n')
        assert head in (None, lines[0]), f
        head = lines[0]
        seen += [int(x, 16) for x in lines[1:] if x]
    K = kinds()
    assert all(pack(unpack(v)) == v for v in seen)
    first = list(dict.fromkeys(seen))
    grown = [grow(v, K) for v in first]
    out = list(dict.fromkeys(first + [w for g in grown for w in sorted(g[0])] + [w for g in grown for w in sorted(g[1])]))
    have = set(out)
    out += list(dict.fromkeys(w for v in first for t in (twins(v),) if not have.intersection(t) for w in t))
    print(f'{len(first)} met, {len(out)} in all' + (', cut to 480' if len(out) > 480 else ''))  # the runtime builds 512
    open(sys.argv[1], 'w').write(head + '\n' + ''.join('%x\n' % v for v in out[:480]))
