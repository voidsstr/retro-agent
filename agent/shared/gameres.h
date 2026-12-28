/*
 * gameres.h - which resolution does THIS box's monitor want, and where does
 *             each staged game keep it?
 *
 * ONE staged library deploys to every machine on the fleet, and the fleet is
 * four 1920x1080 LCDs and four CRTs - one of which is a 4:3 tube that was
 * being driven at 5:4. A resolution written into a staged config is therefore
 * wrong somewhere BY CONSTRUCTION, which is why the answer has to be computed
 * on the box.
 *
 * WHY THIS IS IN THE AGENT AND NOT ONLY IN FLEETRES.EXE. FLEETRES runs from a
 * title's "Play <Game>.bat" at launch, and that covers the titles whose mode
 * lives on a COMMAND LINE. It does not cover the state GAMESYNC itself
 * writes: gs_merge_reg() applies each title's staged install.reg on every
 * single sync, and Half-Life's install.reg pins
 *
 *     HKCU\Software\Valve\Half-Life\Settings  ScreenWidth=0x400 ScreenHeight=0x300
 *
 * - 1024x768 - on every box, and that ONE registry key is shared by every
 * GoldSrc title on the machine (there is no Software\Valve\CounterStrike key
 * at all; read live on .240). Its own comment records that Counter-Strike
 * "ignores -w/-h on the command line for the same reason". So on a 1080p box
 * the staged library actively re-pins Counter-Strike to 1024x768 at every
 * sync, and no launcher can undo it. A resolution pass that runs at the END
 * of a title's sync - after the tree is copied and after install.reg is
 * merged - is the only place that can.
 *
 * Header-only and free of Win32 so the code the agent runs is exactly the code
 * the regression test compiles (tests/native/test_gameres.c), the same
 * arrangement gamegate.h uses.
 *
 * THE DECISION IS A PORT OF provisioning/fleetres/fleetres.c, which was
 * developed against the real hardware. Keep the two in step; the details that
 * look arbitrary are each a measurement:
 *
 *   - the target comes from the PERSISTED desktop mode, never the live one. A
 *     game that exits without restoring leaves the desktop at 640x480, and
 *     .123 and .240 were both found sitting there. A tool that trusts the live
 *     mode and then WRITES its conclusion pins the box at 640x480 for good.
 *   - MODE aspect bands are tight and PHYSICAL aspect bands are wide. Using
 *     the physical bands on a mode put 1280x1024 (1.250) inside the 4:3 band
 *     and kept handing .171 a 5:4 mode for a 4:3 tube.
 *   - no EDID at all means assume a 4:3 TUBE, not "believe the desktop". .133
 *     lost its EDID across a reboot and was instantly handed 1280x1024 back.
 *   - a mode must be one the driver actually OFFERS. Fitting inside the target
 *     is not enough: on .246 an unofferable 1152x864 made RTCW set the desktop
 *     to 1280x960 and then draw into a window with r_fullscreen still 1 - it
 *     neither errored nor did what was asked.
 */
#ifndef RETRO_GAMERES_H
#define RETRO_GAMERES_H

#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

#if defined(__GNUC__)
#  define GR_FN   static __attribute__((unused))
#  define GR_DATA static __attribute__((unused))
#else
#  define GR_FN   static
#  define GR_DATA static
#endif

#define GR_MAX_MODES 512

/* A mode the DRIVER offers: the best real refresh seen for it, and every real
 * rate it was listed at (up to GR_MODE_RATES). The full set exists for the
 * no-EDID rule in gr_target_hz(): "is the persisted desktop's own rate listed
 * at THIS resolution" cannot be answered from the best rate alone. */
#define GR_MODE_RATES 12
typedef struct {
    int w, h, hz;
    unsigned char nr;                   /* how many of r[] are filled        */
    unsigned char r[GR_MODE_RATES];     /* real rates, 50..199, as listed    */
} gr_mode_t;

/* A bare resolution. The fixed engine tables and the 4:3 ladder are lists of
 * resolutions, not of driver modes - a refresh field there would be
 * meaningless and would have to be initialised in thirty places. */
typedef struct { int w, h; } gr_res_t;

typedef struct {
    gr_mode_t m[GR_MAX_MODES];
    int       n;
    /* The EDID vertical-refresh ceiling, set ONCE before the modes are added.
     * It has to be applied at INSERT time, not at read time: only the best
     * rate per resolution is kept, so a driver that offers 60/85/120 where the
     * panel tops out at 100 would otherwise store 120 and leave nothing to
     * fall back to. 0 = no EDID, so no measurement and no clamp. */
    int       hz_cap;
} gr_modes_t;

/* The panel, as agent/shared/edid.h reports it - repeated here as plain ints
 * so this header stays Win32-free and the native test can build a panel by
 * hand without a windows.h. */
typedef struct {
    int ok;                     /* an EDID was actually read                 */
    int native_w, native_h;     /* preferred detailed timing                 */
    int native_hz;
    int digital;                /* digital-input bit                         */
    int vmax;                   /* max vertical refresh, 0xFD descriptor     */
    int hcm, vcm;               /* physical size, cm                         */
} gr_panel_t;

/* Everything a per-title rule can substitute. */
typedef struct {
    int  w, h;                  /* widescreen-capable engines                */
    int  w43, h43;              /* engines with no widescreen mode           */
    /* THE HIGHEST REFRESH THE MONITOR SUPPORTS AT EACH TARGET - not one
     * number for the box. A rate is offered per resolution, so an engine
     * running at the 4:3 target may have a different ceiling from one running
     * at the panel's native mode, and a single `hz` would be wrong for one of
     * them. 0 means "not known - leave the refresh alone", never 60.
     * gr_target_hz() decides each one - the SAME function FLEETRES.EXE calls
     * for FR_HZW / FR_HZ43 / FR_HZQ2 / FR_HZQ3, so the two writers of a
     * shared cfg can never disagree about the number. */
    int  hz;                    /* rate for a title at w x h     (FR_HZW)    */
    int  hz43;                  /* rate for a title at w43 x h43 (FR_HZ43)   */
    int  hzq2, hzq3;            /* the same at the id Tech 2 / id Tech 3
                                 * INDEX mode (gr_q2tab[q2mode],
                                 * gr_q3tab[q3mode]) - an index engine
                                 * renders there, not at w43 x h43 (1152x864
                                 * vs 1280x960 on the 1080p boxes). SoF2 and
                                 * RTCW left the index on 2026-09-29.        */
    int  hzq2wide;              /* the same at the mode q2wide selects on a
                                 * PATCHED id Tech 2 exe (gr_q2wide_res) -
                                 * 1920x1080 where q2wide is 9. The 1080p
                                 * boxes list 1920x1080 at 60 and 1280x960 at
                                 * 75, so hzq2 would ask 1920x1080 for 75.  */
    int  hz_src;                /* where hz/hz43/hzq2/hzq3 came from:
                                 * GR_HZSRC_EDID / _PERSISTED / _NONE         */
    int  desk_hz;               /* best real rate at the persisted desktop   */
    int  fr_hz;                 /* the persisted mode's OWN rate - what
                                 * FLEETRES publishes as FR_HZ. Used only
                                 * where a launcher writes the same file, so
                                 * the two writers agree byte for byte.       */
    int  os_major;              /* the RUNNING Windows' major version, set by
                                 * the caller AFTER gr_decide (which cannot
                                 * know it): 4 = 9x/NT4, 5 = 2000/XP, 6+ =
                                 * Vista and later. 0 = not known, treated
                                 * like 5. Read only by gr_se1_hz (%SE1HZ%). */
    int  se1_rate;              /* Serious Engine 1's rate BEFORE the OS
                                 * test: gr_se1_rate(l, w, h, fr_hz, hz) -
                                 * a rate the driver lists AT w x h, the
                                 * resolution the launcher runs it at, or 0.
                                 * %SE1HZ% = gr_se1_hz(se1_rate, os_major). */
    int  bpp;
    int  fov;                   /* hor+ FOV preserving the 4:3 vertical FOV  */
    int  q2mode, q3mode;        /* id Tech 2 / id Tech 3 mode-table indices  */
    int  q2wide;                /* gl_mode for the PATCHED id Tech 2 exes,
                                 * whose entry 9 is 1920x1080 - see
                                 * gr_q2_wide_for() (FR_Q2WIDE)              */
    int  d3ar;                  /* id Tech 4 r_aspectRatio 0=4:3 1=16:9 2=16:10 */
    int  wide;                  /* 1 when the target is wider than 4:3       */
    int  lcd;                   /* 1 = flat panel, 0 = tube                  */
    int  edid;                  /* 1 = measured, 0 = inferred                */
    char aspect[16];            /* "16:9", "4:3", ...                        */
} gr_target_t;

/* ------------------------------------------------------------------ */
/* mode list                                                            */
/* ------------------------------------------------------------------ */

GR_FN void gr_modes_reset(gr_modes_t *l) { l->n = 0; l->hz_cap = 0; }

GR_FN int gr_modes_have(const gr_modes_t *l, int w, int h)
{
    int i;
    for (i = 0; i < l->n; i++)
        if (l->m[i].w == w && l->m[i].h == h)
            return 1;
    return 0;
}

/*
 * Is this a real refresh rate, or one of the sentinels?
 *
 * EnumDisplaySettings reports 0 and 1 Hz "use the driver default" entries and
 * they are not rates - picking one asks the monitor for nothing at all. The
 * band is the one agent/tools/refreshlogic.h already uses, derived on .124
 * from setrefresh.exe's real enumeration (60 70 72 75 85 100 at 1024x768x32).
 * Keep the two in step.
 */
#define GR_HZ_MIN 50
#define GR_HZ_MAX 200
GR_FN int gr_hz_is_real(int hz) { return hz >= GR_HZ_MIN && hz < GR_HZ_MAX; }

/* Add a mode, keeping the HIGHEST real refresh seen for that resolution. A
 * driver enumerates one entry per (resolution, depth, rate), so the same WxH
 * arrives many times and only the best rate is worth remembering. */
/* remember one more REAL rate a mode was listed at (duplicates ignored) */
GR_FN void gr_mode_note_rate(gr_mode_t *m, int hz)
{
    int k;
    if (!gr_hz_is_real(hz))
        return;
    for (k = 0; k < m->nr; k++)
        if (m->r[k] == (unsigned char)hz)
            return;
    if (m->nr < GR_MODE_RATES)
        m->r[m->nr++] = (unsigned char)hz;
}

GR_FN void gr_modes_add(gr_modes_t *l, int w, int h, int hz)
{
    int i;
    if (w < 320 || h < 200)
        return;
    if (!gr_hz_is_real(hz) || (l->hz_cap > 0 && hz > l->hz_cap))
        hz = 0;                 /* a sentinel, or past what the panel syncs */
    for (i = 0; i < l->n; i++)
        if (l->m[i].w == w && l->m[i].h == h) {
            if (hz > l->m[i].hz) l->m[i].hz = hz;
            gr_mode_note_rate(&l->m[i], hz);
            return;
        }
    if (l->n < GR_MAX_MODES) {
        l->m[l->n].w = w;
        l->m[l->n].h = h;
        l->m[l->n].hz = hz;
        l->m[l->n].nr = 0;
        gr_mode_note_rate(&l->m[l->n], hz);
        l->n++;
    }
}

/* Was w x h listed at exactly this real rate (after the insert-time cap)? */
GR_FN int gr_has_rate(const gr_modes_t *l, int w, int h, int hz)
{
    int i, k;
    if (!gr_hz_is_real(hz))
        return 0;
    for (i = 0; i < l->n; i++)
        if (l->m[i].w == w && l->m[i].h == h) {
            for (k = 0; k < l->m[i].nr; k++)
                if (l->m[i].r[k] == (unsigned char)hz)
                    return 1;
            return 0;
        }
    return 0;
}

/*
 * THE HIGHEST REFRESH THIS MONITOR SUPPORTS AT THIS RESOLUTION.
 *
 * Two ceilings, and both are load-bearing:
 *
 *  - the DRIVER's own list FOR THAT RESOLUTION. A rate is only offered at
 *    some modes; asking for one the driver does not enumerate is how you get
 *    a black screen on a CRT.
 *  - the EDID vertical-refresh MAXIMUM, applied as `hz_cap` when the modes
 *    were added. Drivers list modes an analogue monitor cannot sync, and on a
 *    tube "out of range" is the GOOD outcome. With no EDID there is no
 *    measurement, so there is no clamp and no claim.
 *
 * Returns 0 when nothing real is known, which callers must read as "leave the
 * refresh alone" - never as "60". A hardcoded 60 is a staged constant like any
 * other and is wrong on every CRT here: .143 runs 100 Hz, .133 85, .124 75.
 */
GR_FN int gr_best_hz(const gr_modes_t *l, int w, int h)
{
    int i;
    for (i = 0; i < l->n; i++)
        if (l->m[i].w == w && l->m[i].h == h)
            return l->m[i].hz;
    return 0;
}

/* where a per-target rate came from (gr_target_t.hz_src, FR_HZSRC) */
#define GR_HZSRC_NONE      0    /* nothing vouches for a rate: leave it alone  */
#define GR_HZSRC_EDID      1    /* the driver's list under the EDID ceiling    */
#define GR_HZSRC_PERSISTED 2    /* no ceiling: the desktop's own, shown rate   */

/* A MEASURED ceiling: an EDID that states a vertical range. An EDID without a
 * range descriptor (legal in 1.4) has no ceiling to cap a list with - the
 * list was built uncapped - so it is treated like no EDID at all. */
GR_FN int gr_have_ceiling(const gr_panel_t *p)
{
    return p->ok && p->vmax > 0;
}

