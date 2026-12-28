/* test_gameres.c - TRUE-SOURCE: compiles agent/shared/gameres.h, the logic the
 * agent runs to decide what resolution each staged game gets on this box.
 *
 * WHAT THIS PINS, and why each one is here rather than trusted:
 *
 *  1. THE DEFECT THAT PROMPTED THE PASS. HalfLife1/install.reg pins the shared
 *     GoldSrc mode key to 1024x768 and gs_merge_reg() re-applies it on every
 *     sync, on every box. The rule table must expand to the PANEL's mode on a
 *     1080p machine, or the pass exists and changes nothing - which is this
 *     project's signature failure, a fix that reports success.
 *
 *  2. THE TWO MODE TABLES DIVERGE AT INDEX 8. id Tech 2's entry 8 is 1280x960
 *     (4:3); id Tech 3's is 1280x1024 (5:4). Handing a Quake III-family engine
 *     the id Tech 2 index asks a 16:9 panel for a squashed picture, measured on
 *     SoF2 on .123. Both selectors are asserted against the same target.
 *
 *  3. NO EDID MEANS A 4:3 TUBE, NOT "BELIEVE THE DESKTOP". .133 lost its EDID
 *     across a reboot and the old fallback instantly handed 1280x1024 back to a
 *     tube measured at 37x28 cm that morning. The test drives exactly that.
 *
 *  4. A MODE MUST BE ONE THE DRIVER OFFERS. On .246 an unofferable 1152x864
 *     made RTCW set the desktop to 1280x960 and then draw into a window with
 *     r_fullscreen still 1 - it neither errored nor did what was asked.
 *
 *  5. AN EMPTY MODE LIST MEANS "COULD NOT ASK", NOT "NOTHING IS OFFERED".
 *     .143's GeForce 6800 answers ENUM_CURRENT_SETTINGS and then returns FALSE
 *     at index 0. Treating that as a refusal would drive every title to the
 *     640x480 floor on exactly the boxes whose driver is least cooperative.
 *
 *  6. THE LIVE DESKTOP MODE IS NEVER AN INPUT. gr_decide() is not even given
 *     one - the signature is the assertion. A game that exits without restoring
 *     leaves the desktop at 640x480 (.123 and .240 were both found there), and
 *     a pass that WRITES that conclusion pins the box at 640x480 for good.
 */

#include "munit.h"
#include <string.h>
#include <stdlib.h>

#include "../../agent/shared/gameres.h"

/* Case-insensitive ".bat" suffix test. Windows filenames are case-insensitive
 * and this repo has paid for case-sensitive comparisons against them more than
 * once, so the check that keeps this table out of the launchers is written the
 * way the filesystem actually behaves. */
static int ends_with_bat(const char *s)
{
    size_t n = strlen(s);
    if (n < 4) return 0;
    s += n - 4;
    return s[0] == '.'
        && (s[1] == 'b' || s[1] == 'B')
        && (s[2] == 'a' || s[2] == 'A')
        && (s[3] == 't' || s[3] == 'T');
}

/* ------------------------------------------------------------------ */
/* Real fleet panels and the modes their drivers really enumerate.      */
/* ------------------------------------------------------------------ */

/* A 1080p LCD: 60 Hz everywhere, which is what a flat panel offers. */
static void modes_lcd1080(gr_modes_t *l)
{
    static const int t[][3] = {
        {640,480,60},{720,480,60},{800,600,60},{1024,768,60},{1152,864,60},
        {1280,720,60},{1280,960,60},{1280,1024,60},{1360,768,60},
        {1440,900,60},{1600,900,60},{1680,1050,60},{1920,1080,60}
    };
    size_t i;
    gr_modes_reset(l);
    for (i = 0; i < sizeof(t)/sizeof(t[0]); i++)
        gr_modes_add(l, t[i][0], t[i][1], t[i][2]);
}

/*
 * A CRT, where refresh is the whole point: the rate on offer FALLS as the
 * resolution rises, which is why "the monitor's highest refresh" is not one
 * number for the box. Each row is added several times, the way a driver
 * enumerates one entry per (resolution, depth, rate) - including the 0 Hz
 * "driver default" sentinel, which must never be chosen.
 */
static void modes_crt(gr_modes_t *l)
{
    static const int t[][3] = {
        {640,480,0},{640,480,60},{640,480,85},{640,480,120},
        {800,600,60},{800,600,85},{800,600,120},
        {1024,768,60},{1024,768,85},{1024,768,100},
        {1152,864,60},{1152,864,85},
        {1280,960,60},{1280,960,75},
        {1280,1024,60},{1280,1024,75},
        {1600,1200,60}
    };
    size_t i;
    gr_modes_reset(l);
    for (i = 0; i < sizeof(t)/sizeof(t[0]); i++)
        gr_modes_add(l, t[i][0], t[i][1], t[i][2]);
}

/* .123 / .145 / .240 / .246 - a 1920x1080 panel. The DELL P2312H does NOT set
 * the digital-input bit; it is caught by the refresh-range half of the test,
 * which is exactly why that half exists. */
static gr_panel_t panel_1080p(void)
{
    gr_panel_t p;
    memset(&p, 0, sizeof(p));
    p.ok = 1; p.native_w = 1920; p.native_h = 1080; p.native_hz = 60;
    p.digital = 0; p.vmax = 76; p.hcm = 51; p.vcm = 29;
    return p;
}

/* .171 - a Gateway VX1120, a 4:3 tube that quotes 75 Hz preferred and 160 Hz
 * maximum. Its desktop was persisted at 1280x1024, i.e. 5:4 on a 4:3 tube. */
static gr_panel_t panel_crt43(void)
{
    gr_panel_t p;
    memset(&p, 0, sizeof(p));
    p.ok = 1; p.native_w = 1920; p.native_h = 1440; p.native_hz = 75;
    p.digital = 0; p.vmax = 160; p.hcm = 36; p.vcm = 27;
    return p;
}

static gr_panel_t panel_none(void)
{
    gr_panel_t p;
    memset(&p, 0, sizeof(p));
    return p;
}

/* ------------------------------------------------------------------ */

TEST(t_lcd_gets_native)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    CHECK_EQ_I(t.lcd, 1);
    CHECK_EQ_I(t.w, 1920);
    CHECK_EQ_I(t.h, 1080);
    CHECK(strcmp(t.aspect, "16:9") == 0,
          "the target aspect should read 16:9");
    CHECK_EQ_I(t.wide, 1);
    CHECK_EQ_I(t.edid, 1);

    /* The 4:3-only engines get a correctly PROPORTIONED mode, never 1280x1024
     * and never a stretched 16:9 one. 1280x960 is the largest classic 4:3 mode
     * inside 1920x1080 that this driver offers. */
    CHECK_EQ_I(t.w43, 1280);
    CHECK_EQ_I(t.h43, 960);

    /* vert- correction: 106 at 16:9, so the 4:3 vertical field of view is
     * preserved rather than cropped. */
    CHECK_EQ_I(t.fov, 106);
    CHECK_EQ_I(t.d3ar, 1);            /* id Tech 4: 1 = 16:9 */
}

/* THE TABLES DIVERGE AT INDEX 8 AND THAT IS THE WHOLE POINT OF HAVING TWO. */
TEST(t_q2_q3_tables_differ)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    /* id Tech 2 index 8 IS 1280x960 - the same mode as the 4:3 target. */
    CHECK_EQ_I(t.q2mode, 8);
    CHECK_EQ_I(gr_q2tab[t.q2mode].w, 1280);
    CHECK_EQ_I(gr_q2tab[t.q2mode].h, 960);

    /* id Tech 3 index 8 is 1280x1024 - 5:4 - so the selector must NOT choose
     * it and lands on 7 = 1152x864 instead. Asserting the resolution and not
     * just the index, because the index alone would pass with either table. */
    CHECK_EQ_I(t.q3mode, 7);
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 1152);
    CHECK_EQ_I(gr_q3tab[t.q3mode].h, 864);
    CHECK_EQ_I(gr_q3tab[8].h, 1024);      /* the trap, still there */

    /* And the two indices are NOT interchangeable: handing FR_Q2MODE to an
     * id Tech 3 engine here would ask for 1280x1024 on a 16:9 panel. */
    CHECK_EQ_I(gr_q3tab[t.q2mode].h, 1024);
}

TEST(t_crt_never_5_4)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    modes_crt(&l);
    /* The desktop is PERSISTED at 1280x1024 - the wrong shape it was found in. */
    gr_decide(&pan, &l, 1280, 1024, 85, 32, 0, 0, &t);

    CHECK_EQ_I(t.lcd, 0);
    CHECK_EQ_I(t.w, 1280);
    CHECK_EQ_I(t.h, 960);             /* 4:3, not the 5:4 it was in */
    CHECK(strcmp(t.aspect, "4:3") == 0,
          "the target aspect should read 4:3");
    CHECK_EQ_I(t.fov, 90);
    CHECK_EQ_I(t.fr_hz, 85);          /* FLEETRES's FR_HZ, not a hardcoded 60 */
}

/* .133 lost its EDID across a reboot and was instantly handed 1280x1024 back. */
TEST(t_no_edid_assumes_4_3)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_none();
    modes_crt(&l);
    gr_decide(&pan, &l, 1280, 1024, 85, 32, 0, 0, &t);

    CHECK_EQ_I(t.edid, 0);            /* inferred, and it SAYS so */
    CHECK_EQ_I(t.lcd, 0);
    CHECK_EQ_I(t.w, 1280);
    CHECK_EQ_I(t.h, 960);
}

/* An unofferable mode is never chosen - on .246 that made RTCW draw into a
 * window with r_fullscreen still 1. */
TEST(t_only_offered_modes)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    modes_lcd1080(&l);

    /* Take 1152x864 away, as .246's driver does. */
    {
        gr_modes_t l2; int i;
        gr_modes_reset(&l2);
        for (i = 0; i < l.n; i++)
            if (!(l.m[i].w == 1152 && l.m[i].h == 864))
                gr_modes_add(&l2, l.m[i].w, l.m[i].h, l.m[i].hz);
        l = l2;
    }
    CHECK_EQ_I(gr_modes_have(&l, 1152, 864), 0);

    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);
    CHECK((gr_q3tab[t.q3mode].w) != (1152),
          "gr_q3tab[t.q3mode].w must not equal 1152");
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 1024);
    CHECK_EQ_I(t.w43, 1280);          /* 1152 is gone, 1280 remains */
}

/* A driver that enumerates nothing means "could not ask". */
TEST(t_empty_list_is_not_a_refusal)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_none();
    gr_modes_reset(&l);
    gr_modes_add(&l, 1024, 768, 0);             /* only the desktop is known */
    gr_decide(&pan, &l, 1024, 768, 100, 32, 0, 0, &t);

    CHECK_EQ_I(t.w, 1024);
    CHECK_EQ_I(t.h, 768);
    CHECK_EQ_I(t.w43, 1024);
    /* NOT the 640x480 floor: with an unusable list every table entry that
     * FITS is treated as available. */
    CHECK_EQ_I(gr_q2tab[t.q2mode].w, 1024);
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 1024);
    /* The driver told us the resolution but no rate for it, so the refresh is
     * NOT known: `hz` must be 0, meaning "leave it alone". Answering 100 here
     * by borrowing the persisted mode's rate would be claiming a measurement
     * that was never taken. FR_HZ still reports it, because "the mode it is
     * persisted at" IS a measurement - of the mode, not of the ceiling. */
    CHECK_EQ_I(t.hz, 0);
    CHECK_EQ_I(t.fr_hz, 100);
}

/* .171: an Intel 865G driving the desktop and a Voodoo 2 doing the 3D, with a
 * hard 800x600 ceiling that no display-class scan can see. */
