#!/usr/bin/env python3
"""Tries setup.py with made-up packages and licences (no game needed): python3 tools/vita/port/test_setup.py. Needs xdelta3."""
import atexit,os,struct,shutil,subprocess,sys,tempfile,zipfile,json,hashlib,time
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if __name__=='__main__': TOP=tempfile.mkdtemp(prefix='srw-setup-'); atexit.register(shutil.rmtree,TOP,True); B=TOP+'/ports/srw-vita'; T=B+'/../t'
def sfo(**k):
    keys=b'';data=b'';idx=b''
    for a,v in sorted(k.items()):
        v=v.encode()+b'\0'; idx+=struct.pack('<HHIII',len(keys),0x204,len(v),len(v),len(data)); keys+=a.encode()+b'\0'; data+=v
    h=20+len(idx); return b'\0PSF'+struct.pack('<4I',0x101,h,h+len(keys),len(k))+idx+keys+data
def cid(g): return f'JP0700-{g}_00-FAKEFAKEFAKEFAKE'
def pkg(path,g,cat,ver,kind=0x15,cut=0,bad=0):
    s=sfo(TITLE_ID=g,CATEGORY=cat,APP_VER=ver,TITLE='T'+g); info=0xC0; so=0x200
    h=bytearray(0x1000); h[:4]=b'\x7fPKG'; h[8:12]=info.to_bytes(4,'big'); h[12:16]=(2).to_bytes(4,'big'); h[24:32]=(0x1000).to_bytes(8,'big'); h[0x30:0x30+36]=cid(g).encode()
    h[info:info+16]=struct.pack('>4I',2,4,kind,0); h[info+12:info+28]=struct.pack('>4I',14,8,so,len(s)); h[so:so+len(s)]=s; h[0xff0]=bad
    os.makedirs(os.path.dirname(path),exist_ok=True); open(path,'wb').write(h[:0x1000-cut])
def lic(path,g): os.makedirs(os.path.dirname(path),exist_ok=True); b=bytearray(512); b[0x10:0x34]=cid(g).encode(); open(path,'wb').write(b)
STUB='''#!/usr/bin/env python3
import sys,os,time
sys.path.insert(0,%r)
import test_setup as fake
p,l,o=sys.argv[1:]; h=open(p,'rb').read(); s=h[0x200:0x200+400]
import install as I
k=lambda x: I.sfo(s)[x].split(b"\\0")[0].decode(); g,v,c=k('TITLE_ID'),k('APP_VER'),k('CATEGORY')
if open(l,'rb').read()[0x10:0x34]!=h[0x30:0x54]: sys.exit('failed: the licence is for x')
if h[0xff0]==1: sys.exit('failed: damaged')
def w(n,b): os.makedirs(os.path.dirname(f'{o}/{n}'),exist_ok=True); open(f'{o}/{n}','wb').write(b)
for i in range(0,101,20): print(f'unpacking {i}%%',file=sys.stderr,flush=True); time.sleep(float(os.environ.get('SLOW','0')))
elf=b'\\x7fELF'+(g+v).encode()
w('app/sce_sys/param.sfo',fake.sfo(TITLE_ID=g,CATEGORY='gd',APP_VER=v,TITLE='T'+g)); w('app/eboot.bin',b'enc'+elf); w('eboot.bin',elf); w('app/DATA/a.cpk',(g+v+'a').encode())
if c=='gd': w('app/DATA/b.cpk',(g+'b').encode()); w('app/sce_sys/livearea/contents/icon1.png',b'png')
if h[0xff0]==2:
    if os.fork()==0:
        for i in range(600): open(f'{o}/app/w{i}','w').write('x'); time.sleep(.05)
        os._exit(0)
    os.wait()
'''%(os.path.dirname(os.path.abspath(__file__)))
def sealed(elf):
    '''An encrypted program as far as setup.py looks: its header in the clear, its parts not.'''
    b=bytearray(0x400); b[:4]=b'SCE\0'; struct.pack_into('<Q',b,0x18,len(elf)); struct.pack_into('<4Q',b,0x40,0x100,0x200,0,0x300)
    b[0x100:0x134]=elf[:52]; b[0x200:0x220]=elf[52:84]; struct.pack_into('<4Q',b,0x300,0x380,8,1,1); return bytes(b)
def elf(tag,at=0x81000000):
    d=tag.encode().ljust(64,b'.')+bytes(len(tag)*7); h=bytearray(84); h[:4]=b'\x7fELF'; struct.pack_into('<I',h,24,len(d)); struct.pack_into('<I',h,28,52); struct.pack_into('<H',h,44,1); struct.pack_into('<8I',h,52,1,84,at,at,len(d),len(d),5,4096); return bytes(h)+d
