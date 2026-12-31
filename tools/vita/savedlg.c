/* SPDX-License-Identifier: GPL-3.0-or-later
 * The Vita's save data dialog: the system's own window where a game lets the player choose a slot and answer its questions.
 * It looks as the console's own: the list, its glow, the card and its buttons are measured from screenshots of real Vitas
 * (960 x 544, the measures below). Of the question and the details page there was none to be had: what stands where in them, and
 * the words, are Vita3K's (vita3k/overlay/src/common_dialog.cpp, i18n/lang/overlay_ko.json). One dialog is a row of steps, each a sceSaveDataDialogInit or
 * Continue: a list of slots, a question, a progress bar, a notice. The step ends by the player's answer or by the game
 * (SubClose), the dialog by Finish. Layouts are as the three Z games fill them in; the steps' order as Vita3K has it.
 *   param (words): 20 mode, 21 purpose, 22.. one block for each mode: 1 fixed, 2 list, 3 message, 4 system message, 5 error, 6 progress
 *   result (words): 0 mode, 1 0 answered or 1 cancelled, 2 button (1 yes or OK, 2 no), 3 slot, 4 -> {is it there, -> its parameters} */
#define _GNU_SOURCE
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zlib.h>
#include "hle.h"
#include "osk.h"
#include "video.h"

int z3_slot_param(uint32_t slot, uint8_t *param);   /* srwz3.c. 1: the slot is there */
int ctrl_read(uint8_t *pad, int count, int two);
int utf8_text(const char *s, uint16_t *out, int max);   /* settings.c */
int ui_text(uint8_t *px, int w, int h, int x, int y, int size, const char *s, uint32_t rgb);
void ui_box(uint8_t *px, int w, int x, int y, int bw, int bh, float r, uint32_t rgb, int alpha);
int ui_wide(int size, const char *s);
void hle_show_dialog(const char *name, const void *p, int words);
#define LOG(...) fprintf(stderr, "[save] " __VA_ARGS__)

enum { FIXED = 1, LIST, MESSAGE, SYSTEM, FAULT, PROGRESS };
enum { SAVE = 1, LOAD, DELETE };
enum { OK_ONLY, YES_NO, NONE, OK_CANCEL, CANCEL };
enum { UP = 0x0010, RIGHT = 0x0020, DOWN = 0x0040, LEFT = 0x0080, L1 = 0x0100, R1 = 0x0200, CIRCLE = 0x2000, CROSS = 0x4000 };
enum { TRIANGLE = 0x1000, WHITE = 0xFFFFFF, CARD = 0x25282D };
enum { VW = 960, VH = 544, MAXW = 960, SEEN = 5, ROW = 90, TOP = 96, PIC_W = 160, PIC_H = 90, MOST = 256, PARAM = 0x34C };
enum { NOT_RUNNING = (int)0x80020404, NOT_FINISHED = (int)0x80020410, NOT_IN_USE = (int)0x80020411, BUSY = (int)0x80020401, EMPTY = (int)0x80020402 };

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_status, g_waiting;            /* 0 none, 1 running, 2 finished; this step still waits */
static int g_mode, g_purpose, g_buttons, g_yes, g_percent, g_dirty, g_swallow;
static uint32_t g_was = ~0u, g_slot;
static int g_cancelled, g_button;
static char g_title[64], g_say[512];
typedef struct { uint32_t slot; int there; char title[128], sub[128], detail[512], icon[128]; uint16_t t[6]; } Slot;
static Slot g_row[MOST], g_card;   /* the list; the slot a question is about */
static int g_rows, g_at, g_top, g_info;

static long now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000; }
static const char *purpose(const char *save, const char *load, const char *delete) { return g_purpose == LOAD ? load : g_purpose == DELETE ? delete : save; }

static void end_step(int cancelled, int button) { g_waiting = 0; g_cancelled = cancelled; g_button = button; g_swallow = g_dirty = 1; }
/* The words as shown. The translation of Jigoku-hen draws Korean by new meanings for the codes of kanji, and left the words of its
 * saves alone: 第 comes out as 쮜 there, on a real Vita as well. What it leaves of them, and the Japanese itself, is said here in Korean. */
