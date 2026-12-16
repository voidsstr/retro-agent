/* test_dispblind.c - TRUE-SOURCE: compiles agent/shared/dispblind.h, the
 * decision the agent (1.104.2) makes before it writes ANYTHING derived from
 * the display: is the screen it sees the box's monitor?
 *
 * WHY (DELL2-PC, .145, Windows 7 x64, AMD RX 560, 2026-12-15). The box was
 * started in Safe Mode to get past a black screen. The agent ran there and
 * measured the wrong machine: GAMERES rewrote 65 game values to 800x600 from
 * "NO EDID - assuming a 4:3 tube", autodeploy ran two full GAMESYNCs with a
 * gpu 0000:0000 profile, and hwpublish published that profile. A one-time
 * "bcdedit vga on" boot the same evening was the same story (640x480 only).
 *
 * WHAT THIS PINS
 *  1. The real SystemStartOptions strings read on that box decide correctly:
 *     " NOEXECUTE=OPTIN  SAFEBOOT:NETWORK  SOS  BOOTLOG  NOGUIBOOT  BOOTLOGO"
 *     (Safe Mode, read 12-15 20:24), " NOEXECUTE=OPTIN  BASEVIDEO  BOOTLOG"
 *     (the vga-on boot, 21:34) and " NOEXECUTE=OPTIN" (normal, 21:41).
 *  2. Option matching is WHOLE-WORD and case-insensitive: "NOSAFEBOOTX" is not
 *     Safe Mode, "safeboot:minimal" is.
 *  3. A real CRT with no EDID on a real driver stays SEEING - that is the
 *     "assume a 4:3 tube" case GAMERES was written for and must keep.
 *  4. A VgaSave primary (a vendor driver installed but not running - .186 at
 *     Code 43) is blind WITHOUT a probe: a stale EDID in the registry must not
 *     send the panel's native mode into every game while only VGA modes exist.
 *     It is recognised by what makes the profile read gpu 0000:0000 - NO PCI
 *     id on the entry hwprofile names the GPU from (NT, outside session 0) -
 *     because its DeviceKey does not say VgaSave on XP or Windows 7: the
 *     review of 1.104.2 found the key-only test blind to both.
 *  5. Safe Mode, base video and VgaSave distrust the HARDWARE PROFILE (gpu
 *     0000:0000 - GAMESYNC refuses, hwpublish waits); session 0 and the PnP
 *     Standard VGA driver keep the 1.104.1 behaviour for everything but
 *     resolutions.
 *  6. No reason contains the word "start": autodeploy reads a GAMESYNC START
 *     reply containing "started" as a run it began.
 */

#include "munit.h"
#include <string.h>
#include <ctype.h>

#include "../../agent/shared/dispblind.h"

static const char *SAFE_NET = " NOEXECUTE=OPTIN  SAFEBOOT:NETWORK  SOS  BOOTLOG  NOGUIBOOT  BOOTLOGO";
static const char *BASEVID  = " NOEXECUTE=OPTIN  BASEVIDEO  BOOTLOG";
static const char *NORMAL   = " NOEXECUTE=OPTIN";

/* The entry hwprofile.c's gpu_identify() names the GPU from, as the agents
 * logged it ("META gpu=<DeviceString> id=<DeviceID>", fleet logs 2026-12): */
static const char *AMD_ID   = "PCI\\VEN_1002&DEV_67EF&SUBSYS_956D1682&REV_CF";      /* DELL2 RX 560 */
static const char *VCR_ID   = "PCI\\VEN_121A&DEV_0009&SUBSYS_0001121A&REV_01";      /* .124 vcr-kmd */
static const char *C5436_ID = "PCI\\VEN_1013&DEV_00AC&SUBSYS_00000000&REV_00\\BUS_00&DEV_0C&FUNC_00"; /* Win98 */
static const char *GTX_ID   = "PCI\\VEN_10DE&DEV_1F82";  /* .186/.195 GTX 1650 (logged as gpu=10DE:1F82) */
/* XP's legacy VGA device: the DEVICEMAP\VIDEO VgaCompatible key read on .123
 * and .240 - it never names VgaSave. Windows 7 files legacy devices under
 * Control\Video\{GUID}\0000 as well (the GUID is per install; it does not
 * matter to the decision, which is the point). */
