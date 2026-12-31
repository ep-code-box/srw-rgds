/* SPDX-License-Identifier: GPL-3.0-or-later
 * System functions that Classic Dungeon Sengoku (PCSG00729) needs and dragonscrown-r36s does not have.
 * Added to its table last, by tools/vita/dcrt.patch. Structures follow vitasdk's headers and Vita3K; the
 * setjmp buffer and the 16-bit wchar_t were read from the game's own libc.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <unistd.h>
#include <ucontext.h>
#include <sys/syscall.h>
#include <sys/mman.h>
#include <signal.h>
#include <fcntl.h>
#include <malloc.h>
#include <math.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysinfo.h>
#include <time.h>

#include "hle.h"

#define LOG(...) fprintf(stderr, "[extra] " __VA_ARGS__)

/* A function of dcrt's own tables, by name: they are static in their files. */
static void *own(const HleNamed *t, unsigned n, const char *name)
{
    for (unsigned i = 0; i < n; i++)
        if (!strcmp(t[i].name, name))
            return (void *)t[i].fn;
    LOG("no %s in dcrt\n", name);
    abort();
}
#define OWN(table, name) own(hle_##table##_table, hle_##table##_count, name)

static int ok(void) { return 0; }

/* ---- C library ---------------------------------------------------------- */

/* r4-r11, sp, lr, d8-d15, fpscr: 108 bytes, as the Vita's libc lays them out (it also scrambles sp and lr). */
int guest_setjmp(void *buf);
void guest_longjmp(void *buf, int value);
__asm__(".syntax unified\n.arm\n.text\n.align 2\n"
        ".global guest_setjmp\n.type guest_setjmp,%function\nguest_setjmp:\n"
        " mov r12, sp\n stmia r0!, {r4-r12, lr}\n vstmia r0!, {d8-d15}\n vmrs r2, fpscr\n str r2, [r0]\n mov r0, #0\n bx lr\n"
        ".global guest_longjmp\n.type guest_longjmp,%function\nguest_longjmp:\n"
        " ldmia r0!, {r4-r12, lr}\n vldmia r0!, {d8-d15}\n ldr r2, [r0]\n vmsr fpscr, r2\n mov sp, r12\n"
        " movs r0, r1\n moveq r0, #1\n bx lr\n");

/* wchar_t is 16 bits on the Vita and 32 here. */
static uint32_t w_len(const uint16_t *s) { uint32_t n = 0; while (s[n]) n++; return n; }
static const uint16_t *w_chr(const uint16_t *s, uint16_t c, uint32_t n) { for (; n--; s++) if (*s == c) return s; return NULL; }
static int w_cmp(const uint16_t *a, const uint16_t *b, uint32_t n) { for (; n--; a++, b++) if (*a != *b) return *a < *b ? -1 : 1; return 0; }
static uint16_t *w_cpy(uint16_t *d, const uint16_t *s, uint32_t n) { return memcpy(d, s, n * 2); }
static uint16_t *w_move(uint16_t *d, const uint16_t *s, uint32_t n) { return memmove(d, s, n * 2); }

static int *errno_loc(void) { return &errno; }
static int file_remove(const char *path)
{
    char host[1024];
    if (hle_map_path(path, host, sizeof host)) { errno = ENOENT; return -1; }
    return remove(host);
}
/* The game's own stdout and stderr objects are not FILEs of this libc. Files it opened are (hle_fopen). */
static int file_flush(FILE *f) { return f ? 0 : fflush(NULL); }
static size_t file_write(const void *p, size_t size, size_t n, FILE *f) { return fwrite(p, size, n, f); }

/* ---- C++ runtime: the game catches but never throws, so only library errors could start an exception ---- */

static void cxx_stop(void)
{
    LOG("the game entered C++ exception handling, which is not there yet\n");
    abort();
}

/* ---- kernel ------------------------------------------------------------- */

#define SEMA_BASE 0x00020002 /* even: dcrt's own ids are odd */
typedef struct { int used, count, max; pthread_mutex_t m; pthread_cond_t c; char name[32]; } Sema;
static Sema g_sema[512];
static pthread_mutex_t g_sema_lock = PTHREAD_MUTEX_INITIALIZER;

