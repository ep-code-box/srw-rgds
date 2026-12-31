#!/usr/bin/env python3
"""selfelf.py <in> <out> [address]: the ELF inside a Vita program that is not encrypted (a homebrew or patched "fself", or an ELF).
Exit 3: encrypted, needs the copy that Vita3K writes with ELF Dumping on."""
import struct, sys, zlib

def moved(b, base):
    """The same program with its parts one after another from base: a library as it is stored wants the game's own place.
    Only the addresses in the program headers change; the runtime adjusts the code to them when it loads it."""
    b = bytearray(b)
    phoff, = struct.unpack_from("<I", b, 28)
    for i in range(struct.unpack_from("<H", b, 44)[0]):
        kind, _, _, _, _, memsz = struct.unpack_from("<6I", b, phoff + i * 32)
        if kind == 1:
            struct.pack_into("<I", b, phoff + i * 32 + 8, base)
            base = (base + memsz + 0xFFF) & ~0xFFF
    return bytes(b)

def elf_of(b):
    if b[:4] == b"\x7fELF":
        return b
    if b[:4] != b"SCE\0":
        raise ValueError("not a Vita program")
    elf_size, = struct.unpack_from("<Q", b, 0x18)
    elf_off, phdr_off, _, seg_off = struct.unpack_from("<4Q", b, 0x40)
    eh = b[elf_off:elf_off + 52]
    if eh[:4] != b"\x7fELF":
        raise ValueError("no ELF header")
    phoff, = struct.unpack_from("<I", eh, 28)
    phnum, = struct.unpack_from("<H", eh, 44)
    out = bytearray(max(elf_size, phoff + phnum * 32))
    out[:52] = eh
    struct.pack_into("<I", out, 32, 0)  # no section table
    struct.pack_into("<HH", out, 48, 0, 0)
    out[phoff:phoff + phnum * 32] = b[phdr_off:phdr_off + phnum * 32]
    for i in range(phnum):
        off, size, packed, crypt = struct.unpack_from("<4Q", b, seg_off + i * 32)
        p_off, _, _, filesz = struct.unpack_from("<4I", b, phdr_off + i * 32 + 4)
        if not filesz:
            continue
        if crypt == 1:
            raise PermissionError("encrypted")
        d = b[off:off + size]
        if packed == 2:
            d = zlib.decompress(d)
        if len(d) < filesz:
            raise ValueError(f"segment {i} is short")
        if len(out) < p_off + filesz:
            out.extend(bytes(p_off + filesz - len(out)))
        out[p_off:p_off + filesz] = d[:filesz]
    return bytes(out)

if __name__ == "__main__":
    try:
        d = elf_of(open(sys.argv[1], "rb").read())
    except PermissionError:
        sys.exit(3)
    except (ValueError, struct.error, zlib.error) as e:
        sys.exit(f"{sys.argv[1]}: {e}")
    if len(sys.argv) > 3:
        d = moved(d, int(sys.argv[3], 0))
    open(sys.argv[2], "wb").write(d)
