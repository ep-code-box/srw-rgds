/* SPDX-License-Identifier: GPL-3.0-or-later
 * Screenshots and films of the game's picture, for the settings menu (settings.c). Part of the bridge's 64-bit server
 * (tools/dcgl/server.c includes it), which has the picture at hand: the game only says when. The picture is the game's own,
 * without the menu, the counter and the borders.
 *   DCRT_CAPTURE_DIR/NAME-<date>.png   a screenshot
 *   DCRT_CAPTURE_DIR/NAME-<date>.mov   a film: JPEG pictures, 30 a second at most, and the sound as it goes to the speaker,
 *                                      which sdlmini.c sends to the socket "srw-vita-sound"
 * The GPU copies into buffers, read some pictures later; one thread compresses, one writes, one takes the sound. When the
 * card or the processor cannot keep up, pictures are left out and the game goes on. */
#include <pthread.h>
#include <signal.h>
#include <stddef.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <sys/un.h>

/* ---- JPEG: baseline, 4:2:0, the standard's own Huffman tables ------------------------------------------------------- */

typedef float v8f __attribute__((vector_size(32)));
typedef int32_t v8i __attribute__((vector_size(32)));
static const uint8_t k_zig[64] = {0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63};
static const uint8_t k_quant[2][64] = {
    {16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
     18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99},
    {17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99, 47, 66, 99, 99, 99, 99, 99, 99,
     99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99}};
static const uint8_t k_dc_bits[2][16] = {{0, 1, 5, 1, 1, 1, 1, 1, 1}, {0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1}};
static const uint8_t k_dc[12] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11};
static const uint8_t k_ac_bits[2][16] = {{0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 0x7d}, {0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 0x77}};
static const uint8_t k_ac[2][162] = {
    {0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12, 0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07, 0x22, 0x71, 0x14, 0x32, 0x81, 0x91, 0xa1, 0x08, 0x23, 0x42, 0xb1,
     0xc1, 0x15, 0x52, 0xd1, 0xf0, 0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0a, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x34, 0x35, 0x36, 0x37,
     0x38, 0x39, 0x3a, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6a,
     0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a, 0xa2, 0xa3,
     0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xd2, 0xd3,
     0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xda, 0xe1, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf1, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0xfa},
    {0x00, 0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21, 0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71, 0x13, 0x22, 0x32, 0x81, 0x08, 0x14, 0x42, 0x91, 0xa1, 0xb1, 0xc1,
     0x09, 0x23, 0x33, 0x52, 0xf0, 0x15, 0x62, 0x72, 0xd1, 0x0a, 0x16, 0x24, 0x34, 0xe1, 0x25, 0xf1, 0x17, 0x18, 0x19, 0x1a, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x35, 0x36,
     0x37, 0x38, 0x39, 0x3a, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
     0x6a, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a,
     0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca,
     0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xda, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0xfa}};
static struct { uint8_t q[2][64]; float scale[2][64]; uint32_t dc[2][16], ac[2][256]; } g_j;   /* a code: its bits << 8 | how many */
struct bits { uint8_t *p; uint64_t acc; int n; };

