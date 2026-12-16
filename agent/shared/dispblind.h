/*
 * dispblind.h - is the display this agent can see NOT the box's monitor?
 *               (agent 1.104.2)
 *
 * WHY THIS EXISTS (DELL2-PC, .145, Windows 7 x64, AMD RX 560, 2026-12-15).
 * The box was started in Safe Mode with Networking to get past a black screen.
 * The agent started there too, and everything that measures "this machine"
 * measured the wrong one:
 *
 *   - GAMERES read "NO EDID - assuming a 4:3 tube", 800x600, and rewrote 65
 *     game values to 800x600 (GameResBoot "65 value(s) changed, target 800x600").
 *   - autodeploy then ran two full GAMESYNCs against it (4,323 files, 28 more
 *     resolution values), with a hardware profile of gpu 0000:0000 that gated
 *     one more title than the box really gates.
 *   - hwpublish published that profile to the fleet inventory.
 *
 * In Safe Mode Windows drives the screen with its own VGA driver and never
 * loads the vendor's, so there is no EDID and only the VGA modes; the same is
 * true of a "bcdedit /set vga on" (BASEVIDEO) boot, of a Vista+ session-0
 * process (a virtual 1024x768 - .139, agent 1.100.0), and of a vendor driver
 * that is installed and not running, which leaves Windows drawing with its
 * legacy VGA device (VgaSave): .186's GeForce at Code 43 on Windows 7, .110
 * under XP after a card swap, the same card under XP where it has no driver
 * at all. There the primary display entry carries no PCI id, so the hardware
 * profile names no GPU (gpu 0000:0000) - see db_primary_kind().
 * The reasons below never contain the word "start": autodeploy reads a
 * GAMESYNC START reply containing "started" as a run it began.
 * A measurement that cannot be taken must not be replaced by a guess: callers
 * that would WRITE something derived from the display must leave it alone.
 *
 * This file is the decision only - Win32-free, so tests/native/test_dispblind.c
 * compiles exactly the code the agent runs. agent/src/gameres.c gathers the
 * inputs (GetSystemMetrics(SM_CLEANBOOT), HKLM\SYSTEM\CurrentControlSet\Control
 * \SystemStartOptions, the session id, the EDID probe, the primary display).
 */
#ifndef DISPBLIND_H
#define DISPBLIND_H

#include <string.h>

#define DB_SEEING        0  /* the display is the box's monitor: measure away  */
#define DB_SAFE_MODE     1  /* SM_CLEANBOOT, or SAFEBOOT in SystemStartOptions  */
#define DB_BASEVIDEO     2  /* "vga on" / boot.ini /BASEVIDEO: VGA modes only   */
#define DB_SESSION0      3  /* Vista+ session 0: a virtual 1024x768, no monitor */
#define DB_VGA_FALLBACK  4  /* no EDID, and the PnP "Standard VGA" driver is   */
                            /* the primary display (no vendor driver)          */
#define DB_VGASAVE       5  /* the primary display is Windows' legacy VGA      */
                            /* device (VgaSave) - no PCI id, so no vendor      */
                            /* driver runs it (.186's Code 43, a vcr-kmd       */
                            /* Diag\Disable, a card XP has no driver for)      */

/* What drives the PRIMARY display - see db_primary_kind(). */
#define DB_PRIMARY_VENDOR   0   /* a real display driver                      */
#define DB_PRIMARY_STDVGA   1   /* PnP "Standard VGA Graphics Adapter" (vgapnp)*/
#define DB_PRIMARY_VGASAVE  2   /* the legacy VGA device: no PCI id on NT, or  */
                                /* a DeviceKey ...\VgaSave\...               */

#if defined(__GNUC__)
#  define DB_FN static __attribute__((unused))
#else
#  define DB_FN static
#endif

/* 1 if the whitespace-separated option list `opts` contains `tok` as a whole
 * option, case-insensitively. An option "NAME:VALUE" or "NAME=VALUE" matches
 * on NAME, so "SAFEBOOT" matches " SAFEBOOT:NETWORK " but neither matches
 * "NOSAFEBOOTX". Windows writes SystemStartOptions as " NOEXECUTE=OPTIN
 * SAFEBOOT:NETWORK  BOOTLOG" (leading space, double spaces), and Windows 9x
 * has no such value at all - NULL or "" is simply "no options". */
