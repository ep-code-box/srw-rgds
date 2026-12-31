/* SPDX-License-Identifier: GPL-3.0-or-later
 * The small part of SDL2 that dcrt still wants on the 32-bit side: the pad, read from evdev. The window and
 * GL go over the bridge to the 64-bit SDL2 (vita/dragonscrown-r36s/tools/dcgl), which loads this through
 * DCGL_REAL_SDL. Sound goes to ALSA (SDLMINI_PCM names another device than "default").
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <stddef.h>
#include <unistd.h>

static int g_pad = -2;
/* The RG DS has two sticks (measured 2027-01-01: the right one alone goes from end to end on ABS_RX and ABS_RY and rests at 0;
 * BananaOS's remark that the handhelds have one is not true of it). */
static const int g_axis[4] = {ABS_X, ABS_Y, ABS_RX, ABS_RY};
static int g_min[4], g_max[4], g_flat[4];

static int pad(void)
{
    if (g_pad != -2) return g_pad;
    g_pad = -1;
    for (int i = 0; i < 32 && g_pad < 0; i++) {
        char path[32], name[64] = "";
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        const int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGNAME(sizeof name - 1), name) > 0 && !strcmp(name, "retrogame_joypad")) g_pad = fd;
        else close(fd);
    }
    for (int a = 0; a < 4 && g_pad >= 0; a++) {
        struct input_absinfo in = {0};
        ioctl(g_pad, EVIOCGABS(g_axis[a]), &in);
        g_min[a] = in.minimum; g_max[a] = in.maximum; g_flat[a] = in.flat;
    }
    fprintf(stderr, "[sdlmini] pad %s\n", g_pad >= 0 ? "found" : "not found");
    return g_pad;
}
static int held(int code)
{
    static uint8_t keys[KEY_MAX / 8 + 1];
    if (pad() < 0) return 0;
    if (ioctl(g_pad, EVIOCGKEY(sizeof keys), keys) < 0) return 0;
    return keys[code / 8] >> (code % 8) & 1;
}

int SDL_Init(uint32_t flags) { return 0; }
int SDL_InitSubSystem(uint32_t flags) { return 0; }
void SDL_QuitSubSystem(uint32_t flags) {}
const char *SDL_GetError(void) { return ""; }
const char *SDL_GetCurrentVideoDriver(void) { return "dcgl"; }
int SDL_ShowCursor(int on) { return 0; }
int SDL_PollEvent(void *e) { return 0; }
const uint8_t *SDL_GetKeyboardState(int *n) { if (n) *n = 0; return NULL; }
void *SDL_RWFromFile(const char *f, const char *m) { return NULL; }
void SDL_free(void *p) { free(p); }

int SDL_NumJoysticks(void) { return pad() >= 0; }
int SDL_IsGameController(int i) { return 1; }
void *SDL_GameControllerOpen(int i) { return pad() >= 0 ? &g_pad : NULL; }
int SDL_GameControllerAddMappingsFromRW(void *rw, int close) { return -1; }
const char *SDL_GameControllerName(void *c) { return "retrogame_joypad"; }
char *SDL_GameControllerMapping(void *c) { return NULL; }
void *SDL_GameControllerGetJoystick(void *c) { return NULL; }
int SDL_JoystickNumButtons(void *j) { return 0; }
uint8_t SDL_JoystickGetButton(void *j, int b) { return 0; }
/* By their labels, as dcrt takes them (video.c, pump): A, the right one, is the Vita's circle, B cross, X triangle, Y square. */
uint8_t SDL_GameControllerGetButton(void *c, int b)
{
    static const uint16_t code[15] = {BTN_EAST, BTN_SOUTH, BTN_NORTH, BTN_WEST, BTN_SELECT, 0, BTN_START, BTN_THUMBL, BTN_THUMBR,
                                      BTN_TL, BTN_TR, BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT};
    if (b == 32 || b == 33) return held(b == 32 ? BTN_TL2 : BTN_TR2);   /* numbers of our own, see video.c */
    return b >= 0 && b < 15 && code[b] ? held(code[b]) : 0;
}
int16_t SDL_GameControllerGetAxis(void *c, int a)
{
    /* 4 and 5, the triggers, stay at rest: dcrt would turn the pad and the face buttons into sticks while they are held. */
    struct input_absinfo in;
    if (a < 0 || a > 3 || pad() < 0 || g_max[a] <= g_min[a] || ioctl(g_pad, EVIOCGABS(g_axis[a]), &in) < 0) return 0;
    const int mid = (g_min[a] + g_max[a]) / 2, d = in.value - mid;
    if (abs(d) <= g_flat[a]) return 0;
    const int v = (int)((int64_t)d * 65535 / (g_max[a] - g_min[a]));
    return v > 32767 ? 32767 : v < -32768 ? -32768 : v;
}

