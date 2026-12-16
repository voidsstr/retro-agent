/* test_h5_aadump.c
 *
 * OUR h5 (Voodoo 4/5) Glide's per-chip AA SAMPLE DUMP (fork
 * voidsstr/retro3dfx-glide, branch retro3dfx-aafscan, glide3x/h5/minihwc/
 * h5aadump.h; clean-room lane, NOT the vintage retro-3dfx Glide).
 * RETRO_GLIDE_AA_DUMP + RETRO_GLIDE_AA_LFB_READ=1 copy the back buffer through
 * the ONE AA read proven on .124 (our ICD's glReadPixels lock) and write it
 * with every AA/scaler register read back, so voodoo-cleanroom/tools/
 * aaf_scanout.py can rebuild the scan-out picture. Design note
 * voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md.
 *
 * This board froze hard from AA LFB reads until cfgAALfbCtrl READ_EN was set
 * on the master pair (vcr-kmd's vendor recipe, 2026-09-30), so the decisions
 * that keep a dump inside the proven envelope are pinned here:
 *  1. the switches parse strictly (a bad value is refused, never guessed);
 *  2. OFF unless BOTH RETRO_GLIDE_AA_DUMP and RETRO_GLIDE_AA_LFB_READ=1, and
 *     every refusal of the design (kill switch, vendor recipe, the screenshot
 *     key's BAR remap, the A0 read toggles, a resolve filter, 2X mode, an
 *     unproven SLI/AA shape, 16 bpp / > 1024x768 unless ENVELOPE_OFF (which
 *     needs ATTENDED - being attended alone does not lift it), REGS >= 1
 *     unless vcr-kmd Diag\AaDumpSlaveRegs = 1 (the slaves' video registers
 *     were never read before Round B; REGS is 0 unless asked), REGS=2 and
 *     swap:<n> unless attended, the disk) refuses on its own; a scaler left
 *     running on any chip (H/V scaling, bilinear) refuses the read;
 *  3. the precondition accepts EXACTLY the read controls .124 read back
 *     under the vendor recipe (FX_GLIDE_TRACE=2 traces of 2026-09-30: cfg 7
 *     0xdf1ee000/0xcf1ee000 + 0x400031ee, cfg 6 0xdf8f6000 + 0x4f7647f6, cfg 8
 *     0xde3dc000/0xce3dc000 + 0x400031ee) and refuses each one-field change -
 *     READ_EN off on chip 0/1 is the September freeze;
 *  4. a chip file is written only when chip 0 carries the sample it names:
 *     the stock rows are gpci.c's strings through GLIDE_34GETENV, the Q4
 *     rows h5aafilter.h's (r08 section 7.3, both origins); the jitter string
 *     the round tool sets round-trips through Glide's parser for every field;
 *  5. the copy makes the ICD's loads: one per pixel, memory rows bottom-up,
 *     every address once, and writes the frame top-down, bytes as read;
 *  6. file names, CRC-32 (zlib's check value), the JSON writer (escaping,
 *     nesting, overflow) and the disk estimate.
 *
 * TRUE SOURCE when this checkout's fork clone carries h5aadump.h, else the
 * pinned byte-identical copy h5aadump_pin.h (tests/python/test_h5_glide_aadump.py
 * keeps them equal).
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

/* the copy's loads are recorded: the header takes these macros if defined */
static const unsigned char *g_loads[4096];
static int g_nloads;
static unsigned int
rec_load32(const unsigned char *p)
{
   unsigned int v;
   if (g_nloads < 4096)
      g_loads[g_nloads] = p;
   g_nloads++;
   memcpy(&v, p, 4);
   return v;
}
static unsigned short
rec_load16(const unsigned char *p)
{
   unsigned short v;
   if (g_nloads < 4096)
      g_loads[g_nloads] = p;
   g_nloads++;
   memcpy(&v, p, 2);
   return v;
}
#define H5AAD_LOAD32(p) rec_load32((const unsigned char *) (p))
#define H5AAD_LOAD16(p) rec_load16((const unsigned char *) (p))

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aadump.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aafilter.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/minihwc/h5aadump.h"
#    define AAD_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5aadump.h"
#  endif
#endif
#ifndef H5AADUMP_H_INCLUDED
#  include "h5aafilter_pin.h"
#  include "h5aadump_pin.h"
#  define AAD_FROM "pinned copy: tests/native/h5aadump_pin.h"
#endif

/* gpci.c GLIDE_34GETENV, as Glide computes a row entry from its string */
static unsigned long
glide34(const char *s)
{
   return (unsigned long) ((((signed char) (atof(s) * 16.0f)) + 8) & 0x7f);
}

/* a set of facts the dump arms on: cfg 7, 1024x768x32, both switches */
static h5AadFacts
armed_facts(void)
{
   h5AadFacts f;
   memset(&f, 0, sizeof f);
   f.dumpSet = 1;
   f.dirShapeOk = 1;
   f.dirExists = 1;
   f.lfbReadOptIn = 1;
   f.atOk = f.maxOk = f.regsOk = f.asOk = f.attendedOk = f.envelopeOffOk = 1;
   f.atKind = H5AAD_AT_LOCK;
   f.regs = 0;                                  /* the default: the safety reads only */
   f.chips = 4;
   f.pixelSample = 4;
   f.sli = 1;
   f.samplesPerChip = 1;
   f.xRes = 1024;
   f.yRes = 768;
   f.bytesPerPixel = 4;
   f.freeKnown = 1;
   f.freeMB = 5000;
   f.needMB = 23;
   return f;
}

