/* The one Ports entry of the Vita games: asks which of the installed ones to play.
 *   pick <srw-vita folder> <file for the answer> [file]   writes the game's ID; exit 0 chosen, 1 left, 2 nothing to choose or
 *                             no picture, 3 update: offered once the file is there, with the new version's number (update.py)
 *   pick --cover <srw-vita folder> <png>           their picture for the shelf (media/box)
 *   pick --ask <text file> [what A does]   its first line as the heading, the rest below; exit 0 for A, 1 for B
 *   pick --tell <text file>   the same with A only
 *   pick --show               what setup.py says on standard input: T heading, M what it is doing, P percent, K still there,
 *                             E it failed, D it is done (both wait for A; \\n is a new line). Select+Start leaves (exit 3).
 * A game is a folder of games/ with app and eboot.elf. Its name is the first line of its file "title", its logo
 * art/logo.png (install.py), its background the game's own. One game alone is chosen without asking,
 * unless there is an update to offer.
 * PICK_TEST=<bmp>:<keys, l r a b u> plays the keys, saves the last picture and answers (no pad needed). */
#include <poll.h>
#include <SDL.h>
#include <SDL_image.h>
#include <SDL_ttf.h>
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define MAX 24
static struct game { char id[16], title[160]; SDL_Surface *logo, *back; SDL_Texture *tl, *tb, *tt; int tw, th; } g[MAX];
static int n;
static const char *base;

static int rank(const char *id)   /* the story's order, then the others */
{
    static const char *order[] = {"PCSG00264", "PCSG00495", "PCSG00494"};
    for (int i = 0; i < 3; i++) if (!strcmp(id, order[i])) return i;
    return 3;
}
static int before(const void *a, const void *b)
{
    const struct game *x = a, *y = b;
    const int d = rank(x->id) - rank(y->id);
    return d ? d : strcmp(x->id, y->id);
}
static SDL_Surface *picture(const char *id, const char *const *names)
{
    char p[600];
    for (; *names; names++) {
        snprintf(p, sizeof p, "%s/games/%s/%s", base, id, *names);
        SDL_Surface *s = access(p, R_OK) ? NULL : IMG_Load(p);
        if (!s) continue;
        SDL_Surface *c = SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_ARGB8888, 0);
        SDL_FreeSurface(s);
        if (c) return c;
    }
    return NULL;
}
static void find(void)
{
    char p[600];
    snprintf(p, sizeof p, "%s/games", base);
    DIR *d = opendir(p);
    for (struct dirent *e; d && (e = readdir(d)) && n < MAX;) {
        if (e->d_name[0] == '.' || strlen(e->d_name) >= sizeof g->id) continue;
        snprintf(p, sizeof p, "%s/games/%s/eboot.elf", base, e->d_name);
        if (access(p, R_OK)) continue;
        snprintf(p, sizeof p, "%s/games/%s/app", base, e->d_name);
        if (access(p, R_OK)) continue;
        struct game *x = &g[n++];
        strcpy(x->id, e->d_name); strcpy(x->title, x->id);
        snprintf(p, sizeof p, "%s/games/%s/title", base, x->id);
        FILE *f = fopen(p, "r");
        if (f) {
            char l[160];
            if (fgets(l, sizeof l, f) && (l[strcspn(l, "\r\n")] = 0, l[0])) strcpy(x->title, l);
            fclose(f);
        }
    }
    if (d) closedir(d);
    qsort(g, n, sizeof *g, before);
}
static void logos(void)
{
    static const char *const logo[] = {"art/logo.png", "app/sce_sys/icon0.png", NULL};
    for (int i = 0; i < n; i++) g[i].logo = picture(g[i].id, logo);
}

/* As wide as the shelf's slot (1.075 : 1; it shows white beside a narrower one): the games' own pictures side by side,
 * where their machines stand, over the first one's logo. */
