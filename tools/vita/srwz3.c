/* SPDX-License-Identifier: GPL-3.0-or-later
 * System functions the three 3rd Super Robot Wars Z games (Jigoku-hen PCSG00264, Tengoku-hen PCSG00494, Rengoku-hen PCSG00495)
 * need beyond those in extra.c.
 * No online services, store or background music player; ATRAC9 file decoding says "no" for now.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#include "hle.h"
#include "h264/film.h"

#define LOG(...) fprintf(stderr, "[z3] " __VA_ARGS__)
static int ok(void) { return 0; }
static int offline(void) { return (int)0x80552905; }
/* No ATRAC9 file decoder yet: every way in refuses. The log names each call, its caller and what it was given. */
static int no_codec(const char *fn, const void *from, uint32_t codec, const uint32_t *a, unsigned n)
{
    static unsigned said;
    if (__atomic_fetch_add(&said, 1, __ATOMIC_RELAXED) < 40) {
        char s[96] = "";
        for (unsigned i = 0, at = 0; a && i < n; i++) at += snprintf(s + at, sizeof s - at, " %u", a[i]);
        LOG("%s refused, called from %p, codec %#x:%s\n", fn, from, codec, s);
    }
    return (int)0x80620802;
}
#define REFUSE(fn, codec, a, n) no_codec(fn, __builtin_return_address(0), codec, a, n)

/* Films (the opening and ending of Jigoku-hen and Tengoku-hen): H.264 pictures, decoded by h264/film.c. The game waits for a
 * picture for every piece it hands in, for ever if need be: whatever cannot be decoded gives the last picture again, black
 * at first, at the time it was due. DCRT_FILM=0 refuses all films, DCRT_FILM=black decodes nothing.
 * DCRT_DUMP_FILM=n writes the n-th picture to film.nv12. */
static struct Player { Film *film; int open; unsigned pictures, fed; uint64_t us, due[3]; } g_film[4];
static pthread_mutex_t g_film_lock = PTHREAD_MUTEX_INITIALIZER;
static int film_on(void) { static int on = -1; if (on < 0) { const char *v = getenv("DCRT_FILM"); on = !v ? 1 : !strcmp(v, "black") ? 2 : atoi(v); } return on; }
static struct Player *player(const uint32_t *ctrl) { return ctrl && ctrl[0] - 1 < 4 && g_film[ctrl[0] - 1].open ? &g_film[ctrl[0] - 1] : NULL; }
static uint64_t film_clock(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ull + t.tv_nsec / 1000; }
static int film_init(uint32_t codec, const uint32_t *info) /* bytes, width, height, reference frames, streams */
{
    if (!film_on()) return REFUSE("film: InitLibrary", codec, info, 5);
    LOG("film: %u x %u\n", info ? info[1] : 0, info ? info[2] : 0);
    return 0;
}
static int film_memory(uint32_t codec, const uint32_t *info, uint32_t *bytes) /* width, height, reference frames */
{
    if (!film_on()) { if (bytes) *bytes = 0; return REFUSE("film: QueryDecoderMemSize", codec, info, 3); }
    if (bytes) *bytes = 0x10000; /* the decoder keeps its pictures in memory of its own */
    return 0;
}
static int film_open(uint32_t codec, uint32_t *ctrl, const uint32_t *info)
{
    if (!film_on()) { if (ctrl) ctrl[0] = 0; return REFUSE("film: CreateDecoder", codec, info, 3); }
    if (!ctrl) return (int)0x80620009;
    int e = (int)0x80620802;
    ctrl[0] = 0;
    pthread_mutex_lock(&g_film_lock);
    for (int i = 0; i < 4; i++) {
        if (g_film[i].open) continue;
        g_film[i] = (struct Player){ .film = film_on() == 2 ? NULL : film_new(), .open = 1 };
        if (!g_film[i].film) LOG("film: black pictures only\n");
        ctrl[0] = i + 1; e = 0;
        break;
    }
    pthread_mutex_unlock(&g_film_lock);
    return e;
}
static int film_close(const uint32_t *ctrl)
{
    pthread_mutex_lock(&g_film_lock);
    struct Player *p = player(ctrl);
    if (p) {
        if (p->pictures) LOG("film: %u pictures, %u us each\n", p->pictures, (unsigned)(p->us / p->pictures));
        film_free(p->film);
        *p = (struct Player){ 0 };
    }
    pthread_mutex_unlock(&g_film_lock);
    return 0;
}
static int film_room(const uint32_t *ctrl) { return film_on() ? 0x100000 : REFUSE("film: DecodeAvailableSize", 0, NULL, 0); }
/* out: pictures out, room, pointer to pointers to pictures. A picture: size, then the frame (pixel type, pitch, width,
 * height, shown width and height, 4 crops, 16 option bytes, 2 buffers), then 24 bytes about the stream and the time (2 words). */
