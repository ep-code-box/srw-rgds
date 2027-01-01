/* The port's own settings over the game picture, as in the PS2 port (ps2_overlay.cpp): the button beside the RG logo
 * (DCRT_MENU_KEY=309; without such a button, the left stick click) opens a small menu, up and down choose, left, right and A
 * change, B closes. Screenshots and films are made in capture.c. A frame rate counter goes below the picture. DCRT_OPTIONS_FILE keeps the settings, for all the games;
 * without it nothing here runs. video.c calls it with its lock held. */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include "osk.h"
#include "zoom.h"

enum { FPS, CLOCK, FRAME, SHARP, SHOT, FILM, REPORT, ROWS, SAVED = SHOT };   /* the first four are kept in the file */
static const struct { const char *key, *label; } k_row[ROWS] = {{"fps", "FPS 표시"}, {"clock", "성능"}, {"frame", "비타 테두리"}, {"sharp", "확대 선명하게"}, {NULL, "스크린샷"}, {NULL, "동영상 녹화"}, {NULL, "깨진 화면 기록"}};
static const char *const k_clock[3] = {"최고", "균형", "절전"}, *const k_profile[3] = {"performance", "balanced", "powersave"};
enum { L3 = 0x0002, UP = 0x0010, RIGHT = 0x0020, DOWN = 0x0040, LEFT = 0x0080, CIRCLE = 0x2000, CROSS = 0x4000 };   /* the Vita's buttons */
enum { SIZE = 17, ROW_H = 44, TOP = 54, BOX_W = 420, BOX_H = TOP + ROW_H * ROWS + 44, FPS_W = 60, FPS_H = 18, REC_W = 64, BAR_W = 640, BAR_H = 59 };
enum { PANEL = 0x15171C, LINE = 0x2A2E37, WHITE = 0xF4F5F7, GREY = 0x9AA1AE, GOLD = 0xF5B83D, DARK = 0x1A1408 };

static const char *g_file;
static int g_value[SAVED] = {0, 2, 1, 1}, g_at, g_open, g_capture, g_dirty = 1;
static int g_dev[8], g_devs, g_code;
static int g_shot, g_film;   /* asked for; wanted, and going since g_film_at */
static struct timespec g_film_at;

int utf8_text(const char *s, uint16_t *out, int max)   /* what pvf_ui_text takes; also for video_toast */
{
    int n = 0;
    for (const uint8_t *p = (const uint8_t *)s; *p && n < max; n++) {
        uint32_t c = *p++;
        const int more = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
        if (more) c &= 0x3F >> more;
        for (int i = 0; i < more && (*p & 0xC0) == 0x80; i++) c = c << 6 | (*p++ & 0x3F);
        out[n] = c > 0xFFFF ? '?' : (uint16_t)c;
    }
    return n;
}

static void load(void)
{
    char line[64];
    FILE *f = fopen(g_file, "r");
    while (f && fgets(line, sizeof line, f))
        for (int i = 0; i < SAVED; i++) {
            const size_t n = strlen(k_row[i].key);
            const int v = strncmp(line, k_row[i].key, n) || line[n] != '=' ? -1 : line[n + 1] - '0';
            if (v >= 0 && v < (i == CLOCK ? 3 : 2)) g_value[i] = v;
        }
    if (f) fclose(f);
}
static void save(void)
{
    char next[512];
    snprintf(next, sizeof next, "%s.new", g_file);
    FILE *f = fopen(next, "w");
    if (!f) return;
    for (int i = 0; i < SAVED; i++) fprintf(f, "%s=%d\n", k_row[i].key, g_value[i]);
    if (fclose(f) == 0) rename(next, g_file);
}
/* The system's own clock profiles; play.sh sets the one the file names as the game starts. */
static pthread_mutex_t g_clock_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_want, g_busy;   /* one thread at a time, so the last one chosen is the one in force */
static void *clocks(void *unused)
{
    (void)unused;
    for (int done = -1;;) {
        usleep(300 * 1000);   /* a passing choice is not meant */
        pthread_mutex_lock(&g_clock_lock);
        const int want = g_want;
        if (want == done) g_busy = 0;
        pthread_mutex_unlock(&g_clock_lock);
        if (want == done) return NULL;
        char cmd[64];
        snprintf(cmd, sizeof cmd, "banana-perf %s", k_profile[want]);
        const int r = system(cmd);
        fprintf(stderr, "[settings] %s: %d\n", cmd, r);
        done = want;
    }
}
static void set_clocks(int want)
{
    pthread_t t;
    pthread_mutex_lock(&g_clock_lock);
    g_want = want;
    if (!g_busy && !pthread_create(&t, NULL, clocks, NULL)) { pthread_detach(t); g_busy = 1; }
    pthread_mutex_unlock(&g_clock_lock);
}

