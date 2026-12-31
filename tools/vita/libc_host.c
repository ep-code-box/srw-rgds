/* SPDX-License-Identifier: GPL-3.0-or-later
 * What the Vita's own C library asks of the system, for games that run it (dcrt --lib libc.elf) instead of the
 * native stand-ins: files through SceFios2, clocks, thread storage, module lookup for C++ exceptions.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include "hle.h"
#include "loader.h"

#define LOG(...) fprintf(stderr, "[libc] " __VA_ARGS__)
#define FIOS_BAD_PATH ((int)0x80820005)

uint32_t hle_process_param;
static uint32_t process_param(void) { return hle_process_param; }
static int ok(void) { return 0; }

/* ---- files ---- */

static int trace(void) { static int on = -1; if (on < 0) on = getenv("DCRT_TRACE_IO") != NULL; return on; }
static int fh_open(const void *attr, int32_t *out, const char *path, const uint32_t *params, int mode)
{
    const uint32_t f = params ? params[0] : 1;
    char host[1024];
    int fd = hle_map_path(path, host, sizeof host) ? -1 : open(host, ((f & 3) == 3 ? O_RDWR : f & 2 ? O_WRONLY : O_RDONLY) | (f & 4 ? O_APPEND : 0) | (f & 8 ? O_CREAT : 0) | (f & 16 ? O_TRUNC : 0) | O_CLOEXEC, 0644);
    if (trace()) LOG("open %s flags %#x -> %d\n", path, f, fd);
    if (fd < 0) return FIOS_BAD_PATH;
    *out = fd;
    return 0;
}
static int fh_close(const void *attr, int fd) { return close(fd) ? (int)0x80820001 : 0; }
static int64_t fh_read(const void *attr, int fd, void *p, int64_t n) { const ssize_t r = read(fd, p, (size_t)n); return r < 0 ? (int)0x80820001 : r; }
static int64_t fh_write(const void *attr, int fd, const void *p, int64_t n) { const ssize_t r = write(fd, p, (size_t)n); return r < 0 ? (int)0x80820001 : r; }
static int64_t fh_seek(int fd, int64_t at, int from) { const off64_t r = lseek64(fd, at, from); return r < 0 ? (int)0x80820001 : r; }
static int fh_valid(int fd) { return fcntl(fd, F_GETFD) >= 0; }
static int path_do(const char *path, int (*fn)(const char *)) { char h[1024]; return hle_map_path(path, h, sizeof h) || fn(h) ? FIOS_BAD_PATH : 0; }
static int make_dir(const char *h) { return mkdir(h, 0755) && errno != EEXIST; }
static int fios_delete(const void *attr, const char *p) { return path_do(p, unlink); }
static int fios_mkdir(const void *attr, const char *p) { return path_do(p, make_dir); }
static int fios_rmdir(const void *attr, const char *p) { return path_do(p, rmdir); }
static int fios_truncate(const void *attr, const char *p, int64_t n) { char h[1024]; return hle_map_path(p, h, sizeof h) || truncate64(h, n) ? FIOS_BAD_PATH : 0; }
static int fios_rename(const void *attr, const char *a, const char *b) { char h[1024], g[1024]; return hle_map_path(a, h, sizeof h) || hle_map_path(b, g, sizeof g) || rename(h, g) ? FIOS_BAD_PATH : 0; }

/* ---- time ---- */

static uint32_t libc_clock(void) { static uint64_t start; struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); const uint64_t now = t.tv_sec * 1000000ull + t.tv_nsec / 1000; if (!start) start = now; return (uint32_t)(now - start); }
/* The Vita's struct tm ends after tm_isdst; the native one is 8 bytes longer. */
#define VITA_TM 36
static void *tm_out(void *out, const struct tm *t) { if (!t) return NULL; memcpy(out, t, VITA_TM); return out; }
static void *vita_gmtime(const time_t *at, void *out) { struct tm t; return tm_out(out, gmtime_r(at, &t)); }
static void *vita_localtime(const time_t *at, void *out) { struct tm t; return tm_out(out, localtime_r(at, &t)); }
static time_t vita_mktime(void *io) { struct tm t = {0}; memcpy(&t, io, VITA_TM); const time_t r = mktime(&t); memcpy(io, &t, VITA_TM); return r; }
_Static_assert(sizeof(time_t) == 4 && sizeof(struct timeval) == 8, "the Vita's time_t is 32 bits");
static int fd_in(void) { return 0; }
static int fd_err(void) { return 2; } /* stdout too: one log */