static Sema *sema(int id)
{
    const int i = (id - SEMA_BASE) / 2;
    return id < SEMA_BASE || (id & 1) || i >= 512 || !g_sema[i].used ? NULL : &g_sema[i];
}
static int sema_create(const char *name, uint32_t attr, int init, int max, void *opt)
{
    pthread_mutex_lock(&g_sema_lock);
    int i = 0;
    while (i < 512 && g_sema[i].used) i++;
    if (i < 512) {
        Sema *s = &g_sema[i];
        *s = (Sema){.used = 1, .count = init, .max = max};
        pthread_mutex_init(&s->m, NULL);
        pthread_cond_init(&s->c, NULL);
        snprintf(s->name, sizeof s->name, "%s", name ? name : "");
    }
    pthread_mutex_unlock(&g_sema_lock);
    return i < 512 ? SEMA_BASE + 2 * i : (int)SCE_KERNEL_ERROR_NO_MEMORY;
}
static int sema_wait(int id, int need, uint32_t *timeout)
{
    Sema *s = sema(id);
    if (!s) return SCE_KERNEL_ERROR_UNKNOWN_UID;
    struct timespec end;
    if (timeout) {
        clock_gettime(CLOCK_REALTIME, &end);
        const uint64_t ns = end.tv_nsec + (uint64_t)*timeout * 1000;
        end.tv_sec += ns / 1000000000; end.tv_nsec = ns % 1000000000;
    }
    int rc = 0;
    pthread_mutex_lock(&s->m);
    while (s->count < need && !rc) rc = timeout ? pthread_cond_timedwait(&s->c, &s->m, &end) : pthread_cond_wait(&s->c, &s->m);
    if (s->count >= need) { s->count -= need; rc = 0; }
    pthread_mutex_unlock(&s->m);
    return rc ? (int)SCE_KERNEL_ERROR_WAIT_TIMEOUT : 0;
}
static int sema_signal(int id, int n)
{
    Sema *s = sema(id);
    if (!s) return SCE_KERNEL_ERROR_UNKNOWN_UID;
    pthread_mutex_lock(&s->m);
    const int over = s->count + n > s->max;
    if (!over) { s->count += n; pthread_cond_broadcast(&s->c); }
    pthread_mutex_unlock(&s->m);
    return over ? (int)0x80028122 : 0; /* SEMA_OVF */
}
static int sema_delete(int id)
{
    Sema *s = sema(id);
    if (!s) return SCE_KERNEL_ERROR_UNKNOWN_UID;
    pthread_cond_destroy(&s->c); pthread_mutex_destroy(&s->m);
    s->used = 0;
    return 0;
}

static int exit_delete_thread(int status)
{
    const int self = ((int (*)(void))OWN(kernel, "sceKernelGetThreadId"))();
    ((int (*)(int))OWN(kernel, "sceKernelDeleteThread"))(self); /* running: freed when it leaves */
    return ((int (*)(int))OWN(kernel, "sceKernelExitThread"))(status);
}
static int wait_event_flag(int id, uint32_t want, uint32_t mode, uint32_t *out, uint32_t *timeout)
{
    return ((int (*)(int, uint32_t, uint32_t, uint32_t *, uint32_t *))OWN(kernel, "sceKernelWaitEventFlagCB"))(id, want, mode, out, timeout);
}
static int process_time(uint64_t *us)
{
    *us = ((uint64_t (*)(void))OWN(kernel, "sceKernelGetProcessTimeWide"))();
    return 0;
}
/* Libraries the game brings are answered here by name, so nothing is loaded. */
static int load_start_module(const char *path, uint32_t args, const void *argp, uint32_t flags, void *opt, int *status)
{
    LOG("module %s: not loaded, answered as if it were\n", path ? path : "?");
    if (status) *status = 0;
    return 0x00040002;
}
static int free_memory(uint32_t *info) /* size, user, cdram, phycont */
{
    info[1] = 192u << 20; info[2] = 96u << 20; info[3] = 24u << 20;
    return 0;
}
static int div_zero(int n) { LOG("integer division by zero\n"); return 0; }
static int64_t ldiv_zero(int64_t n) { LOG("integer division by zero\n"); return 0; }

/* ---- clock and display --------------------------------------------------- */

