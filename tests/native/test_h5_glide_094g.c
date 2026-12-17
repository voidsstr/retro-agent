/*
 * test_h5_glide_094g.c - the h5 Glide INTEGRATION build's ONE capability table
 * (fork voidsstr/retro3dfx-glide, branch retro3dfx-094g, 2026-12-16; clean-room
 * lane, NOT the vintage retro-3dfx Glide). The integration merges the overlay
 * (retro3dfx-osd), the AA resolve filters (retro3dfx-quincunx) and the asm
 * track (retro3dfx-asm-104fa84) onto 104fa84 + TLS64-GUARD. The first two each
 * carried a RETRO3DFX_CAPS table of their own - gcaps.h, and hwcAafCaps in
 * minihwc/hwcaaf.c - so the plain merge put two format lines into one DLL.
 * gcaps.h's r3dfx_caps_blob is now the build's only table (defined in gosd.c
 * under GCAPS_DEFINE, an extern everywhere else). Design note:
 * voodoo-cleanroom/docs/research/doom3-v5/impl-glide094.md.
 *
 * What is proven here, against the TRUE source when this checkout's fork clone
 * carries it (voodoo-cleanroom/build/retro3dfx-glide), else the byte-identical
 * pins beside this file (gcaps_pin.h, gosd_pin.h, h5aafilter_pin.h - pinned by
 * tests/python/test_h5_glide_osd.py / test_h5_glide_aafilter.py):
 *   (a) one format line, first; every other entry a CAP or DEFAULT marker of
 *       [A-Za-z0-9_.:=*+-], at most 96 characters, ending in =value;
 *   (b) every CAP value is a word its OWN track's parser knows (gosd.h for
 *       FX_GLIDE_OSD*, h5aafilter.h for FX_GLIDE_AA_*), and every DEFAULT is
 *       exactly what that parser does when the variable is absent;
 *   (c) every variable has exactly one DEFAULT; each track's group is
 *       contiguous; no marker is declared twice;
 *   (d) the 3dfx Control Panel's own scanner (scripts/3dfx/3dfxctl/ctl_logic.h
 *       ctl_caps_collect, which takes a marker only as a whole C string)
 *       collects every marker and exactly ONE format line wherever the linker
 *       puts the array, within the panel's list buffer CTL_CAPS_MAX - and the
 *       image itself holds exactly one format line by the panel's own
 *       whole-string rule (ctl_caps_whole_string_at);
 *   (e) and the check of (d) bites: the merge's two-table layout (60f2a0e's
 *       gcaps.h blob and 1addbe8's hwcAafCaps, side by side, spelled out here)
 *       puts two format lines in the image. Since panel 2.4.0 (master 2ee2658a:
 *       "a duplicate is collected once", test_3dfxctl_logic.c) the panel's LIST
 *       holds a repeated marker once, so a second table never shows there as a
 *       second format line - the list gives the union, one format line - and
 *       the image is where (d) counts it (worktree-glide094 merged with master,
 *       2026-12-17; before that this check counted the list, and with the 2.4.0
 *       collector it could no longer fail).
 * tests/python/test_h5_glide_094g.py runs the same scanner over the BUILT DLLs.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>

/* this test is the one translation unit that defines the table (gosd.c in the DLL) */
#define GCAPS_DEFINE

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gcaps.h") && \
      __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gosd.h") && \
      __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gcaps.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gosd.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h"
#    define SRC_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide"
#  endif
#endif
#ifndef SRC_FROM
#  include "gcaps_pin.h"
#  include "gosd_pin.h"
#  include "h5aafilter_pin.h"
#  define SRC_FROM "pinned copies: tests/native/gcaps_pin.h, gosd_pin.h, h5aafilter_pin.h"
#endif
/* the 3dfx Control Panel's capability scanner, true source */
#include "../../scripts/3dfx/3dfxctl/ctl_logic.h"

#define MAXM 128

/* the markers of the table, in order: from r3dfx_caps_blob + 1 to the empty string */
static int caps_walk(const char *blob, const char **out, int max)
{
    const char *m = blob + 1;
    int n = 0;
    while (*m && n < max) {
        out[n++] = m;
        m += strlen(m) + 1;
    }
    return n;
}

static int cap_chars_ok(const char *s)
{
    for (; *s; s++)
        if (!((*s >= 'A' && *s <= 'Z') || (*s >= 'a' && *s <= 'z') || (*s >= '0' && *s <= '9') ||
              strchr("_.:=*+-", *s)))
            return 0;
    return 1;
}