static void jpeg_codes(uint32_t *out, const uint8_t *bits, const uint8_t *val)
{
    uint32_t code = 0;
    for (int len = 1, k = 0; len <= 16; len++, code <<= 1)
        for (int i = 0; i < bits[len - 1]; i++) out[val[k++]] = code++ << 8 | (uint32_t)len;
}
static void jpeg_start(int quality)
{
    static const float aan[8] = {1, 1.387039845f, 1.306562965f, 1.175875602f, 1, 0.785694958f, 0.541196100f, 0.275899379f};
    for (int t = 0; t < 2; t++) {
        for (int i = 0; i < 64; i++) {
            const int v = (k_quant[t][i] * (200 - 2 * quality) + 50) / 100;
            g_j.q[t][i] = (uint8_t)(v < 1 ? 1 : v > 255 ? 255 : v);
            g_j.scale[t][i] = 1 / (g_j.q[t][i] * aan[i / 8] * aan[i % 8] * 8);
        }
        jpeg_codes(g_j.dc[t], k_dc_bits[t], k_dc);
        jpeg_codes(g_j.ac[t], k_ac_bits[t], k_ac[t]);
    }
}
static inline void put(struct bits *b, uint32_t v, int n)
{
    b->acc = b->acc << n | v;
    for (b->n += n; b->n >= 8; b->n -= 8) {
        const uint8_t c = (uint8_t)(b->acc >> (b->n - 8));
        *b->p++ = c;
        if (c == 0xFF) *b->p++ = 0;
    }
}
static inline void dct8(v8f *d)   /* Arai, Agui and Nakajima's, eight columns at once */
{
    const v8f t0 = d[0] + d[7], t7 = d[0] - d[7], t1 = d[1] + d[6], t6 = d[1] - d[6], t2 = d[2] + d[5], t5 = d[2] - d[5], t3 = d[3] + d[4], t4 = d[3] - d[4];
    const v8f a0 = t0 + t3, a3 = t0 - t3, a1 = t1 + t2, a2 = t1 - t2, z1 = (a2 + a3) * 0.707106781f;
    d[0] = a0 + a1; d[4] = a0 - a1; d[2] = a3 + z1; d[6] = a3 - z1;
    const v8f b0 = t4 + t5, b1 = t5 + t6, b2 = t6 + t7, z5 = (b0 - b2) * 0.382683433f, z2 = b0 * 0.541196100f + z5, z4 = b2 * 1.306562965f + z5, z3 = b1 * 0.707106781f;
    const v8f z11 = t7 + z3, z13 = t7 - z3;
    d[5] = z13 + z2; d[3] = z13 - z2; d[1] = z11 + z4; d[7] = z11 - z4;
}
static inline void turn8(v8f *d)
{
    v8f a[8], b[8];
    for (int i = 0; i < 4; i++) {
        a[2 * i] = __builtin_shufflevector(d[2 * i], d[2 * i + 1], 0, 8, 2, 10, 4, 12, 6, 14);
        a[2 * i + 1] = __builtin_shufflevector(d[2 * i], d[2 * i + 1], 1, 9, 3, 11, 5, 13, 7, 15);
    }
    for (int i = 0; i < 8; i += 4)
        for (int k = 0; k < 2; k++) {
            b[i + k] = __builtin_shufflevector(a[i + k], a[i + k + 2], 0, 1, 8, 9, 4, 5, 12, 13);
            b[i + k + 2] = __builtin_shufflevector(a[i + k], a[i + k + 2], 2, 3, 10, 11, 6, 7, 14, 15);
        }
    for (int i = 0; i < 4; i++) {
        d[i] = __builtin_shufflevector(b[i], b[i + 4], 0, 1, 2, 3, 8, 9, 10, 11);
        d[i + 4] = __builtin_shufflevector(b[i], b[i + 4], 4, 5, 6, 7, 12, 13, 14, 15);
    }
}
static void block(struct bits *b, const int16_t *s, int stride, int t, int *was)
{
    v8f d[8];
    int32_t c[64] __attribute__((aligned(32)));
    for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++) d[y][x] = s[y * stride + x];
    dct8(d); turn8(d); dct8(d); turn8(d);
    for (int y = 0; y < 8; y++) {
        v8f m;
        memcpy(&m, g_j.scale[t] + 8 * y, sizeof m);
        const v8i q = __builtin_convertvector(d[y] * m + 16384.5f, v8i) - 16384;
        memcpy(c + 8 * y, &q, sizeof q);
    }
    const int diff = c[0] - *was, mag = diff < 0 ? -diff : diff, size = mag ? 32 - __builtin_clz((unsigned)mag) : 0;
    *was = c[0];
    put(b, g_j.dc[t][size] >> 8, g_j.dc[t][size] & 255);
    if (size) put(b, (uint32_t)(diff < 0 ? diff - 1 : diff) & ((1u << size) - 1), size);
    int run = 0;
    for (int k = 1; k < 64; k++) {
        const int v = c[k_zig[k]];
        if (!v) { run++; continue; }
        for (; run > 15; run -= 16) put(b, g_j.ac[t][0xF0] >> 8, g_j.ac[t][0xF0] & 255);
        const int m = v < 0 ? -v : v, n = 32 - __builtin_clz((unsigned)m);
        const uint32_t h = g_j.ac[t][run << 4 | n];
        put(b, (h >> 8) << n | ((uint32_t)(v < 0 ? v - 1 : v) & ((1u << n) - 1)), (int)(h & 255) + n);
        run = 0;
    }
    if (run) put(b, g_j.ac[t][0] >> 8, g_j.ac[t][0] & 255);
}
/* RGBA, w x h, rows w * 4 bytes apart; out has room for w * h * 3 + 4096. The bytes written. */
static size_t jpeg(const uint8_t *rgba, int w, int h, uint8_t *out)
{
    const int mw = (w + 15) & ~15, cw = mw / 2;
    int16_t *ys = malloc((size_t)mw * 16 * 2 + (size_t)cw * 8 * 2 * 2), *cb = ys + mw * 16, *cr = cb + cw * 8;
    uint8_t *line = malloc((size_t)mw * 4 * 2), *p = out;
    if (!ys || !line) { free(ys); free(line); return 0; }
    static const uint8_t head[] = {0xFF, 0xD8, 0xFF, 0xE0, 0, 16, 'J', 'F', 'I', 'F', 0, 1, 1, 0, 0, 1, 0, 1, 0, 0};
    memcpy(p, head, sizeof head); p += sizeof head;
    for (int t = 0; t < 2; t++) {
        *p++ = 0xFF; *p++ = 0xDB; *p++ = 0; *p++ = 67; *p++ = (uint8_t)t;
        for (int i = 0; i < 64; i++) *p++ = g_j.q[t][k_zig[i]];
    }
    const uint8_t sof[] = {0xFF, 0xC0, 0, 17, 8, (uint8_t)(h >> 8), (uint8_t)h, (uint8_t)(w >> 8), (uint8_t)w, 3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1};
    memcpy(p, sof, sizeof sof); p += sizeof sof;
    for (int k = 0; k < 4; k++) {
        const uint8_t *bits = k & 1 ? k_ac_bits[k >> 1] : k_dc_bits[k >> 1], *val = k & 1 ? k_ac[k >> 1] : k_dc;
        const int n = k & 1 ? 162 : 12;
        *p++ = 0xFF; *p++ = 0xC4; *p++ = 0; *p++ = (uint8_t)(19 + n); *p++ = (uint8_t)((k & 1) << 4 | k >> 1);
        memcpy(p, bits, 16); memcpy(p + 16, val, (size_t)n); p += 16 + n;
    }
    static const uint8_t sos[] = {0xFF, 0xDA, 0, 12, 3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0};
    memcpy(p, sos, sizeof sos); p += sizeof sos;
    struct bits b = {p, 0, 0};
    int was[3] = {0};
    for (int my = 0; my < h; my += 16) {
        for (int y = 0; y < 16; y += 2) {
            for (int k = 0; k < 2; k++) {   /* out of the GPU's memory in one go, which is slow to read byte by byte */
                const int from = my + y + k < h ? my + y + k : h - 1;
                uint32_t *l = (uint32_t *)(line + (size_t)k * (size_t)mw * 4);
                memcpy(l, rgba + (size_t)from * (size_t)w * 4, (size_t)w * 4);
                for (int x = w; x < mw; x++) l[x] = l[w - 1];
                int16_t *o = ys + (y + k) * mw;
                const uint8_t *s = (const uint8_t *)l;
                for (int x = 0; x < mw; x++) o[x] = (int16_t)(((77 * s[4 * x] + 150 * s[4 * x + 1] + 29 * s[4 * x + 2] + 128) >> 8) - 128);
            }
            int16_t *u = cb + y / 2 * cw, *v = cr + y / 2 * cw;
            const uint8_t *s = line, *z = line + (size_t)mw * 4;
            for (int x = 0; x < cw; x++) {
                const int r = s[8 * x] + s[8 * x + 4] + z[8 * x] + z[8 * x + 4], g = s[8 * x + 1] + s[8 * x + 5] + z[8 * x + 1] + z[8 * x + 5],
                          l = s[8 * x + 2] + s[8 * x + 6] + z[8 * x + 2] + z[8 * x + 6];
                u[x] = (int16_t)((-43 * r - 85 * g + 128 * l + 512) >> 10);
                v[x] = (int16_t)((128 * r - 107 * g - 21 * l + 512) >> 10);
            }
        }
        for (int x = 0; x < mw; x += 16) {
            for (int k = 0; k < 4; k++) block(&b, ys + (k >> 1) * 8 * mw + x + (k & 1) * 8, mw, 0, &was[0]);
            block(&b, cb + x / 2, cw, 1, &was[1]);
            block(&b, cr + x / 2, cw, 1, &was[2]);
        }
    }
    if (b.n) put(&b, (1u << (8 - b.n)) - 1, 8 - b.n);
    *b.p++ = 0xFF; *b.p++ = 0xD9;
    free(ys); free(line);
    return (size_t)(b.p - out);
}

