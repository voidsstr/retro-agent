/* test_3dfxctl_logic.c
 *
 * The 3dfx Control Panel's decisions, TRUE SOURCE: this file includes
 * scripts/3dfx/3dfxctl/ctl_logic.h - the settings table and every function the
 * panel (3dfxctl.c) calls to decide what to offer and what to write. Clean-room
 * lane (vcr-kmd + our h5 Glide + our MesaFX ICD), 2026-09-28.
 *
 * What is pinned, each with the value the panel must NOT produce as well:
 *  1. ANTI-ALIASING NEVER ARMS ITSELF. No preset selects an AA configuration,
 *     none touches the kernel AA switch; an AA mode is not even listed until
 *     the person allowed experimental modes; an AA write without the
 *     confirmation is refused before anything is written; choosing a non-AA
 *     mode disarms Diag\SliAA (a present switch is deleted, never left armed
 *     behind SLI).
 *  2. On the V5 6000 (4 chips) cfg 1 is never offered (our guarded Glide
 *     refuses it; an unguarded one froze .124), nor 3/4 (the ICD would render
 *     without AA while Glide forces it) - AA is 6/7/8 there, the values Glide
 *     and the ICD agree on. 0 and 5 are the validated modes.
 *  3. The kernel switches the panel may write are exactly the four read
 *     without a reboot; every diagnostic / boot-time switch is refused.
 *  4. Refresh rates: only rates the driver enumerates, 0/1 Hz (the driver's
 *     "default" sentinels) never; a mode not in the list is not "listed".
 *  5. The Glide registry key is chosen exactly as minihwc.c getRegPath does.
 *  6. Float values: the stack default is written as ABSENT (deleted), not as
 *     a number; values are clamped, never wrapped.
 *  7. THE GRAPHICS CLOCK (2026-09-29, the Clock tab, vcr-kmd VCR_ESC_CLOCK):
 *     an overclock asks to be kept, stock and below never do; the panel's
 *     range is 133-200 MHz; and a saved clock is re-applied at logon ONLY
 *     when Windows' ShutdownTime stamp moved since it was set - a crash, a
 *     missing stamp or an out-of-range value never re-applies it.
 *  8. TEXTURE COMPRESSION (2026-12-15, panel 2.2.0; the user: "default to
 *     compressed, but allow me to change it"): one OpenGL-tab choice,
 *     RETROGL_TEXCOMPRESS in the user environment, read by our ICD alone -
 *     absent = the game decides (Quake III 1.32c 1024x768x32 on ICD 0.1.89:
 *     116.7 fps compressed), "0" = full-quality textures (109.7), and since
 *     2.3.0 a GATED "force" (offered only where an ICD declares
 *     RETROGL_CAP:RETROGL_TEXCOMPRESS=force). Its help states each game's OWN
 *     default (Quake III, its desktop ioquake3 included, does not ask) and
 *     never one box's configs, and says Force affects a game that does not
 *     ask. Maximum quality turns it off, Driver defaults leaves it to the
 *     game, Maximum speed forces FXT1 where Force is offered (2.4.0). The
 *     table keeps each tab's groups together and new ids go last; every
 *     preset value is one its row offers, and "Driver defaults" deletes every
 *     stored value. A row only the ICD reads is judged against each installed
 *     ICD (the system one and every game-local copy): one that does not carry
 *     the name as a whole C string (0.1.86 on .124) ignores it, and the panel
 *     says so - a log line that merely mentions the name does not count, an
 *     unread ICD proves nothing, and Apply warns only for a value it WROTE (a
 *     deletion is the default an old ICD already has).
 *  9. PANEL 2.4.0 (2026-12-16): the 2.3.0 audit's findings - an image that
 *     declares no capability list is UNKNOWN, never "does not implement"
 *     (0.1.92 implements force and declares nothing); the images lacking a
 *     value are named (ctl_choice_lacking: the row note, /report, Apply);
 *     Maximum speed asks for Force and a preset never writes an unoffered
 *     value (ctl_preset_offered); the list holds 8192 bytes, a duplicate is
 *     collected once, an overflow keeps what fit; a marker right after binary
 *     data (the OSD Glide build's pointer table) is collected; the real
 *     16-bit colour and texture compression texts say what the rows do. And
 *     the new rows: ICD 0.1.94's cube maps face by face and transformed-vertex
 *     reuse; our h5 Glide's on-screen statistics and AA resolve filters, gated
 *     on RETRO3DFX_ markers in the GLIDE image (an ICD image's markers never
 *     offer a Glide value, nor the reverse).
 * 10. PANEL 2.4.2 (2026-12-16, the review of 2.4.1): an ICD the NAME check proved
 *     does not read a row (0.1.86 and RETROGL_TEXCOMPRESS / RETROGL_CUBEMAP)
 *     implements none of its values - a listed empty list, never "cannot be told"
 *     (ctl_image_caps), and the value note leaves it to the name note
 *     (ctl_image_named, ctl_images_drop_named); Maximum speed's status line says
 *     it forces FXT1 in every OpenGL game (ctl_preset_says).
 * 11. PANEL 2.4.3 (2026-12-16): the cube map help says what face mode did on .124
 *     under ICD 0.1.94 in place of 2.4.2's "not yet run on this board" -
 *     perf_1216/icd094: 4,512 cube draws on the card, none dropped, as fast as the
 *     default; perf_1216/facesky: glass reflections the default leaves out, one band
 *     that may be a cube-face seam, no sky in demo1 - and no more than that: never
 *     "all" the cube draws, no "no visible seams", and face mode not the default
 *     (checked in any case: a claim can open a sentence).
 * 12. EVERY ROW'S HELP FITS ITS TOOLTIP (the review of 2.4.3): a help is shown only
 *     as a tooltip, and Wine's comctl32 shows at most 1,023 characters of one.
 */
#include <ctype.h>
#include <stdio.h>
#include <string.h>
#include "munit.h"
#include "../../scripts/3dfx/3dfxctl/ctl_logic.h"

static int help_says(const char *help, const char *phrase);   /* section 11 */

/* the ICD's real capability table (fork retro3dfx-gl fxcaps.h rgl_caps[]): this
 * checkout's clone, else the main tree's, else the byte-identical pin
 * tests/native/fxcaps_pin.h (tests/python/test_icd_caps_source.py keeps it equal) */
#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcaps.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcaps.h"
#    define FXCAPS_FROM "this checkout's retro3dfx-gl clone"
#  elif __has_include("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcaps.h")
#    include "/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcaps.h"
#    define FXCAPS_FROM "the main tree's retro3dfx-gl clone"
#  endif
#endif
#ifndef FXCAPS_FROM
#  include "fxcaps_pin.h"
#  define FXCAPS_FROM "pinned copy: tests/native/fxcaps_pin.h"
#endif

static int in(const long *v, int n, long x)
{
    int i;
    for (i = 0; i < n; i++)
        if (v[i] == x)
            return 1;
    return 0;
}

TEST(t_no_preset_ever_selects_aa)
{
    int p, boards[] = { 0, 1, 2, 4 }, b;
    const ctl_preset_row *r;
    char buf[8];
    const char *v;
    for (p = 0; p < CTL_NPRESETS; p++)
        for (b = 0; b < 4; b++) {
            int got = ctl_preset_value(p, CTL_ID_AA, (unsigned)boards[b], &v, buf, sizeof buf);
            if (got == CTL_PRESET_SET && v)
                CHECK(!ctl_aa_is_aa(atol(v)), "a preset selected an anti-aliasing mode");
        }
    /* the presets name no kernel AA switch and no AA value anywhere */
    for (r = ctl_presets; r->id; r++)
        for (p = 0; p < CTL_NPRESETS; p++) {
            const char *x = r->v[p];
            if (x == CTL_KEEP || x == CTL_SLI || x == CTL_ABSENT)
                continue;
            if (r->id == CTL_ID_AA)
                CHECK(!ctl_aa_is_aa(atol(x)), "a preset's literal AA value turns AA on");
        }
    /* "all chips in SLI" is 5 on a V5 6000, 2 on a 5500, 0 on one chip */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_QUALITY, CTL_ID_AA, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v && strcmp(v, "5") == 0, "quality preset on 4 chips is not cfg 5");
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_AA, 2, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v && strcmp(v, "2") == 0, "speed preset on 2 chips is not cfg 2");
    /* unknown board: the preset leaves the chip mode alone rather than guess */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_AA, 0, &v, buf, sizeof buf),
               CTL_PRESET_KEEP);
    /* defaults delete the value (Glide's own default, 2 = SLI) */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, CTL_ID_AA, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v == CTL_ABSENT, "defaults preset does not delete the AA value");
    /* the desktop refresh is never touched by a preset */
    for (p = 0; p < CTL_NPRESETS; p++)
        CHECK_EQ_I(ctl_preset_value(p, CTL_ID_DESK_REFRESH, 4, &v, buf, sizeof buf),
                   CTL_PRESET_KEEP);
}

TEST(t_aa_modes_are_listed_only_when_allowed)
{
    long out[16];
    int n, i;
    ctl_aa_info a;
    n = ctl_aa_choices(4, 0, out, 16);
    CHECK_EQ_I(n, 2);
    CHECK(in(out, n, 5) && in(out, n, 0), "4 chips, AA not allowed: not exactly {5, 0}");
    for (i = 0; i < n; i++)
        CHECK(!ctl_aa_is_aa(out[i]), "an AA mode is listed without the permission");
    n = ctl_aa_choices(4, 1, out, 16);
    CHECK_EQ_I(n, 5);
    CHECK(in(out, n, 6) && in(out, n, 7) && in(out, n, 8), "4 chips: AA must be 6/7/8");
    CHECK(!in(out, n, 1), "cfg 1 offered on a 4-chip board (froze .124)");
    CHECK(!in(out, n, 3) && !in(out, n, 4), "cfg 3/4 offered on 4 chips (ICD/Glide disagree)");
    CHECK(!in(out, n, 2), "cfg 2 listed beside 5 on 4 chips (the same SLI twice)");
    for (i = 0; i < n; i++) {
        ctl_aa_describe(out[i], 4, &a);
        if (ctl_aa_is_aa(out[i]))
            CHECK_EQ_I(a.status, CTL_AA_EXPERIMENTAL);
    }
    ctl_aa_describe(0, 4, &a);
    CHECK_EQ_I(a.status, CTL_AA_VALIDATED);
    ctl_aa_describe(5, 4, &a);
    CHECK_EQ_I(a.status, CTL_AA_VALIDATED);
    ctl_aa_describe(1, 4, &a);
    CHECK_EQ_I(a.status, CTL_AA_NOT_OFFERED);
    ctl_aa_describe(6, 4, &a);
    CHECK(strstr(a.evidence, "ghost") != NULL, "cfg 6's evidence does not say ghost image");
    ctl_aa_describe(7, 4, &a);
    CHECK(strstr(a.evidence, "FROZE") != NULL, "cfg 7's evidence does not say it froze");
    /* 2026-12-24 (source only, the next panel build): 2x/4x/8x ran on .124 after the
     * kernel's AA fix of 2026-09-30 (vcr-kmd/evidence/glidelab/aa_vendor_0930,
     * aa_multigame_0930; perf_1215/aa_rounds) - each says so, still EXPERIMENTAL, and
     * 8x no longer says it never ran; the freeze before the fix is still named */
    for (i = 6; i <= 8; i++) {
        ctl_aa_describe(i, 4, &a);
        CHECK_EQ_I(a.status, CTL_AA_EXPERIMENTAL);
        CHECK(strstr(a.evidence, "fix of 2026-09-30") || strstr(a.evidence, "fix that day"),
              "an AA mode's evidence does not name the kernel's AA fix of 2026-09-30");
        CHECK(strstr(a.evidence, "never run") == NULL, "an AA mode still says it never ran");
    }
    ctl_aa_describe(8, 4, &a);
    CHECK(strstr(a.evidence, "froze") != NULL, "cfg 8's evidence does not say it froze before the fix");
    /* two chips: 3/4 are the AA values, 6/7/8 are not */
    n = ctl_aa_choices(2, 1, out, 16);
    CHECK(in(out, n, 3) && in(out, n, 4) && !in(out, n, 6) && !in(out, n, 7) && !in(out, n, 8),
          "2 chips: AA must be 3/4");
    /* one chip: only 1 */
    n = ctl_aa_choices(1, 1, out, 16);
    CHECK(n == 2 && in(out, n, 0) && in(out, n, 1), "1 chip: {0, 1}");
    /* board size unknown: nothing at all is offered */
    CHECK_EQ_I(ctl_aa_choices(0, 1, out, 16), 0);
    /* the AA set is Glide's own table (h5SliAaConfigEnv: aaSample > 0) */
    for (i = 0; i <= 9; i++)
        CHECK_EQ_I(ctl_aa_is_aa(i), i == 1 || i == 3 || i == 4 || i == 6 || i == 7 || i == 8);
}

TEST(t_aa_writes_need_the_confirmation_and_disarm_after)
{
    ctl_aa_plan p;
    /* AA without the confirmation: refused, NOTHING to write */
    ctl_aa_make_plan(4, 6, 0, 0, &p);
    CHECK(p.refused != NULL, "AA without confirmation was not refused");
    CHECK_EQ_I(p.write_cfg, 0);
    CHECK_EQ_I(p.sliaa, 0);
    /* with it: the configuration AND the kernel switch */
    ctl_aa_make_plan(4, 7, 1, 0, &p);
    CHECK(p.refused == NULL, "confirmed AA refused");
    CHECK(p.write_cfg && strcmp(p.cfg_value, "7") == 0, "cfg 7 not written as \"7\"");
    CHECK_EQ_I(p.sliaa, 1);
    /* back to SLI: the switch is deleted */
    ctl_aa_make_plan(4, 5, 0, 1, &p);
    CHECK(p.refused == NULL && strcmp(p.cfg_value, "5") == 0, "SLI not written");
    CHECK_EQ_I(p.sliaa, -1);
    /* ... and left alone when it was not there */
    ctl_aa_make_plan(4, 0, 0, 0, &p);
    CHECK_EQ_I(p.sliaa, 0);
    /* the driver default deletes the value, and disarms */
    ctl_aa_make_plan(4, -1, 0, 1, &p);
    CHECK(p.write_cfg && p.cfg_absent && p.sliaa == -1, "default does not delete + disarm");
    /* a value not offered for the board is refused even with the confirmation */
    ctl_aa_make_plan(4, 1, 1, 0, &p);
    CHECK(p.refused != NULL && !p.write_cfg, "cfg 1 on 4 chips accepted");
    ctl_aa_make_plan(4, 3, 1, 0, &p);
    CHECK(p.refused != NULL, "cfg 3 on 4 chips accepted");
    ctl_aa_make_plan(0, 5, 1, 0, &p);
    CHECK(p.refused != NULL, "a chip mode accepted on a board of unknown size");
}

TEST(t_only_the_live_kernel_switches_are_writable)
{
    static const char *const ok[] = { "SliAA", "Accel2DText", "Accel2DPattern", "Accel2DLine" };
    /* every Diag value vcr-kmd reads that is NOT for the panel (README "Diag
     * switches" and miniport VcrDiagGet): boot-time, diagnostic or dangerous */
    static const char *const never[] = {
        "AllowPoke", "SliPersistAll", "SliAAVendorRecipe", "SliAAReadback", "D3D32", "Reset3D",
        "FlipDeadline", "Disable", "Accel2D", "D3D", "TexPortFlush", "DebugPort", "DbgPrint",
        "LogLevel", "LogEntries", "EdidFilter", "Ddc", "MonTrustEnvelope", "MonReset", "MonId",
        "MonHminKhz", "MonHmaxKhz", "MonVminHz", "MonVmaxHz", "MonMaxPixclkKhz",
        "MaxBootAttempts", "BootAttempts", "BootCount", "HwCursor", "Sli", "Sli6kClock",
        "FixPciDecode", "PciLowThresh", "DesktopOffset", "MaxPixclkKhz", "TwoXAboveKhz",
        "NapalmVpcExtra", "LfbMemoryConfig", "OpenGLName", "OpenGLVersion", "PhaseLog",
        "LastPhase", "sliaa", "SLIAA", "", NULL };
    unsigned i;
    for (i = 0; i < 4; i++)
        CHECK(ctl_diag_name_ok(ok[i]), "a live switch is not writable");
    for (i = 0; never[i]; i++)
        CHECK(!ctl_diag_name_ok(never[i]), "a boot-time / diagnostic Diag name is writable");
    CHECK(!ctl_diag_name_ok(NULL), "NULL name accepted");
    /* and every Diag row of the table is one of the four */
    {
        const ctl_row *r;
        for (r = ctl_rows; r->name; r++)
            if (r->store == CTL_ST_DIAG)
                CHECK(ctl_diag_name_ok(r->name), "a Diag row names a switch the writer refuses");
    }
}

TEST(t_refresh_rates_come_only_from_the_driver)
{
    static const ctl_mode m[] = {
        { 1024, 768, 32, 85 }, { 1024, 768, 32, 60 }, { 1024, 768, 32, 75 },
        { 1024, 768, 32, 85 }, { 1024, 768, 32, 1 }, { 1024, 768, 32, 0 },
        { 1024, 768, 16, 100 }, { 1600, 1200, 32, 60 }, { 640, 480, 32, 120 },
        { 320, 240, 16, 160 }, { 1280, 1024, 8, 72 } };
    unsigned hz[16];
    ctl_rate_span sp[16];
    int n = ctl_desk_rates(m, 11, 1024, 768, 32, hz, 16), i;
    CHECK_EQ_I(n, 3);                           /* 85, 75, 60 - no dup, no 0/1 */
    CHECK(hz[0] == 85 && hz[1] == 75 && hz[2] == 60, "desk rates not highest first");
    CHECK(ctl_mode_listed(m, 11, 1024, 768, 32, 75), "a listed mode not found");
    CHECK(!ctl_mode_listed(m, 11, 1024, 768, 32, 100), "100 Hz is listed only at 16 bpp");
    CHECK(!ctl_mode_listed(m, 11, 1024, 768, 32, 1), "the 1 Hz sentinel counted as a mode");
    CHECK(!ctl_mode_listed(m, 11, 1024, 768, 32, 0), "the 0 Hz sentinel counted as a mode");
    n = ctl_glide_rates(m, 11, sp, 16);
    for (i = 0; i < n; i++) {
        CHECK(sp[i].hz > 1, "a sentinel offered as a Glide rate");
        CHECK(sp[i].hz != 160, "a 320x240 rate offered (below Glide's 512x384)");
        CHECK(sp[i].hz != 72, "an 8-bit mode's rate offered");
    }
    CHECK_EQ_I(n, 5);                           /* 120, 100, 85, 75, 60 */
    CHECK(sp[0].hz == 120 && sp[n - 1].hz == 60, "Glide rates not highest first");
    for (i = 0; i < n; i++)
        if (sp[i].hz == 60)
            CHECK(sp[i].minw == 1024 && sp[i].maxw == 1600, "60 Hz span wrong");
    CHECK_EQ_I(ctl_desk_rates(m, 11, 800, 600, 32, hz, 16), 0);
}