static uint32_t tick_resolution(void) { return 1000000; }
static int tick_add(uint64_t *to, const uint64_t *from, int64_t n) { *to = *from + (uint64_t)n; return 0; }
static int set_tick(uint16_t *dt, const uint64_t *tick)
{
    const int64_t us = (int64_t)(*tick - 62135596800000000ULL);
    const time_t t = us / 1000000;
    struct tm tm;
    gmtime_r(&t, &tm);
    dt[0] = tm.tm_year + 1900; dt[1] = tm.tm_mon + 1; dt[2] = tm.tm_mday;
    dt[3] = tm.tm_hour; dt[4] = tm.tm_min; dt[5] = tm.tm_sec;
    const uint32_t part = us % 1000000;
    memcpy(dt + 6, &part, 4);
    return 0;
}
/* DCRT_VBLANK_MAX=1: a scene the game itself shows at 30 a second (it asks for two vblanks a frame, as the third
 * Z does in battle animations) is shown at 60; it then runs twice as fast if the game counts frames, not time. */
static int wait_vblanks(uint32_t n)
{
    int (*one)(void) = (int (*)(void))OWN(misc, "sceDisplayWaitVblankStart");
    static int most = -1;
    if (most < 0) { const char *v = getenv("DCRT_VBLANK_MAX"); most = v ? atoi(v) : 0; }
    if (most > 0 && n > (uint32_t)most) n = (uint32_t)most;
    while (n--) one();
    return 0;
}

/* ---- dialogs: no system screens here, so each ends at once, answered Yes ---- */

/* DCRT_TRACE_IO: the words a dialog was given, and any text they point to. */
static int mapped(uint32_t a, char *line, size_t n)
{
    FILE *f = fopen("/proc/self/maps", "r"); int yes = 0; unsigned lo, hi;
    while (f && !yes && fgets(line, (int)n, f)) yes = sscanf(line, "%x-%x r", &lo, &hi) == 2 && a >= lo && hi - a > 256 && a < hi;
    if (f) fclose(f);
    return yes;
}
static void show(const uint32_t *w, int n, int deep)
{
    char line[512];
    for (int i = 0; i < n; i++) {
        if (!w[i]) continue;
        fprintf(stderr, " [%d]=%#x", i, w[i]);
        if (w[i] < 0x10000 || w[i] >= 0xFFFF0000u || !mapped(w[i], line, sizeof line)) continue;
        const char *s = (const char *)(uintptr_t)w[i];
        if ((uint8_t)s[0] >= 0x20 && (uint8_t)s[1] >= 0x20 && (uint8_t)s[2] >= 0x20) fprintf(stderr, "\"%.200s\"", s);
        else if (deep && !(w[i] & 3)) { fprintf(stderr, "{"); show((const uint32_t *)(uintptr_t)w[i], 8, deep - 1); fprintf(stderr, " }"); }
    }
}
void hle_show_dialog(const char *name, const void *p, int words)
{
    if (!p || !getenv("DCRT_TRACE_IO")) return;
    LOG("%s:", name); show(p, words, 2); fprintf(stderr, "\n");
}

static int g_dialog[4]; /* message, photo, PSP save, Twitter */
#define DIALOG(name, slot, button) \
    static int name##_init(const void *p) { LOG(#name " dialog: closed at once\n"); hle_show_dialog(#name, p, 24); g_dialog[slot] = 1; return 0; } \
    static int __attribute__((unused)) name##_status(void) { return g_dialog[slot] ? 2 : 0; } \
    static int name##_term(void) { g_dialog[slot] = 0; return 0; } \
    static int name##_result(int32_t *r) { if (r) { r[1] = button ? 0 : 1; if (button) r[2] = button; } return 0; }
DIALOG(msg, 0, 1)
DIALOG(photo, 1, 0)
DIALOG(pspsave, 2, 0)
DIALOG(tw, 3, 0)
static int savedata_result(int32_t *r) { if (r) { r[1] = 0; r[2] = 1; } return 0; }

/* No save yet, no PSP save to carry over. */
static int slot_search(void *work, const void *cond, uint32_t *result, const void *mount) { if (result) result[0] = 0; return 0; }
static int not_there(void) { return (int)0x80100640; }
static int offline(void) { return (int)0x80552905; }

/* ---- sound --------------------------------------------------------------- */

