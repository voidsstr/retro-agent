/* d3noq.dll - an OpenGL pass-through for DOOM 3's r_glDriver that gives a cube-map lookup the
 * direction the GL spec gives it, on an OpenGL that divides the lookup by q.
 *
 * The spec: the (s, t, r) of a cube-map lookup are a direction and q is ignored ("q ... merely
 * scales the vector"); a 2D lookup IS divided by q. Mesa's llvmpipe divides a cube-map lookup by q
 * too (measured, cubeq.c: (1, .1, .1) with q = -1 reads the -X face), so with q < 0 it reads the
 * OPPOSITE direction. DOOM 3's ARB path makes such q's: its reflection stage (texgen reflect,
 * draw_common.cpp RB_PrepareStageTexturing) loads the TRANSPOSED modelview as the texture matrix
 * to turn the eye-space reflection into world space, and the transpose puts the modelview's
 * translation into the q row: q = 1 + t.r, where t is the world origin in eye space - hundreds of
 * units, so q is negative for much of the reflection.
 *
 * DOOM 3 does not take its gl* functions from r_glDriver: DOOM3.exe IMPORTS all 352 of the gl* and
 * wgl* functions it uses from OPENGL32.dll, and r_glDriver only makes it LoadLibrary the named
 * DLL. So this DLL's DllMain points the EXE's import slot for glDrawElements at its own (an
 * import-table hook), before QGL_Init copies that slot into qglDrawElements. Every export of the
 * host's opengl32.dll is also forwarded to it (d3noq.def), glDrawElements wrapped the same way, so
 * a program that does GetProcAddress on this DLL sees the same thing.
 *
 * The wrapped glDrawElements looks at every texture unit with a texture enabled. Where the unit's
 * texture matrix is the transpose of a rigid transform - its last column (0, 0, 0, 1), its upper
 * 3x3 orthonormal, its q row's first three entries not all zero - and the unit samples a CUBE MAP,
 * the draw is made with those three entries set to 0 (q stays the texcoord's own, 1), and the
 * matrix is put back after it. (s, t, r) are untouched, so on an OpenGL that ignores q for a cube
 * map, as the spec says, nothing changes. The same matrix on a 2D texture is left alone - DOOM 3
 * binds a 2D default image when a reflect stage's cube map is missing, and GL divides that lookup
 * by q on every implementation. DOOM 3's other texture matrices (texture scroll, scale, rotate:
 * RB_LoadShaderTextureMatrix) have a q row of (0, 0, 0, 1) and are never touched.
 *
 * The counts go to %NOQ_LOG% (default C:\d3noq.log): at load, then at most once a second while they
 * change, and at exit (the harness ends DOOM 3 with wineserver -k, which runs no DLL detach).
 * Use: +set r_glDriver C:\d3noq.dll  (DOOM 3 LoadLibrary's it at OpenGL init). Build: mkd3noq.sh. */
#include <windows.h>
#include <GL/gl.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

#define NOQ_TEXTURE_CUBE_MAP     0x8513
#define NOQ_ACTIVE_TEXTURE       0x84E0
#define NOQ_MAX_TEXTURE_UNITS    0x84E2
#define NOQ_TEXTURE0             0x84C0
#define NOQ_UNITS                8

typedef void (APIENTRY *active_texture_t)(GLenum);

static volatile LONG n_cube, n_2d, n_plain;
static int n_hooked;
static DWORD last_write;
static LONG written[3] = {-1, -1, -1};
static int gl_ready;
static active_texture_t active_texture;
static GLint n_units = 1;

static void write_log(void)
{
    char path[MAX_PATH];
    FILE *f;
    if (!GetEnvironmentVariableA("NOQ_LOG", path, sizeof path))
        strcpy(path, "C:\\d3noq.log");
    if ((f = fopen(path, "w")) != NULL) {
        fprintf(f, "d3noq: %d import slot(s) of the EXE hooked; draws: %ld with a cube map's q row stripped, "
                "%ld with that matrix on a 2D texture (left alone), %ld others\n",
                n_hooked, (long)n_cube, (long)n_2d, (long)n_plain);
        fclose(f);
    }
    written[0] = n_cube;
    written[1] = n_2d;
    written[2] = n_plain;
    last_write = GetTickCount();
}

static void maybe_write_log(void)
{
    if ((n_cube != written[0] || n_2d != written[1] || n_plain != written[2]) &&
        GetTickCount() - last_write >= 1000)
        write_log();
}

/* the transpose of a rigid transform, with a q row that is not (0, 0, 0, 1) */
static int qrow_matrix(const GLfloat *m)
{
    int i, j;
    if (m[12] != 0.0f || m[13] != 0.0f || m[14] != 0.0f || m[15] != 1.0f)
        return 0;
    if (m[3] == 0.0f && m[7] == 0.0f && m[11] == 0.0f)
        return 0;
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++) {
            float d = m[i * 4] * m[j * 4] + m[i * 4 + 1] * m[j * 4 + 1] + m[i * 4 + 2] * m[j * 4 + 2];
            if (fabsf(d - (i == j ? 1.0f : 0.0f)) > 1e-3f)
                return 0;
        }
    return 1;
}

