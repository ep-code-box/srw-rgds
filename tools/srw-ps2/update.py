#!/usr/bin/env python3
"""Updates the PS2 engine from the project's releases on GitHub: the tags ps2-<number>; SRW Vita's are others.

  update.py --page look|switch   the text of a question for pick --ask; exit 1: nothing to ask
  update.py --look               asks GitHub; where there is a newer one, /tmp/srw-ps2-newer holds the question about it
  update.py --get                gets it and lays it out in engine/<number>, beside the one in use
  update.py --switch             goes over to the other set on the card (without network)

--look and --get speak to pick --show. A release holds the engine alone. Nothing outside engine/ is ever written, and a set in
use is never changed: the new one counts from the moment its file "complete" is there.
"""
import hashlib, json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); ALL = os.path.dirname(HERE); B = os.path.dirname(ALL); MINE = int(os.path.basename(HERE))
API = "https://api.github.com/repos/ep-code-box/srw-rgds/releases?per_page=50"
FROM = "https://github.com/ep-code-box/srw-rgds/releases/download/"
NEWER = "/tmp/srw-ps2-newer"
MUST = {"srw-engine", "libarmvu.so", "pick", "launch.sh", "update.py", "abi", "version"}
MAY = re.compile(r"README\.txt|(settings|programs|licenses)/[A-Za-z0-9][A-Za-z0-9._-]*")
RUN = {"srw-engine", "pick", "launch.sh", "update.py"}
MB = 1 << 20

class Stop(Exception): pass   # with what to tell the player

def read(path):
    try: return open(path, encoding="utf-8").read().strip()
    except (OSError, ValueError): return ""

def sets(all_=False):
    """The complete sets that fit the game files, newest first."""
    n = sorted((int(d) for d in os.listdir(ALL) if re.fullmatch(r"[0-9]+", d) and os.path.exists(f"{ALL}/{d}/complete")), reverse=True)
    return n if all_ else [d for d in n if read(f"{ALL}/{d}/abi") == read(f"{B}/games/abi")]

def other():
    """The set to go over to: the newest before this one, or else one that was put aside."""
    n = [d for d in sets() if d != MINE]
    return next((d for d in n if d < MINE), n[0] if n else None)

def ask(url): return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "srw-ps2"}), timeout=10)

def newest():
    """The newest release above every set on the card that fits the game files, or None."""
    top, abi, best, strange = max(sets(True) + [MINE]), read(f"{B}/games/abi"), None, None
    with ask(API) as r: all_ = json.loads(r.read(8 * MB))
    for x in all_:
        m = re.fullmatch(r"ps2-([0-9]{1,6})", x["tag_name"])
        if not m or x["draft"] or x["prerelease"] or int(m[1]) <= top: continue
        for a in x["assets"]:
            d = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
            if a["name"] != f"srw-ps2-rgds-abi{abi}.zip" or a["state"] != "uploaded" or not d or not a["browser_download_url"].startswith(FROM): continue
            if not best or int(m[1]) > best["n"]: best = {"n": int(m[1]), "url": a["browser_download_url"], "size": a["size"], "sha": d[1], "notes": x.get("body") or ""}
            break
        else: strange = int(m[1])
    if not best and strange: raise Stop(f"버전 {strange}은 게임 파일도 새로 만들어야 쓸 수 있습니다.")
    return best

def none():
    top = max(sets() + [MINE])
    return Stop("이미 가장 새 버전입니다." if top == MINE else f"가장 새 버전 {top}은 이미 카드에 있습니다. " + ("X를 누르고 B를 누르면 버전을 바꿀 수 있습니다." if other() == top else "지금은 쓰지 않도록 꺼져 있습니다."))