DB_FN int db_has_option(const char *opts, const char *tok)
{
    size_t tl, i;
    const char *p;

    if (!opts || !tok || !tok[0])
        return 0;
    tl = strlen(tok);
    p = opts;
    for (;;) {
        while (*p == ' ' || *p == '\t' || *p == '/')
            p++;
        if (!*p)
            return 0;
        for (i = 0; i < tl; i++) {
            char a = p[i], b = tok[i];
            if (a >= 'a' && a <= 'z') a = (char)(a - 32);
            if (b >= 'a' && b <= 'z') b = (char)(b - 32);
            if (!a || a != b)
                break;
        }
        if (i == tl && (p[tl] == 0 || p[tl] == ' ' || p[tl] == '\t' ||
                        p[tl] == ':' || p[tl] == '=' || p[tl] == '/'))
            return 1;
        while (*p && *p != ' ' && *p != '\t')
            p++;
    }
}

/* 1 if `needle` occurs in `hay`, case-insensitively (NULL is empty). */
DB_FN int db_contains_ci(const char *hay, const char *needle)
{
    size_t i;

    if (!hay || !needle || !needle[0])
        return 0;
    for (; *hay; hay++) {
        for (i = 0; needle[i]; i++) {
            char a = hay[i], b = needle[i];
            if (a >= 'a' && a <= 'z') a = (char)(a - 32);
            if (b >= 'a' && b <= 'z') b = (char)(b - 32);
            if (!a || a != b)
                break;
        }
        if (!needle[i])
            return 1;
    }
    return 0;
}

/* 1 if a PnP hardware id names a PCI vendor: its FIRST "VEN_" (any case)
 * followed by a non-zero hex number. That is what hwprofile.c's
 * parse_ven_dev() needs - and on NT gpu_identify() takes the GPU's ids from
 * nothing else, so where this is 0 the published profile reads gpu 0000:0000.
 * tests/python/test_gameres_blind_display.py compiles the two side by side. */
DB_FN int db_has_pci_vendor(const char *id)
{
    const char *p;
    unsigned long v = 0;
    int n;

    if (!id)
        return 0;
    for (p = id; *p; p++)
        if ((p[0] == 'V' || p[0] == 'v') && (p[1] == 'E' || p[1] == 'e') &&
            (p[2] == 'N' || p[2] == 'n') && p[3] == '_')
            break;
    if (!*p)
        return 0;
    for (p += 4, n = 0; n < 8; p++, n++) {
        int d;
        if (*p >= '0' && *p <= '9')      d = *p - '0';
        else if (*p >= 'a' && *p <= 'f') d = *p - 'a' + 10;
        else if (*p >= 'A' && *p <= 'F') d = *p - 'A' + 10;
        else break;
        v = v * 16 + (unsigned long)d;
    }
    return v != 0;
}

/* What drives the primary display, from the ONE entry hwprofile.c's
 * gpu_identify() names the GPU from (EnumDisplayDevicesA: the primary entry
 * attached to the desktop, else the first attached one).
 *   nt_console    Windows NT, outside Vista+ session 0. There DeviceID is the
 *                 adapter's PnP id, and an entry with NO PCI vendor is Windows'
 *                 legacy VGA device: DeviceID and DeviceString both empty on
 *                 Windows 7 (DELL2-PC in Safe Mode logged META gpu="" id="")
 *                 and on XP (.110 after a card swap, .186 under XP with a GTX
 *                 1650 - both HWPROFILE gpu=0000:0000 ""). Its DeviceKey does
 *                 not say VgaSave there: XP's is Control\Video\{23A77BF7-ED96-
 *                 40EC-AF06-9B1F4867732A}\0000 (.123, .240), Windows 7 files
 *                 legacy devices under Control\Video\{GUID}\0000 too - which
 *                 is why the id, not the key, decides. Windows 9x leaves
 *                 DeviceID empty for real cards, and session 0's entries were
 *                 never measured here (a session-0 run already holds every
 *                 resolution), so neither applies the id rule.
 *   device_id, device_key, device_string - that entry's strings.
 * The PnP "Standard VGA Graphics Adapter" keeps the card's real PCI id (.195
 * logged HWPROFILE gpu=10DE:1F82 "Standard VGA Graphics Adapter" on 11-12):
 * STDVGA, never VGASAVE - its profile is right, only its EDID may be missing. */
