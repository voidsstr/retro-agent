/* SPDX-License-Identifier: MIT */
/*
 * case_info.c - what the driver says about itself: cases ident and procaddr.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence. Included by mglprobe.c.
 */

static void str_rec(const char *name, GLenum e, const GLubyte *a, const GLubyte *b)
{
    GLenum err = P_glGetError();
    unsigned n = 0;
    if (!a) {
        rec("str", "name=%s e=%e p=%p same=%i err=%x v=null", name, e, a, a == b, err);
        return;
    }
    if (IsBadStringPtrA((const char *)a, 8192)) {
        rec("str", "name=%s e=%e p=%p same=%i err=%x v=bad", name, e, a, a == b, err);
        return;
    }
    while (n < 8192 && a[n])
        n++;
    rec("str", "name=%s e=%e p=%p same=%i err=%x len=%u v=%Q", name, e, a, a == b, err, n,
        (const char *)a, n);
}

/*
 * glGetFloatv twice, into buffers prefilled with two different NaN patterns: a value is
 * written when both reads agree on it. n counts written values in the first 16, over counts
 * any beyond (no OpenGL query returns more than 16). v lists values up to the last written one.
 */
static void getf(GLenum e)
{
    union {
        GLfloat f[32];
        unsigned u[32];
    } A, B;
    int i, n = 0, over = 0, k = 0;
    GLenum err;
    for (i = 0; i < 32; i++) {
        A.u[i] = 0x7fa5a5a5u;
        B.u[i] = 0x7f5a5a5au;
    }
    P_glGetFloatv(e, A.f);
    err = P_glGetError();
    P_glGetFloatv(e, B.f);
    P_glGetError();
    for (i = 0; i < 32; i++)
        if (A.u[i] == B.u[i]) {
            if (i < 16) {
                n++;
                k = i + 1;
            } else {
                over++;
            }
        }
    rec("get", "fn=f e=%e n=%i over=%i err=%x v=%F", e, n, over, err, A.u, (unsigned)k);
}

static void geti(GLenum e)
{
    GLint A[32], B[32];
    int i, n = 0, over = 0, k = 0;
    GLenum err;
    for (i = 0; i < 32; i++) {
        A[i] = (GLint)0xa5a5a5a5u;
        B[i] = 0x5a5a5a5a;
    }
    P_glGetIntegerv(e, A);
    err = P_glGetError();
    P_glGetIntegerv(e, B);
    P_glGetError();
    for (i = 0; i < 32; i++)
        if (A[i] == B[i]) {
            if (i < 16) {
                n++;
                k = i + 1;
            } else {
                over++;
            }
        }
    rec("get", "fn=i e=%e n=%i over=%i err=%x v=%I", e, n, over, err, (const unsigned *)A,
        (unsigned)k);
}

static void getb(GLenum e)
{
    GLboolean A[32], B[32];
    int i, n = 0, over = 0, k = 0;
    GLenum err;
    for (i = 0; i < 32; i++) {
        A[i] = 0xa5;
        B[i] = 0x5a;
    }
    P_glGetBooleanv(e, A);
    err = P_glGetError();
    P_glGetBooleanv(e, B);
    P_glGetError();
    for (i = 0; i < 32; i++)
        if (A[i] == B[i]) {
            if (i < 16) {
                n++;
                k = i + 1;
            } else {
                over++;
            }
        }
    rec("get", "fn=b e=%e n=%i over=%i err=%x v=%H", e, n, over, err, A, (unsigned)k);
}

