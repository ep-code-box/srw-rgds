#!/usr/bin/env python3
"""Korean files for SRW Z3 Rengoku-hen (PCSG00495), laid out like the game's folder (tools/vita/install.py --patch).

    build.py <game app folder> <decrypted eboot ELF> <translation folder> <out folder> [--raw]

The game draws all text from two sheets of 32x32 cells (TPACKVITA members 1 and 3), by Shift-JIS code. The 2,350
Hangul syllables of KS X 1001 are drawn over the cells of the first 2,350 level-1 kanji (889F-94FC), and Korean text
is written with those codes; text the game keeps as UTF-8 goes through a table in the program, which gets the same
codes. Kanji in text that stays Japanese will therefore show as Hangul: this is for a full translation.
Translations: <folder>/<stage>.json as tools/vita/kr/README says. A character without a cell stops the build.
Nothing of the game is kept in this repository; the output is for the owner's own copy.
"""
import json, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpk

KS = sorted(bytes((a, b)).decode('euc-kr') for a in range(0xB0, 0xC9) for b in range(0xA1, 0xFF))
KANJI = [a << 8 | b for a in range(0x88, 0x99) for b in (*range(0x40, 0x7F), *range(0x80, 0xFD)) if 0x889F <= a << 8 | b <= 0x9872]
CODE = dict(zip(KS, KANJI))
UNICODE_TABLE, FIRST = 0x813715B8, 0x81000000        # the program's Unicode -> Shift-JIS table; where its first segment is loaded


def sjis(text):
    """Korean text as the game's two-byte codes. Line breaks are CR LF."""
    out = bytearray()
    for ch in text:
        if ch in '\r\n': out += ch.encode(); continue
        c = struct.pack('>H', CODE[ch]) if ch in CODE else ch.encode('cp932', 'strict') if not '\uac00' <= ch <= '\ud7a3' else None
        if c is None or len(c) != 2: raise SystemExit(f'no cell in the font for {ch!r} (U+{ord(ch):04X}) in {text!r}')
        out += c
    return bytes(out)


def cell(code):
    return (code >> 8) - 0x81, (code & 255) - 0x40   # 192 cells for each lead byte