static void korean(char *s, size_t n)
{
    static const char *const word[][2] = {{"쮜３샥スーパーロボット쭹쟁Ｚ", "제3차 슈퍼로봇대전Z"}, {"第３次スーパーロボット大戦Ｚ", "제3차 슈퍼로봇대전Z"}, {"샤버篇", "시옥편"}, {"時獄篇", "시옥편"},
        {"連獄篇", "연옥편"}, {"天獄篇", "천옥편"}, {"쇘와못", "주인공"}, {"主人公", "주인공"}, {"プレイ샤닛", "플레이 시간"}, {"プレイ時間", "플레이 시간"}, {"クリア웃", "클리어 수"}, {"クリア数", "클리어 수"},
        {"ターン웃", "턴 수"}, {"ターン数", "턴 수"}, {"Ｚチップ", "Z칩"}, {"ＳＲポイント", "SR 포인트"}, {"삿뜯", "자금"}, {"資金", "자금"}, {"システムデータ", "시스템 데이터"}, {"ステージデータ", "스테이지 데이터"},
        {"クリアデータ", "클리어 데이터"}, {"\u3000", " "}, {"。", "."}, {"．", "."}, {"？", "?"}, {"    ", "  "}};
    char out[512];
    for (size_t k = 0; k < sizeof word / sizeof *word; k++) {
        const size_t from = strlen(word[k][0]), to = strlen(word[k][1]);
        size_t at = 0;
        const char *p = s, *q;
        while ((q = strstr(p, word[k][0])) && at + (size_t)(q - p) + to < sizeof out) { memcpy(out + at, p, (size_t)(q - p)); at += (size_t)(q - p); memcpy(out + at, word[k][1], to); at += to; p = q + from; }
        if (p == s || at + strlen(p) >= n || at + strlen(p) >= sizeof out) continue;
        strcpy(out + at, p); strcpy(s, out);
    }
    char *b = s;
    while (*b == ' ' || *b == '\n') b++;
    if (b != s) memmove(s, b, strlen(b) + 1);
    for (size_t l = strlen(s); l && (s[l - 1] == ' ' || s[l - 1] == '\n'); l--) s[l - 1] = 0;
}
/* What a slot shows. empty (words): 0 title, 1 path of its picture, for a slot with nothing in it. */
static void slot_read(Slot *o, uint32_t slot, const uint32_t *empty)
{
    uint8_t q[PARAM] = {0};
    memset(o, 0, sizeof *o);
    o->slot = slot; o->there = z3_slot_param(slot, q);
    if (o->there) {
        memcpy(o->title, q + 4, 63); memcpy(o->sub, q + 0x44, 127); memcpy(o->detail, q + 0xC4, 511); memcpy(o->icon, q + 0x2C4, 63); memcpy(o->t, q + 0x30C, 12);
    } else {
        snprintf(o->title, sizeof o->title, "%s", empty && empty[0] ? (const char *)(uintptr_t)empty[0] : "새 저장 데이터");
        if (empty && empty[1]) snprintf(o->icon, sizeof o->icon, "%s", (const char *)(uintptr_t)empty[1]);
    }
    korean(o->title, sizeof o->title); korean(o->sub, sizeof o->sub); korean(o->detail, sizeof o->detail);
}
static void list_open(const uint32_t *p)
{
    const uint32_t *e = p ? (const uint32_t *)(uintptr_t)p[0] : NULL;
    int newest = -1, asked = -1;
    g_rows = g_at = g_top = g_info = 0;
    for (uint32_t i = 0; e && i < p[1] && g_rows < MOST; i++) {
        const int n = g_rows;
        slot_read(&g_row[n], e[4 * i], (const uint32_t *)(uintptr_t)e[4 * i + 3]);
        if (!g_row[n].there && !e[4 * i + 3]) continue;   /* the game wants no row for an empty one */
        g_rows++;
        if (p[2] == 8 && p[3] == g_row[n].slot) asked = n;
        if (!g_row[n].there) continue;
        int newer = newest < 0;
        for (int k = 0; !newer && k < 6; k++) { if (g_row[n].t[k] < g_row[newest].t[k]) break; newer = g_row[n].t[k] > g_row[newest].t[k]; }
        if (newer) newest = n;
    }
    g_at = asked >= 0 ? asked : newest >= 0 ? newest : 0;
    g_top = g_at < SEEN ? 0 : g_at - SEEN / 2;
    if (p && p[4]) { snprintf(g_title, sizeof g_title, "%s", (const char *)(uintptr_t)p[4]); korean(g_title, sizeof g_title); }
    LOG("list to %s: %d of %u slots, at %u\n", purpose("save", "load", "delete"), g_rows, p ? p[1] : 0, g_rows ? g_row[g_at].slot : 0);
}
static void system_message(uint32_t type, uint32_t value)
{
    const char *s = "";
    g_buttons = OK_ONLY;
    switch (type) {
    case 1: s = "저장 데이터가 없습니다."; break;
    case 2: s = purpose("데이터를 저장하시겠습니까?", "이 저장 데이터를 불러오시겠습니까?", "이 저장 데이터를 삭제하시겠습니까?"); g_buttons = YES_NO; g_yes = g_purpose != DELETE; break;
    case 3: s = "이 저장 데이터를 덮어쓰시겠습니까?"; g_buttons = YES_NO; g_yes = 0; break;
    case 4: case 9: snprintf(g_say, sizeof g_say, "저장하지 못했습니다.\n메모리 카드의 빈 용량이 부족합니다. %u KB 이상의 빈 용량이 필요합니다.", value); return;
    case 5: s = g_mode == PROGRESS ? purpose("저장중입니다...", "불러오기 중입니다...", "잠시 기다려 주십시오...")
        : purpose("저장중입니다...\n전원을 끄거나 애플리케이션을 종료하지 마십시오.", "불러오기 중입니다...", "잠시 기다려 주십시오..."); g_buttons = NONE; break;
    case 6: s = purpose("저장했습니다.", "불러오기를 완료했습니다.", "삭제했습니다."); break;
    case 7: s = purpose("저장을 취소하시겠습니까?", "불러오기를 취소하시겠습니까?", "삭제를 취소하시겠습니까?"); g_buttons = YES_NO; g_yes = 1; break;
    case 8: s = "파일이 손상되어 있습니다."; break;
    default: LOG("system message %u is not known\n", type); s = "계속하려면 확인을 누르세요."; break;
    }
    snprintf(g_say, sizeof g_say, "%s", s);
}
static void step(const uint32_t *p)
{
    g_mode = p[20]; g_purpose = p[21];
    const uint32_t *b = g_mode >= FIXED && g_mode <= PROGRESS ? (const uint32_t *)(uintptr_t)p[21 + g_mode] : NULL;
    g_status = g_waiting = g_dirty = 1; g_cancelled = g_button = g_percent = 0; g_yes = 1; g_buttons = OK_ONLY; g_say[0] = 0;
    g_was = ~0u;   /* what is held now was not meant for this step */
    snprintf(g_title, sizeof g_title, "%s", purpose("저장", "불러오기", "삭제"));
    if (!b) { LOG("mode %d without its block: ended\n", g_mode); end_step(0, 0); return; }
    if (g_mode == FIXED) { g_slot = b[0]; end_step(0, 0); return; }
    if (g_mode == LIST) { list_open(b); return; }
    if (g_mode == MESSAGE) {
        g_buttons = b[0] <= CANCEL ? b[0] : OK_ONLY; g_yes = g_buttons != YES_NO; g_slot = b[2];
        snprintf(g_say, sizeof g_say, "%s", b[1] ? (const char *)(uintptr_t)b[1] : "");
    } else if (g_mode == SYSTEM) { g_slot = b[2]; system_message(b[0], b[1]); }
    else if (g_mode == FAULT) { g_slot = b[1]; snprintf(g_say, sizeof g_say, "%s\n(0x%08X)", purpose("저장하지 못했습니다.", "불러오지 못했습니다.", "삭제하지 못했습니다."), b[0]); }
    else { g_slot = b[3]; system_message(5, 0); if (b[2]) snprintf(g_say, sizeof g_say, "%s", (const char *)(uintptr_t)b[2]); g_buttons = NONE; }
    static const int at[] = {[MESSAGE] = 2, [SYSTEM] = 2, [FAULT] = 1, [PROGRESS] = 3};   /* where each block has its slot; the empty slot's looks three on */
    slot_read(&g_card, g_slot, (const uint32_t *)(uintptr_t)b[at[g_mode] + 3]);
    korean(g_say, sizeof g_say);
    LOG("slot %u: %s\n", g_slot, g_say);
}