static int film_picture(struct Player *p, uint32_t *out, const uint64_t *due) /* due: the time for a picture that has to stand in, or NULL at the end */
{
    uint32_t **list = (uint32_t **)(uintptr_t)out[2];
    uint32_t *pic = out[1] && list ? list[0] : NULL;
    if (!pic) return out[1] ? (int)0x80620009 : (int)0x80620002;
    uint32_t type = pic[1], pitch = pic[2], height = pic[4], size[2] = { pic[3], pic[4] };
    uint8_t *to = (uint8_t *)(uintptr_t)pic[15];
    if (!to) return (int)0x80620009;
    if (!pitch || !height || pitch > 4096 || height > 4096) return (int)0x80620002;
    uint64_t time = due ? *due : 0;
    int got = p && p->film && type == 0x20 && film_take(p->film, to, pitch, height, &time, size);
    if (!got) {
        if (!due) return 0;
        static unsigned said; if (said++ < 2) LOG("film: no picture for the data at %llu, type %#x\n", (unsigned long long)time, type);
        if (p && p->film && type == 0x20 && film_again(p->film, to, pitch, height, size)) ;
        else if (type & 0x30) { memset(to, 16, (size_t)pitch * height); memset(to + (size_t)pitch * height, 128, (size_t)pitch * height / 2); } /* YUV 4:2:0 */
        else if (type == 0 || type == 8) for (uint32_t *q = (uint32_t *)to, *e = q + (size_t)pitch * height; q < e; q++) *q = 0xff000000u;
        else memset(to, 0, (size_t)pitch * height * 2); /* 16-bit colour */
    }
    if (p) {
        static int dump = -1; if (dump < 0) { const char *v = getenv("DCRT_DUMP_FILM"); dump = v ? atoi(v) : 0; }
        if (++p->pictures == (unsigned)dump) { FILE *f = fopen("film.nv12", "wb"); if (f) { fwrite(to, pitch, height * 3 / 2, f); fclose(f); LOG("film: picture %d, time %llu, pitch %u written\n", dump, (unsigned long long)time, pitch); } }
    }
    pic[5] = size[0]; pic[6] = size[1]; pic[7] = pic[8] = pic[9] = pic[10] = 0; /* nothing is cut off; the caller leaves these unset */
    pic[17 + 6] = (uint32_t)(time >> 32); pic[17 + 7] = (uint32_t)time;
    out[0] = 1;
    return 0;
}
static int film_decode(const uint32_t *ctrl, const uint32_t *au, uint32_t *out) /* au: two times (high and low word each), data, bytes */
{
    if (!film_on()) { if (out) out[0] = 0; return REFUSE("film: Decode", 0, au, 6); }
    if (!au || !out) return (int)0x80620009;
    out[0] = 0;
    uint64_t due = (uint64_t)au[0] << 32 | au[1], from = film_clock();
    pthread_mutex_lock(&g_film_lock);
    struct Player *p = player(ctrl);
    if (p && p->film) { /* pictures come out two pieces late: so does the time of one that stands in, or it would be ahead of them */
        p->due[p->fed++ % 3] = due;
        due = p->due[p->fed < 3 ? 0 : p->fed % 3];
    }
    if (p && p->film && au[4]) film_feed(p->film, (const void *)(uintptr_t)au[4], au[5], (uint64_t)au[0] << 32 | au[1]);
    int e = p ? film_picture(p, out, &due) : (int)0x80620802; /* closed meanwhile (skipped): its pictures may be gone too */
    if (p) p->us += film_clock() - from;
    pthread_mutex_unlock(&g_film_lock);
    return e;
}
static int film_flush(const uint32_t *ctrl)
{
    pthread_mutex_lock(&g_film_lock);
    struct Player *p = player(ctrl);
    if (p) { film_forget(p->film); p->fed = 0; }
    pthread_mutex_unlock(&g_film_lock);
    return 0;
}
static int film_stop(const uint32_t *ctrl, uint32_t *out) /* the pictures still held, one a call */
{
    if (!out) return 0;
    out[0] = 0;
    pthread_mutex_lock(&g_film_lock);
    struct Player *p = player(ctrl);
    if (p && p->film) { film_feed(p->film, NULL, 0, 0); film_picture(p, out, NULL); if (!out[0]) film_forget(p->film); p->fed = 0; } /* ready for another film */
    pthread_mutex_unlock(&g_film_lock);
    return 0;
}
static int sound_open(const uint32_t *ctrl, uint32_t codec) { return REFUSE("sound: CreateDecoder", codec, NULL, 0); }
static int sound_decode(void) { return (int)0x80620802; } /* not logged: it would use up the 40 lines */

