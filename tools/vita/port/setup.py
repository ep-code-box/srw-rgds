#!/usr/bin/env python3
"""Installs on the RG DS itself what lies in srw-vita/install: games opened by Vita3K on a computer (vita3k.py) and translations;
where vitaunpack lies beside this file, also games' packages with their licences, and updates. What is given away has no vitaunpack.

  setup.py --look <file>   writes there what was found, for pick --ask or --tell.
                           Exit 0: something can be installed, 4: nothing can, but there is something to say, 3: nothing there
  setup.py                 installs it; what it says is for pick --show

A game goes to games/<ID> once it is whole, so one that fails or is stopped leaves nothing behind but the files it was made
of. What was installed is moved to install/done. Saves are never touched.
"""
import hashlib, os, re, shutil, signal, subprocess, sys, threading, time, unicodedata, zipfile
B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B); sys.dont_write_bytecode = True
import install as I, selfelf, vita3k as V
I.print = lambda *a, **k: print(*a, file=sys.stderr)   # standard output is for pick

IN, DONE, WORK, GAMES = f"{B}/install", f"{B}/install/done", f"{B}/work", f"{B}/games"
STORY = {"PCSG00264": "제3차 슈퍼로봇대전 Z 시옥편", "PCSG00495": "제3차 슈퍼로봇대전 Z 연옥편", "PCSG00494": "제3차 슈퍼로봇대전 Z 천옥편"}
MB = 1 << 20

NEEDS = {"PCSG00264": "01.02", "PCSG00494": "01.02"}   # the version their Korean translations are made for

CAN = os.path.isfile(f"{B}/vitaunpack")   # open packages
UPDATE = "업데이트 pkg도 함께 넣어 주세요." if CAN else "Vita3K에 업데이트를 설치하고 ELF Dumping을 다시 켠 다음, 게임을 한 번 실행해서 새로 생긴 elfdumps의 파일과 함께 넣어 주세요."
WRONG = {"no-dump": "실행 파일(eboot.elf나 app0.elf, 그리고 libc.elf)이 없습니다. Vita3K에서 ELF Dumping을 켜고 게임을 한 번 실행한 뒤 elfdumps의 파일도 함께 넣어 주세요.",
         "old-dump": "실행 파일(eboot.elf나 app0.elf, 그리고 libc.elf)이 이 게임의 것이 아닙니다. Vita3K에서 ELF Dumping을 켜고 게임을 다시 한 번 실행해서 새로 생긴 파일을 넣어 주세요.",
         "no-module": "게임 폴더에 빠진 파일이 있습니다. 폴더를 통째로 넣어 주세요."}

class Stop(Exception): pass   # with what to tell the player

def package(path):
    """(content ID, "gd" a game, "gp" an update, else None; its size when whole, its version) of a package, or None."""
    try:
        with open(path, "rb") as f:
            h = f.read(0x60)
            if h[:4] != b"\x7fPKG": return None
            at, count, size = int.from_bytes(h[8:12], "big"), min(int.from_bytes(h[12:16], "big"), 64), int.from_bytes(h[24:32], "big")
            kind = about = None
            for _ in range(count):
                f.seek(at); b = f.read(16)
                if len(b) < 16: break
                what, n, x, y = (int.from_bytes(b[i:i + 4], "big") for i in range(0, 16, 4))
                if what == 2: kind = x
                if what == 14: about = x, y
                at += 8 + n
            cat = version = ""
            if kind == 0x15 and about and about[1] <= MB: f.seek(about[0]); b = f.read(about[1]); cat, version = word(b, "CATEGORY"), word(b, "APP_VER")
            return I.content_id(h, 0x30), cat if cat in ("gd", "gp") else None, size, version
    except (OSError, ValueError, KeyError, IndexError, I.struct.error): return None

def word(b, key):
    return I.sfo(b).get(key, b"").split(b"\0")[0].decode("utf-8", "replace")

def installed(i):
    """The version of the game on the card, "" if it is not there."""
    try:
        if not any(os.path.isfile(f"{GAMES}/{i}/{e}") for e in ("eboot.elf", "eboot.elf.old")): return ""
        with open(f"{GAMES}/{i}/app/sce_sys/param.sfo", "rb") as f: return word(f.read(), "APP_VER") or "?"
    except (OSError, ValueError, IndexError, I.struct.error): return ""

def zip_names(path):
    with zipfile.ZipFile(path) as z: return [i.filename.replace("\\", "/") for i in z.infolist()]

def folders(names):
    """The games whose numbers are folders in it."""
    return {m for n in names for m in re.findall(r"(?:^|/)(PCS[A-Z]\d{5})/", n)}

def patch_id(names, read, path):
    """The game a translation says it is for, or None; a set when it has files for several."""
    if len(folders(names)) > 1: return folders(names)
    for n in names:
        if n.rsplit("/", 1)[-1] == "patch_config.json":
            i = I.json.loads(read(n).decode("utf-8-sig")).get("game_id")
            if i: return str(i)
    for n in names:
        if n.lower().endswith("sce_sys/param.sfo"):
            i = word(read(n), "TITLE_ID")
            if i: return i
    found = {m for n in [os.path.basename(path), *names] for m in re.findall(r"PCS[A-Z]\d{5}", n)}
    return found.pop() if len(found) == 1 else None