/* ---- PNG, with the system's zlib -------------------------------------------------------------------------------------- */

static void be32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }
static int png(const char *path, const uint8_t *rgba, int w, int h)
{
    static int (*deflate_)(uint8_t *, unsigned long *, const uint8_t *, unsigned long, int);
    static unsigned long (*crc)(unsigned long, const uint8_t *, unsigned);
    void *z = deflate_ ? NULL : dlopen("libz.so.1", RTLD_NOW);
    if (z) { *(void **)&deflate_ = dlsym(z, "compress2"); *(void **)&crc = dlsym(z, "crc32"); }
    if (!deflate_ || !crc) { fprintf(stderr, "[capture] no zlib: %s\n", dlerror()); return -1; }
    const size_t row = (size_t)w * 3 + 1, all = row * (size_t)h;
    unsigned long n = all + all / 100 + 1024;
    uint8_t *raw = malloc(all), *zip = malloc(n + 12);
    int bad = !raw || !zip;
    for (int y = 0; !bad && y < h; y++) {
        const uint8_t *s = rgba + (size_t)y * (size_t)w * 4;
        uint8_t *o = raw + (size_t)y * row;
        *o++ = 1;   /* each pixel as its difference to the one on its left */
        for (int x = 0; x < w; x++) for (int c = 0; c < 3; c++) *o++ = (uint8_t)(s[4 * x + c] - (x ? s[4 * x - 4 + c] : 0));
    }
    FILE *f = bad || deflate_(zip + 8, &n, raw, all, 6) ? NULL : fopen(path, "wb");
    bad = !f;
    if (f) {
        uint8_t head[33] = {0x89, 'P', 'N', 'G', 13, 10, 26, 10, 0, 0, 0, 13, 'I', 'H', 'D', 'R'}, end[12] = {0, 0, 0, 0, 'I', 'E', 'N', 'D', 0xAE, 0x42, 0x60, 0x82};
        be32(head + 16, (uint32_t)w); be32(head + 20, (uint32_t)h); head[24] = 8; head[25] = 2;
        be32(head + 29, (uint32_t)crc(0, head + 12, 17));
        be32(zip, (uint32_t)n); memcpy(zip + 4, "IDAT", 4);
        be32(zip + 8 + n, (uint32_t)crc(0, zip + 4, (unsigned)n + 4));
        fwrite(head, 1, sizeof head, f); fwrite(zip, 1, n + 12, f); fwrite(end, 1, sizeof end, f);
        bad = ferror(f); bad |= fclose(f) != 0;
        if (bad) unlink(path);
    }
    free(raw); free(zip);
    return bad ? -1 : 0;
}

