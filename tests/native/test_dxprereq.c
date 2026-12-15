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
 *     directx_redist names cannot climb out of _redist.
 */
#include "munit.h"
#include <string.h>

#include "../../agent/shared/dxprereq.h"

static const char *RD61 =
    "# DirectX 6.1 redistributable, from the NHL 2000 disc\r\n"
    "version\t4.06.02.0436\r\n"
    "run\tDIRECTX\\DXSETUP.EXE /silent\r\n"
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
    CHECK(!strcmp(r.run, "DIRECTX\\DXSETUP.EXE /silent"), r.run);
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

MUNIT_MAIN("gamesync: DirectX prerequisite (dxprereq.h)",
    RUN(t_versions);
    RUN(t_redist_parse);
    RUN(t_names);
    RUN(t_decide);
)