/* The 2D switches are read at a NEW display surface; XP's same-mode
 * ChangeDisplaySettingsEx(CDS_RESET) is only DrvAssertMode(FALSE/TRUE) on the
 * same PDEV (vcr-kmd recorder, QEMU test bed, 2026-09-28), so the panel passes
 * through another LISTED mode of the same resolution and back. */
TEST(t_the_pass_through_mode_is_listed_and_keeps_the_resolution)
{
    static const ctl_mode m[] = {
        { 1024, 768, 32, 85 }, { 1024, 768, 32, 75 }, { 1024, 768, 32, 60 },
        { 1024, 768, 32, 1 }, { 1024, 768, 16, 85 }, { 800, 600, 32, 85 },
        { 1280, 1024, 32, 60 }, { 640, 480, 32, 60 }, { 640, 480, 16, 72 },
        { 1600, 1200, 16, 60 }, { 1600, 1200, 8, 60 } };
    ctl_mode cur, out;
    int n = (int)(sizeof m / sizeof m[0]);
    /* nearest LOWER rate at the same resolution and depth */
    cur.w = 1024; cur.h = 768; cur.bpp = 32; cur.hz = 85;
    CHECK(ctl_bounce_mode(m, n, &cur, &out), "no pass-through for 1024x768x32@85");
    CHECK(out.w == 1024 && out.h == 768 && out.bpp == 32 && out.hz == 75, "not 75 Hz");
    /* the lowest rate: the nearest HIGHER one - never the 1 Hz sentinel */
    cur.hz = 60;
    CHECK(ctl_bounce_mode(m, n, &cur, &out) && out.hz == 75 && out.bpp == 32,
          "60 Hz did not pass through 75 Hz");
    /* one rate only: the other depth at the same rate */
    cur.w = 640; cur.h = 480; cur.bpp = 32; cur.hz = 60;
    CHECK(ctl_bounce_mode(m, n, &cur, &out), "no pass-through for 640x480x32@60");
    CHECK(out.w == 640 && out.h == 480 && out.bpp == 16 && out.hz == 72,
          "640x480: not the 16-bit mode (72 Hz, the only one listed)");
    cur.w = 1600; cur.h = 1200; cur.bpp = 16; cur.hz = 60;   /* 8 bpp is not a way through */
    CHECK(!ctl_bounce_mode(m, n, &cur, &out), "1600x1200x16: passed through 8 bpp");
    /* nothing else at this resolution: no switch at all */
    cur.w = 1280; cur.h = 1024; cur.bpp = 32; cur.hz = 60;
    CHECK(!ctl_bounce_mode(m, n, &cur, &out), "1280x1024: invented a mode");
    cur.w = 800; cur.h = 600; cur.bpp = 32; cur.hz = 85;
    CHECK(!ctl_bounce_mode(m, n, &cur, &out), "800x600: invented a mode");
    /* whatever it picks is in the list */
    cur.w = 1024; cur.h = 768; cur.bpp = 32; cur.hz = 75;
    CHECK(ctl_bounce_mode(m, n, &cur, &out) &&
          ctl_mode_listed(m, n, out.w, out.h, out.bpp, out.hz), "picked an unlisted mode");
}

TEST(t_a_preset_leaves_an_equivalent_chip_mode_alone)
{
    /* four chips: absent (Glide's 2), 2 and 5 are all "every chip in SLI" */
    CHECK(ctl_aa_same_mode(0, 0, 1, 5, 4), "absent vs 5 on 4 chips");
    CHECK(ctl_aa_same_mode(1, 2, 1, 5, 4), "2 vs 5 on 4 chips");
    CHECK(!ctl_aa_same_mode(1, 0, 1, 5, 4), "single chip vs SLI on 4 chips");
    CHECK(!ctl_aa_same_mode(1, 6, 1, 5, 4), "AA vs SLI");
    CHECK(ctl_aa_same_mode(1, 7, 1, 7, 4), "a value is itself");
    CHECK(!ctl_aa_same_mode(1, 6, 1, 3, 4), "two AA values are not interchangeable");
    /* one chip: absent, 0, 2, 5 all mean the one chip */
    CHECK(ctl_aa_same_mode(0, 0, 1, 0, 1), "absent vs 0 on 1 chip");
    CHECK(ctl_aa_same_mode(1, 5, 1, 0, 1), "5 vs 0 on 1 chip");
    CHECK(!ctl_aa_same_mode(1, 1, 1, 0, 1), "AA vs none on 1 chip");
}

TEST(t_the_glide_key_follows_getregpath)
{
    CHECK(strcmp(ctl_glide_regpath(1),
                 "SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0\\glide") == 0,
          "3dfxvs\\Device0 present: wrong key");
    CHECK(strcmp(ctl_glide_regpath(0),
                 "SYSTEM\\CurrentControlSet\\Services\\banshee\\Device0\\glide") == 0,
          "3dfxvs\\Device0 absent: wrong key");
    CHECK(strcmp(CTL_KEY_DIAG, "SYSTEM\\CurrentControlSet\\Services\\vcrmp\\Diag") == 0,
          "wrong Diag key");
}

TEST(t_floats_default_to_absent_and_clamp)
{
    char b[16];
    float f = 0;
    CHECK(ctl_float_value(1.30f, 1.30f, b) == CTL_ABSENT, "the default was written as a number");
    CHECK(ctl_float_value(1.304f, 1.30f, b) == CTL_ABSENT, "within half a step is the default");
    CHECK(strcmp(ctl_float_value(1.00f, 1.30f, b), "1.00") == 0, "1.00 not written");
    CHECK(strcmp(ctl_float_value(2.5f, 1.0f, b), "2.50") == 0, "2.50 not written");
    CHECK(strcmp(ctl_float_value(12.0f, 1.0f, b), "9.99") == 0, "not clamped at 9.99");
    CHECK(strcmp(ctl_float_value(-3.0f, 1.0f, b), "0.00") == 0, "not clamped at 0");
    CHECK(ctl_parse_float("1.30", &f) && f > 1.29f && f < 1.31f, "1.30 not parsed");
    CHECK(ctl_parse_float("-0.5", &f) && f < -0.49f, "-0.5 not parsed");
    CHECK(!ctl_parse_float("1.3x", &f), "junk accepted");
    CHECK(!ctl_parse_float("", &f), "empty accepted");
    CHECK(!ctl_parse_float(".", &f), "a bare dot accepted");
}

TEST(t_table_is_well_formed)
{
    const ctl_row *r;
    int ids[256], n = 0, i;
    for (r = ctl_rows; r->name; r++) {
        for (i = 0; i < n; i++)
            CHECK(ids[i] != r->id, "duplicate row id");
        if (n < 256)
            ids[n++] = r->id;
        CHECK(r->lanes == CTL_LANE_VCR || r->lanes == CTL_LANE_VINTAGE, "row lane");
        CHECK(r->label && r->help && r->group, "row text missing");
        if (r->lanes == CTL_LANE_VCR) {
            /* our lane writes only its own stores */
            CHECK(r->store == CTL_ST_GLIDE || r->store == CTL_ST_ENV || r->store == CTL_ST_DIAG ||
                  r->store == CTL_ST_DISPLAY, "an our-stack row writes a vintage key");
            CHECK(r->when != CTL_WHEN_REBOOT, "an our-stack row needs a reboot");
            if (r->store == CTL_ST_ENV)
                CHECK_EQ_I(r->when, CTL_WHEN_EXPLORER);
            if (r->store == CTL_ST_GLIDE)
                CHECK_EQ_I(r->when, CTL_WHEN_LAUNCH);
            if (r->store == CTL_ST_DIAG || r->store == CTL_ST_DISPLAY)
                CHECK_EQ_I(r->when, CTL_WHEN_NOW);
            /* a kernel switch is experimental unless it is one of the two the
             * driver turned ON by default after silicon verification
             * (2026-09-28: pattern fills and lines, whose off switch is 0) */
            if (r->store == CTL_ST_DIAG && r->choices != ctl_c_2d_on)
                CHECK(r->flags & CTL_F_EXPERIMENTAL, "a kernel switch row not marked experimental");
            if (r->choices == ctl_c_2d_on) {
                CHECK(r->id == CTL_ID_2D_PAT || r->id == CTL_ID_2D_LINE, "default-on row");
                CHECK(r->choices[0].value == NULL && strcmp(r->choices[1].value, "0") == 0,
                      "default-on: absent = on, the off switch is 0");
            }
            CHECK(r->flags & (CTL_F_R_GLIDE | CTL_F_R_ICD | CTL_F_R_KERNEL) ||
                  r->store == CTL_ST_DISPLAY, "an our-stack row names no reader");
        }
        if (r->kind == CTL_K_CHECK) {
            CHECK(r->choices && r->choices[0].label && r->choices[1].label &&
                  !r->choices[2].label, "a checkbox needs exactly off/on");
            if (r->lanes == CTL_LANE_VCR)
                CHECK(r->choices[0].value == NULL, "a checkbox's off is not the default");
        }
        if (r->kind == CTL_K_CHOICE && r->lanes == CTL_LANE_VCR)
            CHECK(r->choices && r->choices[0].value == NULL,
                  "an our-stack choice's first item is not the stack default");
        if (r->kind == CTL_K_FLOAT)
            CHECK(r->fmin < r->fdef && r->fdef < r->fmax, "a float default outside its range");
        /* the AA row is the only way to write the SLI/AA value */
        if (strcmp(r->name, "SSTH3_SLI_AA_CONFIGURATION") == 0 && r->lanes == CTL_LANE_VCR)
            CHECK_EQ_I(r->kind, CTL_K_AA);
    }
    CHECK(n >= 17, "the table lost rows");
}

/* 2026-09-28, .124: the Display & 2D tab showed "Pattern fills" and "Straight
 * lines" UNTICKED while the driver reported both ON - the box was ticked only
 * for choices[1], which on a default-ON row is the OFF value "0". */
TEST(t_a_default_on_checkbox_is_ticked_when_absent)
{
    int ci = ctl_check_index(ctl_c_2d_on);
    CHECK(ci == 0, "the tick of a default-on row is choices[0]");
    CHECK(ctl_value_matches(ctl_c_2d_on[ci].value, 0, ""), "absent (on) shows ticked");
    CHECK(!ctl_value_matches(ctl_c_2d_on[ci].value, 1, "0"), "an explicit 0 (off) shows unticked");
    CHECK(ctl_c_2d_on[1 - ci].value && strcmp(ctl_c_2d_on[1 - ci].value, "0") == 0,
          "unticking writes 0");
    CHECK(ctl_c_2d_on[ci].value == NULL, "ticking clears the value (absent = on)");
    /* the old rule, on the same state, was wrong both ways */
    CHECK(!ctl_value_matches(ctl_c_2d_on[1].value, 0, ""), "old rule: absent showed unticked");
    /* an ordinary off-by-default row is unchanged */
    CHECK(ctl_check_index(ctl_c_2d) == 1, "text on the engine: the tick is choices[1]");
    CHECK(!ctl_value_matches(ctl_c_2d[1].value, 0, ""), "absent (off) shows unticked");
    CHECK(ctl_value_matches(ctl_c_2d[1].value, 1, "1"), "1 shows ticked");
}

/* ---- 7. the graphics clock ------------------------------------------------------------ */

/* .124's VBIOS clock: pllCtrl1 0xE721 = 166.806 MHz (measured 2026-09-29) */
#define BOOT 166806u

TEST(t_an_overclock_asks_to_be_kept_stock_and_below_never)
{
    CHECK_EQ_I(ctl_clock_tier(BOOT, BOOT), CTL_CLK_STOCK);
    CHECK_EQ_I(ctl_clock_tier(167000u, BOOT), CTL_CLK_STOCK);  /* the slider's 167 is stock */
    CHECK_EQ_I(ctl_clock_tier(149744u, BOOT), CTL_CLK_UNDER);  /* 150's real PLL clock */
    CHECK_EQ_I(ctl_clock_tier(175000u, BOOT), CTL_CLK_MILD);
    CHECK_EQ_I(ctl_clock_tier(183000u, BOOT), CTL_CLK_MILD);
    CHECK_EQ_I(ctl_clock_tier(190000u, BOOT), CTL_CLK_STRONG);
    CHECK(!ctl_clock_confirm(BOOT, BOOT), "stock does not ask");
    CHECK(!ctl_clock_confirm(150000u, BOOT), "an underclock does not ask");
    CHECK(ctl_clock_confirm(175000u, BOOT), "an overclock asks to be kept");
    CHECK(ctl_clock_confirm(200000u, BOOT), "a strong overclock asks to be kept");
    /* a driver that could not read the VBIOS word: the nominal 166 MHz is the reference */
    CHECK(ctl_clock_confirm(180000u, 0), "unknown stock: still asks above 166");
    CHECK(!ctl_clock_confirm(150000u, 0), "unknown stock: below 166 does not ask");
}

TEST(t_the_panel_offers_133_to_200_mhz)
{
    CHECK(!ctl_clock_mhz_ok(132) && ctl_clock_mhz_ok(133), "the floor");
    CHECK(ctl_clock_mhz_ok(200) && !ctl_clock_mhz_ok(201), "the ceiling");
    CHECK(!ctl_clock_mhz_ok(219), "the driver's 219 is not offered");
    CHECK(!ctl_clock_mhz_ok(120), "the driver's 120 is not offered");
}

TEST(t_a_saved_clock_is_reapplied_only_after_a_clean_shutdown)
{
    static const unsigned char set_at[8] = { 0x84, 0xFE, 0x50, 0x1D, 0xCE, 0x4F, 0xDD, 0x01 };
    static const unsigned char later[8]  = { 0xC4, 0x45, 0x2B, 0x90, 0xCF, 0x4F, 0xDD, 0x01 };
    static const unsigned char earlier[8] = { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xC0, 0x01 };
    /* the two stamps .124 wrote at two agent reboots, 04:50:56 and 05:01:18 UTC */
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, later, 8, set_at, 8), CTL_CLK_START_APPLY);
    /* the stamp did not move: the session that ran the clock never shut down cleanly */
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, set_at, 8, set_at, 8), CTL_CLK_START_UNCLEAN);
    /* equality only - an OLDER stamp (the RTC reset after a power loss) still moved */
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, earlier, 8, set_at, 8), CTL_CLK_START_APPLY);
    /* no stamp on either side is no proof */
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, NULL, 0, set_at, 8), CTL_CLK_START_UNKNOWN);
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, later, 8, NULL, 0), CTL_CLK_START_UNKNOWN);
    CHECK_EQ_I(ctl_clock_startup(175000u, 0, later, 4, set_at, 8), CTL_CLK_START_UNKNOWN);
    /* nothing saved, and a value nobody could have set */
    CHECK_EQ_I(ctl_clock_startup(0u, 0, later, 8, set_at, 8), CTL_CLK_START_NONE);
    CHECK_EQ_I(ctl_clock_startup(219000u, 0, later, 8, set_at, 8), CTL_CLK_START_RANGE);
    CHECK_EQ_I(ctl_clock_startup(120000u, 0, later, 8, set_at, 8), CTL_CLK_START_RANGE);
    CHECK_EQ_I(ctl_clock_startup(BOOT, 0, later, 8, set_at, 8), CTL_CLK_START_APPLY);
    /* A LOGON IS NOT A BOOT: the card still runs the saved clock (a logoff and
     * logon, the stamp unmoved) - nothing to do, and NOT an unclean shutdown;
     * the first build forgot the saved clock there and said the card was at stock */
    CHECK_EQ_I(ctl_clock_startup(175000u, 1, set_at, 8, set_at, 8), CTL_CLK_START_RUNNING);
    CHECK_EQ_I(ctl_clock_startup(175000u, 1, NULL, 0, NULL, 0), CTL_CLK_START_RUNNING);
    /* ... but a bad saved value is still refused first, and nothing saved is nothing */
    CHECK_EQ_I(ctl_clock_startup(219000u, 1, later, 8, set_at, 8), CTL_CLK_START_RANGE);
    CHECK_EQ_I(ctl_clock_startup(0u, 1, later, 8, set_at, 8), CTL_CLK_START_NONE);
}

/* ---- 8. texture compression ------------------------------------------------------------ */

static int row_index(int id)
{
    const ctl_row *r;
    for (r = ctl_rows; r->name; r++)
        if (r->id == id)
            return (int)(r - ctl_rows);
    return -1;
}