/* ---- the film's file -------------------------------------------------------------------------------------------------- */

enum { RATE = 48000, SOUND = 4800 };   /* the sound goes in pieces of a tenth of a second */
struct piece { struct piece *next; uint32_t bytes, at; int sound; uint8_t data[]; };
static pthread_mutex_t g_m = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_to_write = PTHREAD_COND_INITIALIZER, g_to_encode = PTHREAD_COND_INITIALIZER;
static struct piece *g_first, **g_last = &g_first;
static size_t g_waiting;
static struct {
    FILE *f;
    char path[512];
    int w, h, closing, bad, full;
    uint64_t pos;
    uint32_t *at, *size, *time, n, room;          /* pictures */
    uint32_t *sat, *sframes, sn, sroom;           /* pieces of sound */
    int64_t began, heard, frames;                 /* us; sound frames taken so far, -1: none yet */
    uint32_t last;                                /* of the last picture, in sound frames */
    uint32_t left_out;
} g_film;
static int g_state, g_shots, g_shots_bad, g_film_result;   /* what the menu asks: 1 recording, 2 finishing; 1 saved, 2 not */

static int64_t usec(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000; }
static void name_of(char *out, size_t n, const char *ending)
{
    const char *dir = getenv("DCRT_CAPTURE_DIR"), *name = getenv("DCRT_CAPTURE_NAME");
    char when[32];
    const time_t t = time(NULL);
    struct tm tm;
    strftime(when, sizeof when, "%Y%m%d-%H%M%S", localtime_r(&t, &tm));
    for (int i = 1; i < 100; i++) {
        char more[8] = "";
        if (i > 1) snprintf(more, sizeof more, "-%d", i);
        snprintf(out, n, "%s/%s-%s%s.%s", dir && *dir ? dir : ".", name && *name ? name : "game", when, more, ending);
        if (access(out, F_OK)) return;
    }
}