static int start(void)
{
    static int on = -1;
    if (on >= 0) return on;
    g_file = getenv("DCRT_OPTIONS_FILE");
    if (!g_file || !*g_file) return on = 0;
    load();
    const char *key = getenv("DCRT_MENU_KEY");
    g_code = key ? atoi(key) : 0;
    DIR *d = g_code > 0 && g_code <= KEY_MAX ? opendir("/dev/input") : NULL;
    for (struct dirent *e; d && g_devs < 8 && (e = readdir(d));) {
        char path[300];
        uint8_t has[KEY_MAX / 8 + 1] = {0};
        if (strncmp(e->d_name, "event", 5)) continue;
        snprintf(path, sizeof path, "/dev/input/%s", e->d_name);
        const int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof has), has) >= 0 && has[g_code / 8] >> (g_code % 8) & 1) g_dev[g_devs++] = fd;
        else close(fd);
    }
    if (d) closedir(d);
    fprintf(stderr, "[settings] fps %d, clocks %s; menu button: key %d on %d device(s)%s\n", g_value[FPS], k_profile[g_value[CLOCK]], g_code, g_devs, g_devs ? "" : ", so L3");
    return on = 1;
}
static int menu_key(uint32_t pressed)
{
    if (!g_devs) return pressed & L3 ? 1 : 0;
    int down = 0;
    struct timeval now;
    gettimeofday(&now, NULL);
    for (int i = 0; i < g_devs; i++)
        for (struct input_event e; read(g_dev[i], &e, sizeof e) == (ssize_t)sizeof e;)
            /* One from before a pause (the system stops the game for its own menu) is no longer meant. */
            if (e.type == EV_KEY && e.code == g_code && e.value == 1 && llabs((long long)now.tv_sec - (long long)e.input_event_sec) <= 1) down = !down;
    return down;
}