static const char *XP_VGA_KEY  = "\\Registry\\Machine\\System\\CurrentControlSet\\Control\\Video\\{23A77BF7-ED96-40EC-AF06-9B1F4867732A}\\0000";
static const char *VIDEO_KEY   = "\\Registry\\Machine\\System\\CurrentControlSet\\Control\\Video\\{GUID}\\0000";
static const char *SVC_VGA_KEY = "\\Registry\\Machine\\System\\CurrentControlSet\\Services\\VgaSave\\Device0";

TEST(t_real_start_options_from_dell2)
{
    CHECK_EQ_I(db_decide(0, SAFE_NET, 0, 0, 0, DB_PRIMARY_VGASAVE), DB_SAFE_MODE);
    CHECK_EQ_I(db_decide(0, BASEVID, 0, 0, 0, DB_PRIMARY_VENDOR), DB_BASEVIDEO);
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 0, 0, DB_PRIMARY_VENDOR), DB_SEEING);
    /* after the probe on the normal boot: EDID read, AMD driver primary */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 1, DB_PRIMARY_VENDOR), DB_SEEING);
}

TEST(t_clean_boot_alone_is_safe_mode)
{
    /* GetSystemMetrics(SM_CLEANBOOT): 1 Safe Mode, 2 with Networking; Windows
     * 9x has no SystemStartOptions at all (NULL or ""). */
    CHECK_EQ_I(db_decide(1, NULL, 0, 0, 0, 0), DB_SAFE_MODE);
    CHECK_EQ_I(db_decide(2, "", 0, 0, 0, 0), DB_SAFE_MODE);
    CHECK_EQ_I(db_decide(0, NULL, 0, 0, 0, 0), DB_SEEING);
    CHECK_EQ_I(db_decide(0, "", 0, 0, 0, 0), DB_SEEING);
}

TEST(t_options_are_whole_words_any_case)
{
    CHECK(db_has_option(" safeboot:minimal", "SAFEBOOT"), "lower case, NAME:VALUE");
    CHECK(db_has_option("SAFEBOOT", "SAFEBOOT"), "alone, no spaces");
    CHECK(db_has_option(" /BASEVIDEO /FASTDETECT", "BASEVIDEO"), "boot.ini style slashes");
    CHECK(db_has_option("  FASTDETECT  basevideo", "BASEVIDEO"), "last, lower case");
    CHECK(!db_has_option(" NOSAFEBOOTX", "SAFEBOOT"), "not a prefix match");
    CHECK(!db_has_option(" SAFEBOOTX", "SAFEBOOT"), "not a longer word");
    CHECK(!db_has_option(" BASEVIDEOX BOOTLOG", "BASEVIDEO"), "not a longer word");
    CHECK(!db_has_option(" NOSAFEBOOT", "SAFEBOOT"), "not the tail of a longer word");
    CHECK(!db_has_option(" NOBASEVIDEO", "BASEVIDEO"), "not the tail of a longer word");
    CHECK(!db_has_option(NORMAL, "SAFEBOOT"), "normal boot");
    CHECK(!db_has_option(NULL, "SAFEBOOT"), "NULL options");
    CHECK(!db_has_option(SAFE_NET, ""), "empty token");
}

TEST(t_order_of_the_reasons)
{
    /* Safe Mode wins over everything it implies (base video, no EDID) */
    CHECK_EQ_I(db_decide(2, " SAFEBOOT:NETWORK BASEVIDEO", 1, 1, 0, DB_PRIMARY_VGASAVE), DB_SAFE_MODE);
    CHECK_EQ_I(db_decide(0, BASEVID, 1, 1, 0, DB_PRIMARY_VGASAVE), DB_BASEVIDEO);
    CHECK_EQ_I(db_decide(0, NORMAL, 1, 1, 0, DB_PRIMARY_VGASAVE), DB_SESSION0);
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 0, DB_PRIMARY_VGASAVE), DB_VGASAVE);
}

TEST(t_vgasave_is_blind_without_a_probe)
{
    /* .186's GeForce at Code 43: the screen is on VgaSave. Blind before the
     * probe AND with an EDID still in the registry - a stale EDID would send
     * 1920x1080 into every game while only the VGA modes exist. */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 0, 0, DB_PRIMARY_VGASAVE), DB_VGASAVE);
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 1, DB_PRIMARY_VGASAVE), DB_VGASAVE);
}