def v3k(g,ver,dump=True,old=False,top='',name=None):
    '''{name: bytes} of a game as Vita3K leaves it, and of the programs it writes.'''
    top=top or g; n=name or '0x81000000-0x8133D074_app0:'
    f={f'{top}/eboot.bin':sealed(elf(g+ver)),f'{top}/sce_module/libc.suprx':sealed(elf('libc'+ver,0)),f'{top}/sce_sys/param.sfo':sfo(TITLE_ID=g,CATEGORY='gp',APP_VER=ver,TITLE='T'+g),f'{top}/DATA/a.cpk':(g+ver+'a').encode(),f'{top}/DATA/b.cpk':os.urandom(3000),f'{top}/sce_sys/livearea/contents/icon1.png':b'png'}
    v='00.50' if old else ver
    if dump: f.update({f'{dump if dump is not True else top}/{n}eboot.elf':elf(g+v+('x' if old else '')),f'{dump if dump is not True else top}/0x80326000-0x80377744_libc.elf':elf('libc'+ver,0x80326000),f'{dump if dump is not True else top}/0x80015000-0x8031FE5C_bootimage.elf':b'\x7fELF'})
    return f
def lay(d,f):
    for n,b in f.items(): os.makedirs(os.path.dirname(f'{d}/{n}'),exist_ok=True); open(f'{d}/{n}','wb').write(b)
def pack(path,f):
    '''zip, 7z by its name'''
    if path.endswith('.zip'):
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in f.items(): z.writestr(n,b)
    else:
        d=tempfile.mkdtemp(); lay(d,f); subprocess.run(['7z','a','-bso0',path,'.'],cwd=d,check=True); shutil.rmtree(d)
def patch(path,g,ver,name=True,pw=False,kind='files'):
    with zipfile.ZipFile(path,'w') as z:
        pre=f'{g}/' if name else 'x/'
        if kind=='files': z.writestr(pre+'DATA/a.cpk','KO'+g+ver); z.writestr(pre+'eboot.bin',b'\x7fELFKO'+g.encode()); z.writestr(pre+'sce_sys/param.sfo',sfo(TITLE_ID=g,TITLE='한글'+g,APP_VER=ver))
        else: z.writestr('k/patch_config.json',json.dumps({'game_id':g,'patches':[{'game_path':'DATA/a.cpk','patch_file':'a.xdelta','md5_original':hashlib.md5((g+ver+'a').encode()).hexdigest(),'md5_patched':hashlib.md5(b'new').hexdigest()}]})); z.writestr('k/a.xdelta',open(B+'/../d','rb').read())
def fresh(can=True):
    shutil.rmtree(B+'/..',ignore_errors=True); os.makedirs(B+'/install'); os.makedirs(B+'/games')
    for f in ('port/setup.py','port/vita3k.py','port/selfelf.py','install.py'): shutil.copy(f'{R}/{f}',B)
    if can: open(B+'/vitaunpack','w').write(STUB); os.chmod(B+'/vitaunpack',0o755)
    open(B+'/pick','w').write('#!/bin/sh\nexit 2\n'); os.chmod(B+'/pick',0o755)
env=dict(os.environ,PYTHONPATH=B if __name__=='__main__' else '',PYTHONDONTWRITEBYTECODE='1')
def look():
    if os.path.exists(T): os.remove(T)
    r=subprocess.run([sys.executable,B+'/setup.py','--look',T],capture_output=True,text=True,env=env); t=open(T).read() if os.path.exists(T) else ''
    if 'Traceback' in r.stderr: print(r.stderr)
    return r.returncode,t
def go():
    r=subprocess.run([sys.executable,B+'/setup.py'],capture_output=True,text=True,env=env)
    if 'Traceback' in r.stderr: print(r.stderr)
    return r.returncode,[l for l in r.stdout.splitlines() if l[0] in 'ED'][-1][2:]
rd=lambda p: open(f'{B}/{p}','rb').read() if os.path.exists(f'{B}/{p}') else None
bad=0
def ok(what,c,*more):
    global bad; print('ok  ' if c else 'FAIL',what,*(() if c else more)); bad+=not c