int savedlg_init(const uint32_t *p)
{
    if (!p) return EMPTY;
    hle_show_dialog("save", p, 32);
    pthread_mutex_lock(&g_lock);
    const int r = g_status ? BUSY : 0;
    if (!r) step(p);
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_continue(const uint32_t *p)
{
    if (!p) return EMPTY;
    hle_show_dialog("save, next step", p, 32);
    pthread_mutex_lock(&g_lock);
    const int r = g_status != 1 ? NOT_RUNNING : g_waiting ? NOT_FINISHED : 0;
    if (!r) step(p);
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_finish(const void *unused)
{
    (void)unused;
    pthread_mutex_lock(&g_lock);
    const int r = g_status != 1 ? NOT_RUNNING : g_waiting ? NOT_FINISHED : 0;
    if (!r) g_status = 2;
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_term(void)
{
    pthread_mutex_lock(&g_lock);
    const int r = !g_status ? NOT_IN_USE : g_status != 2 ? NOT_FINISHED : 0;
    if (!r) g_status = 0;
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_abort(void)
{
    pthread_mutex_lock(&g_lock);
    const int r = g_status ? 0 : NOT_IN_USE;
    if (!r) { end_step(2, 0); g_status = 2; }
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_subclose(void)
{
    pthread_mutex_lock(&g_lock);
    const int r = g_status == 1 && g_waiting ? 0 : NOT_RUNNING;
    if (!r) end_step(0, 0);
    pthread_mutex_unlock(&g_lock);
    return r;
}
int savedlg_bar(int target, uint32_t more)
{
    (void)target;
    pthread_mutex_lock(&g_lock);
    const int to = more > 100 || g_percent + (int)more > 100 ? 100 : g_percent + (int)more;
    if (to != g_percent) { g_percent = to; g_dirty = 1; }
    pthread_mutex_unlock(&g_lock);
    return 0;
}
int savedlg_status(void)
{
    uint8_t pad[0x20];
    if (g_status == 1 && g_waiting) { ctrl_read(pad, 1, 1); video_refresh_if_idle(100); }   /* in case the game itself waits with both */
    return g_status;
}
int savedlg_substatus(void) { return g_status != 1 ? 0 : g_waiting ? 1 : 2; }
int savedlg_result(int32_t *r)
{
    if (!r) return EMPTY;
    pthread_mutex_lock(&g_lock);
    const int bad = !g_status || (g_status == 1 && g_waiting) ? NOT_FINISHED : 0;
    if (!bad) {
        r[0] = g_mode; r[1] = g_cancelled; r[2] = g_button; r[3] = (int32_t)g_slot;
        uint32_t *info = (uint32_t *)(uintptr_t)(uint32_t)r[4];
        if (info) {
            uint8_t q[PARAM] = {0};
            info[0] = (uint32_t)z3_slot_param(g_slot, q);
            if (info[1]) memcpy((void *)(uintptr_t)info[1], q, PARAM);
        }
    }
    pthread_mutex_unlock(&g_lock);
    return bad;
}

static void move(int by)
{
    if (!g_rows) return;
    const int to = g_at + by;
    /* One step goes round, a page stops at the ends. */
    g_at = by == 1 || by == -1 ? (to + g_rows) % g_rows : to < 0 ? 0 : to >= g_rows ? g_rows - 1 : to;
    if (g_at < g_top) g_top = g_at;
    if (g_at >= g_top + SEEN) g_top = g_at - SEEN + 1;
    g_dirty = 1;
}
/* Each look at the pad, the buttons as video.c has them. Nonzero: the game does not get them. */
int savedlg_input(uint32_t buttons, int ly)
{
    static long again;
    pthread_mutex_lock(&g_lock);
    if (g_status != 1 || !g_waiting) {
        const int mine = g_status == 1 || g_swallow;
        if (!buttons) g_swallow = 0;   /* the button that answered is still held */
        pthread_mutex_unlock(&g_lock);
        return mine;
    }
    if (ly < 40) buttons |= UP;
    if (ly > 215) buttons |= DOWN;
    uint32_t pressed = buttons & ~g_was;
    const long now = now_ms();
    if (pressed) again = now + 350;
    else if (buttons & (UP | DOWN | LEFT | RIGHT | L1 | R1) && g_was != ~0u && now >= again) { pressed = buttons & (UP | DOWN | LEFT | RIGHT | L1 | R1); again = now + 70; }
    g_was = g_was == ~0u && buttons ? ~0u : buttons;
    if (g_mode == LIST && g_info) { if (pressed & (CIRCLE | CROSS | TRIANGLE)) { g_info = 0; g_dirty = 1; } }
    else if (g_mode == LIST) {
        if (pressed & TRIANGLE && g_rows && g_row[g_at].there) { g_info = g_dirty = 1; pressed = 0; }
        if (pressed & UP) move(-1);
        if (pressed & DOWN) move(1);
        if (pressed & (LEFT | L1)) move(-SEEN);
        if (pressed & (RIGHT | R1)) move(SEEN);
        if (pressed & CIRCLE && g_rows) { g_slot = g_row[g_at].slot; LOG("slot %u chosen\n", g_slot); end_step(0, 1); }
        else if (pressed & (CROSS | CIRCLE)) { LOG("cancelled\n"); g_slot = ~0u; end_step(1, 0); }
    } else if (g_buttons != NONE) {
        const int two = g_buttons == YES_NO || g_buttons == OK_CANCEL;
        if (two && pressed & (LEFT | RIGHT | UP | DOWN)) { g_yes = !g_yes; g_dirty = 1; }
        if (pressed & (CIRCLE | CROSS)) {
            const int yes = !two ? g_buttons != CANCEL : pressed & CIRCLE ? g_yes : 0;
            if (yes) end_step(0, 1); else if (g_buttons == YES_NO) end_step(0, 2); else end_step(1, 0);
            LOG("answered %s\n", yes ? "yes" : "no");
        }
    }
    pthread_mutex_unlock(&g_lock);
    return 1;
}

/* A slot's picture (PNG, 8 bits a channel, not interlaced), made ow x oh, RGBA; NULL when there is none to be had. */
static const uint8_t *picture(const char *path, int ow, int oh)
{
    static struct { char path[128]; int w, h, ok; uint8_t *px; } kept[6];
    static int next;
    if (!path[0]) return NULL;
    for (int i = 0; i < 6; i++) if (!strcmp(kept[i].path, path) && kept[i].w == ow && kept[i].h == oh) return kept[i].ok ? kept[i].px : NULL;
    const int me = next++ % 6;
    snprintf(kept[me].path, sizeof kept[me].path, "%s", path);
    kept[me].w = ow; kept[me].h = oh; kept[me].ok = 0;
    free(kept[me].px); kept[me].px = malloc((size_t)ow * oh * 4);
    char host[1024];
    FILE *f = hle_map_path(path, host, sizeof host) ? NULL : fopen(host, "rb");
    uint8_t h[33], *z = NULL, *raw = NULL;
    uint32_t w = 0, hh = 0, n = 0, len, bytes = 0;
    if (f && fread(h, 1, 33, f) == 33 && !memcmp(h, "\x89PNG\r\n\x1a\n", 8)) {
        w = h[18] << 8 | h[19]; hh = h[22] << 8 | h[23];
        bytes = h[24] != 8 || h[28] || h[16] || h[17] || h[20] || h[21] ? 0 : h[25] == 2 ? 3 : h[25] == 6 ? 4 : 0;
    }
    if (bytes && w && hh && w <= 1024 && hh <= 1024 && kept[me].px && (z = malloc(4 << 20)) && (raw = malloc((size_t)(w * bytes + 1) * hh))) {
        while (fread(h, 1, 8, f) == 8) {
            len = (uint32_t)h[0] << 24 | h[1] << 16 | h[2] << 8 | h[3];
            if (memcmp(h + 4, "IDAT", 4)) { if (!memcmp(h + 4, "IEND", 4) || len > 1 << 24 || fseek(f, (long)len + 4, SEEK_CUR)) break; continue; }
            if (len > (4u << 20) - n || fread(z + n, 1, len, f) != len || fseek(f, 4, SEEK_CUR)) break;
            n += len;
        }
        uLongf got = (uLongf)(w * bytes + 1) * hh;
        const uLongf want = got;
        const uint32_t row = w * bytes;
        if (uncompress(raw, &got, z, n) == Z_OK && got == want) {
            for (uint32_t y = 0; y < hh; y++) {
                uint8_t *p = raw + y * (row + 1) + 1;
                const uint8_t *up = y ? p - row - 1 : NULL;
                for (uint32_t x = 0; x < row; x++) {
                    const int a = x >= bytes ? p[x - bytes] : 0, b = up ? up[x] : 0, c = up && x >= bytes ? up[x - bytes] : 0;
                    int add = 0;
                    switch (p[-1]) {
                    case 1: add = a; break;
                    case 2: add = b; break;
                    case 3: add = (a + b) / 2; break;
                    case 4: { const int pa = abs(b - c), pb = abs(a - c), pc = abs(a + b - 2 * c); add = pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
                    }
                    p[x] = (uint8_t)(p[x] + add);
                }
            }
            for (int y = 0; y < oh; y++) for (int x = 0; x < ow; x++) {   /* the mean of what each point covers */
                const uint32_t x0 = x * w / ow, y0 = y * hh / oh;
                uint32_t x1 = ((x + 1) * w + ow - 1) / ow, y1 = ((y + 1) * hh + oh - 1) / oh, sum[4] = {0}, count = 0;
                for (uint32_t v = y0; v < y1; v++) for (uint32_t u = x0; u < x1; u++, count++)
                    for (uint32_t k = 0; k < 4; k++) sum[k] += k < bytes ? raw[v * (row + 1) + 1 + u * bytes + k] : 255;
                for (int k = 0; k < 4; k++) kept[me].px[(y * ow + x) * 4 + k] = (uint8_t)(sum[k] / count);
            }
            kept[me].ok = 1;
        }
    }
    if (!kept[me].ok) LOG("no picture from %s\n", path);
    free(z); free(raw); if (f) fclose(f);
    return kept[me].ok ? kept[me].px : NULL;
}

/* Below, places and sizes are the Vita's; U makes them the panel's. */
static uint8_t *g_px;
static int g_w, g_h;
#define U(v) (((v) * g_w + VW / 2) / VW)
static void box(int x, int y, int w, int h, float r, uint32_t rgb, int alpha) { ui_box(g_px, g_w, U(x), U(y), U(x + w) - U(x), U(y + h) - U(y), r * g_w / VW, rgb, alpha); }
static void plain(int x, int y, int w, int h, uint32_t rgb, int alpha)   /* the same without corners, cut at the edges */
{
    const int x1 = U(x + w) < g_w ? U(x + w) : g_w, y1 = U(y + h) < g_h ? U(y + h) : g_h;
    for (int j = U(y); j < y1; j++) for (int i = U(x); i < x1; i++) {
        uint8_t *q = g_px + (j * g_w + i) * 4;
        const int under = q[3] * (255 - alpha) / 255, all = alpha + under;
        if (!all) continue;
        for (int k = 0; k < 3; k++) q[k] = (uint8_t)(((rgb >> (16 - 8 * k) & 255) * alpha + q[k] * under) / all);
        q[3] = (uint8_t)all;
    }
}
/* A value between the points of a measured curve. */
typedef struct { short at; uint8_t v[3]; } Point;
static void curve(const Point *p, int n, float at, float *out)
{
    int i = 0;
    while (i < n - 2 && at > p[i + 1].at) i++;
    float t = (at - p[i].at) / (p[i + 1].at - p[i].at);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    for (int k = 0; k < 3; k++) out[k] = p[i].v[k] + (p[i + 1].v[k] - p[i].v[k]) * t;
}
#define CURVE(p, at, out) curve(p, sizeof p / sizeof *p, at, out)
#define G1(at, v) {at, {v, v, v}}
static uint8_t byte(float v) { return v <= 0 ? 0 : v >= 255 ? 255 : (uint8_t)(v + 0.5f); }
/* The light on a row: grey, or the cyan glow of the chosen one. It lies on the picture too. */
static void glow(int y, int chosen)
{
    static const Point grey[] = {G1(0, 52), G1(1, 33), G1(4, 31), G1(10, 25), G1(20, 18), G1(30, 13), G1(31, 4), G1(45, 4), G1(90, 8)};
    static const Point side[] = {G1(40, 0), G1(60, 6), G1(100, 13), G1(140, 24), G1(320, 77), G1(500, 77), G1(600, 64), G1(700, 42), G1(740, 33), G1(820, 17), G1(850, 11), G1(900, 4), G1(920, 0)};
    static const Point cyan[] = {{0, {78, 234, 249}}, {1, {13, 218, 245}}, {4, {20, 199, 255}}, {10, {20, 155, 200}}, {20, {15, 100, 129}}, {30, {13, 80, 103}}, {31, {5, 70, 92}}, {45, {5, 70, 92}},
        {64, {10, 78, 100}}, {74, {10, 113, 150}}, {80, {8, 149, 196}}, {84, {9, 174, 231}}, {88, {0, 209, 240}}, {90, {67, 230, 249}}};
    static const Point wide[] = {G1(38, 0), G1(60, 17), G1(80, 35), G1(100, 60), G1(120, 87), G1(140, 118), G1(320, 234), G1(500, 234), G1(740, 215), G1(820, 111), G1(850, 68), G1(880, 32), G1(900, 16), G1(940, 0)};
    for (int i = 0; i < g_w; i++) {
        const float x = (i + 0.5f) * VW / g_w, bend = (x - 480) / 480 * ((x - 480) / 480) * 7;
        float along[3];
        if (chosen) CURVE(wide, x, along); else CURVE(side, x, along);
        const float much = along[0] / (chosen ? 215 : 33);
        for (int j = U(y); j < U(y + ROW) && j < g_h; j++) {
            float off = (j - U(y) + 0.3f) * VW / g_w, light[3];
            if (off < 45) off += off > 31 - bend && off < 31 ? 31 - off : 0;   /* the edge of the shine is bent */
            if (chosen) CURVE(cyan, off, light); else CURVE(grey, off, light);
            uint8_t *q = g_px + (j * g_w + i) * 4;
            for (int k = 0; k < 3; k++) q[k] = byte(q[k] * (chosen ? 0.72f : 1) + light[k] * much * (q[3] == 254 ? 0.6f : 1));   /* 254: a picture is there */
            q[3] = 255;
        }
    }
}
static void icon(const char *path, int x, int y, int row)
{
    const int w = U(PIC_W), h = U(PIC_H);
    const uint8_t *p = picture(path, w, h);
    if (!p && row)   /* the system's own sign for a new one */
        for (int j = U(y + 32); j < U(y + 58); j++) for (int i = U(x + 67); i < U(x + 93); i++) {
            const int u = i - U(x + 80), v = j - U(y + 45), arm = U(4);
            if (abs(u) > arm && abs(v) > arm) continue;
            uint8_t *q = g_px + (j * g_w + i) * 4; q[0] = q[1] = q[2] = (uint8_t)(168 - v * 3); q[3] = 255;
        }
    for (int j = 0; p && j < h && U(y) + j < g_h; j++) for (int i = 0; i < w; i++) {
        uint8_t *q = g_px + ((U(y) + j) * g_w + U(x) + i) * 4;
        memcpy(q, p + (j * w + i) * 4, 3); q[3] = row ? 254 : 255;
    }
}
/* The bytes of s that go in one line of room panel points; a line end stops it. */
static int fit(const char *s, int size, int room, char *out, size_t max)
{
    size_t n = 0;
    out[0] = 0;
    while (s[n] && s[n] != '\n' && s[n] != '\r') {
        size_t m = n + 1;
        while ((s[m] & 0xC0) == 0x80) m++;
        if (m >= max) break;
        memcpy(out + n, s + n, m - n); out[m] = 0;
        if (ui_wide(size, out) > room) { out[n] = 0; break; }
        n = m;
    }
    return (int)n;
}
/* One line, y its top; cut with an ellipsis where the room ends. */
static void put(int x, int y, int size, int room, const char *s, uint32_t rgb)
{
    char t[256];
    const int px = U(size), wide = U(room), n = fit(s, px, wide, t, sizeof t - 4);
    if (s[n] && s[n] != '\n' && s[n] != '\r') { fit(s, px, wide - ui_wide(px, "…"), t, sizeof t - 4); strcat(t, "…"); }
    for (int k = 0; k < 2; k++) ui_text(g_px, g_w, g_h, U(x), U(y) + px * 9 / 10, px, t, rgb);   /* twice: the console's letters are heavier */
}
static void centred(int x, int y, int size, const char *s, uint32_t rgb) { const int px = U(size); for (int k = 0; k < 2; k++) ui_text(g_px, g_w, g_h, U(x) - ui_wide(px, s) / 2, U(y) + px * 9 / 10, px, s, rgb); }
/* Several lines, broken at a space where there is one. */
static void lines(int x, int y, int size, int gap, int room, int most, const char *s, uint32_t rgb, int middle)
{
    char t[256];
    for (int i = 0; i < most && *s; i++, y += gap) {
        int n = fit(s, U(size), U(room), t, sizeof t);
        if (s[n] && s[n] != '\n' && s[n] != '\r' && s[n] != ' ') { int k = n; while (k > n / 2 && s[k - 1] != ' ') k--; if (k > n / 2) { n = k; t[n] = 0; } }
        if (middle) centred(x + room / 2, y, size, t, rgb); else put(x, y, size, room, t, rgb);
        s += n;
        if (*s == '\r') s++;
        if (*s == '\n') s++; else while (*s == ' ') s++;
        if (!n && *s && s[-1] != '\n') s++;
    }
}
static void when(const Slot *o, char *s, size_t n) { snprintf(s, n, "%u/%u/%u  %u:%02u", o->t[0], o->t[1], o->t[2], o->t[3], o->t[4]); }
/* A piece of dark glass: light by the height from its top, rounded; its shine ends in a bent edge at step. */
static void glass(int x, int y, int w, int h, float r, const Point *p, int n)
{
    const float rr = r * g_w / VW, bw = U(x + w) - U(x), bh = U(y + h) - U(y);
    for (int j = 0; j < bh; j++) for (int i = 0; i < bw; i++) {
        const float dx = fabsf(i + 0.5f - bw / 2) - (bw / 2 - rr), dy = fabsf(j + 0.5f - bh / 2) - (bh / 2 - rr);
        const float far = hypotf(dx > 0 ? dx : 0, dy > 0 ? dy : 0) - rr + 0.5f;
        if (dx > 0 && dy > 0 ? far >= 1 : 0) continue;
        const float cover = dx > 0 && dy > 0 && far > 0 ? 1 - far : 1;
        const float end = fminf(i + 0.5f, bw - i - 0.5f) * VW / g_w, bend = end < 26 ? (26 - end) * 0.25f : 0;
        float off = (j + 0.3f) * VW / g_w, light[3];
        if (off > 19 - bend && off < 19) off = 19;
        curve(p, n, off, light);
        uint8_t *q = g_px + ((U(y) + j) * g_w + U(x) + i) * 4;
        for (int k = 0; k < 3; k++) q[k] = byte(q[k] * (1 - cover) + light[k] * cover);
        q[3] = 255;
    }
}
static void stroke(float ax, float ay, float bx, float by, float thick, uint8_t v)   /* round ends; in the Vita's points */
{
    const float z = (float)g_w / VW;
    ax *= z; ay *= z; bx *= z; by *= z; thick *= z / 2;
    for (int j = (int)(fminf(ay, by) - thick - 1); j <= fmaxf(ay, by) + thick + 1; j++) for (int i = (int)(fminf(ax, bx) - thick - 1); i <= fmaxf(ax, bx) + thick + 1; i++) {
        if (i < 0 || j < 0 || i >= g_w || j >= g_h) continue;
        const float vx = bx - ax, vy = by - ay, l = vx * vx + vy * vy, px = i + 0.5f - ax, py = j + 0.5f - ay;
        float t = l > 0 ? (px * vx + py * vy) / l : 0;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        const float a = thick + 0.5f - hypotf(px - t * vx, py - t * vy);
        if (a <= 0) continue;
        uint8_t *q = g_px + (j * g_w + i) * 4;
        for (int k = 0; k < 3; k++) q[k] = byte(q[k] + (v - q[k]) * (a > 1 ? 1 : a));
    }
}
static const Point k_small[] = {G1(0, 35), G1(1, 91), G1(2, 126), G1(4, 108), G1(6, 94), G1(8, 81), G1(10, 62), G1(18, 40), G1(19, 9), G1(30, 9), G1(38, 25), G1(44, 34)};
static void draw_info(void)
{
    const Slot *o = &g_row[g_at];
    char s[64];
    icon(o->icon, 100, 112, 0);
    put(292, 142, 30, 620, o->title, WHITE);
    when(o, s, sizeof s);
    put(100, 222, 25, 200, "갱신일", WHITE); put(324, 222, 25, 600, s, WHITE);
    put(100, 268, 25, 200, "상세", WHITE); lines(324, 268, 25, 36, 600, 6, o->detail[0] ? o->detail : o->sub, WHITE, 0);
    glass(10, 488, 64, 44, 8, k_small, sizeof k_small / sizeof *k_small);
    stroke(36, 500, 26, 510, 5, 215); stroke(26, 510, 36, 520, 5, 215); stroke(54, 500, 44, 510, 5, 215); stroke(44, 510, 54, 520, 5, 215);
}
static void draw_list(void)
{
    char s[64];
    plain(0, 0, VW, VH + 2, 0x000000, 255);
    centred(VW / 2, 54, 33, g_title, WHITE);
    if (g_info) { draw_info(); return; }
    glass(10, 42, 44, 44, 9, k_small, sizeof k_small / sizeof *k_small);
    stroke(22, 54, 42, 74, 7, 215); stroke(42, 54, 22, 74, 7, 215);
    if (!g_rows) centred(VW / 2, 256, 30, "저장 데이터가 없습니다.", WHITE);
    for (int i = 0; i < SEEN && g_top + i < g_rows; i++) {
        const Slot *o = &g_row[g_top + i];
        const int y = TOP + ROW * i;
        if (o->there || o->icon[0]) icon(o->icon, 150, y, 1);
        glow(y, g_top + i == g_at);
        if (!o->there) { if (!o->icon[0] || !picture(o->icon, U(PIC_W), U(PIC_H))) icon("", 150, y, 1); put(332, y + 31, 30, 598, o->title, WHITE); continue; }
        when(o, s, sizeof s);
        put(332, y + 4, 30, 400, o->title, WHITE); put(332, y + 37, 23, 400, s, WHITE); put(332, y + 62, 23, 400, o->sub, WHITE);
        glass(765, y + 23, 44, 44, 22, k_small, sizeof k_small / sizeof *k_small);
        stroke(787, y + 34, 787, y + 34.5f, 7, 205); stroke(787, y + 43, 787, y + 55, 6, 205); stroke(783, y + 43, 787, y + 43, 3, 205); stroke(782, y + 56, 792, y + 56, 3, 205);
    }
}
static void button(int x, int w, int me, const char *name)
{
    static const Point dark[] = {G1(0, 64), {1, {156, 157, 159}}, {3, {131, 132, 134}}, {5, {126, 127, 130}}, {7, {114, 116, 119}}, {9, {103, 105, 108}}, {11, {92, 94, 97}}, {13, {77, 79, 83}}, {15, {70, 72, 76}}, {18, {57, 60, 64}},
        {19, {39, 42, 46}}, {25, {39, 42, 46}}, {33, {45, 48, 52}}, {39, {53, 56, 60}}, {42, {65, 68, 72}}, {46, {66, 69, 73}}};
    static const Point blue[] = {{0, {86, 157, 179}}, {18, {61, 120, 143}}, {19, {39, 95, 118}}, {30, {41, 97, 121}}, {46, {39, 113, 138}}};
    box(x + 2, 425, w + 2, 47, 9, 0x191B1F, 200);
    if (me) { box(x - 6, 416, w + 12, 58, 13, 0x003543, 255); box(x - 5, 417, w + 10, 56, 12, 0x43D2E6, 255); glass(x, 422, w, 46, 8, blue, sizeof blue / sizeof *blue); }
    else glass(x, 422, w, 46, 8, dark, sizeof dark / sizeof *dark);
    centred(x + w / 2, 430, 28, name, WHITE);
}
static void draw_card(void)
{
    static const Point lime[] = {{0, {192, 236, 72}}, {2, {189, 251, 54}}, {5, {158, 229, 59}}, {7, {113, 186, 25}}, {10, {132, 202, 27}}, {13, {156, 205, 69}}};
    char s[64];
    plain(0, 0, VW, VH + 2, 0x000000, 215);
    box(100, 52, 760, 440, 11, 0x1D1E1F, 255); box(102, 54, 756, 436, 10, 0x1F2125, 255); box(104, 56, 752, 432, 8, CARD, 255);
    icon(g_card.icon, 148, 86, 0);
    if (g_card.there) { when(&g_card, s, sizeof s); put(328, 88, 28, 500, g_card.title, WHITE); put(328, 121, 23, 500, s, WHITE); put(328, 147, 23, 500, g_card.sub, WHITE); }
    else put(328, 117, 28, 500, g_card.title, WHITE);
    plain(132, 186, 696, 2, WHITE, 45);
    lines(155, strlen(g_say) > 120 ? 210 : g_mode == PROGRESS ? 270 : strchr(g_say, '\n') ? 264 : 284, strlen(g_say) > 120 ? 25 : 28, strlen(g_say) > 120 ? 34 : 40, 650, 6, g_say, WHITE, 1);
    if (g_mode == PROGRESS) {
        box(195, 336, 570, 13, 6, 0x15171A, 255);
        if (g_percent) glass(195, 336, 13 + 557 * g_percent / 100, 13, 6, lime, sizeof lime / sizeof *lime);
        snprintf(s, sizeof s, "%d%%", g_percent);
        centred(VW / 2, 360, 25, s, WHITE);
    }
    if (g_buttons == YES_NO || g_buttons == OK_CANCEL) { button(150, 310, !g_yes, g_buttons == YES_NO ? "아니요" : "취소"); button(500, 310, g_yes, g_buttons == YES_NO ? "예" : "OK"); }
    else if (g_buttons != NONE) button(320, 320, 1, g_buttons == CANCEL ? "취소" : "OK");
}
/* What to lay over the panel, as settings_picture gives it: just over the game's picture. */
const uint8_t *savedlg_picture(int sw, int sh, int *x, int *y, int *w, int *h, int *dirty)
{
    *dirty = 0;
    pthread_mutex_lock(&g_lock);
    int on = g_status == 1 && g_waiting;
    if (on) {
        const int wide = sw * VH / VW > sh ? sh * VW / VH : sw, tall = wide * VH / VW;   /* as video.c places the picture */
        if (wide != g_w || !g_px) { free(g_px); g_px = malloc((size_t)wide * tall * 4); g_w = wide; g_h = tall; g_dirty = 1; }
        on = g_px != NULL;
        *w = g_w; *h = g_h; *x = (sw - g_w) / 2; *y = (sh - g_h) / 2;
        if (on && g_dirty) {
            g_dirty = 0; *dirty = 1;
            memset(g_px, 0, (size_t)g_w * g_h * 4);
            if (g_mode == LIST) draw_list(); else draw_card();
        }
    }
    pthread_mutex_unlock(&g_lock);
    return on ? g_px : NULL;
}
