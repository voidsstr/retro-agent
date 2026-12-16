/* test_h5_aafilter.c
 *
 * OUR h5 (Voodoo 4/5) Glide's anti-aliasing RESOLVE filters - Quincunx
 * "sharper"/"smoother" and the 8-rooks 8x table (fork voidsstr/retro3dfx-glide,
 * branch retro3dfx-quincunx, glide3x/h5/minihwc/h5aafilter.h; clean-room lane,
 * NOT the vintage retro-3dfx Glide). FX_GLIDE_AA_FILTER / FX_GLIDE_AA_LOD_BIAS
 * / FX_GLIDE_AA8_ROOKS, research voodoo-cleanroom/docs/research/doom3-v5/
 * r08-quincunx-aa.md; the scaler recipe is Quincunx 1.1's (a GPL Glide patch
 * for the Voodoo5 5500).
 *
 * The filter acts at scan-out, so no screenshot can see it - which is why
 * every register value it writes is pinned here:
 *  1. the aaCtrl jitter fields of r08 section 7.1 (2 chips, cfg 3) and 7.3
 *     (4 chips, cfg 7, "Q4 sharper/smoother"), both origins, exactly - and
 *     the stock rows (gpci.c rows 5 and 11 from h3defs.h's strings) they
 *     replace, so the change is visible as old != new;
 *  2. the kernels those tables make: centred on the pixel, and the 1-D taps
 *     r08 lists, computed here independently from the tap model;
 *  3. only FEEDER chips (1, 3) are ever filtered on 4 chips, and every layout
 *     the tables do not cover - cfg 6 banded SLI, cfg 8, no AA, one chip, SLI
 *     with AA, the wrong video merge - is refused with a reason;
 *  4. the 8-rooks table: 8 distinct phases per axis, centred, cfg 8 only;
 *  5. the scaler words (Quincunx 1.1's): a 1:1 step of 0xFFFFF and a start
 *     phase of 0x40000 + extent/2 - simulated through the DDA to land on a
 *     half pixel at every pixel of a line, where the plain 0x40000 drifts
 *     below it; the read-back test; the restore touching only the scaler bits;
 *     the chip checks (2x video mode, chroma, a scaled or windowed overlay);
 *  6. the switch parsers, the LOD table of r08 section 9, the kill switch,
 *     _grAAOffsetValue's aaCtrl word, and the calibration variable names;
 *  7. the write/read-back/restore SEQUENCE over a mock 4-chip board: Q4
 *     sharper writes exactly five registers of feeder chip 1 and nothing else
 *     (no geometry, vidProcCfg last), Q4 smoother never a DAC chip, the
 *     2-chip smoother the master before the slave, the pulse and the
 *     threshold only when asked; a refusal writes nothing; a write that
 *     reaches another chip and a register that does not latch are caught and
 *     rolled back; the close proves the filter still ran, then restores only
 *     the filter's fields; grDisable/grEnable(GR_AA_MULTI_SAMPLE) take it off
 *     and put it back at the swap, a per-frame toggler cannot flood the log,
 *     a resume that fails gives up for the open, and a suspend whose restore
 *     did not read back is retried by the close;
 *  8. review fixes (2026-12-16): after a rollback every UNfiltered chip is
 *     read again, and one a leaked write left changed is a "BOARD STATE
 *     CHANGED" banner, never "rolled back"; a resume is computed and checked
 *     from the chips as they are then (a new format/width written, a feeder
 *     whose processor went off or whose geometry moved refused, no resume
 *     over a restore that did not read back); trace steps (a FlushFileBuffers
 *     each in the DLL) stop with the toggle log lines.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-glide) carries h5aafilter.h, else the pinned byte-identical copy
 * h5aafilter_pin.h; tests/python/test_h5_glide_aafilter.py keeps them equal and
 * pins the glue (hwcaaf.c, gaaf.c) and its hooks.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h"
#    define AAF_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5aafilter.h"
#  endif
#endif
#ifndef H5AAFILTER_H_INCLUDED
#  include "h5aafilter_pin.h"
#  define AAF_FROM "pinned copy: tests/native/h5aafilter_pin.h"
#endif

/* gpci.c GLIDE_34GETENV, as Glide computes a stock row entry from its string */
static unsigned long
glide34(const char *s)
{
   return (unsigned long) ((((signed char) (atof(s) * 16.0f)) + 8) & 0x7f);
}

/* one layout's taps: a point layer is its sample, a bilinear layer the 2x2
 * block s + {0, 16}^2 (Quincunx 1.1's orientation); every layer weighs 1/L */
typedef struct { long x, y; double w; } tap;

static int
taps_of(const h5AafLayoutT *l, tap *t)
{
   unsigned long i;
   int n = 0;
   double lw = 1.0 / (double) l->samples;
   for (i = 0; i < l->samples; i++) {
      if (l->kind[i] == H5AAF_KIND_POINT) {
         t[n].x = l->sx[i]; t[n].y = l->sy[i]; t[n].w = lw; n++;
      } else {
         int dx, dy;
         for (dy = 0; dy <= 16; dy += 16)
            for (dx = 0; dx <= 16; dx += 16) {
               t[n].x = l->sx[i] + dx; t[n].y = l->sy[i] + dy; t[n].w = lw / 4; n++;
            }
      }
   }
   return n;
}

/* the 1-D marginal weight at position p (1/16 px) along x (axis 0) or y */
static double
marginal(const tap *t, int n, int axis, long p)
{
   double w = 0;
   int i;
   for (i = 0; i < n; i++)
      if ((axis ? t[i].y : t[i].x) == p)
         w += t[i].w;
   return w;
}

static int
near(double a, double b)
{
   return a - b < 1e-9 && b - a < 1e-9;
}

static void
check_centred(const h5AafLayoutT *l)
{
   tap t[40];
   int n = taps_of(l, t), i;
   double cx = 0, cy = 0, w = 0;
   for (i = 0; i < n; i++) {
      cx += t[i].x * t[i].w;
      cy += t[i].y * t[i].w;
      w += t[i].w;
   }
   CHECK(near(w, 1.0), "the layers' weights add up to 1");
   CHECK(near(cx, 0.0) && near(cy, 0.0), "the kernel's centroid sits on the pixel point");
}

TEST(header_under_test)
{
   printf("    (%s)\n", AAF_FROM);
   CHECK(H5AAF_STOCK == 0 && H5AAF_QX_SHARP == 1 && H5AAF_QX_SMOOTH == 2, "filter values");
   CHECK(H5AAF_KIND_POINT == 0 && H5AAF_KIND_BILINEAR == 1, "layer kinds");
   CHECK_EQ_U(H5AAF_DDA_STEP, 0x000FFFFFUL);
   CHECK_EQ_U(H5AAF_HALF_PHASE, 0x00040000UL);
   /* h3defs.h's bits (hwcaaf.c re-checks them against SST_* at compile time) */
   CHECK_EQ_U(H5AAF_VPC_HSCALE_EN, 1UL << 14);
   CHECK_EQ_U(H5AAF_VPC_VSCALE_EN, 1UL << 15);
   CHECK_EQ_U(H5AAF_VPC_FILTER_MASK, 3UL << 16);
   CHECK_EQ_U(H5AAF_VPC_2X_MODE, 1UL << 26);
   CHECK_EQ_U(H5AAF_DELTA, 0xFFFFFUL);
   CHECK_EQ_U(H5AAF_DELTA_OFFSET, 0x7FFFFUL);
}

TEST(the_filter_switch_reads_its_words_and_defaults_to_the_stock_merge)
{
   int k;
   CHECK_EQ_I(h5AafFilterParse(NULL, &k), H5AAF_STOCK);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("", &k), H5AAF_STOCK);           CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("  ", &k), H5AAF_STOCK);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("qx_sharp", &k), H5AAF_QX_SHARP); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse(" QX_Sharp ", &k), H5AAF_QX_SHARP); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("qx_smooth", &k), H5AAF_QX_SMOOTH); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("0", &k), H5AAF_STOCK);          CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("off", &k), H5AAF_STOCK);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafFilterParse("stock", &k), H5AAF_STOCK);      CHECK_EQ_I(k, 1);
   /* unknown words fall back to the stock merge and say so */
   CHECK_EQ_I(h5AafFilterParse("quincunx", &k), H5AAF_STOCK);   CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafFilterParse("qx_sharper", &k), H5AAF_STOCK); CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafFilterParse("qx_sharp2", &k), H5AAF_STOCK);  CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafFilterParse("10", &k), H5AAF_STOCK);         CHECK_EQ_I(k, 0);
}

TEST(the_lod_switch_is_none_auto_or_a_clamped_negative_quarter)
{
   int k;
   long q;
   CHECK_EQ_I(h5AafLodParse(NULL, &k, &q), H5AAF_LOD_NONE);  CHECK_EQ_I(k, 1); CHECK_EQ_I(q, 0);
   CHECK_EQ_I(h5AafLodParse("off", &k, &q), H5AAF_LOD_NONE); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafLodParse("0", &k, &q), H5AAF_LOD_NONE);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafLodParse("-0", &k, &q), H5AAF_LOD_NONE);  CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafLodParse("Auto", &k, &q), H5AAF_LOD_AUTO); CHECK_EQ_I(k, 1); CHECK_EQ_I(q, 0);
   CHECK_EQ_I(h5AafLodParse("-0.5", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -2);
   CHECK_EQ_I(h5AafLodParse("-0.75", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -3);
   CHECK_EQ_I(h5AafLodParse("-1", &k, &q), H5AAF_LOD_NUMBER);  CHECK_EQ_I(q, -4);
   CHECK_EQ_I(h5AafLodParse("-1.25", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -5);
   CHECK_EQ_I(h5AafLodParse("-.5", &k, &q), H5AAF_LOD_NUMBER);  CHECK_EQ_I(q, -2);
   CHECK_EQ_I(h5AafLodParse(" -2.0 ", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -8);
   /* nearest quarter, a half away from zero (Glide's own grTexLodBiasValue
    * truncates: -0.75 would become -0.5 there) */
   CHECK_EQ_I(h5AafLodParse("-0.6", &k, &q), H5AAF_LOD_NUMBER);  CHECK_EQ_I(q, -2);
   CHECK_EQ_I(h5AafLodParse("-0.625", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -3);
   /* clamped to -2.0, like the ICD's RETROGL_AA_LOD_BIAS */
   CHECK_EQ_I(h5AafLodParse("-3", &k, &q), H5AAF_LOD_NUMBER);   CHECK_EQ_I(q, -8); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafLodParse("-123456789", &k, &q), H5AAF_LOD_NUMBER); CHECK_EQ_I(q, -8);
   /* positive or not a number: unknown, none applies */
   CHECK_EQ_I(h5AafLodParse("0.5", &k, &q), H5AAF_LOD_NONE);   CHECK_EQ_I(k, 0); CHECK_EQ_I(q, 0);
   CHECK_EQ_I(h5AafLodParse("+1", &k, &q), H5AAF_LOD_NONE);    CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafLodParse("sharp", &k, &q), H5AAF_LOD_NONE); CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafLodParse("-", &k, &q), H5AAF_LOD_NONE);     CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafLodParse("-0.5x", &k, &q), H5AAF_LOD_NONE); CHECK_EQ_I(k, 0);
}