if __name__=='__main__':
    A,C,Z='PCSG00264','PCSG00495','PCSG00494'; I=B+'/install/'
    fresh(); pkg(I+'g.pkg',A,'gd','01.00'); lic(I+A+'/work.bin',A); patch(I+A+'/ko.zip',A,'01.02'); c,t=look(); ok('번호 폴더 안의 라이선스·zip',c==0 and '시옥편: 게임 + 한글 패치' in t,t); ok('업데이트 필요 경고',"1.02" in t or "01.02" in t,t)
    pkg(I+'z-old.pkg',A,'gp','01.01'); pkg(I+'a-new.pkg',A,'gp','01.02'); c,w=go(); ok('게임+최신 업데이트+패치',c==0 and rd(f'games/{A}/app/DATA/a.cpk')==(A+'01.02a').encode() and rd(f'games/{A}/patch/DATA/a.cpk')==b'KO'+A.encode()+b'01.02',w); ok('다 치움',sorted(os.listdir(I))==['done'],os.listdir(I)); ok('제목',rd(f'games/{A}/title').decode()=='한글'+A+'\n'); ok('라이선스 보관',len(rd(f'games/{A}/work.bin') or b'')==512)
    os.makedirs(B+f'/games/{A}/save'); open(B+f'/games/{A}/save/s','w').write('S')
    pkg(I+'u1.pkg',A,'gp','01.01'); c,t=look(); ok('옛 업데이트 거절',c==4 and '옛것' in t,(c,t)); os.remove(I+'u1.pkg')
    shutil.rmtree(I+'done'); pkg(I+'u3.pkg',A,'gp','01.03'); c,w=go(); ok('나중에 업데이트만(라이선스 없이)',c==0 and '껐습니다' in w and rd(f'games/{A}/eboot.elf')==b'\x7fELF'+A.encode()+b'01.03' and not os.path.exists(B+f'/games/{A}/patch') and not os.path.exists(B+f'/games/{A}/eboot.elf.old'),w); ok('세이브',rd(f'games/{A}/save/s')==b'S')
    fresh(); pkg(I+'g.pkg',A,'gd','01.00'); lic(I+'w.bin',C); c,t=look(); ok('다른 게임 라이선스',c==4 and '라이선스' in t,(c,t))
    for i in range(8): pkg(I+f'dlc{i}.pkg',A,'ac','01.00',kind=0x16)
    c,t=look(); ok('DLC는 한 줄',t.count('DLC')==1 and t.index('라이선스')<t.index('DLC'),t)
    fresh(); pkg(I+'g.pkg',C,'gd','01.00'); lic(I+'w.bin',C); patch(I+'k.zip',C,'01.00')
    b=bytearray(open(I+'k.zip','rb').read()); k=b.find(b'sce_sys/param.sfo')+40; b[k]^=255; open(I+'bad.zip','wb').write(b); c,t=look(); ok('망가진 zip이 막지 않음',c==0 and '손상' in t,(c,t)); os.remove(I+'bad.zip')
    c,w=go(); ok('연옥편',c==0,w)
    pkg(I+'g.pkg',A,'gd','01.02'); lic(I+'w.bin',A); patch(I+'n.zip',C,'01.00',name=False); c,t=look(); ok('이름 없는 패치는 sfo로 구별',c==0 and '연옥편: 한글 패치' in t,t); os.remove(I+'n.zip')
    os.makedirs(I+'rePatch'); 
    for g in (A,C,Z):
        patch(I+'x.zip',g,'01.02'); zipfile.ZipFile(I+'x.zip').extractall(I+'rePatch'); os.remove(I+'x.zip')
    c,t=look(); ok('rePatch 폴더 여러 게임',t.count('한글 패치')>=2 and '천옥편: 게임 패키지' in t,t); c,w=go(); ok('각자 자기 것',rd(f'games/{A}/patch/eboot.bin')==b'\x7fELFKO'+A.encode() and rd(f'games/{C}/patch/eboot.bin')==b'\x7fELFKO'+C.encode(),w)
    fresh(); pkg(I+'g.pkg',A,'gd','01.00'); lic(I+'w.bin',A); open(B+'/../s','wb').write((A+'01.02a').encode()); open(B+'/../n','wb').write(b'new'); subprocess.run(['xdelta3','-e','-f','-S','lzma','-s',B+'/../s',B+'/../n',B+'/../d'],check=True)
    patch(I+'k.zip',A,'01.02',kind='x'); c,w=go(); ok('버전 안 맞는 패치',c==1 and '다른 버전' in w and '일본어로' in w,w); ok('게임은 치움, 패치는 남음',not os.path.exists(I+'g.pkg') and os.path.exists(I+'k.zip'),os.listdir(I))
    pkg(I+'u.pkg',A,'gp','01.02'); c,w=go(); ok('업데이트 넣으면 이어짐',c==0 and rd(f'games/{A}/patch/DATA/a.cpk')==b'new',w)
    pkg(I+'u.pkg',A,'gp','01.02',bad=2); worst=[]
    for k in range(12):   # many times: it once went on for a moment, now and then
        p=subprocess.Popen([sys.executable,B+'/setup.py'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env=env)
        for l in p.stdout:
            if 'P ' in l: break
        time.sleep(.1*k); p.stdout.close(); p.wait()
        if os.path.exists(B+'/work') or subprocess.run(['pgrep','-f',B+'/vitaunpack'],capture_output=True).stdout: worst.append(k)
    ok('멈추면 손자까지 끝남(12번)',not worst,worst); ok('게임은 그대로',rd(f'games/{A}/eboot.elf') is not None and rd(f'games/{A}/patch/DATA/a.cpk')==b'new')
    os.rename(B+f'/games/{A}/eboot.elf',B+f'/games/{A}/eboot.elf.old'); pkg(I+'u.pkg',A,'gp','01.02'); c,w=go(); ok('끊긴 업데이트 잇기',c==0 and rd(f'games/{A}/eboot.elf') and not rd(f'games/{A}/eboot.elf.old') and rd(f'games/{A}/patch/DATA/a.cpk')==b'new',w)
    fresh(); pkg(I+'1.pkg',A,'gd','01.02'); pkg(I+'2.pkg',C,'gd','01.00'); lic(I+'w1.bin',A); lic(I+'w2.bin',C)
    with zipfile.ZipFile(I+'둘.zip','w') as z:
        for g in (A,C): z.writestr(f'rePatch/{g}/eboot.bin',b'\x7fELFKO'+g.encode()); z.writestr(f'rePatch/{g}/sce_sys/param.sfo',sfo(TITLE_ID=g,TITLE='한글'+g))
    c,w=go(); ok('한 zip에 두 게임',c==0 and all(rd(f'games/{g}/patch/eboot.bin')==b'\x7fELFKO'+g.encode() for g in (A,C)) and os.listdir(I)==['done'],w)
    for sec in (.3,1,2,3,4,5,6):   # stopped at any moment, an installed game is still there
        pkg(I+'1.pkg',A,'gd','01.02'); p=subprocess.Popen([sys.executable,'-c',f"import sys,os,time,runpy; r=os.sync; os.sync=lambda: (time.sleep(.7),r()); sys.argv=['{B}/setup.py']; runpy.run_path(sys.argv[0],run_name='__main__')"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env)
        time.sleep(sec); p.stdout.close(); p.wait(); ok(f'{sec}초에 멈춰도 게임이 있음',rd(f'games/{A}/eboot.elf') is not None and rd(f'games/{A}/app/DATA/b.cpk') is not None and not os.path.exists(B+'/work'),os.listdir(B+f'/games/{A}'))
    fresh(); pkg(I+'g.pkg',C,'gd','01.00'); lic(I+'w.bin',C); go(); os.remove(B+f'/games/{C}/app/eboot.bin'); patch(I+'k.zip',C,'01.00'); c,w=go(); ok('컴퓨터로 설치한 게임에 패치만',c==1 and 'pkg와 work.bin' in w,w)
    fresh(); pkg(I+'연옥편/g.pkg',C,'gd','01.00'); lic(I+'연옥편/work.bin',C); os.makedirs(I+'연옥편/patches'); open(I+'연옥편/patch_config.json','w').write('{}'); c,t=look(); ok('풀어 놓은 패치 알림',c==0 and '풀지 말고' in t,t)
    fresh(); pkg(I+'g.pkg',A,'gd','01.00',cut=9); c,t=look(); ok('덜 복사된 pkg',c==4 and t.count('\n')==1 and '덜' in t,t); ok('빈 폴더',(os.remove(I+'g.pkg'),look()[0])[1]==3)
    # Games opened by Vita3K, in what is given away: no vitaunpack there
    def good(g,ver,ko=False): return rd(f'games/{g}/eboot.elf')==elf(g+ver) and rd(f'games/{g}/libc.elf')[:4]==b'\x7fELF' and rd(f'games/{g}/app/DATA/a.cpk')==(g+ver+'a').encode() and bool(rd(f'games/{g}/app/eboot.bin')) and not [n for n in os.listdir(B+f'/games/{g}/app') if n.endswith('.elf')] and bool(rd(f'games/{g}/patch/eboot.bin'))==ko and not os.path.exists(B+'/work')
    for kind in ('zip','7z'):
        fresh(False); pack(I+f'{A}.{kind}',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok(f'{kind}: 찾음',c==0 and '시옥편: 게임 + 한글 패치' in t and '확인할 것' not in t,t); c,w=go(); ok(f'{kind}: 게임+한글 패치',c==0 and good(A,'01.02',True) and os.listdir(I)==['done'] and sorted(os.listdir(I+'done'))==sorted([f'{A}.{kind}','ko.zip']),w)
        fresh(False); pack(I+f'my {C}.{kind}',{**v3k(C,'01.00',dump='elfdumps/'+C,top='ux0/app/'+C),'__MACOSX/._x':b'x'}); c,w=go(); ok(f'{kind}: elfdumps가 따로',c==0 and good(C,'01.00'),w)
        fresh(False); pack(I+f'{A}.{kind}',v3k(A,'01.02',old=True)); c,w=go() if kind=='7z' else look(); ok(f'{kind}: 업데이트 전의 실행 파일',(c==1 or c==4) and '이 게임의 것이 아닙니다' in w and not os.path.exists(B+f'/games/{A}'),(c,w))
        fresh(False); pack(I+f'{A}.{kind}',v3k(A,'01.02',dump=False)); c,w=go() if kind=='7z' else look(); ok(f'{kind}: 실행 파일 없음',(c==1 or c==4) and 'ELF Dumping' in w,(c,w))
        fresh(False); pack(I+f'셋 {A}.{kind}',{**v3k(A,'01.02'),**v3k(C,'01.00')}); c,w=go(); ok(f'{kind}: 하나에 두 게임',c==0 and good(A,'01.02') and good(C,'01.00') and os.listdir(I)==['done'],w)
        b=open(I+f'done/셋 {A}.{kind}','rb').read(); fresh(False); open(I+f'{A}.{kind}','wb').write(b[:len(b)//2]); c,t=look(); ok(f'{kind}: 덜 복사됨',c==4 and '손상' in t,(c,t))
    for dump,what in ((True,'게임 폴더 안'),('elfdumps/'+A,'옆의 elfdumps')):
        fresh(False); lay(I,v3k(A,'01.02',dump=dump,name='0x81000000-0x8133D074_app0_')); c,t=look(); ok(f'폴더, 실행 파일은 {what}',c==0 and '게임' in t and '확인할 것' not in t,t); c,w=go(); ok(f'폴더, 실행 파일은 {what}: 설치',c==0 and good(A,'01.02') and os.listdir(I) in ([],['done']),(w,os.listdir(I)))
    os.makedirs(B+f'/games/{A}/save'); open(B+f'/games/{A}/save/s','w').write('S'); patch(I+'ko.zip',A,'01.02'); go(); pack(I+'again.zip',v3k(A,'01.02')); c,w=go(); ok('다시 넣어도 한글 패치와 세이브',c==0 and good(A,'01.02',True) and rd(f'games/{A}/save/s')==b'S',w)
    fresh(False); lay(I,v3k(A,'01.02',dump=False)); pack(I+'elfdumps.zip',{k:v for k,v in v3k(A,'01.02',dump='elfdumps/'+A).items() if k.startswith('elfdumps')}); c,w=go(); ok('폴더 + elfdumps.zip',c==0 and good(A,'01.02') and os.listdir(I)==['done'],w)
    fresh(False); lay(I+'시옥편',v3k(A,'01.02')); patch(I+'시옥편/ko.zip',A,'01.02'); c,w=go(); ok('묶은 폴더 안의 게임 폴더와 zip',c==0 and good(A,'01.02',True),w)
    fresh(False); pack(I+'g.zip',v3k(A,'01.00')); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('업데이트 안 한 게임',c==0 and '01.02' in t and 'Vita3K에 업데이트' in t,t)
    fresh(False); pkg(I+'g.pkg',A,'gd','01.00'); lic(I+'work.bin',A); pkg(I+'u.pkg',A,'gp','01.02'); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('공개판에 pkg',c==4 and 'Vita3K' in t and t.count('\n')==1,t)
    fresh(False); lay(I,{k:v for k,v in v3k(A,'01.02',dump='elfdumps/'+A,name='x_').items() if k.startswith('elfdumps')}); c,t=look(); ok('elfdumps만',c==4 and 'elfdumps' in t,(c,t))
    fresh(False); lay(I,{k.split('/',1)[1]:v for k,v in v3k(A,'01.02',name='x_').items()}); c,t=look(); ok('install에 흩어진 게임',c==4 and '흩어져' in t,(c,t))
    fresh(False); z=v3k(A,'01.02'); z[f'{A}/eboot.bin']=b'\x7fELF'+z[f'{A}/eboot.bin'][4:]; z[f'{A}/sce_module/libc.suprx']=elf('libc',0); pack(I+'g.zip',{k:v for k,v in z.items() if not k.endswith('.elf')}); c,w=go(); ok('비타에서 푼 게임(암호 없음)',c==0 and rd(f'games/{A}/libc.elf') is not None,w)
    fresh(False); lay(I,v3k(A,'01.02',name='x_')); worst=[]
    for k in range(6):
        if not os.path.exists(I+A): break
        p=subprocess.Popen([sys.executable,B+'/setup.py'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env); time.sleep(.02*k); p.stdout.close(); p.wait()
        if not os.path.exists(I+A+'/eboot.bin') and not rd(f'games/{A}/eboot.elf'): worst.append(k)
    ok('폴더 설치를 멈춰도 게임이 남음',not worst,worst)
    # What the review of 2027-01-01 found
    D=lambda *p: os.path.exists(B+'/'+'/'.join(p))
    fresh(False); f=v3k(A,'01.02'); f={k.replace('_app0:eboot.elf','_app0.elf'):v for k,v in f.items()}; pack(I+'g.zip',f); c,w=go(); ok('윈도우의 app0.elf',c==0 and good(A,'01.02'),w)
    fresh(False); pack(I+'both.zip',{**v3k(A,'01.02'),**v3k(C,'01.00',dump=False)}); c,w=go(); ok('둘 중 하나만 됨: zip은 남고 말함',good(A,'01.02') and D('install','both.zip') and '연옥편' in w and 'ELF' in w,(c,w))
    pack(I+'elf.zip',{k:v for k,v in v3k(C,'01.00',dump='elfdumps/'+C).items() if k.startswith('elfdumps')}); c,w=go(); ok('빠진 것을 넣으면 마저 됨',c==0 and good(C,'01.00') and os.listdir(I)==['done'],(c,w,os.listdir(I)))
    fresh(False); lay(I,{**v3k(A,'01.02',name='x_'),**v3k(C,'01.00',name='y_')}); patch(I+'k1.zip',C,'01.00'); patch(I+'k2.zip',C,'01.00'); go(); ok('안 된 게임의 실행 파일은 그대로',good(A,'01.02') and D('install',C,'y_eboot.elf'),os.listdir(I))
    fresh(False); e={**v3k(A,'01.02',dump='elfdumps/'+A),**v3k(C,'01.00',dump='elfdumps/'+C)}; pack(I+'elf.zip',{k:v for k,v in e.items() if k.startswith('elfdumps')}); pack(I+'a.zip',v3k(A,'01.02',dump=False)); c,w=go(); x=D('install','elf.zip'); pack(I+'c.zip',v3k(C,'01.00',dump=False)); c,w=go(); ok('elfdumps 하나로 게임을 하나씩',x and good(C,'01.00') and os.listdir(I)==['done'],(c,w,os.listdir(I)))
    for cut,at in (('첫 설치','os.replace(f"{new}/eboot.elf", E)'),('버전이 바뀐 뒤','shutil.rmtree(f"{WORK}/old", ignore_errors=True)   # its')):
        fresh(False)
        if cut!='첫 설치': pack(I+'g.zip',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); go()
        code=open(B+'/setup.py').read(); assert code.count(at)==1
        open(B+'/setup.py','w').write(code.replace(at,'os._exit(9); '+at)); lay(I,v3k(A,'01.03',name='x_')); subprocess.run([sys.executable,B+'/setup.py'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env); open(B+'/setup.py','w').write(code); shutil.rmtree(B+'/work',ignore_errors=True); c,t=look()
        if cut=='첫 설치': ok('첫 설치가 끊기면 말함',c==4 and '끊겼습니다' in t,(c,t)); patch(I+'ko.zip',A,'01.03'); c,t=look(); ok('끊긴 게임에 패치만 있을 때',c==4 and '끊겼습니다' in t,(c,t)); pack(I+'g.zip',v3k(A,'01.03')); c,w=go(); ok('다시 넣으면 됨',good(A,'01.03',True),w)
        else: ok('버전이 바뀐 직후 끊겨도 옛 한글 패치는 꺼짐',rd(f'games/{A}/eboot.elf')==elf(A+'01.03') and not D('games',A,'patch'),os.listdir(B+f'/games/{A}'))
    fresh(False); lay(I,v3k(A,'01.02',name='x_')); patch(I+A+'/ko.zip',A,'01.02'); c,w=go(); ok('게임 폴더 안의 패치 zip',c==0 and good(A,'01.02',True) and os.listdir(I)==['done'],(c,w))
    fresh(False); lay(I,{**v3k(A,'01.02',top='ux0/app/'+A,dump='elfdumps/'+A,name='x_'),f'ux0/user/00/savedata/{A}/s':b's',f'ux0/license/{A}/x.rif':b'r'}); c,t=look(); ok('ux0를 통째로',c==0 and '한글 패치' not in t and '확인할 것' not in t,t); c,w=go(); ok('ux0를 통째로: 설치',c==0 and good(A,'01.02') and D('install','ux0','user','00','savedata',A,'s'),w)
    fresh(False); pack(I+f'{A}.zip',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); go(); pack(I+f'{A}.7z',v3k(A,'01.00')); c,w=go(); ok('7z의 옛 버전은 안 덮음',c==1 and '옛 버전' in w and good(A,'01.02',True),(c,w))
    fresh(False); pack(I+f'{A}.7z',v3k(A,'01.00')); pack(I+f'{A}_new.7z',v3k(A,'01.02')); c,t=look(); ok('7z 둘',c==4 and '둘 이상' in t and t.count('\n')==1,(c,t))
    fresh(False); pack(I+f'{A}.7z',v3k(A,'01.02')); pack(I+'z.zip',v3k(C,'01.00')); tmp=tempfile.mkdtemp(); env['TMPDIR']=tmp; c,t=look(); ok('살펴볼 때 임시 파일 없음',c==0 and not os.listdir(tmp),os.listdir(tmp)); go(); ok('설치 뒤에도 없음',not os.listdir(tmp),os.listdir(tmp)); del env['TMPDIR']; os.rmdir(tmp)
    fresh(False); pack(I+'g.zip',{**v3k(A,'01.02',top='ux0/app/'+A),f'ux0/rePatch/{A}/DATA/a.cpk':b'KO'}); c,t=look(); ok('게임 zip 안의 한글 패치',c==0 and '함께 든 한글 패치' in t,t)
    for n in (f'{A}.7z.001',f'{A}.egg',f'{A}.part1.rar'): fresh(False); open(I+n,'wb').write(b'x'); open(I+f'{A}.part2.rar','wb').write(b'x'); c,t=look(); ok(n,c==4 and '나뉜' in t and t.count('\n')==1,(c,t))
    fresh(False); z=zipfile.ZipFile(I+'g.zip','w',zipfile.ZIP_DEFLATED)
    class K(zipfile.ZipInfo):
        def _encodeFilenameFlags(s): return s.filename.encode('cp949'),0
    for k,v in v3k(A,'01.02',top='시옥편').items(): z.writestr(K(k),v,zipfile.ZIP_DEFLATED)
    z.close(); c,w=go(); ok('윈도우 한글 이름 폴더',c==0 and good(A,'01.02'),w)
    fresh(False); d=tempfile.mkdtemp(); lay(d,v3k(A,'01.02')); subprocess.run(['7z','a','-tzip','-mm=Deflate64','-bso0',I+f'{A}.zip','.'],cwd=d,check=True); shutil.rmtree(d); c,w=go(); ok('Deflate64 zip',c==0 and good(A,'01.02'),w)
    # The second look
    fresh(False); pack(I+'g.zip',v3k(A,'01.00')); go(); pack(I+'g.zip',v3k(A,'01.02',old=True)); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('새 버전이 거절되면 패치도 기다림',c==4 and '이 게임의 것이 아닙니다' in t and t.count('\n')==1,(c,t)); pack(I+'g.zip',v3k(A,'01.02')); c,w=go(); ok('고쳐 넣으면 한글판',c==0 and good(A,'01.02',True),w)
    def both(path):
        with zipfile.ZipFile(path,'w') as z:
            for g,v in ((A,'01.02'),(C,'01.00')):
                n=f'one-{g}.zip'; patch(B+'/'+n,g,v)
                with zipfile.ZipFile(B+'/'+n) as q:
                    for x in q.namelist():
                        if g+'/' in x: z.writestr(x[x.index(g+'/'):],q.read(x))
                os.remove(B+'/'+n)
    fresh(False); both(I+'ko-all.zip'); pack(I+'a.zip',v3k(A,'01.02')); pack(I+'c.zip',v3k(C,'01.00',dump=False)); go(); x=D('install','ko-all.zip'); pack(I+'c.zip',v3k(C,'01.00')); c,w=go(); ok('두 게임용 패치는 나중 게임까지 남음',x and good(A,'01.02',True) and good(C,'01.00',True),(x,c,w))
    fresh(False); pack(I+'g100.zip',v3k(A,'01.00')); pack(I+'g102.zip',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); c,w=go(); ok('옛 zip과 새 zip',c==0 and good(A,'01.02',True) and os.listdir(I)==['done'],(w,os.listdir(I))); pack(I+'g100.zip',v3k(A,'01.00')); c,t=look(); ok('옛 zip은 거절',c==4 and '옛 버전' in t,(c,t))
    fresh(False); pack(I+'both.zip',{**v3k(A,'01.02'),**v3k(C,'01.00',dump=False)}); go(); c,t=look(); ok('이미 설치한 게임은 다시 안 물음',c==4 and '연옥편' in t and '시옥편' not in t,(c,t))
    fresh(False); pack(I+f'{A}.7z',v3k(A,'01.02')); pack(I+f'{A}_n.7z',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('7z 둘과 패치: 말은 하나',c==4 and t.count('\n')==1,t)
    b=open(I+f'{A}.7z','rb').read(); fresh(False); open(I+f'{A}.zip','wb').write(b[:99]); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('덜 복사된 게임과 패치: 말은 하나',c==4 and '손상' in t and t.count('\n')==1,t)
    fresh(False); pack(I+'g.zip',v3k(C,'01.01')); go(); pack(I+f'{C}.7z',v3k(C,'01.00')); patch(I+'ko.zip',C,'01.00'); c,w=go(); ok('연옥편은 업데이트 없는 판으로 되돌림',c==0 and good(C,'01.00',True),(c,w))
    fresh(False); lay(I+'Vita3K',{**v3k(A,'01.02',top='ux0/app/'+A,dump='elfdumps/'+A,name='x_'),f'cache/shaders/{A}/e/a.spv':b's','vs0/app/NPXS10001/eboot.bin':b'x','vs0/app/NPXS10001/sce_sys/param.sfo':sfo(TITLE_ID='NPXS10001')}); patch(I+'ko.zip',A,'01.02'); c,t=look(); ok('Vita3K 폴더 통째로',c==0 and '게임 + 한글 패치' in t and '확인할 것' not in t,t)
    fresh(); pack(I+'g.zip',v3k(A,'01.00')); pkg(I+'u.pkg',A,'gp','01.02'); lic(I+'work.bin',A); c,t=look(); ok('푼 게임에 업데이트 pkg',c==0 and '업데이트 pkg를 쓸 수 없' in t,t); go(); ok('그 pkg는 그대로',D('install','u.pkg'),os.listdir(I))
    fresh(); pkg(I+'g.pkg',A,'gd','01.02'); lic(I+'work.bin',A); lay(I,v3k(A,'01.02',dump=False)); c,t=look(); ok('본인용: 실행 파일 없는 폴더와 pkg',c==0 and '게임' in t,(c,t))
    for way in ('첫 설치','새 버전'):
        fresh(False)
        if way!='첫 설치': pack(I+'g.zip',v3k(A,'01.02')); patch(I+'ko.zip',A,'01.02'); go()
        code=open(B+'/setup.py').read(); open(B+'/setup.py','w').write(code.replace('import install as I','import os as _o, time as _t\n_s=_o.sync\ndef _y(): _t.sleep(.4); _s()\n_o.sync=_y\nimport install as I',1)); lay(I,v3k(A,'01.03',name='x_'))
        p=subprocess.Popen([sys.executable,B+'/setup.py'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env,text=True)
        for l in p.stdout:
            if '제자리' in l: break
        time.sleep(.9); p.stdout.close(); p.wait(); open(B+'/setup.py','w').write(code)
        ok(f'옮기는 중에 멈춤({way}): 반쪽이 없음',(rd(f'games/{A}/title') or b'').decode().startswith('제3차') and D('games',A,'art','logo.png') and rd(f'games/{A}/eboot.elf')==elf(A+'01.03') and not D('games',A,'patch') and not D('games',A,'eboot.elf.old') and (way=='첫 설치' or D('games',A,'patch-old')),[rd(f'games/{A}/title'),os.listdir(B+f'/games/{A}')])
    print('실패',bad); sys.exit(bad>0)