static int find(const HleNamed *t, unsigned n, const char *name) { for (unsigned i = 0; i < n; i++) if (!strcmp(t[i].name, name)) return (int)i; abort(); }
#define OWN(table, name) hle_##table##_table[find(hle_##table##_table, hle_##table##_count, name)].fn

/* Folders: SceIoDirent is SceIoStat (0x58) and then the name. */
static DIR *g_dir[32];
static char g_dir_name[32][512];
#define DIR_BASE 0x00050000
static int dopen(const char *path)
{
    char host[1024];
    if (hle_map_path(path, host, sizeof host)) return SCE_ERRNO(ENOENT);
    for (int i = 0; i < 32; i++)
        if (!g_dir[i]) {
            if (!(g_dir[i] = opendir(host))) return SCE_ERRNO(errno);
            snprintf(g_dir_name[i], sizeof *g_dir_name, "%s", path);
            return DIR_BASE + i;
        }
    return SCE_ERRNO(EMFILE);
}
static int dread(int id, uint8_t *out)
{
    const unsigned i = id - DIR_BASE;
    if (i >= 32 || !g_dir[i]) return SCE_ERRNO(EBADF);
    struct dirent *e;
    while ((e = readdir(g_dir[i])) && e->d_name[0] == '.') {}
    if (!e) return 0;
    char path[1024];
    snprintf(path, sizeof path, "%s/%s", g_dir_name[i], e->d_name);
    memset(out, 0, 0x58 + 256 + 8);
    ((int (*)(const char *, uint8_t *))OWN(io, "sceIoGetstat"))(path, out);
    snprintf((char *)out + 0x58, 256, "%s", e->d_name);
    return 1;
}
static int dclose(int id)
{
    const unsigned i = id - DIR_BASE;
    if (i >= 32 || !g_dir[i]) return SCE_ERRNO(EBADF);
    closedir(g_dir[i]); g_dir[i] = NULL;
    return 0;
}

/* Timers count microseconds while started. */
static struct { int used, on; uint64_t at, sum; } g_timer[32];
#define TIMER_BASE 0x00060000
static uint64_t us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ull + t.tv_nsec / 1000; }
#define TIMER(id) const unsigned i = id - TIMER_BASE; if (i >= 32 || !g_timer[i].used) return SCE_KERNEL_ERROR_UNKNOWN_UID
static int timer_new(void) { for (int i = 0; i < 32; i++) if (!__atomic_exchange_n(&g_timer[i].used, 1, __ATOMIC_SEQ_CST)) { g_timer[i].on = 0; g_timer[i].sum = 0; return TIMER_BASE + i; } return SCE_KERNEL_ERROR_NO_MEMORY; }
static int timer_start(int id) { TIMER(id); const int was = g_timer[i].on; if (!was) { g_timer[i].at = us(); g_timer[i].on = 1; } return was; }
static int timer_stop(int id) { TIMER(id); const int was = g_timer[i].on; if (was) { g_timer[i].sum += us() - g_timer[i].at; g_timer[i].on = 0; } return !was; }
static int timer_free(int id) { TIMER(id); g_timer[i].used = 0; return 0; }
static uint64_t timer_time(int id) { const unsigned i = id - TIMER_BASE; return i >= 32 ? 0 : g_timer[i].sum + (g_timer[i].on ? us() - g_timer[i].at : 0); }

