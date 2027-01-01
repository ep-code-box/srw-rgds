"""Games already opened on a computer by Vita3K, in a folder or packed (zip, 7z, rar): finds them, and pairs each with the
decrypted programs Vita3K writes when its ELF Dumping is on. No key and no decryption is in here."""
import os, re, shutil, struct, subprocess, tempfile, zipfile
import install as I, selfelf

TOOL = next((t for t in ("7zz", "7z", "7za") if shutil.which(t)), None)   # the system has 7zz
DUMP = re.compile(r"(?:^|/)[^/]*(eboot|app0|libc)(?:-\d+)?\.elf$", re.I)   # 0x81000000-0x8133D074_app0:eboot.elf; Windows builds cut it at the ":"
PACKED = (".zip", ".7z", ".rar")
LIBC_AT = 0x80325000
ELSE = {"user", "savedata", "license", "addcont", "bgdl", "elfdumps", "shaderlog", "texturelog", "textures", "cache", "vs0", "os0", "sa0", "pd0", "ur0"}   # what lies beside the games in Vita3K's folders
ours = lambda n: not ELSE & set(n.lower().split("/")[:-1])
junk = lambda n: any(p in ("__MACOSX", ".DS_Store") or p.startswith("._") for p in n.split("/"))

class Folder:
    def __init__(self, path):
        self.path, self.sizes = path, {}
        for d, _, fs in os.walk(path):
            for f in fs:
                p = os.path.join(d, f); n = os.path.relpath(p, path).replace("\\", "/")
                if not junk(n) and not os.path.islink(p):
                    try: self.sizes[n] = os.path.getsize(p)
                    except OSError: pass
    def read(self, n, most=-1):
        with open(f"{self.path}/{n}", "rb") as f: return f.read(most)

class Zip:
    def __init__(self, path):
        self.path = path
        with zipfile.ZipFile(path) as z: self.at = {i.filename.replace("\\", "/"): i for i in z.infolist() if not i.is_dir() and not junk(i.filename.replace("\\", "/"))}
        if any(i.flag_bits & 1 for i in self.at.values()): raise RuntimeError("a password is needed")
        self.sizes = {n: i.file_size for n, i in self.at.items()}
        self.plain = all(n.isascii() for n in self.at)   # 7zz cannot write names in Windows' Korean code page to the card
    def read(self, n, most=-1):
        with zipfile.ZipFile(self.path) as z, z.open(self.at[n]) as f: return f.read(most)

    def unpack(self, top, to, going):
        """The game in it, without its folder's name; going(bytes done) after each piece."""
        with zipfile.ZipFile(self.path) as z:
            for n, i in self.at.items():
                if not n.startswith(top) or n.lower().endswith(".elf"): continue
                n = n[len(top):]
                if n.startswith("/") or ".." in n.split("/"): raise ValueError(f"a name that leads out of it: {n}")
                os.makedirs(os.path.dirname(f"{to}/{n}"), exist_ok=True)
                with z.open(i) as f, open(f"{to}/{n}", "wb") as o:
                    while d := f.read(1 << 20): o.write(d); going(len(d))