static int cover(const char *out)
{
    enum { W = 430, H = 400, TOP = 260 };
    static const char *const back[] = {"app/sce_sys/pic0.png", NULL};
    const struct game *with[MAX];
    int m = 0, h = 0;
    SDL_Surface *logo = NULL, *s = SDL_CreateRGBSurfaceWithFormat(0, W, H, 32, SDL_PIXELFORMAT_ARGB8888);
    if (!s) return 2;
    logos();
    for (int i = 0; i < n; i++) {
        if (!logo) logo = g[i].logo;
        if (m < 3 && (g[i].back = picture(g[i].id, back))) with[m++] = &g[i];
    }
    if (!logo && !m) return 2;
    SDL_FillRect(s, NULL, 0xff000000);
    if (logo) h = SDL_min(W * logo->h / logo->w, m ? H - TOP + 40 : H);
    for (int i = 0; i < m; i++) {
        SDL_Surface *b = with[i]->back;
        SDL_Rect to = {W * i / m, 0, W * (i + 1) / m - W * i / m, H - h + 1}, from = {0, b->h / 8, 0, b->h * 11 / 16};
        from.w = SDL_min(b->w, from.h * to.w / to.h);
        from.x = SDL_clamp(b->w * 2 / 3 - from.w / 2, 0, b->w - from.w);
        SDL_BlitScaled(b, &from, s, &to);
    }
    if (logo) {
        SDL_Rect to = {0, m ? H - h : (H - h) / 2, W, h}, from = {0, 0, logo->w, SDL_min(logo->h, h * logo->w / W)};
        from.y = (logo->h - from.h) / 2;
        SDL_BlitScaled(logo, &from, s, &to);
    }
    return IMG_SavePNG(s, out) ? 2 : 0;
}

/* The pad is read as the games read it (sdlmini.c). The right button is A here, the lower one B. */
static int pad = -1;
static void open_pad(void)
{
    for (int i = 0; i < 32 && pad < 0; i++) {
        char path[32], name[64] = "";
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        const int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGNAME(sizeof name - 1), name) > 0 && !strcmp(name, "retrogame_joypad")) pad = fd;
        else close(fd);
    }
}
enum { LEFT = 1, RIGHT = 2, GO = 4, BACK = 8, STOP = 16, UPDATE = 32 };
static int held(void)
{
    uint8_t k[KEY_MAX / 8 + 1] = {0};
    struct input_absinfo a = {0};
    int r = 0;
#define DOWN(c) (k[(c) / 8] >> ((c) % 8) & 1)
    if (pad < 0 || ioctl(pad, EVIOCGKEY(sizeof k), k) < 0) return 0;
    if (DOWN(BTN_DPAD_LEFT) || DOWN(BTN_DPAD_UP) || DOWN(BTN_TL)) r |= LEFT;
    if (DOWN(BTN_DPAD_RIGHT) || DOWN(BTN_DPAD_DOWN) || DOWN(BTN_TR)) r |= RIGHT;
    if (DOWN(BTN_EAST) || DOWN(BTN_START)) r |= GO;
    if (DOWN(BTN_SOUTH)) r |= BACK;
    if (DOWN(BTN_NORTH)) r |= UPDATE;   /* X, as sdlmini.c has it */
    if (DOWN(BTN_SELECT) && DOWN(BTN_START)) r |= STOP;
    if (ioctl(pad, EVIOCGABS(ABS_X), &a) >= 0 && a.maximum > a.minimum) {
        const int mid = (a.minimum + a.maximum) / 2, far = (a.maximum - a.minimum) / 4;
        if (a.value < mid - far) r |= LEFT;
        if (a.value > mid + far) r |= RIGHT;
    }
    return r;
}
static SDL_Texture *words(SDL_Renderer *r, TTF_Font *f, const char *s, SDL_Color c, int *w, int *h)
{
    SDL_Surface *t = f ? TTF_RenderUTF8_Blended(f, s, c) : NULL;
    if (!t) return NULL;
    SDL_Texture *x = SDL_CreateTextureFromSurface(r, t);
    *w = t->w; *h = t->h;
    SDL_FreeSurface(t);
    return x;
}