TEST(header_under_test)
{
   printf("    (%s)\n", AAD_FROM);
   CHECK(H5AAD_AT_LOCK != H5AAD_AT_SWAP && H5AAD_AT_NONE == 0, "trigger kinds");
   CHECK_EQ_U(H5AAD_DUMPS_CAP, 4);
   CHECK_EQ_U(H5AAD_ENVELOPE_PIXELS, 1024UL * 768UL);
   /* vcr-kmd include/vcr_sli.h's cfgAALfbCtrl bits */
   CHECK_EQ_U(H5AAD_AALFB_READ_EN, 1UL << 28);
   CHECK_EQ_U(H5AAD_AALFB_DIV4, 1UL << 31);
   CHECK_EQ_U(H5AAD_AALFB_FMT_MASK, 3UL << 29);
   CHECK_EQ_U(H5AAD_AALFB_BASE_MASK, 0x03fffff0UL);
}

TEST(the_trigger_list_parses_strictly)
{
   h5AadAt at;
   CHECK(h5AadParseAt(NULL, &at) && at.kind == H5AAD_AT_LOCK && at.count == 1 && at.n[0] == 1,
         "unset = lock:1 (the engine's own screenshot read)");
   CHECK(h5AadParseAt("", &at) && at.kind == H5AAD_AT_LOCK, "empty = lock:1");
   CHECK(h5AadParseAt("lock:3", &at) && at.kind == H5AAD_AT_LOCK && at.n[0] == 3, "lock:3");
   CHECK(h5AadParseAt("LOCK:1,3", &at) && at.count == 2 && at.n[1] == 3, "case, two values");
   CHECK(h5AadParseAt("swap:400,800,1200,1600", &at) && at.kind == H5AAD_AT_SWAP &&
         at.count == 4, "four swap values");
   CHECK(!h5AadParseAt("swap:1,2,3,4,5", &at), "five values are refused");
   CHECK(!h5AadParseAt("lock:", &at), "no value");
   CHECK(!h5AadParseAt("lock:0", &at), "0 is not a lock number");
   CHECK(!h5AadParseAt("lock:1,1", &at), "a duplicate");
   CHECK(!h5AadParseAt("lock:1,", &at), "a trailing comma");
   CHECK(!h5AadParseAt("swap:12a", &at), "garbage after a number");
   CHECK(!h5AadParseAt("frame:12", &at), "an unknown trigger");
   CHECK(!h5AadParseAt("swap:99999999", &at), "beyond 10 000 000");
   CHECK(at.kind == H5AAD_AT_NONE, "a refused list is no trigger at all");
   h5AadParseAt("swap:5,9", &at);
   CHECK(h5AadAtHits(&at, H5AAD_AT_SWAP, 9) && !h5AadAtHits(&at, H5AAD_AT_SWAP, 7) &&
         !h5AadAtHits(&at, H5AAD_AT_LOCK, 5), "hits only its own kind and values");
}

TEST(max_regs_flags_and_the_sample_name_parse_strictly)
{
   unsigned long max = 99, chip = 9;
   int regs = 9, layout = 9, known = 9;
   CHECK(h5AadParseMax(NULL, &max) && max == 1, "MAX unset = 1");
   CHECK(h5AadParseMax("4", &max) && max == 4, "MAX 4");
   CHECK(!h5AadParseMax("5", &max) && !h5AadParseMax("0", &max) && !h5AadParseMax("2x", &max),
         "MAX is 1..4");
   CHECK(h5AadParseRegs(NULL, &regs) && regs == 0, "REGS unset = 0 (the slave reads are asked, never default)");
   CHECK(h5AadParseRegs("", &regs) && regs == 0, "REGS empty = 0");
   CHECK(h5AadParseRegs("1", &regs) && regs == 1 && h5AadParseRegs("2", &regs) && regs == 2 &&
         h5AadParseRegs("0", &regs) && regs == 0, "REGS 0, 1 and 2");
   CHECK(!h5AadParseRegs("3", &regs) && !h5AadParseRegs("10", &regs), "REGS is 0..2");
   CHECK(h5AadFlag("1", &known) == 1 && known, "ATTENDED=1");
   CHECK(h5AadFlag(NULL, &known) == 0 && known && h5AadFlag("0", &known) == 0 && known,
         "unset / 0");
   CHECK(h5AadFlag("yes", &known) == 0 && !known, "an unknown word is not 'on'");
   CHECK(h5AadParseAs(NULL, &layout, &chip) && layout == H5AAD_AS_OWN && chip == 0, "own:0");
   CHECK(h5AadParseAs("own", &layout, &chip) && layout == H5AAD_AS_OWN, "own");
   CHECK(h5AadParseAs("own:0", &layout, &chip) && layout == H5AAD_AS_OWN, "own:0");
   CHECK(!h5AadParseAs("own:1", &layout, &chip), "own is chip 0's own sample only");
   CHECK(h5AadParseAs("stock:2", &layout, &chip) && layout == H5AAD_AS_STOCK && chip == 2, "stock:2");
   CHECK(h5AadParseAs("QX_SHARP:1", &layout, &chip) && layout == H5AAD_AS_QX_SHARP && chip == 1,
         "qx_sharp:1");
   CHECK(h5AadParseAs("qx_smooth:3", &layout, &chip) && layout == H5AAD_AS_QX_SMOOTH && chip == 3,
         "qx_smooth:3");
   CHECK(h5AadParseAs("cfg6:3", &layout, &chip) && layout == H5AAD_AS_CFG6 && chip == 3, "cfg6:3");
   CHECK(!h5AadParseAs("stock:4", &layout, &chip) && !h5AadParseAs("stock", &layout, &chip) &&
         !h5AadParseAs("stock:12", &layout, &chip) && !h5AadParseAs("quincunx:1", &layout, &chip),
         "chip 0..3 of a known layout only");
}