struct atoms { uint8_t *p; size_t n, room; };
static void raw(struct atoms *a, const void *p, size_t n)
{
    if (a->n + n > a->room) { a->room = (a->n + n) * 2; a->p = realloc(a->p, a->room); if (!a->p) abort(); }
    memcpy(a->p + a->n, p, n); a->n += n;
}
static void u32(struct atoms *a, uint32_t v) { uint8_t b[4]; be32(b, v); raw(a, b, 4); }
static void u16(struct atoms *a, uint32_t v) { const uint8_t b[2] = {(uint8_t)(v >> 8), (uint8_t)v}; raw(a, b, 2); }
static void zero(struct atoms *a, int n) { while (n--) raw(a, "", 1); }
static size_t open_atom(struct atoms *a, const char *kind) { const size_t at = a->n; u32(a, 0); raw(a, kind, 4); return at; }
static void close_atom(struct atoms *a, size_t at) { be32(a->p + at, (uint32_t)(a->n - at)); }
static void handler(struct atoms *a, const char *kind, const char *what)
{
    const size_t t = open_atom(a, "hdlr");
    u32(a, 0); raw(a, kind, 4); raw(a, what, 4); zero(a, 12); zero(a, 1);
    close_atom(a, t);
}
static void track(struct atoms *a, int sound, uint32_t length)
{
    static const uint32_t matrix[9] = {0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000};
    const size_t trak = open_atom(a, "trak"), tkhd = open_atom(a, "tkhd");
    u32(a, 15); u32(a, 0); u32(a, 0); u32(a, sound ? 2 : 1); u32(a, 0); u32(a, length); zero(a, 8); u32(a, 0); u16(a, sound ? 0x100 : 0); u16(a, 0);
    for (int i = 0; i < 9; i++) u32(a, matrix[i]);
    u32(a, sound ? 0 : (uint32_t)g_film.w << 16); u32(a, sound ? 0 : (uint32_t)g_film.h << 16);
    close_atom(a, tkhd);
    const size_t mdia = open_atom(a, "mdia"), mdhd = open_atom(a, "mdhd");
    u32(a, 0); u32(a, 0); u32(a, 0); u32(a, RATE); u32(a, length); u32(a, 0);
    close_atom(a, mdhd);
    handler(a, "mhlr", sound ? "soun" : "vide");
    const size_t minf = open_atom(a, "minf"), head = open_atom(a, sound ? "smhd" : "vmhd");
    if (sound) { u32(a, 0); u32(a, 0); } else { u32(a, 1); zero(a, 8); }
    close_atom(a, head);
    handler(a, "dhlr", "alis");
    const size_t dinf = open_atom(a, "dinf"), dref = open_atom(a, "dref");
    u32(a, 0); u32(a, 1); u32(a, 12); raw(a, "alis", 4); u32(a, 1);
    close_atom(a, dref); close_atom(a, dinf);
    const size_t stbl = open_atom(a, "stbl"), stsd = open_atom(a, "stsd");
    u32(a, 0); u32(a, 1);
    const size_t kind = open_atom(a, sound ? "sowt" : "jpeg");
    zero(a, 6); u16(a, 1);
    if (sound) { zero(a, 8); u16(a, 2); u16(a, 16); u32(a, 0); u32(a, (uint32_t)RATE << 16); }
    else { zero(a, 8); u32(a, 512); u32(a, 512); u16(a, (uint32_t)g_film.w); u16(a, (uint32_t)g_film.h); u32(a, 72 << 16); u32(a, 72 << 16); u32(a, 0); u16(a, 1); zero(a, 32); u16(a, 24); u16(a, 0xFFFF); }
    close_atom(a, kind); close_atom(a, stsd);
    const uint32_t n = sound ? g_film.sn : g_film.n;
    const size_t stts = open_atom(a, "stts");
    u32(a, 0);
    if (sound) { u32(a, 1); u32(a, length); u32(a, 1); }
    else { u32(a, n); for (uint32_t i = 0; i < n; i++) { u32(a, 1); u32(a, (i + 1 < n ? g_film.time[i + 1] : length) - g_film.time[i]); } }
    close_atom(a, stts);
    const size_t stsc = open_atom(a, "stsc");
    u32(a, 0);
    if (sound) { u32(a, n); for (uint32_t i = 0; i < n; i++) { u32(a, i + 1); u32(a, g_film.sframes[i]); u32(a, 1); } }
    else { u32(a, 1); u32(a, 1); u32(a, 1); u32(a, 1); }
    close_atom(a, stsc);
    const size_t stsz = open_atom(a, "stsz");
    u32(a, 0);
    if (sound) { u32(a, 4); u32(a, length); } else { u32(a, 0); u32(a, n); for (uint32_t i = 0; i < n; i++) u32(a, g_film.size[i]); }
    close_atom(a, stsz);
    const size_t stco = open_atom(a, "stco");
    u32(a, 0); u32(a, n);
    for (uint32_t i = 0; i < n; i++) u32(a, sound ? g_film.sat[i] : g_film.at[i]);
    close_atom(a, stco); close_atom(a, stbl); close_atom(a, minf); close_atom(a, mdia); close_atom(a, trak);
}
static int film_end(void)   /* the writer's, with nothing left to write */
{
    static const uint32_t matrix[9] = {0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000};
    uint32_t sound = 0;
    for (uint32_t i = 0; i < g_film.sn; i++) sound += g_film.sframes[i];
    if (!g_film.n) g_film.bad = 1;
    if (!g_film.bad) {
        const uint32_t pictures = g_film.time[g_film.n - 1] + RATE / 30, length = pictures > sound ? pictures : sound;
        struct atoms a = {0};
        const size_t moov = open_atom(&a, "moov"), mvhd = open_atom(&a, "mvhd");
        u32(&a, 0); u32(&a, 0); u32(&a, 0); u32(&a, RATE); u32(&a, length); u32(&a, 0x10000); u16(&a, 0x100); zero(&a, 10);
        for (int i = 0; i < 9; i++) u32(&a, matrix[i]);
        zero(&a, 24); u32(&a, 3);
        close_atom(&a, mvhd);
        track(&a, 0, pictures);
        if (g_film.sn) track(&a, 1, sound);
        close_atom(&a, moov);
        uint8_t size[4];
        be32(size, (uint32_t)(g_film.pos - 20));
        g_film.bad |= fwrite(a.p, 1, a.n, g_film.f) != a.n || fseek(g_film.f, 20, SEEK_SET) || fwrite(size, 1, 4, g_film.f) != 4;
        free(a.p);
    }
    if (fflush(g_film.f) || fsync(fileno(g_film.f))) g_film.bad = 1;
    if (fclose(g_film.f)) g_film.bad = 1;
    if (g_film.bad) unlink(g_film.path);
    fprintf(stderr, "[capture] film %s: %u pictures, %u left out, %.1f s of sound, %.1f MB%s\n", g_film.path, g_film.n, g_film.left_out, sound / (double)RATE, g_film.pos / 1e6, g_film.bad ? ", NOT saved" : "");
    free(g_film.at); free(g_film.size); free(g_film.time); free(g_film.sat); free(g_film.sframes);
    return g_film.bad;
}
static void grow(uint32_t **a, uint32_t room) { *a = realloc(*a, (size_t)room * 4); if (!*a) abort(); }
static void *writer(void *unused)
{
    (void)unused;
    for (uint32_t since = 0;;) {
        pthread_mutex_lock(&g_m);
        while (!g_first && !g_film.closing) pthread_cond_wait(&g_to_write, &g_m);
        struct piece *p = g_first;
        if (p && !(g_first = p->next)) g_last = &g_first;
        pthread_mutex_unlock(&g_m);
        if (!p) break;
        if (!g_film.bad && fwrite(p->data, 1, p->bytes, g_film.f) != p->bytes) g_film.bad = 1;
        if (!g_film.bad && p->sound) {
            if (g_film.sn == g_film.sroom) { g_film.sroom = g_film.sroom * 2 + 1024; grow(&g_film.sat, g_film.sroom); grow(&g_film.sframes, g_film.sroom); }
            g_film.sat[g_film.sn] = (uint32_t)g_film.pos; g_film.sframes[g_film.sn++] = p->bytes / 4;
        } else if (!g_film.bad) {
            if (g_film.n == g_film.room) { g_film.room = g_film.room * 2 + 1024; grow(&g_film.at, g_film.room); grow(&g_film.size, g_film.room); grow(&g_film.time, g_film.room); }
            g_film.at[g_film.n] = (uint32_t)g_film.pos; g_film.size[g_film.n] = p->bytes; g_film.time[g_film.n++] = p->at;
        }
        g_film.pos += p->bytes; since += p->bytes;
        if (since > 8u << 20) {   /* what an offset can say, and room left on the card */
            struct statvfs v;
            since = 0;
            if (g_film.pos > 3500000000u || (!fstatvfs(fileno(g_film.f), &v) && (uint64_t)v.f_bavail * v.f_frsize < 200u << 20)) g_film.full = 1;
        }
        pthread_mutex_lock(&g_m);
        g_waiting -= p->bytes;
        pthread_mutex_unlock(&g_m);
        free(p);
    }
    const int bad = film_end();
    pthread_mutex_lock(&g_m);
    g_film_result = bad ? 2 : 1;
    g_state = 0;
    pthread_mutex_unlock(&g_m);
    return NULL;
}
static void piece_add(const void *data, uint32_t bytes, uint32_t at, int sound)
{
    struct piece *p = malloc(sizeof *p + bytes);
    if (!p) return;
    p->next = NULL; p->bytes = bytes; p->at = at; p->sound = sound;
    memcpy(p->data, data, bytes);
    pthread_mutex_lock(&g_m);
    *g_last = p; g_last = &p->next; g_waiting += bytes;
    pthread_cond_signal(&g_to_write);
    pthread_mutex_unlock(&g_m);
}