/* The games take L1 and R1 as their L and R; L2 and R2 do what the right stick does to the sides (Jigoku-hen, 0x81008a6e). */
int ctrl_read(uint8_t *pad, int count, int two);
static int read_pad(int port, uint8_t *pad, int n) { return ctrl_read(pad, n, 1); }
static int no_event(uint8_t *e) { if (e) memset(e, 0, 4); return (int)0x80800001; }
/* The game marks a save job "running" only after starting its thread, so a job
 * that ends at once has its "done" overwritten and the game waits for ever. On a
 * Vita the storage takes longer than that. The main thread is never held up. */
static void storage_time(void)
{
    const struct timespec t = {0, 20 * 1000000};
    if (syscall(SYS_gettid) != getpid()) nanosleep(&t, NULL);
}
static int quota(uint32_t *total, uint32_t *used, const void *mount) { storage_time(); if (total) *total = 64 * 1024; if (used) *used = 0; return 0; } /* KB */
/* Slot parameters, where dcrt's save code reads them. */
static int slot_set(uint32_t slot, const void *param, const void *mount)
{
    storage_time();
    const uint32_t s[10] = {slot, (uint32_t)(uintptr_t)param};
    return ((int (*)(const void *, const void *, uint32_t, const void *, uint32_t *))OWN(io, "sceAppUtilSaveDataDataSave"))(s, NULL, 0, mount, NULL);
}
static int slot_get(uint32_t slot, void *param, const void *mount) { storage_time(); return ((int (*)(uint32_t, void *, const void *))OWN(io, "sceAppUtilSaveDataSlotGetParam"))(slot, param, mount); }
/* Our own savedata0 only. Another name, or an empty one (our SaveDataMount fills in none), is another title's save, which is never here. */
static int own_mount(const char *mount) { return !mount || !strncmp(mount, "savedata0", 9); }
int z3_slot_param(uint32_t slot, uint8_t *param) /* 1: the slot is there */
{
    char vita[64], host[1024];
    snprintf(vita, sizeof vita, "savedata0:sce_sys/dcrt_slot%u", (unsigned)slot);
    FILE *f = hle_map_path(vita, host, sizeof host) ? NULL : fopen(host, "rb");
    if (!f) return 0;
    memset(param, 0, 0x34C);
    const size_t n = fread(param, 1, 0x34C, f);
    fclose(f);
    return n == 0x34C;
}
static int slot_create(uint32_t slot, const void *param, const char *mount)
{
    uint8_t old[0x34C];
    storage_time(); /* also when the slot is there already */
    return z3_slot_param(slot, old) ? (int)0x80100640 : slot_set(slot, param, mount);
}
static int slot_delete(uint32_t slot, const char *mount)
{
    uint8_t old[0x34C];
    storage_time();
    if (!own_mount(mount) || !z3_slot_param(slot, old)) return (int)0x80100641;
    const uint32_t s[10] = {slot};
    return ((int (*)(const void *, const void *, uint32_t, const void *))OWN(io, "sceAppUtilSaveDataDataRemove"))(s, NULL, 0, mount);
}
/* What a search sorts by: slot number, the game's own number, size (one for the whole folder here), time. */
static int64_t slot_rank(uint32_t key, uint32_t slot, const uint8_t *p)
{
    int32_t user;
    uint16_t t[6];
    memcpy(&user, p + 0x304, 4); memcpy(t, p + 0x30C, 12);
    if (key == 1) return user;
    if (key == 3) return (int64_t)t[0] << 40 | (int64_t)t[1] << 32 | (int64_t)t[2] << 24 | t[3] << 16 | t[4] << 8 | t[5];
    return slot;
}
/* work: buffer, bytes. cond: 0 used or 1 empty slots, first, how many, sort key, 1 downwards.
 * result: hits, list; one hit: slot, status, the game's number, picture for an empty slot.
 * A cond that does not look like this finds nothing, as before. */
