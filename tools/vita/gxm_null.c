/* SPDX-License-Identifier: GPL-3.0-or-later
 * The Vita's graphics library without a picture: answers the game as dcrt's src/gxm does, draws nothing, and
 * counts frames and draw calls. It stands in for src/gxm so a game's start can be followed without a screen
 * or the shader translator. Frames are paced to 60 a second, as the real screen would.
 */
#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "gxm/gxm.h"
#include "hle.h"

#define BAD_POINTER ((int)0x805B0002)
#define LOG(...) fprintf(stderr, "[gxm-null] " __VA_ARGS__)

typedef struct { int32_t name; uint8_t kind, shape, semantic, semantic_index; uint32_t array, index; } Param;
typedef struct { uint32_t head[9]; uint32_t params, params_at; } Program;
typedef struct { const uint32_t *in_scene; float vertex[16384], fragment[16384]; } Context;

static void (*g_flip)(const void *);
static uint64_t g_start;
static unsigned g_frames, g_scenes, g_draws, g_textures, g_programs;

int gxm_null_present(const void *base, uint32_t width, uint32_t height)
{
    static const void *last;
    if (!last) LOG("first picture shown: %ux%u at %p\n", width, height, base);
    last = base;
    return 1;
}
int gxm_headless(void) { static int on = -1; if (on < 0) { const char *e = getenv("DCRT_HEADLESS"); on = e && *e && *e != '0'; } return on; }
void gxm_null_summary(const char *why)
{
    LOG("end (%s): %u frames, %u scenes, %u draws, %u shaders, %u textures set up\n", why, g_frames, g_scenes, g_draws, g_programs, g_textures);
}

static int ok(void) { return 0; }
/* What the game asks of the GPU, each value once: tells what the renderer must know (DCRT_TRACE_GXM=1). */
static void seen(const char *what, uint32_t a, uint32_t b, uint32_t c, uint32_t d)
{
    static struct { const char *what; uint32_t v[4]; } had[1024];
    static int n, on = -1;
    if (on < 0) { const char *e = getenv("DCRT_TRACE_GXM"); on = e && *e && *e != '0'; }
    if (!on) return;
    const uint32_t v[4] = {a, b, c, d};
    static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < n; i++) if (had[i].what == what && !memcmp(had[i].v, v, sizeof v)) { pthread_mutex_unlock(&lock); return; }
    if (n < 1024) { had[n].what = what; memcpy(had[n].v, v, sizeof v); if (++n == 1024) LOG("too many different values: later ones are not listed\n"); }
    pthread_mutex_unlock(&lock);
    LOG("uses %s %#x %#x %#x %#x (frame %u)\n", what, a, b, c, d, g_frames);
}
#define ONE(fn, what) static int fn(void *c, uint32_t a) { seen(what, a, 0, 0, 0); return 0; }
ONE(two_sided, "two-sided") ONE(front_program, "front fragment program") ONE(front_mode, "front polygon mode") ONE(back_mode, "back polygon mode")
ONE(cull, "cull") ONE(front_depth, "front depth func") ONE(back_depth, "back depth func") ONE(front_width, "front line width") ONE(back_width, "back line width")
ONE(viewport_on, "viewport mode") ONE(force_load, "depth force load") ONE(force_store, "depth force store") ONE(mag, "mag filter") ONE(min, "min filter") ONE(mip, "mip filter") ONE(addr_u, "u address") ONE(addr_v, "v address")
static int clip(void *c, uint32_t mode, uint32_t x0, uint32_t y0, uint32_t x1, uint32_t y1) { seen("region clip mode, whole screen", mode, !x0 && !y0 && x1 >= 959 && y1 >= 543, 0, 0); return 0; }
static int front_stencil(void *c, uint32_t f, uint32_t sf, uint32_t df, uint32_t dp, uint32_t m, uint32_t w) { seen("front stencil", f, sf, df, dp); return 0; }
static int back_stencil(void *c, uint32_t f, uint32_t sf, uint32_t df, uint32_t dp, uint32_t m, uint32_t w) { seen("back stencil", f, sf, df, dp); return 0; }
static int vertex_texture(void *c, uint32_t unit, const uint32_t *t) { seen("vertex texture, unit", unit, 0, 0, 0); return 0; }
static int release_program(void *s, void *p) { seen("program release", 1, 0, 0, 0); free(p); return 0; }
static int colour_surface(uint32_t *s, uint32_t format, uint32_t type, uint32_t scale, uint32_t reg, uint32_t w, uint32_t h, uint32_t stride, void *data) { seen("colour surface format, type, size, stride", format, type | scale, w << 16 | h, stride); return 0; }
static int depth_surface(uint32_t *s, uint32_t format, uint32_t type, uint32_t stride) { seen("depth surface format, type, stride", format, type, stride, 0); return 0; }
static int viewport(void *c, float xo, float xs, float yo, float ys, float zo, float zs) { seen("viewport x, y direction, depth range", xs > 0, ys > 0, (int)(zo * 10), (int)(zs * 10)); return 0; }
static int release(void *p) { free(p); return 0; }
static int block(void **out) { if (!out) return BAD_POINTER; *out = calloc(1, 64); return 0; }