TEST(the_directory_must_be_local_and_plain)
{
   char longp[300];
   memset(longp, 'a', sizeof longp);
   memcpy(longp, "C:\\", 3);
   longp[sizeof longp - 1] = '\0';
   CHECK(h5AadDirShapeOk("C:\\aadump\\q3_k1"), "a local directory");
   CHECK(h5AadDirShapeOk("d:/aadump"), "forward slashes, lower case drive");
   CHECK(!h5AadDirShapeOk("\\\\192.168.1.122\\files"), "never a share");
   CHECK(!h5AadDirShapeOk("aadump"), "never relative");
   CHECK(!h5AadDirShapeOk("C:"), "a drive is not a directory path");
   CHECK(!h5AadDirShapeOk("C:\\a\\..\\Windows"), "no ..");
   CHECK(!h5AadDirShapeOk("C:\\a?b") && !h5AadDirShapeOk("C:\\a:b") && !h5AadDirShapeOk("C:\\a|b"),
         "no wildcard, stream or pipe characters");
   CHECK(!h5AadDirShapeOk(longp), "not longer than 180 characters");
   CHECK(!h5AadDirShapeOk(NULL) && !h5AadDirShapeOk(""), "unset");
}

TEST(the_tag_is_sanitised)
{
   char t[64];
   h5AadTag("q3 1024x768/cfg7:k1", t, sizeof t);
   CHECK(!strcmp(t, "q3_1024x768_cfg7_k1"), t);
   h5AadTag("0123456789012345678901234567890123456789XYZ", t, sizeof t);
   CHECK_EQ_U(strlen(t), H5AAD_TAG_MAX);
   h5AadTag(NULL, t, sizeof t);
   CHECK(t[0] == '\0', "no tag");
}

/* the task's rule: OFF unless both RETRO_GLIDE_AA_DUMP and RETRO_GLIDE_AA_LFB_READ=1 */
TEST(off_unless_both_switches)
{
   int dump, lfb;
   for (dump = 0; dump < 2; dump++)
      for (lfb = 0; lfb < 2; lfb++) {
         h5AadFacts f = armed_facts();
         f.dumpSet = dump;
         f.lfbReadOptIn = lfb;
         CHECK((h5AadArmWhyNot(&f) == NULL) == (dump && lfb), "armed iff both switches");
      }
   /* ... at every shape, cfg 5 included (no multi-chip AA) */
   {
      h5AadFacts f = armed_facts();
      f.pixelSample = 1;
      f.sli = 4;
      f.lfbReadOptIn = 0;
      CHECK(h5AadArmWhyNot(&f) != NULL, "cfg 5 still needs RETRO_GLIDE_AA_LFB_READ=1");
      f.lfbReadOptIn = 1;
      CHECK(h5AadArmWhyNot(&f) == NULL, "cfg 5 with both: the aliased reference");
   }
}

TEST(every_refusal_of_the_design_refuses_on_its_own)
{
   h5AadFacts f;
#define REFUSED(field_set, what) do { f = armed_facts(); field_set; \
      CHECK(h5AadArmWhyNot(&f) != NULL, what); } while (0)