TEST(the_small_switches_and_the_kill_switch)
{
   int k;
   CHECK_EQ_I(h5AafOnOff(NULL, 0, &k), 0);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafOnOff("1", 0, &k), 1);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafOnOff("On", 0, &k), 1);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafOnOff("0", 1, &k), 0);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafOnOff(NULL, 1, &k), 1);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafOnOff("2", 0, &k), 0);    CHECK_EQ_I(k, 0);
   CHECK_EQ_U(h5AafFilterModeParse(NULL, &k), H5AAF_FILTER_BILINEAR); CHECK_EQ_I(k, 1);
   CHECK_EQ_U(h5AafFilterModeParse("point", &k), H5AAF_FILTER_POINT); CHECK_EQ_I(k, 1);
   CHECK_EQ_U(h5AafFilterModeParse("2x2", &k), H5AAF_FILTER_BILINEAR); CHECK_EQ_I(k, 0);
   CHECK_EQ_I(h5AafTholdParse(NULL, &k), H5AAF_THOLD_LEAVE);  CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafTholdParse("master", &k), H5AAF_THOLD_MASTER); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafTholdParse("48", &k), 48);                CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafTholdParse("0x30", &k), 48);              CHECK_EQ_I(k, 1);
   CHECK_EQ_I(h5AafTholdParse("64", &k), H5AAF_THOLD_LEAVE); CHECK_EQ_I(k, 0);
   CHECK_EQ_U(h5AafTholdWord(48), 0x30UL | (0x30UL << 6) | (0x30UL << 12));
   CHECK_EQ_U(h5AafTholdWord(16), 0x10410UL);    /* vcr-kmd's slave value */
   CHECK_EQ_U(h5AafTholdWord(32), 0x20820UL);    /* Glide's master value */
   /* Diag\AaFilter: absent (0) never kills, a DWORD (1) kills at 0 */
   CHECK_EQ_I(h5AafKilled(0, 0), 0);
   CHECK_EQ_I(h5AafKilled(1, 0), 1);
   CHECK_EQ_I(h5AafKilled(1, 1), 0);
   CHECK_EQ_I(h5AafKilled(0, 1), 0);
}

/* The kill switch FAILS CLOSED (094g final review, 2026-12-16). 1addbe8 counted the value
 * only when the key opened and the query returned a 4-byte REG_DWORD; anything else - a
 * REG_SZ "0" (`reg add ... /v AaFilter /d 0` without /t stores one), REG_BINARY, a QWORD, an
 * open that failed with anything but not-found - read as ABSENT, the filter was ALLOWED, and
 * the open line said "Diag\AaFilter=(absent)0" while the operator believed it killed.
 * Win32 codes: 2/3 file/path not found, 5 access denied, 234 more data; types REG_SZ 1,
 * REG_BINARY 3, REG_DWORD 4, REG_QWORD 11. tests/python/test_h5_glide_aafilter.py runs
 * hwcaaf.c's own aafDiagAaFilter against a mock registry (and 1addbe8's, failing open). */
TEST(the_kill_switch_fails_closed_on_a_value_it_cannot_read)
{
   char buf[200], small[12];
   CHECK_EQ_I(H5AAF_DIAG_ABSENT, 0);              /* the old "present" 0/1 keep their meaning */
   CHECK_EQ_I(H5AAF_DIAG_DWORD, 1);
   CHECK_EQ_I(h5AafDiagState(2, 0, 0, 0), H5AAF_DIAG_ABSENT);        /* no Diag key: no vcr-kmd */
   CHECK_EQ_I(h5AafDiagState(3, 0, 0, 0), H5AAF_DIAG_ABSENT);
   CHECK_EQ_I(h5AafDiagState(0, 2, 0, 0), H5AAF_DIAG_ABSENT);        /* the key, no value */
   CHECK_EQ_I(h5AafDiagState(0, 0, 4, 4), H5AAF_DIAG_DWORD);
   CHECK_EQ_I(h5AafDiagState(0, 0, 1, 2), H5AAF_DIAG_UNREADABLE);    /* REG_SZ "0" */
   CHECK_EQ_I(h5AafDiagState(0, 0, 3, 4), H5AAF_DIAG_UNREADABLE);    /* REG_BINARY 00 00 00 00 */
   CHECK_EQ_I(h5AafDiagState(0, 234, 11, 8), H5AAF_DIAG_UNREADABLE); /* REG_QWORD 0 */
   CHECK_EQ_I(h5AafDiagState(0, 0, 4, 2), H5AAF_DIAG_UNREADABLE);    /* a DWORD that is not 4 bytes */
   CHECK_EQ_I(h5AafDiagState(0, 0, 5, 4), H5AAF_DIAG_UNREADABLE);    /* REG_DWORD_BIG_ENDIAN */
   CHECK_EQ_I(h5AafDiagState(5, 0, 0, 0), H5AAF_DIAG_UNREADABLE);    /* the open: access denied */
   CHECK_EQ_I(h5AafDiagState(0, 5, 4, 4), H5AAF_DIAG_UNREADABLE);    /* the query failed */
   /* only absent, or a DWORD that is not 0, lets a filter run */
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_ABSENT, 0), 0);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_ABSENT, 1), 0);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_DWORD, 0), 1);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_DWORD, 7), 0);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_UNREADABLE, 0), 1);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_UNREADABLE, 1), 1);
   CHECK_EQ_I(h5AafKilled(H5AAF_DIAG_UNREADABLE, 0x30), 1);         /* "0" read into a DWORD */
   /* the open line's "Diag\AaFilter=<field>": absent stays "(absent)0" (what every log so far
    * reads), a DWORD its value, an unreadable value says so and what was found */
   CHECK(strcmp(h5AafDiagShown(buf, sizeof buf, H5AAF_DIAG_ABSENT, 0, 0, 0, 2, 0), "(absent)0") == 0,
         "absent");
   CHECK(strcmp(h5AafDiagShown(buf, sizeof buf, H5AAF_DIAG_DWORD, 0, 4, 4, 0, 0), "0") == 0, "dword 0");
   CHECK(strcmp(h5AafDiagShown(buf, sizeof buf, H5AAF_DIAG_DWORD, 7, 4, 4, 0, 0), "7") == 0, "dword 7");
   h5AafDiagShown(buf, sizeof buf, H5AAF_DIAG_UNREADABLE, 0x30, 1, 2, 0, 0);
   CHECK(strcmp(buf, "UNREADABLE (type 1, 2 bytes, open 0, query 0): read as 0, the kill switch") == 0,
         "unreadable says what it found and what it does");
   h5AafDiagShown(buf, sizeof buf, H5AAF_DIAG_UNREADABLE, 0, 0, 0, 5, 0);
   CHECK(strstr(buf, "open 5, query 0") != NULL, "a failed open names its error");
   CHECK(h5AafDiagShown(small, sizeof small, H5AAF_DIAG_UNREADABLE, 0, 1, 2, 0, 0) == small &&
         strlen(small) == sizeof small - 1, "a short buffer is cut and terminated");
}

/* r08 7.1: Quincunx 1.1's two-chip tables (V5 5500, cfg 3, row 5) */
TEST(two_chips_cfg3_are_r08_section_7_1_exactly)
{
   h5AafLayoutT l;
   static const char *const stockX[2] = { "-0.250", "0.250" };   /* row 5: X0, X1 */
   unsigned long c;

   CHECK_EQ_I(h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SHARP, 0, &l), 1);
   CHECK(l.why == NULL, "covered");
   CHECK_EQ_U(l.filterMask, 0x2UL);              /* the slave (feeder) only */
   CHECK_EQ_U(l.rowX[0], 0x08UL); CHECK_EQ_U(l.rowY[0], 0x08UL);   /* master: centre */
   CHECK_EQ_U(l.rowX[2], 0x10UL); CHECK_EQ_U(l.rowY[2], 0x10UL);   /* slave: corner (+1/2) */
   CHECK_EQ_I(l.sx[1], -8); CHECK_EQ_I(l.sy[1], -8);
   check_centred(&l);
   /* old: stock 2x samples at +-1/4 (0x04 / 0x0c) */
   for (c = 0; c < 2; c++)
      CHECK(glide34(stockX[c]) != l.rowX[2 * c], "the stock row differs from Quincunx's");
   CHECK_EQ_U(glide34(stockX[0]), 0x04UL);
   CHECK_EQ_U(glide34(stockX[1]), 0x0cUL);
   /* lower-left origin (MesaFX): v_y negated - the slave's y becomes -1/2 = 0x00 */
   CHECK_EQ_I(h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SHARP, 1, &l), 1);
   CHECK_EQ_U(l.rowX[2], 0x10UL); CHECK_EQ_U(l.rowY[2], 0x00UL);
   CHECK_EQ_U(l.rowY[0], 0x08UL);

   CHECK_EQ_I(h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SMOOTH, 0, &l), 1);
   CHECK_EQ_U(l.filterMask, 0x3UL);              /* both chips */
   CHECK_EQ_U(l.rowX[0], 0x0cUL); CHECK_EQ_U(l.rowY[0], 0x0cUL);   /* +1/4 (recentred) */
   CHECK_EQ_U(l.rowX[2], 0x14UL); CHECK_EQ_U(l.rowY[2], 0x14UL);   /* +3/4 */
   check_centred(&l);
   CHECK_EQ_I(h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SMOOTH, 1, &l), 1);
   CHECK_EQ_U(l.rowY[0], 0x04UL);                /* -1/4 */
   CHECK_EQ_U(l.rowY[2], 0x7cUL);                /* -3/4: (-12 + 8) & 0x7f */
}

