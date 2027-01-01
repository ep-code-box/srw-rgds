#!/usr/bin/env python3
"""Puts a Vita game, and a translation for it, on the RG DS's card. The Ports shelf has one entry for all of them, "SRW Vita",
which asks which one to play (port/pick.c); its picture there is made of the games' own logos, a translation's first.

  tools/vita/install.py --pkg <game.pkg> [--licence <work.bin>] [--update <update.pkg>] [--patch <folder or zip>] [--name "menu name"] [--dest root@address:/data/roms/ports]
  tools/vita/install.py PCSG00495 [--patch ...]        (a game installed in Vita3K)

--pkg takes the game's package, or a folder with it, and the licence that belongs to it: work.bin, a .rif, or a text file
with its zRIF. Without --licence the one for that package is looked for beside it. Nothing else is needed; unpacking takes
as much free space as the game for as long as it runs. (tools/vita/unpack/build.sh builds the unpacker the first time.)
With only an ID the game is taken from Vita3K: install the package there, turn on Settings > Debug > ELF Dumping and start
the game once. --update takes the game's official update package and lays it over the game; it opens with the game's licence.
--patch takes a translation as it is handed out, a folder or a zip of either kind:
  files laid out like the game's folder (what goes in ux0:rePatch/<ID>), or
  a patcher with patch_config.json and .xdelta files, which is applied here to the game's files (needs xdelta3).
Running again with only another --patch replaces the translation and leaves the game and the saves alone.
--unpack <folder> only writes the translation's files there, laid out like the game (for ux0:rePatch/<ID>, or run.sh --patch).
"""
import argparse, concurrent.futures, hashlib, io, json, os, re, shutil, signal, struct, subprocess, sys, tarfile, tempfile, time, unicodedata, zipfile

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V = os.path.expanduser("~/Library/Application Support/Vita3K/Vita3K")
BUILT = ["dcrt/dcrt", "dcrt/libsdlmini.so", "dcgl-server", "libdcglshim.so", "pick"]
ENTRY = "SRW Vita"   # on the Ports shelf
LOGO = "sce_sys/livearea/contents/icon1.png"   # the game's name as a picture
UNUSED = re.compile(r"(^|/)sce_sys/(package|manual|livearea|clearsign|keystone|icon0\.png|pic0\.png)(/|$)", re.I)   # of a translation
TOOLS = re.compile(r"\.(exe|dll|bat|cmd)$", re.I)   # unless the game has a file of that name
LIMIT = 4 << 30
SKIP = re.compile(r"(^|/)(\.DS_Store|sce_module|sce_pfs|sce_sys/(package|manual|livearea|clearsign|keystone))(/|$)")   # eboot.bin stays: a translation put in later is made from it (port/setup.py)

class Problem(SystemExit):
    """What is wrong, in words for this Mac's terminal; port/setup.py says it in Korean by its key."""
    def __init__(self, key, words, **about): super().__init__(words); self.key, self.about = key, about

def sfo(b):
    keys, data, n = struct.unpack_from("<3I", b, 8)
    out = {}
    for i in range(n):
        k, _, size, _, d = struct.unpack_from("<HHIII", b, 20 + 16 * i)
        out[b[keys + k:b.index(0, keys + k)].decode()] = b[data + d:data + d + size]
    return out