TEST(t_texture_compression_is_an_icd_environment_choice_on_the_opengl_tab)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const ctl_choice *c;
    int n = 0;
    CHECK(r != NULL, "no Texture compression row");
    if (!r)
        return;
    CHECK(strcmp(r->name, "RETROGL_TEXCOMPRESS") == 0, "the row does not name RETROGL_TEXCOMPRESS");
    CHECK_EQ_I((int)r->lanes, CTL_LANE_VCR);    /* our stack only: the vintage ICD never reads it */
    CHECK_EQ_I(r->tab, CTL_TAB_GL);
    CHECK_EQ_I(r->store, CTL_ST_ENV);           /* our ICD reads getenv() only, never the registry */
    CHECK_EQ_I(r->kind, CTL_K_CHOICE);
    CHECK_EQ_I(r->when, CTL_WHEN_EXPLORER);     /* the next game started from the desktop */
    /* read by the ICD and nothing else: not Glide (the Glide key would do nothing),
     * not the kernel, and not experimental - it was measured on .124 */
    CHECK_EQ_U(r->flags, CTL_F_R_ICD);
    CHECK(strcmp(r->label, "Texture compression") == 0, "label");
    CHECK(strcmp(r->group, "OpenGL image") == 0, "group: under the OpenGL tab's one section");
    /* three choices: the default (ABSENT - the game decides), "0", and since 2.3.0
     * "force" - GATED on the ICD declaring it (ICD 0.1.89-0.1.91 read it as an
     * unknown word and fall back to the default) */
    for (c = r->choices; c && c->label; c++)
        n++;
    CHECK_EQ_I(n, 3);
    CHECK(strcmp(r->choices[0].label, "Game decides (default)") == 0, "choice 0 label");
    CHECK(r->choices[0].value == NULL, "the default is not written: the value is DELETED");
    CHECK(strcmp(r->choices[1].label, "Off - full-quality textures") == 0, "choice 1 label");
    CHECK(r->choices[1].value && strcmp(r->choices[1].value, "0") == 0, "Off writes \"0\"");
    /* only the gated Force writes anything but "0" (2.2.1 had no force at all) */
    for (c = r->choices; c && c->label; c++)
        CHECK(c->value == NULL || strcmp(c->value, "0") == 0 ||
              (strcmp(c->value, "force") == 0 && c->cap &&
               strcmp(c->cap, "RETROGL_CAP:RETROGL_TEXCOMPRESS=force") == 0),
              "a choice writes another value");
    CHECK(r->choices[0].cap == NULL && r->choices[1].cap == NULL, "the old choices are ungated");
    /* the help says what it costs, measured on the ICD that reads the row (0.1.89,
     * perf_1215/icd089: 116.7 / 109.7 - not 0.1.86's 114.9 / 108.2, which no
     * build that reads this row produced) */
    CHECK(strstr(r->help, "116.7") && strstr(r->help, "109.7"), "help: the measured fps");
    CHECK(strstr(r->help, "0.1.89") != NULL, "help: which ICD measured it");
    CHECK(!strstr(r->help, "114.9") && !strstr(r->help, "108.2"), "help: 0.1.86's numbers");
    CHECK(strstr(r->help, "Quake III 1.32c") && strstr(r->help, "1024x768x32"),
          "help: the measured game and mode");
    CHECK(strstr(r->help, "full quality") != NULL, "help: what Off gives");
    /* FXT1 is lossy - a property of the format. How it LOOKS was never measured
     * (no matched screenshots), so the help claims nothing about it */
    CHECK(strstr(r->help, "lossy") != NULL, "help: what compression costs");
    CHECK(!strstr(r->help, "softer"), "help: an unmeasured visual claim");
    /* who asks: each game's OWN default, conditionally - never one box's tuned
     * configs. On .124 RtCW ran uncompressed (its config tuned to 0) while the
     * 2.2.0 help said "on this box ... Return to Castle Wolfenstein ... ask" */
    CHECK(!strstr(r->help, "this box"), "help: a claim about one box's configs");
    /* 2.4.0 (audit finding: the help kept 2.2's "Only a game that asks is affected"
     * beside a Force that compresses every game's plain textures): only Game decides
     * and Off depend on the game asking, and the help names Force and says it reaches
     * a game that does not ask */
    CHECK(strstr(r->help, "Game decides and Off change only a game that asks") != NULL,
          "help: Game decides/Off are conditional on the game asking");
    CHECK(!strstr(r->help, "Only a game that asks is affected"),
          "help: still says only a game that asks is affected (false under Force)");
    CHECK(strstr(r->help, "Force") && strstr(r->help, "a game that does not ask included"),
          "help: Force reaches a game that does not ask");
    CHECK(strstr(r->help, "level loads may take longer (not measured)") != NULL,
          "help: Force's unmeasured cost");
    CHECK(strstr(r->help, "by their own defaults") != NULL, "help: says the list is defaults");
    CHECK(strstr(r->help, "saved settings can change that") != NULL,
          "help: a game's config can change the default");
    /* Quake III does NOT ask by default - the desktop icon (ioquake3) included:
     * the title that measured +6% stays uncompressed from its own icon */
    {
        const char *q3 = strstr(r->help, "Quake III - its desktop icon too - and SoF II single "
                                         "player do not");
        const char *asks = strstr(r->help, "Jedi Academy, Return to Castle Wolfenstein and SoF "
                                           "II multiplayer ask");
        CHECK(q3 != NULL, "help: Quake III and SoF II single player do not ask");
        CHECK(asks != NULL, "help: the games that ask by default");
    }
    /* ids: unique (t_table_is_well_formed), in our lane's range, and the rows
     * that were there keep their numbers - new ids go last */
    CHECK(CTL_ID_GL_TEXCOMPRESS < CTL_ID_V_CLOCK, "an our-stack id in the vintage range");
    CHECK_EQ_I(CTL_ID_GL_TEXCOMPRESS, CTL_ID_2D_LINE + 1);
    CHECK_EQ_I(CTL_ID_2D_LINE, 17);
    CHECK_EQ_I(CTL_ID_GL_LODBIAS, 12);
}

/* page_build draws a section header whenever the group changes between two
 * rows of a tab, in table order: a group split by another prints twice. */
TEST(t_the_table_keeps_each_tabs_groups_together)
{
    const ctl_row *a, *b, *c;
    for (a = ctl_rows; a->name; a++)
        for (b = a + 1; b->name; b++) {
            if (b->lanes != a->lanes || b->tab != a->tab || strcmp(b->group, a->group))
                continue;
            /* a and b share lane, tab and group: nothing of that lane and tab between
             * them may belong to another group */
            for (c = a + 1; c < b; c++)
                if (c->lanes == a->lanes && c->tab == a->tab)
                    CHECK(strcmp(c->group, a->group) == 0, "a tab's group is split in the table");
        }
    /* our lane first, then the vintage rows */
    for (a = ctl_rows; a->name; a++)
        if (a->lanes == CTL_LANE_VINTAGE)
            for (b = a; b->name; b++)
                CHECK(b->lanes == CTL_LANE_VINTAGE, "an our-stack row after the vintage rows");
    /* Texture compression right after Texture sharpness; then the 2.3.0 rows,
     * 2.4.0's transformed-vertex reuse and 2.4.4's vertex buffers in this order, and
     * nothing of the OpenGL tab after them */
    CHECK_EQ_I(row_index(CTL_ID_GL_TEXCOMPRESS), row_index(CTL_ID_GL_LODBIAS) + 1);
    {
        static const int after[] = { CTL_ID_GL_COLOR16, CTL_ID_GL_EMULATE, CTL_ID_GL_DOT3,
                                     CTL_ID_GL_CUBEMAP, CTL_ID_GL_STENCIL2S, CTL_ID_GL_ZBIAS,
                                     CTL_ID_GL_AALODBIAS, CTL_ID_GL_TNLCOMPACT,
                                     CTL_ID_GL_TNLREUSE, CTL_ID_GL_VBO };
        unsigned k;
        for (k = 0; k < sizeof after / sizeof after[0]; k++)
            CHECK_EQ_I(row_index(after[k]), row_index(CTL_ID_GL_TEXCOMPRESS) + 1 + (int)k);
        for (a = ctl_rows + row_index(CTL_ID_GL_VBO) + 1; a->name; a++)
            CHECK(!(a->lanes == CTL_LANE_VCR && a->tab == CTL_TAB_GL), "an OpenGL row after them");
    }
    /* 2.4.0: the on-screen statistics close the 3D & Glide tab (after the splash
     * plugin row), the AA quality rows follow the chip mode on the AA tab */
    CHECK_EQ_I(row_index(CTL_ID_OSD), row_index(CTL_ID_NO_PLUGIN) + 1);
    CHECK_EQ_I(row_index(CTL_ID_OSD_KEY), row_index(CTL_ID_OSD) + 1);
    CHECK_EQ_I(row_index(CTL_ID_OSD_POS), row_index(CTL_ID_OSD) + 2);
    CHECK_EQ_I(row_index(CTL_ID_AA_FILTER), row_index(CTL_ID_AA) + 1);
    CHECK_EQ_I(row_index(CTL_ID_AA_LODBIAS), row_index(CTL_ID_AA) + 2);
    CHECK_EQ_I(row_index(CTL_ID_AA8_ROOKS), row_index(CTL_ID_AA) + 3);
}

TEST(t_presets_offer_only_a_rows_own_values_and_defaults_clear_every_value)
{
    const ctl_row *r;
    char buf[8];
    const char *v;
    int p;
    for (r = ctl_rows; r->name; r++) {
        if (r->lanes != CTL_LANE_VCR)
            continue;
        for (p = 0; p < CTL_NPRESETS; p++) {
            if (ctl_preset_value(p, r->id, 4, &v, buf, sizeof buf) != CTL_PRESET_SET)
                continue;
            if ((r->kind == CTL_K_CHOICE || r->kind == CTL_K_CHECK) && v) {
                const ctl_choice *c;
                int offered = 0;
                for (c = r->choices; c && c->label; c++)
                    if (c->value && strcmp(c->value, v) == 0)
                        offered = 1;
                CHECK(offered, "a preset writes a value its row does not offer");
            }
        }
        /* "Driver defaults - remove every override": every stored value goes */
        if (r->store != CTL_ST_DISPLAY) {
            CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, r->id, 4, &v, buf, sizeof buf),
                       CTL_PRESET_SET);
            CHECK(v == CTL_ABSENT, "Driver defaults leaves a value behind");
        }
    }
    /* texture compression: quality turns it off, the defaults delete it, and speed
     * (2.4.0, r10 R1) asks for Force - 2.3.0's ABSENT there DELETED a chosen Force
     * (ctl_preset_offered turns it back into the default where Force is not offered:
     * t_maximum_speed_forces_fxt1_only_where_an_icd_offers_it) */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_QUALITY, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf,
                                sizeof buf), CTL_PRESET_SET);
    CHECK(v && strcmp(v, "0") == 0, "Maximum quality does not turn compression off");
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v && strcmp(v, "force") == 0, "Maximum speed does not ask for Force");
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf,
                                sizeof buf), CTL_PRESET_SET);
    CHECK(v == CTL_ABSENT, "Driver defaults does not delete RETROGL_TEXCOMPRESS");
    /* the 2.4.0 rows: experimental, so quality and speed leave them alone */
    {
        static const int exp[] = { CTL_ID_GL_TNLREUSE, CTL_ID_OSD, CTL_ID_OSD_KEY, CTL_ID_OSD_POS,
                                   CTL_ID_AA_FILTER, CTL_ID_AA_LODBIAS, CTL_ID_AA8_ROOKS };
        unsigned k;
        for (k = 0; k < sizeof exp / sizeof exp[0]; k++) {
            CHECK_EQ_I(ctl_preset_value(CTL_PRESET_QUALITY, exp[k], 4, &v, buf, sizeof buf),
                       CTL_PRESET_KEEP);
            CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, exp[k], 4, &v, buf, sizeof buf),
                       CTL_PRESET_KEEP);
        }
    }
    /* the old table (no preset row) KEPT it under Driver defaults - the bug this pins */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, 9999, 4, &v, buf, sizeof buf),
               CTL_PRESET_KEEP);
}

/* the strings an ICD image carries, as in the DLL's .rdata (NULs between them).
 * img_new is shaped like the real 0.1.89 (d1bcbea3): the getenv literal AND two
 * log formats that mention the name ("texcompress: RETROGL_TEXCOMPRESS=%s%s",
 * "...totals: RETROGL_TEXCOMPRESS=%s"), and FX_LOD_BIAS right after binary data
 * - in both real builds FX_TRACE_TEX and MESA_CODEGEN sit right after a pointer
 * table whose last byte is 0x63 'c'. */
static const char img_0186[] =
    "MZ\x90\0\x03\0junk\0FX_GAMMA\0FX_DITHER\0\xff\xfe" "FX_LOD_BIAS\0FX_GLIDE_SWAPINTERVAL\0"
    "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.86]\0RETROGL_TEXCOMPRES\0tail";
static const char img_new[] =
    "MZ\x90\0\x03\0junk\0FX_GAMMA\0FX_DITHER\0\xff\xfe" "FX_LOD_BIAS\0FX_GLIDE_SWAPINTERVAL\0"
    "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.89]\0texcompress: RETROGL_TEXCOMPRESS=%s%s (fxtexcomp.h)\0"
    "texcompress totals: RETROGL_TEXCOMPRESS=%s: %lu glTexImage level(s)\0"
    "RETROGL_EAGER_TEX\0RETROGL_TEXCOMPRESS\0fxSetupShadowReset";
/* the same image from a build that dropped getenv("RETROGL_TEXCOMPRESS") but kept
 * both log lines: the literal is gone, the mentions are not */
static const char img_logonly[] =
    "MZ\x90\0\x03\0junk\0FX_GAMMA\0FX_DITHER\0\xff\xfe" "FX_LOD_BIAS\0FX_GLIDE_SWAPINTERVAL\0"
    "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.90]\0texcompress: RETROGL_TEXCOMPRESS=%s%s (fxtexcomp.h)\0"
    "texcompress totals: RETROGL_TEXCOMPRESS=%s: %lu glTexImage level(s)\0"
    "RETROGL_EAGER_TEX\0fxSetupShadowReset";

TEST(t_a_row_only_the_icd_reads_is_judged_against_the_installed_icd)
{
    const ctl_row *r, *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    unsigned long n86 = sizeof img_0186 - 1, nnew = sizeof img_new - 1;
    int ignored86 = 0, ignorednew = 0;
    /* the rows only the ICD reads: the OpenGL tab's four, 2.3.0's eight, 2.4.0's
     * transformed-vertex reuse and 2.4.4's vertex buffers (the 2.4.0 Glide-key rows are
     * Glide's) */
    for (r = ctl_rows; r->name; r++) {
        int want = r->id == CTL_ID_GL_GAMMA || r->id == CTL_ID_GL_DITHER ||
                   r->id == CTL_ID_GL_LODBIAS || r->id == CTL_ID_GL_TEXCOMPRESS ||
                   r->id == CTL_ID_GL_COLOR16 || r->id == CTL_ID_GL_EMULATE ||
                   r->id == CTL_ID_GL_DOT3 || r->id == CTL_ID_GL_CUBEMAP ||
                   r->id == CTL_ID_GL_STENCIL2S || r->id == CTL_ID_GL_ZBIAS ||
                   r->id == CTL_ID_GL_AALODBIAS || r->id == CTL_ID_GL_TNLCOMPACT ||
                   r->id == CTL_ID_GL_TNLREUSE || r->id == CTL_ID_GL_VBO;
        CHECK_EQ_I(ctl_icd_only(r), want);
    }
    /* vsync and the queue are environment rows the ICD reads, but Glide reads them
     * too: they still work in every Glide game, so they are never judged */
    CHECK(!ctl_icd_only(ctl_row_by_id(CTL_ID_VSYNC)), "vsync judged");
    CHECK(!ctl_icd_only(ctl_row_by_id(CTL_ID_AA)), "the SLI/AA row judged");
    CHECK(!ctl_icd_only(NULL), "NULL row");
    /* the name counts as a WHOLE C STRING: the name, then its NUL inside the image */
    CHECK(ctl_icd_names(ctl_row_by_id(CTL_ID_GL_GAMMA), img_0186, n86), "FX_GAMMA in 0.1.86");
    CHECK(!ctl_icd_names(tc, img_0186, n86), "RETROGL_TEXCOMPRES (a prefix) taken for the name");
    CHECK(ctl_icd_names(tc, img_new, nnew), "the getenv literal");
    CHECK(!ctl_icd_names(tc, NULL, 100), "no image");
    CHECK(!ctl_icd_names(tc, img_new, 5), "an image shorter than the name");
    /* a name that only a LOG LINE mentions is not read: 0.1.89 carries the name in
     * two log formats, followed by '=' - a build that dropped the getenv but kept
     * them must be said to ignore the row (the reviewer's case, 2026-12-15) */
    CHECK(!ctl_icd_names(tc, img_logonly, sizeof img_logonly - 1),
          "a name only log lines mention taken for a getenv");
    {
        static const char log1[] = "x\0texcompress: RETROGL_TEXCOMPRESS=%s%s (fxtexcomp.h)\0y";
        static const char log2[] = "x\0texcompress totals: RETROGL_TEXCOMPRESS=%s: n\0y";
        static const char spaced[] = "x\0RETROGL_TEXCOMPRESS \0y";
        CHECK(!ctl_icd_names(tc, log1, sizeof log1 - 1), "the context-creation log line");
        CHECK(!ctl_icd_names(tc, log2, sizeof log2 - 1), "the totals log line");
        CHECK(!ctl_icd_names(tc, spaced, sizeof spaced - 1), "the name with a blank after it");
    }
    /* the NUL must be INSIDE the image: a name cut by the image's end is no string */
    {
        static const char tail[] = "junk\0RETROGL_TEXCOMPRESS";          /* no NUL after */
        static const char tailnul[] = "junk\0RETROGL_TEXCOMPRESS\0";
        CHECK(!ctl_icd_names(tc, tail, sizeof tail - 1), "a name the image's end cuts off");
        CHECK(ctl_icd_names(tc, tailnul, sizeof tailnul - 1), "a name ending at the last byte");
        /* img_new without its last bytes: the literal is cut before its NUL */
        CHECK(!ctl_icd_names(tc, img_new, nnew - (sizeof "fxSetupShadowReset" - 1) - 1),
              "the literal cut before its NUL");
    }
    /* the byte BEFORE is not judged, deliberately: a genuine literal can follow any
     * data (measured: FX_TRACE_TEX and MESA_CODEGEN follow a pointer table ending in
     * 0x63 'c' in both 0.1.86 and 0.1.89). So after binary data it counts - and so,
     * accepted, does a longer name ending in ours (no such name is in either build) */
    CHECK(ctl_icd_names(ctl_row_by_id(CTL_ID_GL_LODBIAS), img_0186, n86), "FX_LOD_BIAS after 0xfe");
    {
        static const char ptr[] = "\x12\xbe\x4a\x63RETROGL_TEXCOMPRESS\0fxSet";
        static const char longer[] = "\0MY_RETROGL_TEXCOMPRESS\0";
        CHECK(ctl_icd_names(tc, ptr, sizeof ptr - 1), "a literal right after a pointer table");
        CHECK(ctl_icd_names(tc, longer, sizeof longer - 1), "the before-byte rule changed: "
              "re-measure both DLLs before judging it");
    }
    /* a triple row needs every name */
    {
        static const char rgb[] = "SSTH3_RGAMMA\0SSTH3_GGAMMA\0SSTH3_BGAMMA\0";
        static const char rg[] = "SSTH3_RGAMMA\0SSTH3_GGAMMA\0SSTH3_XGAMMA\0";
        static const char rgcut[] = "SSTH3_RGAMMA\0SSTH3_GGAMMA\0SSTH3_BGAMMA";
        const ctl_row *g = ctl_row_by_id(CTL_ID_GLIDE_GAMMA);
        CHECK(ctl_icd_names(g, rgb, sizeof rgb - 1), "all three names");
        CHECK(!ctl_icd_names(g, rg, sizeof rg - 1), "two of three names");
        CHECK(!ctl_icd_names(g, rgcut, sizeof rgcut - 1), "the third name cut by the end");
    }
    /* what .124 shows: ICD 0.1.86 ignores the rows newer than it - texture
     * compression (0.1.89), real 16-bit colour (0.1.90) and the 0.1.93 rows; the
     * 0.1.89-shaped image reads texture compression and ignores only the later six */
    for (r = ctl_rows; r->name; r++) {
        int later = r->id == CTL_ID_GL_COLOR16 || r->id == CTL_ID_GL_EMULATE ||
                    r->id == CTL_ID_GL_DOT3 || r->id == CTL_ID_GL_CUBEMAP ||
                    r->id == CTL_ID_GL_STENCIL2S || r->id == CTL_ID_GL_ZBIAS ||
                    r->id == CTL_ID_GL_AALODBIAS || r->id == CTL_ID_GL_TNLCOMPACT ||
                    r->id == CTL_ID_GL_TNLREUSE || r->id == CTL_ID_GL_VBO;
        if (ctl_icd_ignores(r, 1, ctl_icd_names(r, img_0186, n86))) {
            ignored86++;
            CHECK(r->id == CTL_ID_GL_TEXCOMPRESS || later, "0.1.86 ignores an older row");
        }
        if (ctl_icd_ignores(r, 1, ctl_icd_names(r, img_new, nnew))) {
            ignorednew++;
            CHECK(later, "the 0.1.89 image ignores a row it reads");
        }
    }
    CHECK_EQ_I(ignored86, 11);       /* 2.4.4: + vertex buffers (RETROGL_VBO, ICD 0.1.95) */
    CHECK_EQ_I(ignorednew, 10);
    /* no ICD read (none registered, unreadable) proves nothing */
    CHECK(!ctl_icd_ignores(tc, 0, 0), "an unread ICD judged");
    /* a Glide-read row is never judged, whatever the ICD carries */
    CHECK(!ctl_icd_ignores(ctl_row_by_id(CTL_ID_QUEUE), 1, 0), "the frame queue judged");
    CHECK(!ctl_icd_ignores(ctl_row_by_id(CTL_ID_NO_PLUGIN), 1, 0), "a Glide-only row judged");
}