static int slot_find(const uint32_t *work, const uint32_t *cond, uint32_t *result, const char *mount)
{
    static int said;
    storage_time();
    if (!cond || !result) return (int)0x80100600;
    const int tell = said < 8 ? ++said : 0;
    if (tell) LOG("slot search: %u, slots %u +%u, key %u, order %u, room %u bytes, mount %.15s\n", cond[0], cond[1], cond[2], cond[3], cond[4], work ? work[1] : 0, mount ? mount : "-");
    result[0] = 0;
    if (cond[0] > 1 || cond[1] > 256 || cond[2] > 256 || cond[3] > 3 || cond[4] > 1 || !work || !work[0] || work[1] < 16) { if (tell) LOG("slot search: not understood, nothing found\n"); return 0; }
    uint32_t *list = (uint32_t *)(uintptr_t)work[0], n = 0;
    int64_t rank[256];
    result[1] = work[0];
    if (!own_mount(mount)) return 0;
    for (uint32_t i = cond[1]; i < cond[1] + cond[2] && n < work[1] / 16 && n < 256; i++) {
        uint8_t p[0x34C] = {0};
        if (z3_slot_param(i, p) == (int)cond[0]) continue;
        const int64_t r = slot_rank(cond[3], i, p);
        uint32_t at = n++;
        for (; at && (cond[4] ? rank[at - 1] < r : rank[at - 1] > r); at--) { rank[at] = rank[at - 1]; memcpy(list + 4 * at, list + 4 * at - 4, 16); }
        rank[at] = r;
        list[4 * at] = i; list[4 * at + 1] = 0; memcpy(&list[4 * at + 2], p + 0x304, 4); list[4 * at + 3] = 0;
    }
    result[0] = n;
    if (tell) LOG("slot search: %u found\n", n);
    return 0;
}
int savedlg_init(), savedlg_continue(), savedlg_finish(), savedlg_term(), savedlg_abort(), savedlg_subclose(), savedlg_bar(), savedlg_status(), savedlg_substatus(), savedlg_result(); /* savedlg.c */
static int data_save(const void *slot, const void *files, uint32_t n, const void *mount, uint32_t *kb) { storage_time(); return ((int (*)(const void *, const void *, uint32_t, const void *, uint32_t *))OWN(io, "sceAppUtilSaveDataDataSave"))(slot, files, n, mount, kb); }
static int data_remove(const void *slot, const void *files, uint32_t n, const void *mount) { storage_time(); return ((int (*)(const void *, const void *, uint32_t, const void *))OWN(io, "sceAppUtilSaveDataDataRemove"))(slot, files, n, mount); }
static int utc_to_local(const uint64_t *utc, uint64_t *local)
{
    const time_t t = (time_t)((*utc - 62135596800000000ULL) / 1000000);
    struct tm tm;
    localtime_r(&t, &tm);
    *local = *utc + (int64_t)tm.tm_gmtoff * 1000000;
    return 0;
}

static int g_store;
static int store_init(void) { LOG("store: closed at once\n"); g_store = 1; return 0; }
static int store_status(void) { return g_store ? 2 : 0; }
static int store_term(void) { g_store = 0; return 0; }
static int store_result(int32_t *r) { if (r) r[0] = 1; return 0; } /* cancelled */

