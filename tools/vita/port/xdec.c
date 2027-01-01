/* SPDX-License-Identifier: GPL-3.0-or-later
 * Applies an xdelta3 file (RFC 3284, with xdelta3's LZMA sections and checksums) on the RG DS, which has no xdelta3.
 *   xdec -d -c -s <source> <delta>     the patched file goes to standard output, as with xdelta3
 * Everything in the delta is checked before it is used: a damaged one ends with an error. */
#include <fcntl.h>
#include <lzma.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#define LIMIT (256u << 20)   /* of one window and of one section; xdelta3 makes windows of 8 MB */
static void die(const char *why) { fprintf(stderr, "xdec: %s\n", why); exit(1); }

typedef struct { const uint8_t *p, *end; } Span;
static uint8_t byte(Span *s) { if (s->p >= s->end) die("the delta is cut short"); return *s->p++; }
static uint64_t number(Span *s)
{
    uint64_t v = 0;
    for (;;) {
        const uint8_t b = byte(s);
        if (v >> 57) die("a number in the delta is too large");
        v = v << 7 | (b & 127);
        if (!(b & 128)) return v;
    }
}
static Span part(Span *s, uint64_t n)
{
    if (n > (uint64_t)(s->end - s->p)) die("the delta is cut short");
    Span r = {s->p, s->p + n};
    s->p += n;
    return r;
}
static Span whole(const char *name)
{
    struct stat st;
    const int fd = open(name, O_RDONLY | O_CLOEXEC);
    if (fd < 0 || fstat(fd, &st)) die("cannot open a file");
    Span s = {0};
    if (st.st_size) {
        void *m = mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (m == MAP_FAILED) die("cannot read a file");
        s.p = m; s.end = s.p + st.st_size;
    }
    close(fd);
    return s;
}

/* Each kind of section is one xz stream through all the windows, flushed at the end of every section. */
static struct { lzma_stream z; int on; uint8_t *buf; size_t room; } lz[3];
static Span unpacked(int kind, Span s)
{
    const uint64_t n = number(&s);
    if (n > LIMIT) die("a section of the delta is too large");
    if (n > lz[kind].room) { free(lz[kind].buf); if (!(lz[kind].buf = malloc(n))) die("out of memory"); lz[kind].room = n; }
    lzma_stream *z = &lz[kind].z;
    if (!lz[kind].on) {
        const lzma_stream empty = LZMA_STREAM_INIT;
        *z = empty; lz[kind].on = 1;
        if (lzma_stream_decoder(z, 512u << 20, 0) != LZMA_OK) die("out of memory");
    }
    z->next_in = s.p; z->avail_in = s.end - s.p; z->next_out = lz[kind].buf; z->avail_out = n;
    while (z->avail_out) {
        const size_t in = z->avail_in, out = z->avail_out;
        const lzma_ret r = lzma_code(z, LZMA_RUN);
        if (r != LZMA_OK && r != LZMA_STREAM_END) die("a packed section is damaged");
        if (z->avail_out && ((z->avail_in == in && z->avail_out == out) || r == LZMA_STREAM_END)) die("a packed section is cut short");
    }
    return (Span){lz[kind].buf, lz[kind].buf + n};
}

/* The default table of instructions (RFC 3284, 5.6). */
enum { NOOP, ADD, RUN, COPY };
static struct { uint8_t kind[2], size[2], mode[2]; } code[256];
static void table(void)
{
    int i = 0;
#define SET(k1, s1, m1, k2, s2, m2) do { code[i].kind[0] = k1; code[i].size[0] = s1; code[i].mode[0] = m1; code[i].kind[1] = k2; code[i].size[1] = s2; code[i].mode[1] = m2; i++; } while (0)
    SET(RUN, 0, 0, NOOP, 0, 0);
    for (int s = 0; s <= 17; s++) SET(ADD, s, 0, NOOP, 0, 0);
    for (int m = 0; m < 9; m++) { SET(COPY, 0, m, NOOP, 0, 0); for (int s = 4; s <= 18; s++) SET(COPY, s, m, NOOP, 0, 0); }
    for (int m = 0; m < 6; m++) for (int a = 1; a <= 4; a++) for (int c = 4; c <= 6; c++) SET(ADD, a, 0, COPY, c, m);
    for (int m = 6; m < 9; m++) for (int a = 1; a <= 4; a++) SET(ADD, a, 0, COPY, 4, m);
    for (int m = 0; m < 9; m++) SET(COPY, 4, m, ADD, 1, 0);
    if (i != 256) die("the table of instructions is wrong");
}

