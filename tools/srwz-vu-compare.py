"""Check two local SRWZ snapshot runs with the same VU1State layout."""
import sys, struct, re
from pathlib import Path

def read(path):
    log=Path(path).read_text()
    if 'PS2X_SNAPSHOT_EXIT: stopping' not in log or re.search(r'missing-target|\[crash\]|unresolved request|\[ee:thread-end\]|\[vu-check\] mismatch|\[aot\] unmapped',log):
        raise ValueError(path)
    folder=Path(log.splitlines()[0])
    snap=next(folder.glob('ps2x_snapshot_*.bin')).read_bytes()
    size=struct.unpack_from('<I',snap,snap.index(b'VU1State')+8)[0]
    vu=snap.rindex(b'VU1 ')+12
    if size!=664 or snap[vu]!=1: raise ValueError('unexpected VU1State layout')
    pos=snap.index(b'MEMR', snap.index(b'VU1State')+8)+12
    while snap[pos:pos+8]!=struct.pack('<Q',33554432):
        pos=snap.index(b'MEMR',pos)+12
    blocks=[]
    for expected in (33554432,16384,2097152,4194304,4096,4096,16384,16384):
        n=struct.unpack_from('<Q',snap,pos)[0]
        if n!=expected: raise ValueError((n,expected))
        pos+=8
        blocks.append(memoryview(snap)[pos:pos+n])
        pos+=n
    state={'VU1State':snap[vu+1:vu+1+size], 'VU1Data':blocks[7], 'VU1Code':blocks[6]}
    for image in folder.glob('gsdump_*.rgba'):
        state[image.name]=image.read_bytes()
    if len(state)==3: raise ValueError('missing capture')
    frames=folder/'frames'
    return state,frames.read_text().splitlines() if frames.exists() else []
a,x=read(sys.argv[1])
b,y=read(sys.argv[2])
if a.keys()!=b.keys(): raise ValueError("different captures")
errors=[key for key in a if a[key]!=b[key]]
print(sys.argv[1],len(x),'frame hashes,',len(a)-3,'captures, differing outputs',errors)
for key in errors:
    if key.endswith('.rgba'):
        delta=[abs(l-r) for l,r in zip(a[key],b[key]) if l!=r]
        print(key,len(delta),'different bytes, largest difference',max(delta,default=0))
if len(x)!=len(y): raise ValueError('frame count differs')
for j,key in enumerate(('tick','cycle','RAM','VRAM','GS')):
    n=sum(l.split()[j]!=r.split()[j] for l,r in zip(x,y))
    if n:
        print(key,'different ticks',n)
        if key!='VRAM': errors.append(key)
sys.exit(bool(errors))