def is_patch(names):
    return any(re.search(r"(^|/)(patch_config\.json|PCS[A-Z]\d{5}/.+|eboot\.bin|sce_sys/.+|[^/]+\.(cpk|xdelta))$", n, re.I) for n in names)

def licence_kind(p):
    """Its content ID, "text" for one written out as zRIF, or None."""
    low = p.lower()
    try:
        if low.endswith((".bin", ".rif")) and os.path.getsize(p) == 512:
            with open(p, "rb") as f: return I.content_id(f.read(), 0x10)
        if low.endswith(".txt") and os.path.getsize(p) <= 4096:
            with open(p, "rb") as f: return "text" if re.fullmatch(rb"[A-Za-z0-9+/]{40,}=*", b"".join(f.read().split())) else None
    except OSError: pass
    return None

def look():
    """({game ID: what to install}, [what to tell])"""
    jobs, tell, files, licences, texts, patches, addons, refused = {}, [], [], {}, [], [], 0, set()
    job = lambda i: jobs.setdefault(i, {"ready": None, "game": None, "updates": [], "patches": []})
    turned = set()   # games that were given, and refused for what is told
    wrong, twice, broken = [], set(), False
    ready, sealed, whole = [], 0, V.Folder(IN); found = [x for x in V.dumps(whole) if not x[1].startswith("done/")]   # games opened by Vita3K, packages that cannot be opened here, programs
    spent[:] = [(f"{IN}/{n}", V.ids(n)) for n in whole.sizes if n.lower().endswith(".elf")]
    def drop(i, why=None):   # a game that is not taken: what it lies in must stay where it is
        j = jobs.pop(i, None); b, lost = (j["ready"], j["patches"]) if j else (None, [])
        if b: held.add(b[0].path)
        held.update(lost)
        if why: tell.append(f"{STORY.get(i, i)}: {why}"); dropped.append(tell[-1])
    for top in (IN, GAMES):   # licences first, wherever they lie: also those put away, and those kept with the games
        for d, ds, fs in os.walk(top):
            if top == GAMES and d != GAMES: ds.clear()
            for n in sorted(fs):
                k = None if n.startswith(".") else licence_kind(f"{d}/{n}")
                if k == "text": texts.append(f"{d}/{n}")
                elif k: licences.setdefault(k, f"{d}/{n}")
    loose = False
    def archive(p, n):
        nonlocal broken
        low = n.lower()
        try:
            b = V.box(p); tops, programs = V.games(b.sizes), V.dumps(b)
            if not (tops and isinstance(b, V.Packed)): found.extend(programs)   # those in a 7z game are for itself: to look at them here takes long
            if tops:
                ready.extend((b, t) for t in tops)
                if any(x.lower().endswith(V.PACKED) for x in b.sizes): files.append(f"{n}: 안에 든 압축 파일은 읽지 않습니다. 한글 패치 zip은 따로 넣어 주세요.")
                elif is_patch([x for x in b.sizes if V.ours(x) and not x.lower().endswith(".elf") and not any(x.startswith(t) for t in tops)]): files.append(f"{n}: 게임과 함께 든 한글 패치는 읽지 않습니다. 한글 패치 zip은 따로 넣어 주세요.")
                return
            if programs: spent.append((p, V.ids(" ".join([n, *b.sizes])))); return
            if not low.endswith(".zip"): files.append(f"{n}: 게임이 들어 있지 않습니다. 한글 패치라면 압축을 풀어 폴더째 넣거나 zip으로 다시 묶어 넣어 주세요."); return
            inside = [x for x in zip_names(p) if V.ours(x)]
            if any(x.lower().endswith(".pkg") for x in inside): files.append(f"{n}: pkg가 압축되어 있습니다. " + ("압축을 풀어서 넣어 주세요." if CAN else "pkg는 바로 설치할 수 없습니다. 방법은 README.txt에 있습니다."))
            elif is_patch(inside):
                def read(x):
                    with zipfile.ZipFile(p) as z: return z.read(next(i for i in z.infolist() if i.filename.replace("\\", "/") == x))
                patches.append((p, patch_id(inside, read, p)))
            else: files.append(f"{n}: 무엇인지 알 수 없는 압축 파일입니다.")
        except Exception as e: print(f"{p}: {e!r}", file=sys.stderr); files.append(f"{n}: 압축 파일이 손상됐거나 암호가 걸려 있습니다."); refused.update(V.ids(n)); broken = broken or not V.ids(n)
    def folder(d, depth):
        nonlocal addons, loose, sealed
        try: names = sorted(n for n in os.listdir(d) if not n.startswith(".") and n != "__MACOSX")
        except OSError: return
        if d != IN and all(os.path.exists(f"{d}/{n}") for n in ("eboot.bin", "sce_sys/param.sfo", "sce_module")):
            ready.append((V.Folder(d), ""))
            for n in names:
                if n.lower().endswith(V.PACKED): archive(f"{d}/{n}", n)   # main() takes them out of it
            return
        box = d == IN or any(n.lower().endswith((".pkg", ".zip", ".7z", ".rar")) or licence_kind(f"{d}/{n}") for n in names)
        if not box:   # an unzipped translation is taken whole, one of several games by its parts
            inner = [os.path.relpath(os.path.join(a, f), d).replace("\\", "/") for a, _, fs in os.walk(d) for f in fs if not f.startswith(".")]
            inner = [n for n in inner if V.ours(n)]
            if inner and all(n.lower().endswith(".elf") for n in inner): return
            several = V.games(inner) or len(folders(inner)) > 1 or sum(n.rsplit("/", 1)[-1] == "patch_config.json" for n in inner) > 1
            packed = any(n.lower().endswith((".pkg", ".zip", ".7z", ".rar")) for n in inner)
            if not several and not packed and (is_patch(inner) or inner and re.fullmatch(r"PCS[A-Z]\d{5}", os.path.basename(d))):
                try: patches.append((d, patch_id(inner, lambda n: open(f"{d}/{n}", "rb").read(), d)))
                except Exception as e: print(f"{d}: {e!r}", file=sys.stderr); files.append(f"{os.path.basename(d)}: 한글 패치를 읽을 수 없습니다.")
                return
        for n in names:
            p, low = f"{d}/{n}", n.lower()
            if os.path.isdir(p):
                if p != DONE and depth < 5 and low not in V.ELSE:
                    if box and low in ("patches", "sce_sys", "data", "commondata"): loose = True
                    else: folder(p, depth + 1)
            elif low.endswith(".pkg"):
                k = package(p)
                if not k: files.append(f"{n}: 비타 게임 패키지가 아닙니다."); continue
                i = k[0][7:16]
                if not CAN and k[1]: sealed += 1; refused.add(i)
                elif os.path.getsize(p) < k[2]: files.append(f"{n}: 파일이 덜 받아졌거나 덜 복사됐습니다."); refused.add(i)
                elif not k[1]: addons += 1
                elif k[1] == "gp": job(i)["updates"].append((p, k[0], k[3]))
                elif not job(i)["game"]: job(i)["game"] = (p, k[0], k[3])
            elif re.search(r"\.(001|part0*1\.rar|egg|alz|tar|gz|tgz|xz|iso|vpk)$", low): files.append(f"{n}: 나뉜 압축 파일이거나 읽을 수 없는 형식입니다. 나누지 않은 zip 하나로 다시 묶어 넣어 주세요.")
            elif re.search(r"\.part\d+\.rar$", low): pass
            elif low.endswith(V.PACKED): archive(p, n)
            elif low in ("patch_config.json", "eboot.bin") or low.endswith((".xdelta", ".cpk")): loose = True
    folder(IN, 0)
    if any(n.lower().startswith("sce_module/") for n in whole.sizes): files.append("게임 파일이 install 폴더에 흩어져 있습니다. 게임 폴더째, 또는 zip으로 묶어 넣어 주세요."); loose = False
    for b, top in ready:
        what = os.path.basename(b.path)
        try:
            if isinstance(b, V.Packed):   # to look inside takes minutes: that is done when it is installed
                i, version = next(iter(re.findall(r"PCS[A-Z]\d{5}", top)[-1:] or re.findall(r"PCS[A-Z]\d{5}", what)), None), "?"
                if not i: held.add(b.path); files.append(f"{what}: 어느 게임인지 알 수 없습니다. 파일 이름에 게임 번호(예: PCSG00495)를 넣어 주세요."); continue
            else:
                about = b.read(V.inside(b, top + "sce_sys/param.sfo")); i, version = word(about, "TITLE_ID"), word(about, "APP_VER") or "?"
                if not re.fullmatch(r"[A-Z]{4}\d{5}", i): raise ValueError("no game number")
                V.programs(b, top, found, i)
        except I.Problem as e: print(f"{b.path}: {e}", file=sys.stderr); held.add(b.path); refused.add(i); wrong.append((i, WRONG[e.key])); continue
        except Exception as e: print(f"{b.path}: {e!r}", file=sys.stderr); held.add(b.path); refused.update(V.ids(f"{what} {top}")); files.append(f"{what}: 게임 파일이 손상됐습니다. 다시 넣어 주세요."); dropped.append(files[-1]); continue
        j = job(i); new = (b, top, version); old = j["ready"]
        if old and old[2] == version == "?": twice.add(i)   # which is the newer one is not known before they are unpacked
        if old and (old[2] if old[2] != "?" else "") >= (version if version != "?" else ""): new, old = old, new
        j["ready"] = new
        if old:   # put away with the one that is used, or it would be offered at the next start
            if isinstance(old[0], V.Folder) or len(V.games(old[0].sizes)) > 1: held.add(old[0].path)
            else: j.setdefault("spare", []).append(old[0].path)
            tell.append(f"{STORY.get(i, i)}: 게임이 둘 이상 있어 {os.path.basename(new[0].path)}만 씁니다.")
    for i, why in dict.fromkeys(wrong):
        if i not in jobs or not (jobs[i]["ready"] or jobs[i]["game"]): drop(i, why + (" 업데이트를 설치했다면 그 뒤에 다시 실행해야 합니다." if why == WRONG["old-dump"] and i in NEEDS else "")); turned.add(i)
    for i in twice: turned.add(i); tell[:] = [t for t in tell if not t.startswith(f"{STORY.get(i, i)}: 게임이 둘")]; drop(i, "게임 압축 파일이 둘 이상입니다. 하나만 남겨 주세요.")
    here = {i for i in (os.listdir(GAMES) if os.path.isdir(GAMES) else ()) if installed(i)}
    for p, i in patches:
        if isinstance(i, set):
            able = i & ({k for k, j in jobs.items() if j["game"] or j["ready"]} | here)
            for k in able: job(k)["patches"].append(p)
            if i & (refused | turned) - able: held.add(p)
            if not able: files.append(f"{os.path.basename(p)}: 이 한글 패치에 맞는 게임이 없습니다.")
            continue
        if not i:   # it does not say: clear only when there is one game it can be for
            able = {k for k, j in jobs.items() if j["game"] or j["ready"]} | here | refused
            i = next(iter(able)) if len(able) == 1 else None
        if i: job(i)["patches"].append(p)
        else: files.append(f"{os.path.basename(p)}: 어느 게임의 한글 패치인지 알 수 없습니다. 파일 이름에 게임 번호(예: PCSG00495)를 넣어 주세요.")
    for i, j in sorted(jobs.items()):
        name, now = STORY.get(i, i), installed(i)
        if not j["game"] and not j["ready"] and i in turned: drop(i); continue   # nor its translation: that is for the one that was refused
        if not j["game"] and not j["ready"] and not now:
            if i not in refused and not broken: tell.append(f"{name}: " + ("게임 패키지(.pkg)가 없습니다." if CAN else "Vita3K로 푼 게임이 없습니다."))
            drop(i); continue
        if j["ready"] and j["game"] and any(u[2] > j["ready"][2] for u in j["updates"]): held.add(j["ready"][0].path); j["ready"] = None   # the package, which can take the update
        if j["ready"]:
            for u in [u for u in j["updates"] if u[2] > j["ready"][2] != "?"]: j["updates"].remove(u); tell.append(f"{name}: Vita3K로 푼 게임에는 업데이트 pkg를 쓸 수 없습니다. 게임 pkg를 넣거나 Vita3K에 업데이트를 설치해 주세요.")
        unused = [u[0] for u in [j["game"], *j["updates"]] if u] if j["ready"] else []
        if j["ready"]: j["game"], j["updates"] = None, []   # it is open already, and has its update in it
        j["old"] = []   # each update holds all that came before it: only the newest counts, and none older than the game here
        if j["updates"]:
            j["updates"].sort(key=lambda u: u[2]); *older, newest = j["updates"]
            if not j["game"] and now != "?" and newest[2] < now:
                tell.append(f"{name}: 업데이트 {newest[2]}은 지금 설치된 {now}보다 옛것입니다."); older.append(newest); newest = None
            j["updates"], j["old"] = [newest] if newest else [], [u[0] for u in older]
            if not j["game"] and not j["updates"] and not j["patches"]: drop(i); continue
        if not j["game"] and not j["ready"] and not j["updates"] and not os.path.isfile(f"{GAMES}/{i}/eboot.elf"): drop(i); continue   # cut off: told below
        j["old"] += unused + j.get("spare", [])
        j["licence"] = {c: licences.get(c) for c in [x[1] for x in [j["game"], *j["updates"]] if x]}
        if not all(j["licence"].values()) and not texts:
            drop(i, "라이선스(work.bin)가 없거나 다른 게임의 것입니다."); continue
        if len(j["patches"]) > 1:
            drop(i, f"한글 패치가 {len(j['patches'])}개입니다. 하나만 남겨 주세요."); continue
        j["texts"] = texts
        will = (j["updates"] or [j["game"] or j["ready"]])[-1]; will = will[2] if will else now
        if j["patches"] and will != "?" and will < NEEDS.get(i, ""): tell.append(f"{name}: 한글 패치에 업데이트 {NEEDS[i]}가 필요합니다. {UPDATE}")
        elif now and now != "?" and will != "?" and will < now:
            if j["ready"] and i in NEEDS: drop(i, f"지금 설치된 {now}보다 옛 버전({will})이라 설치하지 않습니다."); continue
            tell.append(f"{name}: 지금 설치된 {now}보다 옛 버전({will})이 됩니다.")
        elif j["ready"] and j["ready"][0].path in held and will == now and not j["patches"] and os.path.isfile(f"{GAMES}/{i}/eboot.elf"): drop(i)   # it came out of there already; what stays there is for another game
    for i in here:
        if i not in jobs and not os.path.isfile(f"{GAMES}/{i}/eboot.elf"): tell.append(f"{STORY.get(i, i)}: 설치가 중간에 끊겼습니다. " + ("업데이트 pkg를" if CAN else "게임을") + " 다시 넣어 주세요.")
    if sealed: tell.append("pkg는 바로 설치할 수 없습니다. 컴퓨터의 Vita3K로 푼 게임을 넣어 주세요. 방법은 srw-vita 폴더의 README.txt에 있습니다.")
    if found and not ready and not jobs and not tell and not (V.ids(" ".join(n for _, n in found)) or {""}) <= here: tell.append("실행 파일(elfdumps)만 있습니다. Vita3K로 푼 게임 폴더도 함께 넣어 주세요.")
    if loose: tell.append("한글 패치는 압축을 풀지 말고 받은 zip 그대로 넣어 주세요.")
    if addons: tell.append(f"추가 콘텐츠(DLC) {addons}개는 지원하지 않습니다.")
    return dict(sorted(jobs.items(), key=lambda k: (list(STORY).index(k[0]) if k[0] in STORY else 9, k[0]))), tell + files