static SDL_Renderer *r;
static TTF_Font *big, *small, *tiny;
static char shot[400];       /* PICK_TEST */
static const char *keys;
static const SDL_Color white = {255, 255, 255, 255}, grey = {190, 196, 206, 255};
static int open_screen(void)
{
    if (getenv("PICK_TEST")) {
        snprintf(shot, sizeof shot, "%s", getenv("PICK_TEST"));
        char *c = strrchr(shot, ':');
        if (c) { *c = 0; keys = getenv("PICK_TEST") + (c - shot) + 1; }
    }
    if (SDL_Init(SDL_INIT_VIDEO) || TTF_Init()) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 0; }
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
    SDL_Window *w = SDL_CreateWindow("SRW Vita", 0, 0, 640, 480, shot[0] ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
    r = w ? SDL_CreateRenderer(w, -1, shot[0] ? SDL_RENDERER_SOFTWARE : SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC) : NULL;
    if (!r) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 0; }
    SDL_ShowCursor(0);
    SDL_RenderSetLogicalSize(r, 640, 480);
    SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
    static const char *fonts[] = {"/usr/share/banana/easypsp-2.0/psp/assets/NotoSansCJKkr-Regular.otf", "/usr/lib/banana/lizahar3dsen/fonts/Galmuri11.ttf", NULL};
    const char *file = getenv("PICK_FONT");
    for (int i = 0; !file && fonts[i]; i++) if (!access(fonts[i], R_OK)) file = fonts[i];
    big = file ? TTF_OpenFont(file, 24) : NULL; small = file ? TTF_OpenFont(file, 16) : NULL; tiny = file ? TTF_OpenFont(file, 12) : NULL;
    open_pad();
    fprintf(stderr, "pad %s, font %s, %s\n", pad >= 0 ? "found" : "not found", file ? file : "none", SDL_GetCurrentVideoDriver());
    return pad >= 0 || keys;
}
static void picture_out(void)
{
    SDL_Surface *s = SDL_CreateRGBSurfaceWithFormat(0, 640, 480, 32, SDL_PIXELFORMAT_ARGB8888);
    SDL_RenderReadPixels(r, NULL, SDL_PIXELFORMAT_ARGB8888, s->pixels, s->pitch);
    SDL_SaveBMP(s, shot);
}
static void close_screen(void)   /* before the next program opens it */
{
    SDL_Quit();
    /* That program gets the same open DRM file (the menu's lease). The word that our last page flip is done would still wait
     * in it, with an address in this program: the game's SDL would write there and die, a black screen. */
    const char *lease = getenv("BANANA_DRM_LEASE_FD");
    struct pollfd left_over = {lease ? atoi(lease) : -1, POLLIN, 0};
    char event[1024];
    int events = 0;
    while (lease && poll(&left_over, 1, 100) > 0 && left_over.revents & POLLIN && read(left_over.fd, event, sizeof event) > 0) events++;
    fprintf(stderr, "screen events left over: %d\n", events);
}