/* ---- the sound -------------------------------------------------------------------------------------------------------- */

static int g_ear = -1;
static pthread_t g_ear_thread, g_writer_thread;
static void *ear(void *unused)
{
    (void)unused;
    static int16_t have[SOUND * 2];
    uint32_t n = 0;
    for (;;) {
        int16_t in[4096];
        const ssize_t r = recv(g_ear, in, sizeof in, 0);
        pthread_mutex_lock(&g_m);
        const int over = g_state != 1;
        int64_t quiet = 0;
        if (!over && r > 0) {
            g_film.heard = usec();
            if (g_film.frames < 0) g_film.frames = quiet = (g_film.heard - g_film.began) * RATE / 1000000;   /* silence up to the first */
            g_film.frames += r / 4;
        }
        pthread_mutex_unlock(&g_m);
        if (over) break;
        for (int64_t i = 0; i < quiet + (r > 0 ? r / 4 : 0); i++) {
            for (int c = 0; c < 2; c++) have[n * 2 + c] = i < quiet ? 0 : in[(i - quiet) * 2 + c];
            if (++n == SOUND) { piece_add(have, n * 4, 0, 1); n = 0; }
        }
    }
    if (n) piece_add(have, n * 4, 0, 1);
    return NULL;
}
static void ear_open(void)
{
    struct sockaddr_un a = {.sun_family = AF_UNIX};
    static const char name[] = "srw-vita-sound";
    memcpy(a.sun_path + 1, name, sizeof name - 1);
    g_ear = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    const struct timeval wait = {0, 100000};
    if (g_ear >= 0 && (setsockopt(g_ear, SOL_SOCKET, SO_RCVTIMEO, &wait, sizeof wait) || bind(g_ear, (struct sockaddr *)&a, (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof name)) ||
                       pthread_create(&g_ear_thread, NULL, ear, NULL))) { close(g_ear); g_ear = -1; }
    if (g_ear < 0) fprintf(stderr, "[capture] no sound: %s\n", strerror(errno));
}

/* ---- the pictures ----------------------------------------------------------------------------------------------------- */

#define GLF(ret, name, args) static ret (*name) args;
GLF(void, glGetTexLevelParameteriv, (unsigned, int, unsigned, int *))
GLF(void, glBindFramebuffer, (unsigned, unsigned))
GLF(void, glBindTexture, (unsigned, unsigned))
GLF(void, glFramebufferTexture2D, (unsigned, unsigned, unsigned, unsigned, int))
GLF(void *, glFenceSync, (unsigned, unsigned))
GLF(unsigned, glClientWaitSync, (void *, unsigned, uint64_t))
GLF(void, glDeleteSync, (void *))
#undef GLF
enum { FREE, COPYING, MAPPED, READ };
static struct shot { unsigned pbo; void *fence; const uint8_t *px; int w, h, room, state, still; uint32_t at; } g_shot[5];
static int g_put, g_get, g_enc;   /* go round g_shot: next to copy into, next to map, next to compress */
static int64_t g_when;

