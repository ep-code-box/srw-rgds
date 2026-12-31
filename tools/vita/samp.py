#!/usr/bin/env python3
# samp.py <samples.bin> <log> [seconds]: what the main thread did in each long frame (a run with DCRT_SAMPLE=<file on the device>);
# with seconds, also where it was in each stretch of that many seconds, to see what a slow scene spends its time on
import struct, sys, subprocess, bisect, collections, re, os
b = open(sys.argv[1], 'rb').read(); S = [struct.unpack_from('<3I', b, i) for i in range(0, len(b), 12)]; S = [s for s in S if s[0]]
NM = os.path.expanduser('~/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-nm')
syms = sorted((int(l.split()[0], 16), l.split()[-1]) for l in subprocess.run([NM, '-n', '--defined-only', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../vita/build/dcrt/dcrt')], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3 and l.split()[1] in 'tTwW')
addr = [a for a, _ in syms]; top = max(addr) + 0x100000
L = open(sys.argv[2], errors='replace').read().split('\n'); t = [s[0] for s in S]
MAPS = []   # (start, end, file offset, name) of what the log says was mapped: "[dcrt] sample map f7e3c000-f7f6a000 r-xp 00018000 b3:04 123 /lib/libc.so.6"
for l in L:
    m = re.match(r'\[dcrt\] sample map ([0-9a-f]+)-([0-9a-f]+) \S+ ([0-9a-f]+) \S+ \S+\s*(.*)', l)
    if m: MAPS.append((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16), os.path.basename(m.group(4)) or 'unnamed'))
def name(pc):
    pc &= ~1
    if 0x81000000 <= pc < 0x82000000: return 'game %08x' % (pc & ~0xff)
    if addr[0] <= pc < top: return 'dcrt ' + syms[bisect.bisect_right(addr, pc) - 1][1][:60]
    for a, e, off, n in MAPS:
        if a <= pc < e: return '%s+%x' % (n, (pc - a + off) & ~0xff)   # the offset in the file, to look up with nm
    return 'other %08x' % (pc & ~0xfff)
print(len(S), 'samples over', (t[-1] - t[0]) / 1000 if S else 0, 's')
for i, l in enumerate(L):
    m = re.match(r'\[dcrt\] hitch ended at (\d+) ms', l)
    if not m or i + 1 >= len(L): continue
    h = re.match(r'\[dcrt\] hitch (\d+) ms .*? at frame (\d+), mostly ([a-zA-Z/ ]+):', L[i + 1])
    if not h: continue
    end, dur = int(m.group(1)), int(h.group(1)); part = S[bisect.bisect_left(t, end - dur):bisect.bisect_right(t, end)]
    c = collections.Counter((name(pc), name(lr)) for _, pc, lr in part)
    print('\nframe %s, %d ms, mostly %s: %d samples' % (h.group(2), dur, h.group(3), len(part)))
    for (p, r), n in c.most_common(7): print('  %3d  %-50s called from %s' % (n, p, r))
if len(sys.argv) > 3 and S:
    step = int(float(sys.argv[3]) * 1000)
    for a in range(t[0], t[-1], step):
        part = S[bisect.bisect_left(t, a):bisect.bisect_left(t, a + step)]
        c = collections.Counter(name(pc) + ' < ' + name(lr) for _, pc, lr in part)
        print('\n%5.0f s: %d samples' % ((a - t[0]) / 1000, len(part)))
        for k, n in c.most_common(6): print('  %4.1f%%  %s' % (100 * n / max(1, len(part)), k))

