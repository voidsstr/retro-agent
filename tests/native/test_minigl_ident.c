/* test_minigl_ident.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/ident.c: the strings
 * and buffer counts mglx shows for each 3dfx MiniGL build it stands in for, and glGetString
 * (WP4 of voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.4; clean-room lane, 2026-12-22).
 *
 * The games pick code paths from these strings (decision DN2), so each is asserted byte-exact
 * against the value a plausible slip would give:
 *   - GL_RENDERER is "3Dfx Interactive Voodoo(tm)" for 332 and "...Voodoo^2(tm)" for 226,
 *     1.45 and 1.48 - the two strings voodoo2/v2run.py's MINIGL_RENDERERS accepts; Half-Life
 *     picks its cfg from exactly that difference;
 *   - GL_EXTENSIONS ends in ONE space ("GL_SGIS_multitexture " is searched for with it) and
 *     names no extension the builds lack (an ARB multitexture or point parameters would move
 *     Half-Life, Kingpin and Quake II's particles to other code);
 *   - colour buffers 2 for 332 and 3 for the others, the readback route per build;
 *   - mgl_ident of an unknown id is NULL, and a context with no personality answers as 332;
 *   - GL_VERSION is "1.1", and "1.1 [mglx 0.1.N]" only under MGLX_IDENT=1, from one static
 *     buffer whose pointer stays valid (the games keep it);
 *   - no context, or a name GL 1.1 does not have, gives NULL and one UNSUPPORTED line;
 *   - selection by exe name (mgl_personality_pick, mgl.h) lands on the right table entry.
 */
#include <stdio.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/ident.c"

/* dll.c is Win32-only: its globals, here */
MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

static MglCtx g_ctx;

#define MAXLINES 32
static char g_line[MAXLINES][256];
static int g_lines;

static void sink(const char *line, int len)
{
    if (g_lines < MAXLINES) {
        if (len > 255)
            len = 255;
        memcpy(g_line[g_lines], line, (size_t)len);
        g_line[g_lines][len] = 0;
    }
    g_lines++;
}

static int has_line(const char *want)
{
    int i;
    for (i = 0; i < g_lines && i < MAXLINES; i++)
        if (strcmp(g_line[i], want) == 0)
            return 1;
    return 0;
}

static const char EXT[] = "3DFX_set_global_palette WGL_EXT_swap_control GL_EXT_paletted_texture "
                          "GL_EXT_shared_texture_palette GL_SGIS_multitexture ";

static void ctx_for(int pers)
{
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.pers = pers ? mgl_ident(pers) : 0;
    mgl_cur = &g_ctx;
    mgl_sw.ident = 0;
}

TEST(t_table)
{
    static const struct { int id; const char *renderer; int buffers, readback; } want[] = {
        { MGL_PERS_332, "3Dfx Interactive Voodoo(tm)", 2, MGL_READBACK_LOCK },
        { MGL_PERS_226, "3Dfx Interactive Voodoo^2(tm)", 3, MGL_READBACK_REGION },
        { MGL_PERS_145, "3Dfx Interactive Voodoo^2(tm)", 3, MGL_READBACK_REGION },
        { MGL_PERS_148, "3Dfx Interactive Voodoo^2(tm)", 3, MGL_READBACK_REGION },
    };
    unsigned i;
    for (i = 0; i < sizeof want / sizeof want[0]; i++) {
        const MglPersonality *p = mgl_ident(want[i].id);
        CHECK(p != 0, "every personality is in the table");
        if (!p)
            continue;
        CHECK_EQ_I(p->id, want[i].id);
        CHECK(strcmp(p->vendor, "3Dfx Interactive Inc.") == 0, "GL_VENDOR byte-exact");
        CHECK(strcmp(p->renderer, want[i].renderer) == 0, "GL_RENDERER byte-exact");
        CHECK(strcmp(p->version, "1.1") == 0, "GL_VERSION 1.1");
        CHECK(strcmp(p->extensions, EXT) == 0, "GL_EXTENSIONS byte-exact");
        CHECK_EQ_I(p->color_buffers, want[i].buffers);
        CHECK_EQ_I(p->aux_buffers, 1);
        CHECK_EQ_I(p->readback, want[i].readback);
    }
    /* the slips: the 226 build is not Voodoo(tm), 332 is not Voodoo^2 */
    CHECK(strcmp(mgl_ident(MGL_PERS_226)->renderer, "3Dfx Interactive Voodoo(tm)") != 0,
          "226 does not answer 332's renderer");
    CHECK(strcmp(mgl_ident(MGL_PERS_332)->renderer, "3Dfx Interactive Voodoo^2(tm)") != 0,
          "332 does not answer Voodoo^2");
    CHECK(mgl_ident(MGL_PERS_332)->color_buffers != 3, "332 opens two colour buffers, not 3");
}

TEST(t_extensions_shape)
{
    const char *e = mgl_ident(MGL_PERS_332)->extensions;
    size_t n = strlen(e);
    CHECK(n > 2 && e[n - 1] == ' ' && e[n - 2] != ' ', "exactly one trailing space");
    CHECK(strcmp(e, "3DFX_set_global_palette WGL_EXT_swap_control GL_EXT_paletted_texture "
                    "GL_EXT_shared_texture_palette GL_SGIS_multitexture") != 0,
          "the list without its trailing space is not ours");
    CHECK(strstr(e, "GL_SGIS_multitexture ") != 0, "Quake and Half-Life find SGIS with the space");
    CHECK(strstr(e, "GL_ARB_multitexture") == 0, "no ARB multitexture (moves HL and Kingpin)");
    CHECK(strstr(e, "point_parameters") == 0, "no point parameters (moves Q2's particles)");
    CHECK(strstr(e, "GL_EXT_shared_texture_palette ") != 0, "the shared palette Quake II uses");
}