/* r08 7.3: the V5 6000's 4x (cfg 7, row 11) */
TEST(four_chips_cfg7_are_r08_section_7_3_exactly)
{
   h5AafLayoutT l;
   /* gpci.c row 11, chip c's primary = FX_GLIDE_AA4_OFFSET_{X,Y}c's default */
   static const char *const stockX[4] = { "-0.125", "0.125", "-0.375", "0.375" };
   static const char *const stockY[4] = { "-0.375", "0.375", "0.125", "-0.125" };
   static const unsigned long sharpX[4] = { 0x0c, 0x10, 0x08, 0x04 };
   static const unsigned long sharpY[4] = { 0x08, 0x10, 0x04, 0x0c };
   static const unsigned long sharpYll[4] = { 0x08, 0x00, 0x0c, 0x04 };
   static const unsigned long smoothX[4] = { 0x0a, 0x12, 0x06, 0x0e };
   static const unsigned long smoothY[4] = { 0x06, 0x12, 0x0a, 0x0e };
   static const unsigned long smoothYll[4] = { 0x0a, 0x7e, 0x06, 0x02 };
   unsigned long c;

   CHECK_EQ_I(h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 0, &l), 1);
   CHECK_EQ_U(l.filterMask, 0x2UL);              /* feeder chip 1 only */
   CHECK_EQ_U(l.samples, 4UL);
   for (c = 0; c < 4; c++) {
      CHECK_EQ_U(l.rowX[2 * c], sharpX[c]);     CHECK_EQ_U(l.rowY[2 * c], sharpY[c]);
      CHECK_EQ_U(l.rowX[2 * c + 1], sharpX[c]); CHECK_EQ_U(l.rowY[2 * c + 1], sharpY[c]);
      /* old: 3dfx's rotated grid (r08 7.3 stock 4x RGSS rows) */
      CHECK(glide34(stockX[c]) != sharpX[c] || glide34(stockY[c]) != sharpY[c],
            "Q4 sharper moves every chip off the stock RGSS sample");
   }
   CHECK_EQ_U(glide34(stockX[0]), 0x06UL); CHECK_EQ_U(glide34(stockY[0]), 0x02UL);
   CHECK_EQ_U(glide34(stockX[1]), 0x0aUL); CHECK_EQ_U(glide34(stockY[1]), 0x0eUL);
   CHECK_EQ_U(glide34(stockX[2]), 0x02UL); CHECK_EQ_U(glide34(stockY[2]), 0x0aUL);
   CHECK_EQ_U(glide34(stockX[3]), 0x0eUL); CHECK_EQ_U(glide34(stockY[3]), 0x06UL);
   CHECK_EQ_I(l.lodAuto, -3);                    /* -0.75 */
   check_centred(&l);
   CHECK_EQ_I(h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 1, &l), 1);
   for (c = 0; c < 4; c++) {
      CHECK_EQ_U(l.rowX[2 * c], sharpX[c]);
      CHECK_EQ_U(l.rowY[2 * c], sharpYll[c]);
   }

   CHECK_EQ_I(h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SMOOTH, 0, &l), 1);
   CHECK_EQ_U(l.filterMask, 0xAUL);              /* feeders 1 and 3 */
   for (c = 0; c < 4; c++) {
      CHECK_EQ_U(l.rowX[2 * c], smoothX[c]); CHECK_EQ_U(l.rowY[2 * c], smoothY[c]);
   }
   CHECK_EQ_I(l.lodAuto, -4);                    /* -1.0 */
   check_centred(&l);
   CHECK_EQ_I(h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SMOOTH, 1, &l), 1);
   for (c = 0; c < 4; c++)
      CHECK_EQ_U(l.rowY[2 * c], smoothYll[c]);
}

/* r08 7.1 and 7.3 list each kernel's 1-D taps; the tap model computes them */
TEST(the_kernels_have_r08s_one_dimensional_taps)
{
   h5AafLayoutT l;
   tap t[40];
   int n, axis;

   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 0, &l);
   n = taps_of(&l, t);
   for (axis = 0; axis < 2; axis++) {       /* -1/2: 1/8, -1/4: 1/4, 0: 1/4, +1/4: 1/4, +1/2: 1/8 */
      CHECK(near(marginal(t, n, axis, -8), 0.125), "Q4 sharper -1/2");
      CHECK(near(marginal(t, n, axis, -4), 0.25), "Q4 sharper -1/4");
      CHECK(near(marginal(t, n, axis, 0), 0.25), "Q4 sharper 0");
      CHECK(near(marginal(t, n, axis, 4), 0.25), "Q4 sharper +1/4");
      CHECK(near(marginal(t, n, axis, 8), 0.125), "Q4 sharper +1/2");
   }
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SMOOTH, 0, &l);
   n = taps_of(&l, t);
   for (axis = 0; axis < 2; axis++) {       /* +-5/8: 1/8, +-3/8: 1/8, +-1/8: 1/4 */
      CHECK(near(marginal(t, n, axis, -10), 0.125) && near(marginal(t, n, axis, 10), 0.125),
            "Q4 smoother +-5/8");
      CHECK(near(marginal(t, n, axis, -6), 0.125) && near(marginal(t, n, axis, 6), 0.125),
            "Q4 smoother +-3/8");
      CHECK(near(marginal(t, n, axis, -2), 0.25) && near(marginal(t, n, axis, 2), 0.25),
            "Q4 smoother +-1/8");
   }
   h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SHARP, 0, &l);
   n = taps_of(&l, t);
   for (axis = 0; axis < 2; axis++)         /* -1/2: 1/4, 0: 1/2, +1/2: 1/4 - NVIDIA's tent */
      CHECK(near(marginal(t, n, axis, -8), 0.25) && near(marginal(t, n, axis, 0), 0.5) &&
            near(marginal(t, n, axis, 8), 0.25), "Quincunx sharper is 1/4 1/2 1/4");
   h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SMOOTH, 0, &l);
   n = taps_of(&l, t);
   for (axis = 0; axis < 2; axis++)         /* -3/4, -1/4, +1/4, +3/4 at 1/4 each */
      CHECK(near(marginal(t, n, axis, -12), 0.25) && near(marginal(t, n, axis, -4), 0.25) &&
            near(marginal(t, n, axis, 4), 0.25) && near(marginal(t, n, axis, 12), 0.25),
            "Quincunx smoother is a 4-tap box");
}

TEST(only_feeder_chips_are_ever_filtered_and_uncovered_layouts_are_refused)
{
   h5AafLayoutT l;
   unsigned long chips, samples, sli, spc, analog;
   int f, covered = 0;

   for (chips = 1; chips <= 4; chips++)
      for (samples = 1; samples <= 8; samples *= 2)
         for (sli = 1; sli <= 4; sli *= 2)
            for (spc = 1; spc <= 2; spc++)
               for (analog = 0; analog <= 1; analog++)
                  for (f = H5AAF_STOCK; f <= H5AAF_QX_SMOOTH; f++) {
                     int ok = h5AaFilterLayout(chips, samples, sli, spc, analog, f, 0, &l);
                     int want = f != H5AAF_STOCK && sli == 1 && spc == 1 &&
                                ((chips == 2 && samples == 2 && !analog) ||
                                 (chips == 4 && samples == 4 && analog));
                     CHECK_EQ_I(ok, want);
                     CHECK(ok ? l.why == NULL : (l.why != NULL && l.why[0] != '\0'),
                           "a refusal carries a reason, a cover none");
                     if (chips == 4)
                        CHECK((l.filterMask & 0x5UL) == 0, "chips 0 and 2 drive the analog sum");
                     if (!ok)
                        CHECK_EQ_U(l.filterMask, 0UL);
                     covered += ok;
                  }
   CHECK_EQ_I(covered, 4);                   /* {2 chips, 4 chips} x {sharp, smooth} */
   /* the reasons name what each control-panel setting is */
   h5AaFilterLayout(4, 2, 2, 1, 1, H5AAF_QX_SHARP, 0, &l);     /* cfg 6 */
   CHECK(l.why && strstr(l.why, "banded SLI") != NULL, "cfg 6 is refused as banded SLI");
   h5AaFilterLayout(4, 8, 1, 2, 1, H5AAF_QX_SHARP, 0, &l);     /* cfg 8 */
   CHECK(l.why && strstr(l.why, "8 samples") != NULL, "cfg 8 is refused as 8 samples");
   h5AaFilterLayout(4, 1, 4, 1, 1, H5AAF_QX_SHARP, 0, &l);     /* cfg 5 */
   CHECK(l.why && strstr(l.why, "no anti-aliasing") != NULL, "cfg 5 renders no AA");
   h5AaFilterLayout(2, 2, 1, 1, 1, H5AAF_QX_SHARP, 0, &l);     /* 2 chips, analog */
   CHECK(l.why && strstr(l.why, "analog") != NULL, "2 chips analog");
   h5AaFilterLayout(2, 2, 2, 2, 0, H5AAF_QX_SHARP, 0, &l);     /* FX_GLIDE_FORCE_OLD_AA */
   CHECK(l.why && strstr(l.why, "one sample per chip") != NULL, "old-AA layout");
}