/* Sound: the game's ports are mixed here to 48 kHz stereo and written to ALSA by one thread. libasound is
 * opened by name, so that there is no header or library to build against. */
#define PORTS 8
#define RING 262144 /* frames; a power of two */
#define CHUNK 256
struct spec { int freq; uint16_t format; uint8_t channels, silence; uint16_t samples, pad; uint32_t size; void *cb, *user; };
static struct { int used, on, channels; uint32_t freq, put; double get; int16_t buf[RING][2]; } g_port[PORTS];
static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static void *g_pcm;
static long (*pcm_writei)(void *, const void *, unsigned long);
static int (*pcm_recover)(void *, int, int);

/* The same sound for a film (capture.c), which listens while one is made. */
static void tap(const void *pcm, size_t n)
{
    static struct sockaddr_un to = {.sun_family = AF_UNIX};
    static const char name[] = "srw-vita-sound";
    static int s = -1;
    if (s < 0) { memcpy(to.sun_path + 1, name, sizeof name - 1); s = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0); }
    if (s >= 0) sendto(s, pcm, n, MSG_DONTWAIT | MSG_NOSIGNAL, (struct sockaddr *)&to, (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof name));
}

static void *sound(void *arg)
{
    for (;;) {
        int32_t mix[CHUNK][2] = {{0}};
        int16_t out[CHUNK][2];
        pthread_mutex_lock(&g_mu);
        for (int p = 0; p < PORTS; p++) {
            if (!g_port[p].used || !g_port[p].on) continue;
            const double step = g_port[p].freq / 48000.0;
            for (int i = 0; i < CHUNK && (uint32_t)g_port[p].get != g_port[p].put; i++, g_port[p].get += step) {
                if ((int32_t)(g_port[p].put - (uint32_t)g_port[p].get) <= 0) { g_port[p].get = g_port[p].put; break; }
                const uint32_t at = (uint32_t)g_port[p].get; /* between the frame before and this one */
                const float t = (float)(g_port[p].get - at);
                const int16_t *a = g_port[p].buf[(at - 1) % RING], *b = g_port[p].buf[at % RING];
                for (int c = 0; c < 2; c++) mix[i][c] += step == 1.0 ? b[c] : (int32_t)((float)a[c] + (float)(b[c] - a[c]) * t);
            }
        }
        pthread_mutex_unlock(&g_mu);
        for (int i = 0; i < CHUNK * 2; i++) {
            const int32_t v = (&mix[0][0])[i];
            (&out[0][0])[i] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
        }
        tap(out, sizeof out);
        static unsigned dry, told;
        long done = 0;
        for (int t = 0; t < 4 && done < CHUNK; t++) {
            const long n = pcm_writei(g_pcm, out + done, (unsigned long)(CHUNK - done));
            if (n > 0) done += n;
            else if (n < 0) {
                dry += n == -EPIPE;
                if (pcm_recover(g_pcm, (int)n, 1) < 0) { usleep(5000); break; }
            }
        }
        if (dry >= told * 2 + 1) fprintf(stderr, "[sdlmini] sound ran dry %u times\n", told = dry);
    }
    return NULL;
}
static int sound_start(void)
{
    static int state = -1;
    if (state >= 0) return state;
    state = 0;
    void *h = dlopen("libasound.so.2", RTLD_NOW);
    int (*open_)(void **, const char *, int, int) = h ? dlsym(h, "snd_pcm_open") : NULL;
    int (*params)(void *, int, int, unsigned, unsigned, int, unsigned) = h ? dlsym(h, "snd_pcm_set_params") : NULL;
    if (h) { pcm_writei = dlsym(h, "snd_pcm_writei"); pcm_recover = dlsym(h, "snd_pcm_recover"); }
    if (!open_ || !params || !pcm_writei || !pcm_recover) { fprintf(stderr, "[sdlmini] sound: no libasound\n"); return 0; }
    const char *name = getenv("SDLMINI_PCM");
    int e = open_(&g_pcm, name && *name ? name : "default", 0, 0);
    if (!e) e = params(g_pcm, 2 /* S16_LE */, 3 /* interleaved */, 2, 48000, 1, 40000);
    pthread_t t;
    if (!e) e = pthread_create(&t, NULL, sound, NULL);
    fprintf(stderr, e ? "[sdlmini] sound: cannot open (%d)\n" : "[sdlmini] sound: on\n", e);
    return state = !e;
}