static const GLenum g_qf[] = {
    GL_CURRENT_COLOR, GL_CURRENT_TEXTURE_COORDS, GL_VIEWPORT, GL_SCISSOR_BOX, GL_DEPTH_RANGE,
    GL_COLOR_CLEAR_VALUE, GL_DEPTH_CLEAR_VALUE, GL_MODELVIEW_MATRIX, GL_PROJECTION_MATRIX,
    GL_TEXTURE_MATRIX, GL_MATRIX_MODE, GL_ALPHA_TEST_FUNC, GL_ALPHA_TEST_REF, GL_DEPTH_FUNC,
    GL_BLEND_SRC, GL_BLEND_DST, GL_CULL_FACE_MODE, GL_FRONT_FACE, GL_SHADE_MODEL,
    GL_DEPTH_WRITEMASK, GL_COLOR_WRITEMASK, GL_POLYGON_MODE, GL_MAX_TEXTURE_SIZE,
    GL_MAX_VIEWPORT_DIMS, GL_SUBPIXEL_BITS, GL_RED_BITS, GL_GREEN_BITS, GL_BLUE_BITS,
    GL_ALPHA_BITS, GL_DEPTH_BITS, GL_STENCIL_BITS, GL_DOUBLEBUFFER, GL_DRAW_BUFFER,
    GL_READ_BUFFER, GL_TEXTURE_BINDING_2D, GL_MODELVIEW_STACK_DEPTH, GL_PROJECTION_STACK_DEPTH,
    GL_MAX_MODELVIEW_STACK_DEPTH, GL_MAX_PROJECTION_STACK_DEPTH, GL_FOG_MODE, GL_FOG_DENSITY,
    GL_FOG_START, GL_FOG_END, GL_FOG_COLOR, GL_PERSPECTIVE_CORRECTION_HINT, GL_PACK_ALIGNMENT,
    GL_UNPACK_ALIGNMENT, GL_POLYGON_OFFSET_FACTOR, GL_POLYGON_OFFSET_UNITS, GL_TEXTURE_2D,
    GL_DEPTH_TEST, GL_BLEND, GL_ALPHA_TEST, GL_CULL_FACE, GL_SCISSOR_TEST, GL_FOG, GL_DITHER,
    GL_SHARED_TEXTURE_PALETTE_EXT, PGL_BOGUS_ENUM, 0
};

static const GLenum g_qi[] = {
    GL_VIEWPORT, GL_MAX_TEXTURE_SIZE, GL_DEPTH_BITS, GL_RED_BITS, GL_GREEN_BITS, GL_BLUE_BITS,
    GL_ALPHA_BITS, GL_TEXTURE_BINDING_2D, GL_DEPTH_FUNC, GL_MATRIX_MODE, GL_DOUBLEBUFFER,
    GL_PACK_ALIGNMENT, GL_UNPACK_ALIGNMENT, PGL_BOGUS_ENUM, 0
};

static const GLenum g_qcap[] = {
    GL_TEXTURE_2D, GL_DEPTH_TEST, GL_BLEND, GL_ALPHA_TEST, GL_CULL_FACE, GL_SCISSOR_TEST,
    GL_FOG, GL_DITHER, GL_POLYGON_OFFSET_FILL, GL_SHARED_TEXTURE_PALETTE_EXT, PGL_BOGUS_ENUM, 0
};

/*
 * Run first, this case sees the state the context was created with: nothing has been set yet
 * (the runner drains glGetError into an "err at=case-start" record before it).
 */
static void case_ident(void)
{
    static const GLenum strs[4] = { GL_VENDOR, GL_RENDERER, GL_VERSION, GL_EXTENSIONS };
    static const char *const names[4] = { "vendor", "renderer", "version", "extensions" };
    const GLubyte *z;
    int i;
    rec("in", "first=%i frames_before=%i", g_frame == 0 && g_swaps == 0, g_frame);
    for (i = 0; i < 4; i++) {
        const GLubyte *a = P_glGetString(strs[i]);
        const GLubyte *b = P_glGetString(strs[i]);
        str_rec(names[i], strs[i], a, b);
    }
    z = P_glGetString(PGL_BOGUS_ENUM);
    rec("str", "name=bogus e=%e p=%p err=%x", PGL_BOGUS_ENUM, z, P_glGetError());
    for (i = 0; g_qf[i]; i++)
        getf(g_qf[i]);
    if (subneed("geti", I_glGetIntegerv))
        for (i = 0; g_qi[i]; i++)
            geti(g_qi[i]);
    if (subneed("getb", I_glGetBooleanv))
        for (i = 0; g_qcap[i]; i++)
            getb(g_qcap[i]);
    if (subneed("isenabled", I_glIsEnabled))
        for (i = 0; g_qcap[i]; i++) {
            GLboolean v = P_glIsEnabled(g_qcap[i]);
            rec("isen", "e=%e v=%i err=%x", g_qcap[i], (int)v, P_glGetError());
        }
    {
        static const char *const ex[] = { "DllInitialize", "glColorTableEXT", "glSelectTextureSGIS",
                                          "glMTexCoord2fSGIS", "gl3DfxSetPaletteEXT",
                                          "wglSwapIntervalEXT", "wglGetProcAddress", 0 };
        for (i = 0; ex[i]; i++)
            rec("export", "name=%s p=%p", ex[i], (const void *)GetProcAddress(g_gl, ex[i]));
    }
}