class Packed:
    """Read with 7zz. Its files lie in one stream, so the few that are needed beforehand are taken out together, once."""
    places = []
    def __init__(self, path):
        self.path, self.sizes, self.place = path, {}, None
        r = subprocess.run([TOOL, "l", "-slt", "-ba", "-sccUTF-8", "-p", "--", path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if r.returncode: raise ValueError(r.stdout.decode("utf-8", "replace")[-300:])
        for b in r.stdout.decode("utf-8", "replace").replace("\r", "").split("\n\n"):
            k = dict(l.split(" = ", 1) for l in b.split("\n") if " = " in l)
            n = k.get("Path", "").replace("\\", "/")
            if k.get("Encrypted") == "+": raise RuntimeError("a password is needed")
            if n and k.get("Folder") != "+" and not k.get("Attributes", "").startswith("D") and not junk(n): self.sizes[n] = int(k.get("Size") or 0)
    def read(self, n, most=-1):
        if not self.place:   # in memory: the card cannot hold the ":" in the names of Vita3K's programs
            self.place = tempfile.mkdtemp(prefix="srw-vita-"); Packed.places.append(self.place)
            self.run([TOOL, "x", "-y", "-p", "-bsp1", "-bso0", f"-o{self.place}", *(f"-ir!{w}" for w in ("*.elf", "eboot.bin", "libc.suprx", "param.sfo")), "--", self.path])
        p = os.path.join(self.place, n)
        if os.path.islink(p): raise ValueError("a link")
        with open(p, "rb") as f: return f.read(most)
    @staticmethod
    def run(cmd): subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=True)   # setup.py puts its own here, which can be stopped

def clean():
    while Packed.places: shutil.rmtree(Packed.places.pop(), ignore_errors=True)

def box(path):
    if os.path.isdir(path): return Folder(path)
    if not path.lower().endswith(".zip"): return Packed(path)
    b = Zip(path)
    small = lambda n: DUMP.search(n) or n.lower().rsplit("/", 1)[-1] in ("eboot.bin", "libc.suprx", "param.sfo")
    return Packed(path) if any(small(n) and i.compress_type not in (0, 8, 12, 14) for n, i in b.at.items()) else b   # Deflate64

def games(names):
    """The folders in it that are whole games, "" or with a slash at the end. A translation has no sce_module."""
    low = {n.lower() for n in names}
    mods = {n[:n.index("sce_module/")] for n in low if re.search(r"(^|/)sce_module/", n)}
    tops = {n[:-len("eboot.bin")] for n in names if re.search(r"(^|/)eboot\.bin$", n, re.I)}
    return sorted(t for t in tops if t.lower() in mods and t.lower() + "sce_sys/param.sfo" in low)

def dumps(b): return [(b, n) for n in b.sizes if DUMP.search(n)]

def inside(b, name):
    return next((n for n in b.sizes if n.lower() == name.lower()), None)

def self_shape(b):
    """What an encrypted program says in the clear of the one inside: its size, where it starts, its parts."""
    size, = struct.unpack_from("<Q", b, 0x18); elf, ph = struct.unpack_from("<2Q", b, 0x40)
    return size, struct.unpack_from("<I", b, elf + 24)[0], parts(b, ph, struct.unpack_from("<H", b, elf + 44)[0])
def elf_shape(b, size):
    return size, struct.unpack_from("<I", b, 24)[0], parts(b, struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 44)[0])
def parts(b, at, count):   # not their addresses: Vita3K writes where it put them
    return [struct.unpack_from("<2I8x2I", b, at + 32 * i) for i in range(count)]

ids = lambda n: set(re.findall(r"PCS[A-Z]\d{5}", n))

def programs(b, top, found, gid):
    """{eboot.elf, libc.elf: bytes} for the game in b; found: dumps() of everything the player gave. Raises Problem:
    no-dump, there is none; old-dump, they belong to another version or another game."""
    out = {}
    for name, kind in (("eboot.bin", "eboot"), ("sce_module/libc.suprx", "libc")):
        n = inside(b, top + name)
        if not n: raise I.Problem("no-module", f"{b.path}: no {name}")
        d = b.read(n)
        try:   # a game dumped on a Vita may hold them open already
            e = selfelf.elf_of(d); out[f"{kind}.elf"] = selfelf.moved(e, LIBC_AT) if kind == "libc" else e; continue
        except PermissionError: pass
        except (ValueError, struct.error, selfelf.zlib.error) as x: raise I.Problem("no-module", f"{b.path}: {n}: {x}")
        want, some = self_shape(d), False
        for c, m in sorted(found, key=lambda x: (x[0] is not b, isinstance(x[0], Packed))):   # its own first; to look into a 7z takes long
            if ("libc" if DUMP.search(m)[1].lower() == "libc" else "eboot") != kind: continue
            whose = ids(m) or (ids(os.path.basename(c.path)) if c is not b else set())
            if kind == "eboot" and whose and gid not in whose: continue
            some = True
            try: fits = c.read(m, 4) == b"\x7fELF" and elf_shape(c.read(m, 0x4000), c.sizes[m]) == want
            except (OSError, ValueError, KeyError, RuntimeError, struct.error, zipfile.BadZipFile): fits = False
            if fits: out[f"{kind}.elf"] = c.read(m); break
        else: raise I.Problem("old-dump" if some else "no-dump", f"{b.path}: no {kind}.elf that belongs to it")
    return out

def unpacking(b, to, others):
    """The command that unpacks a game's archive; the numbers of other games in it are left out."""
    return [TOOL, "x", "-y", "-p", "-bsp1", "-bso0", f"-o{to}", "-x!*.elf", "-xr!*.elf", "-xr!__MACOSX", "-xr!._*", "-xr!.DS_Store", *(f"-xr!{i}" for i in others), "--", b.path]

def root(folder, gid):
    """Where the game is in an unpacked archive; links are taken out first."""
    for d, ds, fs in os.walk(folder):
        for x in ds + fs:
            if os.path.islink(f"{d}/{x}"): os.remove(f"{d}/{x}")
    for t in games(Folder(folder).sizes):
        with open(f"{folder}/{t}sce_sys/param.sfo", "rb") as f:
            if I.sfo(f.read()).get("TITLE_ID", b"").split(b"\0")[0].decode("ascii", "replace") == gid: return f"{folder}/{t}".rstrip("/")
    return None