uint32_t SDL_OpenAudioDevice(const char *d, int capture, const struct spec *want, struct spec *have, int changes)
{
    if (!sound_start() || want->channels < 1 || want->channels > 2) return 0;
    if (have) *have = *want;
    uint32_t id = 0;
    pthread_mutex_lock(&g_mu);
    for (int p = 0; p < PORTS && !id; p++)
        if (!g_port[p].used) {
            g_port[p].used = 1; g_port[p].on = 0; g_port[p].channels = want->channels;
            g_port[p].freq = (uint32_t)want->freq; g_port[p].put = 0; g_port[p].get = 0;
            memset(g_port[p].buf[RING - 1], 0, sizeof g_port[p].buf[0]);
            id = (uint32_t)p + 1;
        }
    pthread_mutex_unlock(&g_mu);
    return id;
}
void SDL_PauseAudioDevice(uint32_t d, int pause) { if (d && d <= PORTS) g_port[d - 1].on = !pause; }
int SDL_QueueAudio(uint32_t d, const void *b, uint32_t n)
{
    if (!d || d > PORTS) return -1;
    const int16_t *s = b;
    const int c = g_port[d - 1].channels;
    pthread_mutex_lock(&g_mu);
    if (g_port[d - 1].put > 1u << 30) { /* start the count again well before it runs over */
        const uint32_t back = (uint32_t)g_port[d - 1].get / RING * RING;
        g_port[d - 1].get -= back; g_port[d - 1].put -= back;
    }
    for (uint32_t i = 0; i < n / 2 / (uint32_t)c; i++, s += c) {
        int16_t *f = g_port[d - 1].buf[g_port[d - 1].put++ % RING];
        f[0] = s[0]; f[1] = s[c - 1];
    }
    pthread_mutex_unlock(&g_mu);
    return 0;
}
uint32_t SDL_GetQueuedAudioSize(uint32_t d)
{
    if (!d || d > PORTS) return 0;
    pthread_mutex_lock(&g_mu);
    const int32_t left = (int32_t)(g_port[d - 1].put - (uint32_t)g_port[d - 1].get);
    pthread_mutex_unlock(&g_mu);
    return left > 0 ? (uint32_t)left * 2u * (uint32_t)g_port[d - 1].channels : 0;
}
void SDL_CloseAudioDevice(uint32_t d)
{
    if (!d || d > PORTS) return;
    pthread_mutex_lock(&g_mu); g_port[d - 1].used = 0; pthread_mutex_unlock(&g_mu);
}
const char *SDL_GetCurrentAudioDriver(void) { return "alsa"; }