/* the track a variable belongs to: 1 = the overlay, 2 = the AA filters, 0 = unknown */
static int track_of(const char *var)
{
    if (strcmp(var, "FX_GLIDE_OSD") == 0 || strcmp(var, "FX_GLIDE_OSD_KEY") == 0 ||
        strcmp(var, "FX_GLIDE_OSD_POS") == 0)
        return 1;
    if (strcmp(var, "FX_GLIDE_AA_FILTER") == 0 || strcmp(var, "FX_GLIDE_AA_LOD_BIAS") == 0 ||
        strcmp(var, "FX_GLIDE_AA8_ROOKS") == 0)
        return 2;
    return 0;
}

/* the variable's setting for a value, through its own track's parser:
 * *known = the parser knows the word; the return value identifies the setting
 * (two values with the same return mean the same behaviour) */
static long parse_as(const char *var, const char *val, int *known)
{
    int k = 0;
    long q = 0;
    long r;
    if (strcmp(var, "FX_GLIDE_OSD") == 0)
        r = gosd_parse_mode(val, &k);
    else if (strcmp(var, "FX_GLIDE_OSD_KEY") == 0)
        r = (long) gosd_parse_key(val, &k);
    else if (strcmp(var, "FX_GLIDE_OSD_POS") == 0)
        r = gosd_parse_pos(val, &k);
    else if (strcmp(var, "FX_GLIDE_AA_FILTER") == 0)
        r = h5AafFilterParse(val, &k);
    else if (strcmp(var, "FX_GLIDE_AA_LOD_BIAS") == 0) {
        const int mode = h5AafLodParse(val, &k, &q);
        r = mode * 1000L + q;                  /* the mode and its quarters together */
    } else if (strcmp(var, "FX_GLIDE_AA8_ROOKS") == 0)
        r = h5AafOnOff(val, 0, &k);            /* hwcaaf.c reads it with def 0 */
    else
        r = -99999;
    *known = k;
    return r;
}

/* split "RETRO3DFX_CAP:<VAR>=<val>" / "RETRO3DFX_DEFAULT:<VAR>=<val>"; 1 = a default */
static int split(const char *m, char *var, size_t vlen, char *val, size_t wlen, int *ok)
{
    const char *v, *eq;
    int isDef;
    *ok = 0;
    if (strncmp(m, "RETRO3DFX_CAP:", 14) == 0) { v = m + 14; isDef = 0; }
    else if (strncmp(m, "RETRO3DFX_DEFAULT:", 18) == 0) { v = m + 18; isDef = 1; }
    else return 0;
    eq = strchr(v, '=');
    if (!eq || !eq[1] || (size_t) (eq - v) >= vlen || strlen(eq + 1) >= wlen || eq == v)
        return isDef;
    memcpy(var, v, (size_t) (eq - v));
    var[eq - v] = 0;
    strcpy(val, eq + 1);
    *ok = 1;
    return isDef;
}

TEST(one_format_line_and_every_marker_well_formed)
{
    const char *list[MAXM];
    const int n = caps_walk(r3dfx_caps_blob, list, MAXM);
    int i, j;
    CHECK(n > 1 && strcmp(list[0], "RETRO3DFX_CAPS 1") == 0, "the format line comes first");
    for (i = 1; i < n; i++) {
        char var[64], val[64];
        int ok;
        CHECK(strcmp(list[i], "RETRO3DFX_CAPS 1") != 0, "a second format line: two tables again");
        CHECK(strlen(list[i]) <= 96, list[i]);
        CHECK(cap_chars_ok(list[i]), list[i]);
        split(list[i], var, sizeof var, val, sizeof val, &ok);
        CHECK(ok, list[i]);
        for (j = 1; j < i; j++)
            CHECK(strcmp(list[i], list[j]) != 0, "a marker declared twice");
    }
    CHECK_EQ_U(r3dfx_caps_blob[0], 0);                              /* starts with a NUL */
    CHECK_EQ_U(r3dfx_caps_blob[sizeof r3dfx_caps_blob - 1], 0);     /* ends in two */
    CHECK_EQ_U(r3dfx_caps_blob[sizeof r3dfx_caps_blob - 2], 0);
    printf("        %d markers after the format line\n", n - 1);
}

TEST(every_value_is_one_its_own_parser_knows_and_every_default_is_the_unset_behaviour)
{
    const char *list[MAXM];
    const int n = caps_walk(r3dfx_caps_blob, list, MAXM);
    int i, tracks[3] = { 0, 0, 0 };
    for (i = 1; i < n; i++) {
        char var[64], val[64];
        int ok, k, kUnset;
        const int isDef = split(list[i], var, sizeof var, val, sizeof val, &ok);
        const int t = ok ? track_of(var) : 0;
        if (!ok)
            continue;
        CHECK(t != 0, list[i]);                 /* a variable of no known track */
        tracks[t]++;
        if (strcmp(val, "*") == 0) {            /* any value of the documented type */
            CHECK(!isDef, "a default is a value, never *");
            continue;
        }
        {
            const long got = parse_as(var, val, &k);
            CHECK(k, list[i]);                  /* its own parser knows the word */
            if (isDef) {
                const long unset = parse_as(var, NULL, &kUnset);
                if (got != unset)
                    fprintf(stderr, "    %s: %ld, absent: %ld\n", list[i], got, unset);
                CHECK(got == unset, list[i]);   /* the default IS what absent does */
            }
        }
    }
    CHECK(tracks[1] > 0 && tracks[2] > 0, "both tracks' groups are in the one table");
    printf("        overlay %d, AA filters %d\n", tracks[1], tracks[2]);
}