static uint64_t now_ns(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec * 1000000000ull + ts.tv_nsec; }
void dc_reinstall_fault_handlers(const char *when);
static int initialize(const uint32_t *p)
{
    if (p) g_flip = (void (*)(const void *))(uintptr_t)p[2];
    g_start = now_ns();
    dc_reinstall_fault_handlers("start"); /* so being stopped ends with a summary */
    LOG("started\n");
    return 0;
}
static int create_context(const void *p, void **out) { if (!out) return BAD_POINTER; *out = calloc(1, sizeof(Context)); return 0; }
static int create_target(const void *p, void **out) { return block(out); }
static int create_patcher(const void *p, void **out) { return block(out); }
static int reserve_vertex(Context *c, void **out) { if (!c || !out) return BAD_POINTER; *out = c->vertex; return 0; }
static int reserve_fragment(Context *c, void **out) { if (!c || !out) return BAD_POINTER; *out = c->fragment; return 0; }

static int register_program(void *patcher, const Program *p, const void **id)
{
    if (!p || !id) return BAD_POINTER;
    if (p->head[0] != 0x00505847) LOG("shader %p does not start with GXP\n", (const void *)p);
    g_programs++;
    *id = p;
    return 0;
}
static int vertex_program(void *patcher, const void *id, const void *attr, uint32_t n, const void *streams, uint32_t m, void **out)
{
    const uint8_t *a = attr; /* stream u16, offset u16, format u8, count u8, register u16 */
    for (uint32_t i = 0; a && i < n; i++, a += 8) seen("vertex attribute format, count", a[4], a[5], 0, 0);
    const uint16_t *s = streams; /* stride u16, index source u16 */
    for (uint32_t i = 0; s && i < m; i++) seen("vertex stream index source", s[2 * i + 1], 0, 0, 0);
    return block(out);
}
static int fragment_program(void *patcher, const void *id, uint32_t format, uint32_t msaa, const void *blend, const void *vertex, void **out)
{
    uint32_t b = 0; if (blend) memcpy(&b, blend, 4);
    seen("fragment output, msaa, blend", format, msaa, blend != 0, b);
    return block(out);
}

static const Param *find_parameter(const Program *p, const char *name)
{
    if (!p || !name) return NULL;
    const Param *q = (const Param *)((const char *)&p->params_at + p->params_at);
    for (uint32_t i = 0; i < p->params; i++, q++)
        if (!strcmp((const char *)q + q->name, name)) return q;
    LOG("shader %p has no parameter %s\n", (const void *)p, name);
    return NULL;
}
static const Program *program_of(const Program *id) { return id; }
static uint32_t category(const Param *q) { return q ? q->kind & 15 : 0; }
static uint32_t resource_index(const Param *q) { return q ? q->index : 0; }

/* The four control words of a texture; the game reads the format back. */
static int texture(uint32_t *t, const void *data, uint32_t format, uint32_t w, uint32_t h, uint32_t mips, uint32_t type, int powers)
{
    if (!t) return BAD_POINTER;
    g_textures++;
    seen("texture format, type", format, type, 0, 0);
    t[0] = ((mips - 1) & 15) << 17 | 31u << 21 | (format & 0x80000000u);
    t[1] = (powers ? (uint32_t)__builtin_ctz(h ? h : 1) | (uint32_t)__builtin_ctz(w ? w : 1) << 16 : ((h - 1) & 0xfff) | ((w - 1) & 0xfff) << 12) | (format & 0x1f000000u) | type << 29;
    t[2] = (uint32_t)(uintptr_t)data & ~3u;
    t[3] = ((format >> 12) & 7) << 28 | 1u << 31;
    return 0;
}
static int tex_linear(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t m) { return texture(t, d, f, w, h, m, 3, 0); }
static int tex_swizzled(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t m) { return texture(t, d, f, w, h, m, 0, 1); }
static int tex_swizzled_any(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t m) { return texture(t, d, f, w, h, m, 5, 0); }
static int tex_cube(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t m) { return texture(t, d, f, w, h, m, 2, 1); }
static int tex_cube_any(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t m) { return texture(t, d, f, w, h, m, 7, 0); }
static int tex_strided(uint32_t *t, const void *d, uint32_t f, uint32_t w, uint32_t h, uint32_t bytes) { return texture(t, d, f, w, h, 1, 6, 0); }
static uint32_t tex_format(const uint32_t *t) { return (t[0] & 0x80000000u) | (t[1] & 0x1f000000u) | ((t[3] >> 28) & 7) << 12; }