TEST(eight_rooks_is_cfg8_only_with_eight_phases_per_axis)
{
   h5AafLayoutT l;
   int seenx[16] = { 0 }, seeny[16] = { 0 };
   long sx = 0, sy = 0, d1 = 0, d2 = 0;
   unsigned long i;

   CHECK_EQ_I(h5Aa8RooksLayout(4, 8, 1, 2, 1, 0, &l), 1);
   CHECK_EQ_U(l.filterMask, 0UL);                /* jitter only */
   CHECK_EQ_U(l.samples, 8UL);
   for (i = 0; i < 8; i++) {
      CHECK(l.sx[i] >= -7 && l.sx[i] <= 7 && l.sy[i] >= -7 && l.sy[i] <= 7, "inside the pixel");
      seenx[l.sx[i] + 8]++;
      seeny[l.sy[i] + 8]++;
      sx += l.sx[i]; sy += l.sy[i];
      d1 += l.sx[i] + l.sy[i]; d2 += l.sx[i] - l.sy[i];
      CHECK_EQ_U(l.rowX[i], h5AafReg(-l.sx[i]));  /* entry i = sample i (8x) */
      CHECK_EQ_U(l.rowY[i], h5AafReg(-l.sy[i]));
   }
   for (i = 0; i < 16; i++)
      CHECK(seenx[i] <= 1 && seeny[i] <= 1, "8 distinct phases per axis (stock 8x has 6)");
   CHECK(sx == 0 && sy == 0 && d1 == 0 && d2 == 0, "centred, balanced on both diagonals");
   /* r08 7.4's list, in order (X = 2c -> primary, 2c+1 -> secondary) */
   {
      static const long r08[8][2] = { { -7, -3 }, { -5, 5 }, { -3, -7 }, { -1, 1 },
                                      { 1, 7 },   { 3, -1 }, { 5, -5 },  { 7, 3 } };
      for (i = 0; i < 8; i++) {
         CHECK_EQ_I(l.sx[i], r08[i][0]);
         CHECK_EQ_I(l.sy[i], r08[i][1]);
      }
   }
   /* sample 0 = (-7/16, -3/16) -> v = (+7, +3) -> 0x0f / 0x0b */
   CHECK_EQ_U(l.rowX[0], 0x0fUL); CHECK_EQ_U(l.rowY[0], 0x0bUL);
   CHECK_EQ_U(l.rowX[7], 0x01UL); CHECK_EQ_U(l.rowY[7], 0x05UL);
   /* old: the stock 8x row 12, sample 0 = PRIBUFVTXOFF?_8SMPL_CHP0_CORRECT_DEF */
   CHECK_EQ_U(glide34("-0.125"), 0x06UL);
   CHECK(glide34("-0.125") != l.rowX[0], "the rooks row replaces the stock 8x row");
   CHECK_EQ_I(h5Aa8RooksLayout(4, 8, 1, 2, 1, 1, &l), 1);
   CHECK_EQ_U(l.rowY[0], h5AafReg(-3));          /* lower-left: v_y = +s_y */
   /* every other layout refused */
   CHECK_EQ_I(h5Aa8RooksLayout(4, 4, 1, 1, 1, 0, &l), 0);
   CHECK(l.why != NULL, "refusal reason");
   CHECK_EQ_I(h5Aa8RooksLayout(2, 8, 1, 2, 0, 0, &l), 0);
   CHECK_EQ_I(h5Aa8RooksLayout(4, 8, 1, 2, 0, 0, &l), 0);
}

/* Quincunx 1.1: step 0xFFFFF (1 - 2^-20) and phase 0x40000 + extent/2 (0.19).
 * The DDA accumulates the 0.20 step onto the 0.19 phase: in 2^-20 units the
 * position of output pixel i is 2*phase + i*step. */
static int
half_phase_holds(unsigned long phase, unsigned long extent, unsigned long *worst)
{
   unsigned long i, acc, frac;
   *worst = 0x80000;
   for (i = 0; i < extent; i++) {
      acc = 2 * phase + i * H5AAF_DDA_STEP;
      frac = acc & 0xFFFFFUL;
      if ((acc >> 20) != i || frac < 0x80000UL || frac > 0x80000UL + extent)
         return 0;
      if (frac < *worst)
         *worst = frac;
   }
   return 1;
}

TEST(the_scaler_words_are_quincunx_1_1s_and_stay_on_the_half_pixel)
{
   h5AafScalerT s;
   unsigned long worst, w, h;
   /* a 32 bpp tiled overlay, desktop on, 4x4 filter, as hwcInitVideo leaves a
    * 4-chip 4x open at 1024x768 */
   const unsigned long cfg = H5AAF_VPC_VIDEO_PROCESSOR_EN | 0x80UL | H5AAF_VPC_OVERLAY_EN |
                             (2UL << H5AAF_VPC_FILTER_SHIFT) | (3UL << 21) |
                             H5AAF_VPC_OVERLAY_TILED;
   const unsigned long dudxOfs = (1024UL * 4) << 19;

   h5AafScaler(cfg, dudxOfs, 1024, 768, H5AAF_FILTER_BILINEAR, -1, -1, &s);
   CHECK_EQ_U(s.dudx, 0xFFFFFUL);
   CHECK_EQ_U(s.dvdy, 0xFFFFFUL);
   CHECK_EQ_U(s.phaseX, 0x40000UL + 512);
   CHECK_EQ_U(s.phaseY, 0x40000UL + 384);
   CHECK_EQ_U(s.dudxOffsetSrcWidth, (dudxOfs & ~0x7FFFFUL) | 0x40200UL);
   CHECK_EQ_U(s.dvdyOffset, 0x40180UL);
   CHECK_EQ_U(s.procCfg & H5AAF_VPC_SCALER_BITS,
              H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN | (3UL << H5AAF_VPC_FILTER_SHIFT));
   CHECK_EQ_U(s.procCfg & ~H5AAF_VPC_SCALER_BITS, cfg & ~H5AAF_VPC_SCALER_BITS);
   CHECK(h5AafScalerIsFiltering(s.procCfg, s.dudx, s.dvdy), "recognised as the resolve");
   CHECK(!h5AafScalerIsFiltering(cfg, 0, 0), "the stock overlay is not");
   /* the point-filter diagnostic keeps the scaler on, filter mode 0 */
   h5AafScaler(cfg, dudxOfs, 1024, 768, H5AAF_FILTER_POINT, -1, -1, &s);
   CHECK_EQ_U(s.procCfg & H5AAF_VPC_FILTER_MASK, 0UL);
   CHECK_EQ_U(s.procCfg & (H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN),
              H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN);
   /* an explicit phase (FX_GLIDE_AA_FILTER_PHASE_X/_Y), masked to 0.19 */
   h5AafScaler(cfg, dudxOfs, 1024, 768, H5AAF_FILTER_BILINEAR, 0x40000, 0xFFFFFF, &s);
   CHECK_EQ_U(s.phaseX, 0x40000UL);
   CHECK_EQ_U(s.phaseY, 0x7FFFFUL);

   /* the extent/2 keeps every pixel on its half phase; the plain 0x40000
    * drifts under it from the second pixel on (the "why" of Quincunx's +W/2) */
   for (w = 320; w <= 1600; w += 64) {
      h5AafScaler(cfg, dudxOfs, w, w * 3 / 4, H5AAF_FILTER_BILINEAR, -1, -1, &s);
      CHECK(half_phase_holds(s.phaseX, w, &worst), "phase X holds across the line");
      CHECK(half_phase_holds(s.phaseY, w * 3 / 4, &worst), "phase Y holds down the frame");
      CHECK(!half_phase_holds(0x40000UL, w, &worst), "the plain half phase drifts below 1/2");
   }
   h = 1200;
   h5AafScaler(cfg, dudxOfs, 1600, h, H5AAF_FILTER_BILINEAR, -1, -1, &s);
   CHECK(half_phase_holds(s.phaseY, h, &worst), "1600x1200 too (refused there for 2x mode)");
}

TEST(read_back_and_restore_touch_only_what_the_filter_wrote)
{
   h5AafScalerT s;
   const unsigned long cfg = 0x036c0181UL;      /* Quincunx 1.1's measured master (5500) */
   const unsigned long dudxOfs = (1024UL * 4) << 19;
   unsigned long now;

   h5AafScaler(cfg, dudxOfs, 1024, 768, H5AAF_FILTER_BILINEAR, -1, -1, &s);
   CHECK(h5AafScalerMatches(&s, s.procCfg, s.dudx, s.dvdy, s.dudxOffsetSrcWidth, s.dvdyOffset),
         "what was written reads back");
   /* the processor-enable bit and the other non-scaler bits do not count */
   CHECK(h5AafScalerMatches(&s, s.procCfg ^ 1UL, s.dudx, s.dvdy, s.dudxOffsetSrcWidth,
                            s.dvdyOffset), "only the scaler bits are compared in vidProcCfg");
   CHECK(!h5AafScalerMatches(&s, cfg, s.dudx, s.dvdy, s.dudxOffsetSrcWidth, s.dvdyOffset),
         "a filter mode that did not take is a mismatch");
   CHECK(!h5AafScalerMatches(&s, s.procCfg, 0, s.dvdy, s.dudxOffsetSrcWidth, s.dvdyOffset),
         "a step that did not take is a mismatch");
   CHECK(!h5AafScalerMatches(&s, s.procCfg, s.dudx, s.dvdy, dudxOfs, s.dvdyOffset),
         "a phase that did not take is a mismatch");
   CHECK(!h5AafScalerMatches(&s, s.procCfg, s.dudx, s.dvdy, s.dudxOffsetSrcWidth, 0),
         "a Y phase that did not take is a mismatch");
   /* restore: the scaler bits from the saved word, everything else as it is NOW */
   now = (s.procCfg & ~H5AAF_VPC_PIXFMT_MASK) | (1UL << 21);   /* another format meanwhile */
   CHECK_EQ_U(h5AafRestoreProcCfg(now, cfg),
              (now & ~H5AAF_VPC_SCALER_BITS) | (cfg & H5AAF_VPC_SCALER_BITS));
   CHECK_EQ_U(h5AafRestoreProcCfg(s.procCfg, cfg), cfg);
   CHECK_EQ_U(h5AafRestoreDudxOfs(s.dudxOffsetSrcWidth, dudxOfs), dudxOfs);
   CHECK_EQ_U(h5AafRestoreDudxOfs((640UL * 4) << 19 | 0x40140UL, dudxOfs), (640UL * 4) << 19);
}