/* Apply's [WARN] after an [OK] (3dfxctl.c apply_all, for the system ICD and each
 * game-local copy): only when it WROTE a value an ICD ignores. "Game decides" and
 * the Driver defaults / Maximum speed presets DELETE the value - the default an
 * ICD without the reader already gives - and the 2.2.0 build warned there too, a
 * false alarm right after a correct [OK] (review 2026-12-15). */
TEST(t_apply_warns_only_for_a_value_it_wrote)
{
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    CHECK(ctl_icd_warn(tc, 1, 0, "0"), "Off written to an ICD that ignores it: no warning");
    CHECK(!ctl_icd_warn(tc, 1, 0, NULL), "a deletion warned about");
    CHECK(ctl_icd_ignores(tc, 1, 0), "the deletion case is still an ICD that ignores the row");
    CHECK(!ctl_icd_warn(tc, 1, 1, "0"), "warned though the ICD reads it");
    CHECK(!ctl_icd_warn(tc, 0, 0, "0"), "warned about an ICD that was never read");
    CHECK(!ctl_icd_warn(ctl_row_by_id(CTL_ID_QUEUE), 1, 0, "2"), "warned about a Glide-read row");
    CHECK(!ctl_icd_warn(NULL, 1, 0, "0"), "NULL row");
    /* every preset that leaves it to the game deletes it - so none of them warns */
    {
        char buf[8];
        const char *v = "x";
        CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf,
                                    sizeof buf), CTL_PRESET_SET);
        CHECK(!ctl_icd_warn(tc, 1, 0, v), "Driver defaults warns on an ICD without the reader");
        v = "x";
        CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf,
                                    sizeof buf), CTL_PRESET_SET);
        /* 2.4.0: speed asks for Force, which preset_apply passes through the gate -
         * an ICD without the reader declares nothing, so the preset writes nothing
         * there (the default) and there is nothing to warn about */
        {
            static const char nocaps[] = "\0";
            const char *imgs[1] = { nocaps };
            v = ctl_preset_offered(tc, v, 1, imgs);
            CHECK(v == CTL_ABSENT, "Force reached an ICD that declares nothing");
        }
        CHECK(!ctl_icd_warn(tc, 1, 0, v), "Maximum speed warns on an ICD without the reader");
        CHECK_EQ_I(ctl_preset_value(CTL_PRESET_QUALITY, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf,
                                    sizeof buf), CTL_PRESET_SET);
        CHECK(ctl_icd_warn(tc, 1, 0, v), "Maximum quality writes 0 and must warn");
    }
}


/* 2.3.0: per-choice capability markers (research doom3-v5/r10 section 4). The
 * images are shaped like the real DLLs: 0.1.92 carries "force" only inside mingw
 * CRT symbol names and the extension table names extensions it never implements;
 * 0.1.93 declares its values as whole literals (fork fxcaps.h) and logs a
 * "caps: %s" format that must NOT be collected. */
static const char img_0192[] =
    "MZ\x90\0__mingw_initltsdrot_force\0__mingw_initltssuo_force\0GL_ARB_texture_cube_map\0"
    "RETROGL_TEXCOMPRESS\0force\0[voodoo-cleanroom 0.1.92]\0tail";
static const char img_0193[] =
    "MZ\x90\0__mingw_initltsdrot_force\0RETROGL_TEXCOMPRESS\0RETROGL_DOT3\0"
    "RETROGL_CAPS 1\0RETROGL_CAP:RETROGL_TEXCOMPRESS=0\0RETROGL_CAP:RETROGL_TEXCOMPRESS=game\0"
    "RETROGL_CAP:RETROGL_TEXCOMPRESS=force\0RETROGL_DEFAULT:RETROGL_TEXCOMPRESS=game\0"
    "RETROGL_CAP:RETROGL_DOT3=skip\0RETROGL_CAP:RETROGL_DOT3=0\0RETROGL_DEFAULT:RETROGL_DOT3=draw\0"
    "caps: %s\0xRETROGL_CAP:RETROGL_ZBIAS=0\0RETROGL_CAP:RETROGL_ZBIAS=%d\0"
    "[voodoo-cleanroom 0.1.93]\0RETROGL_CAP:RETROGL_EMULATE=all";   /* no NUL: cut by the end */

TEST(t_capability_markers_offer_a_value_only_where_an_icd_declares_it)
{
    char c92[CTL_CAPS_MAX], c93[CTL_CAPS_MAX], tiny[40];
    const char *both[2], *one[1], *none[1];
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS), *r;
    const ctl_choice *force = ctl_choice_for(tc, "force"), *c;
    CHECK_EQ_I(ctl_caps_collect(img_0192, sizeof img_0192 - 1, c92, sizeof c92), 0);
    CHECK_EQ_I(ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93), 8);
    CHECK(ctl_caps_has(c93, "RETROGL_CAPS 1"), "the header");
    CHECK(ctl_caps_has(c93, "RETROGL_CAP:RETROGL_TEXCOMPRESS=force"), "force declared");
    CHECK(!ctl_caps_has(c93, "RETROGL_CAP:RETROGL_ZBIAS=0"), "a marker inside a longer string");
    CHECK(!ctl_caps_has(c93, "RETROGL_CAP:RETROGL_ZBIAS=%d"), "% is no marker character");
    CHECK(!ctl_caps_has(c93, "RETROGL_CAP:RETROGL_EMULATE=all"), "a marker cut by the end");
    CHECK(!ctl_caps_has(c93, "RETROGL_CAP:RETROGL_TEXCOMPRESS"), "a bare name is no marker");
    CHECK(!ctl_caps_has(c92, "RETROGL_CAP:RETROGL_TEXCOMPRESS=force"), "0.1.92 declares nothing");
    CHECK(strcmp(ctl_caps_default(c93, "RETROGL_DOT3"), "draw") == 0, "the declared default");
    CHECK(ctl_caps_default(c93, "RETROGL_DOT") == NULL, "a prefix of a name is not the name");
    CHECK(ctl_caps_default(c92, "RETROGL_TEXCOMPRESS") == NULL, "no default declared");
    CHECK_EQ_I(ctl_caps_collect(img_0193, sizeof img_0193 - 1, tiny, sizeof tiny), -1);
    CHECK_EQ_I(ctl_caps_collect(NULL, 10, tiny, sizeof tiny), 0);
    /* the states, fail-closed. 2.4.0: 0.1.92 declares no capability list at all, so
     * on its own it is UNKNOWN (it implements force), never NONE - see
     * t_an_image_without_a_capability_list_is_unknown_not_not_implemented */
    both[0] = c92; both[1] = c93; one[0] = c93; none[0] = c92;
    CHECK(force != NULL && force->cap, "Force is gated");
    CHECK_EQ_I(ctl_choice_state(force, 1, one), CTL_CS_ALL);
    CHECK_EQ_I(ctl_choice_state(force, 2, both), CTL_CS_SOME);
    CHECK_EQ_I(ctl_choice_state(force, 1, none), CTL_CS_UNKNOWN);
    CHECK_EQ_I(ctl_choice_state(force, 0, NULL), CTL_CS_UNKNOWN);
    {
        const char *unread[1] = { NULL };
        CHECK_EQ_I(ctl_choice_state(force, 1, unread), CTL_CS_UNKNOWN);
    }
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(tc, "0"), 1, none), CTL_CS_UNGATED);
    CHECK(ctl_choice_offered(CTL_CS_ALL) && ctl_choice_offered(CTL_CS_SOME) &&
          ctl_choice_offered(CTL_CS_UNGATED), "offered");
    CHECK(!ctl_choice_offered(CTL_CS_NONE) && !ctl_choice_offered(CTL_CS_UNKNOWN),
          "not offered without positive evidence");
    /* every gated choice's marker is exactly its reader's prefix + its row's name +
     * "=" + its value (or "=*": the reader declares every value of the type), the
     * reader is the row's (an ICD marker on a row only the ICD reads, a Glide marker
     * on a Glide-key row), the row is a combo (a checkbox cannot hide a value it
     * does not offer), and every default (absent) choice is ungated */
    for (r = ctl_rows; r->name; r++)
        for (c = r->choices; c && c->label; c++) {
            if (!c->cap)
                continue;
            {
                char want[128], any[128];
                int rd = ctl_cap_reader(c->cap);
                const char *pre = rd == CTL_RD_ICD ? "RETROGL_CAP:" : "RETRO3DFX_CAP:";
                CHECK(c->value != NULL, "a gated choice that writes nothing");
                if (!c->value)
                    continue;
                CHECK(rd == CTL_RD_ICD || rd == CTL_RD_GLIDE, "a marker of no reader");
                snprintf(want, sizeof want, "%s%s=%s", pre, r->name, c->value);
                snprintf(any, sizeof any, "%s%s=*", pre, r->name);
                CHECK(strcmp(c->cap, want) == 0 || strcmp(c->cap, any) == 0,
                      "a marker that is not prefix+name=value (or =*)");
                if (rd == CTL_RD_ICD)
                    CHECK(ctl_icd_only(r), "an ICD-gated choice on a row the ICD does not read alone");
                else
                    CHECK(r->store == CTL_ST_GLIDE && (r->flags & CTL_F_R_GLIDE),
                          "a Glide-gated choice on a row that is not in the Glide key");
                CHECK_EQ_I(r->kind, CTL_K_CHOICE);
            }
        }
    CHECK(ctl_choice_for(tc, NULL) == &tc->choices[0], "the absent choice");
    CHECK(ctl_choice_for(tc, "bogus") == NULL, "an unknown value");
}

/* ---- 9. panel 2.4.0 ------------------------------------------------------------------ */

/* a build that declares a capability list and lacks Force (a later ICD that dropped
 * it, or one listing its values before Force existed) */
static const char img_hdronly[] =
    "MZ\x90\0RETROGL_TEXCOMPRESS\0RETROGL_CAPS 1\0RETROGL_CAP:RETROGL_TEXCOMPRESS=0\0tail";

/* Audit finding (2.3.0, ctl_logic.h ctl_choice_state): an image with no
 * "RETROGL_CAPS 1" header - every ICD before 0.1.93 - counted as "read, declares
 * nothing", so a stored Force read "not implemented by the installed OpenGL driver:
 * it behaves as the default" and Apply warned "does not implement force" about ICD
 * 0.1.92, which implements it (+9 to +35 % measured on that build). */
TEST(t_an_image_without_a_capability_list_is_unknown_not_not_implemented)
{
    char c92[CTL_CAPS_MAX], c93[CTL_CAPS_MAX], hdr[CTL_CAPS_MAX];
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const ctl_choice *force = ctl_choice_for(tc, "force");
    const char *a[2];
    CHECK_EQ_I(ctl_caps_collect(img_0192, sizeof img_0192 - 1, c92, sizeof c92), 0);
    CHECK_EQ_I(ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93), 8);
    CHECK_EQ_I(ctl_caps_collect(img_hdronly, sizeof img_hdronly - 1, hdr, sizeof hdr), 2);
    CHECK(!ctl_caps_listed(c92, CTL_RD_ICD), "0.1.92 declares a list");
    CHECK(ctl_caps_listed(c93, CTL_RD_ICD) && ctl_caps_listed(hdr, CTL_RD_ICD), "0.1.93 lists");
    CHECK(!ctl_caps_listed(c93, CTL_RD_GLIDE), "an ICD's list taken for a Glide's");
    CHECK(!ctl_caps_listed(c93, CTL_RD_NONE), "a list for no reader");
    /* 0.1.92 alone (a rolled-back system ICD): UNKNOWN - the 2.3.0 build said NONE */
    a[0] = c92;
    CHECK_EQ_I(ctl_choice_state(force, 1, a), CTL_CS_UNKNOWN);
    /* a build that lists its values and lacks Force: NOT implemented there */
    a[0] = hdr;
    CHECK_EQ_I(ctl_choice_state(force, 1, a), CTL_CS_NONE);
    /* that one beside 0.1.92: 0.1.92 may implement it - UNKNOWN */
    a[1] = c92;
    CHECK_EQ_I(ctl_choice_state(force, 2, a), CTL_CS_UNKNOWN);
    /* neither is offered: fail-closed either way */
    CHECK(!ctl_choice_offered(CTL_CS_UNKNOWN) && !ctl_choice_offered(CTL_CS_NONE), "offered");
    /* system 0.1.93 r8 + a game-local 0.1.92 (the audit's real pair): offered */
    a[0] = c93;
    CHECK_EQ_I(ctl_choice_state(force, 2, a), CTL_CS_SOME);
}

/* Audit finding (2.3.0 3dfxctl.c rows_load / write_report): a gated value's
 * verdict reached neither the row nor /report - a stored Force that a game-local
 * 0.1.89 copy ignores showed no note at all. ctl_choice_lacking names the images
 * the panel then reports, each with what can be said about it. */
TEST(t_the_images_that_lack_a_value_are_named_with_what_can_be_said)
{
    char c92[CTL_CAPS_MAX], c93[CTL_CAPS_MAX], hdr[CTL_CAPS_MAX];
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const ctl_choice *force = ctl_choice_for(tc, "force");
    const char *a[4];
    unsigned char lack[4];
    ctl_caps_collect(img_0192, sizeof img_0192 - 1, c92, sizeof c92);
    ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93);
    ctl_caps_collect(img_hdronly, sizeof img_hdronly - 1, hdr, sizeof hdr);
    /* system 0.1.93, a 0.1.92 copy, an unreadable copy, a listing copy without it */
    a[0] = c93; a[1] = c92; a[2] = NULL; a[3] = hdr;
    memset(lack, 0xee, sizeof lack);
    CHECK_EQ_I(ctl_choice_lacking(force, 4, a, lack), 2);
    CHECK_EQ_I(lack[0], CTL_LACK_NO);
    CHECK_EQ_I(lack[1], CTL_LACK_UNLISTED);         /* "cannot be told" */
    CHECK_EQ_I(lack[2], CTL_LACK_NO);               /* unread: nothing is claimed */
    CHECK_EQ_I(lack[3], CTL_LACK_NOT);              /* "does not implement" */
    /* ALL: nobody lacks it */
    CHECK_EQ_I(ctl_choice_lacking(force, 1, a, lack), 0);
    CHECK_EQ_I(lack[0], CTL_LACK_NO);
    /* an ungated choice lacks nowhere, whatever the images */
    memset(lack, 0xee, sizeof lack);
    CHECK_EQ_I(ctl_choice_lacking(ctl_choice_for(tc, "0"), 4, a, lack), 0);
    CHECK(lack[0] == 0 && lack[1] == 0 && lack[2] == 0 && lack[3] == 0, "ungated lack");
    CHECK_EQ_I(ctl_choice_lacking(NULL, 4, a, lack), 0);
    /* /report's "offered:" words, one per state (write_report report_offered) */
    CHECK(strcmp(ctl_choice_state_name(CTL_CS_ALL), "all") == 0, "ALL's word");
    CHECK(strcmp(ctl_choice_state_name(CTL_CS_SOME), "some") == 0, "SOME's word");
    CHECK(strcmp(ctl_choice_state_name(CTL_CS_NONE), "none") == 0, "NONE's word");
    CHECK(strcmp(ctl_choice_state_name(CTL_CS_UNKNOWN), "unknown") == 0, "UNKNOWN's word");
    CHECK(strcmp(ctl_choice_state_name(CTL_CS_UNGATED), "ungated") == 0, "UNGATED's word");
}

/* Audit finding (2.3.0 ctl_logic.h, the presets): Maximum speed set the Texture
 * compression row to ABSENT, so pressing it DELETED a chosen Force - Quake III
 * then stored uncompressed textures (-11 % at 1024x768x32, -31 % at 1600x1200).
 * Speed now asks for Force, and a preset never writes a value nothing shows is
 * implemented (r10 section 4.4). */
TEST(t_maximum_speed_forces_fxt1_only_where_an_icd_offers_it)
{
    char c92[CTL_CAPS_MAX], c93[CTL_CAPS_MAX], hdr[CTL_CAPS_MAX], buf[8];
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const char *v = NULL, *a[2];
    ctl_caps_collect(img_0192, sizeof img_0192 - 1, c92, sizeof c92);
    ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93);
    ctl_caps_collect(img_hdronly, sizeof img_hdronly - 1, hdr, sizeof hdr);
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v && strcmp(v, "force") == 0, "speed does not ask for Force");
    a[0] = c93;                                      /* ICD 0.1.93 */
    CHECK(ctl_preset_offered(tc, v, 1, a) == v, "0.1.93 declares Force: speed writes it");
    a[1] = c92;                                      /* + an older game-local copy */
    CHECK(ctl_preset_offered(tc, v, 2, a) == v, "offered (SOME): written, Apply warns per copy");
    a[0] = c92;                                      /* 0.1.89-0.1.92 only */
    CHECK(ctl_preset_offered(tc, v, 1, a) == CTL_ABSENT, "Force written where nothing declares it");
    a[0] = hdr;
    CHECK(ctl_preset_offered(tc, v, 1, a) == CTL_ABSENT, "Force written where it is not implemented");
    a[0] = NULL;                                     /* unreadable */
    CHECK(ctl_preset_offered(tc, v, 1, a) == CTL_ABSENT, "Force written to an unread ICD");
    CHECK(ctl_preset_offered(tc, v, 0, NULL) == CTL_ABSENT, "Force written with no ICD at all");
    /* ungated values and ABSENT pass unchanged, whatever the images */
    a[0] = c92;
    CHECK(strcmp(ctl_preset_offered(tc, "0", 1, a), "0") == 0, "Off was gated");
    CHECK(ctl_preset_offered(tc, CTL_ABSENT, 1, a) == CTL_ABSENT, "ABSENT changed");
    CHECK(strcmp(ctl_preset_offered(ctl_row_by_id(CTL_ID_GL_COLOR16), "1", 1, a), "1") == 0,
          "real 16-bit colour (ungated) was gated");
    CHECK(strcmp(ctl_preset_offered(ctl_row_by_id(CTL_ID_VSYNC), "0", 0, NULL), "0") == 0,
          "vsync (ungated) was gated");
    /* a Glide value is never offered by ICD images: the caller passes its reader's */
    a[0] = c93;
    CHECK(ctl_preset_offered(ctl_row_by_id(CTL_ID_OSD), "fps", 1, a) == CTL_ABSENT,
          "an ICD image offered a Glide value");
}