TEST(t_standard_vga_needs_the_probe_and_no_edid)
{
    /* no vendor driver installed: the PnP Standard VGA driver, no EDID */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 0, DB_PRIMARY_STDVGA), DB_VGA_FALLBACK);
    /* before the probe nothing is known about the EDID: not blind yet */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 0, 0, DB_PRIMARY_STDVGA), DB_SEEING);
    /* an EDID read through it: the monitor is there to measure */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 1, DB_PRIMARY_STDVGA), DB_SEEING);
    /* a real CRT with no EDID on a real driver is the 4:3-tube case */
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 0, DB_PRIMARY_VENDOR), DB_SEEING);
}

TEST(t_which_states_distrust_the_profile)
{
    CHECK(db_profile_untrustworthy(DB_SAFE_MODE), "Safe Mode: gpu 0000:0000");
    CHECK(db_profile_untrustworthy(DB_BASEVIDEO), "base video: same");
    CHECK(db_profile_untrustworthy(DB_VGASAVE), "VgaSave: empty DeviceID, gpu 0000:0000");
    CHECK(!db_profile_untrustworthy(DB_SESSION0), "session 0 keeps syncing files");
    CHECK(!db_profile_untrustworthy(DB_VGA_FALLBACK), "Standard VGA keeps the card's PCI ids");
    CHECK(!db_profile_untrustworthy(DB_SEEING), "a normal boot is trusted");
    /* the profile verdict GAMESYNC and hwpublish ask - no probe, no session */
    CHECK_EQ_I(db_profile_verdict(2, "", DB_PRIMARY_VGASAVE), DB_SAFE_MODE);
    CHECK_EQ_I(db_profile_verdict(0, SAFE_NET, DB_PRIMARY_VENDOR), DB_SAFE_MODE);
    CHECK_EQ_I(db_profile_verdict(0, BASEVID, DB_PRIMARY_VENDOR), DB_BASEVIDEO);
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, DB_PRIMARY_VGASAVE), DB_VGASAVE);
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, DB_PRIMARY_STDVGA), DB_SEEING);
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, DB_PRIMARY_VENDOR), DB_SEEING);
}

TEST(t_pci_vendor_is_what_the_profile_needs)
{
    /* hwprofile.c's parse_ven_dev() names the GPU from "VEN_<hex>" - the same
     * strings, the same answer (the Python mirror test compiles both) */
    CHECK(db_has_pci_vendor(AMD_ID), "a vendor driver's id");
    CHECK(db_has_pci_vendor(C5436_ID), "Win98's longer form");
    CHECK(db_has_pci_vendor("pci\\ven_10de&dev_1f82"), "any case");
    CHECK(!db_has_pci_vendor(""), "the legacy VGA device: META gpu=\"\" id=\"\"");
    CHECK(!db_has_pci_vendor(NULL), "NULL is empty");
    CHECK(!db_has_pci_vendor("PCI\\VEN_0000&DEV_0000"), "a zero vendor names no GPU");
    CHECK(!db_has_pci_vendor("PCI\\VEN_&DEV_1F82"), "VEN_ with no number");
    CHECK(!db_has_pci_vendor("ROOT\\LEGACY_VGASAVE\\0000"), "a root-enumerated device");
    CHECK(!db_has_pci_vendor("USB\\VID_17E9&PID_4107"), "VID_ is not VEN_");
}

