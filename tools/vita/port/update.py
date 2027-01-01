#!/usr/bin/env python3
"""Updates SRW Vita itself from the project's releases on GitHub. Theirs are the tags vita-<number>; the PS2 ports have others.

  update.py --check <file>   asks GitHub, behind the menu (menu.sh). Where there is a newer one: update/ask (what pick --ask
                             shows), update/version and, last, <file> with its number. Otherwise they are taken away.
  update.py                  gets it and lays it out in update/ready; what it says is for pick --show
  update.py --finish         puts update/ready in place, also one that was cut off. Exit 0: done, 1: the card refused, 3: none there

Only what a release holds is replaced. Games, saves, install and the settings are never touched, whatever a release holds.
"""
import hashlib, json, os, re, shutil, signal, sys, threading, time, urllib.error, urllib.request, zipfile
B = os.path.dirname(os.path.abspath(__file__)); U = f"{B}/update"
API = "https://api.github.com/repos/ep-code-box/srw-rgds/releases?per_page=50"
FROM = "https://github.com/ep-code-box/srw-rgds/releases/download/"
ZIP, TOP, ENTRY = "srw-vita-rgds.zip", "srw-vita/", "SRW Vita.sh"
OURS = {"games", "install", "work", "update", "options.conf", "last"}   # the player's: never from a release
LAST = ["update.py", "menu.sh", "VERSION"]   # in this order, after all the others: until then the next start goes on with it
MUST = LAST + ["play.sh", "pick", "dcrt", "setup.py"]
MB = 1 << 20

class Stop(Exception): pass   # with what to tell the player

def number(s):
    m = re.match(r"\d+(?:\.\d+)*", s.strip())
    if not m: return None
    n = [int(x) for x in m[0].split(".")]
    while len(n) > 1 and not n[-1]: n.pop()
    return n

def version(d=B):
    try: return open(f"{d}/VERSION", encoding="utf-8").read().strip()
    except (OSError, ValueError): return ""

def ask(url): return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "srw-vita"}), timeout=10)

def newest():
    """The newest release that is newer than this one, or None."""
    mine, best = number(version()), None
    if mine is None: return None   # laid out by install.py from a computer
    with ask(API) as r: all_ = json.loads(r.read(8 * MB))
    for x in all_:
        m = re.fullmatch(r"vita-(\d+(?:\.\d+)*)", x["tag_name"])
        if not m or x["draft"] or x["prerelease"] or number(m[1]) <= (best or {"n": mine})["n"]: continue
        for a in x["assets"]:
            d = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
            if a["name"] == ZIP and a["state"] == "uploaded" and d and a["browser_download_url"].startswith(FROM):
                best = {"n": number(m[1]), "version": m[1], "url": a["browser_download_url"], "size": a["size"], "sha": d[1], "notes": x.get("body") or ""}
    return best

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

def write(path, text):
    with open(path + ".new", "w", encoding="utf-8") as f: f.write(text); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)

def forget():
    for n in "ask", "version":
        try: os.remove(f"{U}/{n}")
        except FileNotFoundError: pass

def check(flag):
    os.closerange(3, 256)   # the menu's screen is not ours to hold
    signal.alarm(25)        # a name that is never answered
    x = newest(); os.makedirs(U, exist_ok=True)
    if not x: print("nothing newer than", version() or "(no version)", file=sys.stderr); return forget()
    print("newer:", x["version"], file=sys.stderr); what = news(x["notes"])
    text = f"새 버전이 나왔습니다\n지금 {version()} → 새 버전 {x['version']} ({x['size'] / 1e6:.1f}MB)\n\n" + ("바뀐 것\n" + "\n".join(what) + "\n\n" if what else "") + "게임과 세이브, 설정은 그대로입니다."
    old = [open(f"{U}/{n}", encoding="utf-8", errors="replace").read() if os.path.exists(f"{U}/{n}") else None for n in ("ask", "version")]
    if old != [text, x["version"]]: write(f"{U}/ask", text); write(f"{U}/version", x["version"])   # a card is not written to for nothing
    write(flag, x["version"])

lock = threading.Lock()
def say(kind, words=""):
    with lock:
        try: sys.stdout.write(f"{kind} " + str(words).replace("\n", "\\n") + "\n"); sys.stdout.flush()
        except OSError: clean(); os._exit(1)   # the player stopped it: pick is gone. Still locked: nothing is renamed meanwhile

def clean():
    for n in "new", "old": shutil.rmtree(f"{U}/{n}", ignore_errors=True)
    try: os.remove(f"{U}/part")
    except OSError: pass

def alive():
    while True: time.sleep(0.5); say("K")

def target(name):
    """Where a file of the release goes, or None for one that has no business here."""
    if name == ENTRY: return f"{os.path.dirname(B)}/{ENTRY}"
    p = name[len(TOP):].split("/") if name.startswith(TOP) else [""]
    if "\\" in name or any(x in ("", ".", "..") for x in p) or p[0].lower() in OURS: return None
    return "/".join([B, *p])