/* Audit finding (2.3.0 ctl_logic.h CTL_CAPS_MAX): the list held 1536 bytes, the
 * shipped 0.1.93 used 1,258 for its 38 markers, an overflow dropped EVERY marker
 * without a word, and a caps table compiled into two translation units would emit
 * each literal twice (2,516 bytes). Built from the ICD's REAL table. */
TEST(t_the_caps_list_takes_the_real_table_twice_and_an_overflow_keeps_what_fit)
{
    static char img[16384], out[CTL_CAPS_MAX], small[200];
    unsigned long len = 0, bytes = 0;
    int ntab = 0, k, n, rep;
    const char *p;
    for (rep = 0; rep < 2; rep++) {                  /* two copies, junk around them */
        memcpy(img + len, "\x12\x34junk\0", 7);
        len += 7;
        for (k = 0; rgl_caps[k]; k++) {
            unsigned long m = (unsigned long)strlen(rgl_caps[k]) + 1;
            memcpy(img + len, rgl_caps[k], m);
            len += m;
            if (!rep) {
                bytes += m;
                ntab++;
            }
        }
    }
    printf("    (the ICD's capability table from %s: %d markers, %lu bytes)\n", FXCAPS_FROM,
           ntab, bytes);
    CHECK(ntab >= 38, "the real table lost markers");
    n = ctl_caps_collect(img, len, out, sizeof out);
    CHECK_EQ_I(n, ntab);                             /* each marker once */
    for (k = 0; rgl_caps[k]; k++)
        CHECK(ctl_caps_has(out, rgl_caps[k]), "a marker of the real table not collected");
    /* headroom: the whole table fits twice over (2.3.0: 1,258 of 1,536 bytes) */
    CHECK(bytes + 1 <= CTL_CAPS_MAX / 2, "the real table needs over half the list");
    /* an overflow returns -1 and KEEPS what fit, double-NUL terminated */
    n = ctl_caps_collect(img, len, small, sizeof small);
    CHECK_EQ_I(n, -1);
    CHECK(ctl_caps_has(small, "RETROGL_CAPS 1"), "the first marker lost on overflow");
    for (p = small, k = 0; *p; p += strlen(p) + 1, k++) {
        CHECK(p + strlen(p) + 1 < small + sizeof small, "ran past the list");
        CHECK(strncmp(p, "RETROGL_", 8) == 0, "a kept entry that is no marker");
    }
    CHECK(k >= 3, "an overflow kept almost nothing");
}

/* The OSD Glide build (fork retro3dfx-osd 7889f81, glide3x.dll md5 cad72fe6): the
 * linker put "RETRO3DFX_CAP:FX_GLIDE_OSD=0" right after a table of pointers
 * 0x622d71xx, so the byte before the marker is 0x62 'b' - these are its bytes at
 * file offset 0x515d4. 2.3.0's rule (a NUL before, or the image start) never
 * collected it; the AA-filter build's author hit the same (a 0xff before a
 * marker) and worked around it with a NUL-led blob. */
TEST(t_a_marker_right_after_binary_data_is_collected)
{
    static const char osd[] = "masked\0\0"
        "\x1c\x2d\x71\x62" "\xbc\x2d\x71\x62" "\xc3\x2d\x71\x62" "\xc9\x2d\x71\x62"
        "\xd0\x2d\x71\x62" "\xd4\x2d\x71\x62" "RETRO3DFX_CAP:FX_GLIDE_OSD=0\0\0\0\0";
    static const char ff[] = "\x10\x20\xff" "RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1\0";
    static const char start[] = "RETROGL_CAP:RETROGL_ZBIAS=0\0x";
    /* text before it - still the tail of a longer string, never a marker */
    static const char caps_log[] = "x\0caps: RETRO3DFX_CAP:FX_GLIDE_OSD=0\0y";
    static const char tabbed[] = "x\0caps:\tRETRO3DFX_CAP:FX_GLIDE_OSD=0\0y";
    static const char crlf[] = "x\0line\r\nRETRO3DFX_CAP:FX_GLIDE_OSD=0\0y";
    char out[CTL_CAPS_MAX], longtext[200];
    unsigned long n;
    CHECK_EQ_I(ctl_caps_collect(osd, sizeof osd - 1, out, sizeof out), 1);
    CHECK(ctl_caps_has(out, "RETRO3DFX_CAP:FX_GLIDE_OSD=0"), "the marker after the pointers");
    CHECK_EQ_I(ctl_caps_collect(ff, sizeof ff - 1, out, sizeof out), 1);
    CHECK_EQ_I(ctl_caps_collect(start, sizeof start - 1, out, sizeof out), 1);
    CHECK_EQ_I(ctl_caps_collect(caps_log, sizeof caps_log - 1, out, sizeof out), 0);
    CHECK_EQ_I(ctl_caps_collect(tabbed, sizeof tabbed - 1, out, sizeof out), 0);
    CHECK_EQ_I(ctl_caps_collect(crlf, sizeof crlf - 1, out, sizeof out), 0);
    /* more text before it than the look-back: inside a longer string */
    memset(longtext, 'a', sizeof longtext);
    longtext[0] = 0;
    n = (unsigned long)(sizeof longtext - 40);
    memcpy(longtext + n, "RETROGL_CAP:RETROGL_ZBIAS=0", 27);
    longtext[n + 27] = 0;
    CHECK_EQ_I(ctl_caps_collect(longtext, n + 28, out, sizeof out), 0);
    /* binary data further back than the look-back, text in between: refused */
    longtext[1] = (char)0xfe;
    CHECK_EQ_I(ctl_caps_collect(longtext, n + 28, out, sizeof out), 0);
    /* ...and within it: taken */
    longtext[n - 3] = (char)0xfe;
    CHECK_EQ_I(ctl_caps_collect(longtext, n + 28, out, sizeof out), 1);
}

/* 2.4.0: our h5 Glide declares its values like the ICD (RETRO3DFX_ prefix: fork
 * retro3dfx-osd gcaps.h, retro3dfx-quincunx hwcaaf.c). The images are shaped like
 * the real builds: the deployed 104fa84 carries RETRO3DFX_ tokens in its
 * GR_EXTENSION string and no capability list. */
static const char img_g104[] =
    "MZ\0RETRO3DFX_PARTIALROW RETRO3DFX_SLIAA_GUARD RETRO3DFX_AA_TRACE \0FX_GLIDE_NO_PLUGIN\0tail";
static const char img_gosd[] =
    "MZ\0RETRO3DFX_PARTIALROW RETRO3DFX_SLIAA_GUARD RETRO3DFX_AA_TRACE \0FX_GLIDE_OSD\0"
    "FX_GLIDE_OSD_KEY\0FX_GLIDE_OSD_POS\0RETRO3DFX_CAPS 1\0GetTickCount\0"
    "\x1c\x2d\x71\x62" "RETRO3DFX_CAP:FX_GLIDE_OSD=0\0RETRO3DFX_CAP:FX_GLIDE_OSD=fps\0"
    "RETRO3DFX_CAP:FX_GLIDE_OSD=full\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0\0"
    "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0\0"
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr\0"
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br\0"
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl\0tail";
static const char img_gaaf[] =
    "MZ\0glide aaf: caps: %s\0\0RETRO3DFX_CAPS 1\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth\0"
    "RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0\0RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=*\0"
    "RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0\0RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0\0"
    "RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1\0RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0\0\0tail";

TEST(t_glide_values_are_gated_on_the_glide_image)
{
    char g104[CTL_CAPS_MAX], gosd[CTL_CAPS_MAX], gaaf[CTL_CAPS_MAX], c93[CTL_CAPS_MAX];
    const ctl_row *osd = ctl_row_by_id(CTL_ID_OSD), *key = ctl_row_by_id(CTL_ID_OSD_KEY);
    const ctl_row *aaf = ctl_row_by_id(CTL_ID_AA_FILTER), *lod = ctl_row_by_id(CTL_ID_AA_LODBIAS);
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const char *a[2];
    CHECK_EQ_I(ctl_caps_collect(img_g104, sizeof img_g104 - 1, g104, sizeof g104), 0);
    CHECK_EQ_I(ctl_caps_collect(img_gosd, sizeof img_gosd - 1, gosd, sizeof gosd), 12);
    CHECK_EQ_I(ctl_caps_collect(img_gaaf, sizeof img_gaaf - 1, gaaf, sizeof gaaf), 18);
    ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93);
    CHECK_EQ_I(ctl_cap_reader("RETRO3DFX_CAP:FX_GLIDE_OSD=fps"), CTL_RD_GLIDE);
    CHECK_EQ_I(ctl_cap_reader("RETROGL_CAP:RETROGL_DOT3=0"), CTL_RD_ICD);
    CHECK_EQ_I(ctl_cap_reader(NULL), CTL_RD_NONE);
    CHECK_EQ_I(ctl_cap_reader("RETRO3D_CAP:X=1"), CTL_RD_NONE);
    CHECK(ctl_caps_listed(gosd, CTL_RD_GLIDE) && !ctl_caps_listed(g104, CTL_RD_GLIDE), "listed");
    {
        const char *d1 = ctl_caps_default(gosd, "FX_GLIDE_OSD_POS");
        const char *d2 = ctl_caps_default(gaaf, "FX_GLIDE_AA_FILTER");
        CHECK(d1 && strcmp(d1, "tl") == 0, "the OSD corner default");
        CHECK(d2 && strcmp(d2, "stock") == 0, "the filter default");
    }
    CHECK(ctl_caps_default(gaaf, "FX_GLIDE_AA") == NULL, "a prefix of a name is not the name");
    /* the deployed Glide (104fa84): ours, no list - nothing is offered, nothing claimed */
    a[0] = g104;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(osd, "fps"), 1, a), CTL_CS_UNKNOWN);
    /* the OSD build: its values, and the hotkey through its "=*" marker */
    a[0] = gosd;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(osd, "fps"), 1, a), CTL_CS_ALL);
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(osd, "full"), 1, a), CTL_CS_ALL);
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(key, "145"), 1, a), CTL_CS_ALL);
    /* ... and NOT the AA filters: it lists its values and these are not among them */
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(aaf, "qx_sharp"), 1, a), CTL_CS_NONE);
    /* the AA-filter build, and both side by side (a game-local copy) */
    a[0] = gaaf;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(aaf, "qx_sharp"), 1, a), CTL_CS_ALL);
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(lod, "-0.75"), 1, a), CTL_CS_ALL);
    a[1] = gosd;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(aaf, "qx_sharp"), 2, a), CTL_CS_SOME);
    /* the readers never vouch for each other: an ICD list offers no Glide value and
     * a Glide list no ICD value - each reads as "no list here" */
    a[0] = c93;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(osd, "fps"), 1, a), CTL_CS_UNKNOWN);
    a[0] = gosd;
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(tc, "force"), 1, a), CTL_CS_UNKNOWN);
}

/* Review of 2.4.0 (3dfxctl.c gated_notes, now ctl_gated_note): the row note ended
 * EVERY list of images lacking a stored value with "a game that loads it gets the
 * default instead" - also for an image that declares no values at all, which the
 * combo label and Apply's [WARN] rightly call "cannot be told". The review's case,
 * reproduced with the real 2.4.0 exe under Wine: system ICD r10 + a game-local
 * C:\Games\Quake2\retrogl.dll 0.1.92 + RETROGL_TEXCOMPRESS=force printed "... (0.1.92)
 * declares no values - an older build, so it cannot be told: a game that loads it
 * gets the default instead." in orange - and 0.1.92 implements force (+9 to +35 %
 * measured on that build). */
TEST(t_a_stored_value_an_older_build_may_implement_is_not_said_to_get_the_default)
{
    char c92[CTL_CAPS_MAX], c93[CTL_CAPS_MAX], hdr[CTL_CAPS_MAX], g104[CTL_CAPS_MAX];
    char note[700], tiny[24];
    const ctl_choice *force = ctl_choice_for(ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS), "force");
    const ctl_choice *qx = ctl_choice_for(ctl_row_by_id(CTL_ID_AA_FILTER), "qx_sharp");
    const char *a[6], *nm[6], *vr[6];
    ctl_caps_collect(img_0192, sizeof img_0192 - 1, c92, sizeof c92);
    ctl_caps_collect(img_0193, sizeof img_0193 - 1, c93, sizeof c93);
    ctl_caps_collect(img_hdronly, sizeof img_hdronly - 1, hdr, sizeof hdr);
    ctl_caps_collect(img_g104, sizeof img_g104 - 1, g104, sizeof g104);
    a[0] = c93; nm[0] = "C:\\WINDOWS\\system32\\retroicd.dll"; vr[0] = "voodoo-cleanroom 0.1.93";
    a[1] = c92; nm[1] = "C:\\Games\\Quake2\\retrogl.dll";       vr[1] = "voodoo-cleanroom 0.1.92";
    /* the review's pair: said, in grey - never "gets the default" */
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 2, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_INFO);
    CHECK(strcmp(note, "\"force\" is set. C:\\Games\\Quake2\\retrogl.dll (0.1.92) declares no "
                       "values (an older build): whether a game that loads it honours "
                       "\"force\" cannot be told. ") == 0, "the 0.1.92 note");
    CHECK(!strstr(note, "gets the default"), "an unlisted build said to get the default");
    /* a build that LISTS its values and lacks Force: that one is known - orange */
    vr[1] = "voodoo-cleanroom 0.1.95";
    a[1] = hdr;
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 2, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_WARN);
    CHECK(strcmp(note, "\"force\" is set. C:\\Games\\Quake2\\retrogl.dll (0.1.95) does not "
                       "implement it: a game that loads it gets the default instead. ") == 0,
          "the listing build's note");
    /* both kinds at once: each list says its own, NOT first */
    a[2] = c92; nm[2] = "C:\\Games\\Quake3\\retrogl.dll"; vr[2] = "voodoo-cleanroom 0.1.92";
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 3, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_WARN);
    CHECK(strcmp(note, "\"force\" is set. C:\\Games\\Quake2\\retrogl.dll (0.1.95) does not "
                       "implement it: a game that loads it gets the default instead. "
                       "C:\\Games\\Quake3\\retrogl.dll (0.1.92) declares no values (an older "
                       "build): whether a game that loads it honours \"force\" cannot be told. ")
          == 0, "both kinds");
    /* several of one kind: plural, three named, the rest counted; an unread image
     * (NULL) is neither named nor counted */
    a[0] = c92; nm[0] = "A"; vr[0] = "voodoo-cleanroom 0.1.89";
    a[1] = c92; nm[1] = "B"; vr[1] = "voodoo-cleanroom 0.1.90";
    a[2] = NULL; nm[2] = "UNREAD"; vr[2] = "?";
    a[3] = c92; nm[3] = "C"; vr[3] = "voodoo-cleanroom 0.1.91";
    a[4] = c92; nm[4] = "D"; vr[4] = "voodoo-cleanroom 0.1.92";
    a[5] = c93; nm[5] = "E"; vr[5] = "voodoo-cleanroom 0.1.93";
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 6, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_INFO);
    CHECK(strcmp(note, "\"force\" is set. A (0.1.89), B (0.1.90), C (0.1.91) and 1 more declare "
                       "no values (older builds): whether a game that loads one of them honours "
                       "\"force\" cannot be told. ") == 0, "plural, counted");
    a[0] = a[1] = a[3] = a[4] = hdr;
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 6, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_WARN);
    CHECK(strstr(note, "and 1 more do not implement it: a game that loads one of them gets the "
                       "default instead. ") != NULL, "plural NOT");
    /* every read image declares it: nothing to say */
    a[0] = c93;
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 1, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_NONE);
    CHECK(note[0] == 0, "a note where nothing lacks it");
    /* nothing read at all (no image, or every one unreadable): orange, as 2.4.0 */
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 0, NULL, NULL, NULL, "OpenGL driver"),
               CTL_NOTE_WARN);
    CHECK(strcmp(note, "\"force\" is set, but no OpenGL driver could be read, so nothing shows "
                       "it is implemented. ") == 0, "nothing read");
    a[0] = NULL;
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 1, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_WARN);
    /* the Glide images: the deployed 104fa84 (ours, no list) cannot be judged */
    a[0] = g104; nm[0] = "C:\\WINDOWS\\system32\\glide3x.dll"; vr[0] = "our h5 Glide";
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, qx, 1, a, nm, vr, "Glide"), CTL_NOTE_INFO);
    CHECK(strstr(note, "glide3x.dll (our h5 Glide) declares no values") != NULL &&
          !strstr(note, "gets the default"), "the Glide image without a list");
    /* an ungated or default choice, or no choice: nothing */
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, ctl_choice_for(ctl_row_by_id(
                   CTL_ID_GL_TEXCOMPRESS), "0"), 1, a, nm, vr, "x"), CTL_NOTE_NONE);
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, NULL, 1, a, nm, vr, "x"), CTL_NOTE_NONE);
    /* a small buffer is cut and terminated, never overrun */
    memset(tiny, 'Z', sizeof tiny);
    a[0] = c92;
    CHECK_EQ_I(ctl_gated_note(tiny, 16, force, 1, a, nm, vr, "OpenGL driver"), CTL_NOTE_INFO);
    CHECK(strlen(tiny) == 15 && tiny[16] == 'Z', "the note overran its buffer");
    /* the version shortened as the panel prints it */
    CHECK(strcmp(ctl_short_ver("voodoo-cleanroom 0.1.86"), "0.1.86") == 0 &&
          strcmp(ctl_short_ver("not ours"), "not ours") == 0 && ctl_short_ver(NULL)[0] == 0,
          "ctl_short_ver");
}