def sheet(gxt, font_path, face, size, squeeze):
    """The font sheet with the Hangul drawn in: white letter (values 8-15) on a soft dark edge (1-7), as the game's own."""
    import site; sys.path.append(site.getusersitepackages())   # for python3 -I
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    assert gxt[:4] == b'GXT\0' and len(gxt) == 0x40 + 4096 * 1120 + 2048, 'not the font sheet'
    out, font = bytearray(gxt), ImageFont.truetype(font_path, size, index=face)
    high = round(32 / squeeze)
    for ch, code in CODE.items():
        m = Image.new('L', (32, high))
        ImageDraw.Draw(m).text((16, high / 2 + 1), ch, 255, font=font, anchor='mm')   # the letters then sit where the kanji did
        if high != 32: m = m.resize((32, 32), Image.LANCZOS)
        edge = m.point(lambda v: 255 if v > 96 else 0).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.5))   # two pixels of edge, as the kanji have
        lead, trail = cell(code); n = lead * 192 + trail; x0, y0 = n % 128 * 32, n // 128 * 32
        px = bytes(8 + w * 7 // 255 if w > 40 else (k * 7 + 127) // 255 for w, k in zip(m.tobytes(), edge.tobytes()))
        for y in range(32): out[0x40 + (y0 + y) * 4096 + x0:0x40 + (y0 + y) * 4096 + x0 + 32] = px[y * 32:y * 32 + 32]
    return bytes(out)


def program(elf):
    """The program with Hangul in its Unicode table (text kept as UTF-8, such as menu captions)."""
    out = bytearray(elf); base = UNICODE_TABLE - FIRST + struct.unpack_from('<I', elf, struct.unpack_from('<I', elf, 28)[0] + 4)[0]
    assert out[base + 2 * ord('亜'):base + 2 * ord('亜') + 2] == b'\x88\x9f', 'another build of the game: the table is elsewhere'
    for ch, code in CODE.items():
        assert out[base + 2 * ord(ch):base + 2 * ord(ch) + 2] == b'\x81\xa1'
        struct.pack_into('>H', out, base + 2 * ord(ch), code)
    return bytes(out)


def stage(members, tr, keep_names):
    """Stage scripts with the spoken lines of one translation file put in; {member ID: bytes}."""
    out, sizes = {}, {}
    for ident in sorted({l['member'] for l in tr['lines']}):
        src = members[ident]; spans = [m.span(1) for m in re.finditer(rb'\[\[(.*?)\]\]', src, re.S)]
        mine = {l['index']: l for l in tr['lines'] if l['member'] == ident}
        assert max(mine) < len(spans), f'member {ident} has only {len(spans)} lines'
        parts, at = [], 0
        for i, (a, b) in enumerate(spans):
            parts.append(src[at:a]); at = b
            if i not in mine: parts.append(src[a:b]); continue
            old = src[a:b].split(b'\r\n'); l = mine[i]
            assert old[0].decode('cp932') == l['speaker_ja'], f'member {ident} line {i}: the speaker is {old[0].decode("cp932")!r}'
            if len(l['ko']) > max(3, len(old) - 1): raise SystemExit(f'member {ident} line {i}: {len(l["ko"])} lines of text')
            new = b'\r\n'.join([old[0] if keep_names else sjis(l['speaker_ko'])] + [sjis(t) for t in l['ko']])
            if b']]' in new or new.endswith(b']'): raise SystemExit(f'member {ident} line {i}: its code ends the Lua string early; reword it')
            parts.append(new)
        out[ident] = b''.join(parts) + src[at:]; sizes[ident] = len(out[ident])
    # The stage list (member 0) holds each script's exact size, and the title twice: Shift-JIS and UTF-8.
    idx = bytearray(members[0]); n, = struct.unpack_from('<I', idx, 0); p = 0x20
    for _ in range(n):
        ident = idx[p:p + 8].split(b'\0')[0].decode(); count = idx[p + 0x108]
        if ident == tr['stage'] and tr.get('title'):
            a, b = sjis(tr['title']['ko']), tr['title']['ko'].encode()
            assert len(a) < 128 and len(b) < 128
            idx[p + 8:p + 0x88] = a.ljust(128, b'\0'); idx[p + 0x88:p + 0x108] = b.ljust(128, b'\0')
        for e in range(count):
            q = p + 0x10C + 152 * e; member, size = struct.unpack_from('<II', idx, q + 16)
            if member in sizes and size == len(members[member]): struct.pack_into('<I', idx, q + 20, sizes[member])
        p += 0x109 + 152 * count    # the count is one byte; each entry starts with three spare ones
    out[0] = bytes(idx)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 4: sys.exit(__doc__)
    app, elf, trs, dest = args
    try:
        from layla_pack import pack
    except ImportError: pack = None
    if '--raw' in sys.argv: pack = None
    find = lambda rel: next(os.path.join(d, f) for d, _, fs in os.walk(app) for f in fs if os.path.join(d, f).lower().endswith(rel.lower()))
    def write(rel, data):
        os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
        open(os.path.join(dest, rel), 'wb').write(data); print(f'{rel}: {len(data)} bytes')

    path = find('tabata/TPACKVITA.cpk'); old = {i: cpk.layla(b) for _, i, b, _ in cpk.files(path)}
    font = os.environ.get('KR_FONT', '/System/Library/Fonts/AppleSDGothicNeo.ttc')
    new = {1: sheet(old[1], font, int(os.environ.get('KR_FACE', 6)), 28, 1.0), 3: sheet(old[3], font, int(os.environ.get('KR_FACE_THIN', 0)), 28, 0.8)}
    write(os.path.relpath(path, app), cpk.replace(open(path, 'rb').read(), new, pack))

    path = find('STAGE/STGZ3REN.cpk'); old = {i: cpk.layla(b) for _, i, b, _ in cpk.files(path)}; new = {}
    for name in sorted(os.listdir(trs)):
        if name.endswith('.json'):
            tr = json.load(open(os.path.join(trs, name))); tr.setdefault('stage', name[:-5])
            new.update(stage({**old, **new}, tr, '--keep-names' in sys.argv))
            print(f'{name}: {len(tr["lines"])} lines')
    write(os.path.relpath(path, app), cpk.replace(open(path, 'rb').read(), new, pack))
    write('eboot.bin', program(open(elf, 'rb').read()))


if __name__ == '__main__':
    main()
