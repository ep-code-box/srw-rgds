/* The one Ports entry of the Vita games: asks which of the installed ones to play.
 *   pick <srw-vita folder> <file for the answer>   writes the game's ID; exit 0 chosen, 1 left, 2 nothing to choose or no picture
 *   pick --cover <srw-vita folder> <png>           their picture for the shelf (media/box)
 * A game is a folder of games/ with app and eboot.elf. Its name is the first line of its file "title", its logo
 * art/logo.png (install.py), its background the game's own. One game alone is chosen without asking.
 * PICK_TEST=<bmp>:<keys, l r a b> plays the keys, saves the last picture and answers (no pad needed). */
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
enum { LEFT = 1, RIGHT = 2, GO = 4, BACK = 8 };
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

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "--cover")) { base = argv[2]; find(); return cover(argv[3]); }
    if (argc != 3) return 2;
    base = argv[1];
    find();
    if (!n) { fprintf(stderr, "no game in %s/games\n", base); return 2; }
    char last[600], id[32] = "";
    int at = 0;
    snprintf(last, sizeof last, "%s/last", base);
    FILE *f = fopen(last, "r");
    if (f) { if (fgets(id, sizeof id, f)) id[strcspn(id, "\n")] = 0; fclose(f); }
    for (int i = 0; i < n; i++) if (!strcmp(g[i].id, id)) at = i;
    int chosen = n == 1;
    if (!chosen) {
        char shot[400] = "";
        const char *keys = NULL;
        if (getenv("PICK_TEST")) {
            snprintf(shot, sizeof shot, "%s", getenv("PICK_TEST"));
            char *c = strrchr(shot, ':');
            if (c) { *c = 0; keys = getenv("PICK_TEST") + (c - shot) + 1; }
        }
        if (SDL_Init(SDL_INIT_VIDEO) || TTF_Init()) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
        SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
        SDL_Window *w = SDL_CreateWindow("SRW Vita", 0, 0, 640, 480, shot[0] ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
        SDL_Renderer *r = w ? SDL_CreateRenderer(w, -1, shot[0] ? SDL_RENDERER_SOFTWARE : SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC) : NULL;
        if (!r) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
        SDL_ShowCursor(0);
        SDL_RenderSetLogicalSize(r, 640, 480);
        SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
        static const char *fonts[] = {"/usr/share/banana/easypsp-2.0/psp/assets/NotoSansCJKkr-Regular.otf", "/usr/lib/banana/lizahar3dsen/fonts/Galmuri11.ttf", NULL};
        const char *file = getenv("PICK_FONT");
        for (int i = 0; !file && fonts[i]; i++) if (!access(fonts[i], R_OK)) file = fonts[i];
        TTF_Font *big = file ? TTF_OpenFont(file, 24) : NULL, *small = file ? TTF_OpenFont(file, 16) : NULL;
        const SDL_Color white = {255, 255, 255, 255}, grey = {190, 196, 206, 255};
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
        open_pad();
        fprintf(stderr, "%d games, pad %s, font %s, %s\n", n, pad >= 0 ? "found" : "not found", file ? file : "none", SDL_GetCurrentVideoDriver());
        if (pad < 0 && !keys) return 2;
        int was = held();   /* what the shelf's own press still holds down does not count */
        Uint32 again = 0;
        for (float x = at; !chosen && !left;) {
            SDL_Event e;
            while (SDL_PollEvent(&e)) if (e.type == SDL_QUIT) left = 1;
            int now = 0, hit;
            if (keys) { now = *keys == 'l' ? LEFT : *keys == 'r' ? RIGHT : *keys == 'a' ? GO : *keys == 'b' ? BACK : 0; hit = now; if (*keys) keys++; else if (SDL_fabsf(x - at) < 0.01f) left = 1; }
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
            if (shot[0] && (left || chosen)) {
                SDL_Surface *s = SDL_CreateRGBSurfaceWithFormat(0, 640, 480, 32, SDL_PIXELFORMAT_ARGB8888);
                SDL_RenderReadPixels(r, NULL, SDL_PIXELFORMAT_ARGB8888, s->pixels, s->pitch);
                SDL_SaveBMP(s, shot);
            }
            SDL_RenderPresent(r);
            if (keys) SDL_Delay(1);
        }
        SDL_Quit();   /* the screen goes back before the game opens it */
        /* The game gets the same open DRM file (the menu's lease). The word that our last page flip is done would still wait
         * in it, with an address in this program: the game's SDL would write there and die, a black screen. */
        const char *lease = getenv("BANANA_DRM_LEASE_FD");
        struct pollfd left_over = {lease ? atoi(lease) : -1, POLLIN, 0};
        char event[1024];
        int events = 0;
        while (lease && poll(&left_over, 1, 100) > 0 && left_over.revents & POLLIN && read(left_over.fd, event, sizeof event) > 0) events++;
        fprintf(stderr, "screen events left over: %d\n", events);
    }
    if (!chosen) return 1;
    f = fopen(argv[2], "w");
    if (!f || fprintf(f, "%s\n", g[at].id) < 0 || fclose(f)) return 2;
    if ((f = fopen(last, "w"))) { fprintf(f, "%s\n", g[at].id); fclose(f); }
    fprintf(stderr, "chosen: %s %s\n", g[at].id, g[at].title);
    return 0;
}