TEST(a_chip_must_scan_a_full_screen_1x_overlay)
{
   const unsigned long cfg = 0x036c0181UL & ~(3UL << 16);
   const unsigned long size = 1024UL | (768UL << 12);
   const unsigned long end = 1023UL | (767UL << 12);

   const char *why;

   CHECK(h5AafChipWhyNot(cfg, size, 0, end, 1024, 768) == NULL, "Quincunx's measured state is OK");
   why = h5AafChipWhyNot(cfg | H5AAF_VPC_2X_MODE, size, 0, end, 1024, 768);
   CHECK(why != NULL && strstr(why, "2x") != NULL, "2x video mode refused (no bilinear filter there)");
   CHECK(h5AafChipWhyNot(cfg | H5AAF_VPC_CHROMA_EN, size, 0, end, 1024, 768) != NULL, "chroma");
   CHECK(h5AafChipWhyNot(cfg | H5AAF_VPC_HSCALE_EN, size, 0, end, 1024, 768) != NULL, "scaled");
   CHECK(h5AafChipWhyNot(cfg | H5AAF_VPC_HALF_MODE, size, 0, end, 1024, 768) != NULL, "half");
   CHECK(h5AafChipWhyNot(cfg | H5AAF_VPC_STEREO_EN, size, 0, end, 1024, 768) != NULL, "stereo");
   CHECK(h5AafChipWhyNot(cfg & ~H5AAF_VPC_OVERLAY_TILED, size, 0, end, 1024, 768) != NULL, "linear");
   CHECK(h5AafChipWhyNot(cfg & ~H5AAF_VPC_VIDEO_PROCESSOR_EN, size, 0, end, 1024, 768) != NULL,
         "a feeder whose video processor is off");
   CHECK(h5AafChipWhyNot(cfg, size, 0, end, 800, 600) != NULL, "up-scaled overlay");
   CHECK(h5AafChipWhyNot(cfg, size, 1, end, 1024, 768) != NULL, "windowed overlay");
   CHECK(h5AafChipWhyNot(cfg, size, 0, end - 1, 1024, 768) != NULL, "short overlay");
   /* a filtered slave scans out the master's geometry, or nothing is written */
   CHECK(h5AafSameGeometry(cfg, size, 0, end, 0x00400040, 4096UL << 19,
                           cfg, size, 0, end, 0x00400040, (4096UL << 19) | 0x40200) == NULL,
         "the same geometry (phase bits ignored)");
   CHECK(h5AafSameGeometry(cfg, size, 0, end, 1, 0, cfg ^ (1UL << 21), size, 0, end, 1, 0) != NULL,
         "pixel format");
   CHECK(h5AafSameGeometry(cfg, size, 0, end, 1, 0, cfg, size + 1, 0, end, 1, 0) != NULL, "size");
   CHECK(h5AafSameGeometry(cfg, size, 0, end, 1, 0, cfg, size, 0, end, 2, 0) != NULL, "stride");
   CHECK(h5AafSameGeometry(cfg, size, 0, end, 1, 4096UL << 19, cfg, size, 0, end, 1,
                           2048UL << 19) != NULL, "source width");
}

TEST(lod_auto_is_r08_section_9s_table)
{
   h5AafLayoutT l;
   CHECK_EQ_I(h5AafLodAuto(1, NULL), 0);
   CHECK_EQ_I(h5AafLodAuto(2, NULL), -2);       /* stock 2x: -0.5 */
   CHECK_EQ_I(h5AafLodAuto(4, NULL), -2);       /* stock 4x RGSS: -0.5 */
   CHECK_EQ_I(h5AafLodAuto(8, NULL), -2);       /* stock 8x: -0.5 */
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 1, &l);
   CHECK_EQ_I(h5AafLodAuto(4, &l), -3);         /* Q4 sharper: -0.75 */
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SMOOTH, 1, &l);
   CHECK_EQ_I(h5AafLodAuto(4, &l), -4);         /* Q4 smoother: -1.0 */
   h5AaFilterLayout(2, 2, 1, 1, 0, H5AAF_QX_SMOOTH, 1, &l);
   CHECK_EQ_I(h5AafLodAuto(2, &l), -2);         /* 2-chip Quincunx: -0.5 */
   h5Aa8RooksLayout(4, 8, 1, 2, 1, 1, &l);
   CHECK_EQ_I(h5AafLodAuto(8, &l), -2);         /* 8x: -0.5 */
   h5AaFilterLayout(4, 2, 2, 1, 1, H5AAF_QX_SHARP, 1, &l);      /* refused: stock value */
   CHECK_EQ_I(h5AafLodAuto(2, &l), -2);
   /* what grTexLodBiasValue adds: nothing without AA */
   CHECK_EQ_I(h5AafLodQuarters(H5AAF_LOD_AUTO, 0, -3, 4), -3);
   CHECK_EQ_I(h5AafLodQuarters(H5AAF_LOD_NUMBER, -6, -3, 4), -6);
   CHECK_EQ_I(h5AafLodQuarters(H5AAF_LOD_NONE, -6, -3, 4), 0);
   CHECK_EQ_I(h5AafLodQuarters(H5AAF_LOD_AUTO, 0, -3, 1), 0);
   CHECK_EQ_I(h5AafLodQuarters(H5AAF_LOD_NUMBER, -6, -3, 1), 0);
}

/* gsst.c _grAAOffsetValue, spelled out independently */
static unsigned long
aactrl_ref(const unsigned long *x, const unsigned long *y, unsigned long c, int prim, int sec)
{
   unsigned long w = 0;
   w |= x[(c * 2) % 8];
   w |= y[(c * 2) % 8] << 7;
   w |= x[(c * 2 + 1) % 8] << 14;
   w |= y[(c * 2 + 1) % 8] << 21;
   if (sec) w |= 1UL << 28;
   if (!prim) w |= 1UL << 30;
   return w;
}

TEST(the_logged_aactrl_word_is_grAAOffsetValues)
{
   h5AafLayoutT l;
   unsigned long c;
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 1, &l);
   for (c = 0; c < 4; c++) {
      CHECK_EQ_U(h5AafAaCtrl(l.rowX, l.rowY, c, 1, 0), aactrl_ref(l.rowX, l.rowY, c, 1, 0));
      CHECK_EQ_U(h5AafAaCtrl(l.rowX, l.rowY, c, 0, 1), aactrl_ref(l.rowX, l.rowY, c, 0, 1));
   }
   /* chip 1 of Q4 sharper, lower-left: x 0x10 y 0x00, both entries */
   CHECK_EQ_U(h5AafAaCtrl(l.rowX, l.rowY, 1, 1, 0), 0x10UL | (0x10UL << 14));
}

/* the aaCtrl words .124's Glide wrote for row 11 (4 chips, 4x, stock) in a
 * Quake II session (FX_GLIDE_TRACE=2, evidence/glidelab/aa_vendor_0930/
 * q2aa4x.trace.gz; tests/python/test_h5_glide_aafilter.py re-reads them from
 * the trace): the jitter the filter tables replace, measured */
static const unsigned long AA_TRACED_ROW11[4] = { 0x01408106UL, 0x00c3870aUL, 0x00418502UL,
                                                  0x01c2830eUL };

TEST(the_stock_row_we_replace_is_what_124_traced)
{
   /* row 11 as gpci.c builds it: entry i <- FX_GLIDE_AA4_OFFSET_* default */
   static const char *const x[8] = { "-0.125", "-0.375", "0.125", "0.375",
                                     "-0.375", "-0.125", "0.375", "0.125" };
   static const char *const y[8] = { "-0.375", "0.125", "0.375", "-0.125",
                                     "0.125", "-0.375", "-0.125", "0.375" };
   unsigned long rx[8], ry[8], c;
   h5AafLayoutT l;
   int i;
   for (i = 0; i < 8; i++) {
      rx[i] = glide34(x[i]);
      ry[i] = glide34(y[i]);
   }
   for (c = 0; c < 4; c++)
      CHECK_EQ_U(h5AafAaCtrl(rx, ry, c, 1, 0), AA_TRACED_ROW11[c]);
   /* and Q4 sharper's words for that open (MesaFX: lower-left) differ on
    * every chip - the filter's jitter is really a different table */
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SHARP, 1, &l);
   for (c = 0; c < 4; c++)
      CHECK(h5AafAaCtrl(l.rowX, l.rowY, c, 1, 0) != AA_TRACED_ROW11[c], "a new word per chip");
   CHECK_EQ_U(h5AafAaCtrl(l.rowX, l.rowY, 0, 1, 0), 0x0c | (0x08UL << 7) | (0x0cUL << 14) |
                                                    (0x08UL << 21));
}

TEST(the_calibration_variables_are_gpcis_names)
{
   char b[32];
   CHECK_EQ_I(h5AafUserVar(4, 4, 'X', 2, b, sizeof b), 1);
   CHECK(strcmp(b, "FX_GLIDE_AA4_OFFSET_X1") == 0, "4x entry 2 = chip 1 = X1");
   CHECK_EQ_I(h5AafUserVar(4, 4, 'Y', 7, b, sizeof b), 1);
   CHECK(strcmp(b, "FX_GLIDE_AA4_OFFSET_Y3") == 0, "4x entry 7 = chip 3");
   CHECK_EQ_I(h5AafUserVar(2, 2, 'Y', 2, b, sizeof b), 1);
   CHECK(strcmp(b, "FX_GLIDE_AA2_OFFSET_Y1") == 0, "2x entry 2 = chip 1");
   CHECK_EQ_I(h5AafUserVar(2, 2, 'X', 4, b, sizeof b), 1);
   CHECK(strcmp(b, "FX_GLIDE_AA2_OFFSET_X0") == 0, "2x entry 4 = chip 0 again");
   CHECK_EQ_I(h5AafUserVar(8, 4, 'X', 5, b, sizeof b), 1);
   CHECK(strcmp(b, "FX_GLIDE_AA8_OFFSET_X5") == 0, "8x entry i = sample i");
   CHECK_EQ_I(h5AafUserVar(2, 4, 'X', 0, b, sizeof b), 0);
   CHECK_EQ_I(h5AafUserVar(4, 4, 'X', 0, b, 8), 0);
}


