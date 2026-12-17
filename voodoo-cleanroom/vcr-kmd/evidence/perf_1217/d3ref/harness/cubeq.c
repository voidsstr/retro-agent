/* cubeq.c - does this OpenGL divide a cube-map lookup by q, and does d3noq.dll undo it - for a cube
   map only?
   1. Six solid cube faces (+X red, -X cyan, +Y green, -Y magenta, +Z blue, -Z yellow); three quads
      with texcoord (s, t, r) = (1, 0.1, 0.1) - direction +X - and q = 1, -1, -0.25. The GL spec
      ignores q for a cube map ("q ... merely scales the vector"): red three times. An OpenGL that
      divides answers red, cyan, cyan.
   2. DOOM 3's ARB-path reflection setup on that cube map: GL_REFLECTION_MAP texgen on S, T, R and the
      TRANSPOSED modelview as the texture matrix, which puts the modelview's translation into q
      (q' = t.r + 1), for a plane whose reflection is +Z: q' = +500 r_z + 1 and -500 r_z + 1. Drawn
      with glDrawElements three ways: opengl32's own, d3noq.dll's export, and this EXE's import slot
      after d3noq.dll (beside the exe) has loaded - the path DOOM 3 takes. Through d3noq: +Z always.
   3. The same kind of matrix on a 2D texture (texel (0,0) red, (1,0) green, (0,1) blue, (1,1)
      yellow; nearest, repeat): texcoord (0.25, 0.25, 1, 1) and a q row giving q' = -1. GL divides a
      2D lookup by q: (-0.25, -0.25) wraps to (0.75, 0.75), yellow; with q stripped it would read
      red. d3noq must leave it alone: yellow all three ways.
   Build and run: run_cubeq.sh. */
#include <windows.h>
#include <GL/gl.h>
#include <stdio.h>
#include <string.h>
#ifndef GL_TEXTURE_CUBE_MAP
#define GL_TEXTURE_CUBE_MAP 0x8513
#define GL_TEXTURE_CUBE_MAP_POSITIVE_X 0x8515
#endif
#ifndef GL_REFLECTION_MAP
#define GL_REFLECTION_MAP 0x8512
#endif

typedef void (APIENTRY *de_t)(GLenum, GLsizei, GLenum, const GLvoid *);
static de_t de_real, de_noq;

static const unsigned char face[6][3] = {{255,0,0},{0,255,255},{0,255,0},{255,0,255},{0,0,255},{255,255,0}};
static const char *fname[6] = {"+X red","-X cyan","+Y green","-Y magenta","+Z blue","-Z yellow"};
static const char *cname[6] = {"red","cyan","green","magenta","blue","yellow"};
static const char *pathname[3] = {"opengl32:       ", "d3noq export:   ", "EXE import slot:"};

static void say(int x, int y, const char *what, int cube)
{
    unsigned char p[4];
    int k, best = -1, bd = 1 << 30;
    glReadPixels(x, y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, p);
    for (k = 0; k < 6; k++) {
        int d = 0, c;
        for (c = 0; c < 3; c++)
            d += (p[c] - face[k][c]) * (p[c] - face[k][c]);
        if (d < bd) { bd = d; best = k; }
    }
    printf("%-60s (%3d,%3d,%3d) = %s\n", what, p[0], p[1], p[2], cube ? fname[best] : cname[best]);
}

/* one quad through path 0 (opengl32's glDrawElements), 1 (d3noq's export) or 2 (a plain call, through
   this EXE's import slot); noinline so the slot is read here, after d3noq.dll has loaded */
static void __attribute__((noinline)) draw_quad(int path)
{
    static const GLushort idx[4] = {0, 1, 2, 3};
    if (path == 0)
        de_real(GL_QUADS, 4, GL_UNSIGNED_SHORT, idx);
    else if (path == 1)
        de_noq(GL_QUADS, 4, GL_UNSIGNED_SHORT, idx);
    else
        glDrawElements(GL_QUADS, 4, GL_UNSIGNED_SHORT, idx);
}

static void ortho(void)
{
    glMatrixMode(GL_PROJECTION); glLoadIdentity(); glOrtho(0, 240, 0, 80, -1, 1);
    glMatrixMode(GL_MODELVIEW); glLoadIdentity();
}

