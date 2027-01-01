/* SPDX-License-Identifier: GPL-3.0-or-later
 * L2 shows the picture at the Vita's own 960x544 pixels, one on one of the panel's 640x480, and again the whole of it. While
 * R2 is held the left stick moves over it. The RG DS has a right stick, which is what the games take L2 and R2 for, so they
 * do not get these two. video.c calls zoom_input and zoom_shown with its lock held; gxm.cpp asks zoom_want as it begins a
 * picture and says with zoom_show what the picture it hands over was drawn for. */
#include <math.h>
#include <stdatomic.h>
#include <stdio.h>
#include "zoom.h"

enum { L2 = 0x0400, R2 = 0x0800, FAR_X = ZOOM_PW - ZOOM_W, FAR_Y = ZOOM_PH - ZOOM_H };
#define SPEED 450.0f   /* pixels a second with the stick at its end */
static _Atomic uint32_t g_want, g_view;
static _Atomic int g_fits;

/* Each look at the pad. 1 when it has just zoomed in. */
int zoom_input(uint32_t *buttons, uint8_t *lx, uint8_t *ly, int64_t ms, int may)
{
    static int on, was, kept;   /* kept: the stick was the zoom's and has not come back to the middle */
    static int64_t last;
    static float x = FAR_X / 2, y = FAR_Y;   /* the middle of the lower edge, where the games have their words */
    const int64_t passed = ms - last;
    const float dt = passed < 0 ? 0 : passed > 50 ? 0.05f : (float)passed * 0.001f;
    last = ms;
    if (!(may & ZOOM_MAY) || !atomic_load(&g_fits)) {
        on = was = kept = 0;
        atomic_store(&g_want, 0);
        return 0;
    }
    const int l2 = (*buttons & L2) != 0, r2 = (*buttons & R2) != 0, pressed = l2 && !was;
    *buttons &= ~(uint32_t)(L2 | R2);
    was = l2;
    if (pressed) {
        on = !on;
        fprintf(stderr, "[zoom] %s at %d,%d\n", on ? "in" : "out", (int)(x + 0.5f), (int)(y + 0.5f));
    }
    const float dx = ((float)*lx - 128) / 127, dy = ((float)*ly - 128) / 127, far = hypotf(dx, dy), still = 0.19f;
    if (on && r2) {
        kept = 1;
        if (far > still) {
            const float m = ((far > 1 ? 1 : far) - still) / (1 - still), step = SPEED * m * sqrtf(m) * dt / far;
            x = fminf(fmaxf(x + dx * step, 0), FAR_X);
            y = fminf(fmaxf(y + dy * step, 0), FAR_Y);
        }
    } else if (far <= still && !(may & ZOOM_HELD)) kept = 0;
    if (kept) *lx = *ly = 128;
    atomic_store(&g_want, !on ? 0 : ZOOM_ON | (may & ZOOM_ALL ? 0 : ZOOM_CUT | (may & ZOOM_FINE ? ZOOM_SHARP : 0)) |
                                       (uint32_t)(x + 0.5f) | (uint32_t)(y + 0.5f) << 10);
    return pressed && on;
}

uint32_t zoom_want(void) { return atomic_load(&g_want); }

/* The view the next shown picture was cut to; 0: it is whole, and may be shown as the player has it now. */
void zoom_show(uint32_t view) { atomic_store(&g_view, view); }

/* Whether a panel of sw x sh shows its picture of pw x ph zoomed, and from where. */
int zoom_shown(int sw, int sh, uint32_t pw, uint32_t ph, int *x, int *y)
{
    atomic_store(&g_fits, sw == ZOOM_W && sh == ZOOM_H);
    uint32_t v = atomic_load(&g_view);
    if (!(v & ZOOM_CUT)) v = atomic_load(&g_want);
    if (!(v & ZOOM_ON) || sw != ZOOM_W || sh != ZOOM_H || pw != ZOOM_PW || ph != ZOOM_PH) return 0;
    *x = v & 1023; *y = v >> 10 & 1023;
    return 1;
}