#define ARMED(field_set, what) do { f = armed_facts(); field_set; \
      CHECK(h5AadArmWhyNot(&f) == NULL, what); } while (0)
   ARMED((void) 0, "the base facts arm");
   REFUSED(f.killPresent = 1; f.kill = 0, "Diag\\AaDump = 0 is the kill switch");
   ARMED(f.killPresent = 1; f.kill = 1, "Diag\\AaDump = 1 is not");
   REFUSED(f.dirShapeOk = 0, "a share or a relative path");
   REFUSED(f.dirExists = 0, "a directory that is not there (the dump creates none)");
   REFUSED(f.atOk = 0, "a bad trigger list");
   REFUSED(f.maxOk = 0, "a bad MAX");
   REFUSED(f.regsOk = 0, "a bad REGS");
   REFUSED(f.asOk = 0, "a bad AS");
   REFUSED(f.attendedOk = 0, "a bad ATTENDED");
   REFUSED(f.envelopeOffOk = 0, "a bad ENVELOPE_OFF");
   /* REGS >= 1 reads the slaves' video registers: never read before Round B */
   REFUSED(f.regs = 1, "REGS=1 without Diag\\AaDumpSlaveRegs");
   REFUSED(f.regs = 1; f.slaveRegsPresent = 1; f.slaveRegs = 0, "REGS=1, AaDumpSlaveRegs = 0");
   REFUSED(f.regs = 1; f.slaveRegsPresent = 1; f.slaveRegs = 2, "REGS=1, AaDumpSlaveRegs = 2 (not 1)");
   REFUSED(f.regs = 1; f.attended = 1, "attended does not lift the slave-register gate");
   ARMED(f.regs = 1; f.slaveRegsPresent = 1; f.slaveRegs = 1, "REGS=1 once Round B proved the reads");
   ARMED(f.slaveRegsPresent = 1; f.slaveRegs = 0, "REGS=0 needs no gate");
   REFUSED(f.regs = 2; f.slaveRegsPresent = 1; f.slaveRegs = 1, "REGS=2 unattended");
   REFUSED(f.regs = 2; f.attended = 1, "REGS=2 attended but without the gate");
   ARMED(f.regs = 2; f.attended = 1; f.slaveRegsPresent = 1; f.slaveRegs = 1, "REGS=2 attended, gate");
   /* swap:<n> takes the dump's own lock (FIFO writes of its own) */
   REFUSED(f.atKind = H5AAD_AT_SWAP, "swap:<n> unattended");
   ARMED(f.atKind = H5AAD_AT_SWAP; f.attended = 1, "swap:<n> attended");
   REFUSED(f.screenshotKey = 1, "FX_GLIDE_SCREENSHOT_KEY (BAR remap, READ_EN zeroed)");
   REFUSED(f.a0ReadAbort = 1, "FX_GLIDE_A0_READ_ABORT (READ_EN toggles)");
   REFUSED(f.aafFilter = 1, "an AA resolve filter: an LFB read never meets a filtered feeder");
   REFUSED(f.screenshotKey = 1; f.attended = 1, "attended does not lift the screenshot key");
   REFUSED(f.aafFilter = 1; f.attended = 1, "attended does not lift the filter rule");
   REFUSED(f.recipePresent = 1; f.recipe = 0, "not the vendor recipe");
   ARMED(f.recipePresent = 1; f.recipe = 1, "the vendor recipe");
   REFUSED(f.windowed = 1, "windowed");
   REFUSED(f.forced32 = 1, "forced 32 bpp");
   REFUSED(f.video2x = 1, "2X video mode");
   REFUSED(f.video2x = 1; f.attended = 1, "attended does not lift 2X");
   REFUSED(f.chips = 2; f.pixelSample = 2, "2-chip cfg 3: never read on .124");
   REFUSED(f.pixelSample = 4; f.sli = 2; f.samplesPerChip = 1; f.chips = 4,
           "4 chips SLI + 4 samples: never read");
   ARMED(f.pixelSample = 2; f.sli = 2, "cfg 6");
   ARMED(f.pixelSample = 8; f.samplesPerChip = 2, "cfg 8");
   REFUSED(f.bytesPerPixel = 2, "16 bpp");
   REFUSED(f.bytesPerPixel = 2; f.attended = 1, "being attended does NOT lift the envelope");
   REFUSED(f.bytesPerPixel = 2; f.envelopeOff = 1, "ENVELOPE_OFF without ATTENDED");
   ARMED(f.bytesPerPixel = 2; f.attended = 1; f.envelopeOff = 1, "16 bpp, ENVELOPE_OFF + ATTENDED");
   REFUSED(f.envelopeOff = 1, "ENVELOPE_OFF alone, even inside the envelope");
   ARMED(f.envelopeOff = 1; f.attended = 1, "ENVELOPE_OFF + ATTENDED inside the envelope");
   REFUSED(f.bytesPerPixel = 3; f.attended = 1; f.envelopeOff = 1, "an unknown pixel size");
   REFUSED(f.xRes = 1280; f.yRes = 1024, "1280x1024");
   REFUSED(f.xRes = 1280; f.yRes = 1024; f.attended = 1, "1280x1024 attended: still the envelope");
   ARMED(f.xRes = 1280; f.yRes = 1024; f.attended = 1; f.envelopeOff = 1, "1280x1024, ENVELOPE_OFF");
   ARMED(f.xRes = 800; f.yRes = 600, "800x600");
   REFUSED(f.freeMB = 20, "not enough free space");
   ARMED(f.freeKnown = 0, "unknown free space does not refuse (it was asked; GetDiskFreeSpaceEx failed)");
#undef REFUSED
#undef ARMED
}

TEST(the_shapes_are_the_proven_ones)
{
   CHECK_EQ_I(h5AadShape(4, 1, 4, 1), H5AAD_SHAPE_PLAIN);   /* cfg 5 */
   CHECK_EQ_I(h5AadShape(1, 1, 1, 1), H5AAD_SHAPE_PLAIN);
   CHECK_EQ_I(h5AadShape(1, 2, 1, 2), H5AAD_SHAPE_PLAIN);   /* one chip: no multi-chip AA */
   CHECK_EQ_I(h5AadShape(4, 2, 2, 1), H5AAD_SHAPE_CFG6);
   CHECK_EQ_I(h5AadShape(4, 4, 1, 1), H5AAD_SHAPE_CFG7);
   CHECK_EQ_I(h5AadShape(4, 8, 1, 2), H5AAD_SHAPE_CFG8);
   CHECK_EQ_I(h5AadShape(2, 2, 1, 1), H5AAD_SHAPE_OTHER);   /* cfg 3: froze in glidelab */
   CHECK_EQ_I(h5AadShape(2, 4, 1, 2), H5AAD_SHAPE_OTHER);
   CHECK_EQ_I(h5AadShape(4, 4, 2, 2), H5AAD_SHAPE_OTHER);
   CHECK(h5AadReadIsChip0(H5AAD_SHAPE_CFG7, 1) && h5AadReadIsChip0(H5AAD_SHAPE_CFG8, 1) &&
         h5AadReadIsChip0(H5AAD_SHAPE_PLAIN, 1), "cfg 7/8 and one chip: chip 0's buffer");
   CHECK(!h5AadReadIsChip0(H5AAD_SHAPE_CFG6, 2) && !h5AadReadIsChip0(H5AAD_SHAPE_PLAIN, 4),
         "cfg 6 (a merge) and SLI (every chip's bands): no chip file");
}

/* .124, FX_GLIDE_TRACE=2, 2026-09-30 (evidence/glidelab/aa_vendor_0930):
 * the pig loop's read-back of every AA shape under the vendor recipe */
