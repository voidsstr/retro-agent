/* test_icd_cubeface_default.c
 *
 * Guards voodoo-cleanroom ICD 0.1.99's RETROGL_CUBEMAP default (fork
 * retro3dfx-gl, branch retro3dfx-099-facedefault ae3ddc0, user decision
 * 2026-12-18): src/mesa/drivers/glide/fxdoom3.h fxcm_mode (the value: unset /
 * "doom3" -> FXCM_DOOM3) and fxcm_active (the mode the driver runs in: FXCM_DOOM3
 * -> FXCM_FACE inside RETROGL_EMULATE's scope, FXCM_SKIP outside; any explicit
 * value as written), called by fxsetup.c fxDoom3ReadSwitches after fxem_scope.
 *
 * What changed: 0.1.94-0.1.98 drew DOOM 3's skies and glass reflections only
 * with RETROGL_CUBEMAP=face; the default (skip) dropped them before T&L. Face
 * mode's glass matches a full-OpenGL reference since 0.1.97, its FXT1 offset
 * was fixed in 0.1.98 (evidence: voodoo-cleanroom/vcr-kmd/evidence/perf_1217/
 * d3ref), and it costs ~0.1 fps (perf_1217/icd097) - so it is DOOM 3's default.
 * Asserted here: BOTH the new default (face for doom3*.exe) and the old value
 * (skip) - for every process outside the scope, and for a DOOM 3 that writes
 * RETROGL_CUBEMAP=skip, which must still override.
 *
 * TRUE SOURCE when this checkout's fork clone carries fxdoom3.h, else the
 * pinned copy fxdoom3_pin.h (tests/python/test_icd_doom3_source.py keeps them
 * equal). A clone of 0.1.98 or earlier has no FXCM_DOOM3: this test then says
 * so LOUDLY and fails - move the clone to 0.1.99 (fork retro3dfx-099-facedefault
 * or the master that carries it).
 */
#include "munit.h"
#include <string.h>
#include <math.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    define FXCD_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxdoom3.h"
#  endif
#endif
#ifndef FXDOOM3_H
#  include "fxdoom3_pin.h"
#  define FXCD_FROM "pinned copy: tests/native/fxdoom3_pin.h"
#endif

#ifdef FXCM_DOOM3

TEST(header_under_test)
{
   printf("    (%s)\n", FXCD_FROM);
   CHECK(FXCM_OFF == 0 && FXCM_SKIP == 1 && FXCM_FACE == 2 && FXCM_DOOM3 == 3,
         "RETROGL_CUBEMAP values");
}

TEST(unset_and_doom3_are_the_default_value)
{
   int k;
   CHECK_EQ_I(fxcm_mode(NULL, &k), FXCM_DOOM3);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("", &k), FXCM_DOOM3);          CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("  ", &k), FXCM_DOOM3);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("doom3", &k), FXCM_DOOM3);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode(" DOOM3 ", &k), FXCM_DOOM3);   CHECK_EQ_I(k, 1);
   /* an unknown word means the default and says so (k = 0) */
   CHECK_EQ_I(fxcm_mode("sphere", &k), FXCM_DOOM3);    CHECK_EQ_I(k, 0);
   /* the explicit words are unchanged */
   CHECK_EQ_I(fxcm_mode("skip", &k), FXCM_SKIP);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("stub", &k), FXCM_SKIP);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("face", &k), FXCM_FACE);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("0", &k), FXCM_OFF);           CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("off", &k), FXCM_OFF);         CHECK_EQ_I(k, 1);
}

/* the whole decision as fxDoom3ReadSwitches takes it: the image name, the
 * RETROGL_EMULATE scope, then RETROGL_CUBEMAP */
static int
mode_for(const char *exe, const char *emulate, const char *cubemap)
{
   int scope = fxem_in_scope(fxem_mode(emulate, NULL), fxem_exe_is_doom3(exe));
   return fxcm_active(fxcm_mode(cubemap, NULL), scope);
}