TEST(one_default_per_variable_and_each_group_contiguous)
{
    static const char *const vars[] = {
        "FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS",
        "FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS",
    };
    const char *list[MAXM];
    const int n = caps_walk(r3dfx_caps_blob, list, MAXM);
    int v, i, last = 0, switches = 0;
    for (v = 0; v < (int) (sizeof vars / sizeof vars[0]); v++) {
        int defaults = 0, any = 0;
        for (i = 1; i < n; i++) {
            char var[64], val[64];
            int ok;
            const int isDef = split(list[i], var, sizeof var, val, sizeof val, &ok);
            if (!ok || strcmp(var, vars[v]) != 0)
                continue;
            any++;
            defaults += isDef;
        }
        CHECK(any > 0, vars[v]);
        CHECK_EQ_I(defaults, 1);
    }
    /* the groups: once a track's markers stop, that track never comes back */
    for (i = 1; i < n; i++) {
        char var[64], val[64];
        int ok, t;
        split(list[i], var, sizeof var, val, sizeof val, &ok);
        t = ok ? track_of(var) : 0;
        if (t != last) {
            switches++;
            last = t;
        }
    }
    CHECK_EQ_I(switches, 2);                    /* none -> overlay -> AA filters */
}

/* ---- the panel's scanner ---------------------------------------------------------
 * ctl_caps_collect (master's ctl_logic.h, panel 2.3.0) collects RETROGL_ markers.
 * Renaming every "RETRO3DFX_" to "RETROGL_" (two bytes shorter) keeps every byte
 * around a marker - the byte before it, its characters, the NUL after it - so the
 * scanner's verdict on a renamed marker is its verdict on the original under the
 * RETRO3DFX_ prefixes (panel 2.4.0's rule; its 96-character limit moves by 2,
 * these are under 45). */
static size_t r3_rename(const char *in, size_t n, char *out)
{
    size_t i = 0, o = 0;
    while (i < n) {
        if (n - i >= 10 && memcmp(in + i, "RETRO3DFX_", 10) == 0) {
            memcpy(out + o, "RETROGL_", 8);
            o += 8;
            i += 10;
        } else {
            out[o++] = in[i++];
        }
    }
    return o;
}

/* collect from img; returns the scanner's count, *formats = format lines in the list,
 * *inImage = format lines in the image itself: "RETROGL_CAPS 1" and its NUL, a whole
 * string by the panel's own rule (ctl_caps_whole_string_at). The list cannot count a
 * second table since panel 2.4.0 (a repeated marker is collected once), the image can */
static int r3_scan(const char *img, size_t n, char *list, unsigned listLen, int *formats, int *inImage)
{
    static const char fmt[] = "RETROGL_CAPS 1";     /* sizeof: with its NUL */
    static char ren[16384];
    const char *p;
    size_t rn, i;
    int got;
    *formats = *inImage = 0;
    if (n > sizeof ren)
        return -2;
    rn = r3_rename(img, n, ren);
    for (i = 0; i + sizeof fmt <= rn; i++)
        if (memcmp(ren + i, fmt, sizeof fmt) == 0 && ctl_caps_whole_string_at(ren, (unsigned long) i))
            (*inImage)++;
    got = ctl_caps_collect(ren, (unsigned long) rn, list, listLen);
    if (got > 0)
        for (p = list; *p; p += strlen(p) + 1)
            if (strcmp(p, "RETROGL_CAPS 1") == 0)
                (*formats)++;
    return got;
}