/* Review of 2.4.0 (3dfxctl.c apply_all, the AA tab): the AA quality rows -
 * FX_GLIDE_AA_FILTER, _AA_LOD_BIAS, _AA8_ROOKS - went through the plain write path:
 * listed and written with neither the "Allow EXPERIMENTAL anti-aliasing modes"
 * checkbox nor the AA confirmation the AA modes need, although any written value
 * arms our Glide's filter hooks (hwcaaf.c hwcAafOn) and a filter makes it write
 * slave-chip scaler and vidProc registers at the next AA open - never run on this
 * board. And "Disarm AA now" left them in the key, so they acted again with the
 * next AA mode. Now they are CTL_F_AA_QUALITY rows: their values are listed only
 * while experimental AA is allowed (ctl_choice_listed), a new one needs the AA
 * confirmation (ctl_aa_quality_needs_consent; the combo asks, Apply refuses
 * without it), and Disarm removes them. Removing one never needs anything. */
TEST(t_the_aa_quality_rows_are_listed_and_written_only_with_the_aa_confirmation)
{
    static const int aaq[] = { CTL_ID_AA_FILTER, CTL_ID_AA_LODBIAS, CTL_ID_AA8_ROOKS };
    const ctl_row *r, *aaf = ctl_row_by_id(CTL_ID_AA_FILTER), *osd = ctl_row_by_id(CTL_ID_OSD);
    const ctl_choice *qx = ctl_choice_for(aaf, "qx_sharp"), *stock = ctl_choice_for(aaf, NULL);
    unsigned k;
    int p, nflag = 0;
    /* exactly the three AA quality rows carry the flag */
    for (r = ctl_rows; r->name; r++)
        if (r->flags & CTL_F_AA_QUALITY) {
            nflag++;
            CHECK(r->id == CTL_ID_AA_FILTER || r->id == CTL_ID_AA_LODBIAS ||
                  r->id == CTL_ID_AA8_ROOKS, "a row that is no AA quality row carries the flag");
            CHECK_EQ_I(r->tab, CTL_TAB_AA);
            CHECK(strstr(r->help, "Allow EXPERIMENTAL anti-aliasing modes") &&
                  strstr(r->help, "Disarm AA now"), "an AA quality row's help hides the gate");
        }
    CHECK_EQ_I(nflag, 3);
    /* listed: an offered value only while experimental AA is allowed; the default always */
    CHECK(!ctl_choice_listed(aaf, qx, CTL_CS_ALL, 0), "Quincunx listed without the AA checkbox");
    CHECK(ctl_choice_listed(aaf, qx, CTL_CS_ALL, 1), "Quincunx not listed with it");
    CHECK(ctl_choice_listed(aaf, qx, CTL_CS_SOME, 1), "SOME is offered");
    CHECK(!ctl_choice_listed(aaf, qx, CTL_CS_NONE, 1) && !ctl_choice_listed(aaf, qx, CTL_CS_UNKNOWN, 1),
          "an unoffered value listed because AA is allowed");
    CHECK(ctl_choice_listed(aaf, stock, CTL_CS_UNGATED, 0), "the default (removal) hidden");
    for (k = 0; k < sizeof aaq / sizeof aaq[0]; k++) {
        const ctl_choice *c;
        r = ctl_row_by_id(aaq[k]);
        for (c = r->choices; c->label; c++)
            CHECK(ctl_choice_listed(r, c, CTL_CS_ALL, 0) == (c->value == NULL),
                  "an AA quality value listed without the AA checkbox");
    }
    /* every other row is as before: the OSD (gated, not AA) is listed either way */
    CHECK(ctl_choice_listed(osd, ctl_choice_for(osd, "fps"), CTL_CS_ALL, 0), "the OSD gated by AA");
    CHECK(!ctl_choice_listed(osd, ctl_choice_for(osd, "fps"), CTL_CS_NONE, 1), "the OSD offered");
    CHECK(ctl_choice_listed(ctl_row_by_id(CTL_ID_VSYNC), ctl_row_by_id(CTL_ID_VSYNC)->choices,
                            CTL_CS_UNGATED, 0), "vsync gated by AA");
    /* the confirmation: a NEW non-default value only */
    CHECK(ctl_aa_quality_needs_consent(aaf, 0, NULL, "qx_sharp"), "a first filter without asking");
    CHECK(ctl_aa_quality_needs_consent(aaf, 1, "qx_sharp", "qx_smooth"), "another filter");
    CHECK(!ctl_aa_quality_needs_consent(aaf, 1, "qx_sharp", "qx_sharp"), "keeping one asks");
    CHECK(!ctl_aa_quality_needs_consent(aaf, 1, "qx_sharp", NULL), "removing one asks");
    CHECK(!ctl_aa_quality_needs_consent(aaf, 0, NULL, NULL), "the default asks");
    CHECK(ctl_aa_quality_needs_consent(ctl_row_by_id(CTL_ID_AA8_ROOKS), 0, NULL, "1") &&
          ctl_aa_quality_needs_consent(ctl_row_by_id(CTL_ID_AA_LODBIAS), 0, NULL, "auto"),
          "rooks / the AA LOD bias without asking");
    CHECK(!ctl_aa_quality_needs_consent(osd, 0, NULL, "fps"), "the OSD asks for AA consent");
    CHECK(!ctl_aa_quality_needs_consent(NULL, 0, NULL, "1"), "no row");
    /* no preset ever writes one: quality and speed keep, Driver defaults removes */
    for (k = 0; k < sizeof aaq / sizeof aaq[0]; k++)
        for (p = 0; p < CTL_NPRESETS; p++) {
            const char *v = "x";
            char buf[8];
            int got = ctl_preset_value(p, aaq[k], 4, &v, buf, sizeof buf);
            CHECK(got == CTL_PRESET_KEEP || (got == CTL_PRESET_SET && v == CTL_ABSENT),
                  "a preset writes an AA quality value");
            if (got == CTL_PRESET_SET)
                CHECK(!ctl_aa_quality_needs_consent(ctl_row_by_id(aaq[k]), 1, "qx_sharp", v),
                      "a preset's value needs the AA confirmation");
        }
}

/* Review of 2.4.0 (3dfxctl.c scan_game_glides): only <games>\<title>\glide3x.dll was
 * judged, while a game loads glide3x.dll from its EXE's folder - Serious Sam's Bin\,
 * where v56k_bench stages our Glide (tests/python/test_3dfxctl_panel.py holds every
 * staging place to this list). */
TEST(t_a_games_own_glide_is_looked_for_where_its_exe_is)
{
    unsigned n = 0;
    while (ctl_game_dll_subdirs[n])
        n++;
    CHECK_EQ_U(n, 3u);
    CHECK(n > 0 && strcmp(ctl_game_dll_subdirs[0], "") == 0, "the game folder itself first");
    CHECK(n > 1 && strcmp(ctl_game_dll_subdirs[1], "\\Bin") == 0, "Serious Sam's Bin");
    CHECK(n > 2 && strcmp(ctl_game_dll_subdirs[2], "\\System") == 0, "the Unreal engine's System");
}

/* Audit finding (2.3.0 ctl_logic.h, the Real 16-bit colour row): its label and
 * help said "a real 16-bit buffer on a 16-bit desktop", but fxcolor16.h follows the
 * display mode the GAME runs in, and only through the ICD's own
 * wglChoosePixelFormat - DOOM 3, CS 1.6, UT99 and ioquake3 reach the ICD through
 * Windows' opengl32 and Quake III picks its own format, so for them the Maximum
 * speed preset's "On" does nothing. */
TEST(t_the_real_16_bit_colour_row_says_what_it_does)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_COLOR16);
    const ctl_choice *c;
    CHECK(strstr(r->help, "display mode the game runs in") != NULL, "help: the game's mode");
    CHECK(strstr(r->help, "opengl32") && strstr(r->help, "DOOM 3"),
          "help: a game through Windows' opengl32 is not affected");
    CHECK(strstr(r->help, "picks its format itself") != NULL, "help: Quake III picks its own");
    CHECK(strstr(r->help, "no stencil") != NULL, "help: a 16-bit context has no stencil");
    CHECK(strstr(r->help, "gl_driver retrogl") != NULL, "help: who IS affected");
    CHECK(!strstr(r->help, "16-bit desktop"), "help: still tied to a 16-bit desktop");
    for (c = r->choices; c->label; c++)
        CHECK(!strstr(c->label, "16-bit desktop"), "a label still says 16-bit desktop");
    CHECK(strstr(r->choices[1].label, "game's display mode") != NULL, "On: the game's mode");
    /* Force's label no longer says "every texture" (alpha/luminance, updated ones stay) */
    c = ctl_choice_for(ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS), "force");
    CHECK(c && !strstr(c->label, "every texture"), "Force: every texture");
}

/* The 2.4.0 rows: each where its reader reads it, each value gated on its marker. */
TEST(t_the_2_4_0_rows_are_where_their_readers_read_them)
{
    static const int glide[] = { CTL_ID_OSD, CTL_ID_OSD_KEY, CTL_ID_OSD_POS, CTL_ID_AA_FILTER,
                                 CTL_ID_AA_LODBIAS, CTL_ID_AA8_ROOKS };
    static const char *const gname[] = { "FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS",
                                         "FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS",
                                         "FX_GLIDE_AA8_ROOKS" };
    const ctl_row *r;
    const ctl_choice *c;
    unsigned k;
    for (k = 0; k < sizeof glide / sizeof glide[0]; k++) {
        r = ctl_row_by_id(glide[k]);
        CHECK(r != NULL, "a 2.4.0 Glide row is missing");
        if (!r)
            continue;
        CHECK(strcmp(r->name, gname[k]) == 0, "a 2.4.0 Glide row's name");
        CHECK_EQ_I((int)r->lanes, CTL_LANE_VCR);
        CHECK_EQ_I(r->store, CTL_ST_GLIDE);         /* hwcGetenv: the env, HKCU, HKLM glide key */
        CHECK_EQ_I(r->when, CTL_WHEN_LAUNCH);
        /* 2.4.1: the AA quality rows arm a never-run AA path (CTL_F_AA_QUALITY) */
        CHECK_EQ_U(r->flags, CTL_F_R_GLIDE | CTL_F_EXPERIMENTAL | (k < 3 ? 0u : CTL_F_AA_QUALITY));
        CHECK_EQ_I(r->kind, CTL_K_CHOICE);
        CHECK_EQ_I(r->tab, k < 3 ? CTL_TAB_3D : CTL_TAB_AA);
        CHECK(strstr(r->group, "(experimental)") != NULL, "an experimental group says so");
        CHECK(r->choices[0].value == NULL && r->choices[0].cap == NULL, "the default is absent");
        for (c = r->choices + 1; c->label; c++)
            CHECK(c->cap && ctl_cap_reader(c->cap) == CTL_RD_GLIDE, "an ungated 2.4.0 Glide value");
        CHECK(!ctl_icd_only(r), "a Glide row judged against the ICD");
    }
    /* 2.4.4: the overlay ran on .124 (Glide 094 round 2, perf_1216/glide094): its help
     * says what it cost there, and no longer that it never ran */
    CHECK(strstr(ctl_row_by_id(CTL_ID_OSD)->help, "Run on this board (Glide 094, "
                  "perf_1216/glide094): the frame rate cost nothing measurable in Quake III "
                  "and 0.4 % in Quake II, Full 1.4 % and 2.1 %") != NULL,
          "the OSD's help hides its measured cost");
    CHECK(!help_says(ctl_row_by_id(CTL_ID_OSD)->help, "not yet run"),
          "the OSD's help still says it never ran");
    CHECK(help_says(ctl_row_by_id(CTL_ID_OSD)->help, "in the games' own screenshots"),
          "the OSD's help: the panel is in the engines' screenshots");
    /* (2.4.5: the AA filter ran - section 13 pins what its help says) */
    /* the AA filter needs 4x AA on four chips or 2x on two (r08; h5aafilter.h) */
    r = ctl_row_by_id(CTL_ID_AA_FILTER);
    CHECK(strstr(r->help, "4x AA on four chips") && strstr(r->help, "2x AA on two"),
          "the AA filter's help: which AA it needs");
    /* any value of the three arms the filter hooks (hwcaaf.c hwcAafOn): the panel
     * writes only the filters themselves, never "stock"/"0" */
    for (c = r->choices + 1; c->label; c++)
        CHECK(strcmp(c->value, "qx_sharp") == 0 || strcmp(c->value, "qx_smooth") == 0,
              "the AA filter row writes a value that only arms the hooks");
    /* hotkeys: Windows virtual-key codes, decimal, 1..254 (gosd_parse_key) */
    for (c = ctl_row_by_id(CTL_ID_OSD_KEY)->choices + 1; c->label; c++) {
        long vk = strtol(c->value, NULL, 10);
        CHECK(vk >= 1 && vk <= 254, "a hotkey that is no virtual-key code");
    }
    CHECK(strcmp(ctl_choice_for(ctl_row_by_id(CTL_ID_OSD_KEY), "145")->label, "Scroll Lock") == 0,
          "VK_SCROLL is 145");
    CHECK(strcmp(ctl_choice_for(ctl_row_by_id(CTL_ID_OSD_KEY), "122")->label, "F11") == 0,
          "VK_F11 is 122");
    CHECK(strcmp(ctl_choice_for(ctl_row_by_id(CTL_ID_OSD_KEY), "19")->label, "Pause") == 0,
          "VK_PAUSE is 19");
    /* the AA LOD values: auto, or quarter steps in [-2, 0] (h5AafLodParse clamps) */
    for (c = ctl_row_by_id(CTL_ID_AA_LODBIAS)->choices + 1; c->label; c++) {
        float f = 0;
        if (strcmp(c->value, "auto") == 0)
            continue;
        CHECK(ctl_parse_float(c->value, &f) && f >= -2.0f && f < 0.0f, "an AA LOD out of range");
        CHECK((long)(f * 4.0f) == f * 4.0f, "an AA LOD that is no quarter step");
    }
    /* a dropped DOT3/cube draw is not free: 0.1.93 set up and downloaded its textures
     * before the drop (the 0.1.93 audit's "reuse" group, fork 6caafb4) - no help may
     * claim it costs no CPU (tests/python/test_icd_audit_reuse_source.py, that branch,
     * pins the same words) */
    for (r = ctl_rows; r->name; r++)
        CHECK(!strstr(r->help, "costs no CPU time") && !strstr(r->help, "before any CPU work"),
              "a help claims a dropped draw costs no CPU");
    CHECK(strstr(ctl_row_by_id(CTL_ID_GL_CUBEMAP)->help, "it is dropped before it is transformed.")
          != NULL, "the cube map help: where the drop happens");
    CHECK(strstr(ctl_row_by_id(CTL_ID_GL_DOT3)->help,
                 "Skip drops the bump pass before it is transformed or drawn") != NULL,
          "the DOT3 help: where the drop happens");
    /* ICD 0.1.94: the cube map row's face mode, and transformed-vertex reuse */
    c = ctl_choice_for(ctl_row_by_id(CTL_ID_GL_CUBEMAP), "face");
    CHECK(c && c->cap && strcmp(c->cap, "RETROGL_CAP:RETROGL_CUBEMAP=face") == 0, "face mode");
    r = ctl_row_by_id(CTL_ID_GL_TNLREUSE);
    CHECK(r && strcmp(r->name, "RETROGL_TNL_REUSE") == 0, "the reuse row");
    if (r) {
        CHECK_EQ_I(r->store, CTL_ST_ENV);           /* the ICD's getenv() only */
        CHECK_EQ_I(r->when, CTL_WHEN_EXPLORER);
        CHECK_EQ_U(r->flags, CTL_F_R_ICD | CTL_F_EXPERIMENTAL);
        CHECK_EQ_I(r->tab, CTL_TAB_GL);
        CHECK(r->choices[0].value == NULL, "reuse: the default is absent (off)");
        CHECK(ctl_choice_for(r, "doom3") && ctl_choice_for(r, "1"), "reuse: doom3 and 1");
        CHECK(ctl_choice_for(r, "0") == NULL, "reuse: an explicit 0 beside the absent off");
        /* measured on .124 (perf_1216/tnlreuse, 2026-12-16): no gain - the help says so
         * and that it stays off, never the 0.1.94 design note's estimate */
        CHECK(strstr(r->help, "perf_1216/tnlreuse") && strstr(r->help, "no gain"),
              "reuse: its help hides the measured result");
        CHECK(!strstr(r->help, "+1.5"), "reuse: its help quotes the estimate the A/B refuted");
        /* 2.4.4: it keys buffer-object vertices only, and ICD 0.1.95 withholds them from
         * DOOM 3 by default (RETROGL_VBO) - the help says so */
        CHECK(strstr(r->help, "Under ICD 0.1.95's default DOOM 3 has no vertex buffers "
                              "(Vertex buffers, below): nothing to key.") != NULL,
              "reuse: its help hides that 0.1.95's default leaves it nothing in DOOM 3");
    }
    /* new ids go last, our lane's range */
    CHECK(CTL_ID_GL_TNLREUSE == CTL_ID_GL_TNLCOMPACT + 1 && CTL_ID_AA8_ROOKS < CTL_ID_V_CLOCK,
          "the 2.4.0 ids");
}

/* ---- 10. panel 2.4.2 (the review of 2.4.1) ------------------------------------------- */

/* an r10-shaped ICD: it reads RETROGL_TEXCOMPRESS and RETROGL_CUBEMAP (getenv literals)
 * and lists its values - Force, the cube map's Off, no "face" (0.1.94's) */
static const char img_r10cube[] =
    "MZ\x90\0RETROGL_TEXCOMPRESS\0RETROGL_CUBEMAP\0RETROGL_CAPS 1\0"
    "RETROGL_CAP:RETROGL_TEXCOMPRESS=0\0RETROGL_CAP:RETROGL_TEXCOMPRESS=game\0"
    "RETROGL_CAP:RETROGL_TEXCOMPRESS=force\0RETROGL_DEFAULT:RETROGL_TEXCOMPRESS=game\0"
    "RETROGL_CAP:RETROGL_CUBEMAP=0\0RETROGL_DEFAULT:RETROGL_CUBEMAP=skip\0"
    "[voodoo-cleanroom 0.1.93]\0tail";