def news(body):
    """The points under the notes' heading "바뀐 것", as plain text."""
    out, on = [], False
    for l in body.splitlines():
        if l.startswith("#"): on = l.strip("# ").startswith("바뀐 것"); continue
        if on and re.match(r"[-*] ", l):
            l = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", l[2:]).replace("**", "").replace("`", "")
            l = "".join(c for c in l if c.isprintable()).strip()
            out.append("· " + (l if len(l) <= 90 else l[:89] + "…"))
    return out[:6]

lock = threading.Lock()
def say(kind, words=""):
    with lock:
        try: sys.stdout.write(f"{kind} " + str(words).replace("\n", "\\n") + "\n"); sys.stdout.flush()
        except OSError: clean(); os._exit(1)   # the player stopped it: pick is gone

def alive():
    while True: time.sleep(0.5); say("K")

def clean():
    shutil.rmtree(f"{ALL}/new", ignore_errors=True)
    try: os.remove(f"{ALL}/part")
    except OSError: pass

def look():
    say("T", "업데이트"); say("M", "새 버전이 있는지 확인하는 중입니다.")
    x = newest()
    if not x: raise none()
    what = news(x["notes"])
    with open(NEWER, "w", encoding="utf-8") as f: f.write(f"새 버전 {x['n']} ({x['size'] / 1e6:.1f}MB)\n지금은 버전 {MINE}입니다.\n\n" + ("바뀐 것\n" + "\n".join(what) + "\n\n" if what else "") + "게임과 세이브, 설정은 그대로입니다. B를 누르면 받지 않고 돌아갑니다.")

def drop(path):
    """Out of the memory and onto the card, so that what is read next comes from the card."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
        if hasattr(os, "posix_fadvise"): os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally: os.close(fd)

def opens(place, g):
    """What the engine in `place` ends with when it is to open the game file g; 0: it does."""
    try: return subprocess.run([f"{place}/srw-engine", "--check", f"{B}/games/{g}"], env=dict(os.environ, PS2X_VU1_JIT_LIB=f"{place}/libarmvu.so"), stdin=subprocess.DEVNULL, stdout=sys.stderr, timeout=60).returncode
    except (OSError, subprocess.TimeoutExpired) as e: return e

def get():
    say("T", "업데이트"); say("M", "새 버전을 확인하는 중입니다."); say("P", 0)
    x = newest()
    if not x: raise none()
    clean(); keep = {MINE, next((d for d in sets() if d != MINE and any(f.startswith("good.") for f in os.listdir(f"{ALL}/{d}"))), other())}
    for d in os.listdir(ALL):   # also one that was never finished
        if re.fullmatch(r"[0-9]+", d) and int(d) not in keep:
            try: os.remove(f"{ALL}/{d}/complete"); os.sync()   # first: a set that is half gone must not count
            except FileNotFoundError: pass
            shutil.rmtree(f"{ALL}/{d}")
    if shutil.disk_usage(ALL).free < 5 * x["size"] + 20 * MB: raise Stop("카드의 빈 공간이 모자랍니다.")
    say("T", f"업데이트 {x['n']}"); say("M", "새 버전을 받는 중입니다."); h, n, told = hashlib.sha256(), 0, 0
    with ask(x["url"]) as r, open(f"{ALL}/part", "wb") as f:
        while b := r.read(64 << 10):
            n += len(b); h.update(b); f.write(b)
            if n > x["size"]: break
            if (p := n * 70 // x["size"]) != told: told = p; say("P", p)
    if n != x["size"] or h.hexdigest() != x["sha"]: raise Stop("받은 파일이 온전하지 않습니다. 다시 해 주세요.")
    say("M", "압축을 풀고 확인하는 중입니다."); new = f"{ALL}/new"
    with zipfile.ZipFile(f"{ALL}/part") as z:
        files = [i for i in z.infolist() if not i.is_dir()]; names = {i.filename for i in files}
        if len(names) != len(files) or not MUST <= names or not all(i in MUST or MAY.fullmatch(i) for i in names): raise Stop("릴리스의 내용이 올바르지 않습니다.")
        if sum(i.file_size for i in files) > 200 * MB: raise Stop("릴리스의 내용이 올바르지 않습니다.")
        if z.read("version").decode().strip() != str(x["n"]) or z.read("abi").decode().strip() != read(f"{B}/games/abi"): raise Stop("릴리스의 내용이 올바르지 않습니다.")
        for i in files:
            to = f"{new}/{i.filename}"; os.makedirs(os.path.dirname(to), exist_ok=True)
            with z.open(i) as a, open(to, "wb") as b: shutil.copyfileobj(a, b, MB)
            try: os.chmod(to, 0o755 if i.filename in RUN else 0o644)
            except OSError: pass
            drop(to)
        say("P", 80)
        for i in files:   # once more, from the card
            with open(f"{new}/{i.filename}", "rb") as f:
                if zlib.crc32(f.read()) != i.CRC: raise Stop("카드에 제대로 쓰지 못했습니다. 다시 해 주세요.")
    say("P", 85); say("M", "새 버전으로 게임 파일을 여는 중입니다.")
    for g in sorted(os.listdir(f"{B}/games")):   # the new engine must open every game file that is here
        if not g.endswith(".so") or g[0] == ".": continue
        c = opens(new, g)
        if c not in (0, 70) and opens(HERE, g) != 0: print("check", g, "opens with neither", file=sys.stderr); continue   # not the new one's fault
        if c != 0: print("check", g, c, file=sys.stderr); raise Stop("새 버전이 이 기기의 게임 파일을 열지 못합니다.")
    say("P", 95); to = f"{ALL}/{x['n']}"
    with lock:   # from here on it is not stopped halfway
        os.rename(new, to)
        os.sync()
        open(f"{to}/complete", "w").close()
        os.sync()
        clean()
    say("D", f"버전 {x['n']}을 받았습니다.\n\nA를 누르면 새 버전으로 시작합니다.\n새 버전이 실행되지 않으면 지금 버전 {MINE}으로 저절로 돌아옵니다.")

def switch():
    to = other()
    if to is None: return 1
    for d in sets():
        if d > to: open(f"{ALL}/{d}/off", "w").close()
    for f in "off", "try.1", "try.2":
        try: os.remove(f"{ALL}/{to}/{f}")
        except FileNotFoundError: pass
    os.sync(); print("over to", to, file=sys.stderr); return 0

def page(what):
    to = other()
    if what == "look": print(f"업데이트\n지금 버전은 {MINE}입니다.\n\nGitHub에 새 버전이 있는지 확인할까요? Wi-Fi가 켜져 있어야 합니다.\n\n" + (f"B를 누르면 버전 {to}(으)로 바꾸기를 고를 수 있습니다." if to is not None else "B를 누르면 게임 목록으로 돌아갑니다."))
    elif to is None: return 1
    else: print(f"버전 바꾸기\n지금 버전은 {MINE}입니다.\n\n카드에 있는 버전 {to}(으)로 바꿀까요? 게임과 세이브, 설정은 그대로입니다.\n\nB를 누르면 게임 목록으로 돌아갑니다.")
    return 0

def main(a):
    if len(a) == 2 and a[0] == "--page" and a[1] in ("look", "switch"): return page(a[1])
    if a == ["--switch"]: return switch()
    if a not in (["--look"], ["--get"]): print(__doc__); return 2
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    try: os.remove(NEWER)
    except OSError: pass
    threading.Thread(target=alive, daemon=True).start()
    try: look() if a == ["--look"] else get(); return 0
    except Stop as e: why = str(e)
    except Exception as e:
        import traceback; traceback.print_exc()
        why = "카드의 빈 공간이 모자랍니다." if getattr(e, "errno", 0) == 28 else f"GitHub가 지금 답하지 않습니다. 잠시 뒤에 다시 해 주세요. ({e.code})" if isinstance(e, urllib.error.HTTPError) else "GitHub에 연결하지 못했습니다. Wi-Fi와 기기의 날짜를 확인해 주세요." if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)) else f"업데이트하지 못했습니다. ({type(e).__name__})"
    clean(); say("E", why + f"\n\n지금 버전 {MINE}은 그대로 쓸 수 있습니다.")
    return 1

if __name__ == "__main__":
    c = main(sys.argv[1:])
    for f in sys.stdout, sys.stderr:
        try: f.flush()
        except OSError: pass
    os._exit(c)