int main(void)
{
    WNDCLASSA wc = {0};
    HWND w;
    HDC dc;
    HGLRC rc;
    HMODULE nq;
    int k, path;
    PIXELFORMATDESCRIPTOR pfd = {sizeof pfd, 1, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER, PFD_TYPE_RGBA, 32};
    wc.lpfnWndProc = DefWindowProcA; wc.hInstance = GetModuleHandleA(0); wc.lpszClassName = "cubeq";
    RegisterClassA(&wc);
    w = CreateWindowA("cubeq", "cubeq", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 300, 200, 0, 0, wc.hInstance, 0);
    dc = GetDC(w); SetPixelFormat(dc, ChoosePixelFormat(dc, &pfd), &pfd);
    rc = wglCreateContext(dc); wglMakeCurrent(dc, rc);
    printf("GL_RENDERER %s / GL_VERSION %s\n", glGetString(GL_RENDERER), glGetString(GL_VERSION));
    glViewport(0, 0, 240, 80);
    ortho();
    for (k = 0; k < 6; k++) {
        unsigned char px[4 * 4 * 3];
        int i;
        for (i = 0; i < 16; i++) memcpy(px + 3 * i, face[k], 3);
        glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X + k, 0, GL_RGB, 4, 4, 0, GL_RGB, GL_UNSIGNED_BYTE, px);
    }
    glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glEnable(GL_TEXTURE_CUBE_MAP);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    glClearColor(0, 0, 0, 1);

    /* 1 */
    glClear(GL_COLOR_BUFFER_BIT);
    {
        float q[3] = {1.0f, -1.0f, -0.25f};
        for (k = 0; k < 3; k++) {
            float x0 = 80.0f * k;
            glBegin(GL_QUADS);
            glTexCoord4f(1, 0.1f, 0.1f, q[k]); glVertex2f(x0, 0);
            glTexCoord4f(1, 0.1f, 0.1f, q[k]); glVertex2f(x0 + 80, 0);
            glTexCoord4f(1, 0.1f, 0.1f, q[k]); glVertex2f(x0 + 80, 80);
            glTexCoord4f(1, 0.1f, 0.1f, q[k]); glVertex2f(x0, 80);
            glEnd();
        }
    }
    glFinish();
    say(40, 40, "1. cube map, texcoord (1, .1, .1), q = 1", 1);
    say(120, 40, "1. cube map, texcoord (1, .1, .1), q = -1", 1);
    say(200, 40, "1. cube map, texcoord (1, .1, .1), q = -0.25", 1);

    de_real = (de_t)GetProcAddress(GetModuleHandleA("opengl32.dll"), "glDrawElements");
    nq = LoadLibraryA("d3noq.dll");
    de_noq = nq ? (de_t)GetProcAddress(nq, "glDrawElements") : NULL;
    printf("d3noq.dll %s; glDrawElements: opengl32 %p, d3noq's export %p\n",
           nq ? "loaded" : "NOT LOADED", (void *)de_real, (void *)de_noq);
    if (!de_real || !de_noq)
        return 1;

    /* 2: a plane facing the eye, its reflection +Z; REFLECTION_MAP texgen; the transposed modelview
       (translation z = tz) as the texture matrix: q' = tz * r_z + 1 */
    {
        static const GLenum gen[3] = {GL_S, GL_T, GL_R};
        static const GLfloat quad[12] = {-0.5f, -0.5f, -2, 0.5f, -0.5f, -2, 0.5f, 0.5f, -2, -0.5f, 0.5f, -2};
        float mv[16] = {1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1}, tm[16];
        float tz[2] = {+500.0f, -500.0f};
        int i, j;
        glEnableClientState(GL_VERTEX_ARRAY);
        glVertexPointer(3, GL_FLOAT, 0, quad);
        for (i = 0; i < 3; i++) {
            glTexGeni(gen[i], GL_TEXTURE_GEN_MODE, GL_REFLECTION_MAP);
            glEnable(GL_TEXTURE_GEN_S + i);
        }
        glNormal3f(0, 0, 1);
        glTexCoord4f(0, 0, 0, 1);
        for (path = 0; path < 3; path++)
            for (k = 0; k < 2; k++) {
                char what[80];
                glClear(GL_COLOR_BUFFER_BIT);
                mv[14] = tz[k];
                for (i = 0; i < 4; i++) for (j = 0; j < 4; j++) tm[4 * i + j] = mv[4 * j + i];
                glMatrixMode(GL_TEXTURE); glLoadMatrixf(tm);
                glMatrixMode(GL_PROJECTION); glLoadIdentity(); glFrustum(-1, 1, -1, 1, 1, 100);
                glMatrixMode(GL_MODELVIEW); glLoadIdentity();
                draw_quad(path);
                glFinish();
                snprintf(what, sizeof what, "%s 2. cube map, q' = %+.0f r_z + 1 (r = +Z)", pathname[path], tz[k]);
                say(120, 40, what, 1);
            }
        for (i = 0; i < 3; i++) glDisable(GL_TEXTURE_GEN_S + i);
        glMatrixMode(GL_TEXTURE); glLoadIdentity();
        ortho();
    }

    /* 3: the same kind of matrix on a 2D texture */
    {
        static const unsigned char tex[2 * 2 * 3] = {255,0,0, 0,255,0,  0,0,255, 255,255,0};
        static const GLfloat quad[8] = {0, 0, 240, 0, 240, 80, 0, 80};
        static const GLfloat tc[16] = {0.25f,0.25f,1,1, 0.25f,0.25f,1,1, 0.25f,0.25f,1,1, 0.25f,0.25f,1,1};
        /* the transpose of a translation by (0, 0, -2): q' = -2 r + q = -1 */
        static const GLfloat tm[16] = {1,0,0,0, 0,1,0,0, 0,0,1,-2, 0,0,0,1};
        glDisable(GL_TEXTURE_CUBE_MAP);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
        glEnable(GL_TEXTURE_2D);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, 2, 2, 0, GL_RGB, GL_UNSIGNED_BYTE, tex);
        glVertexPointer(2, GL_FLOAT, 0, quad);
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
        glTexCoordPointer(4, GL_FLOAT, 0, tc);
        for (path = 0; path < 3; path++) {
            char what[80];
            glClear(GL_COLOR_BUFFER_BIT);
            glMatrixMode(GL_TEXTURE); glLoadMatrixf(tm); glMatrixMode(GL_MODELVIEW);
            draw_quad(path);
            glFinish();
            snprintf(what, sizeof what, "%s 3. 2D texture, q' = -1 (yellow = q divides)", pathname[path]);
            say(120, 40, what, 0);
        }
    }
    wglMakeCurrent(0, 0); wglDeleteContext(rc); ReleaseDC(w, dc); DestroyWindow(w);
    return 0;
}
