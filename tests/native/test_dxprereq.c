/* test_dxprereq.c - TRUE-SOURCE: compiles the REAL agent/shared/dxprereq.h
 * (agent 1.103.0, the DirectX prerequisite of a staged title).
 *
 * WHY. The user, 2026-12-15: "when half life is installed it also installs
 * the right direct x version - this computer needs direct x 6". What this pins:
 *   - versions compare as numbers in the registry form (4.06.03.0518 = Win98
 *     SE's 6.1a is NEWER than 4.06.02.0436 = the 6.1 redist), so .243 is MET
 *     and nothing runs there;
 *   - DirectX never downgrades: an XP/DX9 box is MET by a 6.1 floor;
 *   - a box with NO DirectX (Windows 95) gets the install;
 *   - a win9x-only redist never runs on NT, and a redist older than the
 *     floor is refused (it would run and change nothing);
 *   - redist.txt parsing refuses a run line that escapes its folder, and
 *     directx_redist names cannot climb out of _redist;
 *   - DXCORE.EXE's answers to DirectSetup (dx_setup_answer): measured in the
 *     Win98 build VM 2026-12-15, DX 6.1's DXSETUP knows no "/silent" (exit -1,
 *     nothing installed) and its "unattendedcore" restarts Windows by itself,
 *     so the redist runs our DXCORE.EXE - which must never say yes to a driver
 *     replacement or a restart, and must say OK only to the install it was
 *     asked for.
 */
#include "munit.h"
#include <string.h>

#include "../../agent/shared/dxprereq.h"

static const char *RD61 =
    "# DirectX 6.1 redistributable, from the NHL 2000 disc\r\n"
    "version\t4.06.02.0436\r\n"
    "run\tDIRECTX\\DXCORE.EXE\r\n"
    "max_os\twin9x\r\n";

TEST(t_versions)
{
    unsigned v[4];
    CHECK((dx_ver_parse("4.06.02.0436", v)) == (1), "dx_ver_parse(\"4.06.02.0436\", v) == 1");
    CHECK((v[1]) == (6), "v[1] == 6"); CHECK((v[3]) == (436), "v[3] == 436");
    CHECK((dx_ver_parse("4.09", v)) == (1), "dx_ver_parse(\"4.09\", v) == 1");
    CHECK((dx_ver_parse("6.1", v)) == (1), "dx_ver_parse(\"6.1\", v) == 1");
    CHECK((dx_ver_parse("", v)) == (0), "dx_ver_parse(\"\", v) == 0");
    CHECK((dx_ver_parse("4", v)) == (0), "dx_ver_parse(\"4\", v) == 0");
    CHECK((dx_ver_parse("4.06.02.0436 beta", v)) == (0), "dx_ver_parse(\"4.06.02.0436 beta\", v) == 0");
    CHECK((dx_ver_parse("DirectX 6", v)) == (0), "dx_ver_parse(\"DirectX 6\", v) == 0");
    /* Win98 SE ships 6.1a: newer than the 6.1 redist */
    CHECK((dx_ver_cmp("4.06.03.0518", "4.06.02.0436")) > (0), "dx_ver_cmp(\"4.06.03.0518\", \"4.06.02.0436\") > 0");
    CHECK((dx_ver_cmp("4.06.02.0436", "4.06.02.0436")) == (0), "dx_ver_cmp(\"4.06.02.0436\", \"4.06.02.0436\") == 0");
    CHECK((dx_ver_cmp("4.05.01.1998", "4.06.02.0436")) < (0), "dx_ver_cmp(\"4.05.01.1998\", \"4.06.02.0436\") < 0");
    /* numeric, not string: 4.10 > 4.9 */
    CHECK((dx_ver_cmp("4.10.0.0", "4.9.0.0")) > (0), "dx_ver_cmp(\"4.10.0.0\", \"4.9.0.0\") > 0");
    CHECK((dx_ver_cmp("4.09.00.0904", "4.06.02.0436")) > (0), "dx_ver_cmp(\"4.09.00.0904\", \"4.06.02.0436\") > 0");
}

