#!/usr/bin/env python3
"""Tests update.py and the updating part of menu.sh with made-up releases and a server of its own; no device, no network."""
import hashlib, http.server, io, json, os, shutil, subprocess, sys, tempfile, threading, time, zipfile
R = os.path.dirname(os.path.abspath(__file__)); W = tempfile.mkdtemp(); P = W + "/roms/ports"; B = P + "/srw-vita"
rel, files, slow = [], {}, [0]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        d = json.dumps(rel).encode() if s.path.startswith("/api") else files.get(s.path)
        if d is None: return s.send_error(404)
        s.send_response(200); s.send_header("Content-Length", str(len(d))); s.end_headers()
        try:
            for i in range(0, len(d), 20000): s.wfile.write(d[i:i + 20000]); time.sleep(slow[0])
        except OSError: pass
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); URL = f"http://127.0.0.1:{srv.server_port}"
threading.Thread(target=srv.serve_forever, daemon=True).start()
code = open(R + "/update.py").read()
for a, b in (("https://api.github.com/repos/ep-code-box/srw-rgds/releases?per_page=50", URL + "/api"), ("https://github.com/ep-code-box/srw-rgds/releases/download/", URL + "/dl/")):
    assert code.count(a) == 1; code = code.replace(a, b)
menu = open(R + "/menu.sh").read().replace("/tmp/srw-vita", W + "/tmp-srw-vita")
PICK = f"""#!/bin/sh
# answers from $W/keys, one word a screen: ask -> a or b, show, tell, and in the list a game or u
echo "$1 $3" >> {W}/seen
k=$(head -n 1 {W}/keys); sed 1d {W}/keys > {W}/k2; mv {W}/k2 {W}/keys
case $1 in
--ask) [ "$k" = a ]; exit ;;
--tell) exit 0 ;;
--show) if [ "$k" = stop ]; then head -n 4 > /dev/null; exit 3; fi; cat > {W}/shown; [ "$k" = late ] && exit 3; exit 0 ;;
*) sleep 1; [ -f "$3" ] && echo "offered $(cat "$3")" >> {W}/seen; [ "$k" = u ] && exit 3; echo G > "$2"; exit 0 ;;
esac
"""
def bundle(v, drop=(), more={}):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        f = {"SRW Vita.sh": "#!/bin/sh\n# " + v, "srw-vita/": "", "srw-vita/VERSION": v + "\n", "srw-vita/menu.sh": menu + "# " + v, "srw-vita/update.py": code + "# " + v, "srw-vita/play.sh": f"#!/bin/sh\necho played {v} $1 >> {W}/seen\n",
             "srw-vita/pick": PICK + "# " + v, "srw-vita/dcrt": os.urandom(300000), "srw-vita/setup.py": "import sys; sys.exit(3)", "srw-vita/lib32/new.so": v, "srw-vita/README.txt": v, "srw-vita/install/README.txt": v, **more}
        for n, d in f.items():
            if n not in drop: i = zipfile.ZipInfo(n); i.external_attr = 0o755 << 16; z.writestr(i, d)
    return b.getvalue()
def release(tag, data, sha=None, body="", **k):
    files[f"/dl/{tag}/srw-vita-rgds.zip"] = data
    rel.append({"tag_name": tag, "draft": False, "prerelease": False, "body": body, "assets": [{"name": "srw-vita-rgds.zip", "size": len(data), "state": "uploaded", "digest": "sha256:" + (sha or hashlib.sha256(data).hexdigest()), "browser_download_url": f"{URL}/dl/{tag}/srw-vita-rgds.zip"}], **k})
