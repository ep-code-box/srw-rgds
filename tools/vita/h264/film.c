/* SPDX-License-Identifier: GPL-3.0-or-later
 * The pictures of the games' films: H.264 through FFmpeg's decoder (h264/build.sh), for sceAvcdec* in srwz3.c.
 */
#include <libavcodec/avcodec.h>
#include <libavutil/error.h>
#include <stdio.h>
#include <string.h>
#include "film.h"

struct Film { AVCodecContext *c; AVPacket *in; AVFrame *out, *last; unsigned said; int ending; };

static void why(Film *f, const char *what, int e)
{
    char s[96];
    if (f->said++ < 5) { av_strerror(e, s, sizeof s); fprintf(stderr, "[z3] film: %s: %s\n", what, s); }
}

void film_free(Film *f)
{
    if (!f) return;
    avcodec_free_context(&f->c); av_packet_free(&f->in); av_frame_free(&f->out); av_frame_free(&f->last); av_free(f);
}

Film *film_new(void)
{
    av_log_set_level(AV_LOG_QUIET); /* a damaged film would fill the log */
    Film *f = av_mallocz(sizeof *f);
    const AVCodec *h264 = avcodec_find_decoder(AV_CODEC_ID_H264);
    if (!f || !h264) { film_free(f); return NULL; }
    f->c = avcodec_alloc_context3(h264); f->in = av_packet_alloc(); f->out = av_frame_alloc(); f->last = av_frame_alloc();
    /* Three pictures at once, one a core: a picture alone takes nearly the 33 ms there are for it when the RG DS saves power. They come out
     * two pieces later with the times they belong to, and film_feed(NULL) gives the last ones. */
    if (f->c) { f->c->thread_count = 3; f->c->thread_type = FF_THREAD_FRAME; }
    int e = f->c && f->in && f->out && f->last ? avcodec_open2(f->c, h264, NULL) : AVERROR(ENOMEM);
    if (e < 0) { why(f, "no decoder", e); film_free(f); return NULL; }
    return f;
}

void film_forget(Film *f) { if (f) { avcodec_flush_buffers(f->c); av_frame_unref(f->last); f->ending = 0; } }

int film_feed(Film *f, const void *data, uint32_t bytes, uint64_t time)
{
    int e = -1;
    if (!data) { f->ending = 1; e = avcodec_send_packet(f->c, NULL); } /* no more: the pictures still held come out */
    else if (bytes && bytes < 1u << 24 && (e = av_new_packet(f->in, (int)bytes)) >= 0) { /* a copy: the decoder reads a little past the end */
        memcpy(f->in->data, data, bytes);
        f->in->pts = (int64_t)time;
        if (f->ending) film_forget(f); /* another film after the end of one: the decoder starts anew */
        e = avcodec_send_packet(f->c, f->in);
        av_packet_unref(f->in);
    }
    if (e < 0 && e != AVERROR_EOF) why(f, "picture not decoded", e);
    return e;
}

/* The picture shown last once more, as Y and then CbCr, both with the caller's pitch: 1, or 0 when there was none. */
int film_again(Film *f, uint8_t *to, uint32_t pitch, uint32_t height, uint32_t size[2])
{
    const AVFrame *p = f->last;
    if (!p->data[0]) return 0;
    const uint32_t w = (uint32_t)p->width < pitch ? (uint32_t)p->width : pitch, h = (uint32_t)p->height < height ? (uint32_t)p->height : height;
    for (uint32_t y = 0; y < h; y++) memcpy(to + (size_t)y * pitch, p->data[0] + (ptrdiff_t)y * p->linesize[0], w);
    uint8_t *c = to + (size_t)pitch * height;
    for (uint32_t y = 0; y < h / 2; y++) {
        const uint8_t *u = p->data[1] + (ptrdiff_t)y * p->linesize[1], *v = p->data[2] + (ptrdiff_t)y * p->linesize[2];
        uint8_t *o = c + (size_t)y * pitch;
        for (uint32_t x = 0; x < w / 2; x++) { o[2 * x] = u[x]; o[2 * x + 1] = v[x]; }
    }
    size[0] = w; size[1] = h;
    return 1;
}

/* The next picture, in the same form: 1, or 0 when there is none yet. */
int film_take(Film *f, uint8_t *to, uint32_t pitch, uint32_t height, uint64_t *time, uint32_t size[2])
{
    int e, tries = 32; /* at the end, a damaged picture must not hide the good ones after it */
    do e = avcodec_receive_frame(f->c, f->out); while (e < 0 && e != AVERROR(EAGAIN) && e != AVERROR_EOF && f->ending && --tries);
    if (e < 0) { if (e != AVERROR(EAGAIN) && e != AVERROR_EOF) why(f, "no picture", e); return 0; }
    if (f->out->format != AV_PIX_FMT_YUV420P && f->out->format != AV_PIX_FMT_YUVJ420P) { why(f, "pictures are not 4:2:0", AVERROR_PATCHWELCOME); av_frame_unref(f->out); return 0; }
    *time = (uint64_t)f->out->pts;
    av_frame_unref(f->last); av_frame_move_ref(f->last, f->out);
    return film_again(f, to, pitch, height, size);
}