static void text(TTF_Font *f, const char *s, SDL_Color c, int y, int middle)   /* lines from y down, or one line in the middle of the screen's width */
{
    SDL_Surface *t = f && s[0] ? TTF_RenderUTF8_Blended_Wrapped(f, s, c, 568) : NULL;
    SDL_Texture *x = t ? SDL_CreateTextureFromSurface(r, t) : NULL;
    if (x) {
        SDL_Rect to = {middle ? (640 - t->w) / 2 : 36, y, t->w, t->h};
        SDL_RenderCopy(r, x, NULL, &to);
        SDL_DestroyTexture(x);
    }
    SDL_FreeSurface(t);
}
static void unescape(char *to, size_t room, const char *from)
{
    size_t o = 0;
    for (; *from && o + 1 < room; from++) {
        if (from[0] == '\\' && from[1] == 'n') { to[o++] = '\n'; from++; }
        else to[o++] = *from;
    }
    to[o] = 0;
}
static int page(char mode, const char *file, const char *yes)   /* a: ask, t: tell, s: show */
{
    char foot[100];
    snprintf(foot, sizeof foot, "A %s      B 나중에", yes);
    static char head[300] = "", body[6000] = "", line[6100];
    size_t have = 0;
    int percent = -1, over = mode != 's', ended = 0, result = -1;
    if (over) {
        FILE *f = fopen(file, "r");
        if (!f) return 2;
        if (fgets(head, sizeof head, f)) head[strcspn(head, "\n")] = 0;
        body[fread(body, 1, sizeof body - 1, f)] = 0;
        fclose(f);
    } else fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
    if (!open_screen()) return 2;
    int was = held();
    for (int drawn = 0; result < 0;) {
        int changed = 0;
        while (mode == 's' && !ended) {
            const ssize_t k = read(0, line + have, sizeof line - 1 - have);
            if (k < 0) break;   /* nothing yet */
            if (!k) { ended = 1; if (!over) result = 1; break; }
            have += k; line[have] = 0;
            char *from = line;
            for (char *e; (e = strchr(from, '\n')); from = e + 1) {
                *e = 0;
                const char *rest = from[0] && from[1] ? from + 2 : "";
                if (*from == 'T') unescape(head, sizeof head, rest);
                if (*from == 'M' || *from == 'E' || *from == 'D') unescape(body, sizeof body, rest);
                if (*from == 'P') percent = SDL_clamp(atoi(rest), 0, 100);
                if (*from == 'E' || *from == 'D') { over = 1; percent = -1; }
                changed |= *from != 'K';
            }
            memmove(line, from, have -= from - line);
            if (have == sizeof line - 1) have = 0;
        }
        SDL_Event e;
        while (SDL_PollEvent(&e)) if (e.type == SDL_QUIT) result = 3;
        const int now = keys ? (*keys == 'a' ? GO : *keys == 'b' ? BACK : *keys == 's' ? STOP : 0) : held(), hit = now & ~was;
        was = keys ? 0 : now;
        const int go = over && hit & GO, back = mode == 'a' && hit & BACK, stop = mode == 's' && !over && hit & STOP, out = go || back || stop;
        if (keys && *keys && (over || *keys == 's')) keys++;
        if (changed || drawn < 3 || out) {   /* the first ones again: the screen is only then surely ours */
            if (drawn < 3) drawn++;
            SDL_SetRenderDrawColor(r, 8, 10, 16, 255);
            SDL_RenderClear(r);
            text(big, head, white, 30, 0);
            SDL_SetRenderDrawColor(r, 255, 196, 64, 255);
            SDL_Rect rule = {36, 74, 568, 2};
            SDL_RenderFillRect(r, &rule);
            int high = 0;
            SDL_Surface *t = small && body[0] ? TTF_RenderUTF8_Blended_Wrapped(small, body, white, 568) : NULL;
            if (t) { high = t->h; SDL_FreeSurface(t); }
            text(high > 340 ? tiny : small, body, white, 92, 0);   /* the line at the bottom stays free */
            if (percent >= 0) {
                SDL_Rect bar = {36, 372, 568, 14}, done = {36, 372, 568 * percent / 100, 14};
                char n[16];
                SDL_SetRenderDrawColor(r, 48, 52, 62, 255); SDL_RenderFillRect(r, &bar);
                SDL_SetRenderDrawColor(r, 255, 196, 64, 255); SDL_RenderFillRect(r, &done);
                snprintf(n, sizeof n, "%d%%", percent);
                text(small, n, white, 394, 1);
            }
            text(small, mode == 'a' ? foot : over ? "A 확인" : "멈추려면 SELECT + START", grey, 440, 1);
            if (shot[0]) picture_out();
            SDL_RenderPresent(r);
        }
        if (out) result = stop ? 3 : back ? 1 : 0;
        SDL_Delay(shot[0] ? 1 : 30);
    }
    close_screen();
    return result;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "--cover")) { base = argv[2]; find(); return cover(argv[3]); }
    if ((argc == 3 || argc == 4) && !strcmp(argv[1], "--ask")) return page('a', argv[2], argc == 4 ? argv[3] : "설치 시작");
    if (argc == 3 && !strcmp(argv[1], "--tell")) return page('t', argv[2], "");
    if (argc == 2 && !strcmp(argv[1], "--show")) return page('s', NULL, "");
    if (argc != 3 && argc != 4) return 2;
    base = argv[1];
    find();
    if (!n) { fprintf(stderr, "no game in %s/games\n", base); return 2; }
    char last[600], id[32] = "";
    int at = 0;
    snprintf(last, sizeof last, "%s/last", base);
    FILE *f = fopen(last, "r");
    if (f) { if (fgets(id, sizeof id, f)) id[strcspn(id, "\n")] = 0; fclose(f); }
    for (int i = 0; i < n; i++) if (!strcmp(g[i].id, id)) at = i;
    int chosen = n == 1 && (argc < 4 || access(argv[3], R_OK)), update = 0;   /* with an update to offer, one alone is shown too */
    if (!chosen) {
        if (!open_screen()) return 2;
        static const char *const back[] = {"app/sce_sys/pic0.png", NULL};
        logos();
        for (int i = 0; i < n; i++) {
            g[i].back = picture(g[i].id, back);
            if (g[i].logo) g[i].tl = SDL_CreateTextureFromSurface(r, g[i].logo);
            if (g[i].back) g[i].tb = SDL_CreateTextureFromSurface(r, g[i].back);
            g[i].tt = words(r, big, g[i].title, white, &g[i].tw, &g[i].th);
        }
        int hw = 0, hh = 0, left = 0;
        SDL_Texture *hint = words(r, small, "◀ ▶ 고르기      A 시작      B 나가기", grey, &hw, &hh);
        fprintf(stderr, "%d games\n", n);
        int was = held();   /* what the shelf's own press still holds down does not count */
        Uint32 again = 0, looked = 0;
        int offered = argc < 4;
        for (float x = at; !chosen && !left;) {
            SDL_Event e;
            while (SDL_PollEvent(&e)) if (e.type == SDL_QUIT) left = 1;
            if (!offered && (!looked || SDL_TICKS_PASSED(SDL_GetTicks(), looked + 500))) {   /* the answer may come while this is on the screen */
                char v[24] = "", l[160];
                looked = SDL_GetTicks() | 1;
                if ((f = fopen(argv[3], "r"))) { if (fgets(v, sizeof v, f)) v[strcspn(v, "\r\n")] = 0; fclose(f); }
                if (v[0]) {
                    offered = 2;
                    snprintf(l, sizeof l, "◀ ▶ 고르기     A 시작     X 업데이트 %s     B 나가기", v);
                    SDL_DestroyTexture(hint);
                    hint = words(r, small, l, white, &hw, &hh);
                }
            }
            int now = 0, hit;
            if (keys) { now = *keys == 'l' ? LEFT : *keys == 'r' ? RIGHT : *keys == 'a' ? GO : *keys == 'b' ? BACK : *keys == 'u' ? UPDATE : 0; hit = now; if (*keys) keys++; else if (SDL_fabsf(x - at) < 0.01f) left = 1; }
            else {
                now = held(); hit = now & ~was;
                const Uint32 t = SDL_GetTicks();
                if (hit & (LEFT | RIGHT)) again = t + 400;
                else if (now & (LEFT | RIGHT) && SDL_TICKS_PASSED(t, again)) { hit |= now & (LEFT | RIGHT); again = t + 180; }
                was = now;
            }
            if (hit & LEFT) at = at ? at - 1 : 0;
            if (hit & RIGHT) at = at < n - 1 ? at + 1 : at;
            if (hit & GO) chosen = 1;
            else if (hit & BACK) left = 1;
            else if (hit & UPDATE && offered == 2) left = update = 1;
            x += (at - x) * 0.25f;
            if (SDL_fabsf(x - at) < 0.004f) x = at;
            SDL_SetRenderDrawColor(r, 8, 10, 16, 255);
            SDL_RenderClear(r);
            for (int i = 0; i < n; i++) {   /* the backgrounds fade into one another */
                const float d = SDL_fabsf(i - x);
                if (d >= 1 || !g[i].tb) continue;
                const int bw = 480 * g[i].back->w / g[i].back->h;
                SDL_Rect to = {(640 - bw) / 2, 0, bw, 480};
                SDL_SetTextureAlphaMod(g[i].tb, (Uint8)(255 * (1 - d)));
                SDL_RenderCopy(r, g[i].tb, NULL, &to);
            }
            SDL_SetRenderDrawColor(r, 4, 6, 12, 165);
            SDL_RenderFillRect(r, NULL);
            for (int pass = 0; pass < 2; pass++)   /* the chosen one over its neighbours */
                for (int i = 0; i < n; i++) {
                    const float d = i - x, a = SDL_fabsf(d) > 1 ? 1 : SDL_fabsf(d);
                    if ((a < 0.5f) != pass || !g[i].tl) continue;
                    const int lw = (int)(400 - 180 * a), lh = lw * g[i].logo->h / g[i].logo->w;
                    SDL_Rect to = {(int)(320 + d * 300) - lw / 2, 205 - lh / 2, lw, lh}, edge = {to.x - 3, to.y - 3, to.w + 6, to.h + 6};
                    if (pass) { SDL_SetRenderDrawColor(r, 255, 196, 64, (Uint8)(255 * (1 - 2 * a))); SDL_RenderFillRect(r, &edge); }
                    SDL_SetTextureColorMod(g[i].tl, (Uint8)(255 - 130 * a), (Uint8)(255 - 130 * a), (Uint8)(255 - 130 * a));
                    SDL_RenderCopy(r, g[i].tl, NULL, &to);
                }
            if (g[at].tt) {
                const int tw = g[at].tw > 610 ? 610 : g[at].tw, th = g[at].th * tw / g[at].tw;
                SDL_Rect to = {(640 - tw) / 2, 352 - th / 2, tw, th};
                SDL_RenderCopy(r, g[at].tt, NULL, &to);
            }
            for (int i = 0; i < n; i++) {
                SDL_Rect dot = {320 - n * 9 + i * 18 + 5, 392, 8, 8};
                SDL_SetRenderDrawColor(r, i == at ? 255 : 120, i == at ? 196 : 124, i == at ? 64 : 132, 255);
                SDL_RenderFillRect(r, &dot);
            }
            if (hint) { SDL_Rect to = {(640 - hw) / 2, 440 - hh / 2, hw, hh}; SDL_RenderCopy(r, hint, NULL, &to); }
            if (shot[0] && (left || chosen)) picture_out();
            SDL_RenderPresent(r);
            if (keys) SDL_Delay(1);
        }
        close_screen();
    }
    if (!chosen) return update ? 3 : 1;
    f = fopen(argv[2], "w");
    if (!f || fprintf(f, "%s\n", g[at].id) < 0 || fclose(f)) return 2;
    if ((f = fopen(last, "w"))) { fprintf(f, "%s\n", g[at].id); fclose(f); }
    fprintf(stderr, "chosen: %s %s\n", g[at].id, g[at].title);
    return 0;
}