/* ---- the sequence over a mock board ------------------------------------------ */

#define MAXW 128
typedef struct {
   unsigned long reg[4][H5AAF_R_COUNT];
   unsigned long nwr[4][H5AAF_R_COUNT];
   unsigned long seq[MAXW][3];          /* chip, reg, value of every write, in order */
   int nseq;
   int snoopAll;                        /* a write reaches every chip (must be caught) */
   int dropReg;                         /* a register of dropChip that ignores writes, -1 none */
   unsigned long dropChip;
   int leakFrom, leakTo;                /* a write to chip leakFrom also lands on leakTo, -1 none */
   int traces;                          /* trace steps (each a FlushFileBuffers in the DLL) */
   int lines;
   char log[16384];
} board;

static unsigned long
b_rd(void *ctx, unsigned long chip, int reg)
{
   board *b = (board *) ctx;
   return chip < 4 && reg >= 0 && reg < H5AAF_R_COUNT ? b->reg[chip][reg] : 0xdeadbeefUL;
}

static void
b_wr(void *ctx, unsigned long chip, int reg, unsigned long v)
{
   board *b = (board *) ctx;
   unsigned long c;
   if (b->nseq < MAXW) {
      b->seq[b->nseq][0] = chip; b->seq[b->nseq][1] = (unsigned long) reg; b->seq[b->nseq][2] = v;
      b->nseq++;
   }
   b->nwr[chip][reg]++;
   if (!(reg == b->dropReg && chip == b->dropChip))
      b->reg[chip][reg] = v;
   if (b->snoopAll)
      for (c = 0; c < 4; c++)
         if (c != chip)
            b->reg[c][reg] = v;
   if (b->leakFrom >= 0 && chip == (unsigned long) b->leakFrom)
      b->reg[b->leakTo][reg] = v;
}

static void
b_trace(void *ctx, const char *step, unsigned long chip, unsigned long val)
{
   (void) step; (void) chip; (void) val;
   ((board *) ctx)->traces++;
}

static void
b_log(void *ctx, const char *line)
{
   board *b = (board *) ctx;
   size_t n = strlen(b->log);
   b->lines++;
   if (n + strlen(line) + 2 < sizeof b->log) {
      strcat(b->log, line);
      strcat(b->log, "\n");
   }
}

/* what vcr-kmd + hwcInitVideo leave for a 4-chip 4x open: the same overlay on
 * every chip (copy_video), Glide's threshold 32 on the master, the kernel's
 * vendor 16 on the slaves. CFG0 is the vidProcCfg Glide wrote on .124 in a
 * 4-chip 4x Quake II session (evidence/glidelab/aa_vendor_0930/q2aa4x.trace.gz,
 * "video regs: io store vidProcCfg ... val=026e0181"): processor, desktop and
 * tiled RGB32 overlay on, the 4x4 dither filter Glide picks for 4 chips at
 * >= 4 samples, 1x video */
#define CFG0 0x026e0181UL
static void
b_init(board *b, unsigned long chips, unsigned long w, unsigned long h)
{
   unsigned long c;
   memset(b, 0, sizeof *b);
   b->dropReg = -1;
   b->leakFrom = b->leakTo = -1;
   for (c = 0; c < chips; c++) {
      b->reg[c][H5AAF_R_PROCCFG] = CFG0;
      b->reg[c][H5AAF_R_SIZE] = w | (h << 12);
      b->reg[c][H5AAF_R_START] = 0;
      b->reg[c][H5AAF_R_END] = (w - 1) | ((h - 1) << 12);
      b->reg[c][H5AAF_R_STRIDE] = 0x00200020UL;
      b->reg[c][H5AAF_R_DUDXOFS] = (w * 4) << 19;
      b->reg[c][H5AAF_R_DUDX] = 0;
      b->reg[c][H5AAF_R_DVDY] = 0;
      b->reg[c][H5AAF_R_DVDYOFS] = 0;
      b->reg[c][H5AAF_R_THOLD] = c ? 0x10410UL : 0x20820UL;
   }
}

static h5AafIo
b_io(board *b)
{
   h5AafIo io;
   io.ctx = b; io.rd = b_rd; io.wr = b_wr; io.log = b_log; io.trace = 0;
   return io;
}

static void
st_init(h5AafState *st, unsigned long chips, int filter, unsigned long w, unsigned long h)
{
   memset(st, 0, sizeof *st);
   if (chips == 4)
      h5AaFilterLayout(4, 4, 1, 1, 1, filter, 1, &st->lay);
   else
      h5AaFilterLayout(2, 2, 1, 1, 0, filter, 1, &st->lay);
   st->filterMode = H5AAF_FILTER_BILINEAR;
   st->tholdWant = H5AAF_THOLD_LEAVE;
   st->phaseX = st->phaseY = -1;
   st->xRes = w; st->yRes = h;
}

/* open as hwcAafOpen does: check + save, then write + read back */
static int
open_on(board *b, h5AafState *st, unsigned long mapped)
{
   h5AafIo io = b_io(b);
   char why[200];
   if (h5AafCheckAndSave(&io, st, mapped, why, sizeof why))
      return -1;
   if (!h5AafWriteAll(&io, st, st->pulse, "open", 1))
      return 0;
   st->active = 1;
   return 1;
}

static int
geometry_written(const board *b)
{
   int i;
   for (i = 0; i < b->nseq; i++) {
      unsigned long r = b->seq[i][1];
      if (r == H5AAF_R_SIZE || r == H5AAF_R_START || r == H5AAF_R_END || r == H5AAF_R_STRIDE)
         return 1;
   }
   return 0;
}

TEST(q4_sharper_writes_five_registers_of_feeder_chip_1_and_nothing_else)
{
   board b;
   h5AafState st;
   unsigned long c;
   int r;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   CHECK_EQ_I(b.nseq, 5);
   CHECK_EQ_U(st.writes, 5UL);
   for (c = 0; c < 4; c++)
      for (r = 0; r < H5AAF_R_COUNT; r++)
         CHECK_EQ_U(b.nwr[c][r], (c == 1 && (r == H5AAF_R_PROCCFG || r == H5AAF_R_DUDX ||
                                             r == H5AAF_R_DVDY || r == H5AAF_R_DUDXOFS ||
                                             r == H5AAF_R_DVDYOFS)) ? 1UL : 0UL);
   CHECK(!geometry_written(&b), "no geometry register is ever written");
   /* the words, Quincunx 1.1's */
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0xFFFFFUL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DVDY], 0xFFFFFUL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDXOFS], ((1024UL * 4) << 19) | 0x40200UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DVDYOFS], 0x40180UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG],
              (CFG0 & ~H5AAF_VPC_SCALER_BITS) | H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN |
              (3UL << 16));
   CHECK_EQ_U(b.reg[1][H5AAF_R_THOLD], 0x10410UL);        /* left as the kernel wrote it */
   /* vidProcCfg goes LAST: the scaler is switched on over finished DDA values */
   CHECK_EQ_U(b.seq[4][1], (unsigned long) H5AAF_R_PROCCFG);
   /* the other chips read back exactly as found */
   for (c = 0; c < 4; c++)
      if (c != 1)
         CHECK_EQ_U(b.reg[c][H5AAF_R_PROCCFG], CFG0);
   CHECK(strstr(b.log, "chip1 feeder -> chip 0 BILINEAR") != NULL, "the log names the feeder");
   CHECK(strstr(b.log, "unchanged") != NULL, "the log proves the others untouched");
}

TEST(q4_smoother_writes_feeders_1_and_3_never_the_dac_chips)
{
   board b;
   h5AafState st;
   int r;
   b_init(&b, 4, 800, 600);
   st_init(&st, 4, H5AAF_QX_SMOOTH, 800, 600);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   CHECK_EQ_I(b.nseq, 10);
   for (r = 0; r < H5AAF_R_COUNT; r++) {
      CHECK_EQ_U(b.nwr[0][r], 0UL);
      CHECK_EQ_U(b.nwr[2][r], 0UL);
   }
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDXOFS] & 0x7FFFFUL, 0x40000UL + 400);
   CHECK_EQ_U(b.reg[3][H5AAF_R_DVDYOFS], 0x40000UL + 300);
   CHECK(h5AafScalerIsFiltering(b.reg[3][H5AAF_R_PROCCFG], b.reg[3][H5AAF_R_DUDX],
                                b.reg[3][H5AAF_R_DVDY]), "chip 3 filters");
}

TEST(two_chip_smoother_writes_the_master_before_the_slave)
{
   board b;
   h5AafState st;
   int i, lastMaster = -1, firstSlave = MAXW;
   b_init(&b, 2, 1024, 768);
   st_init(&st, 2, H5AAF_QX_SMOOTH, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0x3), 1);
   for (i = 0; i < b.nseq; i++) {
      if (b.seq[i][0] == 0) lastMaster = i;
      if (b.seq[i][0] == 1 && i < firstSlave) firstSlave = i;
   }
   CHECK(lastMaster >= 0 && lastMaster < firstSlave,
         "the master's writes (snooped by the slave) come first, the slave's own after");
}

TEST(the_pulse_and_the_threshold_are_written_only_when_asked)
{
   board b;
   h5AafState st;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   st.pulse = 1;
   st.tholdWant = 48;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   CHECK_EQ_U(b.nwr[1][H5AAF_R_PROCCFG], 2UL);
   CHECK_EQ_U(b.nwr[1][H5AAF_R_THOLD], 1UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_THOLD], h5AafTholdWord(48));
   /* the pulse: processor off, then on as found (Quincunx 1.1) */
   CHECK_EQ_U(b.seq[b.nseq - 2][2] & H5AAF_VPC_VIDEO_PROCESSOR_EN, 0UL);
   CHECK_EQ_U(b.seq[b.nseq - 1][2] & H5AAF_VPC_VIDEO_PROCESSOR_EN, H5AAF_VPC_VIDEO_PROCESSOR_EN);
   CHECK(strstr(b.log, "(video processor pulsed)") != NULL, "said in the log");
   /* the master's threshold, copied */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   st.tholdWant = H5AAF_THOLD_MASTER;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   CHECK_EQ_U(b.reg[1][H5AAF_R_THOLD], 0x20820UL);
}