/* Which bytes of an ATRAC9 file hold a range of samples: first byte, bytes, samples to skip before and after. */
static int at9_section(int from, int count, uint32_t config, int32_t *out)
{
    static const uint8_t power[16] = {6, 6, 7, 7, 7, 8, 8, 8, 6, 6, 7, 7, 7, 8, 8, 8};
    const uint8_t *c = (const uint8_t *)&config;
    if (c[0] != 0xFE || !out || count <= 0) return (int)0x804A0002;
    const int frames = 1 << ((c[3] >> 3) & 3), bytes = (((c[2] << 3) | (c[3] >> 5)) + 1) * frames, samples = (1 << power[c[1] >> 4]) * frames;
    const int first = from / samples, last = (from + count + samples - 1) / samples;
    out[0] = first * bytes; out[1] = (last - first) * bytes;
    const int16_t skip[2] = {(int16_t)(from - first * samples), (int16_t)(last * samples - (from + count))}; /* as in the player's own buffer record */
    memcpy(out + 2, skip, 4);
    return 0;
}

static int glyph_clip(uint32_t font, uint32_t code, const void *image, int x, int y, int w, int h)
{
    return ((int (*)(uint32_t, uint32_t, const void *))OWN(pvf, "scePvfGetCharGlyphImage"))(font, code, image);
}

/* DCRT_SAMPLE=<file>: where the main thread is every 2 ms (time in ms, pc, lr, the thumb bit in pc's lowest),
 * to find what a long frame was doing. The file is the buffer, so nothing has to be written at the end.
 * tools/vita/samp.py <file> <log> lists what each long frame of the log was in. */