TEST(t_per_box_cap)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    modes_crt(&l);
    gr_decide(&pan, &l, 1280, 1024, 75, 32, 800, 600, &t);

    CHECK_EQ_I(t.w, 800);
    CHECK_EQ_I(t.h, 600);
    CHECK_EQ_I(t.w43, 800);
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 800);
}

/* ------------------------------------------------------------------ */
/* substitution and the rule table                                      */
/* ------------------------------------------------------------------ */

TEST(t_expand)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    char out[256];
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    CHECK_EQ_I(gr_expand("dword:%W%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "dword:1920") == 0,
          "expansion should produce dword:1920");
    CHECK_EQ_I(gr_expand("%W%x%H%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "1920x1080") == 0,
          "expansion should produce 1920x1080");
    CHECK_EQ_I(gr_expand("%W43%x%H43%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "1280x960") == 0,
          "expansion should produce 1280x960");

    /* DOSBox: `original` retargets the WHOLE DESKTOP to the DOS mode, which on
     * a 16:9 LCD is a stretched upscale left behind after a crash. */
    CHECK_EQ_I(gr_expand("%DOSFULLRES%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "desktop") == 0,
          "expansion should produce desktop");

    /* Turok 2 keeps one boolean per mode; exactly the 4:3 target is on. */
    CHECK_EQ_I(gr_expand("%SEL43:1280x960%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "1") == 0,
          "expansion should produce 1");
    CHECK_EQ_I(gr_expand("%SEL43:1024x768%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "0") == 0,
          "expansion should produce 0");

    /* An unknown token is left ALONE rather than silently becoming empty - a
     * value that quietly loses its number is how a config ends up saying
     * `r_customwidth ""`. */
    CHECK_EQ_I(gr_expand("%NOSUCH%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "%NOSUCH%") == 0,
          "expansion should produce %NOSUCH%");

    /* Overflow is an ERROR, never a truncation. */
    CHECK((gr_expand("%W%x%H%", &t, out, 4)) != (0),
          "gr_expand(%W%x%H%, &t, out, 4) must not equal 0");
}

TEST(t_rules_wellformed)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    int i;
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    CHECK((GR_RULE_COUNT) > (0),
          "GR_RULE_COUNT must exceed 0");
    for (i = 0; i < GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        char out[1024];

        CHECK((r->title) != NULL,
              "r->title must be present");
        CHECK((r->file) != NULL,
              "r->file must be present");
        CHECK((r->op) <= (GR_OP_VARIANT),
              "r->op must not exceed GR_OP_VARIANT");

        /* Every argument a rule carries must expand, and must FIT. A rule that
         * silently truncated would ship half a resolution. */
        if (r->arg1)
            CHECK_EQ_I(gr_expand(r->arg1, &t, out, sizeof(out)), 0);
        if (r->arg2)
            CHECK_EQ_I(gr_expand(r->arg2, &t, out, sizeof(out)), 0);
        if (r->arg3)
            CHECK_EQ_I(gr_expand(r->arg3, &t, out, sizeof(out)), 0);

        if (r->op == GR_OP_CFG) {
            const char *body = gr_cfg_body(r->arg1);
            CHECK((body) != NULL, "body must be present");        /* a named kind must exist */
            CHECK_EQ_I(gr_expand(body, &t, out, sizeof(out)), 0);
        }
        if (r->op == GR_OP_REG) {
            CHECK(strcmp(r->file, "HKLM") == 0
                           || strcmp(r->file, "HKCU") == 0, "must hold");
            CHECK((r->arg3) != NULL,
                  "r->arg3 must be present");
            /* A typo in the type prefix would make gr_w_reg refuse the write
             * and the value would never be set. */
            CHECK(strncmp(r->arg3, "dword:", 6) == 0
                           || strncmp(r->arg3, "sz:", 3) == 0, "must hold");
        } else {
            /* Never point a config rule at a launcher: those belong to
             * stage-fleetres.py, and two mechanisms owning one .bat has
             * already destroyed a generated disc-mount launcher once. */
            CHECK(!(ends_with_bat(r->file)),
                  "must not hold");
        }
    }
}

/*
 * THE DEFECT THIS PASS EXISTS FOR.
 *
 * HalfLife1/install.reg pins HKCU\Software\Valve\Half-Life\Settings
 * ScreenWidth=0x400 (1024), and gs_merge_reg() re-applies it on every sync on
 * every box. That one key is the mode for every GoldSrc title on the machine -
 * there is no Software\Valve\CounterStrike key at all - and Counter-Strike
 * cannot override it from its command line. So on a 1080p panel the rule must
 * expand to 1920x1080, or the pass runs, logs success and changes nothing.
 */
TEST(t_goldsrc_reaches_the_panel)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    int i, w = 0, h = 0, engw = 0, engh = 0, shared_key = 0;
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    for (i = 0; i < GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        char out[64];
        if (r->op != GR_OP_REG) continue;
        if (strcmp(r->arg1, "Software\\Valve\\Half-Life\\Settings") != 0)
            continue;
        shared_key = 1;
        gr_expand(r->arg3, &t, out, sizeof(out));
        if (!strcmp(r->arg2, "ScreenWidth"))   w    = atoi(out + 6);
        if (!strcmp(r->arg2, "ScreenHeight"))  h    = atoi(out + 6);
        if (!strcmp(r->arg2, "EngineModeW"))   engw = atoi(out + 6);
        if (!strcmp(r->arg2, "EngineModeH"))   engh = atoi(out + 6);
    }
    CHECK_EQ_I(shared_key, 1);
    CHECK_EQ_I(w, 1920);
    CHECK_EQ_I(h, 1080);
    /* BOTH halves. The launcher's Screen* and the engine's EngineMode* are two
     * different sets and the engine comes up at its own 400x300 default unless
     * they agree - A/B'd on .133. */
    CHECK_EQ_I(engw, 1920);
    CHECK_EQ_I(engh, 1080);
    /* And it must NOT be the value install.reg ships. */
    CHECK((w) != (1024),
          "w must not equal 1024");
}

/* Every id Tech 3 title with the custom-mode branch reaches the panel's full
 * mode; the forks without it fall back to an index and must NOT claim -1. */
TEST(t_idtech3_split)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    char out[1024];
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    CHECK_EQ_I(gr_expand(gr_cfg_body(NULL), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "seta r_mode \"-1\"") != NULL,
          "an engine with the custom-mode branch must be given r_mode -1");
    CHECK(strstr(out, "seta r_customwidth \"1920\"") != NULL,
          "and the panel's full width");
    CHECK(strstr(out, "seta r_customheight \"1080\"") != NULL,
          "and the panel's full height");
    CHECK(strstr(out, "seta cg_fov \"106\"") != NULL,
          "id Tech 3 is vert-, so 16:9 needs the hor+ FOV or you see LESS");

    /* RTCW: the same custom mode, WITHOUT cg_fov - the configuration verified
     * at 1920x1080 on .240. (SoF2 and RTCW sat on an id Tech 3 INDEX until
     * 2026-09-29; sof2mp.exe's 640x480 was r_mode's registered minimum, now
     * patched, and RTCW's the first-run preset pass - not a missing branch.) */
    CHECK_EQ_I(gr_expand(gr_cfg_body("idtech3-custom-nofov"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "seta r_mode \"-1\"") != NULL,
          "RTCW renders 1920x1080 through r_mode -1");
    CHECK(strstr(out, "seta r_customwidth \"1920\"") != NULL,
          "and the panel's full width");
    CHECK(strstr(out, "seta r_customheight \"1080\"") != NULL,
          "and the panel's full height");
    CHECK(strstr(out, "cg_fov") == NULL,
          "RTCW was verified without a cg_fov line - none may be written");
    CHECK(gr_cfg_body("idtech3-index") == NULL,
          "no rule may still hand an id Tech 3 title a mode index");

    /* id Tech 2 has neither: a fixed table, no custom mode. The staged exes
     * are PATCHED so entry 9 is 1920x1080, and the body carries %Q2WIDE% -
     * 9 on this 16:9 box that offers 1920x1080 (t_q2wide_per_box has the
     * rest). Not q2mode: that is 8 here, 1280x960. */
    CHECK_EQ_I(gr_expand(gr_cfg_body("idtech2"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "r_custom") == NULL,
          "id Tech 2 has no custom-mode cvars at all");
    CHECK(strstr(out, "set gl_mode \"9\"") != NULL,
          "the patched id Tech 2 exes get gl_mode 9 = 1920x1080 on a 1080p box");
}

/*
 * THE BUG THIS CAUGHT ON HARDWARE. The KV writer replaces a whole LINE, so it
 * has to be given "ResolutionX=1024". Given the bare "1024" it replaced the
 * line with "1024", which then no longer parses as key=value - so the next
 * pass matched nothing and APPENDED another "1024". Three GAMERES runs on .191
 * left Descent 2's DESCENT.CFG with six junk lines and no resolution, every
 * run reporting success.
 */
/*
 * FR_Q2WIDE / %Q2WIDE% - gl_mode for the PATCHED id Tech 2 exes, whose entry 9
 * is 1920x1080 (provisioning/patches/idtech2). The expectations are the ones
 * tests/python/test_patch_idtech2.py pins for apply.fr_q2wide(), the reference.
 */
static void add_rows(gr_modes_t *l, const int (*t)[3], size_t n);

TEST(t_q2wide_per_box)
{
    /* .123 / .145 / .240: 1280x960 listed at 75 Hz, 1920x1080 only at 60 */
    static const int t123[][3] = {
        {640,480,60},{640,480,75},{800,600,60},{800,600,75},{1024,768,60},
        {1024,768,75},{1152,864,75},{1280,720,60},{1280,960,60},{1280,960,75},
        {1280,1024,60},{1280,1024,75},{1440,900,60},{1680,1050,60},{1920,1080,60}
    };
    static const int t124[][3] = {
        {640,480,85},{800,600,85},{1024,768,85},{1152,864,85},{1280,960,85},
        {1280,1024,85},{1600,1200,85},{1280,720,60},{1680,1050,60}
    };
    static const int tube[][3] = {   /* a 1600x1200 tube NOT listing 1280x960 */
        {640,480,85},{800,600,85},{1024,768,85},{1152,864,85},{1600,1200,75}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p;
    char out[128];
    size_t i;

    p = panel_1080p();
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    add_rows(&l, t123, sizeof(t123) / sizeof(t123[0]));
    gr_decide(&p, &l, 1920, 1080, 60, 32, 0, 0, &t);
    CHECK_EQ_I(t.q2mode, 8);
    CHECK_EQ_I(t.q2wide, 9);
    CHECK_EQ_I(gr_q2wide_res(t.q2wide).w, 1920);
    CHECK_EQ_I(gr_q2wide_res(t.q2wide).h, 1080);
    /* the rate follows the MODE: hzq2 is taken at 1280x960 (75 Hz), which
     * would ask a 1920x1080 picture for 75 */
    CHECK_EQ_I(t.hzq2, 75);
    CHECK_EQ_I(t.hzq2wide, 60);
    CHECK_EQ_I(gr_expand("%Q2MODE% %Q2WIDE% %HZQ2% %HZQ2WIDE%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "8 9 75 60") == 0, "the patched-exe tokens expand");

    /* the same panel whose driver does NOT offer 1920x1080: gr_decide falls
     * back to the largest 16:9 mode it does list, and q2wide to the 4:3
     * selector - q2mode itself, never 9 */
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    for (i = 0; i < sizeof(t123) / sizeof(t123[0]) - 1; i++)
        gr_modes_add(&l, t123[i][0], t123[i][1], t123[i][2]);
    gr_decide(&p, &l, 1920, 1080, 60, 32, 0, 0, &t);
    CHECK(t.q2wide != 9, "no 1920x1080 on offer -> never 9");
    CHECK_EQ_I(t.q2wide, t.q2mode);

    /* ResCap 1280x720 on the 1080p panel: 16:9 but below 1920x1080 */
    modes_lcd1080(&l);
    gr_decide(&p, &l, 1920, 1080, 60, 32, 1280, 720, &t);
    CHECK_EQ_I(t.w, 1280); CHECK_EQ_I(t.h, 720);
    CHECK_EQ_I(t.q2wide, 4);
    CHECK_EQ_I(t.q2wide, t.q2mode);

    /* .124's HP P1120 CRT: 4:3 target 1280x960 -> 8, the same as q2mode */
    memset(&p, 0, sizeof(p));
    p.ok = 1; p.native_w = 1600; p.native_h = 1200; p.native_hz = 85;
    p.vmax = 160; p.hcm = 40; p.vcm = 30;
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    add_rows(&l, t124, sizeof(t124) / sizeof(t124[0]));
    gr_decide(&p, &l, 1280, 1024, 85, 32, 0, 0, &t);
    CHECK_EQ_I(t.q2mode, 8);
    CHECK_EQ_I(t.q2wide, 8);

    /* ...and raised to 1600x1200: q2mode is 9 = 1600x1200 on a STOCK exe,
     * but on a patched one 9 is 16:9, so q2wide must not be 9 */
    gr_decide(&p, &l, 1600, 1200, 85, 32, 0, 0, &t);
    CHECK_EQ_I(t.q2mode, 9);
    CHECK_EQ_I(t.q2wide, 8);

    /* a 1600x1200 tube that does not list 1280x960: the selector RE-RUNS
     * with the table capped at 8 (1152x864 = 7); a clamp to 8 would ask
     * for a mode the driver refuses, and ref_gl opens a WINDOW for that */
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    add_rows(&l, tube, sizeof(tube) / sizeof(tube[0]));
    gr_decide(&p, &l, 1600, 1200, 75, 32, 0, 0, &t);
    CHECK_EQ_I(t.q2mode, 9);
    CHECK_EQ_I(t.q2wide, 7);

    /* .143: no EDID, a 4:3 tube; a short list is "could not ask" */
    p = panel_none();
    gr_modes_reset(&l);
    gr_modes_add(&l, 1024, 768, 0);
    gr_decide(&p, &l, 1280, 960, 0, 32, 0, 0, &t);
    CHECK(t.q2wide != 9, "a no-EDID box is a 4:3 tube - never mode 9");
    CHECK_EQ_I(t.q2wide, t.q2mode);
}

/* GR_OP_VARIANT (agent 1.101.0): the STOCK id Tech 2 exe - whose menu lists
 * its own default modes up to 1600x1200 - on every box that is not handed
 * gl_mode 9; the 1920x1080-patched one only where it is. User, 2026-11-13,
 * .123's no-EDID CRT: "make sure the default resolutions are available - not
 * the 1080p ones". One decision with the cfg rows, so never stock+9. */
TEST(t_variant_follows_q2wide)
{
    static const int lcd[][3] = {
        {640,480,60},{800,600,60},{1024,768,60},{1280,720,60},{1280,960,60},
        {1280,1024,60},{1440,900,60},{1680,1050,60},{1920,1080,60}
    };
    static const int tube[][3] = {
        {640,480,85},{800,600,85},{1024,768,85},{1152,864,85},{1280,960,85},
        {1280,1024,85},{1600,1200,85}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p;
    size_t i;

    /* the old wide answer: a 1080p LCD -> the patched exe */
    p = panel_1080p();
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    for (i = 0; i < sizeof(lcd) / sizeof(lcd[0]); i++)
        gr_modes_add(&l, lcd[i][0], lcd[i][1], lcd[i][2]);
    gr_decide(&p, &l, 1920, 1080, 60, 32, 0, 0, &t);
    CHECK(gr_variant_want_wide(t.q2wide), "1080p LCD -> wide exe");

    /* .123 since 2026-11-13: no EDID, desktop 1280x1024, driver lists 1080p
     * anyway (no monitor ranges) -> STOCK, never the 1920x1080 table */
    p = panel_none();
    gr_modes_reset(&l);
    for (i = 0; i < sizeof(lcd) / sizeof(lcd[0]); i++)
        gr_modes_add(&l, lcd[i][0], lcd[i][1], lcd[i][2]);
    gr_decide(&p, &l, 1280, 1024, 100, 32, 0, 0, &t);
    CHECK(!gr_variant_want_wide(t.q2wide), "no-EDID CRT -> stock exe");

    /* a 4:3 tube at 1600x1200: stock (its own entry 9 IS 1600x1200) */
    memset(&p, 0, sizeof(p));
    p.ok = 1; p.native_w = 1600; p.native_h = 1200; p.native_hz = 85;
    p.vmax = 160; p.hcm = 40; p.vcm = 30;
    gr_modes_reset(&l); l.hz_cap = p.vmax;
    for (i = 0; i < sizeof(tube) / sizeof(tube[0]); i++)
        gr_modes_add(&l, tube[i][0], tube[i][1], tube[i][2]);
    gr_decide(&p, &l, 1600, 1200, 85, 32, 0, 0, &t);
    CHECK(!gr_variant_want_wide(t.q2wide), "4:3 tube -> stock exe");

    /* the rule itself, both values */
    CHECK(gr_variant_want_wide(9), "9 -> wide");
    CHECK(!gr_variant_want_wide(8), "8 -> stock (OLD-BUGGY: the library's one exe was wide everywhere)");
}

TEST(t_kv_line_is_composed)
{
    char out[64];

    CHECK_EQ_I(gr_kv_line("ResolutionX", "1024", out, sizeof(out)), 0);
    CHECK(strcmp(out, "ResolutionX=1024") == 0,
          "a KV rule writes key=value, never the bare value");
    CHECK(strchr(out, '=') != NULL,
          "without the = the line stops being key=value and the next pass "
          "appends instead of replacing");

    /* Overflow is an error, not a truncated line - a half-written key would
     * match nothing and append forever, which is the same fault again. */
    CHECK(gr_kv_line("ResolutionX", "1024", out, 8) != 0,
          "gr_kv_line must refuse rather than truncate");

    /* And no rule may carry its own '=', or composing would double it. */
    {
        int i;
        for (i = 0; i < GR_RULE_COUNT; i++)
            if (gr_rules[i].op == GR_OP_KV)
                CHECK(strchr(gr_rules[i].arg2, '=') == NULL,
                      "a KV rule supplies the VALUE only; the writer adds the =");
    }
}


/*
 * THE HIGHEST REFRESH THE MONITOR SUPPORTS, PER RESOLUTION.
 *
 * A rate is offered per mode, not per box: this tube does 100 Hz at 1024x768
 * and only 75 at 1280x960. One `hz` for the machine would therefore be wrong
 * for one of the two engines running at those two targets, which is the same
 * shape as one resolution for eight monitors.
 */
TEST(t_refresh_is_per_resolution)
{
    gr_modes_t l;
    modes_crt(&l);

    CHECK_EQ_I(gr_best_hz(&l, 1024, 768), 100);
    CHECK_EQ_I(gr_best_hz(&l, 1280, 960), 75);
    CHECK_EQ_I(gr_best_hz(&l, 640, 480), 120);

    /* The 0 Hz "use the driver default" sentinel is not a rate. 640x480 was
     * added with 0 first and must still answer 120, not 0. */
    CHECK(gr_hz_is_real(0) == 0, "0 Hz is a sentinel, never a refresh rate");
    CHECK(gr_hz_is_real(1) == 0, "1 Hz is a sentinel too");
    CHECK(gr_hz_is_real(60) == 1, "60 Hz is real");

    /* A resolution the driver never offered has no rate, and 0 must be read
     * as "leave it alone" - never as 60, which is the staged-constant mistake
     * one field to the right. */
    CHECK_EQ_I(gr_best_hz(&l, 1920, 1080), 0);
}

/*
 * THE PANEL'S OWN CEILING BOUNDS IT. Drivers list rates an analogue monitor
 * cannot sync, and on a tube the good outcome of asking is "out of range" on
 * a screen nobody is standing in front of.
 */
TEST(t_refresh_is_clamped_to_the_edid)
{
    gr_modes_t l;
    size_t i;
    static const int t[][3] = {
        {1024,768,60},{1024,768,85},{1024,768,100},{1024,768,120}
    };

    /* A panel that says it tops out at 100 Hz. */
    gr_modes_reset(&l);
    l.hz_cap = 100;
    for (i = 0; i < sizeof(t)/sizeof(t[0]); i++)
        gr_modes_add(&l, t[i][0], t[i][1], t[i][2]);
    CHECK_EQ_I(gr_best_hz(&l, 1024, 768), 100);

    /* THE CLAMP MUST BITE ON THE WAY IN. Only the best rate per resolution is
     * kept, so a clamp applied at read time would have stored 120 and had
     * nothing left to fall back to - it would answer 0 and lose the 100 Hz
     * this monitor really does support. */
    gr_modes_reset(&l);
    l.hz_cap = 90;
    for (i = 0; i < sizeof(t)/sizeof(t[0]); i++)
        gr_modes_add(&l, t[i][0], t[i][1], t[i][2]);
    CHECK_EQ_I(gr_best_hz(&l, 1024, 768), 85);

    /* No EDID means no measurement and therefore no clamp - not a clamp of 0,
     * which would refuse every rate on the box. */
    gr_modes_reset(&l);
    l.hz_cap = 0;
    for (i = 0; i < sizeof(t)/sizeof(t[0]); i++)
        gr_modes_add(&l, t[i][0], t[i][1], t[i][2]);
    CHECK_EQ_I(gr_best_hz(&l, 1024, 768), 120);
}

/* A file BOTH the agent and the title's launcher write must carry the SAME
 * number, or each rewrites the other's copy on every sync and launch forever -
 * and the "0 value(s) changed" contract that catches real faults dies with it.
 * The id Tech 3 bodies therefore use %FRHZ%, the persisted desktop rate, which
 * is exactly what FLEETRES publishes as FR_HZ. */
TEST(t_shared_files_use_the_launchers_number)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    char out[1024];
    modes_crt(&l);
    gr_decide(&pan, &l, 1280, 1024, 85, 32, 0, 0, &t);

    CHECK_EQ_I(t.fr_hz, 85);                /* the mode it is persisted at */
    CHECK_EQ_I(t.hz, 75);                   /* the best at the 1280x960 target */

    CHECK_EQ_I(gr_expand(gr_cfg_body(NULL), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "seta r_displayRefresh \"85\"") != NULL,
          "the shared cfg carries FR_HZ, the number the launcher also writes");
    CHECK(strstr(out, "seta r_displayRefresh \"75\"") == NULL,
          "using the per-target rate here would fight the launcher forever");

    /* Serious Engine's Game_startup.ini is written by both, too - with
     * FR_SE1HZ, which FLEETRES.EXE takes from the same gr_se1_rate(): 75 at
     * the 1280x960 target, where 85 is not listed (2026-12-28). */
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "gfx_iRefreshRate=75;") != NULL,
          "Game_startup.ini is a shared file and takes the same number");
    CHECK_EQ_I(t.se1_rate, gr_se1_rate(&l, t.w, t.h, t.fr_hz, t.hz));

    /* FR_HZ reproduces FLEETRES exactly, including its 60 fallback for a mode
     * whose rate the driver did not report. */
    gr_decide(&pan, &l, 1280, 1024, 0, 32, 0, 0, &t);
    CHECK_EQ_I(t.fr_hz, 60);
}


/* SERIOUS ENGINE 1 ON WINDOWS 7 (fix 2026-09-29, agent 1.93.x; gameres.h
 * gr_se1_hz + the "ssam" body, FLEETRES.EXE FR_SE1HZ). With a non-zero
 * gfx_iRefreshRate the engine's ChangeDisplaySettings carries
 * DMDISPLAYFLAGS_TEXTMODE (4) with the rate; Windows 7 refuses it at every
 * resolution and the game dies with "Cannot set display mode! ... unable to
 * find display mode with OpenGL acceleration" (.195, Radeon HD 5450). XP
 * ignores the flag, so XP must KEEP the rate - a CRT at 85 Hz must not fall to
 * the engine's default. */
/* The Second Encounter reads gap_iRefreshRate; the First reads
 * gfx_iRefreshRate (each Engine.dll declares only its own - measured
 * 2026-10-03, .124: TSE logged "Identifier 'gfx_iRefreshRate' is not
 * declared"). TSE's body carries both, with the same Win7-safe number. */
TEST(t_ssam_tse_writes_the_refresh_variable_its_engine_declares)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    char out[1024];
    modes_crt(&l);
    gr_decide(&pan, &l, 1280, 1024, 85, 32, 0, 0, &t);
    t.os_major = 5;
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam-tse"), &t, out, sizeof(out)), 0);
    /* 75, not the desktop's 85: the target 1280x960 is listed at 60/75 only
     * (gr_se1_rate, 2026-12-28) */
    CHECK(strstr(out, "gap_iRefreshRate=75;") != NULL, "TSE gets the variable it declares");
    CHECK(strstr(out, "gfx_iRefreshRate=75;") != NULL, "and the line the launcher also writes");
    t.os_major = 6;
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam-tse"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "gap_iRefreshRate=0;") != NULL, "Win7: no rate for TSE either");
    /* the First Encounter's body never names TSE's variable */
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "gap_iRefreshRate") == NULL, "TFE does not declare gap_iRefreshRate");
}

TEST(t_ssam_refresh_is_zero_on_nt6_and_the_desktop_rate_before)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    char out[1024];
    int maj;
    modes_crt(&l);
    gr_decide(&pan, &l, 1280, 1024, 85, 32, 0, 0, &t);
    CHECK_EQ_I(t.fr_hz, 85);

    /* the function itself, across every Windows the fleet runs */
    CHECK_EQ_I(gr_se1_hz(85, 0), 85);      /* unknown -> the old behaviour   */
    CHECK_EQ_I(gr_se1_hz(85, 4), 85);      /* Win9x                          */
    CHECK_EQ_I(gr_se1_hz(85, 5), 85);      /* 2000 / XP: KEEP the CRT's rate */
    CHECK_EQ_I(gr_se1_hz(60, 6), 0);       /* Vista / Win7 (.195 = 6.1)      */
    CHECK_EQ_I(gr_se1_hz(60, 10), 0);      /* RtlGetVersion on 10/11         */
    /* GetVersionEx's shim says 6.2 on 8.1/10/11 - same side of the line */
    CHECK_EQ_I(gr_se1_hz(60, 6) == gr_se1_hz(60, 10), 1);

    /* XP: the body carries a rate the driver lists AT THE TARGET. The
     * desktop is 1280x1024@85 and the target 1280x960 is listed at 60/75, so
     * it is 75 - the best real rate there (gr_se1_rate, 2026-12-28); before
     * that this fixture wrote 85, the 640x480 recovery-mode bug itself. */
    t.os_major = 5;
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "gfx_iRefreshRate=75;") != NULL,
          "XP keeps its best refresh at the run mode in Game_startup.ini");

    /* Windows 7: the FIXED body asks for no rate at all */
    t.os_major = 6;
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "gfx_iRefreshRate=0;") != NULL,
          "Win7 must get gfx_iRefreshRate=0 or Serious Sam cannot set a mode");
    CHECK(strstr(out, "gfx_iRefreshRate=75;") == NULL,
          "a rate on Win7 is the fatal 'Cannot set display mode!'");

    /* ...and the OLD body (gfx_iRefreshRate=%FRHZ%) is exactly the bug: it
     * hands Win7 the desktop rate. */
    CHECK_EQ_I(gr_expand("gfx_iRefreshRate=%FRHZ%;", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "gfx_iRefreshRate=85;") == 0,
          "the pre-fix token gives Win7 a rate - the defect this pins");

    /* the token is se1_rate before Vista, whatever that is */
    for (maj = 4; maj <= 5; maj++) {
        t.os_major = maj;
        t.se1_rate = 100;
        CHECK_EQ_I(gr_expand("%SE1HZ%", &t, out, sizeof(out)), 0);
        CHECK(strcmp(out, "100") == 0, "SE1HZ follows se1_rate before Vista");
    }
}