/*
 * THE REFRESH A TITLE RUNNING AT w x h IS TOLD TO ASK FOR - one function,
 * called by BOTH writers of a shared cfg: GAMERES (gr_decide below, the
 * %HZW% %HZ43% %HZQ2% %HZQ3% tokens) and FLEETRES.EXE (FR_HZW FR_HZ43 FR_HZQ2
 * FR_HZQ3). Two copies of this rule would be two answers; the id Tech 3
 * fleetres.cfg is rewritten by each writer whenever it disagrees with the
 * other, and the "0 value(s) changed" signal dies with it.
 *
 * WITH A MEASURED CEILING: gr_best_hz - the best rate the driver lists at
 * w x h, the EDID maximum already applied as the list was built.
 *
 * WITHOUT ONE there is no measurement of the MONITOR - only of the mode the
 * tube is showing right now, the persisted desktop. That vouches for exactly
 * one rate: its own, and only at a resolution no bigger than itself (the same
 * vertical rate over fewer lines is a lower line rate - inside what the tube
 * is demonstrably syncing) and only where the driver LISTS that exact rate.
 * Anything else answers 0: leave the refresh alone. This keeps what FR_HZ
 * already gave a no-EDID tube at its own desktop mode (.143's 100 Hz at
 * 1024x768) without ever claiming a rate the tube has not been seen to take -
 * and never the driver's unclamped best, which is what the card can do, not
 * what the monitor can.
 */
GR_FN int gr_target_hz(const gr_panel_t *p, const gr_modes_t *l, int w, int h,
                       int reg_w, int reg_h, int reg_hz, int *src)
{
    int hz;
    if (gr_have_ceiling(p)) {
        hz = gr_best_hz(l, w, h);
        if (src) *src = hz ? GR_HZSRC_EDID : GR_HZSRC_NONE;
        return hz;
    }
    if (gr_hz_is_real(reg_hz) && w <= reg_w && h <= reg_h &&
        gr_has_rate(l, w, h, reg_hz)) {
        if (src) *src = GR_HZSRC_PERSISTED;
        return reg_hz;
    }
    if (src) *src = GR_HZSRC_NONE;
    return 0;
}

GR_FN const char *gr_hz_src_name(int src)
{
    return src == GR_HZSRC_EDID ? "edid" : src == GR_HZSRC_PERSISTED ? "persisted" : "none";
}

/*
 * FR_HZ / %FRHZ%: the persisted desktop's own rate, 60 when that is not a
 * real rate - ONE formula, called by gr_decide AND by FLEETRES.EXE's FR_HZ
 * line. Until 2026-09-29 each had its own: FLEETRES took reg_hz in 50..240,
 * else the LIVE rate, else 60; this header took reg_hz in 50..199, else 60.
 * On a box whose registry holds the "default" rate (0/1) they disagree by the
 * live rate, and the id Tech 3 fleetres.cfg (r_displayRefresh %FRHZ%) is then
 * rewritten by each writer in turn, forever. The live mode is not a
 * measurement of the monitor (a game can leave it anywhere), so the header's
 * formula is the one both use.
 */
GR_FN int gr_fr_hz(int reg_hz)
{
    return gr_hz_is_real(reg_hz) ? reg_hz : 60;
}

/*
 * IS RAISING THE DESKTOP FROM cur_hz TO best_hz A REAL RAISE? (agent 1.104.2)
 *
 * Windows' legacy display API names a rate by its integer part, so the NTSC
 * family's 1000/1001 rates arrive as one less than their partner: 59.94 Hz is
 * "59" beside the panel's "60", and 119.88/143.86/29.97/23.976 are 119/143/
 * 29/23. Those pairs are the SAME rate to every engine on this library. A
 * "raise" between them changes only a label - and on DELL2-PC (.145, Windows 7
 * x64, AMD RX 560 on Adrenalin 22.6.1, HP 2511 over HDMI, 2026-11-23) that
 * label change was what broke the box: ChangeDisplaySettingsA(CDS_UPDATEREGISTRY)
 * turned its GraphicsDrivers\Configuration record from VSyncFreq 60000/1001 into
 * 60/1 at the SAME 148.352 MHz pixel clock, and every normal boot after it hung
 * at a black screen before logon until the record was restored from Last Known
 * Good (2026-12-15; 3 of 3 boots failed after the relabel, 2 of 2 worked after
 * the restore). So a raise must buy at least GR_RAISE_MIN_GAIN whole hertz.
 * A real raise - 60 -> 75 on a CRT, 85 -> 100 - is untouched.
 */
#define GR_RAISE_MIN_GAIN 2
GR_FN int gr_raise_worth(int cur_hz, int best_hz)
{
    if (cur_hz <= 0 || best_hz <= 0)
        return 0;
    return best_hz >= cur_hz + GR_RAISE_MIN_GAIN;
}

/*
 * SERIOUS ENGINE 1's gfx_iRefreshRate - %SE1HZ% / FR_SE1HZ. One function,
 * called by GAMERES and by FLEETRES.EXE, for the one file both write
 * (Scripts\Game_startup.ini).
 *
 * ON WINDOWS 7 A NON-ZERO RATE MAKES THE GAME UNSTARTABLE. With
 * gfx_iRefreshRate != 0 the engine's mode switch passes a refresh together
 * with dmDisplayFlags value 4 (DMDISPLAYFLAGS_TEXTMODE) to ChangeDisplaySettings.
 * XP ignores the flag; Windows 7 rejects that request for EVERY resolution, so
 * the engine finds no usable mode and dies before a window with
 *     Fatal Error: Cannot set display mode! Serious Sam was unable to find
 *     display mode with OpenGL acceleration.
 * which reads as a broken ICD and is not one. Measured 2026-09-29 on .195
 * (ADMIN-PC, Win7 build 7600, Radeon HD 5450, Catalyst 15.7.1): a test program
 * failed only when the flag AND a refresh were both set, and the game rendered
 * fullscreen 1920x1080 on the AMD ICD with gfx_iRefreshRate=0.
 *
 * So: Vista and later (NT major >= 6, the WDDM display model; only Win7 is
 * measured, there is no Vista box) get 0 - "the engine asks for no rate" - and
 * everything older keeps fr_hz, the persisted desktop rate, so XP's CRTs keep
 * their 85/100 Hz. The test is `>= 6` on purpose: GetVersionEx's shim reports
 * 6.2 on 8.1/10/11 and RtlGetVersion the truth, and both are >= 6, so the two
 * writers agree whichever of them each one uses.
 */
#define GR_SE1_NO_RATE_FROM_NT_MAJOR 6
GR_FN int gr_se1_hz(int rate, int os_major)
{
    return os_major >= GR_SE1_NO_RATE_FROM_NT_MAJOR ? 0 : rate;
}

/*
 * ...AND BEFORE VISTA, THE RATE MUST EXIST AT THE MODE THE GAME RUNS AT
 * (2026-12-28). Serious Engine 1 hands gfx_iRefreshRate / gap_iRefreshRate to
 * ChangeDisplaySettings together with the resolution; when the driver has no
 * such (resolution, rate) pair the call fails with DISP_CHANGE_BADMODE and the
 * engine silently drops to "recovery mode 0", 640x480, with nothing on screen
 * saying so. Measured on .124 (Voodoo 5 6000, vcr-kmd, Sony CPD-G200): the
 * launcher's FR_HZ was the desktop's 100 Hz, the driver lists 1600x1200 at 70
 * at most, and TSE "at 1600x1200" ran at 640x480 (retro-3dfx FINDINGS
 * 2026-12-28 15:05). The persisted desktop rate is a rate of the DESKTOP's
 * mode, and the launchers run Serious Sam at FR_W x FR_H, which is a different
 * mode on every LCD whose desktop is not native and on every 5:4-desktop tube.
 *
 * So: the desktop rate (fr_hz) when the driver lists exactly that rate at
 * w x h - every box where the old answer worked keeps its number - else
 * hz_wh, the per-target rate gr_target_hz() already gave that resolution (a
 * listed rate under the EDID ceiling, or 0), else 0: the engine then asks
 * for no rate and the driver picks one it has. Never a rate the driver does
 * not list at w x h. Both writers call this (GAMERES via gr_decide's
 * se1_rate, FLEETRES.EXE for FR_SE1HZ), so Game_startup.ini stays one body.
 */
GR_FN int gr_se1_rate(const gr_modes_t *l, int w, int h, int fr_hz, int hz_wh)
{
    if (gr_has_rate(l, w, h, fr_hz))
        return fr_hz;
    return gr_has_rate(l, w, h, hz_wh) ? hz_wh : 0;
}

/*
 * UNREAL ENGINE 1's GlideDrv - %GLIDEHZ% (2026-12-05).
 * [GlideDrv.GlideRenderDevice] RefreshRate takes one of GlideDrv's OWN rate
 * strings - the table in GlideDrv.dll is 60/70/72/75/80/85/90/100/120 "Hz" -
 * and GlideDrv asks Glide for that rate at the game's mode, falling back by
 * itself ("Glide: Refresh %i failed, falling back...") when the board refuses.
 * With vsync on (how the fleet plays) the rate is the frame-rate ceiling.
 *
 * The LAUNCHERS have set it at every start since 2026-10-02 on a box whose
 * 3dfx card drives the screen (FR_UE1DEV = GlideDrv; stage-fleetres.py
 * UE1_GLIDE_HZ): UT 436's Play and Join launchers, Unreal Gold's, Deus Ex's.
 * Anything that starts the exe WITHOUT them read the staged 60Hz: the bench
 * (measured on .124, Voodoo 5 6000, 4 chips, UTbench 1024x768x16, vsync on:
 * 60Hz 55.36 fps avg / 60.71 max, 100Hz 62.71 / 89.69 -
 * evidence/perf_1205/ut99/refresh_ab in voodoo-cleanroom/vcr-kmd), the
 * "3dfx Voodoo" shortcut (Voodoo.ini, no launcher writes it), and a
 * double-click on the exe. This row makes the file right before any of them.
 *
 * It is a SECOND writer of the launchers' key, so it must hand out THEIR
 * number, or each rewrites the other's value on every launch and the
 * "0 value(s) changed" signal dies: the launchers take FR_HZ, the persisted
 * desktop's own rate (gr_fr_hz - 60 when that is not a real rate), and step
 * DOWN to the largest GlideDrv rate not above it. So does this. NOT the
 * per-target best (t->hz): on a box whose desktop is not at the target's best
 * rate the two would differ, forever. A rate under 60 the launchers leave
 * alone; here it is 60, the value every staged tree already carries.
 */
GR_FN int gr_glide_hz(int hz)
{
    static const int rates[] = { 120, 100, 90, 85, 80, 75, 72, 70, 60 };
    unsigned i;
    for (i = 0; i < sizeof(rates) / sizeof(rates[0]); i++)
        if (hz >= rates[i])
            return rates[i];
    return 60;
}

/*
 * Is a mode one we may ask for?
 *
 * A SHORT LIST IS TREATED AS NO LIST, DELIBERATELY. Some drivers answer
 * ENUM_CURRENT_SETTINGS and then return FALSE at index 0 for the NULL device
 * (measured on .143's GeForce 6800), so an empty enumeration means "could not
 * ask", not "this adapter offers nothing". Refusing every mode there would be
 * far worse than answering approximately - it would drive every title to the
 * 640x480 floor on exactly the boxes whose driver is least cooperative.
 */
GR_FN int gr_mode_offered(const gr_modes_t *l, int w, int h)
{
    return l->n < 4 ? 1 : gr_modes_have(l, w, h);
}

/* ------------------------------------------------------------------ */
/* aspect                                                               */
/* ------------------------------------------------------------------ */

/* Physical sizes are reported in whole centimetres, so the ratio is coarse -
 * a 17" 4:3 tube reads 33x24 = 1.375. The bands are wide on purpose. */
GR_FN int gr_aspect_phys(double r)
{
    if (r > 1.15 && r < 1.45) return 43;    /* a 5:4 PANEL is physically 4:3 */
    if (r >= 1.45 && r < 1.68) return 1610;
    if (r >= 1.68 && r < 2.10) return 169;
    return 0;
}

/* MODE aspects are exact, so their bands must be TIGHT. Using the physical
 * bands here was a real bug: 1280x1024 (1.250) fell inside the 4:3 band and
 * .171 kept being handed a 5:4 mode for its 4:3 tube. */
GR_FN int gr_aspect_mode(double r)
{
    if (r > 1.320 && r < 1.348) return 43;
    if (r > 1.240 && r < 1.260) return 54;
    if (r > 1.580 && r < 1.620) return 1610;
    if (r > 1.760 && r < 1.790) return 169;
    return 0;
}

GR_FN void gr_aspect_str(int w, int h, char *out, size_t cap)
{
    double r = (h > 0) ? (double)w / (double)h : 0.0;
    const char *s = 0;
    if      (r > 1.760 && r < 1.790) s = "16:9";
    else if (r > 1.590 && r < 1.610) s = "16:10";
    else if (r > 1.320 && r < 1.345) s = "4:3";
    else if (r > 1.240 && r < 1.260) s = "5:4";
    if (s) {
        strncpy(out, s, cap - 1);
        out[cap - 1] = 0;
        return;
    }
    sprintf(out, "%.2f", r);
    out[cap - 1] = 0;
}

/*
 * id Tech 3 and GoldSrc are vert-: at 16:9 with the default FOV you see LESS
 * vertically, not more horizontally. This is the horizontal FOV that preserves
 * the 4:3 vertical field of view - 90 at 4:3, 106 at 16:9.
 */