static uint32_t *g_sample, g_samples;
#define SAMPLES (1u << 19)
static void on_sample(int sig, siginfo_t *si, void *uc)
{
    const mcontext_t *m = &((ucontext_t *)uc)->uc_mcontext;
    struct timespec t;
    if (g_samples >= SAMPLES) return;
    clock_gettime(CLOCK_MONOTONIC, &t);
    uint32_t *o = g_sample + 3 * g_samples++;
    o[0] = (uint32_t)(t.tv_sec * 1000LL + t.tv_nsec / 1000000); o[1] = m->arm_pc | (m->arm_cpsr >> 5 & 1); o[2] = m->arm_lr;
}
__attribute__((constructor)) static void sample_start(void)
{
    const char *path = getenv("DCRT_SAMPLE");
    const int fd = path && *path ? open(path, O_RDWR | O_CREAT | O_TRUNC, 0644) : -1;
    if (fd < 0 || ftruncate(fd, SAMPLES * 12)) return;
    g_sample = mmap(NULL, SAMPLES * 12, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (g_sample == MAP_FAILED) return;
    struct sigaction sa = {.sa_sigaction = on_sample, .sa_flags = SA_SIGINFO | SA_RESTART};
    sigaction(SIGPROF, &sa, NULL);
    struct sigevent ev = {.sigev_notify = SIGEV_THREAD_ID, .sigev_signo = SIGPROF};
    ev._sigev_un._tid = syscall(SYS_gettid);
    timer_t timer;
    const struct itimerspec every = {{0, 2000000}, {0, 2000000}};
    if (!timer_create(CLOCK_MONOTONIC, &ev, &timer)) timer_settime(timer, 0, &every, NULL);
    FILE *maps = fopen("/proc/self/maps", "r");   /* names what lies outside the game and this program (samp.py reads these lines) */
    char line[512];
    while (maps && fgets(line, sizeof line, maps))
        if (strstr(line, " r-x")) fprintf(stderr, "[dcrt] sample map %s", line);
    if (maps) fclose(maps);
}

const HleNamed hle_extra_table[] = {
    HLE_AS("SceLibc", "setjmp", guest_setjmp), HLE_AS("SceLibc", "longjmp", guest_longjmp),
    HLE_AS("SceLibc", "wcslen", w_len), HLE_AS("SceLibc", "wmemchr", w_chr), HLE_AS("SceLibc", "wmemcmp", w_cmp),
    HLE_AS("SceLibc", "wmemcpy", w_cpy), HLE_AS("SceLibc", "wmemmove", w_move),
    HLE_AS("SceLibc", "_sceLibcErrnoLoc", errno_loc), HLE_AS("SceLibc", "bsearch", bsearch),
    HLE_AS("SceLibc", "ferror", ferror), HLE_AS("SceLibc", "fflush", file_flush), HLE_AS("SceLibc", "fseek", fseek),
    HLE_AS("SceLibc", "ftell", ftell), HLE_AS("SceLibc", "fwrite", file_write), HLE_AS("SceLibc", "gmtime", gmtime),
    HLE_AS("SceLibc", "malloc_stats", ok), HLE_AS("SceLibc", "memalign", memalign), HLE_AS("SceLibc", "realloc", realloc),
    HLE_AS("SceLibc", "remove", file_remove), HLE_AS("SceLibc", "strerror", strerror), HLE_AS("SceLibc", "strtol", strtol),
    HLE_AS("SceLibc", "vsprintf", vsprintf), HLE_AS("SceLibc", "__at_quick_exit", ok), HLE_AS("SceLibc", "__cxa_guard_abort", cxx_stop),
    HLE_AS("SceLibm", "ceil", ceil), HLE_AS("SceLibm", "floor", floor), HLE_AS("SceLibm", "floorf", floorf),
    HLE_AS("SceLibm", "fmod", fmod), HLE_AS("SceLibm", "fmodf", fmodf), HLE_AS("SceLibm", "frexp", frexp),
    HLE_AS("SceLibm", "pow", pow), HLE_AS("SceLibm", "sqrt", sqrt),
    HLE_AS("SceLibstdcxx", "_ZdlPvS_", ok), /* placement delete */
    HLE_AS("SceLibstdcxx", "_ZNSt6_WinitC1Ev", ok), HLE_AS("SceLibstdcxx", "_ZNSt6_WinitD1Ev", ok),
    HLE_AS("SceLibstdcxx", "_ZNSt8ios_base4InitC1Ev", ok), HLE_AS("SceLibstdcxx", "_ZNSt8ios_base4InitD1Ev", ok),
    HLE_AS("SceLibstdcxx", "_Unwind_Resume", cxx_stop), HLE_AS("SceLibstdcxx", "__cxa_begin_catch", cxx_stop),
    HLE_AS("SceLibstdcxx", "__cxa_end_catch", cxx_stop), HLE_AS("SceLibstdcxx", "__cxa_rethrow", cxx_stop),
    HLE_AS("SceLibstdcxx", "__cxa_call_unexpected", cxx_stop), HLE_AS("SceLibstdcxx", "__snc_personality_v0", cxx_stop),
    HLE_AS("SceLibKernel", "__sce_aeabi_idiv0", div_zero), HLE_AS("SceLibKernel", "__sce_aeabi_ldiv0", ldiv_zero),
    HLE_AS("SceLibKernel", "sceClibMemcpy_safe", memcpy), HLE_AS("SceLibKernel", "sceClibMemmove", memmove),
    HLE_AS("SceLibKernel", "sceKernelCreateSema", sema_create), HLE_AS("SceLibKernel", "sceKernelWaitSema", sema_wait),
    HLE_AS("SceThreadmgr", "sceKernelSignalSema", sema_signal), HLE_AS("SceThreadmgr", "sceKernelDeleteSema", sema_delete),
    HLE_AS("SceThreadmgr", "sceKernelExitDeleteThread", exit_delete_thread),
    HLE_AS("SceLibKernel", "sceKernelGetThreadExitStatus", hle_thread_exit_status),
    HLE_AS("SceLibKernel", "sceKernelGetProcessTime", process_time), HLE_AS("SceLibKernel", "sceKernelWaitEventFlag", wait_event_flag),
    HLE_AS("SceLibKernel", "sceKernelLoadStartModule", load_start_module), HLE_AS("SceSysmem", "sceKernelGetFreeMemorySize", free_memory),
    HLE_AS("SceRtcUser", "sceRtcGetTickResolution", tick_resolution), HLE_AS("SceRtcUser", "sceRtcSetTick", set_tick),
    HLE_AS("SceRtcUser", "sceRtcTickAddTicks", tick_add), HLE_AS("SceDisplay", "sceDisplayWaitVblankStartMulti", wait_vblanks),
    HLE_AS("SceCommonDialog", "sceMsgDialogInit", msg_init), HLE_AS("SceCommonDialog", "sceMsgDialogGetStatus", msg_status),
    HLE_AS("SceCommonDialog", "sceMsgDialogTerm", msg_term), HLE_AS("SceCommonDialog", "sceMsgDialogGetResult", msg_result),
    HLE_AS("SceCommonDialog", "scePhotoImportDialogInit", photo_init), HLE_AS("SceCommonDialog", "scePhotoImportDialogGetStatus", photo_status),
    HLE_AS("SceCommonDialog", "scePhotoImportDialogTerm", photo_term), HLE_AS("SceCommonDialog", "scePhotoImportDialogGetResult", photo_result),
    HLE_AS("SceCommonDialog", "scePspSaveDataDialogInit", pspsave_init), HLE_AS("SceCommonDialog", "scePspSaveDataDialogContinue", ok),
    HLE_AS("SceCommonDialog", "scePspSaveDataDialogGetResult", pspsave_result),
    HLE_AS("SceCommonDialog", "scePspSaveDataDialogTerm", pspsave_term),
    HLE_AS("SceCommonDialog", "sceTwDialogInit", tw_init), HLE_AS("SceCommonDialog", "sceTwDialogGetStatus", tw_status),
    HLE_AS("SceCommonDialog", "sceTwDialogTerm", tw_term), HLE_AS("SceCommonDialog", "sceTwDialogGetResult", tw_result),
    HLE_AS("SceCommonDialog", "sceTwDialogAbort", tw_term),
    HLE_AS("SceCommonDialog", "sceSaveDataDialogGetResult", savedata_result), HLE_AS("SceCommonDialog", "sceSaveDataDialogSubClose", ok),
    HLE_AS("SceAppUtil", "sceAppUtilSaveDataSlotSearch", slot_search), HLE_AS("SceAppUtil", "sceAppUtilPspSaveDataGetDirNameList", not_there),
    HLE_AS("SceAppUtil", "sceAppUtilPspSaveDataLoad", not_there), HLE_AS("SceAppUtil", "sceAppUtilPhotoMount", ok),
    HLE_AS("SceAppUtil", "sceAppUtilPhotoUmount", ok), HLE_AS("ScePhotoExport", "scePhotoExportFromData", not_there),
    HLE_AS("SceNet", "sceNetRecvfrom", offline), HLE_AS("SceNet", "sceNetSendto", offline), HLE_AS("SceNet", "sceNetShutdown", ok),
    HLE_AS("SceNet", "sceNetSocketAbort", ok), HLE_AS("SceHttp", "sceHttpInit", ok), HLE_AS("SceHttp", "sceHttpTerm", ok),
    HLE_AS("SceSsl", "sceSslInit", ok), HLE_AS("SceSsl", "sceSslTerm", ok),
    HLE_AS("SceNetAdhocMatching", "sceNetAdhocMatchingAbortSendData", ok), HLE_AS("SceNetAdhocMatching", "sceNetAdhocMatchingGetMembers", offline),
    HLE_AS("SceNpScore", "sceNpScoreInit", ok), HLE_AS("SceNpScore", "sceNpScoreTerm", ok),
    HLE_AS("SceNpScore", "sceNpScoreCreateTitleCtx", offline), HLE_AS("SceNpScore", "sceNpScoreDeleteTitleCtx", ok),
    HLE_AS("SceNpScore", "sceNpScoreCreateRequest", offline), HLE_AS("SceNpScore", "sceNpScoreDeleteRequest", ok),
    HLE_AS("SceNpScore", "sceNpScoreAbortRequest", ok), HLE_AS("SceNpScore", "sceNpScorePollAsync", offline),
    HLE_AS("SceNpScore", "sceNpScoreGetBoardInfo", offline), HLE_AS("SceNpScore", "sceNpScoreRecordScore", offline),
    HLE_AS("SceNpScore", "sceNpScoreRecordScoreAsync", offline), HLE_AS("SceNpScore", "sceNpScoreGetRankingByNpId", offline),
    HLE_AS("SceNpScore", "sceNpScoreGetRankingByRange", offline), HLE_AS("SceNpScore", "sceNpScoreGetRankingByRangeAsync", offline),
    HLE_AS("SceNgs", "sceNgsAT9GetSectionDetails", at9_section),
    HLE_AS("ScePvf", "scePvfGetCharGlyphImage_Clip", glyph_clip), HLE_AS("ScePvf", "scePvfSetEmboldenRate", ok), HLE_AS("ScePvf", "scePvfSetSkewValue", ok),
};
const unsigned hle_extra_count = sizeof hle_extra_table / sizeof *hle_extra_table;