def patch_files(src, game, gid):
    """(name inside the game's folder, bytes) of a translation; finds where the game's layout starts."""
    slash = lambda n: n.replace("\\", "/")
    if os.path.isdir(src):   # links are not followed: they may point outside the folder
        names = {os.path.relpath(os.path.join(d, f), src): os.path.join(d, f) for d, _, fs in os.walk(src) for f in fs
                 if not os.path.islink(os.path.join(d, f)) and os.path.isfile(os.path.join(d, f))}
        read = lambda n: open(names[n], "rb").read()
    else:
        z = zipfile.ZipFile(src)
        def name(i):   # a name not marked as UTF-8 was read as cp437; Korean Windows writes cp949
            if i.flag_bits & 0x800: return i.filename
            for code in ("utf-8", "cp949"):
                try: return i.filename.encode("cp437").decode(code)
                except UnicodeError: pass
            return i.filename
        names = {name(i): i for i in z.infolist() if not slash(i.filename).endswith("/")}
        for i in names.values():
            if i.file_size > LIMIT: raise Problem("patch-damaged", f"{src}: {i.filename} is larger than any file of a Vita game")
        read = lambda n: z.read(names[n])
    have = {os.path.relpath(os.path.join(d, f), game).lower(): os.path.relpath(os.path.join(d, f), game) for d, _, fs in os.walk(game) for f in fs}
    made, patcher = set(), False
    for c in [n for n in names if slash(n).rsplit("/", 1)[-1] == "patch_config.json"][:1]:   # a patcher: its deltas are applied here
        cfg, at = json.loads(read(c).decode("utf-8-sig")), slash(c).rpartition("/")[0]
        if cfg.get("game_id") not in (None, gid): raise Problem("patch-game", f"{src}: made for {cfg['game_id']}, not {gid}")
        tool = next((p for p in (f"{os.path.dirname(os.path.abspath(__file__))}/xdec",) if os.path.isfile(p)), None) or shutil.which("xdelta3") or next((p for p in ("/opt/homebrew/bin/xdelta3", "/usr/local/bin/xdelta3") if os.path.isfile(p)), None)
        if not tool: sys.exit("this translation is a set of xdelta files: brew install xdelta")
        by = {slash(n): n for n in names}
        extra = [p for p in cfg["patches"] if p.get("type") == "dlc"]   # for add-ons, which are not installed here
        if extra: print(f"{len(extra)} of the translation's {len(cfg['patches'])} files are for add-ons and are left out")
        with tempfile.TemporaryDirectory() as tmp:
            for p in cfg["patches"]:
                if p in extra: continue
                real = have.get(slash(p["game_path"]).lower())
                if not real: raise Problem("patch-files", f"{src}: the game has no {p['game_path']}", file=p["game_path"])
                if hashlib.md5(open(f"{game}/{real}", "rb").read()).hexdigest() != p["md5_original"].lower():
                    raise Problem("patch-version", f"{real} is not the file this translation was made for ({cfg.get('description', 'another version of the game')}); it may need the game's update: --update <update.pkg>", file=real)
                delta = by.get((at + "/" if at else "") + slash(p["patch_file"]))
                if not delta: raise Problem("patch-damaged", f"{src}: {p['patch_file']} is missing")
                open(f"{tmp}/delta", "wb").write(read(delta))
                most = int(p.get("size_patched") or 4 * os.path.getsize(f"{game}/{real}") + (64 << 20))   # a small delta can ask for any amount of output
                with subprocess.Popen([tool, "-d", "-c", "-s", f"{game}/{real}", f"{tmp}/delta"], stdout=subprocess.PIPE) as x:
                    out = x.stdout.read(min(most, LIMIT) + 1)
                    if len(out) > min(most, LIMIT): x.kill()
                want = p.get("sha256_patched"), p.get("md5_patched")
                if (want[0] and hashlib.sha256(out).hexdigest() != want[0].lower()) or (want[1] and hashlib.md5(out).hexdigest() != want[1].lower()) or not any(want):
                    raise Problem("patch-result", f"{real}: the patched file is not what the translation says it should be", file=real)
                made.add(real.lower())
                yield real, out
        own = {c} | {by.get((at + "/" if at else "") + slash(p["patch_file"])) for p in cfg["patches"]}
        names, patcher = {n: v for n, v in names.items() if n not in own}, True   # what else is there may be files for the game
    others = {n for n in names if any(re.fullmatch(r"PCS[A-Z]\d{5}", x) and x != gid for x in slash(n).split("/")[:-1])}   # of other games, in one translation for several
    if others and len(others) == len(names) and not made: raise Problem("patch-game", f"{src}: nothing in it is for {gid}")
    names = {n: v for n, v in names.items() if n not in others}
    best = {}
    for n in names:   # the prefix under which most names are files of the game
        parts = n.replace("\\", "/").split("/")
        for i in range(len(parts)):
            if "/".join(parts[i:]).lower() in have:
                best["/".join(parts[:i])] = best.get("/".join(parts[:i]), 0) + 1
                break
    if not best:
        if made: return
        raise Problem("patch-files", f"{src}: no file in it has the name of one of the game's files", file="")
    top = max(best, key=best.get)
    about = next((n for n in names if slash(n).lower() == f"{top}/sce_sys/param.sfo".lstrip("/").lower()), None)
    if about:
        its = sfo(read(about)).get("TITLE_ID", b"").split(b"\0")[0].decode("ascii", "replace")
        if its and its != gid: raise Problem("patch-game", f"{src}: made for {its}, not {gid}")
    for n in sorted(names):
        m = slash(n)
        m = m[len(top) + 1:] if top and m.startswith(top + "/") else m if not top else None
        if not m or ".." in m.split("/") or os.path.basename(m).startswith(".") or m.lower() in made: continue
        if UNUSED.search(m) or (m.lower() not in have and (patcher or TOOLS.search(m))): continue   # a patcher brings its own papers and tools: only the game's files count there
        yield have.get(m.lower(), m), read(n)