GR_FN int gr_horplus_fov(int w, int h)
{
    double aspect, vhalf, hhalf;
    int f;
    if (w <= 0 || h <= 0)
        return 90;
    aspect = (double)w / (double)h;
    vhalf  = atan(0.75);                    /* tan(vfov/2) at 4:3, fov 90 */
    hhalf  = atan(tan(vhalf) * aspect);
    f = (int)(hhalf * 2.0 * 180.0 / 3.14159265358979 + 0.5);
    if (f < 90)  f = 90;
    if (f > 130) f = 130;
    return f;
}

/* id Tech 4's r_aspectRatio is a SEPARATE cvar from the pixel count and the
 * engine derives horizontal FOV from it, so a 16:9 panel at the right pixel
 * count with the default 0 is still stretched. 0=4:3, 1=16:9, 2=16:10. */
GR_FN int gr_d3_aspect(int w, int h)
{
    switch (gr_aspect_mode((h > 0) ? (double)w / (double)h : 0.0)) {
    case 169:  return 1;
    case 1610: return 2;
    default:   return 0;
    }
}

/* ------------------------------------------------------------------ */
/* the two fixed engine mode tables                                     */
/* ------------------------------------------------------------------ */

/* Quake II / SiN / Soldier of Fortune share id Tech 2's table. No custom mode
 * and no 16:9 entry in the STOCK exes - 1600x1200 is their ceiling. The staged
 * exes are patched so entry 9 is 1920x1080: see gr_q2_wide_for(). This table
 * stays the stock one - it is what q2mode (and Quake2Win9x) index. */
GR_DATA const gr_res_t gr_q2tab[] = {
    {320,240},{400,300},{512,384},{640,480},{800,600},
    {960,720},{1024,768},{1152,864},{1280,960},{1600,1200}
};
#define GR_Q2TAB_N 10

/*
 * id TECH 3'S TABLE IS NOT id TECH 2'S, AND THE DIFFERENCE BITES AT INDEX 8:
 * id Tech 2's mode 8 is 1280x960 (4:3), id Tech 3's is 1280x1024 (5:4).
 * Handing a Quake III-family engine the id Tech 2 index therefore asks a 16:9
 * panel for a squashed picture - measured on SoF2 on .123.
 *
 * Index 8 and index 11 (856x480) are skipped: one is 5:4 and the other is a
 * 16:9 mode so small that a correctly proportioned 4:3 one beats it on every
 * fleet panel.
 */
GR_DATA const gr_res_t gr_q3tab[] = {
    {320,240},{400,300},{512,384},{640,480},{800,600},{960,720},
    {1024,768},{1152,864},{1280,1024},{1600,1200},{2048,1536},{856,480}
};
#define GR_Q3TAB_N 12

GR_FN int gr_q2_mode_for(const gr_modes_t *l, int w, int h)
{
    int i, best = 3, best_fit = 3;          /* 640x480 floor */
    for (i = 0; i < GR_Q2TAB_N; i++) {
        if (gr_q2tab[i].w > w || gr_q2tab[i].h > h) continue;
        best_fit = i;
        if (gr_mode_offered(l, gr_q2tab[i].w, gr_q2tab[i].h)) best = i;
    }
    if (best > 3) return best;
    return gr_mode_offered(l, gr_q2tab[best_fit].w, gr_q2tab[best_fit].h)
         ? best : best_fit;
}

/*
 * THE PATCHED id Tech 2 EXES (Quake II 3.20, SiN 1.11, Soldier of Fortune -
 * provisioning/patches/idtech2) rewrite table entry 9 from 1600x1200 to
 * 1920x1080. So on those three titles gl_mode 9 means 1920x1080, and the
 * index they are handed is NOT q2mode:
 *
 *   9   when the target (after ResCap) is 16:9, at least 1920x1080, and the
 *       driver offers 1920x1080;
 *   gr_q2_mode_for(min(w43,1280), min(h43,960))   otherwise - the SAME
 *       selector q2mode uses with the table capped at entry 8. That is q2mode
 *       exactly wherever q2mode <= 8 (every box today), and it can never be 9:
 *       a 4:3 box whose q2mode would be 9 must not be handed a 16:9 mode. It
 *       RE-RUNS the selector rather than clamping the index to 8: a 1600x1200
 *       tube that does not list 1280x960 would be asked for a mode its driver
 *       refuses, and id Tech 2's ref_gl answers that with a WINDOW.
 *
 * FLEETRES.EXE's q2_wide_for() is the same rule (FR_Q2WIDE); the reference is
 * provisioning/patches/idtech2/apply.py fr_q2wide(), and the per-box answers
 * are pinned in tests/python/test_patch_idtech2.py. Quake2Win9x keeps the stock
 * exe and is not a consumer.
 */
#define GR_Q2WIDE_W 1920
#define GR_Q2WIDE_H 1080

GR_FN int gr_q2_wide_for(const gr_modes_t *l, int tgt_w, int tgt_h,
                         int w43, int h43)
{
    if (tgt_h > 0 && gr_aspect_mode((double)tgt_w / (double)tgt_h) == 169 &&
        tgt_w >= GR_Q2WIDE_W && tgt_h >= GR_Q2WIDE_H &&
        gr_mode_offered(l, GR_Q2WIDE_W, GR_Q2WIDE_H))
        return 9;
    return gr_q2_mode_for(l, w43 < gr_q2tab[8].w ? w43 : gr_q2tab[8].w,
                             h43 < gr_q2tab[8].h ? h43 : gr_q2tab[8].h);
}

/* The resolution a PATCHED exe sets for gl_mode q2wide - what a refresh for
 * these three titles has to be asked at (apply.py q2wide_res()). */
GR_FN gr_res_t gr_q2wide_res(int q2wide)
{
    gr_res_t r;
    if (q2wide == 9) { r.w = GR_Q2WIDE_W; r.h = GR_Q2WIDE_H; }
    else if (q2wide >= 0 && q2wide < GR_Q2TAB_N) r = gr_q2tab[q2wide];
    else { r.w = 640; r.h = 480; }
    return r;
}

GR_FN int gr_q3_mode_for(const gr_modes_t *l, int w, int h)
{
    int i, best = 3, best_fit = 3;          /* 640x480 floor */
    for (i = 0; i < GR_Q3TAB_N; i++) {
        if (i == 8 || i == 11) continue;    /* 5:4, and a tiny 16:9 */
        if (gr_q3tab[i].w > w || gr_q3tab[i].h > h) continue;
        best_fit = i;
        if (gr_mode_offered(l, gr_q3tab[i].w, gr_q3tab[i].h)) best = i;
    }
    if (best > 3) return best;
    return gr_mode_offered(l, gr_q3tab[best_fit].w, gr_q3tab[best_fit].h)
         ? best : best_fit;
}

/*
 * id TECH 4 (DOOM 3) - A THIRD TABLE, AND THE ONLY ONE WITH A WORKING CUSTOM
 * MODE.  r_mode -1 really does mean "use r_customWidth/r_customHeight" in this
 * engine (unlike several id Tech 3 forks, where the branch is missing and the
 * engine quietly renders 640x480), so the launcher has always passed -1.
 *
 * THAT IS WHY DOOM 3 REPORTS THE WRONG RESOLUTION IN ITS OWN VIDEO MENU.
 * Reported from .171 on 2026-12-15: the menu's resolution widget is a CHOICE
 * bound to r_mode and its list is exactly the table below, so -1 is not one of
 * the things it can display - it shows a table entry that is not what the game
 * is rendering, and a value the user picks there is re-overridden by the
 * launcher's command line at the next start ("doesnt allow me to change").
 *
 * So: when the box's target IS a table entry, hand the engine that INDEX and
 * the menu reports the truth.  Only an EXACT match qualifies - returning the
 * nearest index would change the resolution to make the menu pretty, which is
 * the wrong trade.  Everything else still gets -1 + the custom pair, which
 * renders correctly and misreports, as before.
 *
 *   idTech4 table (renderer/tr_init.cpp r_vidModes):
 *     0 320x240  1 400x300  2 512x384  3 640x480  4 800x600
 *     5 1024x768 6 1152x864 7 1280x1024 (5:4)  8 1600x1200
 *
 * Note 1280x960 - the 4:3 target on most of this fleet's tubes - is NOT in it,
 * so those boxes legitimately stay on -1.
 */
GR_DATA const gr_res_t gr_d3tab[] = {
    {320,240},{400,300},{512,384},{640,480},{800,600},
    {1024,768},{1152,864},{1280,1024},{1600,1200}
};
#define GR_D3TAB_N 9

GR_FN int gr_d3_mode_for(int w, int h)
{
    int i;
    for (i = 0; i < GR_D3TAB_N; i++)
        if (gr_d3tab[i].w == w && gr_d3tab[i].h == h) return i;
    return -1;                              /* custom mode: r_customWidth/Height */
}

/* ------------------------------------------------------------------ */
/* the decision                                                         */
/* ------------------------------------------------------------------ */

/*
 * The classic 4:3 ladder, and it is a fixed list ON PURPOSE. A free scan of
 * the driver's own mode list picks up vendor oddballs - .240's ATI offers
 * 1360x1024 (1.328, inside any sane 4:3 tolerance) which no 1999 engine has
 * ever heard of. These six are what the era's mode tables actually contain.
 */
GR_DATA const gr_res_t gr_ladder43[] = {
    {640,480},{800,600},{1024,768},{1152,864},{1280,960},{1600,1200}
};
#define GR_LADDER43_N 6

/*
 * reg_w/reg_h  the PERSISTED desktop mode  (ENUM_REGISTRY_SETTINGS)
 * reg_hz       its refresh, 0 when unknown
 * cap_w/cap_h  a ceiling: the per-box ResCapW/ResCapH, or an engine's own
 *              measured limit. 0 = none.
 */
GR_FN void gr_decide(const gr_panel_t *p, const gr_modes_t *l,
                     int reg_w, int reg_h, int reg_hz, int bpp,
                     int cap_w, int cap_h, gr_target_t *t)
{
    int i, tgt_w, tgt_h, lcd;

    memset(t, 0, sizeof(*t));
    if (reg_w < 320 || reg_h < 200) { reg_w = 1024; reg_h = 768; }

    /* LCD test, validated against all eight fleet panels: the digital-input
     * bit, OR a vertical-refresh ceiling of 76 Hz with a 60 Hz preferred
     * timing. Every CRT here quotes 85-180 Hz; every LCD quotes <= 76 at 60. */
    lcd = 0;
    if (p->ok)
        lcd = p->digital || (p->vmax && p->vmax <= 76 && p->native_hz <= 61);

    if (lcd && p->ok &&
        (gr_modes_have(l, p->native_w, p->native_h) || l->n <= 2)) {
        /* The panel's NATIVE mode. Anything else is resampled by the panel's
         * own scaler and looks soft, and a 4:3 mode on a 16:9 panel is
         * additionally stretched or pillarboxed. */
        tgt_w = p->native_w;
        tgt_h = p->native_h;
    } else if (lcd && p->ok) {
        double want = (double)p->native_w / (double)p->native_h;
        int bw = 0, bh = 0;
        for (i = 0; i < l->n; i++) {
            double r = (double)l->m[i].w / (double)l->m[i].h;
            if (r > want - 0.02 && r < want + 0.02 &&
                l->m[i].w <= p->native_w && l->m[i].w > bw) {
                bw = l->m[i].w; bh = l->m[i].h;
            }
        }
        if (bw) { tgt_w = bw; tgt_h = bh; }
        else    { tgt_w = reg_w; tgt_h = reg_h; }
    } else {
        /* A CRT: the largest mode MATCHING THE TUBE'S ASPECT that does not
         * exceed the mode the box is set up to run. A tube has no pixel grid
         * so sharpness is not the issue - geometry is. */
        int cls = 0, bw = 0, bh = 0;
        if (p->ok && p->hcm && p->vcm)
            cls = gr_aspect_phys((double)p->hcm / (double)p->vcm);
        if (!cls && p->ok)
            cls = gr_aspect_mode((double)p->native_w / (double)p->native_h);
        /* NO EDID AT ALL -> ASSUME A 4:3 TUBE. Falling through to the
         * persisted mode's own aspect is what this exists to stop. It is safe
         * because a 5:4 CRT essentially does not exist, and a widescreen LCD
         * cannot reach this branch - the LCD test itself needs EDID. */
        if (!cls) cls = 43;
        for (i = 0; i < l->n; i++) {
            if (gr_aspect_mode((double)l->m[i].w / (double)l->m[i].h) != cls)
                continue;
            if (l->m[i].w > reg_w || l->m[i].h > reg_h) continue;
            if (l->m[i].w > bw) { bw = l->m[i].w; bh = l->m[i].h; }
        }
        if (bw) { tgt_w = bw; tgt_h = bh; }
        else    { tgt_w = reg_w; tgt_h = reg_h; }
    }

    if (cap_w && cap_h && (tgt_w > cap_w || tgt_h > cap_h)) {
        double want = (double)tgt_w / (double)tgt_h;
        int bw = 0, bh = 0;
        for (i = 0; i < l->n; i++) {
            double r = (double)l->m[i].w / (double)l->m[i].h;
            if (r > want - 0.02 && r < want + 0.02 &&
                l->m[i].w <= cap_w && l->m[i].h <= cap_h && l->m[i].w > bw) {
                bw = l->m[i].w; bh = l->m[i].h;
            }
        }
        if (bw) { tgt_w = bw; tgt_h = bh; }
        else    { tgt_w = cap_w; tgt_h = cap_h; }
    }

    t->w = tgt_w;
    t->h = tgt_h;

    /* The largest CLASSIC 4:3 mode that fits inside the target, for the
     * engines with a fixed 4:3 table and no widescreen support at all. */
    t->w43 = 640; t->h43 = 480;
    for (i = 0; i < GR_LADDER43_N; i++) {
        if (gr_ladder43[i].w > tgt_w || gr_ladder43[i].h > tgt_h) continue;
        if (!gr_mode_offered(l, gr_ladder43[i].w, gr_ladder43[i].h)) continue;
        t->w43 = gr_ladder43[i].w;
        t->h43 = gr_ladder43[i].h;
    }

    /* Refresh is asked PER RESOLUTION, through gr_target_hz(): with an EDID
     * ceiling, the best rate the driver lists at that exact mode under it;
     * WITHOUT one, the persisted desktop's own rate - but only at a mode no
     * bigger than the desktop AND where the driver lists exactly that rate -
     * else 0, which a caller must read as "leave the refresh alone". (Before
     * 2026-09-29 the no-EDID answer was always 0. The persisted rate is the one
     * rate the tube is demonstrably syncing, so it is the only one claimed, and
     * never at a size where the same rate means a higher line rate.) */
    {
        int s1 = GR_HZSRC_NONE, s2 = GR_HZSRC_NONE;
        t->hz   = gr_target_hz(p, l, t->w, t->h, reg_w, reg_h, reg_hz, &s1);
        t->hz43 = gr_target_hz(p, l, t->w43, t->h43, reg_w, reg_h, reg_hz, &s2);
        t->hz_src = s1 > s2 ? s1 : s2;
    }
    t->desk_hz = gr_best_hz(l, reg_w, reg_h);
    if (!t->desk_hz && reg_hz >= GR_HZ_MIN && reg_hz < GR_HZ_MAX)
        t->desk_hz = reg_hz;    /* the mode it is persisted at IS a measurement */
    /* What FLEETRES.EXE publishes as FR_HZ - the SAME function it calls
     * (gr_fr_hz). Any file BOTH writers touch has to use this, or the two
     * disagree by one number and each rewrites the other's copy forever. */
    t->fr_hz = gr_fr_hz(reg_hz);
    t->se1_rate = gr_se1_rate(l, t->w, t->h, t->fr_hz, t->hz);
    t->bpp    = (bpp >= 16) ? bpp : 32;
    t->fov    = gr_horplus_fov(tgt_w, tgt_h);
    t->q2mode = gr_q2_mode_for(l, t->w43, t->h43);
    t->q3mode = gr_q3_mode_for(l, t->w43, t->h43);
    t->q2wide = gr_q2_wide_for(l, tgt_w, tgt_h, t->w43, t->h43);
    /* the index engines render at their TABLE's mode, which is not always the
     * 4:3 target (q3mode 7 = 1152x864 where w43 is 1280x960) */
    t->hzq2 = gr_target_hz(p, l, gr_q2tab[t->q2mode].w, gr_q2tab[t->q2mode].h,
                           reg_w, reg_h, reg_hz, NULL);
    t->hzq3 = gr_target_hz(p, l, gr_q3tab[t->q3mode].w, gr_q3tab[t->q3mode].h,
                           reg_w, reg_h, reg_hz, NULL);
    t->hzq2wide = gr_target_hz(p, l, gr_q2wide_res(t->q2wide).w,
                               gr_q2wide_res(t->q2wide).h,
                               reg_w, reg_h, reg_hz, NULL);
    t->d3ar   = gr_d3_aspect(tgt_w, tgt_h);
    t->wide   = (tgt_w * 3 > tgt_h * 4 + tgt_h / 8) ? 1 : 0;
    t->lcd    = lcd;
    t->edid   = p->ok ? 1 : 0;
    gr_aspect_str(tgt_w, tgt_h, t->aspect, sizeof(t->aspect));
}