static uint32_t adler(const uint8_t *p, size_t n)
{
    uint32_t a = 1, b = 0;
    while (n) {
        size_t k = n < 5552 ? n : 5552;
        n -= k;
        while (k--) { a += *p++; b += a; }
        a %= 65521; b %= 65521;
    }
    return b << 16 | a;
}

int main(int argc, char **argv)
{
    if (argc != 6 || strcmp(argv[1], "-d") || strcmp(argv[2], "-c") || strcmp(argv[3], "-s")) { fprintf(stderr, "usage: xdec -d -c -s <source> <delta>\n"); return 2; }
    const Span src = whole(argv[4]);
    Span d = whole(argv[5]);
    table();
    if (byte(&d) != 0xD6 || byte(&d) != 0xC3 || byte(&d) != 0xC4 || byte(&d) != 0) die("this is no xdelta3 file");
    const int head = byte(&d);
    if (head & ~5) die("an xdelta3 file of an unknown kind");
    if (head & 1 && byte(&d) != 2) die("an xdelta3 file packed in an unknown way");
    if (head & 4) { const uint64_t n = number(&d); part(&d, n); }
    uint8_t *out = NULL;
    size_t room = 0;
    while (d.p < d.end) {
        const int win = byte(&d);
        if (win & ~5) die("a window of an unknown kind");
        uint64_t from = 0, at = 0;
        if (win & 1) { from = number(&d); at = number(&d); }
        const uint64_t have = src.end - src.p;
        if (at > have || from > have - at) die("the source is not the file this delta was made for");
        const uint64_t all = number(&d);
        Span w = part(&d, all);
        const uint64_t size = number(&w);
        if (size > LIMIT) die("a window of the delta is too large");
        const int packed = byte(&w);
        if (packed & ~7 || (packed && !(head & 1))) die("a window of an unknown kind");
        const uint64_t nd = number(&w), ni = number(&w), na = number(&w);
        uint32_t sum = 0;
        if (win & 4) for (int i = 0; i < 4; i++) sum = sum << 8 | byte(&w);
        Span s[3];
        s[0] = part(&w, nd); s[1] = part(&w, ni); s[2] = part(&w, na);
        for (int i = 0; i < 3; i++) if (packed >> i & 1) s[i] = unpacked(i, s[i]);
        if (size > room) { free(out); if (!(out = malloc(size))) die("out of memory"); room = size; }
        uint64_t near[4] = {0}, same[768] = {0}, n = 0;
        int next = 0;
        while (s[1].p < s[1].end) {
            const int c = byte(&s[1]);
            for (int h = 0; h < 2; h++) {
                const int kind = code[c].kind[h], mode = code[c].mode[h];
                if (kind == NOOP) continue;
                uint64_t len = code[c].size[h];
                if (!len) len = number(&s[1]);
                if (len > size - n) die("the delta writes past its window");
                if (kind == ADD) { const Span a = part(&s[0], len); memcpy(out + n, a.p, len); n += len; }
                else if (kind == RUN) { memset(out + n, byte(&s[0]), len); n += len; }
                else {
                    const uint64_t here = from + n;
                    uint64_t a;
                    if (mode == 0) a = number(&s[2]);
                    else if (mode == 1) { a = number(&s[2]); if (a > here) die("the delta copies from nowhere"); a = here - a; }
                    else if (mode < 6) a = near[mode - 2] + number(&s[2]);
                    else a = same[(mode - 6) * 256 + byte(&s[2])];
                    if (a >= here) die("the delta copies from nowhere");
                    near[next] = a; next = (next + 1) & 3; same[a % 768] = a;
                    if (a < from) {
                        uint64_t k = from - a < len ? from - a : len;
                        memcpy(out + n, src.p + at + a, k);
                        n += k; len -= k; a += k;
                    }
                    if (len) for (const uint8_t *f = out + (a - from); len; len--) out[n++] = *f++;   /* may overlap what it writes */
                }
            }
        }
        if (n != size) die("the delta does not fill its window");
        if (win & 4 && adler(out, size) != sum) die("the source is not the file this delta was made for");
        for (size_t o = 0; o < size;) {
            const ssize_t k = write(1, out + o, size - o);
            if (k <= 0) die("writing failed");
            o += k;
        }
    }
    return 0;
}