static void init_gl(void)
{
    if (gl_ready)
        return;
    gl_ready = 1;
    active_texture = (active_texture_t)wglGetProcAddress("glActiveTextureARB");
    if (active_texture) {
        glGetIntegerv(NOQ_MAX_TEXTURE_UNITS, &n_units);
        if (n_units < 1)
            n_units = 1;
        if (n_units > NOQ_UNITS)
            n_units = NOQ_UNITS;
    }
}

void APIENTRY noq_glDrawElements(GLenum prim, GLsizei count, GLenum type, const GLvoid *indices)
{
    GLfloat saved[NOQ_UNITS][16];
    int hit[NOQ_UNITS], any = 0, flat = 0, u;
    GLint active = NOQ_TEXTURE0, mode = GL_MODELVIEW;

    init_gl();
    if (active_texture)
        glGetIntegerv(NOQ_ACTIVE_TEXTURE, &active);
    for (u = 0; u < n_units; u++) {
        int cube;
        hit[u] = 0;
        if (active_texture)
            active_texture(NOQ_TEXTURE0 + u);
        cube = glIsEnabled(NOQ_TEXTURE_CUBE_MAP);
        if (!cube && !glIsEnabled(GL_TEXTURE_2D))
            continue;
        glGetFloatv(GL_TEXTURE_MATRIX, saved[u]);
        if (!qrow_matrix(saved[u]))
            continue;
        if (!cube) {
            flat = 1;
            continue;
        }
        if (!any) {
            glGetIntegerv(GL_MATRIX_MODE, &mode);
            glMatrixMode(GL_TEXTURE);
            any = 1;
        }
        {
            GLfloat c[16];
            memcpy(c, saved[u], sizeof c);
            c[3] = c[7] = c[11] = 0.0f;
            glLoadMatrixf(c);
        }
        hit[u] = 1;
    }
    if (active_texture)
        active_texture((GLenum)active);
    glDrawElements(prim, count, type, indices);
    if (any) {
        for (u = 0; u < n_units; u++)
            if (hit[u]) {
                if (active_texture)
                    active_texture(NOQ_TEXTURE0 + u);
                glLoadMatrixf(saved[u]);
            }
        if (active_texture)
            active_texture((GLenum)active);
        glMatrixMode((GLenum)mode);
        InterlockedIncrement(&n_cube);
    } else if (flat)
        InterlockedIncrement(&n_2d);
    else
        InterlockedIncrement(&n_plain);
    maybe_write_log();
}

/* the EXE's import slots for OPENGL32.dll!glDrawElements -> noq_glDrawElements; by name where the
 * import has a name table, else by address */
static void hook_exe_imports(void)
{
    BYTE *base = (BYTE *)GetModuleHandleA(NULL);
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(base + ((IMAGE_DOS_HEADER *)base)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    IMAGE_IMPORT_DESCRIPTOR *imp;
    FARPROC real = GetProcAddress(GetModuleHandleA("opengl32.dll"), "glDrawElements");
    if (!dir.VirtualAddress)
        return;
    for (imp = (IMAGE_IMPORT_DESCRIPTOR *)(base + dir.VirtualAddress); imp->Name; imp++) {
        IMAGE_THUNK_DATA *iat, *names;
        int k;
        if (_stricmp((const char *)(base + imp->Name), "opengl32.dll"))
            continue;
        iat = (IMAGE_THUNK_DATA *)(base + imp->FirstThunk);
        names = imp->OriginalFirstThunk ? (IMAGE_THUNK_DATA *)(base + imp->OriginalFirstThunk) : NULL;
        for (k = 0; iat[k].u1.Function; k++) {
            int match;
            if (names && !(names[k].u1.Ordinal & IMAGE_ORDINAL_FLAG))
                match = !strcmp((const char *)((IMAGE_IMPORT_BY_NAME *)(base + names[k].u1.AddressOfData))->Name,
                                "glDrawElements");
            else
                match = real && (FARPROC)iat[k].u1.Function == real;
            if (match) {
                DWORD old;
                if (VirtualProtect(&iat[k].u1.Function, sizeof iat[k].u1.Function, PAGE_READWRITE, &old)) {
                    iat[k].u1.Function = (DWORD_PTR)noq_glDrawElements;
                    VirtualProtect(&iat[k].u1.Function, sizeof iat[k].u1.Function, old, &old);
                    n_hooked++;
                }
            }
        }
    }
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r)
{
    (void)h; (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        hook_exe_imports();
        write_log();
    } else if (why == DLL_PROCESS_DETACH)
        write_log();
    return TRUE;
}
