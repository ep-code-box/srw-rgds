#!/usr/bin/env python3
"""CRI CPK archives of the SRW Z3 games.  cpk.py <file.cpk> [folder]   lists, or unpacks (names or 5-digit IDs)."""
import os, struct, sys

def table(b):
    """Rows of an @UTF table (big-endian, sometimes masked)."""
    if b[:4] != b"@UTF":
        o, m = bytearray(len(b)), 0x655F
        for i, c in enumerate(b):
            o[i] = c ^ (m & 255); m = m * 0x4115 & 0xFFFFFFFF
        b = bytes(o)
    assert b[:4] == b"@UTF"
    _, _, rows, strs, data, _, ncol, rowlen, nrow = struct.unpack(">IHHIIIHHI", b[4:32])
    text = lambda o: b[8 + strs + o:b.index(0, 8 + strs + o)].decode("cp932", "replace")
    kind = dict(enumerate("BbHhIiQqfd"))
    def value(t, p):
        if t in kind:
            f = ">" + kind[t]; return struct.unpack_from(f, b, p)[0], p + struct.calcsize(f)
        if t == 10: return text(struct.unpack_from(">I", b, p)[0]), p + 4
        o, n = struct.unpack_from(">II", b, p); return b[8 + data + o:8 + data + o + n], p + 8
    cols, p = [], 32
    for _ in range(ncol):
        fl, nm, c = b[p], text(struct.unpack_from(">I", b, p + 1)[0]), None; p += 5
        if fl & 0xF0 == 0x30: c, p = value(fl & 15, p)
        cols.append((nm, fl, c))
    out = []
    for r in range(nrow):
        q, d = 8 + rows + r * rowlen, {}
        for nm, fl, c in cols:
            if fl & 0xF0 == 0x50: d[nm], q = value(fl & 15, q)
            else: d[nm] = c
        out.append(d)
    return out

def layla(b):
    """CRILAYLA, read from its end."""
    if b[:8] != b"CRILAYLA": return b
    n, h = struct.unpack("<II", b[8:16]); src = b[16:16 + h]; out = bytearray(n)
    pos, acc, have = len(src) - 1, 0, 0
    def get(k):
        nonlocal pos, acc, have
        while have < k:
            acc = acc << 8 | src[pos]; pos -= 1; have += 8
        have -= k; v = acc >> have; acc &= (1 << have) - 1
        return v
    w = n - 1
    while w >= 0:
        if get(1):
            off, ln = get(13) + 3, 3
            for k in (2, 3, 5, 8):
                x = get(k); ln += x
                if x != (1 << k) - 1: break
            else:
                while x == 255: x = get(8); ln += x
            for _ in range(ln): out[w] = out[w + off]; w -= 1
        else: out[w] = get(8); w -= 1
    return b[16 + h:16 + h + 256] + bytes(out)

def files(path):
    """[(name, ID, stored bytes, size when unpacked)] in the archive's order."""
    f = open(path, "rb").read()
    def tab(o): return table(f[o + 16:o + 16 + struct.unpack_from("<Q", f, o + 8)[0]])
    h = tab(0)[0]; co = h.get("ContentOffset") or 0; res = []
    if h.get("TocOffset"):
        to = h["TocOffset"]; base = min(co, to) if co else to
        for r in tab(to):
            a = base + r["FileOffset"]
            res.append(((r["DirName"] + "/" if r["DirName"] else "") + r["FileName"], r["ID"], f[a:a + r["FileSize"]], r["ExtractSize"]))
    else:
        i = tab(h["ItocOffset"])[0]
        o, al = co, h["Align"]
        for r in sorted((r for k in ("DataL", "DataH") if i.get(k) for r in table(i[k])), key=lambda r: r["ID"]):
            res.append(("%05d" % r["ID"], r["ID"], f[o:o + r["FileSize"]], r["ExtractSize"])); o = (o + r["FileSize"] + al - 1) // al * al
    return res