# ---- saying how it goes, and stopping when the player leaves

lock, child, parts = threading.RLock(), None, (0, 100)   # parts: the piece of the bar for what is being done
def say(kind, words=""):
    with lock:
        try: sys.stdout.write(f"{kind} {str(words).replace(chr(10), chr(92) + 'n')}\n"); sys.stdout.flush()
        except OSError: leave()
leaving, going = False, threading.Lock()   # going: held while the unpacker is started, and for good by the thread that leaves
def halt():
    """For the installing thread: does not come back once the other one is leaving, or it would take the end of the unpacker for a failure and go on."""
    while leaving: time.sleep(1)
def leave():
    """The screen is gone: the player stopped it."""
    global leaving
    going.acquire(); leaving = True
    p = child
    if p:   # it does its work in a process of its own: both must be gone before the folder is
        try:
            os.killpg(p.pid, signal.SIGKILL); p.wait()
            for _ in range(100): os.killpg(p.pid, signal.SIGKILL); time.sleep(0.05)   # again: a process just being made may have missed it
        except OSError: pass
    for _ in range(20):   # the other thread may be writing its last file there
        shutil.rmtree(WORK, ignore_errors=True)
        if not os.path.exists(WORK): break
        time.sleep(0.1)
    V.clean(); os._exit(1)
