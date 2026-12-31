/* 32-bit test of the GLES bridge: hello32 <seconds> <draws a frame> <triangle size>. Turning triangles, the frame rate and the middle pixel on stderr. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <SDL2/SDL.h>
#include <SDL2/SDL_opengles2.h>
#define F(r, n, a) static r (*n) a
F(int, Init, (Uint32)); F(SDL_Window *, Create, (const char *, int, int, int, int, Uint32)); F(void *, Ctx, (SDL_Window *)); F(int, Attr, (int, int));
F(void *, Proc, (const char *)); F(void, Swap, (SDL_Window *)); F(int, Interval, (int)); F(const char *, Err, (void)); F(void, Size, (SDL_Window *, int *, int *));
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
#define G(t, n) t n = (t)Proc("gl" #n); if (!n) { fprintf(stderr, "no gl" #n "\n"); return 3; }
int main(int c, char **v)
{
    double secs = c > 1 ? atof(v[1]) : 6; int draws = c > 2 ? atoi(v[2]) : 1; const float size = c > 3 ? atof(v[3]) : 1;
    void *h = dlopen("./libdcglshim.so", RTLD_NOW); if (!h) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define L(p, n) if (!(*(void **)&p = dlsym(h, n))) { fprintf(stderr, "no %s\n", n); return 1; }
    L(Create, "SDL_CreateWindow") L(Ctx, "SDL_GL_CreateContext") L(Attr, "SDL_GL_SetAttribute") L(Proc, "SDL_GL_GetProcAddress") L(Swap, "SDL_GL_SwapWindow")
    L(Interval, "SDL_GL_SetSwapInterval") L(Err, "SDL_GetError") L(Size, "SDL_GL_GetDrawableSize")
    Attr(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES); Attr(SDL_GL_CONTEXT_MAJOR_VERSION, 3); Attr(SDL_GL_CONTEXT_MINOR_VERSION, 1);
    SDL_Window *w = Create("test", 0, 0, 640, 480, SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN); if (!w) { fprintf(stderr, "window: %s\n", Err()); return 2; }
    if (!Ctx(w)) { fprintf(stderr, "context: %s\n", Err()); return 2; }
    Interval(1); int W = 0, H = 0; Size(w, &W, &H);
    G(PFNGLGETSTRINGPROC, GetString) G(PFNGLCREATESHADERPROC, CreateShader) G(PFNGLSHADERSOURCEPROC, ShaderSource) G(PFNGLCOMPILESHADERPROC, CompileShader)
    G(PFNGLCREATEPROGRAMPROC, CreateProgram) G(PFNGLATTACHSHADERPROC, AttachShader) G(PFNGLLINKPROGRAMPROC, LinkProgram) G(PFNGLUSEPROGRAMPROC, UseProgram)
    G(PFNGLGETUNIFORMLOCATIONPROC, GetUniformLocation) G(PFNGLUNIFORM1IPROC, Uniform1i) G(PFNGLCLEARCOLORPROC, ClearColor) G(PFNGLCLEARPROC, Clear)
    G(PFNGLDRAWARRAYSPROC, DrawArrays) G(PFNGLVIEWPORTPROC, Viewport) G(PFNGLREADPIXELSPROC, ReadPixels) G(PFNGLGETERRORPROC, GetError)
    fprintf(stderr, "32-bit program (pointer %d bytes), %dx%d, %s, %s\n", (int)sizeof(void *), W, H, (char *)GetString(GL_RENDERER), (char *)GetString(GL_VERSION));
    char vs_text[512]; const char *vs = vs_text; snprintf(vs_text, sizeof vs_text, "#version 310 es\nuniform int a;out vec3 c;void main(){float t=float(a)*.001+float(gl_VertexID)*2.0944;c=vec3(gl_VertexID==0,gl_VertexID==1,gl_VertexID==2);gl_Position=vec4(cos(t)*.7*%f,sin(t)*.9*%f,0,1);}", size, size);
    const char *fs = "#version 310 es\nprecision mediump float;in vec3 c;out vec4 o;void main(){o=vec4(c,1);}";
    GLuint p = CreateProgram(), s; s = CreateShader(GL_VERTEX_SHADER); ShaderSource(s, 1, &vs, 0); CompileShader(s); AttachShader(p, s);
    s = CreateShader(GL_FRAGMENT_SHADER); ShaderSource(s, 1, &fs, 0); CompileShader(s); AttachShader(p, s); LinkProgram(p); UseProgram(p);
    GLint a = GetUniformLocation(p, "a"); Viewport(0, 0, W, H); double t0 = now(), last = t0, worst = 0; int n = 0;
    while (now() - t0 < secs) {
        ClearColor(.1f, .1f, .3f, 1); Clear(GL_COLOR_BUFFER_BIT);
        for (int i = 0; i < draws; i++) { Uniform1i(a, (int)((now() - t0) * 1000) + i); DrawArrays(GL_TRIANGLES, 0, 3); }
        if (++n == 30) { unsigned char q[4] = {0}; ReadPixels(W / 2, H / 2, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, q); fprintf(stderr, "middle pixel %d %d %d, error %x\n", q[0], q[1], q[2], GetError()); }
        Swap(w); double e = now(); if (n > 31 && e - last > worst) worst = e - last; last = e;
    }
    fprintf(stderr, "%d draws a frame, size %g: %.1f fps, slowest %.1f ms\n", draws, size, n / (now() - t0), worst * 1000); return 0;
}
