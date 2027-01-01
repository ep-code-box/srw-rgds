/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef SRW_ZOOM_H
#define SRW_ZOOM_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* What settings.c knows of it: whether L2 may zoom, whether to draw it at the Vita's own size, and whether the whole picture
 * is wanted now (the menu is open, or a screenshot or a film is made), and whether the menu has the pad. */
enum { ZOOM_MAY = 1, ZOOM_FINE = 2, ZOOM_ALL = 4, ZOOM_HELD = 8 };
/* A view in one word: x in bits 0-9 and y in 10-19, the picture's place at the panel's top left corner, and these. */
#define ZOOM_ON 0x80000000u    /* zoomed in */
#define ZOOM_SHARP 0x40000000u /* drawn at the Vita's own size */
#define ZOOM_CUT 0x20000000u   /* only what the panel shows is drawn */
#define ZOOM_W 640   /* the panel */
#define ZOOM_H 480
#define ZOOM_PW 960  /* the picture */
#define ZOOM_PH 544
int zoom_input(uint32_t *buttons, uint8_t *lx, uint8_t *ly, int64_t ms, int may);
uint32_t zoom_want(void);
void zoom_show(uint32_t view);
int zoom_shown(int sw, int sh, uint32_t pw, uint32_t ph, int *x, int *y);
#ifdef __cplusplus
}
#endif
#endif