TEST(the_panel_collects_every_marker_and_one_format_line_wherever_the_array_lands)
{
    static const char *const before[] = {
        "", "\x00", "caps", "\xd0\x2d\x71\x62\xd4\x2d\x71\x62", "PnqbTnqb", "\x9cmqb<nqbCnqbInqbPnqbTnqb"
    };
    static const char *const after[] = { "", "tail", "\xff\xff" };
    static char img[8192], list[CTL_CAPS_MAX];
    const char *mk[MAXM];
    const int nmk = caps_walk(r3dfx_caps_blob, mk, MAXM);
    const size_t blobLen = sizeof r3dfx_caps_blob;
    int b, a, i;
    for (b = 0; b < (int) (sizeof before / sizeof before[0]); b++)
        for (a = 0; a < (int) (sizeof after / sizeof after[0]); a++) {
            const size_t nb = (b == 1) ? 1 : strlen(before[b]);
            size_t n = 0;
            int got, formats, inImage, found = 0;
            memcpy(img + n, "MZ\x90\0", 4); n += 4;
            memcpy(img + n, before[b], nb); n += nb;
            memcpy(img + n, r3dfx_caps_blob, blobLen); n += blobLen;
            memcpy(img + n, after[a], strlen(after[a])); n += strlen(after[a]);
            got = r3_scan(img, n, list, sizeof list, &formats, &inImage);
            CHECK(got != -1, "the panel's list buffer (CTL_CAPS_MAX) overflowed");
            CHECK_EQ_I(got, nmk);
            CHECK_EQ_I(formats, 1);
            CHECK_EQ_I(inImage, 1);
            for (i = 0; i < nmk; i++) {
                char probe[128];
                r3_rename(mk[i], strlen(mk[i]) + 1, probe);
                if (ctl_caps_has(list, probe))
                    found++;
                else
                    fprintf(stderr, "    before #%d after #%d: missing %s\n", b, a, mk[i]);
            }
            CHECK_EQ_I(found, nmk);
        }
}

/* the two tables the merge carried before the integration commit, exactly as the
 * branches shipped them: 60f2a0e's gcaps.h and 1addbe8's hwcaaf.c hwcAafCaps */
static const char osd_60f2a0e[] =
    "\0RETRO3DFX_CAPS 1"
    "\0RETRO3DFX_CAP:FX_GLIDE_OSD=0" "\0RETRO3DFX_CAP:FX_GLIDE_OSD=fps" "\0RETRO3DFX_CAP:FX_GLIDE_OSD=full"
    "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0" "\0RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*"
    "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0" "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl"
    "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr" "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl"
    "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br" "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl"
    "\0";
static const char aaf_1addbe8[] =
    "\0RETRO3DFX_CAPS 1"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock" "\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth" "\0RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0" "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25" "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75" "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5" "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=*" "\0RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0"
    "\0RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0" "\0RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1"
    "\0RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0"
    "\0";

TEST(the_merges_two_tables_gave_two_format_lines_and_the_one_table_has_the_same_markers)
{
    static char img[8192], list[CTL_CAPS_MAX], one[CTL_CAPS_MAX];
    const char *mk[MAXM], *ma[MAXM], *mb[MAXM];
    const int nmk = caps_walk(r3dfx_caps_blob, mk, MAXM);
    const int na = caps_walk(osd_60f2a0e, ma, MAXM), nb = caps_walk(aaf_1addbe8, mb, MAXM);
    size_t n = 0;
    int got, formats, inImage, i;
    memcpy(img + n, "MZ\x90\0", 4); n += 4;
    memcpy(img + n, osd_60f2a0e, sizeof osd_60f2a0e); n += sizeof osd_60f2a0e;
    memcpy(img + n, "glue\0", 5); n += 5;
    memcpy(img + n, aaf_1addbe8, sizeof aaf_1addbe8); n += sizeof aaf_1addbe8;
    got = r3_scan(img, n, list, sizeof list, &formats, &inImage);
    CHECK_EQ_I(inImage, 2);                     /* the defect the integration removed */
    /* the panel (2.4.0+) collects a repeated marker once: the union, one format line */
    CHECK_EQ_I(formats, 1);
    CHECK_EQ_I(got, na + nb - 1);
    /* the one table carries exactly the two branches' markers: their union, one format line */
    CHECK_EQ_I(nmk, na + nb - 1);
    for (i = 1; i < na; i++) {
        int j, hit = 0;
        for (j = 1; j < nmk; j++) hit += strcmp(ma[i], mk[j]) == 0;
        CHECK(hit == 1, ma[i]);
    }
    for (i = 1; i < nb; i++) {
        int j, hit = 0;
        for (j = 1; j < nmk; j++) hit += strcmp(mb[i], mk[j]) == 0;
        CHECK(hit == 1, mb[i]);
    }
    got = r3_scan(r3dfx_caps_blob, sizeof r3dfx_caps_blob, one, sizeof one, &formats, &inImage);
    CHECK_EQ_I(formats, 1);
    CHECK_EQ_I(inImage, 1);
    CHECK_EQ_I(got, nmk);
}

MUNIT_MAIN("h5 Glide 094g integration: one capability table (" SRC_FROM ")", {
    RUN(one_format_line_and_every_marker_well_formed);
    RUN(every_value_is_one_its_own_parser_knows_and_every_default_is_the_unset_behaviour);
    RUN(one_default_per_variable_and_each_group_contiguous);
    RUN(the_panel_collects_every_marker_and_one_format_line_wherever_the_array_lands);
    RUN(the_merges_two_tables_gave_two_format_lines_and_the_one_table_has_the_same_markers);
})