/* ---- procaddr ---- */

#define PROC_MGLX 7     /* the first PROC_MGLX names: the ones mglx answers */
static const char *const g_pnames[] = {
    /* the names mglx answers (plan section 4.2): the six functions, and the extension name
       3DFX_set_global_palette with gl3DfxSetPaletteEXT's (exports.txt's #alias) */
    "wglSwapIntervalEXT", "glColorTableEXT", "glSelectTextureSGIS", "glMTexCoord2fSGIS",
    "glMTexCoord2fvSGIS", "gl3DfxSetPaletteEXT", "3DFX_set_global_palette",
    /* in 3dfx's own table (strings), not advertised */
    "gl3DfxNullExt",
    /* extension names other games and drivers of the time use */
    "wglGetSwapIntervalEXT", "wglGetExtensionsStringARB", "wglGetExtensionsStringEXT",
    "glColorSubTableEXT", "glGetColorTableEXT", "glGetColorTableParameterivEXT",
    "glActiveTextureARB", "glClientActiveTextureARB", "glMultiTexCoord2fARB",
    "glMultiTexCoord2fvARB", "glSelectTextureCoordSetSGIS", "glSelectTextureTransformSGIS",
    "glMultiTexCoord2fSGIS", "glLockArraysEXT", "glUnlockArraysEXT", "glPointParameterfEXT",
    "glPointParameterfvEXT", "glBindTextureEXT", "glPolygonOffsetEXT", "glBlendEquationEXT",
    "glBlendColorEXT", "glTexSubImage2DEXT", "glVertexPointerEXT",
    /* core and wgl names, which a driver may or may not answer */
    "glBegin", "glTexImage2D", "glVertex3f", "glReadPixels", "glGetString", "wglSwapBuffers",
    "wglGetProcAddress", "wglMakeCurrent", "DllInitialize",
    /* spelling: case, spaces, truncation, decoration, the empty name */
    "glcolortableext", "GLCOLORTABLEEXT", "glColorTableEXT ", " glColorTableEXT",
    "glColorTableEX", "glColorTableEXTX", "glColorTableEXT@24", "_glColorTableEXT@24",
    "glSelectTextureSGIS@4", "3dfx_set_global_palette", "GL_3DFX_set_global_palette",
    "gl", "", 0
};

static void case_procaddr(void)
{
    int i;
    if (!need(1, I_wglGetProcAddress))
        return;
    rec("in", "names=%i base=%x image=%x", (int)(sizeof g_pnames / sizeof g_pnames[0]) - 1,
        g_gl_base, g_gl_image);
    for (i = 0; g_pnames[i]; i++) {
        const char *n = g_pnames[i];
        PROC p = P_wglGetProcAddress(n);
        FARPROC x = n[0] ? GetProcAddress(g_gl, n) : 0;
        unsigned a = (unsigned)(unsigned long)p;
        int inmod = p && a >= g_gl_base && a - g_gl_base < g_gl_image;
        rec("proc", "name=%q p=%p export=%p inmod=%i same=%i err=%x", n, (const void *)p,
            (const void *)x, inmod, (void *)p == (void *)x, P_glGetError());
    }
    for (i = 0; i < PROC_MGLX; i++) {
        PROC a = P_wglGetProcAddress(g_pnames[i]);
        PROC b = P_wglGetProcAddress(g_pnames[i]);
        rec("proc2", "name=%q same=%i", g_pnames[i], a == b);
    }
    if (o_risky) {
        PROC p = P_wglGetProcAddress(0);
        rec("proc", "name=null p=%p err=%x", (const void *)p, P_glGetError());
    }
}