TEST(t_redist_parse)
{
    dx_redist_t r;
    CHECK((dx_redist_parse(RD61, &r)) == (1), "dx_redist_parse(RD61, &r) == 1");
    CHECK(!strcmp(r.version, "4.06.02.0436"), r.version);
    CHECK(!strcmp(r.run, "DIRECTX\\DXCORE.EXE"), r.run);
    CHECK(!strcmp(r.max_os, "win9x"), r.max_os);
    CHECK((dx_redist_parse("version\t4.06.02.0436\n", &r)) == (0), "dx_redist_parse(\"version\t4.06.02.0436\n\", &r) == 0");   /* no run */
    CHECK((dx_redist_parse("run\tX.EXE\n", &r)) == (0), "dx_redist_parse(\"run\tX.EXE\n\", &r) == 0");              /* no version */
    CHECK((dx_redist_parse("version\t4.06.02.0436\nrun\t..\\..\\X.EXE\n", &r)) == (0), "dx_redist_parse(\"version\t4.06.02.0436\nrun\t..\\..\\X.EXE\n\", &r) == 0");
    CHECK((dx_redist_parse("version\t4.06.02.0436\nrun\tC:\\X.EXE\n", &r)) == (0), "dx_redist_parse(\"version\t4.06.02.0436\nrun\tC:\\X.EXE\n\", &r) == 0");
    CHECK((dx_redist_parse("version\t4.06.02.0436\nrun\t\\\\srv\\X.EXE\n", &r)) == (0), "dx_redist_parse(\"version\t4.06.02.0436\nrun\t\\\\srv\\X.EXE\n\", &r) == 0");
    /* ".." in the ARGS is not the program path */
    CHECK((dx_redist_parse("version\t4.06.02.0436\nrun\tX.EXE /d ..\n", &r)) == (1), "dx_redist_parse(\"version\t4.06.02.0436\nrun\tX.EXE /d ..\n\", &r) == 1");
    CHECK(!strcmp(r.max_os, ""), r.max_os);
    CHECK((dx_redist_parse(0, &r)) == (0), "dx_redist_parse(0, &r) == 0");
}

TEST(t_names)
{
    CHECK((dx_name_ok("DirectX61")) == (1), "dx_name_ok(\"DirectX61\") == 1");
    CHECK((dx_name_ok("DirectX-7_0a")) == (1), "dx_name_ok(\"DirectX-7_0a\") == 1");
    CHECK((dx_name_ok("")) == (0), "dx_name_ok(\"\") == 0");
    CHECK((dx_name_ok("..\\Halo2")) == (0), "dx_name_ok(\"..\\Halo2\") == 0");
    CHECK((dx_name_ok("a\\b")) == (0), "dx_name_ok(\"a\\b\") == 0");
    CHECK((dx_name_ok("Direct X")) == (0), "dx_name_ok(\"Direct X\") == 0");
}