def picture(src, game):
    """The game's logo: the translation's, if it has one."""
    if src and os.path.isdir(src):
        for d, _, fs in os.walk(src):
            for f in fs:
                if os.path.join(d, f).replace("\\", "/").lower().endswith(LOGO): return open(os.path.join(d, f), "rb").read()
    elif src:
        with zipfile.ZipFile(src) as z:
            for i in z.infolist():
                if i.filename.replace("\\", "/").lower().endswith(LOGO) and i.file_size < 8 << 20: return z.read(i)
    return open(f"{game}/{LOGO}", "rb").read() if os.path.isfile(f"{game}/{LOGO}") else None

def content_id(b, at):
    return b[at:at + 0x30].split(b"\0")[0].decode("ascii", "replace")

def open_package(path, licence, to, kind="gd", places=()):
    """Unpacks the package into to/<kind>: app, eboot.elf, libc.elf. Returns the game's ID and the licence used. kind: gd the game, gp an update. places: more folders to look for the licence in."""
    if os.path.isdir(path):
        found = [f"{path}/{f}" for f in sorted(os.listdir(path)) if f.lower().endswith(".pkg") and not f.startswith("._")]
        if len(found) != 1: sys.exit(f"{path} holds {len(found)} .pkg files; name the one to install")
        path = found[0]
    try:
        with open(path, "rb") as f: head = f.read(0x60)
    except OSError as e: sys.exit(str(e))
    if head[:4] != b"\x7fPKG": sys.exit(f"{path} is no package")
    cid = content_id(head, 0x30)
    if not re.fullmatch(r"[A-Z]{2}\d{4}-[A-Z]{4}\d{5}_\d\d-\w{16}", cid): sys.exit(f"{path}: not a Vita game's package")
    if not licence:
        for d in (os.path.dirname(os.path.abspath(path)), *places):
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
                if not licence and f.lower().endswith((".bin", ".rif")) and os.path.isfile(f"{d}/{f}") and os.path.getsize(f"{d}/{f}") == 512:
                    with open(f"{d}/{f}", "rb") as l:   # those of add-ons may lie there too
                        if content_id(l.read(), 0x10) == cid: licence = f"{d}/{f}"
        if not licence: sys.exit(f"no licence for {cid} beside the package: name it with --licence (work.bin, .rif, or a text file with the zRIF)")
    tool = f"{R}/vita/build/vitaunpack"
    made_of = [os.path.join(d, f) for d, _, fs in os.walk(f"{R}/tools/vita/unpack") for f in fs if not f.startswith(".")]
    if not os.path.isfile(tool) or os.path.getmtime(tool) < max(map(os.path.getmtime, made_of)):
        b = subprocess.Popen(["sh", f"{R}/tools/vita/unpack/build.sh"], start_new_session=True)
        try: b.wait()
        except BaseException: os.killpg(b.pid, signal.SIGTERM); b.wait(); raise   # its compilers too
        if b.returncode: sys.exit("the unpacker could not be built")
    if shutil.disk_usage(to).free < os.path.getsize(path) * 1.05 + (200 << 20): sys.exit(f"unpacking needs {os.path.getsize(path) >> 20} MB free on this disk")
    out = f"{to}/{kind}"
    r = subprocess.run([tool, path, licence, out], stdout=subprocess.PIPE)
    if r.returncode: sys.exit("the package could not be opened")
    if (r.stdout.split()[-1] == b"gp") != (kind == "gp"): sys.exit(f"{path} is " + ("the game, not an update of it" if kind == "gp" else "an update: name the game with --pkg and this one with --update"))
    for src, dst, base in ("eboot.bin", "eboot.elf", []), ("libc.suprx", "libc.elf", ["0x80325000"]):   # below the game, where Vita3K puts it too
        if os.path.exists(f"{out}/{src}"): subprocess.run([sys.executable, "-I", f"{R}/tools/vita/port/selfelf.py", f"{out}/{src}", f"{out}/{dst}", *base], check=True)
    return cid[7:16], licence