TEST(t_unknown_id)
{
    CHECK(mgl_ident(0) == 0, "id 0 is not a personality");
    CHECK(mgl_ident(999) == 0, "an unknown id is NULL");
    CHECK(mgl_ident(-332) == 0, "a negative id is NULL");
}

TEST(t_getstring)
{
    ctx_for(MGL_PERS_226);
    CHECK(glGetString(GL_RENDERER) == (const GLubyte *)mgl_ident(MGL_PERS_226)->renderer,
          "GL_RENDERER is the table's pointer");
    CHECK(strcmp((const char *)glGetString(GL_RENDERER), "3Dfx Interactive Voodoo^2(tm)") == 0,
          "226's renderer");
    CHECK(strcmp((const char *)glGetString(GL_VENDOR), "3Dfx Interactive Inc.") == 0, "vendor");
    CHECK(strcmp((const char *)glGetString(GL_VERSION), "1.1") == 0, "version without ident");
    CHECK(strcmp((const char *)glGetString(GL_EXTENSIONS), EXT) == 0, "extensions");

    ctx_for(MGL_PERS_332);
    CHECK(strcmp((const char *)glGetString(GL_RENDERER), "3Dfx Interactive Voodoo(tm)") == 0,
          "332's renderer");
    /* the renderer is what Q2 and v2run match: lower-cased it holds "voodoo" */
    CHECK(strncmp((const char *)glGetString(GL_RENDERER), "3Dfx", 4) == 0, "the 3dfx prefix");

    ctx_for(0);   /* a context with no personality answers as 332 */
    CHECK(strcmp((const char *)glGetString(GL_RENDERER), "3Dfx Interactive Voodoo(tm)") == 0,
          "no personality: 332");
}

TEST(t_ident_switch)
{
    char want[96];
    const GLubyte *a, *b;
    snprintf(want, sizeof want, "1.1 [%s]", mgl_version);
    ctx_for(MGL_PERS_332);
    mgl_sw.ident = 1;
    a = glGetString(GL_VERSION);
    CHECK(a && strcmp((const char *)a, want) == 0, "MGLX_IDENT=1: 1.1 [mglx 0.1.N]");
    CHECK(a && strcmp((const char *)a, "1.1") != 0, "the suffix is there");
    glGetString(GL_RENDERER);
    glGetString(GL_EXTENSIONS);
    b = glGetString(GL_VERSION);
    CHECK(a == b, "the same pointer every time");
    CHECK(strcmp((const char *)a, want) == 0, "the kept pointer still holds the text");
    ctx_for(MGL_PERS_148);
    mgl_sw.ident = 1;
    b = glGetString(GL_VERSION);
    CHECK(b && strcmp((const char *)b, want) == 0, "148 has the same version text");
    CHECK(strcmp((const char *)a, want) == 0, "an old pointer is never left dangling");
    mgl_sw.ident = 0;
    CHECK(strcmp((const char *)glGetString(GL_VERSION), "1.1") == 0, "MGLX_IDENT=0: plain 1.1");
}

TEST(t_errors)
{
    FxU32 u0;
    g_lines = 0;
    mgl_host_sink = sink;
    ctx_for(MGL_PERS_332);
    u0 = mgl_stats.unsupported;
    CHECK(glGetString(0x1F04) == 0, "a name GL 1.1 lacks is NULL");
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK(has_line("!!! UNSUPPORTED glGetString 0x1f04"), "logged once with the name");

    mgl_cur = 0;
    u0 = mgl_stats.unsupported;
    CHECK(glGetString(GL_RENDERER) == 0, "no context: NULL");
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK(has_line("!!! UNSUPPORTED glGetString without a current context"), "the no-context line");

    ctx_for(MGL_PERS_332);
    g_ctx.magic = 0;       /* a destroyed context */
    CHECK(glGetString(GL_RENDERER) == 0, "a context that is not live: NULL");
    mgl_host_sink = 0;
    mgl_cur = 0;
}

TEST(t_selection_by_exe)
{
    CHECK(strcmp(mgl_ident(mgl_personality_pick("quake2.exe", 0))->renderer,
                 "3Dfx Interactive Voodoo(tm)") == 0, "quake2 -> 332");
    CHECK(strcmp(mgl_ident(mgl_personality_pick("SIN.EXE", 0))->renderer,
                 "3Dfx Interactive Voodoo^2(tm)") == 0, "SiN -> 226");
    CHECK_EQ_I(mgl_ident(mgl_personality_pick("hl.exe", 0))->color_buffers, 3);
    CHECK_EQ_I(mgl_ident(mgl_personality_pick("kingpin.exe", 0))->id, MGL_PERS_148);
    CHECK_EQ_I(mgl_ident(mgl_personality_pick("unknown.exe", 0))->id, MGL_PERS_332);
    CHECK_EQ_I(mgl_ident(mgl_personality_pick("quake2.exe", MGL_PERS_145))->id, MGL_PERS_145);
}

MUNIT_MAIN("minigl ident (WP4)", {
    RUN(t_table);
    RUN(t_extensions_shape);
    RUN(t_unknown_id);
    RUN(t_getstring);
    RUN(t_ident_switch);
    RUN(t_errors);
    RUN(t_selection_by_exe);
})