TEST(t_decide)
{
    dx_redist_t r, old;
    CHECK((dx_redist_parse(RD61, &r)) == (1), "dx_redist_parse(RD61, &r) == 1");
    CHECK((dx_redist_parse("version\t4.05.00.0155\nrun\tX.EXE\nmax_os\twin9x\n", &old)) == (1), "dx_redist_parse(\"version\t4.05.00.0155\nrun\tX.EXE\nmax_os\twin9x\n\", &old) == 1");

    /* no requirement */
    CHECK((dx_decide("", "4.06.03.0518", 1, &r)) == (DX_NONE), "dx_decide(\"\", \"4.06.03.0518\", 1, &r) == DX_NONE");
    CHECK((dx_decide(0, "", 1, &r)) == (DX_NONE), "dx_decide(0, \"\", 1, &r) == DX_NONE");
    /* .243: Win98 SE 6.1a meets a 6.1 floor - nothing runs */
    CHECK((dx_decide("4.06.02.0436", "4.06.03.0518", 1, &r)) == (DX_MET), "dx_decide(\"4.06.02.0436\", \"4.06.03.0518\", 1, &r) == DX_MET");
    /* an XP box with DX9 - never "downgraded", never touched */
    CHECK((dx_decide("4.06.02.0436", "4.09.00.0904", 0, &r)) == (DX_MET), "dx_decide(\"4.06.02.0436\", \"4.09.00.0904\", 0, &r) == DX_MET");
    /* Win98 FE with DX 5.2 -> install */
    CHECK((dx_decide("4.06.02.0436", "4.05.01.1998", 1, &r)) == (DX_INSTALL), "dx_decide(\"4.06.02.0436\", \"4.05.01.1998\", 1, &r) == DX_INSTALL");
    /* Win95 with NO DirectX at all -> install (it needs it most) */
    CHECK((dx_decide("4.06.02.0436", "", 1, &r)) == (DX_INSTALL), "dx_decide(\"4.06.02.0436\", \"\", 1, &r) == DX_INSTALL");
    /* below the floor, no redist named */
    CHECK((dx_decide("4.06.02.0436", "4.05.01.1998", 1, 0)) == (DX_NO_REDIST), "dx_decide(\"4.06.02.0436\", \"4.05.01.1998\", 1, 0) == DX_NO_REDIST");
    /* a redist older than the floor would run and change nothing */
    CHECK((dx_decide("4.06.02.0436", "4.03.00.1096", 1, &old)) == (DX_REDIST_SHORT), "dx_decide(\"4.06.02.0436\", \"4.03.00.1096\", 1, &old) == DX_REDIST_SHORT");
    /* a win9x redist on NT or an unknown OS: never */
    CHECK((dx_decide("4.06.02.0436", "", 0, &r)) == (DX_WRONG_OS), "dx_decide(\"4.06.02.0436\", \"\", 0, &r) == DX_WRONG_OS");
    CHECK((dx_decide("4.06.02.0436", "", -1, &r)) == (DX_WRONG_OS), "dx_decide(\"4.06.02.0436\", \"\", -1, &r) == DX_WRONG_OS");
    /* garbage requirement is reported, not acted on */
    CHECK((dx_decide("DirectX 6", "", 1, &r)) == (DX_BAD_REQ), "dx_decide(\"DirectX 6\", \"\", 1, &r) == DX_BAD_REQ");
    CHECK(!strcmp(dx_decision_name(DX_WRONG_OS), "wrong-os"), dx_decision_name(DX_WRONG_OS));
}

TEST(t_setup_answers)
{
    /* status lines: 0, as DXSETUP's own callback (0x401000) returns */
    CHECK((dx_setup_answer(14, 0)) == (0), "status message -> 0");
    CHECK((dx_setup_answer(0, 0)) == (0), "no message -> 0");
    /* MB_OK carries icon bits as a question (a bare 0 IS the status form,
     * above) -> IDOK */
    CHECK((dx_setup_answer(10, 0x10)) == (DX_IDOK), "MB_OK|MB_ICONSTOP -> IDOK");
    CHECK((dx_setup_answer(10, 0x30)) == (DX_IDOK), "MB_OK|MB_ICONEXCLAMATION -> IDOK");
    /* MB_OKCANCEL: OK only to the install that was asked for */
    CHECK((dx_setup_answer(DX_CB_BEGIN_INSTALL, 0x01)) == (DX_IDOK), "BEGIN_INSTALL okcancel -> IDOK");
    CHECK((dx_setup_answer(DX_CB_BEGIN_INSTALL_RUNTIME, 0x21)) == (DX_IDOK), "BEGIN_INSTALL_RUNTIME okcancel -> IDOK");
    CHECK((dx_setup_answer(15, 0x01)) == (DX_IDCANCEL), "BEGIN_INSTALL_DRIVERS okcancel -> IDCANCEL (never drivers)");
    CHECK((dx_setup_answer(16, 0x01)) == (DX_IDCANCEL), "BEGIN_RESTORE_DRIVERS okcancel -> IDCANCEL");
    CHECK((dx_setup_answer(12, 0x01)) == (DX_IDCANCEL), "OUTOFDISKSPACE okcancel -> IDCANCEL");
    /* yes/no: always NO - no driver replacement, no restart. The OLD failure
     * (DXSETUP unattendedcore) answered a restart with ExitWindowsEx. */
    CHECK((dx_setup_answer(11, 0x04)) == (DX_IDNO), "CHECK_DRIVER_UPGRADE yesno -> IDNO");
    CHECK((dx_setup_answer(11, 0x03)) == (DX_IDNO), "CHECK_DRIVER_UPGRADE yesnocancel -> IDNO");
    CHECK((dx_setup_answer(DX_CB_BEGIN_INSTALL, 0x24)) == (DX_IDNO), "even BEGIN_INSTALL yesno -> IDNO");
    CHECK((dx_setup_answer(10, 0x04)) != (6), "never IDYES (6)");
    /* errors fail loudly, never retry for ever */
    CHECK((dx_setup_answer(17, 0x02)) == (DX_IDABORT), "FILECOPYERROR abortretryignore -> IDABORT");
    CHECK((dx_setup_answer(17, 0x05)) == (DX_IDCANCEL), "retrycancel -> IDCANCEL");
    CHECK((dx_setup_answer(17, 0x06)) == (DX_IDCANCEL), "unknown type -> IDCANCEL");
    /* the flags are DXSETUP's own "unattendedcore" call: runtime, no drivers */
    CHECK((DX_DSETUP_FLAGS_UNATTENDED_CORE) == (0x40010000UL), "unattended core flags");
    CHECK((DX_DSETUP_FLAGS_UNATTENDED_CORE & 0x18UL) == (0UL), "no DDRAWDRV/DSOUNDDRV bits");
}