def lay_over(update, game):
    """Moves an unpacked update's files over the game's, under the names the game writes them with."""
    have = {os.path.relpath(os.path.join(d, f), f"{game}/app").lower(): os.path.relpath(os.path.join(d, f), f"{game}/app") for d, ds, fs in os.walk(f"{game}/app") for f in ds + fs}
    for d, _, fs in os.walk(f"{update}/app"):
        for f in fs:
            n = os.path.relpath(os.path.join(d, f), f"{update}/app")
            top, rest = n, ""   # a new file goes into the game's folder of that name, however the update spells it
            while top and top.lower() not in have: top, _, last = top.rpartition("/"); rest = f"/{last}{rest}"
            n = (have.get(top.lower(), "") + rest).lstrip("/")
            os.makedirs(os.path.dirname(f"{game}/app/{n}"), exist_ok=True)
            os.replace(os.path.join(d, f), f"{game}/app/{n}")
    for f in ("eboot.elf", "libc.elf"):
        if os.path.exists(f"{update}/{f}"): os.replace(f"{update}/{f}", f"{game}/{f}")

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("id", nargs="?"); a.add_argument("--pkg", metavar="FILE"); a.add_argument("--licence", "--license", metavar="FILE"); a.add_argument("--update", metavar="FILE"); a.add_argument("--patch"); a.add_argument("--name", help="the game's name in the menu")
    a.add_argument("--dest", default="root@192.168.29.226:/data/roms/ports", help="host:folder, or a folder of this Mac")
    a.add_argument("--dry-run", action="store_true", help="only check and say what would be sent")
    a.add_argument("--unpack", metavar="FOLDER", help="write the translation's files there and stop")
    a.add_argument("--all", action="store_true", help="send every file again, also those the card has in the same size")
    a.add_argument("--menu", action="store_true", help="only the programs, the menu entry and the game's name and logo: the game and its translation on the card stay as they are")
    o = a.parse_args()
    if o.unpack and o.dry_run: a.error("--unpack writes files, --dry-run does not: use one of them")
    ends = [s for s in (signal.SIGTERM, signal.SIGHUP) if signal.getsignal(s) != signal.SIG_IGN]   # nohup ignores one
    def end(n, _):   # so that the unpacked game is removed then too; a second signal must not stop that
        for s in ends: signal.signal(s, signal.SIG_IGN)
        sys.exit(128 + n)
    for s in ends: signal.signal(s, end)
    if not o.pkg and not o.id: a.error("name the package (--pkg) or the ID of a game installed in Vita3K")
    if not o.pkg and not o.update: return install(o)
    with tempfile.TemporaryDirectory(prefix="vita-") as t:   # gone when done, also after a failure
        if o.pkg:
            cid, o.licence = open_package(o.pkg, o.licence, t)
            if o.id and o.id != cid: sys.exit(f"the package is {cid}, not {o.id}")
            o.id = cid
        else:   # Vita3K's own copy stays as it is
            game, elfs = in_vita3k(o.id)
            os.mkdir(f"{t}/gd")
            subprocess.run(["cp", "-RLc" if sys.platform == "darwin" else "-RL", os.path.realpath(game), f"{t}/gd/app"], check=True)   # -c: takes no room on the Mac's disk; -L: links would lead back to Vita3K's files
            for k, found in dumped(elfs).items():
                if found: shutil.copyfile(found[0], f"{t}/gd/{k}")
        if o.update:
            cid, _ = open_package(o.update, o.licence, t, "gp", [f"{V}/fs/ux0/license/{o.id}"])
            if cid != o.id: sys.exit(f"the update is for {cid}, not {o.id}")
            lay_over(f"{t}/gp", f"{t}/gd")
        install(o, f"{t}/gd/app", f"{t}/gd")