TEST(t_primary_kind_from_the_real_entries)
{
    /* vendor drivers on NT: real PCI ids */
    CHECK_EQ_I(db_primary_kind(1, AMD_ID, VIDEO_KEY, "AMD Radeon(TM) RX 560 Series"), DB_PRIMARY_VENDOR);
    CHECK_EQ_I(db_primary_kind(1, VCR_ID, VIDEO_KEY, "vcr-kmd Voodoo 5 6000 (open driver)"), DB_PRIMARY_VENDOR);
    /* the PnP Standard VGA driver keeps the card's PCI id (.195, 11-12) */
    CHECK_EQ_I(db_primary_kind(1, GTX_ID, VIDEO_KEY, "Standard VGA Graphics Adapter"), DB_PRIMARY_STDVGA);
    /* the legacy VGA device - empty id and string - on XP and Windows 7 */
    CHECK_EQ_I(db_primary_kind(1, "", XP_VGA_KEY, ""), DB_PRIMARY_VGASAVE);
    CHECK_EQ_I(db_primary_kind(1, "", VIDEO_KEY, ""), DB_PRIMARY_VGASAVE);
    /* ...which the key-only test of the reviewed 1.104.2 could not see */
    CHECK(!db_contains_ci(XP_VGA_KEY, "\\VgaSave\\"), "XP's VgaSave key never says VgaSave");
    /* a key that does say VgaSave is believed wherever it appears */
    CHECK_EQ_I(db_primary_kind(0, "", SVC_VGA_KEY, ""), DB_PRIMARY_VGASAVE);
    /* Windows 9x leaves DeviceID empty for REAL cards: no id rule there */
    CHECK_EQ_I(db_primary_kind(0, "", "", "Cirrus Logic 5446 Compatible Graphics Adapter"), DB_PRIMARY_VENDOR);
    CHECK_EQ_I(db_primary_kind(0, C5436_ID, "", "Cirrus Logic 5436 PCI"), DB_PRIMARY_VENDOR);
    /* session 0 (nt_console 0): not applied - its entries were never measured */
    CHECK_EQ_I(db_primary_kind(0, "", VIDEO_KEY, ""), DB_PRIMARY_VENDOR);
    /* NULL strings are empty strings */
    CHECK_EQ_I(db_primary_kind(1, NULL, NULL, NULL), DB_PRIMARY_VGASAVE);
    CHECK_EQ_I(db_primary_kind(0, NULL, NULL, NULL), DB_PRIMARY_VENDOR);
}

TEST(t_a_dead_vendor_driver_holds_resolutions_and_the_profile)
{
    /* .186 at Code 43 on a NORMAL boot: nothing in SystemStartOptions says so;
     * the primary entry with no PCI id does */
    int k = db_primary_kind(1, "", VIDEO_KEY, "");
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 0, 0, k), DB_VGASAVE);
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, k), DB_VGASAVE);
    /* the same box with its driver working: seeing, trusted */
    k = db_primary_kind(1, GTX_ID, VIDEO_KEY, "NVIDIA GeForce GTX 1650");
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 1, k), DB_SEEING);
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, k), DB_SEEING);
    /* the PnP Standard VGA driver: the profile is right (real ids), only the
     * resolutions wait - and only when the probe found no EDID */
    k = db_primary_kind(1, GTX_ID, VIDEO_KEY, "Standard VGA Graphics Adapter");
    CHECK_EQ_I(db_profile_verdict(0, NORMAL, k), DB_SEEING);
    CHECK_EQ_I(db_decide(0, NORMAL, 0, 1, 0, k), DB_VGA_FALLBACK);
}

static int has_start_word(const char *s)
{
    char low[512];
    size_t i;
    for (i = 0; s[i] && i < sizeof(low) - 1; i++)
        low[i] = (char)tolower((unsigned char)s[i]);
    low[i] = 0;
    return strstr(low, "start") != NULL;
}

TEST(t_reasons_never_say_start_and_are_json_safe)
{
    int v;
    for (v = DB_SEEING; v <= DB_VGASAVE; v++) {
        const char *w = db_why(v);
        CHECK(w && w[0], "every verdict has a reason");
        CHECK(!has_start_word(w),
              "a reason must not contain 'start' - autodeploy reads 'started' as a run it began");
        CHECK(!strchr(w, '"') && !strchr(w, '\\'),
              "reasons are embedded raw in GAMERES APPLY's JSON and GAMESYNC STATUS");
    }
}

MUNIT_MAIN("dispblind (is the display the box's monitor?)",
    RUN(t_real_start_options_from_dell2);
    RUN(t_clean_boot_alone_is_safe_mode);
    RUN(t_options_are_whole_words_any_case);
    RUN(t_order_of_the_reasons);
    RUN(t_vgasave_is_blind_without_a_probe);
    RUN(t_standard_vga_needs_the_probe_and_no_edid);
    RUN(t_which_states_distrust_the_profile);
    RUN(t_reasons_never_say_start_and_are_json_safe);
    RUN(t_pci_vendor_is_what_the_profile_needs);
    RUN(t_primary_kind_from_the_real_entries);
    RUN(t_a_dead_vendor_driver_holds_resolutions_and_the_profile);
)