def places(b, base):
    """{column: (struct format, file offset of its value in row 0, row length)} of the plain @UTF table at b[base:]; data columns: format ">II" (offset in the data area, size)."""
    assert b[base:base + 4] == b"@UTF", "masked table"
    rows, strs, data, _, ncol, rowlen, nrow = struct.unpack_from(">HIIIHHI", b, base + 10)
    fmt = dict(enumerate(">B >b >H >h >I >i >Q >q >f >d >I >II".split()))
    out, p, q = {}, base + 32, base + 8 + rows
    for _ in range(ncol):
        fl = b[p]; nm = b[base + 8 + strs + struct.unpack_from(">I", b, p + 1)[0]:]; nm = nm[:nm.index(0)].decode(); p += 5
        f = fmt[fl & 15]; n = struct.calcsize(f)
        if fl & 0xF0 == 0x30: out[nm] = (f, p, 0); p += n
        elif fl & 0xF0 == 0x50: out[nm] = (f, q, rowlen); q += n
    return out, nrow, base + 8 + data

def replace(f, new, pack=None):
    """The ID-addressed archive f (bytes) with the members in new ({ID: bytes}) changed. Tables keep their shape: only sizes are rewritten.
    A new member is stored packed when pack (bytes -> CRILAYLA bytes) makes it smaller."""
    f = bytearray(f)
    head, _, _ = places(f, 16)
    get = lambda name: struct.unpack_from(head[name][0], f, head[name][1])[0]
    put = lambda name, v: struct.pack_into(head[name][0], f, head[name][1], v)
    co, al, io = get("ContentOffset"), get("Align"), get("ItocOffset")
    itoc, _, idata = places(f, io + 16)
    members = []                                   # [ID, offset of FileSize, format, offset of ExtractSize, format]
    for k in ("DataL", "DataH"):
        o, n = struct.unpack_from(">II", f, itoc[k][1])
        if not n: continue
        cols, nrow, _ = places(f, idata + o)
        for r in range(nrow):
            at = lambda c: cols[c][1] + r * cols[c][2]
            members.append((struct.unpack_from(cols["ID"][0], f, at("ID"))[0], at("FileSize"), cols["FileSize"][0], at("ExtractSize"), cols["ExtractSize"][0]))
    members.sort()
    assert set(new) <= {m[0] for m in members}, "no such member"
    out, o, packed, plain = bytearray(f[:co]), co, 0, 0
    for i, (ident, fs_at, fs_f, es_at, es_f) in enumerate(members):
        size = struct.unpack_from(fs_f, f, fs_at)[0]; data = bytes(f[o:o + size]); o = (o + size + al - 1) // al * al
        if ident in new:
            data = new[ident]; small = pack(data) if pack and len(data) > 256 else data
            unpacked = len(data); data = small if len(small) < len(data) else data
            if max(len(data), unpacked) >= 1 << 8 * struct.calcsize(fs_f): raise ValueError(f"member {ident} no longer fits its table ({unpacked} bytes)")
            struct.pack_into(fs_f, out, fs_at, len(data)); struct.pack_into(es_f, out, es_at, unpacked)
        packed += len(data); plain += struct.unpack_from(es_f, out, es_at)[0]
        out += data
        if i + 1 < len(members): out += bytes(-len(data) % al)
    f = out
    put("ContentSize", sum((struct.unpack_from(m[2], f, m[1])[0] + al - 1) // al * al for m in members)); put("EnabledPackedSize", plain); put("EnabledDataSize", packed)
    return bytes(f)

if __name__ == "__main__":
    for n, i, b, e in files(sys.argv[1]):
        d = layla(b); assert len(d) == e, (n, len(d), e)
        print(i, n, len(b), e, d[:16])
        if len(sys.argv) > 2:
            p = os.path.join(sys.argv[2], *[x for x in n.split("/") if x not in ("", "..")]); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(d)