/* ---- threads and modules ---- */

static void *tls_address(uint32_t key) { static __thread uint32_t slot[1024]; return key < 1024 ? &slot[key] : NULL; }
static int try_lock(uint32_t *work, int n)
{
    pthread_mutex_t *m = (pthread_mutex_t *)(uintptr_t)work[0];
    if (!m) return SCE_KERNEL_ERROR_UNKNOWN_UID;
    if (pthread_mutex_trylock(m)) return (int)0x80028185; /* somebody has it */
    while (--n > 0) pthread_mutex_lock(m);
    return 0;
}
/* The C++ unwinder finds a function's tables through this. */
static int module_by_addr(uint32_t addr, uint32_t *out)
{
    const VitaModule *m = loader_module_at(addr);
    if (!m) return (int)0x8002D082;
    const uint32_t base = m->segments[0].vaddr;
    const uint8_t *info = (const uint8_t *)(uintptr_t)(base + m->module_info_offset);
    memset(out, 0, 0x1B8);
    out[0] = 0x1B8;
    memcpy((uint8_t *)out + 12, info + 4, 27);
    out[0x2C / 4] = m->module_start;
    for (int i = 0; i < 4; i++) { /* exidx top and bottom, extab top and bottom */
        uint32_t v;
        memcpy(&v, info + 76 + 4 * i, 4);
        out[0x38 / 4 + i] = v ? base + v : 0;
    }
    for (uint32_t i = 0, n = 0; i < m->num_segments && n < 4; i++)
        if (m->segments[i].type == 1) {
            uint32_t *s = out + 0x154 / 4 + 6 * n++;
            s[0] = 24; s[1] = m->segments[i].flags; s[2] = m->segments[i].vaddr; s[3] = m->segments[i].memsz;
        }
    return 0;
}
static int leave(int code) { LOG("the game ended with %d\n", code); void dcrt_perf_summary(const char *); dcrt_perf_summary("exit"); _exit(code & 255); }
static int abort_handler(void) { LOG("abort\n"); abort(); }

#define F(n, fn) HLE_AS("SceFios2", "sceFios" n, fn)
#define P(n, fn) HLE_AS("SceProcessmgr", "sceKernel" n, fn)
#define K(n, fn) HLE_AS("SceLibKernel", "sceKernel" n, fn)
const HleNamed hle_libc_host_table[] = {
    F("FHOpenWithModeSync", fh_open), F("FHCloseSync", fh_close), F("FHReadSync", fh_read), F("FHWriteSync", fh_write), F("FHSeek", fh_seek),
    F("IsValidHandle", fh_valid), F("DeleteSync", fios_delete), F("DirectoryCreateSync", fios_mkdir), F("DirectoryDeleteSync", fios_rmdir),
    F("FileTruncateSync", fios_truncate), F("RenameSync", fios_rename),
    P("GetProcessParam", process_param), P("GetStdin", fd_in), P("GetStdout", fd_err), P("GetStderr", fd_err), P("CallAbortHandler", abort_handler),
    P("LibcClock", libc_clock), P("LibcTime", time), P("LibcGettimeofday", gettimeofday), P("LibcGmtime_r", vita_gmtime), P("LibcLocaltime_r", vita_localtime), P("LibcMktime", vita_mktime),
    K("GetTLSAddr", tls_address), K("RegisterThreadEventHandler", ok), HLE_AS("SceThreadmgr", "sceKernelUnregisterThreadEventHandler", ok),
    K("GetModuleInfoByAddr", module_by_addr), K("CallModuleExit", ok), K("ExitProcess", leave), K("TryLockLwMutex", try_lock),
    HLE_AS("SceLibKernel", "sceClibSnprintf", snprintf), HLE_AS("SceLibKernel", "sceIoChstat", ok), HLE_AS("SceSysmem", "sceKernelFindMemBlockByAddr", hle_memblock_at),
};
const unsigned hle_libc_host_count = sizeof hle_libc_host_table / sizeof *hle_libc_host_table;