TEST(a_refusal_writes_nothing)
{
   board b;
   h5AafState st;
   h5AafIo io;
   char why[200];
   const char *w;

   b_init(&b, 4, 1600, 1200);
   b.reg[0][H5AAF_R_PROCCFG] |= H5AAF_VPC_2X_MODE;          /* 1600x1200: 2x video mode */
   st_init(&st, 4, H5AAF_QX_SHARP, 1600, 1200);
   io = b_io(&b);
   w = h5AafCheckAndSave(&io, &st, 0xF, why, sizeof why);
   CHECK(w != NULL && strstr(w, "chip0") != NULL && strstr(w, "2x") != NULL, "2x mode refused");
   CHECK_EQ_I(b.nseq, 0);

   b_init(&b, 4, 1024, 768);
   b.reg[1][H5AAF_R_STRIDE] = 0x00100010UL;                  /* a feeder not on the master's picture */
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   w = h5AafCheckAndSave(&io, &st, 0xF, why, sizeof why);
   CHECK(w != NULL && strstr(w, "chip1") != NULL, "a slave's own geometry refused, never fixed");
   CHECK_EQ_I(b.nseq, 0);

   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   w = h5AafCheckAndSave(&io, &st, 0x5, why, sizeof why);  /* chip 1 unmapped */
   CHECK(w != NULL && strstr(w, "mapping") != NULL, "an unmapped feeder refused");
   CHECK_EQ_I(b.nseq, 0);

   b_init(&b, 4, 1024, 768);
   b.reg[3][H5AAF_R_STRIDE] = 0x00100010UL;                  /* an UNfiltered chip may differ */
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK(h5AafCheckAndSave(&io, &st, 0xF, why, sizeof why) == NULL, "only filtered slaves count");
}

TEST(a_write_that_reaches_another_chip_is_caught_and_rolled_back)
{
   board b;
   h5AafState st;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   b.snoopAll = 1;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 0);
   CHECK_EQ_I(st.active, 0);
   CHECK(strstr(b.log, "CHANGED - a write reached a chip it was not for") != NULL, "said");
   CHECK(strstr(b.log, "rolled back") != NULL, "rolled back");
   /* the filtered chip carries the stock scaler again */
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_SCALER_BITS, CFG0 & H5AAF_VPC_SCALER_BITS);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
}

TEST(a_register_that_does_not_latch_is_caught_and_rolled_back)
{
   board b;
   h5AafState st;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   b.dropReg = H5AAF_R_DVDYOFS;
   b.dropChip = 1;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 0);
   CHECK(strstr(b.log, "MISMATCH") != NULL, "said");
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DVDY], 0UL);
}

TEST(the_close_proves_the_filter_ran_then_restores_only_its_fields)
{
   board b;
   h5AafState st;
   h5AafIo io;
   unsigned long c;
   int r;

   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SMOOTH, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafClose(&io, &st, "close");
   CHECK(strstr(b.log, "still the resolve filter") != NULL, "the close-time proof");
   CHECK(strstr(b.log, "restored, read back") != NULL && strstr(b.log, "ok (stock scaler)"),
         "the restore read back");
   CHECK_EQ_I(st.active, 0);
   for (c = 0; c < 4; c++)
      for (r = 0; r < H5AAF_R_COUNT; r++)
         if (r != H5AAF_R_THOLD)
            CHECK_EQ_U(b.reg[c][r], st.saved[c].r[r]);
   CHECK(!geometry_written(&b), "the restore writes no geometry either");

   /* something changed a filtered chip meanwhile (another pixel format, a
    * re-copied scaler): the close says so, and the restore keeps what is NOT
    * the filter's - the pixel format and the source width as they are now */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   b.reg[1][H5AAF_R_PROCCFG] = (b.reg[1][H5AAF_R_PROCCFG] & ~H5AAF_VPC_PIXFMT_MASK) | (1UL << 21);
   b.reg[1][H5AAF_R_DUDXOFS] = ((640UL * 2) << 19) | (b.reg[1][H5AAF_R_DUDXOFS] & 0x7FFFFUL);
   b.log[0] = '\0';
   io = b_io(&b);
   h5AafClose(&io, &st, "close");
   CHECK(strstr(b.log, "NOT what the open wrote") != NULL, "a changed chip is reported");
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_PIXFMT_MASK, 1UL << 21);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_SCALER_BITS, CFG0 & H5AAF_VPC_SCALER_BITS);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDXOFS], (640UL * 2) << 19);  /* phase back to 0, width kept */
}

TEST(grDisable_takes_the_filter_off_at_the_swap_and_grEnable_puts_it_back)
{
   board b;
   h5AafState st;
   h5AafIo io;
   int i, linesBefore;

   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafSwap(&io, &st, 1);                     /* enabled and on: nothing */
   CHECK_EQ_I(b.nseq, 5);
   h5AafSwap(&io, &st, 0);                     /* disabled: off, as the close does */
   CHECK_EQ_I(st.suspended, 1);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
   h5AafSwap(&io, &st, 0);                     /* still disabled: nothing more */
   i = b.nseq;
   h5AafSwap(&io, &st, 0);
   CHECK_EQ_I(b.nseq, i);
   h5AafSwap(&io, &st, 1);                     /* enabled again: back on, no pulse */
   CHECK_EQ_I(st.suspended, 0);
   CHECK(h5AafScalerIsFiltering(b.reg[1][H5AAF_R_PROCCFG], b.reg[1][H5AAF_R_DUDX],
                                b.reg[1][H5AAF_R_DVDY]), "filtering again");
   CHECK_EQ_U(b.nwr[1][H5AAF_R_PROCCFG], 1UL + 2UL + 1UL);   /* open, suspend (stop+restore), resume */
   CHECK_EQ_U(st.toggles, 2UL);
   /* an application that toggles every frame: past 16 toggles no more lines
    * (a failure would still be logged), the toggles are still counted */
   for (i = 0; i < 14; i++)
      h5AafSwap(&io, &st, i & 1);
   CHECK_EQ_U(st.toggles, 16UL);
   linesBefore = b.lines;
   for (i = 0; i < 100; i++)
      h5AafSwap(&io, &st, i & 1);
   CHECK_EQ_I(b.lines - linesBefore, 0);
   CHECK_EQ_U(st.toggles, 116UL);
   CHECK(h5AafScalerIsFiltering(b.reg[1][H5AAF_R_PROCCFG], b.reg[1][H5AAF_R_DUDX],
                                b.reg[1][H5AAF_R_DVDY]), "and the state follows the last swap");
   /* the close after a suspend restores nothing */
   h5AafSwap(&io, &st, 0);
   i = b.nseq;
   b.log[0] = '\0';
   h5AafClose(&io, &st, "close");
   CHECK_EQ_I(b.nseq, i);
   CHECK(strstr(b.log, "nothing to restore") != NULL, "said");
}

TEST(a_suspend_that_does_not_read_back_is_retried_by_the_close)
{
   board b;
   h5AafState st;
   h5AafIo io;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   b.dropReg = H5AAF_R_DUDX;                   /* the step will not go back */
   b.dropChip = 1;
   h5AafSwap(&io, &st, 0);
   CHECK_EQ_I(st.suspended, 1);
   CHECK_EQ_I(st.restoreFailed, 1);
   CHECK(strstr(b.log, "did not take the restore") != NULL, "said");
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0xFFFFFUL);
   b.dropReg = -1;                             /* the close tries again, and it takes */
   b.log[0] = '\0';
   h5AafClose(&io, &st, "close");
   CHECK(strstr(b.log, "nothing to restore") == NULL, "not skipped");
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);
   CHECK_EQ_I(st.active, 0);
   CHECK_EQ_I(st.restoreFailed, 0);
}

TEST(a_resume_that_does_not_read_back_gives_up_for_the_open)
{
   board b;
   h5AafState st;
   h5AafIo io;
   int n;
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafSwap(&io, &st, 0);
   b.dropReg = H5AAF_R_DUDX;
   b.dropChip = 1;
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(st.active, 0);
   CHECK(strstr(b.log, "resume: FAILED") != NULL, "said");
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);              /* rolled back */
   n = b.nseq;
   h5AafSwap(&io, &st, 0);
   h5AafSwap(&io, &st, 1);
   h5AafClose(&io, &st, "close");
   CHECK_EQ_I(b.nseq, n);                                     /* nothing more is written */
}

/* review 2026-12-16 (issue: "the rollback over-claims after a cross-chip
 * write"): a write that reaches ANOTHER chip is what the read-back exists
 * for, so after the rollback every unfiltered chip is read again. A one-way
 * leak (writes to feeder chip 1 also land on DAC chip 0, whose own step and
 * Y phase differ from chip 1's): the rollback's own writes carry chip 1's
 * values into chip 0 again. The old header logged "every filtered chip rolled
 * back" here and left chip 0 changed; now a banner says the board is NOT as
 * found, and nothing claims it was rolled back. */