/*
 * TUROK 2's pick, the SAME ladder the launcher runs (stage-fleetres.py
 * turok2_mode(): `set T2SEL=640`, then 800 / 1024 when FR_W43 reaches them).
 * Its compiled-in list is 320x240 512x384 640x480 800x600 1024x768 1280x1024;
 * 1280x1024 is 5:4 and never chosen, the two smallest are never worth it, so
 * the answer is the largest of 640/800/1024 that the 4:3 target reaches - on
 * the 1080p boxes (4:3 target 1280x960) that is 1024x768.
 */
GR_FN int gr_turok2_sel(int w43)
{
    if (w43 >= 1024) return 1024;
    if (w43 >= 800)  return 800;
    return 640;
}

/*
 * The RETAIL Dark Engine's pick (System Shock 2, Thief Gold - no NewDark).
 * Its config reader takes cam.cfg's game_screen_size, but only a mode in its
 * own 87-entry table (grd_mode_info; .claude/evidence-1080p/dark-sith-survey/
 * grd_mode_tables.txt): at 16 bpp 400x300, 512x384, 640x480, 800x600,
 * 1024x768, 1280x1024 (5:4) and 1600x1200 - no 1280x960, no 1152x864, which
 * fall back to 640x480. Measured on .124 2026-12-08: a 1024x768 cam.cfg runs
 * at 1024x768 and 1280x960 runs at 640x480 (voodoo-cleanroom/ddglide/evidence
 * run10, run23, run25); both Video menus stop at 1024x768. So: the largest of
 * 640/800/1024 the 4:3 target reaches. 1280x1024 is 5:4 and never handed to a
 * 4:3 engine (as Turok 2's); 1600x1200 is in the table but has never been run
 * - a box whose 4:3 target reaches it still gets 1024x768 until it has. Until
 * 2026-12-08 both titles were registered "640x480, no resolution cvar" and
 * nothing wrote a size, so every box started them at 640x480.
 */
GR_FN int gr_dark_sel(int w43)
{
    if (w43 >= 1024) return 1024;
    if (w43 >= 800)  return 800;
    return 640;
}

/* ------------------------------------------------------------------ */
/* substitution                                                         */
/* ------------------------------------------------------------------ */

/*
 * Expand %TOKEN% in a rule's value. The token names deliberately match the
 * FR_* variables FLEETRES.BAT publishes, minus the prefix, so a rule here and
 * the launcher line it mirrors read the same.
 *
 *   %W% %H%          the widescreen-capable target
 *   %W43% %H43%      the 4:3-only target
 *   %HZW% %HZ43%     the refresh a title AT that target asks for
 *   %HZQ2% %HZQ3%    ... at the id Tech 2 / id Tech 3 index mode
 *   %HZQ2WIDE%       ... at the mode %Q2WIDE% selects on a patched exe
 *                    - per target, because a rate is offered per resolution;
 *                    0 = leave it alone (gr_target_hz). %HZ% = %HZW%.
 *   %HZSRC%          edid | persisted | none - what vouches for them
 *   %DESKHZ%         the same, at the persisted desktop mode
 *   %FRHZ%           the persisted mode's OWN rate - exactly what FLEETRES
 *                    publishes as FR_HZ, for a file both writers touch
 *   %SE1HZ%          Serious Engine 1's gfx_iRefreshRate: before Vista a
 *                    rate the driver lists at %W%x%H% (se1_rate:
 *                    gr_se1_rate), 0 on NT 6+ (gr_se1_hz) - FR_SE1HZ
 *   %HZOVERRIDE%     "True" when a rate is known, else "False"
 *   %GLIDEHZ%        UE1 GlideDrv's RefreshRate: "<rate>Hz", the largest of
 *                    GlideDrv's own rates not above %FRHZ% (gr_glide_hz) -
 *                    the launchers' UE1HZ, for the file both writers touch
 *   %BPP%
 *   %FOV%            hor+ FOV
 *   %Q2MODE% %Q3MODE%
 *   %Q2WIDE%         gl_mode for the PATCHED id Tech 2 exes (9 = 1920x1080)
 *   %D3AR%           id Tech 4 r_aspectRatio
 *   %DOSFULLRES%     DOSBox [sdl] fullresolution: desktop on an LCD,
 *                    original on a CRT
 *   %SEL43:WxH%      "1" when WxH is exactly the 4:3 target, else "0"
 *   %T2SEL:W%        "1" when W is the Turok 2 ladder's pick for this box
 *                    (gr_turok2_sel), else "0" - for an engine that keeps
 *                    one BOOLEAN PER MODE. NOT %SEL43%: Turok 2's list has no
 *                    1280x960, so on a 1080p box (4:3 target 1280x960) SEL43
 *                    turned EVERY mode off while the launcher turned 1024x768
 *                    on - two writers of config.ned that disagreed.
 *   %DARKW% %DARKH%  the retail Dark Engine's game_screen_size (gr_dark_sel):
 *                    the largest of 640x480 / 800x600 / 1024x768 that the
 *                    4:3 target reaches
 *
 * Returns 0 on success, non-zero when the output would not fit (which is a
 * bug in the rule, not a runtime condition, so the caller must treat it as a
 * failure rather than shipping a truncated value).
 */
GR_FN int gr_expand(const char *tmpl, const gr_target_t *t,
                    char *out, size_t cap)
{
    size_t o = 0;
    const char *s = tmpl;

    if (!cap) return 1;
    out[0] = 0;
    while (*s) {
        if (*s == '%') {
            const char *e = strchr(s + 1, '%');
            if (e) {
                char tok[48];
                size_t n = (size_t)(e - s - 1);
                if (n < sizeof(tok)) {
                    char val[32];
                    int have = 1;
                    memcpy(tok, s + 1, n);
                    tok[n] = 0;
                    if      (!strcmp(tok, "W"))       sprintf(val, "%d", t->w);
                    else if (!strcmp(tok, "H"))       sprintf(val, "%d", t->h);
                    else if (!strcmp(tok, "W43"))     sprintf(val, "%d", t->w43);
                    else if (!strcmp(tok, "H43"))     sprintf(val, "%d", t->h43);
                    /* HZ is kept as the old name of HZW */
                    else if (!strcmp(tok, "HZ") || !strcmp(tok, "HZW"))
                                                      sprintf(val, "%d", t->hz);
                    else if (!strcmp(tok, "HZ43"))    sprintf(val, "%d", t->hz43);
                    else if (!strcmp(tok, "HZQ2"))    sprintf(val, "%d", t->hzq2);
                    else if (!strcmp(tok, "HZQ3"))    sprintf(val, "%d", t->hzq3);
                    else if (!strcmp(tok, "HZQ2WIDE")) sprintf(val, "%d", t->hzq2wide);
                    else if (!strcmp(tok, "HZSRC"))   strcpy(val, gr_hz_src_name(t->hz_src));
                    else if (!strcmp(tok, "DESKHZ"))  sprintf(val, "%d", t->desk_hz);
                    else if (!strcmp(tok, "FRHZ"))    sprintf(val, "%d", t->fr_hz);
                    else if (!strcmp(tok, "SE1HZ"))
                        sprintf(val, "%d", gr_se1_hz(t->se1_rate, t->os_major));
                    /* GlideDrv's RefreshRate string, e.g. "100Hz" */
                    else if (!strcmp(tok, "GLIDEHZ"))
                        sprintf(val, "%dHz", gr_glide_hz(t->fr_hz));
                    /* True only when a rate is actually KNOWN. An engine told
                     * to override the desktop refresh with 0 overrides it with
                     * nothing, which is worse than not overriding. */
                    else if (!strcmp(tok, "HZOVERRIDE"))
                        strcpy(val, t->hz > 0 ? "True" : "False");
                    else if (!strcmp(tok, "BPP"))     sprintf(val, "%d", t->bpp);
                    else if (!strcmp(tok, "FOV"))     sprintf(val, "%d", t->fov);
                    else if (!strcmp(tok, "Q2MODE"))  sprintf(val, "%d", t->q2mode);
                    else if (!strcmp(tok, "Q3MODE"))  sprintf(val, "%d", t->q3mode);
                    else if (!strcmp(tok, "Q2WIDE"))  sprintf(val, "%d", t->q2wide);
                    else if (!strcmp(tok, "D3AR"))    sprintf(val, "%d", t->d3ar);
                    else if (!strcmp(tok, "DARKW"))   sprintf(val, "%d", gr_dark_sel(t->w43));
                    else if (!strcmp(tok, "DARKH"))   sprintf(val, "%d", gr_dark_sel(t->w43) * 3 / 4);
                    else if (!strcmp(tok, "DOSFULLRES"))
                        strcpy(val, t->lcd ? "desktop" : "original");
                    else if (!strncmp(tok, "T2SEL:", 6))
                        strcpy(val, atoi(tok + 6) == gr_turok2_sel(t->w43)
                                    ? "1" : "0");
                    else if (!strncmp(tok, "SEL43:", 6)) {
                        char want[24];
                        sprintf(want, "%dx%d", t->w43, t->h43);
                        strcpy(val, strcmp(tok + 6, want) == 0 ? "1" : "0");
                    } else have = 0;
                    if (have) {
                        size_t vl = strlen(val);
                        if (o + vl >= cap) return 1;
                        memcpy(out + o, val, vl);
                        o += vl;
                        s = e + 1;
                        continue;
                    }
                }
            }
        }
        if (o + 1 >= cap) return 1;
        out[o++] = *s++;
    }
    out[o] = 0;
    return 0;
}

/*
 * Compose the line a GR_OP_KV rule writes.
 *
 * THIS EXISTS BECAUSE OMITTING IT WAS A REAL BUG, FOUND ON HARDWARE. The KV
 * writer replaces a whole LINE, so it must be handed "ResolutionX=1024" and
 * not "1024". Handed the bare value it replaced `ResolutionX=1024` with
 * `1024` - and then, on the next pass, `1024` no longer parses as key=value,
 * so nothing matched and another `1024` was APPENDED. Three GAMERES passes on
 * .191 left Descent 2's DESCENT.CFG carrying six junk lines and no resolution
 * at all, while every pass reported success.
 *
 * It was caught in seconds only because the pass reports how many values it
 * CHANGED and a settled box must report zero: Descent 1 and Descent 2 kept
 * reporting 2 apiece. That is the same signal `files_written` provides for
 * GAMESYNC, and this is what it is for.
 */