def alive():
    while True: time.sleep(0.5); say("K")
last, users, spent = [-1], {}, []   # users: the games that still need a file that several share; spent: files with nothing but programs, and the games they name
held, dropped, moved = set(), [], []   # held: files with a game that was not taken; dropped: what was said of those; moved: what went to done/
def percent(n):
    n = parts[0] + (parts[1] - parts[0]) * n // 100
    if n != last[0]: last[0] = n; say("P", n)

# ---- installing

def room(need):
    free = shutil.disk_usage(B).free
    if free < need: raise Stop(f"카드의 빈 공간이 모자랍니다.\n{need // MB:,}MB가 필요한데 {free // MB:,}MB 남아 있습니다.")

def run(cmd):
    """7zz, in a process of its own that can be stopped; its count moves the bar."""
    global child
    with going: child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    at, said = 0, b""
    while b := os.read(child.stdout.fileno(), 65536):
        said = (said + b)[-2000:]
        for n in re.findall(rb"(?<!\d)(\d+)%", b):
            if at < int(n) <= 100: at = int(n); percent(at)
    good = child.wait() == 0; halt(); child = None
    if not good: print(re.sub(rb"[\b\r]+", b"\n", said).decode("utf-8", "replace"), file=sys.stderr); raise ValueError("7zz failed")