static void
pre_cfg7(h5AadPre *p, h5AadLayout *l)
{
   int c;
   p->chips = 4;
   for (c = 0; c < 4; c++) {
      p->aaLfbCtrl[c] = c < 2 ? 0xdf1ee000UL : 0xcf1ee000UL;
      p->aaDepth[c] = 0x400031eeUL;
   }
   memset(l, 0, sizeof *l);
   l->tileMark = 0x031ee000UL;                  /* sliaa inputs: colBuffStart0[0] */
   l->total = 0x40UL << 20;                     /* h3Mem 0x40 MB */
   l->secondary = 0;
   l->auxLfbStart = 0x040ee080UL;
   l->auxLfbEnd = 0x0486e100UL;
   l->backStart = 0x031ee000UL + 0x4b0000UL;    /* a buffer of 1280x960x4 after the first */
   l->backEnd = l->backStart + 0x4b0000UL;
   l->bitsPerPixel = 32;
}

static void
pre_cfg6(h5AadPre *p, h5AadLayout *l)
{
   int c;
   p->chips = 4;
   for (c = 0; c < 4; c++) {
      p->aaLfbCtrl[c] = 0xdf8f6000UL;
      p->aaDepth[c] = 0x4f7647f6UL;
   }
   memset(l, 0, sizeof *l);
   l->tileMark = 0x038f6000UL;
   l->total = 0x40UL << 20;
   l->auxLfbStart = 0x047f6080UL;
   l->auxLfbEnd = 0x04f76100UL;
   l->backStart = 0x038f6000UL;
   l->backEnd = 0x038f6000UL + 0x258000UL;
   l->bitsPerPixel = 32;
}

static void
pre_cfg8(h5AadPre *p, h5AadLayout *l)
{
   int c;
   pre_cfg7(p, l);
   for (c = 0; c < 4; c++)
      p->aaLfbCtrl[c] = c < 2 ? 0xde3dc000UL : 0xce3dc000UL;
   l->secondary = 0x023dc000UL;                 /* colBuffStart1[0] */
}

TEST(the_precondition_is_exactly_what_124_read_back)
{
   h5AadPre p;
   h5AadLayout l;
   char why[200];
   pre_cfg7(&p, &l);
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) == NULL, "cfg 7 as traced");
   pre_cfg6(&p, &l);
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG6, &p, &l, why, sizeof why) == NULL, "cfg 6 as traced");
   pre_cfg8(&p, &l);
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG8, &p, &l, why, sizeof why) == NULL, "cfg 8 as traced");
   memset(&p, 0, sizeof p);
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_PLAIN, &p, &l, why, sizeof why) == NULL,
         "no multi-chip AA: no AA read controls involved");
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_OTHER, &p, &l, why, sizeof why) != NULL, "an unproven shape");
}

TEST(every_one_field_change_of_the_read_controls_is_refused)
{
   h5AadPre p;
   h5AadLayout l;
   char why[200];
   const char *w;
   int c;

   for (c = 0; c < 2; c++) {                    /* the September freeze */
      pre_cfg7(&p, &l);
      p.aaLfbCtrl[c] &= ~H5AAD_AALFB_READ_EN;
      w = h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why);
      CHECK(w != NULL && strstr(w, "READ_EN") && strchr(w, (char) ('0' + c)),
            "READ_EN off on chip 0/1 is refused, and the chip is named");
   }
   for (c = 2; c < 4; c++) {
      pre_cfg7(&p, &l);
      p.aaLfbCtrl[c] |= H5AAD_AALFB_READ_EN;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL,
            "READ_EN on chip 2/3 is not the vendor recipe");
   }
   for (c = 0; c < 4; c++) {
      pre_cfg7(&p, &l);
      p.aaLfbCtrl[c] &= ~H5AAD_AALFB_DIV4;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL, "DIV4 off");
      pre_cfg7(&p, &l);
      p.aaDepth[c] = 0x400031efUL;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL,
            "the depth aperture one page off");
      pre_cfg7(&p, &l);
      p.aaLfbCtrl[c] = (p.aaLfbCtrl[c] & ~H5AAD_AALFB_FMT_MASK);
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL,
            "a 16-bpp read format on a 32-bpp open");
      pre_cfg7(&p, &l);
      p.aaLfbCtrl[c] ^= 0x00001000UL;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL, "another base");
   }
   pre_cfg7(&p, &l);
   l.backEnd = (0x4000UL << 12) + 0x1000UL;
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL,
         "a back buffer reaching past the depth aperture");
   pre_cfg7(&p, &l);
   l.bitsPerPixel = 16;
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL,
         "the open's format must be the read format");
   pre_cfg7(&p, &l);
   p.chips = 2;
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL, "4 chips' controls");
   /* cfg 6: every chip reads (the pair merges) */
   for (c = 0; c < 4; c++) {
      pre_cfg6(&p, &l);
      p.aaLfbCtrl[c] &= ~H5AAD_AALFB_READ_EN;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG6, &p, &l, why, sizeof why) != NULL,
            "cfg 6 READ_EN off on any chip");
      pre_cfg6(&p, &l);
      p.aaDepth[c] = 0x400038f6UL;
      CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG6, &p, &l, why, sizeof why) != NULL,
            "cfg 6 with the whole-range aperture (that read would not be the merge)");
   }
   /* cfg 8: the base is the secondary buffer */
   pre_cfg8(&p, &l);
   l.secondary = 0x031ee000UL;
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG8, &p, &l, why, sizeof why) != NULL, "cfg 8's base");
   /* a read controls word of all ones - what a failed escape could return */
   pre_cfg7(&p, &l);
   for (c = 0; c < 4; c++)
      p.aaLfbCtrl[c] = p.aaDepth[c] = 0xffffffffUL;
   CHECK(h5AadPreWhyNot(H5AAD_SHAPE_CFG7, &p, &l, why, sizeof why) != NULL, "garbage is refused");
}