/* Review of 2.4.1 (3dfxctl.c reader_images; reproduced with the 2.4.1 exe under Wine:
 * system r10, C:\Games\Quake2\retrogl.dll 0.1.86, C:\Games\Quake3\retrogl.dll r8,
 * RETROGL_TEXCOMPRESS=force and RETROGL_CUBEMAP=face stored). A game-local copy the
 * NAME check had proved does not read the row still counted with its own capability
 * list - empty before 0.1.93, so "declares no values": the row note said "does not
 * read RETROGL_TEXCOMPRESS" and then "whether a game that loads it honours "force"
 * cannot be told" of the SAME copy, Apply printed both [WARN]s, and a cube "face" that
 * every ICD reading the row lists its values without read UNKNOWN - "the installed
 * OpenGL driver declares no values (an older build) or could not be read" beside a
 * system ICD that lists its values - instead of NONE. Now such an image counts as a
 * listed EMPTY list (ctl_image_caps) and the value note leaves it to the name note
 * (ctl_image_named / ctl_images_drop_named). */
TEST(t_an_icd_that_does_not_read_the_row_does_not_implement_its_values)
{
    char c10[CTL_CAPS_MAX], c86[CTL_CAPS_MAX], note[700];
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS), *cube = ctl_row_by_id(CTL_ID_GL_CUBEMAP);
    const ctl_row *vs = ctl_row_by_id(CTL_ID_VSYNC), *aaf = ctl_row_by_id(CTL_ID_AA_FILTER);
    const ctl_choice *force = ctl_choice_for(tc, "force"), *face = ctl_choice_for(cube, "face");
    unsigned long n10 = sizeof img_r10cube - 1, n86 = sizeof img_0186 - 1;
    const char *a[3], *old[3], *nm[3], *vr[3];
    unsigned char named[3];
    int tc10, cube10, tc86, cube86, m;
    CHECK_EQ_I(ctl_caps_collect(img_r10cube, n10, c10, sizeof c10), 7);
    CHECK_EQ_I(ctl_caps_collect(img_0186, n86, c86, sizeof c86), 0);
    tc10 = ctl_icd_names(tc, img_r10cube, n10);
    cube10 = ctl_icd_names(cube, img_r10cube, n10);
    tc86 = ctl_icd_names(tc, img_0186, n86);
    cube86 = ctl_icd_names(cube, img_0186, n86);
    CHECK(tc10 && cube10 && !tc86 && !cube86, "the name check of the two images");
    /* the rule */
    CHECK(ctl_image_caps(tc, CTL_RD_ICD, 1, 1, c10) == c10, "a reader's own list taken away");
    CHECK(ctl_image_caps(tc, CTL_RD_ICD, 1, 0, c86) == ctl_caps_empty(CTL_RD_ICD),
          "an ICD without the row's name kept its own (unlisted) list");
    CHECK(ctl_caps_listed(ctl_caps_empty(CTL_RD_ICD), CTL_RD_ICD) &&
          ctl_caps_listed(ctl_caps_empty(CTL_RD_GLIDE), CTL_RD_GLIDE) &&
          ctl_caps_empty(CTL_RD_NONE) == NULL, "the empty lists are listed");
    CHECK(!ctl_caps_listed(ctl_caps_empty(CTL_RD_ICD), CTL_RD_GLIDE), "an ICD list for Glide");
    CHECK(ctl_image_caps(tc, CTL_RD_ICD, 0, 1, c10) == ctl_caps_empty(CTL_RD_ICD),
          "an ICD that is not ours offered a value");
    CHECK(ctl_image_caps(tc, CTL_RD_ICD, 1, 0, NULL) == NULL, "an unread image turned read");
    CHECK(ctl_image_caps(vs, CTL_RD_ICD, 1, 0, c86) == c86,
          "a row Glide reads too judged by the ICD's name");
    CHECK(ctl_image_caps(aaf, CTL_RD_GLIDE, 1, 0, c86) == c86, "a Glide image judged by a name");
    CHECK(ctl_image_caps(aaf, CTL_RD_GLIDE, 0, 1, c86) == ctl_caps_empty(CTL_RD_GLIDE),
          "a Glide that is not ours offered a value");
    CHECK(ctl_image_named(tc, CTL_RD_ICD, 0) && !ctl_image_named(tc, CTL_RD_ICD, 1) &&
          !ctl_image_named(vs, CTL_RD_ICD, 0) && !ctl_image_named(aaf, CTL_RD_GLIDE, 0) &&
          !ctl_image_named(NULL, CTL_RD_ICD, 0), "ctl_image_named");
    nm[0] = "C:\\WINDOWS\\system32\\retroicd.dll"; vr[0] = "voodoo-cleanroom 0.1.93";
    nm[1] = "C:\\Games\\Quake2\\retrogl.dll";       vr[1] = "voodoo-cleanroom 0.1.86";
    nm[2] = "C:\\Games\\Quake3\\retrogl.dll";       vr[2] = "voodoo-cleanroom 0.1.93";
    /* the cube's "face": what 2.4.1 handed ctl_choice_state, and what 2.4.2 hands it */
    old[0] = c10; old[1] = c86; old[2] = c10;
    CHECK_EQ_I(ctl_choice_state(face, 3, old), CTL_CS_UNKNOWN);      /* the 2.4.1 verdict */
    a[0] = ctl_image_caps(cube, CTL_RD_ICD, 1, cube10, c10);
    a[1] = ctl_image_caps(cube, CTL_RD_ICD, 1, cube86, c86);
    a[2] = ctl_image_caps(cube, CTL_RD_ICD, 1, cube10, c10);
    CHECK_EQ_I(ctl_choice_state(face, 3, a), CTL_CS_NONE);
    /* the cube's Off (gated too): every image that reads the row lists it, the 0.1.86
     * copy does not read the row - offered where it is read (SOME), never "all" */
    CHECK_EQ_I(ctl_choice_state(ctl_choice_for(cube, "0"), 3, a), CTL_CS_SOME);
    /* a stored "face": the value note names the two images that list their values and
     * lack it; the 0.1.86 copy is the name note's ("does not read RETROGL_CUBEMAP") */
    named[0] = (unsigned char)ctl_image_named(cube, CTL_RD_ICD, cube10);
    named[1] = (unsigned char)ctl_image_named(cube, CTL_RD_ICD, cube86);
    named[2] = (unsigned char)ctl_image_named(cube, CTL_RD_ICD, cube10);
    CHECK(!named[0] && named[1] && !named[2], "named");
    m = ctl_images_drop_named(3, a, nm, vr, named);
    CHECK_EQ_I(m, 2);
    CHECK(strcmp(nm[0], "C:\\WINDOWS\\system32\\retroicd.dll") == 0 &&
          strcmp(nm[1], "C:\\Games\\Quake3\\retrogl.dll") == 0 && a[1] == c10 &&
          strcmp(vr[1], "voodoo-cleanroom 0.1.93") == 0, "the order kept, the arrays together");
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, face, m, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_WARN);
    CHECK(strstr(note, "retroicd.dll (0.1.93), C:\\Games\\Quake3\\retrogl.dll (0.1.93) do not "
                       "implement it") != NULL && !strstr(note, "Quake2") &&
          !strstr(note, "cannot be told"), "the face note");
    /* a stored Force: the system ICD and the r8 copy declare it, the 0.1.86 copy does not
     * read the row. 2.4.1 said "cannot be told" of that copy - now nothing is left to say
     * beyond the name note, and the value stays offered (SOME) */
    old[0] = c10; old[1] = c86; old[2] = c10;
    nm[0] = "S"; nm[1] = "Q2"; nm[2] = "Q3";
    vr[0] = vr[2] = "voodoo-cleanroom 0.1.93"; vr[1] = "voodoo-cleanroom 0.1.86";
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, 3, old, nm, vr, "OpenGL driver"),
               CTL_NOTE_INFO);
    CHECK(strstr(note, "Q2 (0.1.86) declares no values") && strstr(note, "cannot be told"),
          "the 2.4.1 note (the contradiction the review saw)");
    a[0] = ctl_image_caps(tc, CTL_RD_ICD, 1, tc10, c10);
    a[1] = ctl_image_caps(tc, CTL_RD_ICD, 1, tc86, c86);
    a[2] = ctl_image_caps(tc, CTL_RD_ICD, 1, tc10, c10);
    CHECK_EQ_I(ctl_choice_state(force, 3, a), CTL_CS_SOME);
    named[0] = (unsigned char)ctl_image_named(tc, CTL_RD_ICD, tc10);
    named[1] = (unsigned char)ctl_image_named(tc, CTL_RD_ICD, tc86);
    named[2] = (unsigned char)ctl_image_named(tc, CTL_RD_ICD, tc10);
    m = ctl_images_drop_named(3, a, nm, vr, named);
    CHECK_EQ_I(m, 2);
    CHECK_EQ_I(ctl_gated_note(note, sizeof note, force, m, a, nm, vr, "OpenGL driver"),
               CTL_NOTE_NONE);
    CHECK(note[0] == 0, "a value note beside the name note");
    /* the preset gate sees the same lists: Force offered (SOME), "face" not (NONE) */
    {
        const char *b[3], *bc[3];
        b[0] = b[2] = ctl_image_caps(tc, CTL_RD_ICD, 1, tc10, c10);
        b[1] = ctl_image_caps(tc, CTL_RD_ICD, 1, tc86, c86);
        bc[0] = bc[2] = ctl_image_caps(cube, CTL_RD_ICD, 1, cube10, c10);
        bc[1] = ctl_image_caps(cube, CTL_RD_ICD, 1, cube86, c86);
        CHECK(ctl_preset_offered(tc, "force", 3, b) != CTL_ABSENT, "the preset gate: Force");
        CHECK(ctl_preset_offered(cube, "face", 3, bc) == CTL_ABSENT, "the preset gate: face");
        /* NULL named: nothing dropped */
        CHECK_EQ_I(ctl_images_drop_named(3, b, nm, vr, NULL), 3);
    }
}

/* Review of 2.4.1: since 2.4.0 Maximum speed asks for Force, and where an installed ICD
 * declares it (.124's 0.1.93 r10 does) the preset turns on lossy FXT1 storage of every
 * OpenGL game's plain textures - DOOM 3, CS, UT99 never measured with it - while its
 * button says "no vsync, deeper frame queue". The status line now says it. */
TEST(t_maximum_speed_says_it_forces_fxt1_compression)
{
    const ctl_row *tc = ctl_row_by_id(CTL_ID_GL_TEXCOMPRESS);
    const char *say = ctl_preset_says(CTL_PRESET_SPEED, tc, "force");
    char buf[8];
    const char *v = "x";
    CHECK(say && strstr(say, "FXT1") && strstr(say, "every OpenGL game") &&
          strstr(say, "DOOM 3") && strstr(say, "not measured"), "Maximum speed's Force unsaid");
    /* the value the preset really fills in, end to end: Force where it is offered */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_SPEED, CTL_ID_GL_TEXCOMPRESS, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(ctl_preset_says(CTL_PRESET_SPEED, tc, v) != NULL, "the preset's own value unsaid");
    /* gated away (no ICD declares it: the default) - nothing to say */
    CHECK(ctl_preset_says(CTL_PRESET_SPEED, tc, CTL_ABSENT) == NULL, "said for the default");
    CHECK(ctl_preset_says(CTL_PRESET_SPEED, tc, "0") == NULL, "said for Off");
    CHECK(ctl_preset_says(CTL_PRESET_QUALITY, tc, "force") == NULL, "said by another preset");
    CHECK(ctl_preset_says(CTL_PRESET_SPEED, ctl_row_by_id(CTL_ID_VSYNC), "force") == NULL,
          "said for another row");
    CHECK(ctl_preset_says(CTL_PRESET_SPEED, NULL, "force") == NULL, "NULL row");
}

/* ---- 11. panel 2.4.3 (the cube map help once face mode had run) ------------------------- */

/* strstr that ignores case (ASCII): a claim the help must not make is caught at the start of
 * a sentence too */
static int help_says(const char *help, const char *phrase)
{
    size_t i, n = strlen(phrase);
    for (; *help; help++) {
        for (i = 0; i < n && help[i] &&
                    tolower((unsigned char)help[i]) == tolower((unsigned char)phrase[i]); i++)
            ;
        if (i == n)
            return 1;
    }
    return 0;
}

/* ICD 0.1.94 on .124, 2026-12-16. voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094:
 * RETROGL_CUBEMAP=face drew 4,512 cube draws of DOOM 3's demo1 on the card with every drop
 * counter 0, at the default's 11.6 fps at 640x480. perf_1216/facesky (every 100th frame of
 * demo1, the defaults against face mode): demo1 has no sky; where face mode changes the
 * picture it is glass (frames 1400, 1500, 1700), and at 1700 a lighter band at the pane's
 * edge may be a cube-face boundary - not settled. 2.4.2's help still said "not yet run on
 * this board". What the help may NOT say: "all" the cube draws - the defaults count 4,752
 * dropped before T&L while face mode counts a draw at its render start, after T&L, so the
 * two counts are not of the same draws (what the 240 between them are: perf_1216/icd094's
 * README; the landing review took an "all" out of the README); that the picture has no
 * seams (the band); or that face mode is the default - no sky has been seen, and the table
 * keeps skip (absent) as the default. Those checks ignore case (the review of 2.4.3: a
 * claim that opens a sentence, "All 4,512 ..." or "Skies are drawn", passed them). */
TEST(t_the_cube_map_help_says_what_face_mode_did_on_this_board)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_CUBEMAP);
    const ctl_choice *face;
    const char *v;
    char buf[8];
    int p;
    CHECK(r && r->help && r->choices, "the cube map row");
    /* what ran, and where the numbers are */
    /* (2.4.6: face is DOOM 3's default since ICD 0.1.99, so the help names the mode it is
     * compared with - skip - where it said "the default") */
    CHECK(strstr(r->help, "Face by face ran on this board") != NULL, "that it ran");
    CHECK(strstr(r->help, "4,512 cube draws on the card, none dropped") != NULL, "what it drew");
    CHECK(strstr(r->help, "as fast as skip (perf_1216/icd094)") != NULL, "its speed");
    /* what the picture showed, and what it did not settle */
    CHECK(strstr(r->help, "adds glass reflections skip leaves out (perf_1216/facesky)")
          != NULL, "what face mode adds");
    /* 2.4.4: the sky, seen at the viewpoints found from the map data (perf_1217/d3sky) -
     * FOUR, the viewpoints with a skip frame to compare (delta1_a has none) */
    CHECK(strstr(r->help, "at four sky viewpoints, the sky skip leaves black "
                          "(perf_1217/d3sky)") != NULL, "the sky it drew");
    /* (2.4.5: the band settled - section 13 pins what replaced 2.4.4's sentence) */
    CHECK(!help_says(r->help, "no sky has been seen") && !help_says(r->help, "demo1 has none"),
          "2.4.3's \"no sky\" after the sky was seen");
    CHECK(!help_says(r->help, "five sky viewpoints") && !help_says(r->help, "every sky") &&
          !help_says(r->help, "all the sky") && !help_says(r->help, "the whole sky"),
          "a sky claim the frames do not show (hell1: 55 % and 39 % of the sky pixels)");
    /* 2.4.2's words are gone, and nothing claims more than the runs (in any case) */
    CHECK(!help_says(r->help, "not yet run on this board"), "2.4.2's \"not yet run\"");
    CHECK(!help_says(r->help, "about a thousand triangles"), "2.4.2's design estimate");
    CHECK(!help_says(r->help, "all 4,512") && !help_says(r->help, "all 4512") &&
          !help_says(r->help, "every cube draw") && !help_says(r->help, "all cube draws") &&
          !help_says(r->help, "all the cube draws") && !help_says(r->help, "all its cube draws") &&
          !help_says(r->help, "all of its cube draws"), "an \"all\" the run does not show");
    CHECK(!help_says(r->help, "no visible seam") && !help_says(r->help, "no seams") &&
          !help_says(r->help, "seamless"), "a seam claim the band does not allow");
    CHECK(!help_says(r->help, "skies are drawn") && !help_says(r->help, "sky drawn"),
          "a sky claim without its viewpoints and evidence");
    /* the matcher itself: a capitalised claim is found, a near miss is not */
    CHECK(help_says("Seen. All 4,512 cube draws.", "all 4,512") &&
          help_says("SKIES ARE DRAWN", "skies are drawn") &&
          !help_says("a copy of every cube face", "every cube draw") &&
          !help_says("seam", "seamless"), "help_says ignores case and nothing else");
    /* ... and the table agrees: the default (absent) is the first choice - since 2.4.6 the
     * ICD's "doom3", face by face in DOOM 3 (section 14) - face mode a gated value no
     * preset writes */
    CHECK(r->choices[0].value == NULL && strstr(r->choices[0].label, "(default)") &&
          strstr(r->choices[0].label, "DOOM 3 draws skies/reflections face by face"),
          "the default choice");
    face = ctl_choice_for(r, "face");
    CHECK(face && face->cap && !strstr(face->label, "(default)"),
          "face for every process is not the default (DOOM 3's is)");
    for (p = 0; p < CTL_NPRESETS; p++) {
        v = "x";
        if (ctl_preset_value(p, CTL_ID_GL_CUBEMAP, 4, &v, buf, sizeof buf) == CTL_PRESET_SET)
            CHECK(v == CTL_ABSENT, "a preset writes a cube map value");
    }
}

/* ---- 12. every row's help fits its tooltip (the review of 2.4.3) ----------------------- */

/* A row's help is shown ONLY as its control's tooltip (3dfxctl.c tip_add: TTM_ADDTOOLA with
 * lpszText = the help). Wine's comctl32 copies a tool's text into a 1,024-WCHAR buffer
 * (tooltips.c, INFOTIPSIZE, the NUL included), so a help of 1,024 characters or more loses
 * its end in the tip and nothing says so. No XP tooltip has shown a help that long yet, so
 * DEPLOY.md's on-box step 2 holds the pointer on the LONGEST help and reads its last words:
 * 2.4.3's cube map help (982 characters) until 2.4.4, whose reuse help (1,008, the note
 * that ICD 0.1.95's default leaves it nothing to key in DOOM 3) is longer. This test pins
 * which row that is and how it ends; tests/python/test_3dfxctl_panel.py
 * ::test_the_on_box_tooltip_check_names_the_longest_help pins DEPLOY.md to the same row,
 * length and words. The help is ASCII, so its bytes are its characters. */