/* DXCORE 2 (2026-12-15): DirectX 7's DirectSetup crashed / returned at once
 * when run from \\192.168.1.122\... (the share GAMESYNC runs it from) and
 * installed from a local copy - so DXCORE copies a folder that is not on a
 * fixed disk to %TEMP% and runs that copy with /local. DXCORE 1 ran DirectSetup
 * in place, always: the UNC case below is the one it got wrong. */
TEST(t_local_copy)
{
    const char *unc = "\\\\192.168.1.122\\FILES\\FILES\\GAMES-LIBRARY\\_REDIST\\DIRECTX7\\DIRECTX";
    CHECK((dx_needs_local_copy(unc, 0)) == (1), "UNC share -> copy first (DXCORE 1 ran it in place)");
    CHECK((dx_needs_local_copy(unc, DX_DRIVE_FIXED)) == (1), "UNC -> copy whatever the drive type says");
    CHECK((dx_needs_local_copy("//srv/share/DIRECTX", 0)) == (1), "forward-slash UNC -> copy");
    CHECK((dx_needs_local_copy("C:\\DX7L", DX_DRIVE_FIXED)) == (0), "fixed disk -> run in place (proven)");
    CHECK((dx_needs_local_copy("C:\\WINDOWS\\TEMP\\DXCORE.TMP", DX_DRIVE_FIXED)) == (0), "the copy itself is local");
    CHECK((dx_needs_local_copy("R:\\DX", DX_DRIVE_RAMDISK)) == (0), "RAM disk -> local");
    CHECK((dx_needs_local_copy("Z:\\_redist\\DirectX7\\DIRECTX", 4)) == (1), "mapped network drive -> copy");
    CHECK((dx_needs_local_copy("D:\\DIRECTX", 5)) == (1), "CD-ROM -> copy");
    CHECK((dx_needs_local_copy("A:\\DIRECTX", 2)) == (1), "removable -> copy");
    CHECK((dx_needs_local_copy("Q:\\DIRECTX", 1)) == (1), "no such root -> copy");
    CHECK((dx_needs_local_copy("", DX_DRIVE_FIXED)) == (0), "no folder -> nothing to copy");
    CHECK((dx_needs_local_copy(0, 0)) == (0), "NULL -> nothing to copy");

    CHECK((dx_cmdline_has_local("\"C:\\WINDOWS\\TEMP\\DXCORE.TMP\\DXCORE.EXE\" /local")) == (1), "the child's own command line");
    CHECK((dx_cmdline_has_local("C:\\DX7L\\DXCORE.EXE /LOCAL")) == (1), "any case");
    CHECK((dx_cmdline_has_local("C:\\DX7L\\DXCORE.EXE /local\r\n")) == (1), "trailing CR/LF");
    CHECK((dx_cmdline_has_local("\"x.exe\"/local")) == (1), "right after the quoted name");
    CHECK((dx_cmdline_has_local("\\\\192.168.1.122\\files\\_redist\\DirectX7\\DIRECTX\\DXCORE.EXE")) == (0), "the agent's own launch -> not local");
    CHECK((dx_cmdline_has_local("C:\\DX7L\\DXCORE.EXE /localx")) == (0), "a longer word does not count");
    CHECK((dx_cmdline_has_local("C:\\DX7L\\DXCORE.EXE x/local")) == (0), "inside a word does not count");
    CHECK((dx_cmdline_has_local("\"C:\\odd /local dir\\DXCORE.EXE\"")) == (0), "inside the quoted program name does not count");
    CHECK((dx_cmdline_has_local("")) == (0), "empty");
    CHECK((dx_cmdline_has_local(0)) == (0), "NULL");
}