TEST(the_stock_rows_are_gpcis_strings)
{
   unsigned long x, y;
   static const char *const s4[4][2] = { { "-0.125", "-0.375" }, { "0.125", "0.375" },
                                         { "-0.375", "0.125" }, { "0.375", "-0.125" } };
   int c, ll;
   for (ll = 0; ll < 2; ll++)
      for (c = 0; c < 4; c++) {
         CHECK(h5AadExpectedReg(H5AAD_AS_STOCK, (unsigned long) c, ll, &x, &y), "stock:c");
         CHECK_EQ_U(x, glide34(s4[c][0]));
         CHECK_EQ_U(y, glide34(s4[c][1]));      /* not flipped for lower-left */
         CHECK(h5AadExpectedReg(H5AAD_AS_CFG6, (unsigned long) c, ll, &x, &y), "cfg6:c");
         CHECK_EQ_U(x, glide34((c & 1) ? "0.250" : "-0.250"));
         CHECK_EQ_U(y, glide34((c & 1) ? "0.250" : "-0.250"));
      }
   /* the words .124 traced for row 11 (q2aa4x.trace): aaCtrl 01408106 00c3870a 00418502 01c2830e */
   {
      static const unsigned long traced[4] = { 0x01408106UL, 0x00c3870aUL, 0x00418502UL, 0x01c2830eUL };
      for (c = 0; c < 4; c++) {
         h5AadExpectedReg(H5AAD_AS_STOCK, (unsigned long) c, 1, &x, &y);
         CHECK_EQ_U(traced[c] & 0x7fUL, x);
         CHECK_EQ_U((traced[c] >> 7) & 0x7fUL, y);
      }
   }
   CHECK(!h5AadExpectedReg(H5AAD_AS_OWN, 0, 1, &x, &y), "own has no table");
   CHECK(!h5AadExpectedReg(H5AAD_AS_STOCK, 4, 1, &x, &y), "chip 4");
}

/* r08 section 7.3 / the design's register columns */
TEST(the_q4_rows_are_r08s_for_both_origins)
{
   static const unsigned long sharpUL[4][2] = { { 0x0c, 0x08 }, { 0x10, 0x10 }, { 0x08, 0x04 }, { 0x04, 0x0c } };
   static const unsigned long sharpLL[4][2] = { { 0x0c, 0x08 }, { 0x10, 0x00 }, { 0x08, 0x0c }, { 0x04, 0x04 } };
   static const unsigned long smoothUL[4][2] = { { 0x0a, 0x06 }, { 0x12, 0x12 }, { 0x06, 0x0a }, { 0x0e, 0x0e } };
   unsigned long x, y;
   int c;
   h5AafLayoutT l;
   for (c = 0; c < 4; c++) {
      CHECK(h5AadExpectedReg(H5AAD_AS_QX_SHARP, (unsigned long) c, 0, &x, &y), "qx_sharp UL");
      CHECK(x == sharpUL[c][0] && y == sharpUL[c][1], "Q4 sharper, upper-left");
      CHECK(h5AadExpectedReg(H5AAD_AS_QX_SHARP, (unsigned long) c, 1, &x, &y), "qx_sharp LL");
      CHECK(x == sharpLL[c][0] && y == sharpLL[c][1], "Q4 sharper, lower-left (v_y = +s_y)");
      CHECK(h5AadExpectedReg(H5AAD_AS_QX_SMOOTH, (unsigned long) c, 0, &x, &y), "qx_smooth UL");
      CHECK(x == smoothUL[c][0] && y == smoothUL[c][1], "Q4 smoother, upper-left");
   }
   /* and they are h5aafilter.h's rows, entry 2c */
   h5AaFilterLayout(4, 4, 1, 1, 1, H5AAF_QX_SMOOTH, 1, &l);
   for (c = 0; c < 4; c++) {
      h5AadExpectedReg(H5AAD_AS_QX_SMOOTH, (unsigned long) c, 1, &x, &y);
      CHECK(x == l.rowX[2 * c] && y == l.rowY[2 * c], "the filter header's row");
   }
}

TEST(a_field_is_a_screen_position_and_a_string_glide_parses_back)
{
   unsigned long reg;
   char s[16];
   /* v = (reg - 8) / 16, the sample at -v; lower-left: s_y = +v_y */
   CHECK_EQ_I(h5AadV16(0x06), -2);
   CHECK_EQ_I(h5AadS16(0x06, 0, 1), 2);
   CHECK_EQ_I(h5AadS16(0x02, 1, 0), 6);         /* stock chip 0 y, upper-left: s = +3/8 */
   CHECK_EQ_I(h5AadS16(0x02, 1, 1), -6);        /* ... lower-left: the y-mirror */
   CHECK_EQ_I(h5AadV16(0x7e), -10);             /* a signed 3.4 field */
   CHECK_EQ_I(h5AadS16(0x10, 0, 1), -8);        /* Q4 sharper chip 1: the corner (-1/2, -1/2) */
   CHECK_EQ_I(h5AadS16(0x00, 1, 1), -8);
   h5AadRegString(0x10, s);
   CHECK(!strcmp(s, "0.5000"), s);
   h5AadRegString(0x00, s);
   CHECK(!strcmp(s, "-0.5000"), s);
   h5AadRegString(0x06, s);
   CHECK(!strcmp(s, "-0.1250"), s);
   h5AadRegString(0x12, s);
   CHECK(!strcmp(s, "0.6250"), s);
   h5AadRegString(0x7e, s);
   CHECK(!strcmp(s, "-0.6250"), s);
   for (reg = 0; reg < 128; reg++) {
      h5AadRegString(reg, s);
      if (glide34(s) != reg) {
         CHECK(0, "every field's string parses back to it through GLIDE_34GETENV");
         printf("      reg %02lx -> \"%s\" -> %02lx\n", reg, s, glide34(s));
         break;
      }
   }
}

