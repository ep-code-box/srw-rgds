#!/usr/bin/env python3
"""Tests entry.sh, launch.sh and update.py with made-up releases, a server of its own and stand-ins for the engine and the
screen; no device, no network. SRW_KEEP=1 leaves the folder."""
import hashlib, http.server, io, json, os, shutil, subprocess, sys, tempfile, threading, time, zipfile
R = os.path.dirname(os.path.abspath(__file__)); W = tempfile.mkdtemp(); P = W + "/roms/ports"; B = P + "/srwz-kr"; E = B + "/engine"
rel, files, down = [], {}, [0]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        if down[0]: return s.send_error(down[0])
        d = json.dumps(rel).encode() if s.path.startswith("/api") else files.get(s.path)
        if d is None: return s.send_error(404)
        s.send_response(200); s.send_header("Content-Length", str(len(d))); s.end_headers()
        try: s.wfile.write(d)
        except OSError: pass
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); URL = f"http://127.0.0.1:{srv.server_port}"
threading.Thread(target=srv.serve_forever, daemon=True).start()
def source(n, *pairs):
    t = open(f"{R}/{n}").read()
    for a, b in pairs: assert a in t, (n, a); t = t.replace(a, b)
    return t
code = source("update.py", ("https://api.github.com/repos/ep-code-box/srw-rgds/releases?per_page=50", URL + "/api"), ("https://github.com/ep-code-box/srw-rgds/releases/download/", URL + "/dl/"), ("/tmp/srw", W + "/t"))
launch = source("launch.sh", ("/tmp/srw", W + "/t"), ("/usr/lib/banana", W + "/none"), ("python3 ", sys.executable + " "))
# The engine: --menu takes the next word of $W/menu (a game, leave, update, or an exit code), a game that of $W/game.
ENGINE = f"""#!/bin/bash
say() {{ echo "$*" >> {W}/seen; }}
next() {{ k=$(head -n 1 {W}/$1); sed 1d {W}/$1 > {W}/k2; mv {W}/k2 {W}/$1; }}
n=$(cat "$(dirname "$0")/version")
case $1 in
--check) say "check $n ${{2##*/}}"; [ ! -e {W}/nocheck ] || [ $n = 1 ] || exit 73; case ${{2##*/}} in bad*) exit 73 ;; esac; exit 0 ;;
--menu) next menu; say "menu $n $k"
  case $k in hang) exit 143 ;; [0-9]*) exit $k ;; esac
  case $k in quick-*) k=${{k#quick-}} ;; *) [ -z "$SRW_MENU_FILE" ] || touch "$SRW_MENU_FILE" ;; esac
  case $k in leave|"") exit 10 ;; update) exit 4 ;; esac
  printf '%s\\n/x.iso\\n1234\\n' $k > "$3"; exit 0 ;;
esac
next game; say "game $n ${{SRW_GAME##*/}} ${{PS2X_MC_ROOT#{B}/}} $k"
case $k in good) [ -z "$SRW_GOOD_FILE" ] || touch "$SRW_GOOD_FILE"; exit 143 ;; save) echo more >> "$PS2X_MC_ROOT/save"; exit 143 ;; esac
exit ${{k:-0}}
"""
PICK = f"""#!/bin/bash
k=$(head -n 1 {W}/keys); sed 1d {W}/keys > {W}/k2; mv {W}/k2 {W}/keys
echo "$1 $3 $k" >> {W}/seen
case $1 in --ask) cat "$2" >> {W}/shown; [ "$k" = a ] ;; --tell) cat "$2" >> {W}/shown ;; --show) if [ "$k" = stop ]; then head -n 4 > /dev/null; exit 3; fi; cat >> {W}/shown ;; esac
"""
def parts(v, abi=1): return {"srw-engine": ENGINE, "pick": PICK, "libarmvu.so": "J" * 200000, "launch.sh": launch, "update.py": code, "abi": f"{abi}\n", "version": f"{v}\n", "settings/srw-ogs.conf": "PS2X_A=set\nPS2X_B=set\n", "programs/srw-ogs.txt": "list", "licenses/GPL-3.txt": "L", "README.txt": "R"}
def bundle(v, drop=(), more={}, abi=1):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in {**parts(v, abi), **more}.items():
            if n not in drop: z.writestr(n, d)
    return b.getvalue()