def get():
    say("T", "업데이트"); say("M", "새 버전을 확인하는 중입니다."); say("P", 0)
    x = newest()
    if not x: forget(); raise Stop("이미 가장 새 버전입니다.")
    clean(); os.makedirs(U, exist_ok=True)
    if shutil.disk_usage(B).free < 5 * x["size"] + 20 * MB: raise Stop("카드의 빈 공간이 모자랍니다.")
    say("T", f"업데이트 {x['version']}"); say("M", "새 버전을 받는 중입니다."); h, n, told = hashlib.sha256(), 0, 0
    with ask(x["url"]) as r, open(f"{U}/part", "wb") as f:
        while b := r.read(64 << 10):
            n += len(b); h.update(b); f.write(b)
            if n > x["size"]: break
            if (p := n * 80 // x["size"]) != told: told = p; say("P", p)
    if n != x["size"] or h.hexdigest() != x["sha"]: raise Stop("받은 파일이 온전하지 않습니다. 다시 해 주세요.")
    say("M", "새 버전의 압축을 푸는 중입니다.")
    with zipfile.ZipFile(f"{U}/part") as z:
        files = [i for i in z.infolist() if not i.is_dir() and target(i.filename)]
        names = {i.filename for i in files}
        if not all(TOP + m in names for m in MUST) or z.read(TOP + "VERSION").decode().strip() != x["version"]: raise Stop("릴리스에 빠진 파일이 있습니다.")
        for k, i in enumerate(files):
            to = f"{U}/new/{i.filename}"; os.makedirs(os.path.dirname(to), exist_ok=True)
            with z.open(i) as a, open(to, "wb") as b: shutil.copyfileobj(a, b, MB)
            try: os.chmod(to, 0o755 if i.external_attr >> 16 & 0o100 else 0o644)
            except OSError: pass
            say("P", 80 + 19 * (k + 1) // len(files))
    say("M", "카드에 쓰는 중입니다."); os.sync(); say("K")
    with lock:   # update/ready is there whole or not at all
        if os.path.isdir(f"{U}/ready"): os.rename(f"{U}/ready", f"{U}/old")
        os.rename(f"{U}/new", f"{U}/ready"); clean(); os.sync()
    say("D", f"새 버전 {x['version']}을 받았습니다.\n\nA를 누르면 바꾸고 다시 시작합니다.")   # the menu does it: pick itself is one of the files

def finish():
    R = f"{U}/ready"
    if not os.path.isdir(R): return 3
    new, mine = number(version(R + "/" + TOP.rstrip("/"))), number(version())
    if new is not None and (mine is None or new > mine):   # not one that was overtaken by a zip unpacked by hand
        files = [os.path.relpath(os.path.join(d, f), R) for d, _, fs in os.walk(R) for f in fs]
        late = {TOP + n: k for k, n in enumerate(LAST, 1)}
        for group in range(len(LAST) + 1):
            put = [(f"{R}/{n}", target(n)) for n in sorted(files) if late.get(n, 0) == group and target(n)]
            for a, to in put:   # copies: update/ready stays whole until VERSION is there, so this can be done again from the start
                os.makedirs(os.path.dirname(to), exist_ok=True); shutil.copyfile(a, to + ".new")
                try: shutil.copymode(a, to + ".new")
                except OSError: pass
            os.sync()
            for _, to in put: os.replace(to + ".new", to)
            os.sync()   # the card has each group before the next
        print("now", version())
    clean(); os.rename(R, f"{U}/old"); clean(); forget()   # gone at once: half of it must not be taken for one
    return 0

def main(a):
    if a == ["--finish"]:
        try: return finish()
        except OSError as e: print("finish:", e, file=sys.stderr); return 1
    if len(a) == 2 and a[0] == "--check":
        try: check(a[1]); return 0
        except (OSError, ValueError, KeyError, TypeError) as e: print("check:", e, file=sys.stderr); return 1   # no network: another time
    if a: print(__doc__); return 2
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    threading.Thread(target=alive, daemon=True).start()
    try: get(); return 0
    except Stop as e: why = str(e)
    except Exception as e:
        import traceback; traceback.print_exc()
        why = "카드의 빈 공간이 모자랍니다." if getattr(e, "errno", 0) == 28 else f"GitHub가 지금 답하지 않습니다. 잠시 뒤에 다시 해 주세요. ({e.code})" if isinstance(e, urllib.error.HTTPError) else "GitHub에 연결하지 못했습니다. Wi-Fi와 기기의 날짜를 확인해 주세요." if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)) else f"업데이트하지 못했습니다. ({type(e).__name__})"
    clean(); say("T", "업데이트하지 못했습니다"); say("E", why + "\n\n지금 버전은 그대로 쓸 수 있습니다.")
    return 1

if __name__ == "__main__":
    c = main(sys.argv[1:])
    for f in sys.stdout, sys.stderr:
        try: f.flush()
        except OSError: pass
    os._exit(c)