GR_FN int gr_kv_line(const char *key, const char *value, char *out, size_t cap)
{
    size_t k = strlen(key), v = strlen(value);
    if (k + 1 + v + 1 > cap) return 1;
    memcpy(out, key, k);
    out[k] = '=';
    memcpy(out + k + 1, value, v);
    out[k + 1 + v] = 0;
    return 0;
}

/* ------------------------------------------------------------------ */
/* the per-title rules                                                  */
/* ------------------------------------------------------------------ */

enum {
    GR_OP_INI = 0,   /* WritePrivateProfileString(file, arg1, arg2, arg3)   */
    GR_OP_SETLINE,   /* replace the line whose FIRST TOKEN is arg1 with arg2 */
    GR_OP_KV,        /* replace/append  arg1=arg2  (no [section] header)     */
    GR_OP_REG,       /* file = "HKLM"|"HKCU", arg1 = subkey, arg2 = value    */
                     /* name, arg3 = "dword:<data>" or "sz:<data>"           */
    GR_OP_CFG,       /* rewrite the whole file; arg1 is the body, '\n'-sep   */
    GR_OP_VARIANT    /* `file` becomes the copy at arg1 (16:9 1080 box) or   */
                     /* at arg2 (every other box); arg2 "" = the file must  */
                     /* NOT exist there - deleted only while it is byte-    */
                     /* identical to arg1, i.e. only while it is ours.       */
};

/*
 * GR_OP_VARIANT's one decision: does this box get the WIDE copy? Exactly when
 * the cfg rows hand the patched id Tech 2 exes gl_mode 9 (gr_q2wide: a 16:9
 * target that reaches 1920x1080 and a driver that offers it). Any other box -
 * a 4:3 CRT, a 5:4 panel, a box capped below 1080 - gets the STOCK files, so
 * the game's own menu lists its own default modes (1600x1200 at entry 9), not
 * a 1920x1080 it must never pick. User, 2026-11-13, on .123's CRT: "just make
 * sure the default resolutions are available - not the 1080p ones".
 */
GR_FN int gr_variant_want_wide(int q2wide)
{
    return q2wide == 9;
}

typedef struct {
    const char *title;      /* library title directory, exact case          */
    unsigned char op;
    const char *file;       /* path relative to the title root, or reg root */
    const char *arg1;
    const char *arg2;
    const char *arg3;
} gr_rule_t;

/*
 * The one place a title's resolution recipe is written down for the agent.
 *
 * IT COVERS PERSISTENT CONFIG ONLY - a file in the tree or a registry value.
 * A title whose mode is set purely on a COMMAND LINE (Quake 1's GLQUAKE.EXE
 * -width, Hexen II, Descent 3, Halo, Doom 3, Jedi Academy's +set) is NOT
 * here and must not be: there is nothing on disk for this pass to write, and
 * inventing a config file the engine does not read would be a change that
 * looks like a fix and is not. Those titles are served by FLEETRES.BAT in
 * their launcher, which is why that mechanism stays.
 *
 * Every row mirrors a launcher line that stage-fleetres.py generates, and
 * tests/python/test_gameres_mirror.py fails if the two disagree - so this is
 * a second COPY of one decision, never a second decision.
 */
GR_DATA const gr_rule_t gr_rules[] = {

/* --- GoldSrc: Half-Life, Counter-Strike 1.6, and every mod on the box ---
 *
 * THE REASON THIS WHOLE PASS EXISTS. There is no Software\Valve\CounterStrike
 * key - read live on .240 - so every GoldSrc title on a machine shares this
 * one. HalfLife1/install.reg pins it to 1024x768 and gs_merge_reg() re-applies
 * that on EVERY sync, so a 1080p box is actively re-pinned to 1024x768 and the
 * launcher cannot undo it (install.reg's own comment records that CS "ignores
 * -w/-h on the command line for the same reason").
 *
 * THE PAIR IS THE WIDESCREEN ONE, AND THAT IS A DELIBERATE CHOICE BETWEEN TWO
 * ENGINES SHARING ONE KEY:
 *   * Counter-Strike 1.6 renders true widescreen and CANNOT override this from
 *     its command line. If the shared key is 4:3, CS is 4:3, full stop.
 *   * WON Half-Life is 4:3-only - handed a 16:9 mode it falls to the BOTTOM of
 *     its table, 400x300, and takes the desktop with it (measured on .240) -
 *     but its launcher passes `-w %FR_W43% -h %FR_H43%` explicitly and that
 *     DOES win for that engine (same measurement, .240: -w 1280 -h 960 gave a
 *     correct 1280x960 desktop and window).
 * So the key carries the value only one of the two can use, and the other
 * corrects itself per launch. Getting this backwards is silent on a 4:3 box
 * and wrong on every widescreen one.
 *
 * ScreenWidth/ScreenHeight are the WON LAUNCHER's values and EngineModeW/H the
 * ENGINE's; both halves have to agree or the engine comes up at its own 400x300
 * default (A/B'd on .133). EngineType 1 = hardware/OpenGL, from that same A/B.
 */
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "ScreenWidth",      "dword:%W%" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "ScreenHeight",     "dword:%H%" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "ScreenBPP",        "dword:32" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "ScreenWindowed",   "dword:0" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineModeW",      "dword:%W%" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineModeH",      "dword:%H%" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineModeBPP",    "dword:32" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineModeWindowed", "dword:0" },
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineType",       "dword:1" },
/* EngineGLDriver: "Default" means the system opengl32. On .143 Half-Life came
 * up in-game at 400x300 with a leftover "3dfxgl.dll" here - a dead GL driver
 * name on that box's GeForce 6800. Any machine that ever ran a 3dfx card can
 * carry that poison, so it is pinned rather than left alone. */
{ "CounterStrike16", GR_OP_REG, "HKCU", "Software\\Valve\\Half-Life\\Settings", "EngineGLDriver",   "sz:Default" },

/* --- id Tech 3, r_mode -1 branch present (measured: quake3.exe, ioquake3,
 *     jasp.exe, jamp.exe all reach 1920x1080 this way) --------------------
 *
 * These cvars are CVAR_LATCH - read once at renderer init - and the staged
 * autoexec.cfg execs fleetres.cfg as its LAST line, so this file overrides
 * whatever the box's own config wrote earlier in the same pass. Writing it at
 * sync time means it is already correct before the title's first launch. */
{ "Quake3-TeamArena", GR_OP_CFG, "baseq3\\fleetres.cfg", NULL, NULL, NULL },
{ "Quake3-TeamArena", GR_OP_CFG, "missionpack\\fleetres.cfg", NULL, NULL, NULL },
{ "JediAcademy",      GR_OP_CFG, "base\\fleetres.cfg", NULL, NULL, NULL },

/* --- SoF2 and RTCW: r_mode -1 too (2026-09-29) --------------------------
 * These two sat on a plain Q3MODE index for a month on the reading that their
 * fork has no -1 branch. Both measurements were real and both readings wrong:
 * sof2mp.exe's 640x480 was r_mode's registered MINIMUM of 3.0 (file 0xBA614,
 * patched to -1.0 in the staged exe by provisioning/patches/idtech3-kin), and
 * RTCW's was the first-run Com_SetRecommended pass, which the launchers now
 * skip with +set com_recommendedSet 1. All four exes verified at 1920x1080 on
 * .240 through -1.
 *
 * SoF2 takes the STANDARD body - both of its launchers write exactly it, where
 * until now SP and MP wrote two different bodies to this one file. RTCW's is
 * the same minus cg_fov, the verified .240 configuration; gr_w_cfg() checks
 * each line for presence, so it must stay a subset of what ALL FOUR RTCW
 * launchers echo into Main\\fleetres.cfg. */
{ "SoldierOfFortune2",          GR_OP_CFG, "base\\fleetres.cfg", NULL, NULL, NULL },
{ "ReturnToCastleWolfenstein",  GR_OP_CFG, "Main\\fleetres.cfg", "idtech3-custom-nofov", NULL, NULL },

/* --- id Tech 2: a FIXED table indexed by gl_mode, no custom mode. The staged
 *     exes are PATCHED so entry 9 is 1920x1080 (provisioning/patches/idtech2),
 *     so the body writes %Q2WIDE% - 9 on a 16:9 box that offers 1920x1080,
 *     else the largest correctly proportioned 4:3 entry up to 8, never 9.
 *     Every mod directory needs its own copy - covering base/ alone left
 *     Wages of SiN pinned at 1024x768 on every box. */
{ "Quake2Complete", GR_OP_CFG, "baseq2\\fleetres.cfg", "idtech2", NULL, NULL },
{ "Quake2Complete", GR_OP_CFG, "xatrix\\fleetres.cfg", "idtech2", NULL, NULL },
{ "Quake2Complete", GR_OP_CFG, "rogue\\fleetres.cfg",  "idtech2", NULL, NULL },
{ "Quake2Complete", GR_OP_CFG, "ctf\\fleetres.cfg",    "idtech2", NULL, NULL },
{ "SiNGold",          GR_OP_CFG, "base\\fleetres.cfg", "idtech2", NULL, NULL },
{ "SiNGold",          GR_OP_CFG, "2015\\fleetres.cfg", "idtech2", NULL, NULL },
{ "SoldierOfFortune", GR_OP_CFG, "base\\fleetres.cfg", "idtech2", NULL, NULL },
/* ...and WHICH exe: the library ships both the stock files and the patched
 * (1920x1080-at-9) ones under fleetres-res\, and the active name is set per
 * box. The menu files the patch ADDS (SiN's loose main.mnu, SoF's pak2.pak)
 * exist only on a wide box. Rows are paired with the cfg rows above: one
 * decision (gr_variant_want_wide(q2wide)), so a box can never run the stock
 * exe with gl_mode 9 or the wide exe while its menu says 1600x1200. */
{ "Quake2Complete",   GR_OP_VARIANT, "quake2.exe",            "fleetres-res\\wide\\quake2.exe",            "fleetres-res\\stock\\quake2.exe", NULL },
{ "SiNGold",          GR_OP_VARIANT, "sin.exe",               "fleetres-res\\wide\\sin.exe",               "fleetres-res\\stock\\sin.exe",    NULL },
{ "SiNGold",          GR_OP_VARIANT, "base\\menus\\main.mnu", "fleetres-res\\wide\\base\\menus\\main.mnu", "",                                NULL },
{ "SiNGold",          GR_OP_VARIANT, "2015\\menus\\main.mnu", "fleetres-res\\wide\\2015\\menus\\main.mnu", "",                                NULL },
{ "SiNGold",          GR_OP_VARIANT, "ctf\\menus\\main.mnu",  "fleetres-res\\wide\\ctf\\menus\\main.mnu",  "",                                NULL },
{ "SoldierOfFortune", GR_OP_VARIANT, "SoF.exe",               "fleetres-res\\wide\\SoF.exe",               "fleetres-res\\stock\\SoF.exe",    NULL },
{ "SoldierOfFortune", GR_OP_VARIANT, "base\\pak2.pak",        "fleetres-res\\wide\\base\\pak2.pak",        "",                                NULL },

/* --- Serious Engine 1. The mode lives in two files and only one is ours:
 * PersistentSymbols.ini is where the engine SAVES on exit, so anything staged
 * there is overwritten by the first box that runs the game. Game_startup.ini
 * is the engine's own documented hook. sam_iDriver is deliberately NOT written
 * - that is a renderer choice the engine makes for itself. (In this build
 * sam_iDriver=1 is the 3dfx MiniGL, 3DFXVGL.DLL - NOT Direct3D, as this
 * comment used to say. The Win7 "unable to find display mode with OpenGL
 * acceleration" that was blamed on the OpenGL path was gfx_iRefreshRate:
 * see gr_se1_hz.) */
{ "SeriousSamFirstEncounter",  GR_OP_CFG, "Scripts\\Game_startup.ini", "ssam", NULL, NULL },
{ "SeriousSamSecondEncounter", GR_OP_CFG, "Scripts\\Game_startup.ini", "ssam-tse", NULL, NULL },