/* DXCORE.LST (DXCORE 2, 2026-12-15): the second rehearsal copied 771 of
 * DirectX 6.1's 1,469 files by LISTING the share - the listing ended with "no
 * more files" after a dropped SMB session - and called the copy whole. DXCORE
 * now copies exactly the host-written list, and a list without its end line is
 * a list that was cut short. */
TEST(t_manifest)
{
    char l[256];
    unsigned long a = 0, b = 0;
    char *p = 0;

    strcpy(l, "7053745\tdirectx.cab\r");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (1), "a file line (CR dropped)");
    CHECK((a) == (7053745UL), "its size");
    CHECK(!strcmp(p, "directx.cab"), p);
    strcpy(l, "3\tDRIVERS/ENG/ATI.VXD");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (1), "a nested file");
    CHECK(!strcmp(p, "DRIVERS\\ENG\\ATI.VXD"), "slashes become backslashes");
    strcpy(l, "end\t1463\t52869159\r");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (2), "the end line");
    CHECK((a) == (1463UL) && (b) == (52869159UL), "count and total");
    strcpy(l, "");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (0), "blank");
    strcpy(l, "# DXCORE.LST - comment");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (0), "comment");
    strcpy(l, "\r");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (0), "a bare CR is blank");
    /* refused: the whole list is refused with them */
    strcpy(l, "end\t1463");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "end line without the total");
    strcpy(l, "end\t1463\t52869159x");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "end line with junk");
    strcpy(l, "12 A.DLL");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "space, not TAB");
    strcpy(l, "\tA.DLL");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "no size");
    strcpy(l, "12\t");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "no path");
    strcpy(l, "4294967295\tA.DLL");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (1), "the largest DWORD");
    strcpy(l, "4294967296\tA.DLL");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "past 32 bits");
    strcpy(l, "12\t..\\..\\WINDOWS\\SYSTEM\\DDRAW.DLL");
    CHECK((dx_lst_line(l, &a, &b, &p)) == (-1), "a list cannot write outside the copy");
    CHECK((dx_lst_line(0, &a, &b, &p)) == (-1), "NULL");

    CHECK((dx_lst_path_ok("DXCORE.EXE")) == (1), "plain");
    CHECK((dx_lst_path_ok("DRIVERS\\ENG\\ATI.VXD")) == (1), "nested");
    CHECK((dx_lst_path_ok("..A")) == (1), "a name that starts with dots");
    CHECK((dx_lst_path_ok("C:\\X.DLL")) == (0), "drive");
    CHECK((dx_lst_path_ok("\\X.DLL")) == (0), "root");
    CHECK((dx_lst_path_ok("A\\..\\X.DLL")) == (0), "..");
    CHECK((dx_lst_path_ok("A\\.\\X.DLL")) == (0), ".");
    CHECK((dx_lst_path_ok("A\\\\X.DLL")) == (0), "empty segment");
    CHECK((dx_lst_path_ok("A\\")) == (0), "trailing separator");
    CHECK((dx_lst_path_ok("X*.DLL")) == (0), "wildcard");
    /* DXCORE wipes its copy to DX_LST_SEGS_MAX parts: deeper would strand files */
    CHECK((dx_lst_path_ok("A\\B\\C\\D\\E.DLL")) == (1), "five parts");
    CHECK((dx_lst_path_ok("A\\B\\C\\D\\E\\F.DLL")) == (0), "six parts");
    CHECK((dx_lst_path_ok("A/B/C/D/E/F.DLL")) == (0), "six parts, slashes");
    CHECK((dx_lst_path_ok("")) == (0), "empty");
}

MUNIT_MAIN("gamesync: DirectX prerequisite (dxprereq.h)",
    RUN(t_versions);
    RUN(t_redist_parse);
    RUN(t_names);
    RUN(t_decide);
    RUN(t_setup_answers);
    RUN(t_local_copy);
    RUN(t_manifest);
)