TEST(a_chip_file_is_written_only_for_the_sample_chip_0_carries)
{
   unsigned long wx, wy, x, y;
   /* own:0 in any one-chip read */
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG7, 1, H5AAD_AS_OWN, 0, 1, 0x06, 0x02, &wx, &wy), H5AAD_AS_OK);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG8, 1, H5AAD_AS_OWN, 0, 1, 0x06, 0x02, &wx, &wy), H5AAD_AS_OK);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_PLAIN, 1, H5AAD_AS_OWN, 0, 1, 0x08, 0x08, &wx, &wy), H5AAD_AS_OK);
   /* never for a read that is not one chip's buffer */
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG6, 2, H5AAD_AS_OWN, 0, 1, 0x04, 0x04, &wx, &wy), H5AAD_AS_NOCHIP);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_PLAIN, 4, H5AAD_AS_OWN, 0, 1, 0x08, 0x08, &wx, &wy), H5AAD_AS_NOCHIP);
   /* the permutation: chip 0 carries stock chip 2's offset */
   h5AadExpectedReg(H5AAD_AS_STOCK, 2, 1, &x, &y);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG7, 1, H5AAD_AS_STOCK, 2, 1, x, y, &wx, &wy), H5AAD_AS_OK);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG7, 1, H5AAD_AS_STOCK, 2, 1, 0x06, 0x02, &wx, &wy),
              H5AAD_AS_MISMATCH);         /* chip 0's own stock offset is not chip 2's */
   CHECK(wx == x && wy == y, "the mismatch says what was wanted");
   /* Q4 positions depend on the origin */
   h5AadExpectedReg(H5AAD_AS_QX_SHARP, 1, 1, &x, &y);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG7, 1, H5AAD_AS_QX_SHARP, 1, 1, x, y, &wx, &wy), H5AAD_AS_OK);
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG7, 1, H5AAD_AS_QX_SHARP, 1, 0, x, y, &wx, &wy),
              H5AAD_AS_MISMATCH);         /* the upper-left row is the y-mirror */
   /* a permutation is a cfg 7 session */
   CHECK_EQ_I(h5AadAsCheck(H5AAD_SHAPE_CFG8, 1, H5AAD_AS_STOCK, 0, 1, 0x06, 0x02, &wx, &wy),
              H5AAD_AS_MISMATCH);
}

TEST(the_copy_makes_the_icds_loads)
{
   enum { W = 6, H = 4, STRIDE = 40 };          /* a stride wider than the frame */
   unsigned char src[STRIDE * H], dst[W * H * 4], dst16[W * H * 2];
   int i, row, col, ok;
   for (i = 0; i < (int) sizeof src; i++)
      src[i] = (unsigned char) (i * 7 + 3);
   g_nloads = 0;
   h5AadCopy(src, STRIDE, W, H, 4, dst);
   CHECK_EQ_I(g_nloads, W * H);                /* one load per pixel */
   ok = 1;
   for (i = 0; i < W * H; i++) {
      row = H - 1 - i / W;                      /* rows bottom-up, */
      col = i % W;                              /* left to right */
      if (g_loads[i] != src + row * STRIDE + col * 4)
         ok = 0;
   }
   CHECK(ok, "the loads run memory rows H-1 .. 0, columns 0 .. W-1, each address once");
   ok = 1;
   for (row = 0; row < H; row++)
      if (memcmp(dst + row * W * 4, src + row * STRIDE, W * 4))
         ok = 0;
   CHECK(ok, "the file is top-down, the bytes as read (B, G, R, A of a little-endian DWORD)");
   g_nloads = 0;
   h5AadCopy(src, STRIDE, W, H, 2, dst16);
   CHECK_EQ_I(g_nloads, W * H);
   CHECK(g_loads[0] == src + (H - 1) * STRIDE && g_loads[1] == src + (H - 1) * STRIDE + 2,
         "16 bpp: 16-bit loads from the bottom row");
   ok = 1;
   for (row = 0; row < H; row++)
      if (memcmp(dst16 + row * W * 2, src + row * STRIDE, W * 2))
         ok = 0;
   CHECK(ok, "16 bpp top-down");
}

TEST(names_crc_and_the_disk_estimate)
{
   char p[320];
   h5AadName(p, sizeof p, "C:\\aadump\\c1", 412, "chip1", ".raw");
   CHECK(!strcmp(p, "C:\\aadump\\c1\\f412_chip1.raw"), p);
   h5AadName(p, sizeof p, "C:\\aadump\\", 7, "regs", ".json");
   CHECK(!strcmp(p, "C:\\aadump\\f7_regs.json"), p);
   h5AadName(p, sizeof p, "", 0, "glide_readback", ".raw");
   CHECK(!strcmp(p, "f0_glide_readback.raw"), p);
   CHECK_EQ_U(h5AadCrc32(0, (const unsigned char *) "123456789", 9), 0xCBF43926UL);
   CHECK_EQ_U(h5AadCrc32(h5AadCrc32(0, (const unsigned char *) "1234", 4),
                         (const unsigned char *) "56789", 5), 0xCBF43926UL);
   CHECK_EQ_U(h5AadCrc32(0, (const unsigned char *) "", 0), 0UL);
   /* 1024x768x32, a chip file: 2 x 3 MB + headers per dump, + 16 MB */
   CHECK_EQ_U(h5AadNeedMB(1024, 768, 4, 1, 1), 7 + 16);
   CHECK_EQ_U(h5AadNeedMB(1024, 768, 4, 4, 0), 13 + 16);
}