static int begin_scene(void) { g_scenes++; return 0; }
static unsigned g_frame_draws, g_most_draws;
static int draw(void *c, uint32_t prim, uint32_t format) { g_draws++; g_frame_draws++; seen("primitive, index format", prim, format, 0, 0); return 0; }
static int end_scene(Context *c, const uint32_t *vertex, const uint32_t *fragment)
{
    if (vertex && vertex[0]) *(volatile uint32_t *)(uintptr_t)vertex[0] = vertex[1];
    if (fragment && fragment[0]) *(volatile uint32_t *)(uintptr_t)fragment[0] = fragment[1];
    return 0;
}
static int queue_flip(void *old, void *new, const void *data)
{
    static uint64_t next;
    struct timespec ts;
    const uint64_t now = now_ns();
    next = next + 16666667 > now ? next + 16666667 : now;
    ts.tv_sec = next / 1000000000; ts.tv_nsec = next % 1000000000;
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
    if (g_flip) g_flip(data);
    static unsigned draws, scenes;
    if (g_frame_draws > g_most_draws) g_most_draws = g_frame_draws;
    g_frame_draws = 0;
    if (++g_frames <= 3 || g_frames % 300 == 0) {
        LOG("%5.1f s, frame %u: %u scenes and %u draws since the last line (at most %u a frame), %u shaders, %u textures set up\n", (now_ns() - g_start) / 1e9, g_frames, g_scenes - scenes, g_draws - draws, g_most_draws, g_programs, g_textures);
        g_most_draws = 0;
        scenes = g_scenes; draws = g_draws;
    }
    return 0;
}

#define G(name, fn) HLE_AS("SceGxm", "sceGxm" name, fn)
const HleNamed hle_gxm_null_table[] = {
    G("Initialize", initialize), G("Terminate", ok), G("MapMemory", ok), G("MapVertexUsseMemory", ok), G("MapFragmentUsseMemory", ok),
    G("CreateContext", create_context), G("DestroyContext", release), G("CreateRenderTarget", create_target), G("DestroyRenderTarget", release),
    G("SyncObjectCreate", block), G("SyncObjectDestroy", release), G("ShaderPatcherCreate", create_patcher), G("ShaderPatcherDestroy", release),
    G("ShaderPatcherRegisterProgram", register_program), G("ShaderPatcherUnregisterProgram", ok),
    G("ShaderPatcherCreateVertexProgram", vertex_program), G("ShaderPatcherCreateFragmentProgram", fragment_program),
    G("ShaderPatcherReleaseVertexProgram", release_program), G("ShaderPatcherReleaseFragmentProgram", release_program),
    G("ProgramFindParameterByName", find_parameter), G("ProgramParameterGetResourceIndex", resource_index),
    G("ReserveVertexDefaultUniformBuffer", reserve_vertex), G("SetUniformDataF", ok),
    G("TextureInitLinear", tex_linear), G("TextureInitSwizzled", tex_swizzled), G("TextureInitSwizzledArbitrary", tex_swizzled_any),
    G("TextureInitCube", tex_cube), G("TextureInitCubeArbitrary", tex_cube_any), G("TextureGetFormat", tex_format),
    G("TextureSetMagFilter", mag), G("TextureSetMinFilter", min), G("TextureSetPalette", ok), G("TextureSetUAddrMode", addr_u), G("TextureSetVAddrMode", addr_v),
    G("ColorSurfaceInit", colour_surface), G("DepthStencilSurfaceInit", depth_surface), G("DepthStencilSurfaceSetBackgroundDepth", ok), G("DepthStencilSurfaceSetBackgroundStencil", ok),
    G("BeginScene", begin_scene), G("EndScene", end_scene), G("Draw", draw), G("SetVertexProgram", ok), G("SetFragmentProgram", ok),
    G("SetVertexStream", ok), G("SetVertexTexture", vertex_texture), G("SetFragmentTexture", ok), G("SetCullMode", cull), G("SetFrontDepthFunc", front_depth),
    G("SetFrontDepthWriteEnable", ok), G("SetFrontFragmentProgramEnable", front_program), G("SetFrontStencilFunc", front_stencil), G("SetFrontStencilRef", ok),
    G("DisplayQueueAddEntry", queue_flip), G("DisplayQueueFinish", ok), G("Finish", ok), G("PadHeartbeat", ok),
    G("ReserveFragmentDefaultUniformBuffer", reserve_fragment), G("ProgramParameterGetCategory", category), G("ShaderPatcherGetProgramFromId", program_of), G("TextureInitLinearStrided", tex_strided),
    G("DepthStencilSurfaceSetForceLoadMode", force_load), G("DepthStencilSurfaceSetForceStoreMode", force_store), G("SetBackDepthFunc", back_depth), G("SetBackLineFillLastPixelEnable", ok), G("SetBackPointLineWidth", back_width),
    G("SetBackPolygonMode", back_mode), G("SetBackStencilFunc", back_stencil), G("SetBackStencilRef", ok), G("SetFrontLineFillLastPixelEnable", ok), G("SetFrontPointLineWidth", front_width),
    G("SetFrontPolygonMode", front_mode), G("SetRegionClip", clip), G("SetTwoSidedEnable", two_sided), G("SetViewport", viewport), G("SetViewportEnable", viewport_on),
    G("TextureSetMipFilter", mip), G("UnmapFragmentUsseMemory", ok), G("UnmapMemory", ok), G("UnmapVertexUsseMemory", ok),
};
const unsigned hle_gxm_null_count = sizeof hle_gxm_null_table / sizeof *hle_gxm_null_table;
