/* SPDX-License-Identifier: MIT */
/*
 * ident.c - who mglx says it is: the strings and buffer counts of each 3dfx MiniGL build it
 * stands in for, and glGetString (plan section 4.4). WP4, a pure module.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Decision DN2: the strings stay byte-exact, because the games pick code paths from them.
 * Quake II, SiN and Kingpin look for "voodoo" in the lower-cased renderer; Quake and Hexen II
 * need the "3dfx" prefix; Half-Life picks its 3Dfx cfg from "Voodoo(tm)" against "Voodoo^2";
 * Quake and Half-Life search the extension list for "GL_SGIS_multitexture " WITH the trailing
 * space; and any extension added here moves a game to another path (an ARB multitexture moves
 * Half-Life and Kingpin off SGIS, point parameters move Quake II's particles to GL_POINTS).
 * voodoo2/v2run.py checks the renderer against its MINIGL_RENDERERS list.
 *
 * The values were read from the four builds' own answers (plan section 4.4,
 * docs/research/v2-minigl-1221/gl-subset.json): the same vendor, version and extension list in
 * all four, the renderer per build, and the buffers grSstWinOpen was given (our Glide's
 * "grSstWinOpen ok:" trace). mglx shows its own identity only where no game looks: the
 * RT_VERSION resource, the log's first line, and GL_VERSION under MGLX_IDENT=1.
 */
#include "mgl.h"

static const char str_vendor[]     = "3Dfx Interactive Inc.";
static const char str_renderer_1[] = "3Dfx Interactive Voodoo(tm)";
static const char str_renderer_2[] = "3Dfx Interactive Voodoo^2(tm)";
static const char str_version[]    = "1.1";
/* one trailing space, as every build answers it */
static const char str_extensions[] = "3DFX_set_global_palette WGL_EXT_swap_control "
                                     "GL_EXT_paletted_texture GL_EXT_shared_texture_palette "
                                     "GL_SGIS_multitexture ";

/* the readback route per build is until observed: Q17 */
static const MglPersonality pers_table[] = {
    { MGL_PERS_332, str_vendor, str_renderer_1, str_version, str_extensions, 2, 1,
      MGL_READBACK_LOCK },
    { MGL_PERS_226, str_vendor, str_renderer_2, str_version, str_extensions, 3, 1,
      MGL_READBACK_REGION },
    { MGL_PERS_145, str_vendor, str_renderer_2, str_version, str_extensions, 3, 1,
      MGL_READBACK_REGION },
    { MGL_PERS_148, str_vendor, str_renderer_2, str_version, str_extensions, 3, 1,
      MGL_READBACK_REGION },
};

const MglPersonality *mgl_ident(int id)
{
    unsigned i;
    for (i = 0; i < sizeof pers_table / sizeof pers_table[0]; i++)
        if (pers_table[i].id == id)
            return &pers_table[i];
    return 0;
}

/* GL_VERSION under MGLX_IDENT=1: "<version> [mglx 0.1.N]". The games keep the pointers
 * glGetString returns (plan section 4.5), so the text lives in a static buffer that is
 * written again only when the personality changes, and stays valid while the DLL is loaded. */
static char ident_version[96];
static const MglPersonality *ident_for;

static const char *version_with_ident(const MglPersonality *p)
{
    if (ident_for != p) {
        int n = mgl_strcpyn(ident_version, (int)sizeof ident_version, p->version);
        n += mgl_strcpyn(ident_version + n, (int)sizeof ident_version - n, " [");
        n += mgl_strcpyn(ident_version + n, (int)sizeof ident_version - n, mgl_version);
        mgl_strcpyn(ident_version + n, (int)sizeof ident_version - n, "]");
        ident_for = p;
    }
    return ident_version;
}

const GLubyte * MGLAPI glGetString(GLenum name)
{
    MglCtx *c = mgl_cur;
    const MglPersonality *p;
    if (!c || c->magic != MGL_CTX_MAGIC) {
        /* GL 1.1 leaves this undefined; Windows' own opengl32 answers NULL. Until observed
           what 3dfx's build answers without a context, mglx does the same, loudly. */
        mgl_nocontext("glGetString");
        return 0;
    }
    p = c->pers ? c->pers : mgl_ident(MGL_PERS_332);
    switch (name) {
    case GL_VENDOR:
        return (const GLubyte *)p->vendor;
    case GL_RENDERER:
        return (const GLubyte *)p->renderer;
    case GL_VERSION:
        return (const GLubyte *)(mgl_sw.ident ? version_with_ident(p) : p->version);
    case GL_EXTENSIONS:
        return (const GLubyte *)p->extensions;
    default:
        mgl_unsupported("glGetString", name);   /* GL_INVALID_ENUM: NULL */
        return 0;
    }
}