def in_vita3k(gid):
    if not re.fullmatch(r"[A-Z]{4}\d{5}", gid): sys.exit("the ID looks like PCSG00495")
    game = f"{V}/fs/ux0/app/{gid}"
    if not os.path.isdir(game): sys.exit(f"{gid} is not installed in Vita3K")
    return game, f"{V}/elfdumps/{gid}"

def dumped(elfs):   # the newest first
    fs = sorted(os.listdir(elfs), key=lambda f: -os.path.getmtime(f"{elfs}/{f}")) if os.path.isdir(elfs) else []
    return {k: [f"{elfs}/{f}" for f in fs if f.endswith(k)] for k in ("eboot.elf", "libc.elf")}

def install(o, game=None, elfs=None):
    if not game: game, elfs = in_vita3k(o.id)
    patch = list(patch_files(o.patch, game, o.id)) if o.patch and not o.menu else []
    if o.unpack:
        if not patch: sys.exit("--unpack needs --patch")
        if os.path.exists(o.unpack) and (not os.path.isdir(o.unpack) or os.listdir(o.unpack)): sys.exit(f"{o.unpack} is not empty: files of an earlier translation would stay in it")
        for n, b in patch:
            os.makedirs(os.path.dirname(f"{o.unpack}/{n}"), exist_ok=True)
            with open(f"{o.unpack}/{n}", "wb") as f: f.write(b)
        print(f"{len(patch)} files, {sum(len(b) for _, b in patch) >> 20} MB in {o.unpack}")
        return
    dump = dumped(elfs)
    if not dump["eboot.elf"]: sys.exit(f"no decrypted program: turn on ELF Dumping in Vita3K (Settings > Debug) and start {o.id} once")
    with open(dump["eboot.elf"][0], "rb") as f:
        if f.read(4) != b"\x7fELF": sys.exit("the dumped program is no ELF")
    missing = [f for f in BUILT if not os.path.isfile(f"{R}/vita/build/{f}")]
    if missing: sys.exit("not built: " + ", ".join(missing) + " (sh tools/vita/bridge.sh; sh tools/vita/build.sh)")
    named = next((b for n, b in patch if n.lower() == "sce_sys/param.sfo"), None) or open(f"{game}/sce_sys/param.sfo", "rb").read()   # a translation names the game too
    title = o.name or unicodedata.normalize("NFKC", sfo(named)["TITLE"].split(b"\0")[0].decode("utf-8", "replace")).replace("\n", " ")
    def clean(t):
        t = re.sub(r'[/\\:*?"<>|$`\x00-\x1f]', " ", t).strip().lstrip(".-").strip()
        return t.encode()[:200].decode("utf-8", "ignore").strip() or o.id
    title = clean(title)
    host, _, dest = o.dest.rpartition(":")
    def remote(cmd, data=None):
        full = ["ssh", "-i", os.path.expanduser("~/.ssh/rgds_ed25519"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", host, cmd] if host else ["sh", "-c", cmd]
        return subprocess.run(full, input=data, stdout=subprocess.PIPE, check=True).stdout.decode()
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"
    base, g = f"{dest}/srw-vita", f"{dest}/srw-vita/games/{o.id}"
    files = [(f"{d}/{f}", os.path.relpath(f"{d}/{f}", game)) for d, _, fs in os.walk(game) for f in fs]
    files = [(p, n) for p, n in files if not SKIP.search(n)]
    version = sfo(open(f"{game}/sce_sys/param.sfo", "rb").read()).get("APP_VER", b"").split(b"\0")[0].decode("ascii", "replace")
    print(f"{title}: version {version}, game {sum(os.path.getsize(p) for p, _ in files) >> 20} MB in {len(files)} files" + (f", translation {sum(len(b) for _, b in patch) >> 20} MB in {len(patch)} files" if patch else ""))
    if o.dry_run:
        for n, b in patch[:20]: print("  patch", n, len(b))
        return
    entry = '#!/bin/sh\nexec "$(dirname "$0")/srw-vita/menu.sh"\n'
    if remote(f"cat {q(dest + '/' + ENTRY + '.sh')} 2>/dev/null || true") not in ("", entry): sys.exit(f"Ports has another {ENTRY}.sh, which is not from here")
    olds = {}   # games from when each had an entry of its own; its name goes into the menu
    for n in remote(f"mkdir -p {q(dest)}; cd {q(dest)} && grep -lF srw-vita/play.sh -- ./*.sh 2>/dev/null || true").splitlines():
        m = re.fullmatch(r'#!/bin/sh\nexec "\$\(dirname "\$0"\)/srw-vita/play\.sh" ([A-Z]{4}\d{5})\n', remote(f"cat {q(dest + '/' + n[2:])}"))
        if m: olds[n[2:]] = m[1]
    if not o.name and not patch:   # nothing here names the game anew: it keeps its name
        title = remote(f"cat {q(g + '/title')} 2>/dev/null || true").strip() or next((n[:-3] for n, i in olds.items() if i == o.id), title)
    if host: have = dict(reversed(l.split(" ", 1)) for l in remote(f"mkdir -p {q(g)}/app; cd {q(g)}/app && find . -type f -exec stat -c '%s %n' {{}} +").splitlines())
    else: have = {"./" + os.path.relpath(os.path.join(d, f), f"{g}/app"): str(os.path.getsize(os.path.join(d, f))) for d, _, fs in os.walk(f"{g}/app") for f in fs}
    streams = []
    def send(folder, items):
        full = ["ssh", "-i", os.path.expanduser("~/.ssh/rgds_ed25519"), "-o", "BatchMode=yes", host, f"mkdir -p {q(folder)}; tar -C {q(folder)} -xof -"] if host else ["sh", "-c", f"mkdir -p {q(folder)} && exec tar -C {q(folder)} -xf -"]
        p = subprocess.Popen(full, stdin=subprocess.PIPE); streams.append(p)
        broken = False
        try:
            with tarfile.open(fileobj=p.stdin, mode="w|") as t:
                for name, src, mode in items:
                    i = tarfile.TarInfo(name); i.mode = mode; i.mtime = int(time.time()) if isinstance(src, bytes) else int(os.path.getmtime(src))
                    if isinstance(src, bytes): i.size = len(src); t.addfile(i, io.BytesIO(src))
                    else:
                        i.size = os.path.getsize(src)
                        with open(src, "rb") as f: t.addfile(i, f)
        except BrokenPipeError: broken = True
        try: p.stdin.close()
        except BrokenPipeError: broken = True
        if p.wait() or broken: raise SystemExit("sending failed: run it again, it goes on with what is missing")
    T = f"{R}/tools/vita"
    lib32 = f"{R}/vita/lib32"
    subprocess.run([sys.executable, f"{T}/port/frames.py", f"{R}/vita/ref/PlayStation-Vita-1101-FL.png", f"{R}/vita/build/frames"], check=True)
    send(base, [(os.path.basename(f), f"{R}/vita/build/{f}", 0o755) for f in BUILT] + [("play.sh", f"{T}/port/play.sh", 0o755), ("menu.sh", f"{T}/port/menu.sh", 0o755), ("selfelf.py", f"{T}/port/selfelf.py", 0o644), ("server.sh", f"{T}/server.sh", 0o755)] + [(f"lib32/{f}", os.path.realpath(f"{lib32}/{f}"), 0o755) for f in sorted(os.listdir(lib32)) if ".so" in f] + [(f"frames/{f}", f"{R}/vita/build/frames/{f}", 0o644) for f in sorted(os.listdir(f"{R}/vita/build/frames"))])
    if o.menu:
        if not have: raise SystemExit(f"{o.id} is not on the card")
        files, dump = [], None
    # A file of the same size counts as the same only while the card's note names this very version of the game; otherwise what it holds is compared.
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    note = "" if o.menu else f"{version} {md5(dump['eboot.elf'][0])}\n"
    same = [] if o.all else [(p, n) for p, n in files if have.get("./" + n) == str(os.path.getsize(p))]
    if same and remote(f"cat {q(g)}/version 2>/dev/null || true") != note:
        remote(f"rm -f {q(g)}/version")   # until everything has arrived
        print(f"another version may be on the card: comparing {len(same)} files there", flush=True)
        if host: there = {n: h for h, n in (l.split("  ", 1) for l in remote(f"cd {q(g)}/app && while IFS= read -r n; do md5sum \"./$n\"; done", "".join(n + "\n" for _, n in same).encode()).splitlines())}
        else: there = {"./" + n: md5(f"{g}/app/{n}") for _, n in same}
        same = [(p, n) for p, n in same if there.get("./" + n) == md5(p)]
    same = {n for _, n in same}
    todo = [(n, p, 0o644) for p, n in files if n not in same]
    def send_many(folder, items):   # over several connections: the RG DS's wireless is slow for one
        size = lambda i: len(i[1]) if isinstance(i[1], bytes) else os.path.getsize(i[1])
        lanes = [[0, []] for _ in range(4 if host else 1)]
        for item in sorted(items, key=lambda i: -size(i)):
            lane = min(lanes, key=lambda l: l[0]); lane[0] += size(item) + 65536; lane[1].append(item)
        with concurrent.futures.ThreadPoolExecutor(len(lanes)) as pool:
            try:
                for r in concurrent.futures.as_completed([pool.submit(send, folder, l[1]) for l in lanes if l[1]]): r.result()
            except BaseException:   # one failed, or we are told to stop: the others need not go on
                for p in streams: p.terminate()
                raise
    if todo: send_many(f"{g}/app", todo)
    if not o.menu: send(g, [("eboot.elf", dump["eboot.elf"][0], 0o644)] + [("libc.elf", f, 0o644) for f in dump["libc.elf"][:1]] + [("version", note.encode(), 0o644)])
    if patch:   # the old one stays in place until the new one has arrived whole
        remote(f"rm -rf {q(g)}/patch-new {q(g)}/patch-old")
        send_many(f"{g}/patch-new", [(n, b, 0o644) for n, b in patch])
        remote(f"if [ -d {q(g)}/patch ]; then mv {q(g)}/patch {q(g)}/patch-old; fi && mv {q(g)}/patch-new {q(g)}/patch && rm -rf {q(g)}/patch-old {q(g)}/cache/patched.elf")   # the program is taken out of the new patch at the next start
    logo = picture(o.patch, game)
    keep = not o.patch and remote(f"[ -f {q(g)}/art/logo.png ] && echo 1 || true").strip()   # a translation's stays
    send(g, [("title", (title + "\n").encode(), 0o644)] + ([("art/logo.png", logo, 0o644)] if logo and not keep else []))
    send(dest, [(f"{ENTRY}.sh", entry.encode(), 0o755)])
    for n, i in olds.items():
        remote(f"cd {q(base + '/games')} && {{ [ -f {i}/title ] || [ ! -d {i} ] || printf '%s\\n' {q(n[:-3])} > {i}/title; }} && rm -f {q(dest + '/' + n)}")
    if host: remote(f"[ -f {q(dest + '/media/box/' + ENTRY + '.png')} ] && exit 0; mkdir -p {q(dest)}/media/box && cd {q(base)} && ./pick --cover {q(base)} /tmp/srw-vita-cover.png && cp /tmp/srw-vita-cover.png {q(dest + '/media/box/' + ENTRY + '.png')}; rm -f /tmp/srw-vita-cover.png")   # the shelf's picture; one that is there stays
    print(f"done: Ports > {ENTRY} > {title}")

if __name__ == "__main__": main()