/* Jigoku-hen waits on scene notifications, which sceGxmEndScene stores when it returns. */
static volatile uint32_t g_notify[512];
static uint32_t notify_region(void) { return (uint32_t)(uintptr_t)g_notify; }
static int notify_wait(const uint32_t *n)
{
    if (!n) return (int)0x805B0004;
    const uint32_t from = notify_region();
    if (n[0] < from || n[0] >= from + sizeof g_notify || n[0] % 4) return (int)0x805B0003;
    volatile uint32_t *at = (volatile uint32_t *)(uintptr_t)n[0];
    for (int i = 0; i < 2000; i++) { if (*at == n[1]) return 0; usleep(100); } /* another thread may still be drawing that scene */
    static int once; if (!once++) LOG("a scene notification did not come: carrying on\n");
    *at = n[1];
    return 0;
}

#define D(n, fn) HLE_AS("SceCommonDialog", "sce" n, fn)
#define S(n, fn) HLE_AS("SceNpCommerce2", "sceNpCommerce2" n, fn)
#define T(n, fn) HLE_AS("SceNpTus", "sceNpTus" n, fn)
const HleNamed hle_z3_table[] = {
    HLE_AS("SceAppMgrUser", "sceAppMgrReceiveSystemEvent", no_event), HLE_AS("SceCtrl", "sceCtrlReadBufferPositive2", read_pad),
    HLE_AS("SceAppUtil", "sceAppUtilBgdlGetStatus", offline), HLE_AS("SceAppUtil", "sceAppUtilMusicMount", ok), HLE_AS("SceAppUtil", "sceAppUtilMusicUmount", ok),
    HLE_AS("SceAppUtil", "sceAppUtilSaveDataGetQuota", quota), HLE_AS("SceAppUtil", "sceAppUtilSaveDataMount", ok), HLE_AS("SceAppUtil", "sceAppUtilSaveDataUmount", ok),
    HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotSetParam", slot_set), HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotGetParam", slot_get),
    HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotSearch", slot_find), HLE_AS("SceAppUtil", "sceAppUtilSaveDataDataSave", data_save), HLE_AS("SceAppUtil", "sceAppUtilSaveDataDataRemove", data_remove),
    HLE_AS("SceAudiodecUser", "sceAudiodecInitLibrary", ok), HLE_AS("SceAudiodecUser", "sceAudiodecTermLibrary", ok), HLE_AS("SceAudiodecUser", "sceAudiodecDeleteDecoder", ok),
    HLE_AS("SceAudiodecUser", "sceAudiodecCreateDecoder", sound_open), HLE_AS("SceAudiodecUser", "sceAudiodecDecode", sound_decode),
    HLE_AS("SceVideodecUser", "sceVideodecInitLibrary", film_init), HLE_AS("SceVideodecUser", "sceVideodecTermLibrary", ok), HLE_AS("SceVideodecUser", "sceAvcdecDeleteDecoder", film_close),
    HLE_AS("SceVideodecUser", "sceAvcdecCreateDecoder", film_open), HLE_AS("SceVideodecUser", "sceAvcdecQueryDecoderMemSize", film_memory), HLE_AS("SceVideodecUser", "sceAvcdecDecode", film_decode),
    HLE_AS("SceVideodecUser", "sceAvcdecDecodeAvailableSize", film_room), HLE_AS("SceVideodecUser", "sceAvcdecDecodeFlush", film_flush), HLE_AS("SceVideodecUser", "sceAvcdecDecodeStop", film_stop),
    D("MsgDialogAbort", ok), D("MsgDialogClose", ok), D("MsgDialogProgressBarInc", ok), D("SaveDataDialogProgressBarInc", savedlg_bar),
    D("SaveDataDialogInit", savedlg_init), D("SaveDataDialogContinue", savedlg_continue), D("SaveDataDialogFinish", savedlg_finish), D("SaveDataDialogTerm", savedlg_term), D("SaveDataDialogAbort", savedlg_abort),
    D("SaveDataDialogSubClose", savedlg_subclose), D("SaveDataDialogGetStatus", savedlg_status), D("SaveDataDialogGetSubStatus", savedlg_substatus), D("SaveDataDialogGetResult", savedlg_result),
    HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotCreate", slot_create), HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotDelete", slot_delete),
    D("StoreCheckoutDialogInit", store_init), D("StoreCheckoutDialogGetStatus", store_status), D("StoreCheckoutDialogTerm", store_term), D("StoreCheckoutDialogAbort", ok), D("StoreCheckoutDialogGetResult", store_result),
    HLE_AS("SceLibKernel", "sceIoDopen", dopen), HLE_AS("SceLibKernel", "sceIoDread", dread), HLE_AS("SceIofilemgr", "sceIoDclose", dclose),
    HLE_AS("SceLibKernel", "sceKernelCreateTimer", timer_new), HLE_AS("SceThreadmgr", "sceKernelDeleteTimer", timer_free), HLE_AS("SceThreadmgr", "sceKernelStartTimer", timer_start),
    HLE_AS("SceThreadmgr", "sceKernelStopTimer", timer_stop), HLE_AS("SceThreadmgr", "sceKernelGetTimerTimeWide", timer_time),
    HLE_AS("SceNetCtl", "sceNetCtlInetGetResult", offline), HLE_AS("SceNetCtl", "sceNetCtlInetRegisterCallback", ok), HLE_AS("SceNetCtl", "sceNetCtlInetUnregisterCallback", ok),
    HLE_AS("SceNpCommerce2", "sceNpCommerce2Init", ok), HLE_AS("SceNpCommerce2", "sceNpCommerce2Term", ok), HLE_AS("SceNpCommerce2", "sceNpCommerce2CreateCtx", offline), HLE_AS("SceNpCommerce2", "sceNpCommerce2DestroyCtx", ok),
    /* the store of Jigoku-hen: no session, so nothing to list */
    S("CreateSessionCreateReq", offline), S("CreateSessionStart", offline), S("CreateSessionGetResult", offline), S("DestroyReq", ok),
    S("GetCategoryContentsCreateReq", offline), S("GetCategoryContentsStart", offline), S("GetCategoryContentsGetResult", offline), S("InitGetCategoryContentsResult", offline),
    S("GetCategoryInfo", offline), S("GetContentInfo", offline), S("GetCategoryInfoFromContentInfo", offline), S("GetGameProductInfoFromContentInfo", offline),
    S("GetProductInfoCreateReq", offline), S("GetProductInfoStart", offline), S("GetProductInfoGetResult", offline), S("InitGetProductInfoResult", offline),
    S("GetGameProductInfo", offline), S("GetGameSkuInfoFromGameProductInfo", offline),
    HLE_AS("SceGxm", "sceGxmGetNotificationRegion", notify_region), HLE_AS("SceGxm", "sceGxmNotificationWait", notify_wait),
    HLE_AS("SceNpCommon", "sceNpAuthCreateStartRequest", offline), HLE_AS("SceNpCommon", "sceNpAuthDestroyRequest", ok), HLE_AS("SceNpCommon", "sceNpAuthGetEntitlementById", offline),
    HLE_AS("SceNpCommon", "sceNpAuthGetEntitlementIdList", offline), HLE_AS("SceNpCommon", "sceNpAuthGetTicket", offline),
    HLE_AS("SceNpManager", "sceNpCheckCallback", ok), HLE_AS("SceNpManager", "sceNpRegisterServiceStateCallback", ok), HLE_AS("SceNpManager", "sceNpUnregisterServiceStateCallback", ok),
    HLE_AS("SceNpTrophy", "sceNpTrophyGetGameInfo", offline), HLE_AS("SceNpTrophy", "sceNpTrophyGetTrophyInfo", offline),
    T("Init", ok), T("Term", ok), T("CreateTitleCtx", offline), T("DeleteTitleCtx", ok), T("CreateRequest", offline), T("DeleteRequest", ok), T("AbortRequest", ok), T("PollAsync", offline),
    T("ChangeModeForOtherSaveDataOwners", ok), T("GetDataAsync", offline), T("SetDataAsync", offline), T("GetMultiSlotDataStatusAsync", offline), T("DeleteMultiSlotDataAsync", offline),
    HLE_AS("SceRtcUser", "sceRtcConvertUtcToLocalTime", utc_to_local), HLE_AS("SceScreenShot", "sceScreenShotDisable", ok),
};
const unsigned hle_z3_count = sizeof hle_z3_table / sizeof *hle_z3_table;