TEST(doom3_gets_face_by_default_and_was_skip_before)
{
   /* NEW (0.1.99): DOOM 3, nothing set -> face */
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, NULL), FXCM_FACE);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3_V5.exe", NULL, NULL), FXCM_FACE);
   CHECK_EQ_I(mode_for("d:/x/doom3demo.EXE", "", ""), FXCM_FACE);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", "doom3", "doom3"), FXCM_FACE);
   /* OLD (0.1.94-0.1.98) default, which is what this decision replaced: the
    * same process under the old default value ran skip */
   CHECK_EQ_I(fxcm_active(FXCM_SKIP, 1), FXCM_SKIP);
   CHECK(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, NULL) != FXCM_SKIP,
         "DOOM 3's default is no longer skip");
}

TEST(an_explicit_value_still_overrides_the_default)
{
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, "skip"), FXCM_SKIP);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, " SKIP "), FXCM_SKIP);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, "0"), FXCM_OFF);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", NULL, "face"), FXCM_FACE);
   /* face written by hand applies in every process, as in 0.1.94-0.1.98 */
   CHECK_EQ_I(mode_for("C:\\Games\\Quake3\\quake3.exe", NULL, "face"), FXCM_FACE);
}

TEST(every_other_game_keeps_skip)
{
   CHECK_EQ_I(mode_for("C:\\Games\\Quake3\\quake3.exe", NULL, NULL), FXCM_SKIP);
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\quake3.exe", NULL, NULL), FXCM_SKIP);
   CHECK_EQ_I(mode_for(NULL, NULL, NULL), FXCM_SKIP);   /* image name unknown */
   CHECK_EQ_I(mode_for("", NULL, NULL), FXCM_SKIP);
   /* RETROGL_EMULATE=0 takes DOOM 3 out of the scope: no cube maps are offered,
    * and the default resolves to skip */
   CHECK_EQ_I(mode_for("C:\\Games\\Doom3\\DOOM3.exe", "0", NULL), FXCM_SKIP);
   /* RETROGL_EMULATE=all puts every process in the scope, the same rule as
    * RETROGL_VBO=doom3 (tnl/t_vboguard.h): the default then draws face there */
   CHECK_EQ_I(mode_for("C:\\Games\\Quake3\\quake3.exe", "all", NULL), FXCM_FACE);
}

TEST(fxcm_active_is_the_identity_for_every_mode_the_driver_runs_in)
{
   int in;
   for (in = 0; in <= 1; in++) {
      CHECK_EQ_I(fxcm_active(FXCM_OFF, in), FXCM_OFF);
      CHECK_EQ_I(fxcm_active(FXCM_SKIP, in), FXCM_SKIP);
      CHECK_EQ_I(fxcm_active(FXCM_FACE, in), FXCM_FACE);
      CHECK(fxcm_active(FXCM_DOOM3, in) != FXCM_DOOM3,
            "doom3 is a value, never a mode the driver runs in");
   }
}

MUNIT_MAIN("ICD 0.1.99 RETROGL_CUBEMAP default doom3 (fxdoom3.h fxcm_mode/fxcm_active)", {
   RUN(header_under_test);
   RUN(unset_and_doom3_are_the_default_value);
   RUN(doom3_gets_face_by_default_and_was_skip_before);
   RUN(an_explicit_value_still_overrides_the_default);
   RUN(every_other_game_keeps_skip);
   RUN(fxcm_active_is_the_identity_for_every_mode_the_driver_runs_in);
})

#else  /* a clone of ICD 0.1.98 or earlier */

TEST(the_clone_predates_the_099_default)
{
   printf("    (%s)\n", FXCD_FROM);
   CHECK(0, "fxdoom3.h has no FXCM_DOOM3: this clone predates ICD 0.1.99 - the "
            "RETROGL_CUBEMAP default was NOT checked (move the clone to fork "
            "retro3dfx-099-facedefault / its master)");
}

MUNIT_MAIN("ICD 0.1.99 RETROGL_CUBEMAP default doom3 (fxdoom3.h fxcm_mode/fxcm_active)", {
   RUN(the_clone_predates_the_099_default);
})

#endif