/* SERIOUS ENGINE 1: THE RATE MUST EXIST AT THE MODE THE GAME RUNS AT
 * (fix 2026-12-28; gameres.h gr_se1_rate, FLEETRES.EXE FR_SE1HZ). A
 * (resolution, rate) pair the driver does not list makes the engine's
 * ChangeDisplaySettings fail with DISP_CHANGE_BADMODE, and it silently runs
 * its 640x480 "recovery mode 0" - .124 (V5 6000), TSE asked for 1600x1200 at
 * the desktop's 100 Hz where the driver lists 70 at most. */
TEST(t_ssam_rate_is_listed_at_the_run_mode)
{
    static const int v56k[][3] = {
        {640,480,60},{640,480,120},{1024,768,60},{1024,768,85},{1024,768,100},
        {1280,960,60},{1280,960,75},{1280,960,85},
        {1280,1024,60},{1280,1024,85},{1600,1200,60},{1600,1200,70}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    char out[1024];
    size_t i;
    gr_modes_reset(&l);
    for (i = 0; i < sizeof(v56k)/sizeof(v56k[0]); i++)
        gr_modes_add(&l, v56k[i][0], v56k[i][1], v56k[i][2]);

    /* the measured case: 100 Hz is not a 1600x1200 rate. OLD answer = 100
     * (the desktop rate, unconditionally) - and it is not listed there. */
    CHECK_EQ_I(gr_has_rate(&l, 1600, 1200, 100), 0);
    CHECK_EQ_I(gr_se1_rate(&l, 1600, 1200, 100, 70), 70);
    CHECK_EQ_I(gr_se1_rate(&l, 1600, 1200, 100, 0), 0);   /* unknown -> no rate */
    CHECK_EQ_I(gr_se1_rate(&l, 1600, 1200, 100, 100), 0); /* hz_wh is checked too */
    /* where the desktop rate IS listed at the run mode, it is kept: every box
     * on which the old answer worked keeps its number */
    CHECK_EQ_I(gr_se1_rate(&l, 1024, 768, 100, 100), 100);
    CHECK_EQ_I(gr_se1_rate(&l, 1280, 960, 75, 85), 75);
    CHECK_EQ_I(gr_se1_rate(&l, 1600, 1200, 70, 70), 70);

    /* through gr_decide: .124's tube with the desktop persisted at
     * 1600x1200@70 runs TSE at 1600x1200@70 */
    gr_decide(&pan, &l, 1600, 1200, 70, 32, 0, 0, &t);
    t.os_major = 5;
    CHECK_EQ_I(t.w, 1600); CHECK_EQ_I(t.h, 1200);
    CHECK_EQ_I(t.se1_rate, 70);
    CHECK_EQ_I(gr_expand(gr_cfg_body("ssam-tse"), &t, out, sizeof(out)), 0);
    CHECK(strstr(out, "sam_iScreenSizeI=1600;") != NULL, "1600x1200 target");
    CHECK(strstr(out, "gap_iRefreshRate=70;") != NULL, "a rate 1600x1200 has");

    /* an LCD whose desktop is NOT native: 1024x768@75 on a 1080p panel that
     * lists 1920x1080 at 60 only. OLD answer 75 -> recovery mode at the
     * native target; FIXED 60. */
    {
        gr_panel_t lcd = panel_1080p();
        modes_lcd1080(&l);
        gr_modes_add(&l, 1024, 768, 75);
        gr_decide(&lcd, &l, 1024, 768, 75, 32, 0, 0, &t);
        t.os_major = 5;
        CHECK_EQ_I(t.w, 1920); CHECK_EQ_I(t.h, 1080);
        CHECK_EQ_I(t.fr_hz, 75);                         /* the old answer */
        CHECK_EQ_I(gr_has_rate(&l, 1920, 1080, 75), 0);
        CHECK_EQ_I(t.se1_rate, 60);
        CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
        CHECK(strstr(out, "gfx_iRefreshRate=60;") != NULL, "TFE: 60 at 1920x1080");
        t.os_major = 6;                                  /* Win7 still 0 */
        CHECK_EQ_I(gr_expand(gr_cfg_body("ssam"), &t, out, sizeof(out)), 0);
        CHECK(strstr(out, "gfx_iRefreshRate=0;") != NULL, "Win7 no rate");
    }

    /* no EDID, target larger than the desktop: nothing vouches -> 0 */
    {
        gr_panel_t none = panel_none();
        modes_crt(&l);
        gr_decide(&none, &l, 1024, 768, 100, 32, 0, 0, &t);
        CHECK_EQ_I(gr_se1_rate(&l, 1280, 960, 100, 0), 0);
    }
}

/*
 * THE RATE A TITLE IS TOLD TO ASK FOR, PER TARGET - gr_target_hz(), the one
 * function GAMERES and FLEETRES.EXE both call (FR_HZW / FR_HZ43 / FR_HZQ2 /
 * FR_HZQ3). Fixtures are the fleet's own lists, 2026-09-29.
 */
static void add_rows(gr_modes_t *l, const int (*t)[3], size_t n)
{
    size_t i;
    for (i = 0; i < n; i++)
        gr_modes_add(l, t[i][0], t[i][1], t[i][2]);
}

/* .124: V5 6000 on vcr-kmd, HP P1120 (EDID vmax 160, 40x30 cm), desktop
 * persisted 1280x1024@85; vcr-kmd lists several rates per 4:3 mode and only
 * 60 at the wide ones (GAMERES 2026-09-29 00:26). */
TEST(t_target_rate_on_a_crt_with_edid)
{
    static const int t124[][3] = {
        {640,480,60},{640,480,75},{640,480,85},{800,600,60},{800,600,85},
        {1024,768,60},{1024,768,75},{1024,768,85},
        {1152,864,75},{1152,864,60},{1152,864,85},
        {1280,960,60},{1280,960,85},{1280,960,75},
        {1280,1024,60},{1280,1024,75},{1280,1024,85},
        {1600,1200,60},{1600,1200,85},{1280,720,60},{1680,1050,60}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p;
    char out[256];
    memset(&p, 0, sizeof(p));
    p.ok = 1; p.native_w = 1600; p.native_h = 1200; p.native_hz = 85;
    p.vmax = 160; p.hcm = 40; p.vcm = 30;
    gr_modes_reset(&l);
    l.hz_cap = p.vmax;
    add_rows(&l, t124, sizeof(t124) / sizeof(t124[0]));
    gr_modes_add(&l, 1280, 1024, 85);                   /* the persisted mode */
    gr_decide(&p, &l, 1280, 1024, 85, 32, 0, 0, &t);

    CHECK_EQ_I(t.w, 1280); CHECK_EQ_I(t.h, 960);
    CHECK_EQ_I(t.hz, 85);                               /* FR_HZW  at 1280x960 */
    CHECK_EQ_I(t.hz43, 85);                             /* FR_HZ43 */
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 1152);             /* SoF2 / RTCW run here */
    CHECK_EQ_I(t.hzq3, 85);
    CHECK_EQ_I(t.hzq2, 85);
    CHECK_EQ_I(t.hz_src, GR_HZSRC_EDID);
    CHECK_EQ_I(gr_expand("%HZW% %HZ43% %HZQ2% %HZQ3% %HZSRC% %HZ%", &t, out,
                         sizeof(out)), 0);
    CHECK(strcmp(out, "85 85 85 85 edid 85") == 0, "per-target tokens expand");
    /* a wide mode on this tube is 60 Hz only - asking it for 85 there would
     * be the one-number-per-box mistake */
    CHECK_EQ_I(gr_target_hz(&p, &l, 1280, 720, 1280, 1024, 85, NULL), 60);
}

/* .123 / .145: a 1080p LCD on VGA (vmax 76). The native mode is 60 Hz only;
 * the 4:3 modes the id Tech 2 / GoldSrc titles fall back to take 75. */
TEST(t_target_rate_on_a_1080p_lcd)
{
    static const int t145[][3] = {
        {640,480,60},{640,480,75},{800,600,60},{800,600,75},{1024,768,60},
        {1024,768,75},{1152,864,75},{1280,960,60},{1280,960,75},
        {1280,1024,60},{1280,1024,75},{1920,1080,60}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p = panel_1080p();
    gr_modes_reset(&l);
    l.hz_cap = p.vmax;
    add_rows(&l, t145, sizeof(t145) / sizeof(t145[0]));
    gr_decide(&p, &l, 1920, 1080, 60, 32, 0, 0, &t);

    CHECK_EQ_I(t.hz, 60);                               /* 1920x1080 */
    CHECK_EQ_I(t.w43, 1280);
    CHECK_EQ_I(t.hz43, 75);                             /* 1280x960 */
    CHECK_EQ_I(gr_q3tab[t.q3mode].w, 1152);
    CHECK_EQ_I(t.hzq3, 75);
    CHECK_EQ_I(t.fr_hz, 60);                            /* what FR_HZ said: 60 */
}

/* A RAISE IS NEVER A RELABEL (agent 1.104.2, agent/shared/gameres.h
 * gr_raise_worth). DELL2-PC (.145, Windows 7 x64, AMD RX 560, HP 2511 over
 * HDMI): the driver lists 1920x1080 at 50, 59 and 60 and the desktop was
 * persisted at "59" - Windows' legacy name for 59.94 Hz. 1.104.1 raised it to
 * 60 because desk_hz (60) > fr_hz (59); the CDS_UPDATEREGISTRY write turned the
 * display record into 60/1 Hz at the same 148.352 MHz clock, and every normal
 * boot after it hung at a black screen before logon (2026-11-23..12-15).
 * BOTH halves are asserted: the old condition WAS true for this box (the bug
 * reproduces), and the new one refuses it - while a real raise still raises. */
TEST(t_raise_is_never_a_relabel)
{
    static const int dell2[][3] = {
        {640,480,60},{800,600,60},{1024,768,60},{1280,720,50},{1280,720,59},
        {1280,720,60},{1280,1024,60},{1920,1080,50},{1920,1080,59},
        {1920,1080,60}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p = panel_1080p();
    gr_modes_reset(&l);
    l.hz_cap = p.vmax;
    add_rows(&l, dell2, sizeof(dell2) / sizeof(dell2[0]));
    gr_decide(&p, &l, 1920, 1080, 59, 32, 0, 0, &t);

    CHECK_EQ_I(t.fr_hz, 59);                       /* persisted: 59.94 */
    CHECK_EQ_I(t.desk_hz, 60);                     /* best listed: 60.00 */
    CHECK(t.desk_hz > t.fr_hz,
          "the 1.104.1 condition (want > fr_hz) is true here - the bug reproduces");
    CHECK(!gr_raise_worth(t.fr_hz, t.desk_hz),
          "59 -> 60 is a 1000/1001 relabel and must not be raised");

    /* every 1000/1001 pair Windows names one less than its partner */
    CHECK(!gr_raise_worth(59, 60),   "59.94 -> 60");
    CHECK(!gr_raise_worth(119, 120), "119.88 -> 120");
    CHECK(!gr_raise_worth(143, 144), "143.86 -> 144");
    CHECK(!gr_raise_worth(29, 30),   "29.97 -> 30");
    CHECK(!gr_raise_worth(23, 24),   "23.976 -> 24");
    /* real raises are untouched */
    CHECK(gr_raise_worth(60, 75),  "60 -> 75 on a CRT is a real raise");
    CHECK(gr_raise_worth(85, 100), "85 -> 100");
    CHECK(gr_raise_worth(70, 72),  "70 -> 72: two whole hertz");
    CHECK(gr_raise_worth(59, 75),  "59.94 -> 75 is real");
    /* never downward, never from or to nothing */
    CHECK(!gr_raise_worth(60, 60), "equal");
    CHECK(!gr_raise_worth(75, 60), "downward");
    CHECK(!gr_raise_worth(0, 60),  "no current rate");
    CHECK(!gr_raise_worth(60, 0),  "no best rate");
}

/* NO EDID: only the persisted desktop - the mode the tube is SHOWING - vouches
 * for a rate, at resolutions no bigger than itself, where the driver lists
 * that exact rate. Never the driver's unclamped best. */
TEST(t_target_rate_without_edid_is_the_shown_rate_or_nothing)
{
    /* .133-shaped: a 4:3 tube persisted at 1280x1024@85, the card lists 100 */
    static const int t133[][3] = {
        {1024,768,60},{1024,768,85},{1024,768,100},
        {1152,864,60},{1152,864,75},{1152,864,85},
        {1280,960,60},{1280,960,75},{1280,960,85},{1280,960,100},
        {1280,1024,60},{1280,1024,75},{1280,1024,85},
        {800,600,60},{800,600,72}
    };
    gr_modes_t l; gr_target_t t; gr_panel_t p = panel_none();
    int src = -1;
    gr_modes_reset(&l);                                 /* no EDID: no cap */
    add_rows(&l, t133, sizeof(t133) / sizeof(t133[0]));
    gr_modes_add(&l, 1280, 1024, 85);
    gr_decide(&p, &l, 1280, 1024, 85, 32, 0, 0, &t);

    CHECK_EQ_I(t.w, 1280); CHECK_EQ_I(t.h, 960);
    CHECK_EQ_I(gr_best_hz(&l, 1280, 960), 100);         /* what the CARD can do */
    CHECK_EQ_I(t.hz, 85);                               /* what the TUBE was seen at */
    CHECK(t.hz != 100, "the unclamped driver best is never claimed without EDID");
    CHECK_EQ_I(t.hzq3, 85);                             /* 1152x864 lists 85 */
    CHECK_EQ_I(t.hz_src, GR_HZSRC_PERSISTED);
    /* 800x600 does not list 85: leave it alone, not 72, not 60 */
    CHECK_EQ_I(gr_target_hz(&p, &l, 800, 600, 1280, 1024, 85, &src), 0);
    CHECK_EQ_I(src, GR_HZSRC_NONE);
    /* nothing bigger than the persisted mode is vouched for */
    CHECK_EQ_I(gr_target_hz(&p, &l, 1600, 1200, 1280, 1024, 85, NULL), 0);
    /* an EDID that states no range is no ceiling either */
    p.ok = 1; p.native_w = 1280; p.native_h = 1024; p.vmax = 0;
    CHECK_EQ_I(gr_target_hz(&p, &l, 1280, 960, 1280, 1024, 85, &src), 85);
    CHECK_EQ_I(src, GR_HZSRC_PERSISTED);
}

/* .243: Windows 98 lists every mode at 0 Hz; the persisted 1024x768 carries
 * the display class's RefreshRate (75). The desktop's own mode keeps 75 - what
 * FR_HZ gave it - and every other mode is left to the driver. */
TEST(t_target_rate_on_win98_without_edid)
{
    gr_modes_t l; gr_target_t t; gr_panel_t p = panel_none();
    gr_modes_reset(&l);
    gr_modes_add(&l, 640, 480, 0);
    gr_modes_add(&l, 800, 600, 0);
    gr_modes_add(&l, 1024, 768, 0);                     /* live, rate unknown */
    gr_modes_add(&l, 1024, 768, 75);                    /* persisted */
    gr_decide(&p, &l, 1024, 768, 75, 8, 0, 0, &t);

    CHECK_EQ_I(t.w, 1024); CHECK_EQ_I(t.h, 768);
    CHECK_EQ_I(t.hz, 75);
    CHECK_EQ_I(t.fr_hz, 75);
    CHECK_EQ_I(gr_target_hz(&p, &l, 800, 600, 1024, 768, 75, NULL), 0);
    CHECK_EQ_I(gr_target_hz(&p, &l, 640, 480, 1024, 768, 75, NULL), 0);
}

/* The rate list must survive the insert-time EDID cap exactly like the best
 * rate does: a rate past the panel's maximum is not "listed". */
TEST(t_listed_rates_respect_the_cap)
{
    gr_modes_t l;
    gr_modes_reset(&l);
    l.hz_cap = 76;
    gr_modes_add(&l, 1280, 960, 60);
    gr_modes_add(&l, 1280, 960, 75);
    gr_modes_add(&l, 1280, 960, 85);                    /* over the cap */
    gr_modes_add(&l, 1280, 960, 1);                     /* sentinel */
    CHECK_EQ_I(gr_has_rate(&l, 1280, 960, 75), 1);
    CHECK_EQ_I(gr_has_rate(&l, 1280, 960, 85), 0);
    CHECK_EQ_I(gr_has_rate(&l, 1280, 960, 1), 0);
    CHECK_EQ_I(gr_best_hz(&l, 1280, 960), 75);
}

/* Review 2026-09-29: FR_HZ (FLEETRES.EXE) and %FRHZ% (this header) land in the
 * same r_displayRefresh line and were two formulas. FLEETRES took reg_hz in
 * 50..240, else the LIVE rate, else 60; this header 50..199, else 60. One
 * function now, which both call - asserted here with the values that split the
 * old pair (reg 0/1 with a live 75; reg 200). */
TEST(t_fr_hz_is_one_formula_for_both_writers)
{
    CHECK_EQ_I(gr_fr_hz(85), 85);
    CHECK_EQ_I(gr_fr_hz(60), 60);
    CHECK_EQ_I(gr_fr_hz(0), 60);     /* old FLEETRES: the live rate (e.g. 75) */
    CHECK_EQ_I(gr_fr_hz(1), 60);     /* the driver's "default" sentinel       */
    CHECK_EQ_I(gr_fr_hz(200), 60);   /* old FLEETRES: 200 passed straight on  */
    CHECK_EQ_I(gr_fr_hz(49), 60);
    {
        gr_modes_t l; gr_panel_t p; gr_target_t t;
        memset(&p, 0, sizeof p);
        gr_modes_reset(&l);
        gr_modes_add(&l, 1024, 768, 85);
        gr_decide(&p, &l, 1024, 768, 1, 32, 0, 0, &t);
        CHECK_EQ_I(t.fr_hz, 60);     /* %FRHZ% with a 1 Hz registry rate      */
        gr_decide(&p, &l, 1024, 768, 85, 32, 0, 0, &t);
        CHECK_EQ_I(t.fr_hz, 85);
    }
}

/* ------------------------------------------------------------------ */
/* GAMERES VERIFY - the checks APPLY and VERIFY share (2026-09-29)      */
/* ------------------------------------------------------------------ */

/* The writer's own transformation of a body: '\n' -> CRLF (gr_w_cfg). */
static void crlf(const char *in, char *out, size_t cap)
{
    size_t o = 0;
    for (; *in && o + 2 < cap; in++) {
        if (*in == '\n') { out[o++] = '\r'; out[o++] = '\n'; }
        else out[o++] = *in;
    }
    out[o] = 0;
}

/*
 * A SETLINE / KV target: after the write APPLY makes (the rule's expanded
 * line in place of the first line carrying its key) VERIFY must say ok; the
 * same key with another value is wrong and reports it; a file without the
 * key is wrong with nothing found (APPLY would append it). Every SETLINE and
 * KV rule in the table, expanded for a 1080p box - so a rule whose line the
 * check cannot recognise as its own fails here, not on a box.
 */
TEST(t_verify_line_agrees_with_the_writer)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    int i, n = 0;
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    for (i = 0; i < GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        char key[512], val[512], line[1024], file[4096], found[512];
        int present = -1, kv = r->op == GR_OP_KV;
        if (r->op != GR_OP_SETLINE && r->op != GR_OP_KV) continue;
        n++;
        CHECK_EQ_I(gr_expand(r->arg1, &t, key, sizeof key), 0);
        CHECK_EQ_I(gr_expand(r->arg2, &t, val, sizeof val), 0);
        if (kv) CHECK_EQ_I(gr_kv_line(key, val, line, sizeof line), 0);
        else    strcpy(line, val);

        /* what APPLY leaves: other lines kept, ours in place, CRLF */
        snprintf(file, sizeof file, "// header\r\nother 1\r\n%s\r\ntail 2\r\n", line);
        CHECK(gr_line_check(file, strlen(file), key, line, kv, found,
                            sizeof found, &present) == GR_ST_OK,
              "a file carrying the rule's own line must verify ok");
        CHECK_EQ_I(present, 1);
        CHECK(strcmp(found, line) == 0, "found must be the line on disk");

        /* the same key, a different value (the staged 1024x768 - or, for
         * a rule whose RIGHT answer here is 1024x768, the retail Dark
         * Engine's, the 640x480 every box started it at before) */
        snprintf(file, sizeof file, "other 1\r\n%s 1024 768\r\n", kv ? "" : key);
        /* whole-line equality, NOT strstr: Turok 2's "...1024^x^768 1" is a
         * PREFIX of its stand-in, and that row is the only one here that
         * proves gr_line_check compares the whole length (review 2026-12-08) */
        if (!kv && gr_has_line(file, line))
            snprintf(file, sizeof file, "other 1\r\n%s 640 480\r\n", key);
        if (kv) snprintf(file, sizeof file, "other 1\r\n%s=1024\r\n", key);
        CHECK(gr_line_check(file, strlen(file), key, line, kv, found,
                            sizeof found, &present) == GR_ST_WRONG,
              "a different value must verify wrong");
        CHECK_EQ_I(present, 1);
        CHECK(found[0] != 0, "wrong must say what it found");

        /* no such line: APPLY appends, so VERIFY says wrong, found empty */
        strcpy(file, "unrelated 1\r\n");
        CHECK(gr_line_check(file, strlen(file), key, line, kv, found,
                            sizeof found, &present) == GR_ST_WRONG,
              "a missing key must verify wrong");
        CHECK_EQ_I(present, 0);
        CHECK_EQ_I((int)strlen(found), 0);
    }
    CHECK(n > 10, "the SETLINE/KV rules were not reached");
}

/* Only the FIRST line carrying the key counts - the writer replaces only the
 * first, so a later correct duplicate must not make VERIFY say ok. And a KV
 * key must never match a comment or a line that is not key=value. */
TEST(t_verify_line_first_match_and_kv_shape)
{
    const char *f1 = "ResolutionX=1024\r\nResolutionX=1920\r\n";
    const char *f2 = "; ResolutionX=1920\r\n[ResolutionX]\r\n1920\r\n";
    const char *f3 = "  ResolutionX = 1920  \r\n";
    char found[64];
    int present;
    CHECK_EQ_I(gr_line_check(f1, strlen(f1), "ResolutionX", "ResolutionX=1920",
                             1, found, sizeof found, &present), GR_ST_WRONG);
    CHECK(strcmp(found, "ResolutionX=1024") == 0, "first match is reported");
    CHECK_EQ_I(gr_line_check(f2, strlen(f2), "ResolutionX", "ResolutionX=1920",
                             1, found, sizeof found, &present), GR_ST_WRONG);
    CHECK_EQ_I(present, 0);
    /* spaced key=value IS the key, and IS NOT the exact line: the writer
     * rewrites it to the canonical form, so VERIFY reports it as wrong */
    CHECK_EQ_I(gr_line_check(f3, strlen(f3), "resolutionx", "ResolutionX=1920",
                             1, found, sizeof found, &present), GR_ST_WRONG);
    CHECK_EQ_I(present, 1);
    CHECK(strcmp(found, "ResolutionX = 1920") == 0, "found is trimmed");
    /* a file whose last line has no newline */
    {
        const char *f4 = "a 1\nr_Width = \"1920\"";
        CHECK_EQ_I(gr_line_check(f4, strlen(f4), "r_Width",
                                 "r_Width = \"1920\"", 0, NULL, 0, NULL), GR_ST_OK);
    }
}

/*
 * A CFG target: the body APPLY writes (CRLF) verifies ok; the launcher's
 * version of the same file - its own banner, and extra lines - verifies ok
 * too (that tolerance is WHY it is not a byte compare); one setting at the
 * wrong value is wrong and names the missing line; no file is wrong.
 */
TEST(t_verify_cfg_agrees_with_the_writer)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_1080p();
    char body[1024], disk[2048], missing[256];
    const char *kinds[] = { NULL, "idtech3-custom-nofov", "idtech2", "ssam", "ssam-tse" };
    int k;
    modes_lcd1080(&l);
    gr_decide(&pan, &l, 1920, 1080, 60, 32, 0, 0, &t);

    for (k = 0; k < 5; k++) {
        CHECK_EQ_I(gr_expand(gr_cfg_body(kinds[k]), &t, body, sizeof body), 0);
        crlf(body, disk, sizeof disk);
        CHECK(gr_cfg_check(disk, body, missing, sizeof missing) == GR_ST_OK,
              "the body APPLY writes must verify ok");
        CHECK(gr_cfg_check(NULL, body, missing, sizeof missing) == GR_ST_WRONG,
              "no file must verify wrong (APPLY creates it)");
        CHECK(missing[0] != 0, "no file: the first needed line is named");
    }

    /* the launcher's copy of the id Tech 3 file: another banner, an extra
     * setting SoF2's single-player launcher adds - still ok */
    CHECK_EQ_I(gr_expand(gr_cfg_body(NULL), &t, body, sizeof body), 0);
    snprintf(disk, sizeof disk,
             "// written by the launcher at every start - do not edit\r\n"
             "seta r_mode \"-1\"\r\nseta r_customwidth \"1920\"\r\n"
             "seta r_customheight \"1080\"\r\nseta r_customaspect \"1\"\r\n"
             "seta r_customPixelAspect \"1\"\r\nseta r_fullscreen \"1\"\r\n"
             "seta cg_fov \"%d\"\r\nseta r_displayRefresh \"%d\"\r\n"
             "seta com_hunkmegs \"128\"\r\n", t.fov, t.fr_hz);
    CHECK(gr_cfg_check(disk, body, missing, sizeof missing) == GR_ST_OK,
          "the launcher's version of the file must verify ok");

    /* the staged 1024x768 */
    snprintf(disk, sizeof disk,
             "seta r_mode \"-1\"\r\nseta r_customwidth \"1024\"\r\n"
             "seta r_customheight \"768\"\r\nseta r_customaspect \"1\"\r\n"
             "seta r_customPixelAspect \"1\"\r\nseta r_fullscreen \"1\"\r\n"
             "seta cg_fov \"%d\"\r\nseta r_displayRefresh \"%d\"\r\n",
             t.fov, t.fr_hz);
    CHECK(gr_cfg_check(disk, body, missing, sizeof missing) == GR_ST_WRONG,
          "a cfg at 1024x768 must verify wrong on a 1080p box");
    CHECK(strcmp(missing, "seta r_customwidth \"1920\"") == 0,
          "wrong must name the first setting that is not there");

    /* id Tech 2: gl_mode 9 (patched 1920x1080) on the 1080p box */
    CHECK_EQ_I(gr_expand(gr_cfg_body("idtech2"), &t, body, sizeof body), 0);
    CHECK(gr_cfg_check("set gl_mode \"8\"\r\nset vid_fullscreen \"1\"\r\n", body,
                       missing, sizeof missing) == GR_ST_WRONG,
          "the stock gl_mode 8 is wrong where the patched 9 is the answer");
    CHECK(strcmp(missing, "set gl_mode \"9\"") == 0, "missing names gl_mode 9");
}

/* A registry target: type AND value, as gr_w_reg decides. */
TEST(t_verify_reg_compare)
{
    char found[64];
    CHECK_EQ_I(gr_reg_cmp("dword:1920", 1, 1, 0, 4, 1920, NULL, found, sizeof found), GR_ST_OK);
    CHECK(strcmp(found, "dword:1920") == 0, "found spells the value like the rule");
    CHECK_EQ_I(gr_reg_cmp("dword:1920", 1, 1, 0, 4, 1024, NULL, found, sizeof found), GR_ST_WRONG);
    CHECK(strcmp(found, "dword:1024") == 0, "found is the value on the box");
    /* the right number as a string is still wrong: the engine reads a DWORD */
    CHECK_EQ_I(gr_reg_cmp("dword:1920", 1, 0, 1, 1, 0, "1920", found, sizeof found), GR_ST_WRONG);
    CHECK_EQ_I(gr_reg_cmp("dword:1920", 0, 0, 0, 0, 0, NULL, found, sizeof found), GR_ST_WRONG);
    CHECK_EQ_I((int)strlen(found), 0);
    CHECK_EQ_I(gr_reg_cmp("sz:Default", 1, 0, 1, 1, 0, "Default", found, sizeof found), GR_ST_OK);
    CHECK_EQ_I(gr_reg_cmp("sz:Default", 1, 0, 1, 1, 0, "3dfxgl.dll", found, sizeof found), GR_ST_WRONG);
    CHECK(strcmp(found, "sz:3dfxgl.dll") == 0, "found for an sz");
    CHECK_EQ_I(gr_reg_cmp("hex:00", 1, 1, 0, 4, 0, NULL, NULL, 0), -1);   /* a rule bug */
}

/* TUROK 2's pick is the LAUNCHER's ladder, and exactly one mode is on.
 * Before 2026-09-29 the rows used %SEL43%, which on a 1080p box (4:3 target
 * 1280x960 - not on Turok's list) switched EVERY mode off while the launcher
 * switched 1024x768 on: config.ned was rewritten by each writer in turn. */
TEST(t_turok2_matches_the_launcher)
{
    gr_modes_t l; gr_target_t t;
    gr_panel_t lcd = panel_1080p(), crt = panel_crt43();
    int pass;

    CHECK_EQ_I(gr_turok2_sel(1280), 1024);
    CHECK_EQ_I(gr_turok2_sel(1024), 1024);
    CHECK_EQ_I(gr_turok2_sel(960), 800);
    CHECK_EQ_I(gr_turok2_sel(800), 800);
    CHECK_EQ_I(gr_turok2_sel(640), 640);

    for (pass = 0; pass < 2; pass++) {
        int i, on = 0, on_w = 0;
        if (pass == 0) {
            modes_lcd1080(&l);
            gr_decide(&lcd, &l, 1920, 1080, 60, 32, 0, 0, &t);
        } else {                        /* .171: capped at 800x600 */
            modes_crt(&l);
            gr_decide(&crt, &l, 1280, 1024, 85, 32, 800, 600, &t);
        }
        for (i = 0; i < GR_RULE_COUNT; i++) {
            char out[256];
            const char *sp;
            if (strcmp(gr_rules[i].title, "Turok2") != 0) continue;
            CHECK_EQ_I(gr_expand(gr_rules[i].arg2, &t, out, sizeof out), 0);
            sp = strrchr(out, ' ');
            if (sp && !strcmp(sp, " 1")) {
                on++;
                on_w = atoi(strrchr(gr_rules[i].arg1, '\\') + 1);
            }
        }
        CHECK_EQ_I(on, 1);
        CHECK_EQ_I(on_w, pass == 0 ? 1024 : 800);
        /* the old token, for the record: no mode on a 1080p box */
        if (pass == 0) {
            char out[16];
            gr_expand("%SEL43:1024x768%", &t, out, sizeof out);
            CHECK(strcmp(out, "0") == 0, "SEL43 is why this was broken");
        }
    }
}

/*
 * WHAT A TITLE IS SUPPOSED TO GET, and when that is the ENGINE's limit.
 * Read off the rules (so it cannot disagree with APPLY) and resolved per box.
 */
TEST(t_verify_title_kinds_and_engine_caps)
{
    gr_modes_t l; gr_target_t t; gr_res_t r;
    gr_panel_t lcd = panel_1080p(), crt = panel_crt43();

    CHECK_EQ_I(gr_rules_kind("Quake2Complete"), GR_TK_Q2WIDE);
    CHECK_EQ_I(gr_rules_kind("SiNGold"), GR_TK_Q2WIDE);
    CHECK_EQ_I(gr_rules_kind("SoldierOfFortune2"), GR_TK_WIDE);  /* r_mode -1 */
    CHECK_EQ_I(gr_rules_kind("ReturnToCastleWolfenstein"), GR_TK_WIDE);
    CHECK_EQ_I(gr_rules_kind("CounterStrike16"), GR_TK_WIDE);
    CHECK_EQ_I(gr_rules_kind("Turok2"), GR_TK_TUROK);
    CHECK_EQ_I(gr_rules_kind("SystemShock2"), GR_TK_DARK);
    CHECK_EQ_I(gr_rules_kind("ThiefGold"), GR_TK_DARK);
    CHECK_EQ_I(gr_rules_kind("Thief2"), GR_TK_WIDE);     /* NewDark: any mode */
    CHECK_EQ_I(gr_rules_kind("Descent1"), GR_TK_WIDE);   /* Rebirth beats DOSBox */
    CHECK_EQ_I(gr_rules_kind("Carmageddon1"), GR_TK_DOS);
    CHECK_EQ_I(gr_rules_kind("quake1"), GR_TK_NONE);     /* launcher-only title */

    /* the 1080p LCD */
    modes_lcd1080(&l);
    gr_decide(&lcd, &l, 1920, 1080, 60, 32, 0, 0, &t);
    r = gr_kind_res(GR_TK_Q2WIDE, &t);
    CHECK(r.w == 1920 && r.h == 1080, "patched id Tech 2 reaches 1920x1080: not capped");
    r = gr_kind_res(GR_TK_WIDE, &t);
    CHECK(r.w == 1920 && r.h == 1080, "SoF2/RTCW via r_mode -1: 1920x1080");
    r = gr_kind_res(GR_TK_TUROK, &t);
    CHECK(r.w == 1024 && r.h == 768, "Turok 2 is capped at 1024x768");
    r = gr_kind_res(GR_TK_DARK, &t);
    CHECK(r.w == 1024 && r.h == 768, "the retail Dark Engine is capped at 1024x768");
    CHECK(gr_kind_cap_reason(GR_TK_DARK)[0] != 0, "the Dark cap has a reason");
    /* VERIFY copies a reason into why[200] (gameres.c gr_verify_title), and a
     * launcher cap can prefix it: 1.101.3's Dark reason was 210 bytes and
     * reached the boxes cut off mid-parenthesis. Every reason keeps room. */
    {
        int k;
        for (k = GR_TK_NONE; k <= GR_TK_DARK; k++)
            CHECK(strlen(gr_kind_cap_reason(k)) <= 140, gr_kind_name(k));
    }
    CHECK(strcmp(gr_kind_name(GR_TK_DARK), "dark_list") == 0, "dark_list");
    r = gr_kind_res(GR_TK_43, &t);
    CHECK(r.w == 1280 && r.h == 960, "a 4:3-only engine: 1280x960");
    r = gr_kind_res(GR_TK_Q3MODE, &t);
    CHECK(r.w == 1152 && r.h == 864, "q3mode index 7 resolves to 1152x864");
    r = gr_kind_res(GR_TK_DOS, &t);
    CHECK(r.w == 0 && r.h == 0, "DOSBox has no WxH of its own");
    CHECK(gr_kind_cap_reason(GR_TK_TUROK)[0] != 0, "a cap has a reason");

    /* a 4:3 tube at 1280x960: id Tech 2 lands on 1280x960, which IS the
     * box's target - so that title is not engine-capped there */
    modes_crt(&l);
    gr_decide(&crt, &l, 1280, 1024, 85, 32, 0, 0, &t);
    r = gr_kind_res(GR_TK_Q2WIDE, &t);
    CHECK(r.w == t.w && r.h == t.h, "id Tech 2 on a 4:3 tube: the box's own target");

    /* the incapable register */
    CHECK(gr_incapable_for("starcraft") != NULL, "StarCraft is a measured engine limit");
    CHECK(gr_incapable_for("JediKnightMotS") != NULL, "the Sith engine too");
    CHECK(gr_incapable_for("Quake2Complete") == NULL, "Quake II is not incapable any more");
    CHECK(gr_incapable_for("SoldierOfFortune2") == NULL, "nor is SoF2 (r_mode -1)");
    CHECK(gr_incapable_for("SystemShock2") == NULL, "SS2 takes game_screen_size up to 1024x768");
    CHECK(gr_incapable_for("ThiefGold") == NULL, "so does Thief Gold");
}

/* THE RETAIL DARK ENGINE (System Shock 2, Thief Gold) honours cam.cfg's
 * game_screen_size up to 1024x768 - measured on .124 2026-12-08 (both Video
 * menus list 400x300..1024x768, a 1024x768 cam.cfg runs at 1024x768, 1280x960
 * falls back to 640x480). Until then both were registered "640x480, no
 * resolution cvar", nothing wrote a size, and every box started them at
 * 640x480: the OLD answer, asserted below as what this replaces. */
TEST(t_dark_engine_gets_its_largest_mode)
{
    gr_modes_t l; gr_target_t t;
    gr_panel_t lcd = panel_1080p(), crt = panel_crt43();
    int pass, i;

    CHECK_EQ_I(gr_dark_sel(1440), 1024);
    CHECK_EQ_I(gr_dark_sel(1280), 1024);
    CHECK_EQ_I(gr_dark_sel(1024), 1024);
    CHECK_EQ_I(gr_dark_sel(1023), 800);
    CHECK_EQ_I(gr_dark_sel(800), 800);
    CHECK_EQ_I(gr_dark_sel(799), 640);
    CHECK_EQ_I(gr_dark_sel(640), 640);

    for (pass = 0; pass < 2; pass++) {
        int seen = 0;
        if (pass == 0) {                /* the 1080p LCDs: 4:3 target 1280x960 */
            modes_lcd1080(&l);
            gr_decide(&lcd, &l, 1920, 1080, 60, 32, 0, 0, &t);
        } else {                        /* a box capped at 800x600 */
            modes_crt(&l);
            gr_decide(&crt, &l, 1280, 1024, 85, 32, 800, 600, &t);
        }
        for (i = 0; i < GR_RULE_COUNT; i++) {
            char out[64];
            const gr_rule_t *r = &gr_rules[i];
            if (strcmp(r->title, "SystemShock2") && strcmp(r->title, "ThiefGold")) continue;
            seen++;
            CHECK_EQ_I(r->op, GR_OP_SETLINE);
            CHECK(strcmp(r->file, "cam.cfg") == 0, "cam.cfg");
            CHECK(strcmp(r->arg1, "game_screen_size") == 0, "the key");
            CHECK_EQ_I(gr_expand(r->arg2, &t, out, sizeof out), 0);
            /* byte for byte what the games write back on exit (run25 cam.cfg.after) */
            CHECK(strcmp(out, pass == 0 ? "game_screen_size 1024 768"
                                        : "game_screen_size 800 600") == 0, out);
            CHECK(strcmp(out, "game_screen_size 640 480") != 0, "the old 640x480 start");
        }
        CHECK_EQ_I(seen, 2);
    }
}

/* A launcher counts when it CALLS FLEETRES.BAT on a live line; the FR_*
 * variable it passes says what mode it asks for; -cap is its ceiling. */
TEST(t_verify_launcher_scan)
{
    gr_lscan_t sc;
    int cw, ch;
    const char *hl =
        "@echo off\r\nrem call FLEETRES.BAT is how this works\r\n"
        "call \"%~dp0FLEETRES.BAT\"\r\n"
        "start \"\" hl.exe -nosierra -full -gl -w %FR_W43% -h %FR_H43% -toconsole\r\n";
    const char *q1 =
        "call \"%~dp0FLEETRES.BAT\" -cap 1280 960\r\n"
        "start \"\" GLQUAKE.EXE -width %FR_W43% -height %FR_H43% -bpp 32\r\n";
    const char *remonly =
        "REM call \"%~dp0FLEETRES.BAT\"\r\n:: call FLEETRES.BAT\r\n"
        "\"%~dp0FLEETRES.EXE\" -ini a.ini sdl fullresolution desktop\r\n"
        "start game.exe -w %FR_W%\r\n";
    const char *q2 =
        "call \"%~dp0fleetres.bat\"\r\n"
        ">>\"%~dp0baseq2\\fleetres.cfg\" echo set gl_mode \"%FR_Q2WIDE%\"\r\n";

    gr_launcher_scan(hl, &sc);
    CHECK_EQ_I(sc.calls, 1);
    CHECK_EQ_I(sc.cap_w, 0);
    CHECK_EQ_I(gr_launcher_kind(sc.uses), GR_TK_43);

    gr_launcher_scan(q1, &sc);
    CHECK_EQ_I(sc.calls, 1);
    CHECK_EQ_I(sc.cap_w, 1280);
    CHECK_EQ_I(sc.cap_h, 960);

    gr_launcher_scan(remonly, &sc);
    CHECK_EQ_I(sc.calls, 0);            /* comments and FLEETRES.EXE don't count */

    gr_launcher_scan(q2, &sc);
    CHECK_EQ_I(sc.calls, 1);            /* case-insensitive, as cmd.exe is */
    CHECK_EQ_I(gr_launcher_kind(sc.uses), GR_TK_Q2WIDE);

    /* the per-box ResCap wins when it is the smaller (fleetres.c) */
    gr_launch_cap(1280, 960, 800, 600, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "ResCap 800x600 beats a 1280x960 launcher cap");
    gr_launch_cap(1280, 960, 0, 0, &cw, &ch);
    CHECK(cw == 1280 && ch == 960, "no ResCap: the launcher's cap");
    gr_launch_cap(0, 0, 800, 600, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "no launcher cap: ResCap");
}

/*
 * The per-box PER-TITLE ceiling (HKLM\Software\RetroAgent\ResCap\<Title>),
 * 1.105.0: DOOM 3 on .171 had to come down to 800x600 without dragging every
 * other title on that box down with it, and without taking 2560x1440 away from
 * .252 by capping the staged tree. Smallest of the three wins.
 */
TEST(t_title_cap)
{
    int cw, ch;

    /* the title's own ceiling is the smallest -> it wins */
    gr_title_cap(0, 0, 0, 0, 800, 600, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "title cap alone");
    gr_title_cap(1280, 960, 0, 0, 800, 600, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "title cap beats a bigger launcher cap");
    gr_title_cap(0, 0, 1024, 768, 800, 600, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "title cap beats a bigger box ResCap");

    /* ...and loses when it is the LARGER: a ceiling protects hardware, so the
     * most pessimistic one is the one that knows something. */
    gr_title_cap(640, 480, 0, 0, 800, 600, &cw, &ch);
    CHECK(cw == 640 && ch == 480, "a smaller launcher cap still wins");
    gr_title_cap(0, 0, 640, 480, 800, 600, &cw, &ch);
    CHECK(cw == 640 && ch == 480, "a smaller box ResCap still wins");

    /* no title cap at all is the behaviour that shipped for a year */
    gr_title_cap(1280, 960, 800, 600, 0, 0, &cw, &ch);
    CHECK(cw == 800 && ch == 600, "no title cap: gr_launch_cap unchanged");
    gr_title_cap(0, 0, 0, 0, 0, 0, &cw, &ch);
    CHECK(cw == 0 && ch == 0, "no ceiling anywhere");

    /* A HALF-WRITTEN PAIR IS IGNORED, NOT GUESSED AT. Inventing the missing
     * side gives a stretched picture and says nothing about why. */
    gr_title_cap(0, 0, 0, 0, 800, 0, &cw, &ch);
    CHECK(cw == 0 && ch == 0, "W with no H is not a ceiling");
    gr_title_cap(0, 0, 0, 0, 0, 600, &cw, &ch);
    CHECK(cw == 0 && ch == 0, "H with no W is not a ceiling");
    gr_title_cap(0, 0, 0, 0, -800, -600, &cw, &ch);
    CHECK(cw == 0 && ch == 0, "a negative pair is not a ceiling");
}

/*
 * id TECH 4's mode index - the fix for "DOOM 3 reports an incorrect resolution
 * in game" (.171, 2026-12-15). The menu's resolution widget is a choice bound
 * to r_mode over the stock table, so r_mode -1 - this engine's working custom
 * mode - makes it display a table entry the game is not rendering at.
 */
TEST(t_d3_mode)
{
    /* EXACT matches only: these are the indices DOOM 3's own menu lists */
    CHECK_EQ_I(gr_d3_mode_for(800, 600),   4);
    CHECK_EQ_I(gr_d3_mode_for(640, 480),   3);
    CHECK_EQ_I(gr_d3_mode_for(1024, 768),  5);
    CHECK_EQ_I(gr_d3_mode_for(1152, 864),  6);
    CHECK_EQ_I(gr_d3_mode_for(1280, 1024), 7);
    CHECK_EQ_I(gr_d3_mode_for(1600, 1200), 8);
    CHECK_EQ_I(gr_d3_mode_for(320, 240),   0);

    /* NOT in id Tech 4's table, so -1 (custom) - and it must NOT be rounded to
     * a neighbour: an index that is not the target would change the resolution
     * to make the menu pretty, which is the wrong trade. 1280x960 is the 4:3
     * target on most of this fleet's tubes and 1920x1080 on the LCD boxes, so
     * these two are the common case, not a corner. */
    CHECK_EQ_I(gr_d3_mode_for(1280, 960),  -1);
    CHECK_EQ_I(gr_d3_mode_for(1920, 1080), -1);
    CHECK_EQ_I(gr_d3_mode_for(2560, 1440), -1);
    CHECK_EQ_I(gr_d3_mode_for(960, 720),   -1);   /* id Tech 2 has it; 4 does not */
    CHECK_EQ_I(gr_d3_mode_for(0, 0),       -1);

    /* the two tables that already existed disagree with this one at the same
     * index, which is exactly why it is a third table and not a reuse */
    CHECK(gr_q2tab[5].w == 960 && gr_d3tab[5].w == 1024,
          "id Tech 2 index 5 is 960x720, id Tech 4's is 1024x768");
    CHECK(gr_q3tab[7].w == 1152 && gr_d3tab[7].w == 1280,
          "id Tech 3 index 7 is 1152x864, id Tech 4's is 1280x1024");
}

/* launch.txt read the way the shortcut maker reads it. */
TEST(t_verify_launch_txt)
{
    const char *txt =
        "Play Quake.bat\tQuake\tGLQUAKE.EXE\r\n"
        "  # a comment\r\n\r\n"
        "VOODOO\\GLQUAKE.EXE\tQuake - Voodoo\r\n"
        "Play Quake - DOS.bat\tQuake - DOS\r\n";
    const char *p = txt;
    char one[128];
    int n = 0, bats = 0;
    while (gr_launch_txt_next(&p, one, sizeof one)) {
        n++;
        if (gr_is_bat(one)) bats++;
        if (n == 1) CHECK(strcmp(one, "Play Quake.bat") == 0, "first field only");
    }
    CHECK_EQ_I(n, 3);
    CHECK_EQ_I(bats, 2);
    CHECK_EQ_I(gr_is_bat("FLEETRES.BAT"), 1);
}

/* UE1 GlideDrv REFRESH (fix 2026-12-05; agent/shared/gameres.h gr_glide_hz,
 * the %GLIDEHZ% token and the UnrealTournament436 / UnrealGold GlideDrv rows).
 * The staged trees pinned [GlideDrv.GlideRenderDevice] RefreshRate=60Hz on
 * every box; with vsync on that is a 60 fps ceiling. Measured on .124 (V5
 * 6000, UTbench 1024x768x16): 60Hz 55.36 avg / 60.71 max, 100Hz 62.71 / 89.69.
 * GlideDrv.dll's own table: 60 70 72 75 80 85 90 100 120 (strings, both
 * trees). */
TEST(t_ue1_glidedrv_rate_matches_the_launchers)
{
    gr_modes_t l; gr_target_t t; gr_panel_t pan = panel_crt43();
    char out[64];
    size_t i;
    int rows436 = 0, rows_gold = 0, rows_dx = 0, rows469 = 0;

    /* onto GlideDrv's table: the largest rate not above FR_HZ - the steps of
     * the launchers' UE1HZ ladder (stage-fleetres.py UE1_GLIDE_HZ) */
    CHECK_EQ_I(gr_glide_hz(100), 100);
    CHECK_EQ_I(gr_glide_hz(85), 85);
    CHECK_EQ_I(gr_glide_hz(99), 90);
    CHECK_EQ_I(gr_glide_hz(75), 75);
    CHECK_EQ_I(gr_glide_hz(74), 72);
    CHECK_EQ_I(gr_glide_hz(71), 70);
    CHECK_EQ_I(gr_glide_hz(160), 120);      /* never a rate GlideDrv lacks */
    CHECK_EQ_I(gr_glide_hz(60), 60);
    CHECK_EQ_I(gr_glide_hz(0), 60);         /* the staged value */
    CHECK_EQ_I(gr_glide_hz(59), 60);

    /* .124: a CRT with an EDID, desktop persisted at 1024x768@100 - FR_HZ 100,
     * so the token is "100Hz"; the staged trees carry "60Hz" */
    modes_crt(&l);
    gr_decide(&pan, &l, 1024, 768, 100, 32, 0, 0, &t);
    CHECK_EQ_I(t.fr_hz, 100);
    CHECK_EQ_I(gr_expand("%GLIDEHZ%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "100Hz") == 0, ".124's FR_HZ");
    CHECK(strcmp(out, "60Hz") != 0, "not the staged 60Hz");

    /* THE TWO WRITERS MUST AGREE. The desktop persisted at 1024x768@85 while the
     * tube's best at that mode is 100: the launchers write FR_HZ (85), so this
     * must too. The per-target best (t.hz, 100) - the first version of this
     * token - would rewrite the launchers' value on every agent start, and
     * they would rewrite it back at every launch. */
    modes_crt(&l);
    gr_decide(&pan, &l, 1024, 768, 85, 32, 0, 0, &t);
    CHECK_EQ_I(t.hz, 100);
    CHECK_EQ_I(t.fr_hz, 85);
    CHECK_EQ_I(gr_expand("%GLIDEHZ%", &t, out, sizeof(out)), 0);
    CHECK(strcmp(out, "85Hz") == 0, "FR_HZ, what the launchers write");

    /* a tube with no EDID: the launchers still write FR_HZ, the persisted rate */
    {
        gr_panel_t none = panel_none();
        modes_crt(&l);
        gr_decide(&none, &l, 1280, 1024, 72, 32, 0, 0, &t);
        CHECK_EQ_I(t.fr_hz, 72);
        CHECK_EQ_I(gr_expand("%GLIDEHZ%", &t, out, sizeof(out)), 0);
        CHECK(strcmp(out, "72Hz") == 0, "the persisted rate, as FR_HZ");
    }

    /* the rows: every ini a launcher writes this key into (UT 436, Unreal Gold,
     * Deus Ex) plus UT 436's Voodoo.ini, which no launcher writes; never 469e
     * (SSE2 - no box with Glide silicon can run it) */
    for (i = 0; i < (size_t)GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        if (r->op != GR_OP_INI || !r->arg1 || strcmp(r->arg1, "GlideDrv.GlideRenderDevice"))
            continue;
        CHECK(strcmp(r->arg2, "RefreshRate") == 0, "GlideDrv rows set RefreshRate");
        CHECK(strcmp(r->arg3, "%GLIDEHZ%") == 0, "GlideDrv rows use %GLIDEHZ%");
        if (!strcmp(r->title, "UnrealTournament436")) rows436++;
        if (!strcmp(r->title, "UnrealGold")) rows_gold++;
        if (!strcmp(r->title, "DeusEx")) rows_dx++;
        if (!strcmp(r->title, "UnrealTournament")) rows469++;
    }
    CHECK_EQ_I(rows436, 2);     /* UnrealTournament.ini + Voodoo.ini */
    CHECK_EQ_I(rows_gold, 1);
    CHECK_EQ_I(rows_dx, 1);
    CHECK_EQ_I(rows469, 0);
}

MUNIT_MAIN("gameres (per-box monitor detection and per-title resolution)",
    RUN(t_lcd_gets_native);
    RUN(t_q2_q3_tables_differ);
    RUN(t_crt_never_5_4);
    RUN(t_no_edid_assumes_4_3);
    RUN(t_only_offered_modes);
    RUN(t_empty_list_is_not_a_refusal);
    RUN(t_per_box_cap);
    RUN(t_expand);
    RUN(t_rules_wellformed);
    RUN(t_goldsrc_reaches_the_panel);
    RUN(t_idtech3_split);
    RUN(t_q2wide_per_box);
    RUN(t_variant_follows_q2wide);
    RUN(t_kv_line_is_composed);
    RUN(t_refresh_is_per_resolution);
    RUN(t_refresh_is_clamped_to_the_edid);
    RUN(t_shared_files_use_the_launchers_number);
    RUN(t_target_rate_on_a_crt_with_edid);
    RUN(t_target_rate_on_a_1080p_lcd);
    RUN(t_raise_is_never_a_relabel);
    RUN(t_target_rate_without_edid_is_the_shown_rate_or_nothing);
    RUN(t_target_rate_on_win98_without_edid);
    RUN(t_listed_rates_respect_the_cap);
    RUN(t_fr_hz_is_one_formula_for_both_writers);
    RUN(t_verify_line_agrees_with_the_writer);
    RUN(t_verify_line_first_match_and_kv_shape);
    RUN(t_verify_cfg_agrees_with_the_writer);
    RUN(t_verify_reg_compare);
    RUN(t_turok2_matches_the_launcher);
    RUN(t_dark_engine_gets_its_largest_mode);
    RUN(t_verify_title_kinds_and_engine_caps);
    RUN(t_verify_launcher_scan);
    RUN(t_verify_launch_txt);
    RUN(t_title_cap);
    RUN(t_d3_mode);
    RUN(t_ssam_refresh_is_zero_on_nt6_and_the_desktop_rate_before);
    RUN(t_ssam_rate_is_listed_at_the_run_mode);
    RUN(t_ssam_tse_writes_the_refresh_variable_its_engine_declares);
    RUN(t_ue1_glidedrv_rate_matches_the_launchers);
)