/* Each look at the pad. Nonzero: the game does not get it, the menu is open or a button that closed it is still held. */
int settings_input(uint32_t buttons)
{
    static uint32_t was;
    if (!start()) return 0;
    const uint32_t pressed = buttons & ~was;
    was = buttons;
    if (menu_key(pressed)) { g_open = !g_open; g_dirty = 1; }
    else if (g_open && pressed) {
        g_dirty = 1;
        if (pressed & UP) g_at = (g_at + ROWS - 1) % ROWS;
        if (pressed & DOWN) g_at = (g_at + 1) % ROWS;
        if (g_at >= SAVED) {
            if (pressed & CIRCLE) {
                g_open = 0;
                if (g_at == SHOT) g_shot = 1;
                else if (g_at == FILM) { g_film = !g_film; clock_gettime(CLOCK_MONOTONIC, &g_film_at); }
                else {   /* gxm.cpp looks for this file and says when it is done */
                    const int fd = open("dcrt_report", O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
                    if (fd >= 0) close(fd);
                }
            }
        } else if (pressed & (LEFT | RIGHT | CIRCLE)) {
            const int n = g_at == CLOCK ? 3 : 2;
            g_value[g_at] = (g_value[g_at] + (pressed & LEFT ? n - 1 : 1)) % n;
            save();
            if (g_at == CLOCK) set_clocks(g_value[CLOCK]);
        }
        if (pressed & CROSS) g_open = 0;
    }
    if (g_open) g_capture = 1;
    else if (!buttons) g_capture = 0;
    return g_capture;
}

/* For zoom.c, after settings_input. */
int settings_zoom(void)
{
    return !start() ? 0 : ZOOM_MAY | (g_value[SHARP] ? ZOOM_FINE : 0) | (g_open || g_shot || g_film ? ZOOM_ALL : 0) | (g_capture ? ZOOM_HELD : 0);
}

/* Once for each shown picture, tex: asks the bridge's server for what the menu wants, capture.c's modes. What to say, or NULL. */
const char *settings_capture(uint32_t (*capture)(uint32_t tex, uint32_t mode), uint32_t tex)
{
    static int open_, stopped, shots, wait;   /* a film was begun, its end was asked for; screenshots without an answer; pictures until the next question */
    static uint32_t was;
    if (start() != 1 || (!g_shot && !g_film && !open_ && !shots)) return NULL;
    if (!capture) { g_shot = g_film = 0; g_dirty = 1; return "여기서는 저장할 수 없습니다"; }
    if (g_shot) { g_shot = 0; shots++; wait = 5; capture(tex, 1); }
    if (g_film && !open_) { open_ = 1; stopped = 0; wait = 5; }
    if (open_ && !stopped) {
        if (g_film) capture(tex, 2);
        else { stopped = 1; wait = 5; capture(tex, 3); }
    }
    if (--wait > 0) return NULL;
    wait = shots || stopped ? 5 : 60;
    const uint32_t now = capture(0, 4), saved = (now - was) & 0xFF, lost = ((now >> 8) - (was >> 8)) & 0xFF;
    was = now;
    if (saved || lost) {
        shots -= (int)(saved + lost);
        if (shots < 0) shots = 0;
        return lost ? "스크린샷을 저장하지 못했습니다" : "스크린샷 저장됨";
    }
    if (open_ && !(now >> 16 & 0xFF) && now >> 24) {   /* it is finished */
        if (!stopped) { capture(0, 3); g_film = 0; g_dirty = 1; }   /* by itself: no room, or an error */
        open_ = 0;
        return now >> 24 == 1 ? "동영상 저장됨" : "동영상을 저장하지 못했습니다";
    }
    return NULL;
}

int ui_text(uint8_t *px, int w, int h, int x, int y, int size, const char *s, uint32_t rgb)
{
    uint16_t t[128];
    return pvf_ui_text(px, w, h, x, y, size, t, utf8_text(s, t, 128), __builtin_bswap32(rgb) >> 8);   /* red goes lowest there */
}
/* A rounded box with smooth edges, laid over what is there. */
void ui_box(uint8_t *px, int w, int x, int y, int bw, int bh, float r, uint32_t rgb, int alpha)
{
    for (int j = 0; j < bh; j++)
        for (int i = 0; i < bw; i++) {
            const float dx = fabsf(i + 0.5f - bw * 0.5f) - (bw * 0.5f - r), dy = fabsf(j + 0.5f - bh * 0.5f) - (bh * 0.5f - r);
            const float far = hypotf(dx > 0 ? dx : 0, dy > 0 ? dy : 0) + (dx > dy ? (dx < 0 ? dx : 0) : (dy < 0 ? dy : 0)) - r;
            const float cover = far <= -0.5f ? 1 : far >= 0.5f ? 0 : 0.5f - far, a = cover * alpha / 255.0f;
            if (a <= 0) continue;
            uint8_t *q = px + ((size_t)(y + j) * w + x + i) * 4;
            const float under = q[3] / 255.0f * (1 - a), all = a + under;
            for (int k = 0; k < 3; k++) q[k] = (uint8_t)(((rgb >> (16 - 8 * k) & 255) * a + q[k] * under) / all + 0.5f);
            q[3] = (uint8_t)(all * 255 + 0.5f);
        }
}
int ui_wide(int size, const char *s) { return ui_text(NULL, 1, 1, 0, 0, size, s, 0); }

static void draw_menu(uint8_t *px)
{
    memset(px, 0, (size_t)BOX_W * BOX_H * 4);
    ui_box(px, BOX_W, 0, 0, BOX_W, BOX_H, 16, PANEL, 240);
    ui_text(px, BOX_W, BOX_H, 26, 36, 20, "설정", WHITE);
    for (int i = 0; i < ROWS; i++) {
        const int top = TOP + ROW_H * i, mid = top + ROW_H / 2, base = mid + 6, right = BOX_W - 26;
        if (i == g_at) ui_box(px, BOX_W, 12, top + 2, BOX_W - 24, ROW_H - 4, 10, LINE, 255);
        ui_text(px, BOX_W, BOX_H, 26, base, SIZE, k_row[i].label, i == g_at ? WHITE : 0xC9CDD6);
        if (i == FPS || i == FRAME || i == SHARP) {   /* a switch */
            const int on = g_value[i];
            ui_box(px, BOX_W, right - 42, mid - 12, 42, 24, 12, on ? GOLD : 0x4A505C, 255);
            ui_box(px, BOX_W, on ? right - 21 : right - 39, mid - 9, 18, 18, 9, on ? 0xFFFFFF : 0xD5D8DE, 255);
        } else if (i == CLOCK) {   /* one of three */
            const int cell = 54;
            ui_box(px, BOX_W, right - 3 * cell - 4, mid - 15, 3 * cell + 4, 30, 9, 0x0B0C0F, 255);
            for (int k = 0; k < 3; k++) {
                const int x = right - 3 * cell - 2 + k * cell, me = k == g_value[i];
                if (me) ui_box(px, BOX_W, x, mid - 13, cell, 26, 7, GOLD, 255);
                ui_text(px, BOX_W, BOX_H, x + (cell - ui_wide(14, k_clock[k])) / 2, mid + 5, 14, k_clock[k], me ? DARK : GREY);
            }
        } else {
            const char *v = i == SHOT ? "찍기" : i == REPORT ? "저장" : g_film ? "멈춤" : "시작";
            const int w = ui_wide(14, v) + 24;
            ui_box(px, BOX_W, right - w, mid - 13, w, 26, 13, i == g_at ? GOLD : 0x3A3F4A, 255);
            ui_text(px, BOX_W, BOX_H, right - w + 12, mid + 5, 14, v, i == g_at ? DARK : 0xD5D8DE);
        }
    }
    ui_text(px, BOX_W, BOX_H, 26, BOX_H - 17, 12, "L2 확대 · R2+왼쪽 스틱 이동", GREY);
    static const char *const hint[2][2] = {{"A", "바꾸기"}, {"B", "닫기"}};
    int x = BOX_W - 26;
    for (int k = 1; k >= 0; k--) {
        x -= ui_wide(12, hint[k][1]);
        ui_text(px, BOX_W, BOX_H, x, BOX_H - 17, 12, hint[k][1], GREY);
        x -= 24;
        ui_box(px, BOX_W, x, BOX_H - 30, 18, 18, 9, 0x4A505C, 255);
        ui_text(px, BOX_W, BOX_H, x + (18 - ui_wide(11, hint[k][0])) / 2, BOX_H - 17, 11, hint[k][0], WHITE);
        x -= 14;
    }
}

/* Above and below the picture, instead of black: the Vita's own front (port/frames.py), DCRT_FRAME's file. Only on the panel it was drawn for. */
static const uint8_t *frame(int lower, int sw, int sh)
{
    static uint8_t (*bar)[BAR_W * BAR_H * 4];
    static int looked;
    if (!looked) {
        looked = 1;
        const char *path = getenv("DCRT_FRAME");
        FILE *f = path && *path ? fopen(path, "rb") : NULL;
        if (f && (bar = malloc(2 * sizeof *bar)))
            for (size_t i = 0; i < 2 * sizeof *bar; i += 4) {
                uint8_t *q = (uint8_t *)bar + i;
                q[3] = 255;
                if (fread(q, 1, 3, f) != 3) { fprintf(stderr, "[settings] %s is too short\n", path); free(bar); bar = NULL; break; }
            }
        if (f) fclose(f);
    }
    return bar && g_value[FRAME] && sw == BAR_W && sh == 480 ? bar[lower] : NULL;
}

/* What to lay over the panel, once for each shown picture and each part: 0 the counter (counts the picture), 1 the menu,
 * 2 a film's time, 4 and 5 the frame above and below.
 * RGBA, its place from the top left corner of a panel of sw x sh; NULL when there is nothing. */
const uint8_t *settings_picture(int part, int sw, int sh, int *x, int *y, int *w, int *h, int *dirty)
{
    static uint8_t counter[FPS_W * FPS_H * 4], menu[BOX_W * BOX_H * 4];
    *dirty = 0;
    if (!start()) return NULL;
    if (part >= 4) {
        const uint8_t *bar = frame(part == 5, sw, sh);
        static uint8_t given[2];
        if (!bar) return NULL;
        if (!given[part - 4]) given[part - 4] = *dirty = 1;
        *w = BAR_W; *h = BAR_H; *x = 0; *y = part == 5 ? sh - BAR_H : 0;
        return bar;
    }
    if (part == 0) {
        static struct timespec since, last;
        static int shown, was_on;
        static double fps = -1;
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        const double dt = now.tv_sec - since.tv_sec + (now.tv_nsec - since.tv_nsec) * 1e-9;
        const double gap = now.tv_sec - last.tv_sec + (now.tv_nsec - last.tv_nsec) * 1e-9;
        last = now;
        if (since.tv_sec && gap > 0.7) { since = now; shown = 0; }   /* a pause or a long load is no rate */
        else if (!since.tv_sec || dt >= 1) {
            if (since.tv_sec) fps = shown / dt;
            shown = 0; since = now; *dirty = 1;
        }
        shown++;
        if (!g_value[FPS] || fps < 0) { was_on = 0; return NULL; }
        if (!was_on) *dirty = was_on = 1;
        if (*dirty) {
            char s[24];
            snprintf(s, sizeof s, "FPS %.0f", fps);
            memset(counter, 0, sizeof counter);
            ui_box(counter, FPS_W, 0, 0, FPS_W, FPS_H, 9, 0, 150);
            /* The battle scenes run at 30 on the Vita too. */
            ui_text(counter, FPS_W, FPS_H, (FPS_W - ui_wide(12, s)) / 2, 13, 12, s, fps >= 28.5 ? WHITE : GOLD);
        }
        *w = FPS_W; *h = FPS_H; *x = sw - FPS_W - 8; *y = sh - FPS_H - 8;
        return counter;
    }
    if (part == 2) {   /* a film is made: for how long */
        static uint8_t rec[REC_W * FPS_H * 4];
        static int told = -1;
        if (!g_film) { told = -1; return NULL; }
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        const int s = (int)(now.tv_sec - g_film_at.tv_sec);
        if (s != told) {
            char t[24];
            told = s; *dirty = 1;
            snprintf(t, sizeof t, "%d:%02d", s / 60, s % 60);
            memset(rec, 0, sizeof rec);
            ui_box(rec, REC_W, 0, 0, REC_W, FPS_H, 9, 0, 150);
            ui_box(rec, REC_W, 7, 5, 8, 8, 4, 0xF04438, 255);
            ui_text(rec, REC_W, FPS_H, 21, 13, 12, t, WHITE);
        }
        *w = REC_W; *h = FPS_H; *x = 8; *y = sh - FPS_H - 8;
        return rec;
    }
    if (!g_open) return NULL;
    if (g_dirty) { g_dirty = 0; *dirty = 1; draw_menu(menu); }
    *w = BOX_W; *h = BOX_H; *x = (sw - BOX_W) / 2; *y = (sh - BOX_H) / 2;
    return menu;
}