/* --- Unreal Engine 1 / 2. The engine rewrites its .ini on exit, so the
 *     launcher writes it too; this makes it right before the first launch. */
{ "UnrealGold",          GR_OP_INI, "System\\Unreal.ini",            "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "UnrealGold",          GR_OP_INI, "System\\Unreal.ini",            "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "UnrealGold",          GR_OP_INI, "System\\Unreal.ini",            "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
{ "UnrealGold",          GR_OP_INI, "System\\Unreal.ini",            "GlideDrv.GlideRenderDevice", "RefreshRate", "%GLIDEHZ%" },
{ "UnrealTournament",    GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "UnrealTournament",    GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "UnrealTournament",    GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
{ "UnrealTournament436", GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "UnrealTournament436", GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "UnrealTournament436", GR_OP_INI, "System\\UnrealTournament.ini",  "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
/* GlideDrv's refresh (gr_glide_hz): the Voodoo boxes render UT 436 through
 * GlideDrv - from UnrealTournament.ini (the Play and Join launchers write the
 * same value at every start) or the "3dfx Voodoo" launcher's Voodoo.ini
 * (-INI=Voodoo.ini, its own 640x480 for a slow CPU, left alone: only the rate
 * is per box; nothing else writes it). 469e (UnrealTournament) has no rule: it
 * needs SSE2, which no box with Glide silicon has. */
{ "UnrealTournament436", GR_OP_INI, "System\\UnrealTournament.ini",  "GlideDrv.GlideRenderDevice", "RefreshRate", "%GLIDEHZ%" },
{ "UnrealTournament436", GR_OP_INI, "System\\Voodoo.ini",            "GlideDrv.GlideRenderDevice", "RefreshRate", "%GLIDEHZ%" },
{ "UT2004",              GR_OP_INI, "System\\UT2004.ini",            "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "UT2004",              GR_OP_INI, "System\\UT2004.ini",            "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "UT2004",              GR_OP_INI, "System\\UT2004.ini",            "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
{ "UT2003",              GR_OP_INI, "System\\UT2003.ini",            "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "UT2003",              GR_OP_INI, "System\\UT2003.ini",            "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "UT2003",              GR_OP_INI, "System\\UT2003.ini",            "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
{ "DeusEx",              GR_OP_INI, "SYSTEM\\DeusEx.ini",            "WinDrv.WindowsClient", "FullscreenViewportX", "%W%" },
{ "DeusEx",              GR_OP_INI, "SYSTEM\\DeusEx.ini",            "WinDrv.WindowsClient", "FullscreenViewportY", "%H%" },
{ "DeusEx",              GR_OP_INI, "SYSTEM\\DeusEx.ini",            "WinDrv.WindowsClient", "StartupFullscreen",   "True" },
{ "DeusEx",              GR_OP_INI, "SYSTEM\\DeusEx.ini",            "GlideDrv.GlideRenderDevice", "RefreshRate", "%GLIDEHZ%" },

/* --- Westwood. Tiberian Sun's own Display Options list stops at 800x600 and
 *     the engine renders 1920x1080 anyway, because the CnCNet patch reads
 *     SUN.INI directly and bypasses that list. */
{ "TiberianSun", GR_OP_INI, "SUN.INI",   "Video", "ScreenWidth",     "%W%" },
{ "TiberianSun", GR_OP_INI, "SUN.INI",   "Video", "ScreenHeight",    "%H%" },
{ "TiberianSun", GR_OP_INI, "SUN.INI",   "Video", "AllowHiResModes", "yes" },
{ "RedAlert2",   GR_OP_INI, "RA2.INI",   "Video", "ScreenWidth",     "%W%" },
{ "RedAlert2",   GR_OP_INI, "RA2.INI",   "Video", "ScreenHeight",    "%H%" },
{ "RedAlert2",   GR_OP_INI, "RA2MD.INI", "Video", "ScreenWidth",     "%W%" },
{ "RedAlert2",   GR_OP_INI, "RA2MD.INI", "Video", "ScreenHeight",    "%H%" },

/* --- Engines that keep the mode ONLY in the registry, where nothing that
 *     ships in the tree can reach it and a box inherits whatever stale hive it
 *     happens to have. Both had install.reg pinning 800x600 on all eight. */
{ "MaxPayne",           GR_OP_REG, "HKCU", "Software\\Remedy Entertainment\\Max Payne\\Video Settings", "Display Width",  "dword:%W%" },
{ "MaxPayne",           GR_OP_REG, "HKCU", "Software\\Remedy Entertainment\\Max Payne\\Video Settings", "Display Height", "dword:%H%" },
{ "RedFaction",         GR_OP_REG, "HKLM", "SOFTWARE\\Volition\\Red Faction", "Resolution Width",     "dword:%W%" },
{ "RedFaction",         GR_OP_REG, "HKLM", "SOFTWARE\\Volition\\Red Faction", "Resolution Height",    "dword:%H%" },
{ "RedFaction",         GR_OP_REG, "HKLM", "SOFTWARE\\Volition\\Red Faction", "Resolution Bit Depth", "dword:32" },
{ "HiddenAndDangerous", GR_OP_REG, "HKLM", "Software\\Lonely Cat Games\\Hidden and Dangerous Deluxe\\Config", "Display width",    "dword:%W%" },
{ "HiddenAndDangerous", GR_OP_REG, "HKLM", "Software\\Lonely Cat Games\\Hidden and Dangerous Deluxe\\Config", "Display height",   "dword:%H%" },
{ "HiddenAndDangerous", GR_OP_REG, "HKLM", "Software\\Lonely Cat Games\\Hidden and Dangerous Deluxe\\Config", "Display bitdepth", "dword:32" },
{ "HiddenAndDangerous", GR_OP_REG, "HKLM", "Software\\Lonely Cat Games\\Hidden and Dangerous Deluxe\\Config", "Fullscreen",       "dword:1" },

/* --- Line-oriented configs that are not INI-shaped. */
/* Dark engine WITH NewDark (Thief 2 has D3DX9_43.dll and NVScript.osm): any
 * mode the box offers. */
{ "Thief2", GR_OP_SETLINE, "cam.cfg", "game_screen_size", "game_screen_size %W% %H%", NULL },
/* Dark engine WITHOUT NewDark (System Shock 2, Thief Gold): the SAME
 * game_screen_size line, honoured up to 1024x768 (gr_dark_sel) - the format
 * the games write back themselves on exit, so the two agree byte for byte.
 * Until 2026-12-08 both were registered incapable ("640x480, no resolution
 * cvar") and every box started them at 640x480. */
{ "SystemShock2", GR_OP_SETLINE, "cam.cfg", "game_screen_size", "game_screen_size %DARKW% %DARKH%", NULL },
{ "ThiefGold",    GR_OP_SETLINE, "cam.cfg", "game_screen_size", "game_screen_size %DARKW% %DARKH%", NULL },
/* LithTech 1.0 needs the double quotes its own format uses. */
{ "Shogo",  GR_OP_SETLINE, "autoexec.cfg", "screenwidth",  "\"screenwidth\" \"%W%\"",  NULL },
{ "Shogo",  GR_OP_SETLINE, "autoexec.cfg", "screenheight", "\"screenheight\" \"%H%\"", NULL },
/* Refractor 1. A box that has opened the video menu reads Custom, so writing
 * only Default is a silent half-fix. */
{ "BF1942", GR_OP_SETLINE, "Mods\\bf1942\\Settings\\Profiles\\Default\\Video.con", "game.setGameDisplayMode", "game.setGameDisplayMode %W% %H% 32 0", NULL },
{ "BF1942", GR_OP_SETLINE, "Mods\\bf1942\\Settings\\Profiles\\Custom\\Video.con",  "game.setGameDisplayMode", "game.setGameDisplayMode %W% %H% 32 0", NULL },
/* CryEngine 1. */
{ "FarCry", GR_OP_SETLINE, "System.cfg", "r_Width",  "r_Width = \"%W%\"",  NULL },
{ "FarCry", GR_OP_SETLINE, "System.cfg", "r_Height", "r_Height = \"%H%\"", NULL },

/* --- DXX-Rebirth writes DESCENT.CFG as bare `ResolutionX=1024` with NO
 *     [section] header, so WritePrivateProfileString cannot address it and a
 *     first-token match cannot either - the whole "ResolutionX=1024" is one
 *     whitespace token. Split at the '=' instead. Descent 1's DOSBox
 *     launchers are a different engine in the same tree; only the native
 *     Rebirth build reads this file. */
{ "Descent1", GR_OP_KV, "DESCENT.CFG", "ResolutionX", "%W%", NULL },
{ "Descent1", GR_OP_KV, "DESCENT.CFG", "ResolutionY", "%H%", NULL },
{ "Descent2", GR_OP_KV, "DESCENT.CFG", "ResolutionX", "%W%", NULL },
{ "Descent2", GR_OP_KV, "DESCENT.CFG", "ResolutionY", "%H%", NULL },

/* --- DOSBox. `fullresolution=original` changes the WHOLE DESKTOP to the DOS
 *     mode - on a 16:9 LCD that is a stretched 640x480 upscale left behind
 *     after a crash (measured on .145 with DISPLAYCFG). `desktop` keeps the
 *     desktop mode and lets DOSBox pillarbox correctly with aspect=true. On a
 *     CRT `original` is still right, which is exactly why it cannot be a
 *     staged constant. */
{ "Carmageddon1",          GR_OP_INI, "dosboxCarma.conf",       "sdl", "fullresolution", "%DOSFULLRES%" },
{ "RedneckRampage",        GR_OP_INI, "dosboxRR.conf",          "sdl", "fullresolution", "%DOSFULLRES%" },
{ "Descent1",              GR_OP_INI, "dosboxD1.conf",          "sdl", "fullresolution", "%DOSFULLRES%" },
{ "MasterOfOrionII",       GR_OP_INI, "dosboxMOO2.conf",        "sdl", "fullresolution", "%DOSFULLRES%" },
{ "Daggerfall",            GR_OP_INI, "dosbox_daggerfall.conf", "sdl", "fullresolution", "%DOSFULLRES%" },
{ "ShadowWarrior",         GR_OP_INI, "dosbox_swarrior.conf",   "sdl", "fullresolution", "%DOSFULLRES%" },
{ "WarcraftOrcsAndHumans", GR_OP_INI, "dosboxWC1.conf",         "sdl", "fullresolution", "%DOSFULLRES%" },

/* --- Turok 2 keeps ONE BOOLEAN PER MODE in Data\config.ned, chosen from a
 *     fixed list compiled into Video_D3D.dll. There is no width/height pair
 *     and no 1080p entry, so the honest best is the largest 4:3 mode on that
 *     list the box can drive - which is exactly "offer the resolutions the
 *     monitor supports" for an engine that enumerates rather than accepts.
 *     1280x1024 is deliberately never selected: it is 5:4, and a 5:4 mode on
 *     a 4:3 or 16:9 panel is the squashed picture this mechanism removes.
 *     The pick is gr_turok2_sel() - the launcher's own ladder. Until
 *     2026-09-29 these rows used %SEL43%, which on a 1080p box (4:3 target
 *     1280x960, not on Turok's list) switched EVERY mode off, while the
 *     launcher switched 1024x768 on: the two rewrote config.ned in turn. */
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\320^x^240",   "Acclaim\\Turok\\VideoD3D\\320^x^240 0",                 NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\512^x^384",   "Acclaim\\Turok\\VideoD3D\\512^x^384 0",                 NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\640^x^480",   "Acclaim\\Turok\\VideoD3D\\640^x^480 %T2SEL:640%",       NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\800^x^600",   "Acclaim\\Turok\\VideoD3D\\800^x^600 %T2SEL:800%",       NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\1024^x^768",  "Acclaim\\Turok\\VideoD3D\\1024^x^768 %T2SEL:1024%",     NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\1280^x^1024", "Acclaim\\Turok\\VideoD3D\\1280^x^1024 0",               NULL },
{ "Turok2", GR_OP_SETLINE, "Data\\config.ned", "Acclaim\\Turok\\VideoD3D\\Windowed",    "Acclaim\\Turok\\VideoD3D\\Windowed 0",                  NULL }
};

#define GR_RULE_COUNT ((int)(sizeof(gr_rules) / sizeof(gr_rules[0])))

GR_FN int gr_ieq(const char *a, const char *b)
{
    while (*a && *b) {
        int x = (unsigned char)*a, y = (unsigned char)*b;
        if (x >= 'A' && x <= 'Z') x += 'a' - 'A';
        if (y >= 'A' && y <= 'Z') y += 'a' - 'A';
        if (x != y)
            return 0;
        a++;
        b++;
    }
    return *a == *b;
}

/*
 * Which title's rule OWNS this registry value, if any? root is "HKLM" or
 * "HKCU", subkey below it, name the value name - all compared
 * case-insensitively, as the registry does.
 *
 * WHY GAMESYNC ASKS. A staged install.reg is a byte-identical constant: the
 * CounterStrike16 one pins HKCU\Software\Valve\Half-Life\Settings ScreenWidth
 * at 800, HalfLife1's at 1024, MaxPayne's and HiddenAndDangerous's their
 * Display Width at 800. gs_merge_reg() re-applied that constant on every sync
 * and this pass then put the box's own value back - so a settled box reported
 * "4 value(s) changed" for Counter-Strike (and 2 each for Max Payne and H&D)
 * forever (.110, agent 1.90.0, 2026-09-28). A value a rule here owns is the
 * box's, not the library's: the merge keeps what this pass last set.
 */
GR_FN const char *gr_reg_owner(const char *root, const char *subkey, const char *name)
{
    int i;
    if (!root || !subkey || !name)
        return NULL;
    for (i = 0; i < GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        if (r->op != GR_OP_REG || !r->file || !r->arg1 || !r->arg2)
            continue;
        if (gr_ieq(r->file, root) && gr_ieq(r->arg1, subkey) && gr_ieq(r->arg2, name))
            return r->title;
    }
    return NULL;
}

/*
 * The bodies for GR_OP_CFG. Kept out of the table because they are multi-line
 * and shared between titles; arg1 names which one (NULL = the standard
 * id Tech 3 custom-mode file).
 */
/*
 * NOTE ON REFRESH IN THESE BODIES. They use %FRHZ% - the PERSISTED desktop
 * mode's own rate, which is exactly what FLEETRES publishes as FR_HZ - and
 * NOT %HZ%, the highest rate the panel supports at the target. That looks like
 * the weaker choice and is the correct one: the title's launcher rewrites this
 * same file at every start, so a body carrying a different number from the
 * launcher's would be rewritten by each writer in turn, forever, and the
 * "0 value(s) changed" contract that catches real faults would be dead.
 *
 * The highest supported rate is delivered instead by raising the PERSISTED
 * DESKTOP refresh itself (gameres_raise_refresh) - after which FR_HZ *is* the
 * highest the monitor supports, for every consumer at once, including the
 * engines that have no refresh setting at all. Quake II and GoldSrc were
 * checked: their binaries carry no refresh cvar, only `timerefresh` and
 * `r_norefresh`.
 *
 * The ssam body is the one exception, and it still uses a number FLEETRES
 * publishes: %SE1HZ% = FR_SE1HZ - 0 on Windows Vista and later, where a
 * refresh makes Serious Engine 1 unstartable (gr_se1_hz), and before that a
 * rate the driver lists at %W%x%H% (gr_se1_rate).
 */
GR_FN const char *gr_cfg_body(const char *kind)
{
    if (!kind)
        return "// written by GAMESYNC for this box's monitor - do not edit\n"
               "seta r_mode \"-1\"\n"
               "seta r_customwidth \"%W%\"\n"
               "seta r_customheight \"%H%\"\n"
               "seta r_customaspect \"1\"\n"
               "seta r_customPixelAspect \"1\"\n"
               "seta r_fullscreen \"1\"\n"
               "seta cg_fov \"%FOV%\"\n"
               "seta r_displayRefresh \"%FRHZ%\"\n";
    /* The standard body minus cg_fov - RTCW, verified at 1920x1080 on .240
     * without one (its default 90 is vert- at 16:9; a value is an untested
     * follow-up). */
    if (!strcmp(kind, "idtech3-custom-nofov"))
        return "// written by GAMESYNC for this box's monitor - do not edit\n"
               "seta r_mode \"-1\"\n"
               "seta r_customwidth \"%W%\"\n"
               "seta r_customheight \"%H%\"\n"
               "seta r_customaspect \"1\"\n"
               "seta r_customPixelAspect \"1\"\n"
               "seta r_fullscreen \"1\"\n"
               "seta r_displayRefresh \"%FRHZ%\"\n";
    if (!strcmp(kind, "idtech2"))
        return "// written by GAMESYNC for this box's monitor - do not edit\n"
               "set gl_mode \"%Q2WIDE%\"\n"
               "set vid_fullscreen \"1\"\n";
    if (!strcmp(kind, "ssam"))
        return "// written by GAMESYNC for this box's monitor - do not edit\n"
               "// PersistentSymbols.ini is NOT the place for this: the engine\n"
               "// rewrites that file on exit and would overwrite the mode.\n"
               "sam_bFullScreen=1;\n"
               "sam_iScreenSizeI=%W%;\n"
               "sam_iScreenSizeJ=%H%;\n"
               "gfx_iRefreshRate=%SE1HZ%;\n";
    /* The Second Encounter's Engine.dll declares gap_iRefreshRate, not the
     * First's gfx_iRefreshRate - on TSE the gfx_ line only logs that the
     * identifier is not declared (.124, 2026-10-03) and the game took the
     * driver's default rate. Both lines, so a launcher-written file and an
     * agent-written one carry the same settings (stage-fleetres.py
     * ssam_startup_ini, engine tse) and VERIFY checks the line the engine
     * reads. No double quotes in this comment: the mirror test reads every
     * quoted string in this function as a body line. */
    if (!strcmp(kind, "ssam-tse"))
        return "// written by GAMESYNC for this box's monitor - do not edit\n"
               "// PersistentSymbols.ini is NOT the place for this: the engine\n"
               "// rewrites that file on exit and would overwrite the mode.\n"
               "sam_bFullScreen=1;\n"
               "sam_iScreenSizeI=%W%;\n"
               "sam_iScreenSizeJ=%H%;\n"
               "gfx_iRefreshRate=%SE1HZ%;\n"
               "gap_iRefreshRate=%SE1HZ%;\n";
    return NULL;
}

/* ================================================================== */
/* VERIFY - is each installed title ACTUALLY set to its resolution?     */
/* ================================================================== */

/*
 * THE COMPARISONS BELOW ARE THE WRITERS' OWN. GAMERES APPLY decides "does
 * this value need writing" and GAMERES VERIFY decides "is this value right";
 * if those were two pieces of code they would drift, and a box could report
 * `0 value(s) changed` and `wrong: 3` at once - or the reverse, which is worse.
 * So gameres.c's writers call these same functions to decide whether to write
 * at all, and VERIFY calls them to report. One answer, two consumers.
 *
 * The three states, and they are defined by what APPLY would do:
 *   OK      APPLY would change nothing.
 *   WRONG   APPLY would write this (a different value, a missing line or key,
 *           a missing fleetres.cfg in a mod directory that exists).
 *   ABSENT  APPLY would count it in `targets_absent`: the file a rule edits
 *           is not in this build, or a cfg's mod directory is not installed.
 * So on a box where APPLY just ran without a failure, WRONG must be 0.
 */
#define GR_ST_OK     0
#define GR_ST_WRONG  1
#define GR_ST_ABSENT 2

GR_FN const char *gr_st_name(int st)
{
    return st == GR_ST_OK ? "ok" : st == GR_ST_ABSENT ? "absent" : "wrong";
}

/* The first whitespace-delimited token of a line, quotes stripped. Stops at
 * CR/LF as well as NUL, so it can be pointed into a whole buffer. */
GR_FN int gr_first_token(const char *line, char *out, int cap)
{
    int n = 0;
    while (*line == ' ' || *line == '\t') line++;
    while (*line && *line != ' ' && *line != '\t' && *line != '\r'
           && *line != '\n') {
        if (*line != '"' && n < cap - 1) out[n++] = *line;
        line++;
    }
    out[n] = 0;
    return n;
}

/*
 * Like gr_first_token, but for the key=value configs where the whole
 * "ResolutionX=1024" is ONE whitespace token and a first-token match therefore
 * never fires. Returns 0 for any line that is not key=value, so a comment or a
 * [section] header can never be overwritten.
 */
GR_FN int gr_first_key(const char *line, char *out, int cap)
{
    int n = 0;
    while (*line == ' ' || *line == '\t') line++;
    while (*line && *line != '=' && *line != ' ' && *line != '\t'
           && *line != '\r' && *line != '\n') {
        if (*line != '"' && n < cap - 1) out[n++] = *line;
        line++;
    }
    while (*line == ' ' || *line == '\t') line++;
    if (*line != '=' || n == 0) { out[0] = 0; return 0; }
    out[n] = 0;
    return n;
}

/* Is this the line a SETLINE (kv=0) or KV (kv=1) rule for `key` owns?
 * Case-insensitive, as the files' own engines read them. */
GR_FN int gr_line_key_is(const char *line, const char *key, int kv)
{
    char tok[160];
    if (kv) gr_first_key(line, tok, (int)sizeof(tok));
    else    gr_first_token(line, tok, (int)sizeof(tok));
    return tok[0] && gr_ieq(tok, key);
}

/* Copy [s, s+n) into out trimmed of surrounding blanks; always terminated. */
GR_FN void gr_copy_trim(const char *s, size_t n, char *out, size_t cap)
{
    if (!out || !cap) return;
    while (n && (*s == ' ' || *s == '\t')) { s++; n--; }
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\r'))
        n--;
    if (n >= cap) n = cap - 1;
    memcpy(out, s, n);
    out[n] = 0;
}

/*
 * SETLINE / KV: the FIRST line whose key matches must be exactly `line`.
 * `buf` is the whole file (len bytes). found gets that first line, trimmed,
 * and *present says whether there was one. A missing key is WRONG - APPLY
 * would append it. This is exactly the test gr_w_line() writes on.
 */
GR_FN int gr_line_check(const char *buf, size_t len, const char *key,
                        const char *line, int kv, char *found, size_t fcap,
                        int *present)
{
    size_t ls = 0, i, ll = strlen(line);
    if (found && fcap) found[0] = 0;
    if (present) *present = 0;
    for (i = 0; i <= len; i++) {
        if (i == len || buf[i] == '\n') {
            size_t body = i;
            if (body > ls && buf[body - 1] == '\r') body--;
            /* the tokenizers stop at CR/LF, so they can read in place */
            if (i > ls && gr_line_key_is(buf + ls, key, kv)) {
                gr_copy_trim(buf + ls, body - ls, found, fcap);
                if (present) *present = 1;
                return (body - ls == ll && memcmp(buf + ls, line, ll) == 0)
                     ? GR_ST_OK : GR_ST_WRONG;
            }
            ls = i + 1;
        }
    }
    return GR_ST_WRONG;
}

/* Does `hay` contain `line` as a WHOLE line? */
GR_FN int gr_has_line(const char *hay, const char *line)
{
    const char *p = hay;
    size_t n = strlen(line);

    if (!n) return 1;
    while ((p = strstr(p, line)) != NULL) {
        int at_start = (p == hay) || p[-1] == '\n' || p[-1] == '\r';
        char after = p[n];
        if (at_start && (after == 0 || after == '\r' || after == '\n'))
            return 1;
        p += n;
    }
    return 0;
}

/*
 * CFG: are the settings `body` needs already present, line by line, comments
 * excluded? NOT a byte comparison - see gr_w_cfg() for why (two writers, two
 * banners). cur == NULL means the file is missing or unreadable: WRONG, APPLY
 * would write it. missing gets the first required line not present.
 */
GR_FN int gr_cfg_check(const char *cur, const char *body, char *missing,
                       size_t mcap)
{
    const char *l = body;
    if (missing && mcap) missing[0] = 0;
    while (*l) {
        const char *e = strchr(l, '\n');
        size_t n = e ? (size_t)(e - l) : strlen(l);
        char one[512];
        if (n && n < sizeof(one) && !(n >= 2 && l[0] == '/' && l[1] == '/')) {
            memcpy(one, l, n);
            one[n] = 0;
            if (!cur || !gr_has_line(cur, one)) {
                gr_copy_trim(one, n, missing, mcap);
                return GR_ST_WRONG;
            }
        }
        if (!e) break;
        l = e + 1;
    }
    return cur ? GR_ST_OK : GR_ST_WRONG;    /* no file: APPLY would write it */
}

/*
 * REG: a rule's "dword:<n>" / "sz:<text>" against what the value holds.
 * have = the value exists; is_dword/is_sz its type; dv/sv its data. found
 * gets the same spelling back ("dword:1024", "sz:Default", "type:3"), or ""
 * when absent. Returns -1 for a spec that is neither form (a rule bug) -
 * gr_w_reg() refuses the same spec. A missing value is WRONG: APPLY creates it.
 */
GR_FN int gr_reg_cmp(const char *spec, int have, int type_is_dword,
                     int type_is_sz, int type_raw, unsigned long dv,
                     const char *sv, char *found, size_t fcap)
{
    if (found && fcap) {
        found[0] = 0;
        if (have) {
            char tmp[300];
            if (type_is_dword)   sprintf(tmp, "dword:%lu", dv);
            else if (type_is_sz) { strcpy(tmp, "sz:"); strncat(tmp, sv ? sv : "", 256); }
            else                 sprintf(tmp, "type:%d", type_raw);
            gr_copy_trim(tmp, strlen(tmp), found, fcap);
        }
    }
    if (strncmp(spec, "dword:", 6) == 0) {
        unsigned long want = strtoul(spec + 6, NULL, 0);
        return (have && type_is_dword && dv == want) ? GR_ST_OK : GR_ST_WRONG;
    }
    if (strncmp(spec, "sz:", 3) == 0)
        return (have && type_is_sz && sv && strcmp(sv, spec + 3) == 0)
             ? GR_ST_OK : GR_ST_WRONG;
    return -1;
}

/* ------------------------------------------------------------------ */
/* what resolution a TITLE is supposed to get on this box               */
/* ------------------------------------------------------------------ */

/*
 * The KIND of target a title is on, from the mechanism that sets its mode:
 * the rule tokens for a config title, the FR_* variable its launcher passes
 * for a launcher title. The kind resolves to a WxH per box (gr_kind_res).
 */
enum {
    GR_TK_NONE = 0,     /* no resolution to speak of                        */
    GR_TK_WIDE,         /* %W%x%H% / FR_W FR_H - the panel's own target      */
    GR_TK_43,           /* %W43% / FR_W43 - a 4:3-only engine               */
    GR_TK_Q2WIDE,       /* gl_mode %Q2WIDE% on a PATCHED id Tech 2 exe      */
    GR_TK_Q2MODE,       /* FR_Q2MODE - a stock id Tech 2 exe                */
    GR_TK_Q3MODE,       /* FR_Q3MODE - an id Tech 3 index                   */
    GR_TK_TUROK,        /* Turok 2's one-boolean-per-mode list              */
    GR_TK_DOS,          /* DOSBox fullresolution - no WxH of its own        */
    GR_TK_DARK          /* %DARKW% - the retail Dark Engine, 1024x768 at most */
};

GR_FN const char *gr_kind_name(int k)
{
    switch (k) {
    case GR_TK_WIDE:   return "wide";
    case GR_TK_43:     return "four_three";
    case GR_TK_Q2WIDE: return "idtech2_q2wide";
    case GR_TK_Q2MODE: return "idtech2_q2mode";
    case GR_TK_Q3MODE: return "idtech3_q3mode";
    case GR_TK_TUROK:  return "turok2_list";
    case GR_TK_DOS:    return "dosbox";
    case GR_TK_DARK:   return "dark_list";
    default:           return "none";
    }
}

/* A config title's kind, read off ITS OWN RULES - so it can never disagree
 * with what APPLY writes. The most specific mechanism wins: a title with
 * both a native-engine rule (%W%) and a DOSBox rule (Descent 1) is WIDE. */
GR_FN int gr_rules_kind(const char *title)
{
    int i, q2 = 0, turok = 0, dark = 0, wide = 0, w43 = 0, dos = 0;
    for (i = 0; i < GR_RULE_COUNT; i++) {
        const gr_rule_t *r = &gr_rules[i];
        const char *a[3];
        int k;
        if (!gr_ieq(r->title, title)) continue;
        if (r->op == GR_OP_CFG) {
            if (r->arg1 && !strcmp(r->arg1, "idtech2")) q2 = 1;
            else wide = 1;          /* the id Tech 3 bodies and ssam: %W% */
            continue;
        }
        a[0] = r->arg1; a[1] = r->arg2; a[2] = r->arg3;
        for (k = 0; k < 3; k++) {
            if (!a[k]) continue;
            if (strstr(a[k], "%Q2WIDE%"))    q2 = 1;
            if (strstr(a[k], "%T2SEL:"))     turok = 1;
            if (strstr(a[k], "%DARKW%") || strstr(a[k], "%DARKH%")) dark = 1;
            if (strstr(a[k], "%W%") || strstr(a[k], "%H%")) wide = 1;
            if (strstr(a[k], "%W43%") || strstr(a[k], "%H43%")) w43 = 1;
            if (strstr(a[k], "%DOSFULLRES%")) dos = 1;
        }
    }
    return q2 ? GR_TK_Q2WIDE : turok ? GR_TK_TUROK : dark ? GR_TK_DARK
         : wide ? GR_TK_WIDE : w43 ? GR_TK_43 : dos ? GR_TK_DOS : GR_TK_NONE;
}

/* The WxH a kind means on this box. 0x0 for DOS/NONE. */
GR_FN gr_res_t gr_kind_res(int kind, const gr_target_t *t)
{
    gr_res_t r;
    r.w = 0; r.h = 0;
    switch (kind) {
    case GR_TK_WIDE:   r.w = t->w;   r.h = t->h;   break;
    case GR_TK_43:     r.w = t->w43; r.h = t->h43; break;
    case GR_TK_Q2WIDE: r = gr_q2wide_res(t->q2wide); break;
    case GR_TK_Q2MODE:
        if (t->q2mode >= 0 && t->q2mode < GR_Q2TAB_N) r = gr_q2tab[t->q2mode];
        break;
    case GR_TK_Q3MODE:
        if (t->q3mode >= 0 && t->q3mode < GR_Q3TAB_N) r = gr_q3tab[t->q3mode];
        break;
    case GR_TK_TUROK:
        r.w = gr_turok2_sel(t->w43); r.h = r.w * 3 / 4; break;
    case GR_TK_DARK:
        r.w = gr_dark_sel(t->w43); r.h = r.w * 3 / 4; break;
    default: break;
    }
    return r;
}

/* Why a kind can land below the panel's own target - said per MECHANISM, so
 * a 4:3 or capped answer is read as the engine's limit, not as a failure. */
GR_FN const char *gr_kind_cap_reason(int kind)
{
    switch (kind) {
    case GR_TK_43:
        return "4:3-only engine: gets the largest classic 4:3 mode the box offers";
    case GR_TK_Q2WIDE:
        return "id Tech 2 fixed mode table: patched entry 9 is 1920x1080 on a "
               "16:9 panel that offers it, else the largest 4:3 entry up to 1280x960";
    case GR_TK_Q2MODE:
        return "stock id Tech 2 fixed mode table: no 16:9 entry, 1600x1200 at most";
    case GR_TK_Q3MODE:
        return "id Tech 3 mode index: fixed table, no custom mode";
    case GR_TK_TUROK:
        return "Turok 2's mode list (Video_D3D.dll) stops at 1024x768 4:3; "
               "1280x1024 is 5:4 and never chosen";
    case GR_TK_DOS:
        return "DOSBox title: the DOS mode is scaled - fullresolution=desktop "
               "on an LCD, original on a CRT";
    case GR_TK_DARK:
        return "retail Dark Engine (no NewDark): game_screen_size takes only its own "
               "table's modes - no 1280x960 - so its 4:3 stops at 1024x768";
    default:
        return "";
    }
}

/*
 * THE TITLES THAT CANNOT BE CONFIGURED AT ALL (PER-TITLE-STATUS.md
 * "incapable"). A register of measurements, not a decision: it only changes
 * how VERIFY words its answer, so a 640x480-only engine is reported as the
 * engine's limit and not as an unmanaged title nobody looked at.
 */
typedef struct { const char *title; const char *target; const char *why; } gr_incap_t;

GR_DATA const gr_incap_t gr_incapable[] = {
    { "StarCraft",      "640x480", "StarCraft 1.16.1 is hard-locked to 640x480" },
    { "JediKnightDF2",  NULL,      "Sith engine: a displayMode index into the 3D device's own list; no width/height to set" },
    { "JediKnightMotS", NULL,      "Sith engine: a displayMode index into the 3D device's own list; no width/height to set" },
    { "Carmageddon2",   NULL,      "Glide-era title: its modes come from the Glide device (512x384/640x480/800x600)" }
};
#define GR_INCAPABLE_N ((int)(sizeof(gr_incapable) / sizeof(gr_incapable[0])))

GR_FN const gr_incap_t *gr_incapable_for(const char *title)
{
    int i;
    for (i = 0; i < GR_INCAPABLE_N; i++)
        if (gr_ieq(gr_incapable[i].title, title))
            return &gr_incapable[i];
    return NULL;
}

/* ------------------------------------------------------------------ */
/* launchers: does each one CALL FLEETRES.BAT, and with what?           */
/* ------------------------------------------------------------------ */

/* The FR_* variables a launcher can hand an engine. */
#define GR_FRV_W       0x01u
#define GR_FRV_W43     0x02u
#define GR_FRV_Q2MODE  0x04u
#define GR_FRV_Q2WIDE  0x08u
#define GR_FRV_Q3MODE  0x10u
#define GR_FRV_DOS     0x20u

typedef struct {
    int      calls;         /* a live line `call ... FLEETRES.BAT`            */
    int      cap_w, cap_h;  /* its `-cap W H`, 0 when none                    */
    unsigned uses;          /* GR_FRV_* seen on live lines                    */
} gr_lscan_t;

/* case-insensitive strstr */
GR_FN const char *gr_istrstr(const char *hay, const char *needle)
{
    size_t n = strlen(needle);
    if (!n) return hay;
    for (; *hay; hay++) {
        size_t k;
        for (k = 0; k < n; k++) {
            int x = (unsigned char)hay[k], y = (unsigned char)needle[k];
            if (!x) return NULL;
            if (x >= 'A' && x <= 'Z') x += 'a' - 'A';
            if (y >= 'A' && y <= 'Z') y += 'a' - 'A';
            if (x != y) break;
        }
        if (k == n) return hay;
    }
    return NULL;
}

/* Is this batch line a comment (REM / ::), after any leading '@' and blanks? */
GR_FN int gr_bat_is_comment(const char *l)
{
    while (*l == ' ' || *l == '\t' || *l == '@') l++;
    if (l[0] == ':' && l[1] == ':') return 1;
    if ((l[0] == 'r' || l[0] == 'R') && (l[1] == 'e' || l[1] == 'E') &&
        (l[2] == 'm' || l[2] == 'M') &&
        (l[3] == 0 || l[3] == ' ' || l[3] == '\t' || l[3] == '.' ||
         l[3] == '\r' || l[3] == '\n'))
        return 1;
    return 0;
}

/*
 * Read a launcher .bat. CALLING FLEETRES.BAT is what counts - a comment that
 * names it, or a FLEETRES.EXE line on its own, sets no FR_* variable. The
 * -cap on that call line is the engine ceiling the launcher asks for
 * (`call "%~dp0FLEETRES.BAT" -cap 1280 960`), which FLEETRES combines with
 * the box's ResCap exactly as gr_launch_cap() does.
 */
GR_FN void gr_launcher_scan(const char *text, gr_lscan_t *o)
{
    const char *p = text;
    memset(o, 0, sizeof(*o));
    while (p && *p) {
        const char *e = p;
        char line[1024];
        size_t n;
        while (*e && *e != '\n') e++;
        n = (size_t)(e - p);
        if (n >= sizeof(line)) n = sizeof(line) - 1;
        memcpy(line, p, n);
        line[n] = 0;
        if (!gr_bat_is_comment(line)) {
            const char *f = gr_istrstr(line, "FLEETRES.BAT");
            if (f && gr_istrstr(line, "call")) {
                const char *c = gr_istrstr(f, "-cap");
                o->calls = 1;
                if (c) {
                    int w = 0, h = 0;
                    if (sscanf(c + 4, "%d %d", &w, &h) == 2 && w > 0 && h > 0) {
                        o->cap_w = w; o->cap_h = h;
                    }
                }
            }
            if (gr_istrstr(line, "%FR_W%") || gr_istrstr(line, "%FR_H%"))
                o->uses |= GR_FRV_W;
            if (gr_istrstr(line, "%FR_W43%") || gr_istrstr(line, "%FR_H43%"))
                o->uses |= GR_FRV_W43;
            if (gr_istrstr(line, "%FR_Q2MODE%"))    o->uses |= GR_FRV_Q2MODE;
            if (gr_istrstr(line, "%FR_Q2WIDE%"))    o->uses |= GR_FRV_Q2WIDE;
            if (gr_istrstr(line, "%FR_Q3MODE%"))    o->uses |= GR_FRV_Q3MODE;
            if (gr_istrstr(line, "%FR_DOSFULLRES%")) o->uses |= GR_FRV_DOS;
        }
        p = *e ? e + 1 : e;
    }
}

/* The kind a launcher's FR_* use means, most specific first. */
GR_FN int gr_launcher_kind(unsigned uses)
{
    if (uses & GR_FRV_Q2WIDE) return GR_TK_Q2WIDE;
    if (uses & GR_FRV_Q2MODE) return GR_TK_Q2MODE;
    if (uses & GR_FRV_Q3MODE) return GR_TK_Q3MODE;
    if (uses & GR_FRV_W)      return GR_TK_WIDE;
    if (uses & GR_FRV_W43)    return GR_TK_43;
    if (uses & GR_FRV_DOS)    return GR_TK_DOS;
    return GR_TK_NONE;
}

/* FLEETRES.EXE's combination of a launcher -cap with the per-box ResCap
 * (fleetres.c: the registry cap wins when it is the smaller). */
GR_FN void gr_launch_cap(int cap_w, int cap_h, int box_w, int box_h,
                         int *out_w, int *out_h)
{
    if (box_w && box_h && (!cap_w || box_w < cap_w)) { cap_w = box_w; cap_h = box_h; }
    *out_w = cap_w;
    *out_h = cap_h;
}

/*
 * THE PER-BOX, PER-TITLE CEILING -  HKLM\Software\RetroAgent\ResCap\<Title>
 * with REG_DWORD values W and H  (GR_RESCAP_SUBKEY below).
 *
 * The two ceilings that existed before this were both wrong for the case that
 * produced it.  A launcher -cap is baked into the STAGED tree, so it is one
 * answer for eight machines; the per-box ResCapW/ResCapH caps EVERY title on
 * the box.  Neither can say "this title, on this machine" - recorded as an open
 * question in the V5 6000 D3D plan (designs/G19.md Q2) before it was needed in
 * anger.
 *
 * It was needed on 2026-12-15: DOOM 3 on .171 (GeForce FX 5500, 509 MB) was
 * being launched at the panel's 1280x960, which that card cannot drive at a
 * playable rate.  The box-wide ResCap of 800x600 it used to carry was correct
 * for its old Voodoo 2 and was cleared when the card changed; putting it back
 * would also drop Quake III, CS 1.6 and UT99 - which are all perfectly happy at
 * 1280x960 there - to 800x600.  Capping DOOM 3 in the staged tree instead would
 * take 2560x1440 away from .252.
 *
 * Smallest ceiling wins, which is the rule the other two already follow: a
 * ceiling exists to protect the hardware, so the most pessimistic one is the
 * one that knows something.  Both W and H must be present and positive - a
 * half-written pair is ignored rather than guessed at, because guessing a
 * height produces a stretched picture and says nothing about why.
 */
#define GR_RESCAP_SUBKEY "ResCap"

GR_FN void gr_title_cap(int cap_w, int cap_h, int box_w, int box_h,
                        int title_w, int title_h, int *out_w, int *out_h)
{
    if (title_w <= 0 || title_h <= 0) { title_w = 0; title_h = 0; }
    gr_launch_cap(cap_w, cap_h, box_w, box_h, &cap_w, &cap_h);
    gr_launch_cap(cap_w, cap_h, title_w, title_h, out_w, out_h);
}

/*
 * One launch.txt data line's first field (the target), in the agent's own
 * reading of the file: blank lines and '#' comments skipped, the field ends
 * at a TAB. *p advances past the line. Returns 0 at the end.
 */
GR_FN int gr_launch_txt_next(const char **p, char *out, size_t cap)
{
    while (**p) {
        const char *l = *p, *e = l, *f;
        size_t n;
        while (*e && *e != '\r' && *e != '\n') e++;
        *p = e;
        while (**p == '\r' || **p == '\n') (*p)++;
        while (*l == ' ' || *l == '\t') l++;
        if (l >= e || *l == '#') continue;
        f = l;
        while (f < e && *f != '\t') f++;
        n = (size_t)(f - l);
        while (n && (l[n - 1] == ' ')) n--;
        if (!n) continue;
        if (n >= cap) n = cap - 1;
        memcpy(out, l, n);
        out[n] = 0;
        return 1;
    }
    return 0;
}

/* ends in .bat, case-insensitively */
GR_FN int gr_is_bat(const char *s)
{
    size_t n = strlen(s);
    return n >= 4 && gr_ieq(s + n - 4, ".bat");
}

#endif /* RETRO_GAMERES_H */