#define CTL_TIP_CHARS 1023
#define LONGEST_HELP_ID CTL_ID_GL_TNLREUSE
#define LONGEST_HELP_END "(Vertex buffers, below): nothing to key."
TEST(t_every_help_fits_its_tooltip)
{
    const ctl_row *r, *top = NULL;
    size_t n, longest = 0;
    int rows = 0;
    char msg[200];
    for (r = ctl_rows; r->name; r++) {
        rows++;
        if (!r->help)
            continue;
        n = strlen(r->help);
        if (n > longest) {
            longest = n;
            top = r;
        }
        if (n > CTL_TIP_CHARS) {
            snprintf(msg, sizeof msg, "the help of %s (\"%s\") is %u characters - the tooltip "
                     "shows %d", r->name[0] ? r->name : "(mode)", r->label ? r->label : "",
                     (unsigned)n, CTL_TIP_CHARS);
            CHECK(0, msg);
        }
    }
    CHECK(rows > 20 && longest > 0, "the table was not read");
    /* the row DEPLOY.md's on-box step 2 holds the pointer on is the longest, and its tip
     * ends with the words that step looks for */
    CHECK(top && top->id == LONGEST_HELP_ID, "the longest help is not the row DEPLOY.md's "
          "on-box step 2 checks on XP - update LONGEST_HELP_ID/_END and that step");
    r = ctl_row_by_id(LONGEST_HELP_ID);
    n = r && r->help ? strlen(r->help) : 0;
    CHECK(n > strlen(LONGEST_HELP_END) && n <= CTL_TIP_CHARS &&
          strcmp(r->help + n - strlen(LONGEST_HELP_END), LONGEST_HELP_END) == 0,
          "the longest help ends \"" LONGEST_HELP_END "\" inside the tooltip");
}

/* ---- 12. panel 2.4.4 (ICD 0.1.95's vertex buffers) -------------------------------------- */

/* ICD 0.1.95 (fork retro3dfx-095-vboguard d966fc8, tnl/t_vboguard.h tnlv_vbo_mode, its
 * fxcaps.h lines) and a 0.1.94-shaped image that reads the reuse switch but has no
 * RETROGL_VBO at all */
static const char img_095vbo[] =
    "MZ\x90\0RETROGL_TNL_REUSE\0RETROGL_VBO\0RETROGL_CAPS 1\0"
    "RETROGL_CAP:RETROGL_TNL_REUSE=0\0RETROGL_CAP:RETROGL_TNL_REUSE=doom3\0"
    "RETROGL_CAP:RETROGL_TNL_REUSE=1\0RETROGL_DEFAULT:RETROGL_TNL_REUSE=0\0"
    "RETROGL_CAP:RETROGL_VBO=0\0RETROGL_CAP:RETROGL_VBO=doom3\0RETROGL_CAP:RETROGL_VBO=1\0"
    "RETROGL_DEFAULT:RETROGL_VBO=doom3\0[voodoo-cleanroom 0.1.95]\0tail";
static const char img_094vbo[] =
    "MZ\x90\0RETROGL_TNL_REUSE\0RETROGL_CAPS 1\0"
    "RETROGL_CAP:RETROGL_TNL_REUSE=0\0RETROGL_CAP:RETROGL_TNL_REUSE=doom3\0"
    "RETROGL_CAP:RETROGL_TNL_REUSE=1\0RETROGL_DEFAULT:RETROGL_TNL_REUSE=0\0"
    "[voodoo-cleanroom 0.1.94]\0tail";

/* Run on .124 (perf_1217/d3sky, 2026-12-17, cfg 5): with "1" the guard gave 10,850 DOOM 3
 * draws their current colour, none dropped, and the terrain blends were still wrong; the
 * timedemo read 12.1 / 12.2 fps by default against 11.7 with "1" (round_095). */
TEST(t_the_vertex_buffer_row_offers_only_what_icd_0_1_95_declares)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_VBO);
    const ctl_choice *on, *off, *c;
    char c95[CTL_CAPS_MAX], c94[CTL_CAPS_MAX];
    const char *one[1], *both[2], *v;
    char buf[8];
    int p, n = 0;
    CHECK(r != NULL, "the vertex buffer row");
    if (!r)
        return;
    CHECK(strcmp(r->name, "RETROGL_VBO") == 0, "its name");
    CHECK_EQ_I((int)r->lanes, CTL_LANE_VCR);
    CHECK_EQ_I(r->tab, CTL_TAB_GL);
    CHECK_EQ_I(r->store, CTL_ST_ENV);                 /* the ICD's getenv() only */
    CHECK_EQ_I(r->when, CTL_WHEN_EXPLORER);
    CHECK_EQ_I(r->kind, CTL_K_CHOICE);
    CHECK_EQ_U(r->flags, CTL_F_R_ICD);               /* the default and "1" both ran on .124 */
    CHECK(ctl_icd_only(r), "a row only the ICD reads");
    /* absent = the ICD's own default (doom3), first; "1" and "0" each gated on its marker;
     * no explicit doom3 (the declared default is the absent choice, never written) */
    CHECK(r->choices[0].value == NULL && r->choices[0].cap == NULL &&
          strstr(r->choices[0].label, "(default)") && strstr(r->choices[0].label, "DOOM 3"),
          "the default is absent and says who goes without");
    on = ctl_choice_for(r, "1");
    off = ctl_choice_for(r, "0");
    CHECK(on && on->cap && strcmp(on->cap, "RETROGL_CAP:RETROGL_VBO=1") == 0, "the 1 marker");
    CHECK(off && off->cap && strcmp(off->cap, "RETROGL_CAP:RETROGL_VBO=0") == 0, "the 0 marker");
    CHECK(ctl_choice_for(r, "doom3") == NULL, "the declared default written as a value");
    for (c = r->choices; c->label; c++)
        n++;
    CHECK_EQ_I(n, 3);
    CHECK(on && help_says(on->label, "wrong"), "offering it to DOOM 3 hides the wrong blends");
    /* gated: offered where the 0.1.95 image declares it, NOT implemented on the 0.1.94 one
     * (a capability list without the value), and the 0.1.94 image does not read the row */
    CHECK(ctl_caps_collect(img_095vbo, sizeof img_095vbo - 1, c95, sizeof c95) == 9,
          "the 0.1.95 image's markers");
    CHECK(ctl_caps_collect(img_094vbo, sizeof img_094vbo - 1, c94, sizeof c94) == 5,
          "the 0.1.94 image's markers");
    one[0] = c95;
    CHECK_EQ_I(ctl_choice_state(on, 1, one), CTL_CS_ALL);
    CHECK_EQ_I(ctl_choice_state(off, 1, one), CTL_CS_ALL);
    one[0] = c94;
    CHECK_EQ_I(ctl_choice_state(on, 1, one), CTL_CS_NONE);
    CHECK(!ctl_choice_listed(r, on, ctl_choice_state(on, 1, one), 1), "listed for 0.1.94");
    both[0] = c95;
    both[1] = c94;
    CHECK_EQ_I(ctl_choice_state(on, 2, both), CTL_CS_SOME);
    CHECK(ctl_icd_names(r, img_095vbo, sizeof img_095vbo - 1), "0.1.95 reads RETROGL_VBO");
    CHECK(!ctl_icd_names(r, img_094vbo, sizeof img_094vbo - 1), "0.1.94 taken to read it");
    CHECK(ctl_icd_ignores(r, 1, ctl_icd_names(r, img_094vbo, sizeof img_094vbo - 1)),
          "0.1.94 not said to ignore the row");
    CHECK(strcmp(ctl_caps_default(c95, "RETROGL_VBO"), "doom3") == 0, "the declared default");
    /* the presets: Driver defaults deletes it, quality and speed leave it alone - neither
     * has a reason to change who gets vertex buffers */
    CHECK_EQ_I(ctl_preset_value(CTL_PRESET_DEFAULTS, CTL_ID_GL_VBO, 4, &v, buf, sizeof buf),
               CTL_PRESET_SET);
    CHECK(v == CTL_ABSENT, "Driver defaults keeps RETROGL_VBO");
    for (p = 0; p < CTL_NPRESETS; p++) {
        if (p == CTL_PRESET_DEFAULTS)
            continue;
        CHECK_EQ_I(ctl_preset_value(p, CTL_ID_GL_VBO, 4, &v, buf, sizeof buf), CTL_PRESET_KEEP);
    }
    /* the help says what ran and what it measured, and claims nothing more */
    CHECK(strstr(r->help, "GL_ARB_vertex_buffer_object") != NULL, "the extension");
    CHECK(strstr(r->help, "(10,850 draws on this board, none dropped), but the blends stay "
                          "wrong.") != NULL, "what the guard did with 1");
    CHECK(strstr(r->help, "Measured on this board (perf_1217/d3sky, DOOM 3 at 640x480 with "
                          "bump mapping): 12.1 and 12.2 fps by default, 11.7 offered.") != NULL,
          "the measured cost");
    CHECK(strstr(r->help, "ICD 0.1.95+.") != NULL, "the ICD it needs");
    CHECK(!help_says(r->help, "faster") && !help_says(r->help, "no cost") &&
          !help_says(r->help, "costs nothing") && !help_says(r->help, "right colours too"),
          "a claim the runs do not show");
    CHECK(!help_says(r->help, "every draw") && !help_says(r->help, "all draws"),
          "an \"all\" the guard's count does not show");
    /* new ids go last, our lane's range */
    CHECK(CTL_ID_GL_VBO == CTL_ID_AA8_ROOKS + 1 && CTL_ID_GL_VBO < CTL_ID_V_CLOCK, "the 2.4.4 id");
}

/* ---- 13. panel 2.4.5 (the AA quality rows ran; ICD 0.1.97 settled the band) ---------------------------------- */

/* perf_1216/quincunx (2026-12-16/17, Quake III demo four, four chips): the filter (rounds B2,
 * C2) against the control (A) at cfg 7: 25.3 / 32.8 fps at 1024x768x32, 57.5 / 60.4 at x16,
 * 46.7 / 46.7 at 800x600x32 - both filters to the tenth; LOD auto (D) against B2 -14 / -17 /
 * -12 %; 8-rooks (E) 12.9 at 8x = the published stock 8x row. Each help says what ran and
 * where the numbers are, never "not yet run", never the design's -2 to -4 % estimate - and
 * never that the picture is better: nobody has judged it on the CRT yet. */
TEST(t_the_aa_quality_helps_say_what_ran_on_this_board)
{
    static const int ids[] = { CTL_ID_AA_FILTER, CTL_ID_AA_LODBIAS, CTL_ID_AA8_ROOKS };
    const char *h;
    int i;
    for (i = 0; i < 3; i++) {
        h = ctl_row_by_id(ids[i])->help;
        CHECK(h && strstr(h, "perf_1216/quincunx") != NULL, "an AA quality help cites its run");
        CHECK(!help_says(h, "not yet run"), "an AA quality help still says it never ran");
        CHECK(!help_says(h, "looks better") && !help_says(h, "verified") &&
              !help_says(h, "judged better"), "a picture claim nobody has made at the CRT");
    }
    h = ctl_row_by_id(CTL_ID_AA_FILTER)->help;
    CHECK(strstr(h, "-23 % at 1024x768x32, -5 % at 1024x768x16, nothing at 800x600x32") != NULL,
          "the filter's measured cost");
    CHECK(!help_says(h, "-2 to -4 %") && !help_says(h, "estimated"), "the design's estimate");
    CHECK(strstr(h, "Its picture has not been judged yet.") != NULL, "the filter: picture open");
    CHECK(strstr(h, "4x AA on four chips") && strstr(h, "2x AA on two"), "which AA it needs");
    h = ctl_row_by_id(CTL_ID_AA_LODBIAS)->help;
    CHECK(strstr(h, "Automatic (-0.75) cost another 12 to 17 %") != NULL, "the bias's measured cost");
    h = ctl_row_by_id(CTL_ID_AA8_ROOKS)->help;
    CHECK(strstr(h, "Quake III at 8x read 12.9 fps, the stock 8x figure") != NULL, "8-rooks' run");
    CHECK(strstr(h, "Its picture has not been judged yet.") != NULL, "8-rooks: picture open");
}

/* 2.4.5: the cube map help after ICD 0.1.97 (perf_1217/d3ref, perf_1217/icd097): the band is
 * no longer "may be a seam", the cost is the measured one, and face mode is still not the
 * default - nor does the help claim the whole picture matches (a t offset is open) */
TEST(t_the_cube_map_help_says_what_0_1_97_settled)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_CUBEMAP);
    /* (2.4.6: "Not yet the default." gave way to section 14's sentence) */
    CHECK(strstr(r->help, "Since ICD 0.1.97 a pane's edge reflects as a full-OpenGL render "
                          "does (perf_1217/d3ref), at 12.1 fps against 12.2 "
                          "(perf_1217/icd097).") != NULL,
          "what 0.1.97 settled and its cost");
    CHECK(!help_says(r->help, "may be a cube-face seam"), "2.4.4's unsettled band");
    CHECK(!help_says(r->help, "matches a full-opengl render everywhere") &&
          !help_says(r->help, "identical to") && !help_says(r->help, "pixel-perfect"),
          "a whole-picture claim the open t offset does not allow");
    CHECK(strstr(r->choices[0].label, "(default)") && !strstr(ctl_choice_for(r, "face")->label,
          "(default)"), "face for every process became the default without a decision");
}

/* ---- 14. panel 2.4.6 (ICD 0.1.99: face by face is DOOM 3's default) ------------------------------------------ */

/* ICD 0.1.99 (fork retro3dfx-099-facedefault, fxdoom3.h fxcm_mode / fxcm_active; user
 * decision 2026-12-18): RETROGL_CUBEMAP absent = "doom3" = face where the emulation
 * applies, skip elsewhere. The row's absent choice says that; skip becomes a value the
 * panel writes (gated on the marker every ICD since 0.1.93 declares); the help says face
 * is DOOM 3's default since 0.1.99 and that older ICDs skip - never that it is every
 * game's default, and never the old "Not yet the default". The help stays under the
 * tooltip's limit and below the reuse help, the longest (DEPLOY.md's on-box step 2). */
TEST(t_the_cube_map_row_says_face_is_doom3s_default_since_0_1_99)
{
    const ctl_row *r = ctl_row_by_id(CTL_ID_GL_CUBEMAP);
    const ctl_choice *skip, *face;
    CHECK(r && r->help && r->choices, "the cube map row");
    CHECK(strstr(r->help, "Since ICD 0.1.99 it is DOOM 3's default; older ICDs skip.") != NULL,
          "the 0.1.99 default and the older ICDs' default");
    CHECK(!help_says(r->help, "not yet the default"), "2.4.5's \"Not yet the default.\"");
    CHECK(!help_says(r->help, "by default a surface that samples one any other way"),
          "2.4.5's \"by default ... is not drawn\"");
    CHECK(!help_says(r->help, "every game's default") && !help_says(r->help, "default for every"),
          "face is DOOM 3's default only");
    CHECK(strlen(r->help) <= CTL_TIP_CHARS, "the help fits its tooltip");
    CHECK(strlen(r->help) < strlen(ctl_row_by_id(CTL_ID_GL_TNLREUSE)->help),
          "the reuse help stays the longest (DEPLOY.md on-box step 2)");
    /* the choices: absent first (DOOM 3 face by face), then face and skip, gated */
    CHECK(r->choices[0].value == NULL && strstr(r->choices[0].label, "(default)") &&
          strstr(r->choices[0].label, "DOOM 3") && strstr(r->choices[0].label, "face by face"),
          "the absent choice is DOOM 3 face by face");
    skip = ctl_choice_for(r, "skip");
    CHECK(skip && skip->cap && strcmp(skip->cap, "RETROGL_CAP:RETROGL_CUBEMAP=skip") == 0 &&
          !strstr(skip->label, "(default)") && strstr(skip->label, "skies/reflections not drawn"),
          "skip is a gated value to write");
    face = ctl_choice_for(r, "face");
    CHECK(face && face->cap && strcmp(face->cap, "RETROGL_CAP:RETROGL_CUBEMAP=face") == 0,
          "face is still offered");
    CHECK(ctl_choice_for(r, "doom3") == NULL, "the panel never writes the default value");
}

MUNIT_MAIN("3dfxctl logic (the 3dfx Control Panel's decisions, true source)",
    RUN(t_no_preset_ever_selects_aa);
    RUN(t_aa_modes_are_listed_only_when_allowed);
    RUN(t_aa_writes_need_the_confirmation_and_disarm_after);
    RUN(t_only_the_live_kernel_switches_are_writable);
    RUN(t_refresh_rates_come_only_from_the_driver);
    RUN(t_the_pass_through_mode_is_listed_and_keeps_the_resolution);
    RUN(t_a_preset_leaves_an_equivalent_chip_mode_alone);
    RUN(t_the_glide_key_follows_getregpath);
    RUN(t_floats_default_to_absent_and_clamp);
    RUN(t_table_is_well_formed);
    RUN(t_a_default_on_checkbox_is_ticked_when_absent);
    RUN(t_an_overclock_asks_to_be_kept_stock_and_below_never);
    RUN(t_the_panel_offers_133_to_200_mhz);
    RUN(t_a_saved_clock_is_reapplied_only_after_a_clean_shutdown);
    RUN(t_texture_compression_is_an_icd_environment_choice_on_the_opengl_tab);
    RUN(t_the_table_keeps_each_tabs_groups_together);
    RUN(t_presets_offer_only_a_rows_own_values_and_defaults_clear_every_value);
    RUN(t_a_row_only_the_icd_reads_is_judged_against_the_installed_icd);
    RUN(t_apply_warns_only_for_a_value_it_wrote);
    RUN(t_capability_markers_offer_a_value_only_where_an_icd_declares_it);
    RUN(t_an_image_without_a_capability_list_is_unknown_not_not_implemented);
    RUN(t_the_images_that_lack_a_value_are_named_with_what_can_be_said);
    RUN(t_a_stored_value_an_older_build_may_implement_is_not_said_to_get_the_default);
    RUN(t_the_aa_quality_rows_are_listed_and_written_only_with_the_aa_confirmation);
    RUN(t_a_games_own_glide_is_looked_for_where_its_exe_is);
    RUN(t_maximum_speed_forces_fxt1_only_where_an_icd_offers_it);
    RUN(t_the_caps_list_takes_the_real_table_twice_and_an_overflow_keeps_what_fit);
    RUN(t_a_marker_right_after_binary_data_is_collected);
    RUN(t_glide_values_are_gated_on_the_glide_image);
    RUN(t_the_real_16_bit_colour_row_says_what_it_does);
    RUN(t_the_2_4_0_rows_are_where_their_readers_read_them);
    RUN(t_an_icd_that_does_not_read_the_row_does_not_implement_its_values);
    RUN(t_maximum_speed_says_it_forces_fxt1_compression);
    RUN(t_the_cube_map_help_says_what_face_mode_did_on_this_board);
    RUN(t_every_help_fits_its_tooltip);
    RUN(t_the_vertex_buffer_row_offers_only_what_icd_0_1_95_declares);
    RUN(t_the_aa_quality_helps_say_what_ran_on_this_board);
    RUN(t_the_cube_map_help_says_what_0_1_97_settled);
    RUN(t_the_cube_map_row_says_face_is_doom3s_default_since_0_1_99);
)