static void *encoder(void *unused)
{
    (void)unused;
    uint8_t *out = NULL;
    size_t room = 0;
    jpeg_start(88);
    for (;;) {
        pthread_mutex_lock(&g_m);
        while (g_shot[g_enc].state != MAPPED) pthread_cond_wait(&g_to_encode, &g_m);
        struct shot *s = &g_shot[g_enc];
        g_enc = (g_enc + 1) % 5;
        const int late = !s->still && g_waiting > 24u << 20;
        if (late) g_film.left_out++;
        pthread_mutex_unlock(&g_m);
        const size_t need = (size_t)s->w * (size_t)s->h * 3 + 4096;
        int bad = 0;
        if (need > room) { free(out); out = malloc(room = need); if (!out) room = 0; }
        if (s->still) {
            char path[512];
            uint8_t *px = malloc((size_t)s->w * (size_t)s->h * 4);
            if (px) memcpy(px, s->px, (size_t)s->w * (size_t)s->h * 4);
            name_of(path, sizeof path, "png");
            bad = !px || png(path, px, s->w, s->h);
            free(px);
            fprintf(stderr, "[capture] %s: %dx%d%s\n", path, s->w, s->h, bad ? ", NOT saved" : "");
        } else if (!late && out) {
            const size_t n = jpeg(s->px, s->w, s->h, out);
            if (n) piece_add(out, (uint32_t)n, s->at, 0);
        }
        pthread_mutex_lock(&g_m);
        if (s->still) { if (bad) g_shots_bad++; else g_shots++; }
        s->state = READ;
        pthread_mutex_unlock(&g_m);
    }
    return NULL;
}
static void capture_init(void)
{
    static int on;
    if (on) return;
    on = 1;
#define G(name) *(void **)&name = gl_proc(#name);
    G(glGetTexLevelParameteriv) G(glBindFramebuffer) G(glBindTexture) G(glFramebufferTexture2D) G(glFenceSync) G(glClientWaitSync) G(glDeleteSync)
#undef G
    pthread_t t;
    if (!pthread_create(&t, NULL, encoder, NULL)) pthread_detach(t);
}
/* Gives back what is compressed and hands on what the GPU has copied; wait: all of it. */
static void capture_pump(int wait)
{
    int busy = 0;
    for (int i = 0; i < 5; i++) busy |= g_shot[i].state;
    if (!busy) return;
    int was;
    glGetIntegerv(0x88ED /* PIXEL_PACK_BUFFER_BINDING */, &was);
    for (;;) {
        int left = 0;
        for (int i = 0; i < 5; i++) {
            pthread_mutex_lock(&g_m);
            const int state = g_shot[i].state;
            pthread_mutex_unlock(&g_m);
            if (state == READ) {
                glBindBuffer(0x88EB /* PIXEL_PACK_BUFFER */, g_shot[i].pbo);
                glUnmapBuffer(0x88EB);
                g_shot[i].state = FREE;
            }
        }
        while (g_shot[g_get].state == COPYING) {
            struct shot *s = &g_shot[g_get];
            const unsigned r = glClientWaitSync(s->fence, 1 /* FLUSH_COMMANDS */, wait ? 1000000000 : 0);
            if (r == 0x911B /* TIMEOUT_EXPIRED */) break;
            glDeleteSync(s->fence);
            glBindBuffer(0x88EB, s->pbo);
            s->px = glMapBufferRange(0x88EB, 0, (intptr_t)s->w * s->h * 4, 1 /* MAP_READ */);
            pthread_mutex_lock(&g_m);
            if (s->px) { s->state = MAPPED; g_get = (g_get + 1) % 5; pthread_cond_signal(&g_to_encode); }
            pthread_mutex_unlock(&g_m);
            if (!s->px) { fprintf(stderr, "[capture] the picture could not be read\n"); s->fence = glFenceSync(0x9117, 0); break; }
        }
        for (int i = 0; i < 5; i++) left |= g_shot[i].state;
        if (!wait || !left) break;
        if (wait++ > 1000) break;
        usleep(5000);
    }
    glBindBuffer(0x88EB, (unsigned)was);
}
static int copy(unsigned tex, int still, uint32_t at)
{
    static unsigned fbo;
    struct shot *s = &g_shot[g_put];
    pthread_mutex_lock(&g_m);
    const int state = s->state;
    pthread_mutex_unlock(&g_m);
    if (state != FREE) return -1;
    int fb, bound, w = 0, h = 0, pack, align;
    glGetIntegerv(0x8CAA /* READ_FRAMEBUFFER_BINDING */, &fb);
    glGetIntegerv(0x8069 /* TEXTURE_BINDING_2D */, &bound);
    glGetIntegerv(0x88ED, &pack);
    glGetIntegerv(0x0D05 /* PACK_ALIGNMENT */, &align);
    glBindTexture(0x0DE1, tex);
    glGetTexLevelParameteriv(0x0DE1, 0, 0x1000, &w);
    glGetTexLevelParameteriv(0x0DE1, 0, 0x1001, &h);
    glBindTexture(0x0DE1, (unsigned)bound);
    /* A film keeps the size it began with. */
    if (w <= 0 || h <= 0 || (!still && g_film.w && (w != g_film.w || h != g_film.h))) return -2;
    if (!fbo) glGenFramebuffers(1, &fbo);
    if (!s->pbo) glGenBuffers(1, &s->pbo);
    glBindFramebuffer(0x8CA8 /* READ_FRAMEBUFFER */, fbo);
    glFramebufferTexture2D(0x8CA8, 0x8CE0, 0x0DE1, tex, 0);
    glBindBuffer(0x88EB, s->pbo);
    if (s->room != w * h * 4) glBufferData(0x88EB, (intptr_t)(s->room = w * h * 4), NULL, 0x88E1 /* STREAM_READ */);
    glPixelStorei(0x0D05, 4);
    glReadPixels(0, 0, w, h, 0x1908 /* RGBA */, 0x1401 /* UNSIGNED_BYTE */, NULL);
    s->fence = glFenceSync(0x9117 /* SYNC_GPU_COMMANDS_COMPLETE */, 0);
    glFramebufferTexture2D(0x8CA8, 0x8CE0, 0x0DE1, 0, 0);
    glBindFramebuffer(0x8CA8, (unsigned)fb);
    glBindBuffer(0x88EB, (unsigned)pack);
    glPixelStorei(0x0D05, align);
    s->w = w; s->h = h; s->still = still; s->at = at; s->state = COPYING;
    if (!still) { g_film.w = w; g_film.h = h; }
    g_put = (g_put + 1) % 5;
    return 0;
}
static int film_start(void)
{
    static const uint8_t head[28] = {0, 0, 0, 20, 'f', 't', 'y', 'p', 'q', 't', ' ', ' ', 0, 0, 2, 0, 'q', 't', ' ', ' ', 0, 0, 0, 8, 'm', 'd', 'a', 't'};
    memset(&g_film, 0, sizeof g_film);
    name_of(g_film.path, sizeof g_film.path, "mov");
    g_film.f = fopen(g_film.path, "wb");
    if (!g_film.f || fwrite(head, 1, sizeof head, g_film.f) != sizeof head || pthread_create(&g_writer_thread, NULL, writer, NULL)) {
        fprintf(stderr, "[capture] %s: %s\n", g_film.path, strerror(errno));
        if (g_film.f) { fclose(g_film.f); unlink(g_film.path); }
        g_film_result = 2;
        return -1;
    }
    g_film.pos = sizeof head; g_film.frames = -1; g_film.began = usec();
    g_when = 0;
    g_state = 1; g_film_result = 0;
    signal(SIGTERM, SIG_IGN);   /* the game's end closes the socket, which ends the film properly (capture_quit) */
    ear_open();
    fprintf(stderr, "[capture] film %s\n", g_film.path);
    return 0;
}
static void film_stop(void)
{
    if (g_state != 1) return;
    capture_pump(1);
    pthread_mutex_lock(&g_m);
    g_state = 2;
    pthread_mutex_unlock(&g_m);
    if (g_ear >= 0) { pthread_join(g_ear_thread, NULL); close(g_ear); g_ear = -1; }
    pthread_mutex_lock(&g_m);
    g_film.closing = 1;
    pthread_cond_signal(&g_to_write);
    pthread_mutex_unlock(&g_m);
    pthread_detach(g_writer_thread);
}
static void film_picture(unsigned tex)
{
    const int64_t now_us = usec();
    if (g_when && now_us - g_when < 25000) return;   /* every other one of 60 a second */
    pthread_mutex_lock(&g_m);
    int64_t at;
    if (g_film.frames >= 0) {   /* by the sound, which stands still with the game */
        const int64_t late = now_us - g_film.heard;
        at = g_film.frames + (late > 50000 ? 50000 : late) * RATE / 1000000;
    } else {
        const int64_t gap = g_when ? now_us - g_when : 0;
        at = g_film.last + (gap > 500000 ? 500000 : gap) * RATE / 1000000;
    }
    if (g_when && at <= g_film.last) at = g_film.last + 1;
    pthread_mutex_unlock(&g_m);
    if (!g_when) at = 0;
    if (copy(tex, 0, (uint32_t)at)) { pthread_mutex_lock(&g_m); g_film.left_out++; pthread_mutex_unlock(&g_m); return; }
    g_film.last = (uint32_t)at;
    g_when = now_us;
}