DB_FN int db_primary_kind(int nt_console, const char *device_id,
                          const char *device_key, const char *device_string)
{
    if (db_contains_ci(device_key, "\\VgaSave\\"))
        return DB_PRIMARY_VGASAVE;
    if (nt_console && !db_has_pci_vendor(device_id))
        return DB_PRIMARY_VGASAVE;
    if (db_contains_ci(device_string, "Standard VGA"))
        return DB_PRIMARY_STDVGA;
    return DB_PRIMARY_VENDOR;
}

/* The decision, most fundamental first.
 *   clean_boot      GetSystemMetrics(SM_CLEANBOOT): 0 normal, 1 Safe Mode,
 *                   2 Safe Mode with Networking (Windows 95 and later)
 *   opts            SystemStartOptions, or NULL/"" where there is none
 *   session0        the process runs in Vista+ session 0
 *   probed          the EDID probe has run (the Standard VGA rule needs it)
 *   have_edid       that probe read the monitor's EDID
 *   primary         DB_PRIMARY_*: what drives the primary display
 * VgaSave needs no probe: a vendor driver that is installed and not running
 * leaves the screen on VgaSave whatever EDID the registry still holds - and
 * that stale EDID would otherwise send the panel's native mode into every game
 * while only the VGA modes exist. The PnP Standard VGA driver needs the probe:
 * with an EDID read, the monitor is genuinely there to measure.
 * A real CRT with no EDID on a real driver stays DB_SEEING: that is the
 * "assume a 4:3 tube" case GAMERES was written for, not a blind one. */
DB_FN int db_decide(int clean_boot, const char *opts, int session0,
                    int probed, int have_edid, int primary)
{
    if (clean_boot || db_has_option(opts, "SAFEBOOT"))
        return DB_SAFE_MODE;
    if (db_has_option(opts, "BASEVIDEO"))
        return DB_BASEVIDEO;
    if (session0)
        return DB_SESSION0;
    if (primary == DB_PRIMARY_VGASAVE)
        return DB_VGASAVE;
    if (probed && !have_edid && primary == DB_PRIMARY_STDVGA)
        return DB_VGA_FALLBACK;
    return DB_SEEING;
}

/* Does this verdict also mean the HARDWARE PROFILE is not this box's? In Safe
 * Mode, BASEVIDEO and on VgaSave the vendor display driver is not the one in
 * use, so the active-GPU fields read empty (gpu 0000:0000): anything keyed on
 * the profile - the GAMESYNC capability gate, the published inventory - must
 * wait for the vendor driver. Session 0 and the PnP Standard VGA driver keep
 * the 1.104.1 behaviour (their profile still names the card's PCI ids; only
 * resolutions are held). */
DB_FN int db_profile_untrustworthy(int verdict)
{
    return verdict == DB_SAFE_MODE || verdict == DB_BASEVIDEO ||
           verdict == DB_VGASAVE;
}

/* The profile question on its own - no probe, no session: what GAMESYNC's
 * gs_start() and hwpublish ask before anything keyed on the profile. */
DB_FN int db_profile_verdict(int clean_boot, const char *opts, int primary)
{
    int v = db_decide(clean_boot, opts, 0, 0, 0, primary);
    return db_profile_untrustworthy(v) ? v : DB_SEEING;
}

DB_FN const char *db_why(int verdict)
{
    switch (verdict) {
    case DB_SAFE_MODE:
        return "Windows is in Safe Mode - it drives the screen with its own VGA "
               "driver, so there is no monitor to measure";
    case DB_BASEVIDEO:
        return "Windows booted with base video (bcdedit vga on / BASEVIDEO) - "
               "only the VGA modes exist, so there is no monitor to measure";
    case DB_SESSION0:
        return "this agent runs in Windows session 0, which has no monitor (a "
               "virtual 1024x768)";
    case DB_VGA_FALLBACK:
        return "no EDID and the screen is on Windows' Standard VGA driver - no "
               "vendor display driver is installed, so there is no monitor to "
               "measure";
    case DB_VGASAVE:
        return "the primary display has no PCI id - no vendor driver runs it "
               "(usually Windows' legacy VGA device), so neither monitor nor GPU "
               "can be measured";
    default:
        return "the display is the box's monitor";
    }
}

#endif /* DISPBLIND_H */