def release(tag, data=b"", abi=1, sha=None, name=None, size=None, **k):
    name = name or f"srw-ps2-rgds-abi{abi}.zip"; files[f"/dl/{tag}/{name}"] = data
    rel.append({"tag_name": tag, "draft": False, "prerelease": False, "body": "## 바뀐 것\n- **빨라짐**\n## 그 밖\n- 없음", "assets": [{"name": name, "size": size or len(data), "state": "uploaded", "digest": "sha256:" + (sha or hashlib.sha256(data).hexdigest()), "browser_download_url": f"{URL}/dl/{tag}/{name}"}], **k})
def put(v, marks=("complete",), abi=1, more={}):
    for n, d in {**parts(v, abi), **more}.items():
        os.makedirs(os.path.dirname(f"{E}/{v}/{n}"), exist_ok=True); open(f"{E}/{v}/{n}", "w").write(d); os.chmod(f"{E}/{v}/{n}", 0o755)
    for m in marks: open(f"{E}/{v}/{m}", "w").close()
MINE = {"games/srw-ogs.so": "G", "games/srwz-display.so": "Z", "games/abi": "1\n", "games.txt": "x", "art/a.png": "P", "options.conf": "fps=1", "disc/mc0/save": "z", "saves/srw-ogs/mc0/save": "o"}
GOOD = ("complete", "menu", "good.srw-ogs", "good.srwz-display")
def fresh():
    shutil.rmtree(W + "/roms", ignore_errors=True); rel.clear(); files.clear(); down[0] = 0
    if os.path.exists(W + "/nocheck"): os.remove(W + "/nocheck")
    for n, d in MINE.items(): os.makedirs(os.path.dirname(f"{B}/{n}"), exist_ok=True); open(f"{B}/{n}", "w").write(d)
    shutil.copy(R + "/entry.sh", P + "/SRW PS2.sh"); os.makedirs(E); put(1, GOOD)
os.makedirs(W + "/bin")
if not shutil.which("flock"): open(W + "/bin/flock", "w").write("#!/bin/sh\n"); os.chmod(W + "/bin/flock", 0o755)
if not shutil.which("md5sum"): open(W + "/bin/md5sum", "w").write('#!/bin/sh\nmd5 -r "$@"\n'); os.chmod(W + "/bin/md5sum", 0o755)
env = {k: v for k, v in os.environ.items() if not k.startswith(("PS2X_", "SRW")) and "proxy" not in k.lower()}
env.update(PATH=W + "/bin:" + env["PATH"], SRW_LOCK=W + "/lock", PYTHONDONTWRITEBYTECODE="1", SRW_ROMS=W)
def go(menu, game="", keys=""):
    for n, v in ("menu", menu), ("game", game), ("keys", keys): open(f"{W}/{n}", "w").write("\n".join(v.split()) + "\n")
    for n in "seen", "shown": open(f"{W}/{n}", "w").close()
    r = subprocess.run(["bash", P + "/SRW PS2.sh"], env=env, capture_output=True, text=True, timeout=60)
    return r.returncode, open(W + "/seen").read().split("\n")[:-1], open(W + "/shown").read()
has = lambda n: os.path.exists(f"{B}/{n}")
def kept(): return all(open(f"{B}/{n}").read() == d for n, d in MINE.items())
bad = 0
def test(name, ok, *why):
    global bad; print("ok  " if ok else "FAIL", name, *(() if ok else why)); bad += not ok
def up(name, text, **k):
    """One press of X that must end with `text` and leave everything as it was."""
    c, s, t = go("update leave", keys="a go a go"); test(name, text in t and c == 0 and sorted(os.listdir(E)) == ["1"] and s[-1] == "menu 1 leave" and kept(), c, s, t[-300:])