TEST(the_json_writer_is_well_formed)
{
   char b[512], small[16];
   h5AadJs j;
   h5AadJsInit(&j, b, sizeof b);
   h5AadJsOpen(&j, 0, '{');
   h5AadJsS(&j, "format", "retro-aadump 1");
   h5AadJsU(&j, "frame", 412);
   h5AadJsI(&j, "s16_x", -8);
   h5AadJsX(&j, "cfgAALfbCtrl", 0xdf1ee000UL);
   h5AadJsB(&j, "ok", 1);
   h5AadJsS(&j, "null", 0);
   h5AadJsS(&j, "esc", "a\"b\\c\n");
   h5AadJsOpen(&j, "x", '[');
   h5AadJsU(&j, 0, 6);
   h5AadJsU(&j, 0, 10);
   h5AadJsOpen(&j, 0, '[');
   h5AadJsI(&j, 0, -2);
   h5AadJsClose(&j, ']');
   h5AadJsClose(&j, ']');
   h5AadJsOpen(&j, "o", '{');
   h5AadJsClose(&j, '}');
   h5AadJsClose(&j, '}');
   CHECK(!j.overflow, "no overflow");
   CHECK(!strcmp(b, "{\"format\":\"retro-aadump 1\",\"frame\":412,\"s16_x\":-8,"
                    "\"cfgAALfbCtrl\":\"0xdf1ee000\",\"ok\":true,\"null\":null,"
                    "\"esc\":\"a\\\"b\\\\c\\u000a\",\"x\":[6,10,[-2]],\"o\":{}}"), b);
   h5AadJsInit(&j, small, sizeof small);
   h5AadJsOpen(&j, 0, '{');
   h5AadJsS(&j, "a-long-key", "a-long-value");
   h5AadJsClose(&j, '}');
   CHECK(j.overflow, "an overflow is recorded, never written as if whole");
   CHECK(strlen(small) < sizeof small, "and the buffer stays terminated");
}

/* the open reads every chip's vidProcCfg (the slaves' once Round B proved
 * them): an LFB read never meets a running scaler - one an earlier process
 * left on a feeder included */
TEST(a_running_scaler_refuses_the_read)
{
   const unsigned long stock = 0x026e0181UL;    /* .124's traced stock 4x vidProcCfg: filter mode 10 */
   CHECK(h5AadScalerWhyNot(stock) == NULL, "stock 4x at 32 bpp: the 4x1 dither-subtract mode, no scaler");
   CHECK(h5AadScalerWhyNot((stock & ~H5AAF_VPC_FILTER_MASK) | (1UL << 16)) == NULL, "2x2 mode 01");
   CHECK(h5AadScalerWhyNot(stock & ~H5AAF_VPC_FILTER_MASK) == NULL, "point");
   CHECK(h5AadScalerWhyNot((stock & ~H5AAF_VPC_FILTER_MASK) | (3UL << 16)) != NULL,
         "bilinear (mode 11) is refused even without scaling");
   CHECK(h5AadScalerWhyNot(stock | H5AAF_VPC_HSCALE_EN) != NULL, "H scaling");
   CHECK(h5AadScalerWhyNot(stock | H5AAF_VPC_VSCALE_EN) != NULL, "V scaling");
   /* the RESOLVE words h5AafScaler writes on a Q4 feeder */
   CHECK(h5AadScalerWhyNot((stock & ~0x3c000UL) | H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN |
                           (3UL << 16)) != NULL, "a Q4 feeder's resolve scaler");
   CHECK(strstr(h5AadScalerWhyNot(stock | H5AAF_VPC_VSCALE_EN), "earlier process") != NULL,
         "the reason names the leftover case");
}

MUNIT_MAIN("h5 Glide per-chip AA sample dump (RETRO_GLIDE_AA_DUMP)", {
   RUN(header_under_test);
   RUN(the_trigger_list_parses_strictly);
   RUN(max_regs_flags_and_the_sample_name_parse_strictly);
   RUN(the_directory_must_be_local_and_plain);
   RUN(the_tag_is_sanitised);
   RUN(off_unless_both_switches);
   RUN(every_refusal_of_the_design_refuses_on_its_own);
   RUN(the_shapes_are_the_proven_ones);
   RUN(a_running_scaler_refuses_the_read);
   RUN(the_precondition_is_exactly_what_124_read_back);
   RUN(every_one_field_change_of_the_read_controls_is_refused);
   RUN(the_stock_rows_are_gpcis_strings);
   RUN(the_q4_rows_are_r08s_for_both_origins);
   RUN(a_field_is_a_screen_position_and_a_string_glide_parses_back);
   RUN(a_chip_file_is_written_only_for_the_sample_chip_0_carries);
   RUN(the_copy_makes_the_icds_loads);
   RUN(names_crc_and_the_disk_estimate);
   RUN(the_json_writer_is_well_formed);
})