/* mode 1: a screenshot of tex; 2: tex is the film's next picture, which begins one; 3: the film ends; 4: how it stands:
 * screenshots saved, not saved, the film's state, how the last film ended, a byte each. */
static uint32_t capture(unsigned tex, int mode)
{
    static int over;   /* a film ended by itself: no other until the menu has noticed */
    capture_init();
    capture_pump(0);
    if (mode == 1) {
        for (int i = 0; i < 100 && copy(tex, 1, 0) == -1; i++) { capture_pump(0); usleep(2000); }
    } else if (mode == 2) {
        if (g_state == 0 && !over) over = film_start() != 0;
        if (g_state == 1) film_picture(tex);
        if (g_state == 1 && (g_film.full || g_film.bad)) { film_stop(); over = 1; }
    } else if (mode == 3) {
        over = 0;
        film_stop();
    }
    pthread_mutex_lock(&g_m);
    const uint32_t r = (uint32_t)(g_shots & 255) | (uint32_t)(g_shots_bad & 255) << 8 | (uint32_t)g_state << 16 | (uint32_t)g_film_result << 24;
    pthread_mutex_unlock(&g_m);
    return r;
}
static void capture_quit(void)   /* the game is gone */
{
    film_stop();
    for (int i = 0; i < 2000; i++) {
        pthread_mutex_lock(&g_m);
        int busy = g_state;
        for (int k = 0; k < 5; k++) busy |= g_shot[k].state == MAPPED;
        pthread_mutex_unlock(&g_m);
        if (!busy) break;
        usleep(5000);
    }
}