fresh(); c, s, t = go("srw-ogs", "good"); test("plays a game", c == 0 and s == ["menu 1 srw-ogs", "game 1 srw-ogs.so saves/srw-ogs/mc0 good"], c, s)
c, s, t = go("srwz-display", "good"); test("Z keeps its saves in disc/mc0", s[1] == "game 1 srwz-display.so disc/mc0 good", s)
test("the saves were copied", len([f for f in os.listdir(B + "/save-backups/srw-ogs") if f.endswith(".tar.gz")]) == 1)
go("srw-ogs", "good"); test("and not again unchanged", len([f for f in os.listdir(B + "/save-backups/srw-ogs") if f.endswith(".tar.gz")]) == 1)
open(B + "/games/srw-ogs.conf", "w").write("PS2X_B=game\n"); go("srw-ogs", "good"); l = open(B + "/logs/srw-ogs.log").read(); test("settings: the game file's before the set's", "PS2X_A=set" in l and "PS2X_B=game" in l and "PS2X_B=set" not in l)
fresh(); release("vita-9"); release("ps2-1", bundle(1)); release("ps2-3", bundle(3), draft=True); release("ps2-4", bundle(4), prerelease=True); up("nothing newer", "이미 가장 새 버전")
fresh(); down[0] = 403; up("GitHub refuses", "(403)")
fresh(); release("ps2-2", bundle(2), sha="0" * 64); up("another hash", "온전하지 않습니다")
fresh(); release("ps2-2", bundle(2), size=99); up("another size", "온전하지 않습니다")
fresh(); release("ps2-2", bundle(2, drop=("pick",))); up("a file missing", "올바르지 않습니다")
for n in "../x", "/x", "games/a.so", "settings/../../x", "settings/a/b", "complete", "off", "good.srw-ogs": fresh(); release("ps2-2", bundle(2, more={n: "x"})); up("a file with no business there: " + n, "올바르지 않습니다")
fresh(); release("ps2-2", bundle(3)); up("another version inside", "올바르지 않습니다")
fresh(); release("ps2-2", bundle(2, abi=2), abi=2); up("needs new game files", "게임 파일도 새로")
fresh(); release("ps2-2", bundle(2)); open(W + "/nocheck", "w").close(); up("does not open a game file", "열지 못합니다")
fresh(); release("ps2-2", bundle(2)); c, s, t = go("update leave", keys="a go a stop"); test("stopped while getting it", s[-1] == "menu 1 leave" and not has("engine/2"), s)
fresh(); release("ps2-2", bundle(2)); release("ps2-3", bundle(3, abi=2), abi=2); c, s, t = go("update srw-ogs", "good", "a go a go")
test("updates to the newest that fits, and plays", s[-2:] == ["menu 2 srw-ogs", "game 2 srw-ogs.so saves/srw-ogs/mc0 good"] and "check 2 srw-ogs.so" in s and "check 2 srwz-display.so" in s and "· 빨라짐" in t and "없음" not in t and kept(), c, s, t[-400:])
test("the saves were set aside first", has("save-backups/srw-ogs/before-2.tar.gz") and not has("save-backups/srw-ogs/before-1.tar.gz"))
test("nothing left over", not has("engine/part") and not has("engine/new"))
c, s, t = go("update leave", keys="b a"); test("back to the one before, without network", s[-1] == "menu 1 leave" and has("engine/2/off"), s)
c, s, t = go("update leave", keys="b a"); test("and forward again", s[-1] == "menu 2 leave" and not has("engine/2/off"), s)
for k in "1", "2", "70", "127", "134", "139": fresh(); put(2); c, s, t = go(k + " leave"); test(f"a menu that ends with {k}: goes back", s == ["menu 2 " + k, "menu 1 leave"] and has("engine/2/off"), c, s)
for n, x in ("syntax error", "if then\n"), ("no such command", "set -eu\nnosuch\n"), ("empty", ""):
    fresh(); put(2, more={"launch.sh": x}); c, s, t = go("leave"); test(f"launch.sh: {n}", s == ["menu 1 leave"] and has("engine/2/off") == (n != "empty"), c, s)