MINE = {"games/G/eboot.elf": "E", "games/G/save/s": "S", "options.conf": "fps=1", "last": "G", "install/mine.zip": "Z", "vitaunpack": "V"}
def fresh(v="0.2"):
    shutil.rmtree(W + "/roms", ignore_errors=True); os.makedirs(P); rel.clear(); files.clear(); slow[0] = 0
    zipfile.ZipFile(io.BytesIO(bundle(v))).extractall(P)
    for n, d in MINE.items(): os.makedirs(os.path.dirname(f"{B}/{n}"), exist_ok=True); open(f"{B}/{n}", "w").write(d)
    for d, _, fs in os.walk(P):
        for f in fs: os.chmod(f"{d}/{f}", 0o755)
    os.makedirs(W + "/bin", exist_ok=True); open(W + "/bin/banana-perf", "w").write("#!/bin/sh\n"); os.chmod(W + "/bin/banana-perf", 0o755)
env = dict(os.environ, PATH=W + "/bin:" + os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1"); env.pop("http_proxy", None)
SH = [x for x in ("/bin/dash", "/bin/sh") if os.path.exists(x)][0]
def go(*keys):
    open(W + "/keys", "w").write("\n".join(keys) + "\n"); open(W + "/seen", "w").close(); open(W + "/shown", "w").close()
    r = subprocess.run([SH, B + "/menu.sh"], env=env, capture_output=True, text=True, timeout=60); time.sleep(.3)
    return open(W + "/seen").read(), r.stdout + r.stderr
def up(*a): return subprocess.run([sys.executable, B + "/update.py", *a], env=env, capture_output=True, text=True)
rd = lambda p: open(f"{B}/{p}").read() if os.path.exists(f"{B}/{p}") else None
def kept(): return all(rd(n) == d for n, d in MINE.items())
def at(v): return rd("VERSION") == v + "\n" and rd("lib32/new.so") == v and rd("menu.sh").endswith("# " + v) and rd("update.py").endswith("# " + v) and open(P + "/SRW Vita.sh").read().endswith(v) and not [n for n in os.listdir(B + "/update") if n in ("ready", "new", "part", "ask", "version")]
bad = 0
def ok(what, c, *more):
    global bad; print("ok  " if c else "FAIL", what, *(() if c else more)); bad += not c
NOTES = "# 0.3\n\n## 설치\n\n- 아님\n\n## 바뀐 것\n\n- **확대**가 [빨라짐](http://x)\n- `저장`\n\n## 아직\n- 아님2\n"

fresh(); release("vita-0.2", bundle("0.2")); release("sdk-1", bundle("9")); s, e = go("g"); ok("새 버전 없음: 바로 게임", "offered" not in s and "--ask" not in s and "played 0.2 G" in s and not rd("update/ask"), s, e)
release("vita-0.3", bundle("0.3"), body=NOTES); s, e = go("g"); ok("고르는 중에 알게 됨", "offered 0.3" in s and "--ask" not in s and "played 0.2" in s, s, e)
t = rd("update/ask") or ""; ok("묻는 글", "지금 0.2 → 새 버전 0.3" in t and "· 확대가 빨라짐\n· 저장\n" in t and "아님" not in t, t)
s, e = go("b", "g"); ok("나중에", s.startswith("--ask") and "played 0.2" in s, s, e); s, e = go("g"); ok("같은 버전은 다시 안 물음, X로는 됨", "--ask" not in s and "offered 0.3" in s, s, e)
s, e = go("u", "a", "x", "g"); ok("X로 업데이트: 새 메뉴에서 이어짐", "played 0.3 G" in s and at("0.3") and kept(), s, e, rd("update.log"), os.listdir(B + "/update")); ok("install 폴더는 그대로", rd("install/README.txt") == "0.2")
release("vita-0.10", bundle("0.10")); go("g"); s, e = go("a", "x", "g"); ok("0.3 다음 0.10: 켤 때 물음", s.startswith("--ask") and "played 0.10" in s and at("0.10") and kept(), s, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); slow[0] = .15; s, e = go("a", "stop", "g"); ok("받다가 멈춤", "played 0.2" in s and rd("VERSION") == "0.2\n" and sorted(os.listdir(B + "/update")) == ["ask", "version"] and kept(), s, e, os.listdir(B + "/update"))
for what, data, kw, say in (("해시가 다름", bundle("0.3"), {"sha": "0" * 64}, "온전하지"), ("빠진 파일", bundle("0.3", drop=("srw-vita/dcrt",)), {}, "빠진 파일"), ("버전이 다름", bundle("0.4"), {}, "빠진 파일"), ("zip이 아님", b"x" * 5000, {}, "업데이트하지 못했습니다. (BadZipFile)")):
    fresh(); release("vita-0.3", data, **kw); go("g"); s, e = go("a", "x", "g"); w = open(W + "/shown").read(); ok(what, say in w and "\nE " in w and "played 0.2" in s and rd("VERSION") == "0.2\n" and not os.path.exists(B + "/update/part") and kept(), s, w, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); d = files.pop("/dl/vita-0.3/srw-vita-rgds.zip"); s, e = go("a", "x", "g"); ok("받을 수 없음", "(404)" in open(W + "/shown").read() and "played 0.2" in s, s, e)
fresh(); EVIL = {"srw-vita/games/G/save/s": "X", "srw-vita/GAMES/G/save/s": "X", "srw-vita/options.conf": "X", "srw-vita/../../evil": "X", "/evil": "X", "other/evil": "X", "srw-vita/a\\b": "X", "srw-vita/last": "X"}
release("vita-0.3", bundle("0.3", more=EVIL)); go("g"); s, e = go("a", "x", "g"); ok("릴리스에 있어도 게임·설정·바깥은 안 건드림", at("0.3") and kept() and not [f for d, _, fs in os.walk(W) for f in fs if "evil" in f or "\\" in f], s, e)
for k in (dict(draft=True), dict(prerelease=True)): fresh(); release("vita-0.3", bundle("0.3"), **k); s, e = go("g"); ok(f"{list(k)[0]}는 안 씀", "offered" not in s, s)
fresh(); release("vita-0.3", bundle("0.3")); rel[0]["assets"][0]["digest"] = None; s, e = go("g"); ok("해시가 없으면 안 씀", "offered" not in s, s)
fresh(); release("vita-0.3", bundle("0.3")); rel[0]["assets"][0]["browser_download_url"] = "http://example.com/x.zip"; s, e = go("g"); ok("다른 주소면 안 씀", "offered" not in s, s)
fresh(); release("vita-0.3", bundle("0.3")); os.makedirs(B + "/update"); open(B + "/update/off", "w").close(); s, e = go("g"); ok("끄면 확인하지 않음", "offered" not in s and not rd("update/ask"), s)
fresh(); release("vita-0.3", bundle("0.3")); os.remove(B + "/VERSION"); s, e = go("g"); ok("VERSION이 없으면 확인하지 않음", "offered" not in s and "played" in s, s, e)
fresh("0.3"); rel.append({"message": "rate limit"}); s, e = go("g"); ok("이상한 대답", "played 0.3" in s, s, e)
# Cut off after any number of files: the next start finishes it
n = 0
while True:
    fresh(); release("vita-0.3", bundle("0.3")); up(); assert os.path.isdir(B + "/update/ready"); assert rd("VERSION") == "0.2\n"
    c = rd("update.py"); cut = f"import os as _o\n_r=_o.replace; _c=[{n}]\ndef _x(a,b):\n    if not _c[0]: _o._exit(9)\n    _c[0]-=1; _r(a,b)\n_o.replace=_x\n"; open(W + "/cut.py", "w").write(cut + c.replace("os.path.abspath(__file__)", repr(B + "/update.py")))
    r = subprocess.run([sys.executable, W + "/cut.py", "--finish"], env=env, capture_output=True, text=True)
    s, e = go("g"); good = "played 0.3 G" in s and at("0.3") and kept()
    if not good: ok(f"{n}개 옮기고 꺼짐", False, s, e, r.stderr, os.listdir(B + "/update"))
    if r.returncode != 9: break
    n += 1
ok(f"옮기다 꺼져도 다음에 마저 함({n}가지)", n >= 10 and not bad, n)
fresh(); release("vita-0.3", bundle("0.3")); up(); zipfile.ZipFile(io.BytesIO(bundle("0.4"))).extractall(P); s, e = go("g"); ok("손으로 푼 더 새 버전을 되돌리지 않음", "played 0.4" in s and at("0.4"), s, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); zipfile.ZipFile(io.BytesIO(bundle("0.3"))).extractall(P); s, e = go("g"); ok("손으로 이미 바꿨으면 안 물음", "--ask" not in s and "offered" not in s and "played 0.3" in s, s, e)
# What the review of 2027-01-01 found
fresh(); release("vita-0.3", bundle("0.3")); go("g"); zipfile.ZipFile(io.BytesIO(bundle("0.4"))).extractall(P); s, e = go("g"); ok("더 새 버전을 손으로 풀었으면 옛 답은 안 씀", "--ask" not in s and "offered" not in s and "played 0.4" in s, s, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); go("b", "g"); rel.clear(); s, e = go("u", "g"); ok("내려간 릴리스는 더 안 권함", "offered" not in s.split("played")[0].split("\n", 2)[2], s, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); open(B + "/update/ask", "wb").write(b"\xff\xfe\x80"); s, e = go("g"); ok("깨진 글은 다시 씀", "--ask" not in s and "0.3" in (rd("update/ask") or ""), s, e)
fresh(); shutil.rmtree(B + "/games"); release("vita-0.3", bundle("0.3")); go("t"); go("b", "t"); s, e = go("b", "t"); ok("게임이 없으면 나중에를 골랐어도 물음", "--ask" in s, s, e)
fresh(); release("vita-0.3", bundle("0.3")); go("g"); s, e = go("a", "late", "g"); ok("다 받은 순간에 멈춰도 안 바뀜", "played 0.2" in s and rd("VERSION") == "0.2\n" and not os.path.exists(B + "/update/ready"), s, e)
worst = []
for k in range(14):   # stopped while it is written to the card, with a slow card
    fresh(); release("vita-0.3", bundle("0.3", more={f"srw-vita/lib32/{i}": "0.3" for i in range(60)}))
    slowly = f"import os,runpy,sys,time\ns=os.sync; u=os.unlink\ndef y(): time.sleep({.3 + k * .04}); s()\ndef v(*a,**b): time.sleep(.003); return u(*a,**b)\nos.sync=y; os.unlink=v; sys.argv=['x']; runpy.run_path({B + '/update.py'!r}, run_name='__main__')"
    p = subprocess.Popen([sys.executable, "-c", slowly], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    for l in p.stdout:
        if "카드에" in l: break
    p.stdout.close(); p.wait(); R_ = B + "/update/ready"
    if os.path.isdir(R_) and sum(len(f) for _, _, f in os.walk(R_)) < 70: worst.append((k, sum(len(f) for _, _, f in os.walk(R_))))
ok("쓰는 중에 멈춰도 반쪽이 없음(14번)", not worst, worst)
fresh(); release("vita-0.3", bundle("0.3")); up(); os.chmod(B + "/menu.log", 0o444) if os.path.exists(B + "/menu.log") else open(B + "/menu.log", "w").close(); os.chmod(B + "/menu.log", 0o444); open(B + "/update.log", "w").close(); os.chmod(B + "/update.log", 0o444); s, e = go("t", "g"); ok("카드에 쓸 수 없으면 말함", "--tell" in s, s, e); s, e = go("t", "g"); ok("그 다음에도", "--tell" in s, s, e)
srv.shutdown(); srv.server_close(); fresh(); t = time.time(); s, e = go("g"); ok("인터넷이 없어도 바로 됨", "played 0.2" in s and time.time() - t < 5, s, e)
shutil.rmtree(W); print("실패", bad); sys.exit(bad > 0)