V.Packed.run = staticmethod(run)

def open_ready(i, b, top, others, span):
    """A game Vita3K has opened: its programs into work/gd. Returns where the game's folder is; one the player put in as a folder stays there until the end."""
    global parts
    out = f"{WORK}/gd"; os.makedirs(out)
    try:
        say("M", "게임의 실행 파일을 확인하는 중입니다."); parts = (span[0], span[0] + (span[1] - span[0]) // 5)
        every = V.dumps(V.Folder(IN))
        for d, _, fs in os.walk(IN):
            for f in sorted(fs):
                if f.lower().endswith(V.PACKED) and not f.startswith(".") and f"{d}/{f}" != b.path:
                    try: every += V.dumps(V.box(f"{d}/{f}"))
                    except Exception as e: print(f"{f}: {e!r}", file=sys.stderr)
        for n, d in V.programs(b, top, V.dumps(b) + every, i).items():
            with open(f"{out}/{n}", "wb") as f: f.write(d)
        if isinstance(b, V.Folder): percent(100); return b.path
        say("M", "게임의 압축을 푸는 중입니다."); parts = (parts[1], span[1])
        if isinstance(b, V.Zip) and not b.plain:
            done, size = 0, sum(b.sizes.values()) or 1
            def going_on(n):
                nonlocal done
                halt(); done += n; percent(min(100, done * 100 // size))
            b.unpack(top, f"{WORK}/x", going_on); return f"{WORK}/x"
        run(V.unpacking(b, f"{WORK}/x", others))
    except I.Problem as e: print(e, file=sys.stderr); raise Stop(WRONG[e.key])
    except NotImplementedError as e: print(f"{b.path}: {e!r}", file=sys.stderr); raise Stop("이 zip의 압축 방식은 읽을 수 없습니다. 게임 폴더의 이름을 게임 번호로 바꾸고 다시 압축해 주세요.")
    except (ValueError, KeyError, RuntimeError, EOFError, I.struct.error, zipfile.BadZipFile, zipfile.zlib.error) as e:
        print(f"{b.path}: {e!r}", file=sys.stderr); raise Stop("압축 파일이 손상됐거나 암호가 걸려 있습니다.")
    at = V.root(f"{WORK}/x", i)
    if not at: raise Stop("압축 파일 안에 이 게임이 없습니다.")
    return at

def unpack(path, cid, _, j, kind, span):
    """Into work/<kind>: app, eboot.elf, libc.elf"""
    global child, parts
    room(os.path.getsize(path) * 21 // 20 + 200 * MB)
    out, why = f"{WORK}/{kind}", ""
    for licence in [j["licence"][cid]] if j["licence"][cid] else j["texts"]:
        shutil.rmtree(out, ignore_errors=True)
        with going: child = subprocess.Popen([f"{B}/vitaunpack", path, licence, out], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
        said, step = [], None
        for l in child.stderr:
            m = re.fullmatch(r"(unpacking|decrypting) (\d+)%\n", l)
            if not m: said.append(l.strip()); print(l, end="", file=sys.stderr); continue
            if step != m[1]:
                step = m[1]; say("M", ("게임" if kind == "gd" else "업데이트") + (" 파일을 꺼내는 중입니다." if step == "unpacking" else " 파일의 암호를 푸는 중입니다."))
            parts = (span[0], sum(span) // 2) if step == "unpacking" else (sum(span) // 2, span[1])
            percent(int(m[2]))
        good = child.wait() == 0; halt(); child = None
        if good: j["used"] = licence; break
        why = " ".join(said)
        if "licence is for" not in why and "zRIF" not in why: break
    else: raise Stop("라이선스가 이 게임의 것이 아닙니다.\n이 pkg와 함께 받은 work.bin을 넣어 주세요.")
    if not good: raise Stop("게임 파일을 풀지 못했습니다.\n라이선스가 맞지 않거나, pkg가 손상됐거나, 카드의 공간이 모자랍니다.")
    for src, dst, base in ("eboot.bin", "eboot.elf", None), ("libc.suprx", "libc.elf", 0x80325000):
        if os.path.exists(f"{out}/{src}"):
            with open(f"{out}/{src}", "rb") as f: b = selfelf.elf_of(f.read())
            with open(f"{out}/{dst}", "wb") as f: f.write(selfelf.moved(b, base) if base else b)
            os.remove(f"{out}/{src}")
    return out

def put(path, b):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f: f.write(b); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)

def swap(new, old):
    """new takes old's place. The one that was there goes only when the card has all of the new one."""
    os.sync()
    with lock:
        shutil.rmtree(f"{WORK}/old", ignore_errors=True)
        if os.path.lexists(old): os.replace(old, f"{WORK}/old")
        os.replace(new, old); os.sync()

def put_away(paths):
    os.makedirs(DONE, exist_ok=True)
    for p in paths:
        if not p.startswith(IN + "/") or p.startswith(DONE + "/") or not os.path.lexists(p): continue
        to, n = f"{DONE}/{os.path.basename(p)}", 1
        while os.path.lexists(to): n += 1; a, b = os.path.splitext(os.path.basename(p)); to = f"{DONE}/{a}-{n}{b}"
        try: os.replace(p, to); moved.append(p)
        except OSError as e: print(f"{p} stays: {e}", file=sys.stderr); continue
        d = os.path.dirname(p)
        while d.startswith(IN + "/"):   # folders this leaves empty
            try: os.rmdir(d)
            except OSError: break
            d = os.path.dirname(d)

def first_line(path):
    try:
        with open(path) as f: return f.readline().strip()
    except OSError: return ""

def install(i, j):
    """Returns what is to be said of it when all is done; raises Stop."""
    global parts
    G, name = f"{GAMES}/{i}", STORY.get(i, i)
    E, O = f"{G}/eboot.elf", f"{G}/eboot.elf.old"
    shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK); last[0] = -1
    extra = lambda p: (os.path.getsize(p) if os.path.isfile(p) else 0) * 2 + 400 * MB   # what a translation may take
    box, top, _ = j["ready"] or (None, "", ""); others = folders(f"{n}/" for n in box.sizes) - {i} if box else set()
    packed = 0 if not box or isinstance(box, V.Folder) else sum(s for n, s in box.sizes.items() if not others & set(n.split("/"))) or 1
    room((packed + sum(os.path.getsize(x[0]) for x in [j["game"], *j["updates"]] if x)) * 21 // 20 + 200 * MB + sum(map(extra, j["patches"])))   # all of it, before the long work
    say("T", name); say("P", 0)
    size = lambda x: os.path.getsize(x[0]) if x else 0
    fresh = j["game"] or box
    first = packed or MB if box else size(j["game"])
    whole = first + sum(map(size, j["updates"])) + (150 * MB if j["patches"] else 0) or 1
    at, spans = 0, []
    for x in [first, *map(size, j["updates"])]:
        n = at + 98 * x // whole; spans.append((at, n)); at = n
    made_for = first_line(f"{G}/patch-version") or first_line(f"{G}/version")   # the version the translation here was made for
    new = f"{WORK}/gd"
    app = f"{new}/app"
    if j["game"]: unpack(*j["game"], j, "gd", spans[0])
    if box: app = open_ready(i, box, top, others, spans[0])
    if isinstance(box, V.Packed):   # its version could not be seen before
        with open(f"{app}/sce_sys/param.sfo", "rb") as f: version = word(f.read(), "APP_VER")
        if i in NEEDS and version < installed(i).strip("?"): raise Stop(f"지금 설치된 {installed(i)}보다 옛 버전({version})입니다. 설치된 게임은 그대로 두었습니다. 이 파일은 install 폴더에서 빼 주세요.")
    ups = [unpack(*u, j, f"gp{n}", s) for n, (u, s) in enumerate(zip(j["updates"], spans[1:]))]
    def turn_off():
        """The translation here, when its program and files belong to another version of the game than now lies in new: together with the game, or a cut would leave them mixed."""
        with open((f"{app}" if fresh else f"{G}/app") + "/sce_sys/param.sfo", "rb") as f: version = word(f.read(), "APP_VER")
        if not os.path.isdir(f"{G}/patch") or made_for.split()[:1] == [version]: return False
        shutil.rmtree(f"{G}/patch-old", ignore_errors=True); os.replace(f"{G}/patch", f"{G}/patch-old")
        for x in f"{G}/cache/patched.elf", f"{G}/patch-version", f"{G}/art/logo.png":
            if os.path.exists(x): os.remove(x)
        return True
    title = lambda b: unicodedata.normalize("NFKC", word(b, "TITLE")).replace("\n", " ").strip()
    def sign():
        """What the menu shows of the game, and its version: before the player can stop it."""
        about = open(f"{G}/app/sce_sys/param.sfo", "rb").read()
        note = f"{word(about, 'APP_VER')} {hashlib.md5(open(E, 'rb').read()).hexdigest()}"
        put(f"{G}/version", note.encode() + b"\n")
        if not os.path.isdir(f"{G}/patch"): put(f"{G}/title", (STORY.get(i) or title(about) or i).encode() + b"\n")
        if not os.path.exists(f"{G}/art/logo.png"):
            b = I.picture(None, f"{G}/app")
            if b: put(f"{G}/art/logo.png", b)
        os.sync(); return about, note
    off = False
    if fresh or ups:
        say("M", "게임을 제자리에 옮기는 중입니다.")
        if fresh:
            for up in ups: I.lay_over(up, new)
            os.makedirs(G, exist_ok=True); os.sync()   # the long one while the old game is still whole; from here to the end it cannot be stopped
            with lock:
                if os.path.exists(E): os.replace(E, O)   # not in the list of games until it is whole again
                elif not os.path.exists(O): shutil.copyfile(f"{new}/eboot.elf", O); os.sync()   # the mark of a first install too: if it is cut off here, that is told
                off = turn_off()
                swap(app, f"{G}/app")
                if os.path.exists(f"{new}/libc.elf"): os.replace(f"{new}/libc.elf", f"{G}/libc.elf")
                elif os.path.exists(f"{G}/libc.elf"): os.remove(f"{G}/libc.elf")
                os.replace(f"{new}/eboot.elf", E); sign()
                if os.path.exists(O): os.remove(O)
            if box:   # the programs the player put beside the game's files
                for n in os.listdir(f"{G}/app"):
                    if n.lower().endswith(".elf"): os.remove(f"{G}/app/{n}")
                shutil.rmtree(f"{G}/app/elfdumps", ignore_errors=True); shutil.rmtree(f"{WORK}/x", ignore_errors=True)
            shutil.rmtree(f"{WORK}/old", ignore_errors=True)   # its room is needed for the translation
        else:
            os.sync()
            with lock:
                if os.path.exists(E): os.replace(E, O); os.sync()   # the same: a game with half an update must not be played
                for up in ups: I.lay_over(up, G)   # the program comes last
                off = turn_off()
                os.sync()
                if not os.path.exists(E): os.replace(O, E)
                sign()
                if os.path.exists(O): os.remove(O)
        for up in ups: shutil.rmtree(up, ignore_errors=True)
        if j.get("used"):   # for updates to come
            with open(j["used"], "rb") as f: put(f"{G}/" + ("work.bin" if os.path.getsize(j["used"]) == 512 else "licence.txt"), f.read())
    about, note = sign()
    result = name + ": 설치했습니다."
    if os.path.isdir(f"{G}/patch") and (fresh or ups):
        result += " (전에 넣은 한글 패치를 그대로 씁니다)"
    if off:
        result += " 게임의 버전이 바뀌어 전에 넣은 한글 패치는 껐습니다. 이 버전에 맞는 한글 패치를 넣어 주세요."
    if box and packed:
        users[box.path].discard(i)
        if not users[box.path] and box.path not in held: put_away([box.path])
    put_away([x[0] for x in [j["game"], *j["updates"]] if x] + j["old"] + [x for x in (j.get("used"),) if x])   # the translation may still fail: this much is done
    if j["patches"]:
        parts = (at, 99); src = j["patches"][0]; done = 0; new = f"{WORK}/patch"
        say("M", "한글 패치를 적용하는 중입니다.")
        if os.path.isdir(src): total = sum(len(f) for _, _, f in os.walk(src))
        else: total = len(zip_names(src))
        room(extra(src))
        try:
            if not os.path.exists(f"{G}/app/eboot.bin"): raise I.Problem("no-program", "put here by tools/vita/install.py, which left eboot.bin out")
            for n, b in I.patch_files(src, f"{G}/app", i):
                os.makedirs(os.path.dirname(f"{new}/{n}"), exist_ok=True)
                with open(f"{new}/{n}", "wb") as f: f.write(b)
                done += 1; percent(min(99, done * 100 // max(total, 1)))
            if not done: raise I.Problem("patch-files", "nothing in it")
        except (I.Problem, zipfile.BadZipFile, KeyError, ValueError, EOFError, RuntimeError, zipfile.zlib.error) as e:
            print(f"{i}: {e!r}", file=sys.stderr)
            why = {"patch-game": "다른 게임의 한글 패치입니다.", "patch-version": f"이 한글 패치는 다른 버전의 게임에 맞춘 것입니다. 지금 게임은 {word(about, 'APP_VER')}입니다. " + (UPDATE if i in NEEDS else "업데이트를 설치하지 않은 게임이 필요할 수 있습니다."),
                   "no-program": "설치된 게임에 패치에 필요한 파일(eboot.bin)이 없습니다. " + ("게임 pkg와 work.bin, 업데이트도 함께 넣어 주세요." if CAN else "Vita3K로 푼 게임도 함께 넣어 주세요."),
                   "patch-files": "한글 패치가 이 게임의 파일과 맞지 않습니다."}.get(getattr(e, "key", ""), "한글 패치 파일이 손상됐습니다. 다시 받아 주세요.")
            raise Stop(why + ("\n전에 설치한 한글판은 그대로 있습니다." if os.path.isdir(f"{G}/patch") else "\n게임은 일본어로 설치되어 있습니다."))
        swap(new, f"{G}/patch")
        with lock:
            if os.path.exists(f"{G}/cache/patched.elf"): os.remove(f"{G}/cache/patched.elf")   # taken out of the new one at the next start
        put(f"{G}/patch-version", note.encode() + b"\n")
        if os.path.isfile(f"{G}/patch/sce_sys/param.sfo"): put(f"{G}/title", (title(open(f"{G}/patch/sce_sys/param.sfo", "rb").read()) or name).encode() + b"\n")
        b = I.picture(src, f"{G}/app")
        if b: put(f"{G}/art/logo.png", b)
        shutil.rmtree(f"{G}/patch-old", ignore_errors=True)
        os.sync(); users[src].discard(i)
        if not users[src] and src not in held: put_away([src])
        result = name + ": 한글판으로 설치했습니다." if fresh else name + ": 한글 패치를 적용했습니다."
    percent(100)
    return result

def cover():
    """The shelf's picture, made of the games'; one that the player put there stays."""
    ports = os.path.dirname(B); to, ours = f"{ports}/media/box/SRW Vita.png", f"{B}/cover.md5"
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    try:
        if os.path.exists(to) and not (os.path.exists(ours) and open(ours).read().strip() == md5(to)): return
        tmp = f"{WORK}/cover.png"
        if subprocess.run([f"{B}/pick", "--cover", B, tmp], stdout=subprocess.DEVNULL).returncode: return
        put(ours, md5(tmp).encode()); put(to, open(tmp, "rb").read())
    except OSError as e: print(f"no picture for the shelf: {e}", file=sys.stderr)

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--look":
        jobs, tell = look(); V.clean()
        print("\n".join([f"{i}: {j}" for i, j in jobs.items()] + tell), file=sys.stderr)
        if not jobs and not tell: return 3
        most = 5   # there is room for no more
        if len(tell) > most: tell = tell[:most] + [f"그 밖에 {len(tell) - most}개 (srw-vita/setup.log에 모두 있습니다)"]
        lines = []
        for i, j in jobs.items():
            what = [w for w, x in (("게임", j["ready"] or j["game"]), ("업데이트", j["updates"]), ("한글 패치", j["patches"])) if x]
            lines.append(f"· {STORY.get(i, i).replace('제3차 슈퍼로봇대전 Z ', '')}: {' + '.join(what)}")
        with open(sys.argv[2], "w") as f:
            if jobs: f.write("새 게임 파일을 찾았습니다\n" + "\n".join(lines) + "\n\n게임 하나에 10분쯤 걸립니다. 충전기를 꽂고 덮개를 열어 두세요." + ("\n\n확인할 것:\n" if tell else ""))
            else: f.write("설치할 수 없는 파일이 있습니다\n")
            f.write("\n".join(tell))
        return 0 if jobs else 4
    if len(sys.argv) > 1: print(__doc__); return 2
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    threading.Thread(target=alive, daemon=True).start()
    jobs, _ = look()
    good, bad = [], []
    for j in jobs.values():   # archives the player put inside a game's folder: out of it, or they would go with it
        if not j["ready"] or not isinstance(j["ready"][0], V.Folder): continue
        d = j["ready"][0].path
        for n in sorted(os.listdir(d)):
            if not n.lower().endswith(V.PACKED): continue
            to, k = f"{IN}/{n}", 1
            while os.path.lexists(to): k += 1; a, b = os.path.splitext(n); to = f"{IN}/{a}-{k}{b}"
            os.replace(f"{d}/{n}", to)
            for x in jobs.values():
                if x["ready"] and x["ready"][0].path == f"{d}/{n}": x["ready"][0].path = to
                x["patches"] = [to if p == f"{d}/{n}" else p for p in x["patches"]]
            spent[:] = [(to if p == f"{d}/{n}" else p, w) for p, w in spent]
    for i, j in jobs.items():
        for p in j["patches"] + ([j["ready"][0].path] if j["ready"] else []): users.setdefault(p, set()).add(i)
    for i, j in jobs.items():
        try: good.append(install(i, j))
        except Stop as e: bad.append(f"{STORY.get(i, i)}: {e}")
        except Exception as e:
            import traceback; traceback.print_exc()
            full = isinstance(e, OSError) and e.errno == 28
            bad.append(f"{STORY.get(i, i)}: " + ("카드의 빈 공간이 모자랍니다." if full else f"설치하지 못했습니다. ({type(e).__name__}: {e})"))
    shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK, exist_ok=True); cover(); shutil.rmtree(WORK, ignore_errors=True); os.sync()
    if good and not bad and not held: put_away([p for p, who in spent if all(installed(i) for i in who)])   # a game that is not here yet may need them
    V.clean()
    bad += dropped; words = "\n".join(good + bad)
    if moved: words += "\n\n설치를 마친 파일은 srw-vita/install/done 폴더로 옮겼습니다. 공간이 필요하면 " + ("지워도 됩니다. work.bin은 보관해 두세요." if CAN else "지워도 됩니다.")
    say("T", "설치를 마쳤습니다" if not bad else "설치하지 못한 것이 있습니다"); say("E" if bad else "D", words)
    return 1 if bad else 0

if __name__ == "__main__":
    c = main()
    for f in sys.stdout, sys.stderr:
        try: f.flush()
        except OSError: pass
    os._exit(c)