fresh(); put(2); a = [go("hang")[1] for _ in range(2)]; c, s, t = go("leave"); test("a menu that stays black: the third start goes back", a == [["menu 2 hang"]] * 2 and s == ["menu 1 leave"], a, s)
fresh(); put(2); c, s, t = go("139 139"); test("both menus break: nothing is put aside", s == ["menu 2 139", "menu 1 139"] and not has("engine/2/off") and not has("engine/1/off"), c, s)
for k in "1", "70", "71", "134", "139": fresh(); put(2); c, s, t = go("srw-ogs leave", k); test(f"a game that ends with {k}: goes back", s[-1] == "menu 1 leave" and has("engine/2/off"), c, s)
for k in "0", "143", "137", "72", "73": fresh(); put(2); c, s, t = go("srw-ogs leave", k); test(f"a game that ends with {k}: stays", len(s) == 2 and not has("engine/2/off") and c == (int(k) if k in "72 73" else 0), c, s)
fresh(); put(2); os.remove(E + "/1/good.srw-ogs"); c, s, t = go("srw-ogs leave", "139"); test("a game that never ran before: stays", len(s) == 2 and not has("engine/2/off"), s)
fresh(); put(2, GOOD); c, s, t = go("srw-ogs leave", "139"); test("a crash in a game that ran: stays", len(s) == 2 and not has("engine/2/off"), s)
fresh(); c, s, t = go("70"); test("one set alone is never put aside", not has("engine/1/off"), s); open(E + "/1/off", "w").close(); c, s, t = go("leave"); test("all sets off: the newest anyway", s == ["menu 1 leave"], s)
fresh(); put(2, ("complete",), abi=2); c, s, t = go("leave"); test("a set for other game files is not started", s == ["menu 1 leave"], s)
fresh(); put(2, ()); c, s, t = go("leave"); test("a set that is not complete is not started", s == ["menu 1 leave"], s)
fresh(); put(2); shutil.rmtree(B + "/save-backups", ignore_errors=True); open(B + "/save-backups", "w").close(); c, s, t = go("srw-ogs leave", "good", "a"); test("no copy of the saves: does not start", s[-1] == "menu 2 leave" and "백업하지 못했습니다" in t, s, t)
fresh(); put(2); a = [go(k, "good")[1][0] for k in ("quick-srw-ogs", "quick-leave", "quick-srw-ogs", "quick-leave")]; test("a player who answers at once: stays", all(x.startswith("menu 2") for x in a) and not has("engine/2/off"), a)
fresh(); put(2, more={"launch.sh": launch.replace('echo "chosen:', 'nosuch; echo "chosen:')}); c, s, t = go("srw-ogs leave"); test("breaks between the menu and the game: goes back", s == ["menu 2 srw-ogs", "menu 1 leave"] and has("engine/2/off"), c, s)
fresh(); put(2); c, s, t = go("srw-ogs srw-ogs", "139 139"); test("the game breaks with both: the newer one is used again", c == 139 and len(s) == 4 and not has("engine/2/off"), c, s)
fresh(); put(2); c, s, t = go("srw-ogs srwz-display", "139 139"); test("another game breaks with the older one: the newer stays off", has("engine/2/off"), c, s)
fresh(); open(B + "/my-srw-ogs.conf", "w").write("PS2X_SMOOTH =1\nPS2X_A=mine\r\nPS2X_C=last"); c, s, t = go("srw-ogs", "good"); l = open(B + "/logs/srw-ogs.log").read(); test("a line that is no setting does not stop the game", s[-1].endswith("good") and "not a setting: PS2X_SMOOTH" in l and "PS2X_A=mine\n" in l and "PS2X_C=last" in l, s, l)
fresh(); release("ps2-2", bundle(2)); c, s, t = go("update leave", keys="a go b"); test("a new version can be declined", s[-1] == "menu 1 leave" and not has("engine/2") and "· 빨라짐" in t, s)
fresh(); release("ps2-2", bundle(2)); c, s, t = go("update leave", keys="a stop a go"); test("stopped while it asks: nothing is offered", s[-1] == "menu 1 leave" and not has("engine/2"), s)
fresh(); release("ps2-2", bundle(2)); open(B + "/games/._srw-ogs.so", "w").close(); open(B + "/games/bad.so", "w").close(); c, s, t = go("update leave", keys="a go a go"); test("a game file that neither opens does not block", s[-1] == "menu 2 leave" and not any("._" in x for x in s), s, t[-300:])
fresh(); put(2); open(E + "/2/off", "w").close(); release("ps2-2", bundle(2)); c, s, t = go("update leave", keys="a go"); test("the newest is on the card but off: says so", "이미 카드에 있습니다" in t, t[-300:])
fresh(); [put(n, GOOD) for n in (2, 3, 4)]; release("ps2-5", bundle(5)); open(E + "/4/update.py", "w").write(code.replace('shutil.rmtree(f"{ALL}/{d}")', 'os.remove(f"{ALL}/{d}/launch.sh"); os._exit(9)')); go("update leave", keys="a go a go"); c, s, t = go("leave"); left = [n for n in (1, 2, 3, 4) if has(f"engine/{n}/complete")]; test("cut off while an old set goes: it does not count", s == ["menu 4 leave"] and all(has(f"engine/{n}/launch.sh") for n in left) and len(left) == 3, s, left)
fresh(); put(2); a = [go("72")[0] for _ in range(4)]; test("no screen with either: nothing is put aside", a == [72] * 4 and not has("engine/2/off"), a)
fresh(); open(B + "/my-srw-ogs.conf", "w").write("PS2X_SLOW_CLOCK=1\n"); c, s, t = go("srw-ogs", "good"); l = open(B + "/logs/srw-ogs.log").read(); test("the player's own line wins over a default", "setting PS2X_SLOW_CLOCK=1" in l, l)
fresh(); b_ = B + "/save-backups/srw-ogs"; os.makedirs(b_); [open(f"{b_}/2099010{i}-000000.tar.gz", "w").close() for i in range(1, 6)]; go("srw-ogs", "good"); f = [x for x in os.listdir(b_) if x.endswith(".tar.gz") and not x.startswith(("2099", "before"))]; test("a clock that went back: the new copy of the saves stays", len(f) == 1 and len(os.listdir(b_)) == 6, os.listdir(b_))
for n in 8, 9, 10, 30:
    fresh(); r, w_ = os.pipe(); os.dup2(w_, n, inheritable=True) if w_ != n else os.set_inheritable(n, True); open(E + "/1/launch.sh", "w").write(f"echo lease >&{n}; exit 10\n")
    subprocess.run(["bash", P + "/SRW PS2.sh"], env=env, pass_fds=(n,), timeout=60); [os.close(x) for x in {n, w_}]; test(f"the screen handed over as number {n} arrives", os.read(r, 99) == b"lease\n"); os.close(r)