TEST(a_rollback_that_leaves_another_chip_changed_says_so)
{
   board b;
   h5AafState st;
   b_init(&b, 4, 1024, 768);
   b.reg[0][H5AAF_R_DUDX] = 0x55UL;          /* chip 0's own, not chip 1's */
   b.reg[0][H5AAF_R_DVDYOFS] = 0x77UL;
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   b.leakFrom = 1;
   b.leakTo = 0;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 0);
   CHECK_EQ_I(st.active, 0);
   CHECK(strstr(b.log, "CHANGED - a write reached a chip it was not for") != NULL, "caught");
   /* the filtered chip did go back... */
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
   /* ...the DAC chip did not: it holds chip 1's values, not its own */
   CHECK_EQ_U(b.reg[0][H5AAF_R_DUDX], 0UL);
   CHECK(b.reg[0][H5AAF_R_DUDX] != st.saved[0].r[H5AAF_R_DUDX], "the leak is real");
   CHECK(strstr(b.log, "chip0 master (DAC, analog pair) (not filtered) after the rollback STILL "
                       "CHANGED") != NULL, "the chip is named");
   CHECK(strstr(b.log, "vidOverlayDudx 00000055->00000000") != NULL, "and the register");
   CHECK(strstr(b.log, "BOARD STATE CHANGED") != NULL, "the banner");
   CHECK(strstr(b.log, "Diag\\AaFilter=0") != NULL, "with what to do");
   CHECK_EQ_I(st.boardChanged, 1);
   CHECK(strstr(b.log, "rolled back - every filtered chip") == NULL, "no success claim");
   CHECK(strstr(b.log, "every filtered chip rolled back") == NULL, "the old claim is gone");

   /* the control: a leak the rollback undoes completely IS rolled back */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   b.leakFrom = 1;
   b.leakTo = 0;
   CHECK_EQ_I(open_on(&b, &st, 0xF), 0);
   CHECK(strstr(b.log, "rolled back - every filtered chip reads its stock scaler again and every "
                       "other chip what it held") != NULL, "said only when every chip reads it");
   CHECK(strstr(b.log, "BOARD STATE CHANGED") == NULL, "no banner");
   CHECK_EQ_I(st.boardChanged, 0);
}

/* review 2026-12-16 (issue: "resume writes stale full words"): the open's
 * words carried the whole vidProcCfg and vidOverlayDudxOffsetSrcWidth as they
 * were at the open. A resume now starts from the chips as they are. */
TEST(a_resume_starts_from_the_chips_as_they_are_now)
{
   board b;
   h5AafState st;
   h5AafIo io;
   unsigned long c, fmt = 1UL << 21, w16 = ((1024UL * 2) << 19);
   int n;

   /* (a) a new pixel format and source width meanwhile, the same on every
    * chip (the geometry still matches): the resume writes the NEW ones */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafSwap(&io, &st, 0);
   CHECK_EQ_I(st.suspended, 1);
   for (c = 0; c < 4; c++) {
      b.reg[c][H5AAF_R_PROCCFG] = (b.reg[c][H5AAF_R_PROCCFG] & ~H5AAF_VPC_PIXFMT_MASK) | fmt;
      b.reg[c][H5AAF_R_DUDXOFS] = w16;
   }
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(st.suspended, 0);
   CHECK_EQ_I(st.active, 1);
   CHECK(h5AafScalerIsFiltering(b.reg[1][H5AAF_R_PROCCFG], b.reg[1][H5AAF_R_DUDX],
                                b.reg[1][H5AAF_R_DVDY]), "filtering again");
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_PIXFMT_MASK, fmt);       /* not the open's */
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDXOFS], w16 | (0x40000UL + 512));          /* the new width */
   /* and the close puts back the state the resume found, not the open's */
   h5AafClose(&io, &st, "close");
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_PIXFMT_MASK, fmt);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_SCALER_BITS, CFG0 & H5AAF_VPC_SCALER_BITS);
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDXOFS], w16);

   /* (b) the feeder's video processor turned off meanwhile: refused, nothing
    * written - the old resume wrote the open's vidProcCfg and switched it on */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafSwap(&io, &st, 0);
   b.reg[1][H5AAF_R_PROCCFG] &= ~H5AAF_VPC_VIDEO_PROCESSOR_EN;
   n = b.nseq;
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(b.nseq, n);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG] & H5AAF_VPC_VIDEO_PROCESSOR_EN, 0UL);
   CHECK(strstr(b.log, "resume: REFUSED - chip1 (feeder -> chip 0): video processor off") != NULL,
         "said, with the chip and why");
   CHECK_EQ_I(st.suspended, 1);
   CHECK_EQ_I(st.resumeOff, 1);
   h5AafSwap(&io, &st, 0);                     /* off for the rest of the open */
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(b.nseq, n);
   b.log[0] = '\0';
   h5AafClose(&io, &st, "close");
   CHECK_EQ_I(b.nseq, n);
   CHECK(strstr(b.log, "nothing to restore") != NULL, "the chips are in their stock state");

   /* (c) a geometry the master no longer shares: refused, never "fixed" */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   h5AafSwap(&io, &st, 0);
   b.reg[1][H5AAF_R_STRIDE] = 0x00100010UL;
   n = b.nseq;
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(b.nseq, n);
   CHECK(strstr(b.log, "resume: REFUSED") != NULL && strstr(b.log, "Stride") != NULL, "said");

   /* (d) the suspend's own restore did not read back: no resume on top of a
    * half-restored chip; the close tries the restore again */
   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   CHECK_EQ_I(open_on(&b, &st, 0xF), 1);
   io = b_io(&b);
   b.dropReg = H5AAF_R_DUDX;
   b.dropChip = 1;
   h5AafSwap(&io, &st, 0);
   CHECK_EQ_I(st.restoreFailed, 1);
   h5AafSwap(&io, &st, 1);
   CHECK_EQ_I(st.suspended, 1);
   CHECK(strstr(b.log, "resume: REFUSED - the suspend's restore did not read back") != NULL, "said");
   b.dropReg = -1;
   h5AafClose(&io, &st, "close");
   CHECK_EQ_U(b.reg[1][H5AAF_R_DUDX], 0UL);
   CHECK_EQ_U(b.reg[1][H5AAF_R_PROCCFG], CFG0);
}

/* review 2026-12-16 (issue: "trace flushes on toggles are uncapped"): a trace
 * step is a FlushFileBuffers in the DLL (15-30 ms). The open and the close
 * are traced; a toggling application only for the first
 * H5AAF_TOGGLES_LOGGED toggles, like the log lines. */
TEST(trace_steps_stop_with_the_toggle_lines)
{
   board b;
   h5AafState st;
   h5AafIo io;
   int i, atOpen, beforeToggles, perToggle;

   b_init(&b, 4, 1024, 768);
   st_init(&st, 4, H5AAF_QX_SHARP, 1024, 768);
   io = b_io(&b);
   io.trace = b_trace;
   {
      char why[200];
      CHECK(h5AafCheckAndSave(&io, &st, 0xF, why, sizeof why) == NULL, "checked");
      CHECK_EQ_I(h5AafWriteAll(&io, &st, 0, "open", 1), 1);
      st.active = 1;
   }
   atOpen = b.traces;
   CHECK_EQ_I(atOpen, 2);                       /* before and after chip 1's writes */
   beforeToggles = b.traces;
   h5AafSwap(&io, &st, 0);
   perToggle = b.traces - beforeToggles;
   CHECK_EQ_I(perToggle, 2);                    /* a suspend is traced (toggle 1) */
   for (i = 1; i < 200; i++)
      h5AafSwap(&io, &st, i & 1);
   CHECK_EQ_U(st.toggles, 200UL);
   CHECK_EQ_I(b.traces - beforeToggles, (int) H5AAF_TOGGLES_LOGGED * 2);   /* 32, not 400 */
   CHECK(h5AafScalerIsFiltering(b.reg[1][H5AAF_R_PROCCFG], b.reg[1][H5AAF_R_DUDX],
                                b.reg[1][H5AAF_R_DVDY]), "toggle 200 put it back on, untraced");
   i = b.traces;
   h5AafClose(&io, &st, "close");
   CHECK_EQ_I(b.traces - i, 2);                 /* the close is traced again */
}

MUNIT_MAIN("h5 Glide AA resolve filters (Quincunx / Q4 / 8-rooks)", {
   RUN(header_under_test);
   RUN(the_filter_switch_reads_its_words_and_defaults_to_the_stock_merge);
   RUN(the_lod_switch_is_none_auto_or_a_clamped_negative_quarter);
   RUN(the_small_switches_and_the_kill_switch);
   RUN(the_kill_switch_fails_closed_on_a_value_it_cannot_read);
   RUN(two_chips_cfg3_are_r08_section_7_1_exactly);
   RUN(four_chips_cfg7_are_r08_section_7_3_exactly);
   RUN(the_kernels_have_r08s_one_dimensional_taps);
   RUN(only_feeder_chips_are_ever_filtered_and_uncovered_layouts_are_refused);
   RUN(eight_rooks_is_cfg8_only_with_eight_phases_per_axis);
   RUN(the_scaler_words_are_quincunx_1_1s_and_stay_on_the_half_pixel);
   RUN(read_back_and_restore_touch_only_what_the_filter_wrote);
   RUN(a_chip_must_scan_a_full_screen_1x_overlay);
   RUN(lod_auto_is_r08_section_9s_table);
   RUN(the_logged_aactrl_word_is_grAAOffsetValues);
   RUN(the_calibration_variables_are_gpcis_names);
   RUN(the_stock_row_we_replace_is_what_124_traced);
   RUN(q4_sharper_writes_five_registers_of_feeder_chip_1_and_nothing_else);
   RUN(q4_smoother_writes_feeders_1_and_3_never_the_dac_chips);
   RUN(two_chip_smoother_writes_the_master_before_the_slave);
   RUN(the_pulse_and_the_threshold_are_written_only_when_asked);
   RUN(a_refusal_writes_nothing);
   RUN(a_write_that_reaches_another_chip_is_caught_and_rolled_back);
   RUN(a_register_that_does_not_latch_is_caught_and_rolled_back);
   RUN(the_close_proves_the_filter_ran_then_restores_only_its_fields);
   RUN(grDisable_takes_the_filter_off_at_the_swap_and_grEnable_puts_it_back);
   RUN(a_resume_that_does_not_read_back_gives_up_for_the_open);
   RUN(a_suspend_that_does_not_read_back_is_retried_by_the_close);
   RUN(a_rollback_that_leaves_another_chip_changed_says_so);
   RUN(a_resume_starts_from_the_chips_as_they_are_now);
   RUN(trace_steps_stop_with_the_toggle_lines);
})