# The power goes out at every step of an update: whatever is there, a whole set starts.
import re
g, lk = code.index("def get()"), code.index("    with lock:   # from here")
steps = [m.start() for m in re.finditer(r"(?<=\n)    (say\(|clean\(\)|with |for i in files:|os\.)", code) if g < m.start() < code.index("def switch()")]
steps = sorted(steps + [m.start() for m in re.finditer(r"(?<=\n)        (?=os\.|open|clean)", code) if lk < m.start() < code.index("def switch()")])
for k, at in enumerate(steps):
    fresh(); release("ps2-2", bundle(2)); open(E + "/1/update.py", "w").write(code[:at] + (" " * (8 if code[at + 4] == " " else 4)) + "os._exit(9)\n" + code[at:]); go("update leave", keys="a go a go")
    c, s, t = go("srw-ogs", "good"); w = s[0].split()[1]; test(f"cut off at step {k + 1} of {len(steps)}: starts set {w}", s[-1].endswith("good") and kept() and (w == "1" or sorted(parts(2)) == sorted(os.path.relpath(os.path.join(d, f), E + "/2") for d, _, fs in os.walk(E + "/2") for f in fs if f not in ("complete", "menu", "good.srw-ogs", "try.1"))), s)
print("FAILED:" if bad else "all good", bad or ""); os.environ.get("SRW_KEEP") and print(W) or shutil.rmtree(W)
sys.exit(bool(bad))
