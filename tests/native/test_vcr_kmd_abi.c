/* test_vcr_kmd_abi.c
 *
 * The HWCEXT escape ABI between our h5 Glide and the vcr-kmd display driver
 * (voodoo-cleanroom/vcr-kmd/include/vcr_hwcext.h). Glide's structs have no
 * fixed-width fields and are compiled 32-bit on the target; ours are restated
 * with vcr_u32. Every offset below was measured on Glide's own structs
 * (docs/survey-glide-kernel-contract.md). A field that drifts by four bytes
 * is a GETDEVICECONFIG that reports zero chips, or a PCI_OP that writes the
 * wrong register - on silicon that answers every mistake with a hang.
 */
#include <stddef.h>
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_hwcext.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_ioctl.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_events.h"

#define OFF(type, member) ((unsigned)offsetof(type, member))

TEST(request_and_result_sizes) {
    CHECK_EQ_U(sizeof(vcr_hwc_req), 64);
    CHECK_EQ_U(sizeof(vcr_hwc_res), 44);
}

TEST(request_offsets_match_glide) {
    CHECK_EQ_U(OFF(vcr_hwc_req, contextID), 0);
    CHECK_EQ_U(OFF(vcr_hwc_req, which), 4);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.deviceConfig.dc), 8);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.deviceConfig.devNo), 12);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.linearAddr.pHandle), 12);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.pciOp.DeviceId), 8);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.pciOp.Operation), 12);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.pciOp.Offset), 16);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.pciOp.Value), 20);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.contextDwordNT.dataSegment), 16);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.ChipInfo.dwChips), 8);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.ChipInfo.dwsli_nlines), 28);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.ChipInfo.dwCfgSwapAlgorithm), 32);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.MemInfo.dwTotalMemory), 36);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.MemInfo.dwaaSecondaryDepthBufEnd), 56);
    CHECK_EQ_U(OFF(vcr_hwc_req, opt.sliAA.MemInfo.dwBpp), 60);
}

TEST(result_offsets_match_glide) {
    CHECK_EQ_U(OFF(vcr_hwc_res, resStatus), 0);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.devNum), 4);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.vendorID), 8);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.deviceID), 12);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.fbRam), 16);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.chipRev), 20);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.tileMark), 32);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.isMaster), 36);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.deviceConfig.numChips), 40);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.linearAddr.numBaseAddrs), 4);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.linearAddr.baseAddresses[0]), 8);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.linearAddr.baseAddresses[1]), 12);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.slaveReg.Regs[3]), 16);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.pciOp.Value), 4);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.contextDwordNT.dwordOffset), 4);
    CHECK_EQ_U(OFF(vcr_hwc_res, opt.agpInfo.size), 12);
}

TEST(escape_codes_and_ioctls) {
    /* Glide probes 0x3df3, 0xfd3, 0x13df3 in that order (minihwc.c) */
    CHECK_EQ_U(VCR_EXT_HWC, 0x3df3);
    CHECK_EQ_U(VCR_EXT_HWC_OLD, 0xfd3);
    CHECK_EQ_U(VCR_EXT_HWC_WXP, 0x13df3);
    /* our escapes stay above the range Microsoft reserves */
    CHECK(VCR_ESC_INFO > 0x10000u, "private escapes above 0x10000");
    /* CTL_CODE(FILE_DEVICE_VIDEO=0x23, fn, METHOD_BUFFERED, FILE_ANY_ACCESS) */
    CHECK_EQ_U(IOCTL_VCR_INFO, (0x23u << 16) | (0xa00u << 2));
    /* vendor-defined function codes start at 0x800 */
    CHECK(((IOCTL_VCR_INFO >> 2) & 0xfff) >= 0x800, "vendor function range");
}

/* VCR_ESC_2D_STATS grew four counters on 2026-09-27 (pattern fills, lines);
 * a gdilab built before asks for the old size and the display driver answers
 * exactly that much (vcrdd_escape.c), so the old layout must stay a prefix */
TEST(the_2d_stats_struct_only_ever_grows_at_the_end) {
    CHECK_EQ_U(VCR_2DS_SIZE_V1, 92);
    CHECK_EQ_U(OFF(vcr_2d_stats, pat_fills), VCR_2DS_SIZE_V1);
    CHECK_EQ_U(OFF(vcr_2d_stats, text_punt_why[0]), 52);
    CHECK_EQ_U(OFF(vcr_2d_stats, line_punts), VCR_2DS_SIZE_V1 + 12);
    CHECK_EQ_U(sizeof(vcr_2d_stats), VCR_2DS_SIZE_V1 + 16);
    /* the flags: new bits, the old ones where they were */
    CHECK_EQ_U(VCR_2DS_F_ENGINE, 0x1);
    CHECK_EQ_U(VCR_2DS_F_TEXT, 0x2);
    CHECK_EQ_U(VCR_2DS_F_PAT, 0x4);
    CHECK_EQ_U(VCR_2DS_F_LINE, 0x8);
    CHECK_EQ_U(VCR_INFO_F_TEXT2D, 0x40);
    CHECK_EQ_U(VCR_INFO_F_PAT2D, 0x80);
    CHECK_EQ_U(VCR_INFO_F_LINE2D, 0x100);
}

/* 2026-09-28: the read-only CLUT kind (include/vcr_clutread.h). A new kind
 * and a new positive flag - vcr_reg_op itself must not move, or an old vcrctl
 * talking to a new miniport (or the reverse) reads the wrong fields. */
TEST(the_clut_read_kind_leaves_the_reg_op_as_it_was) {
    CHECK_EQ_U(sizeof(vcr_reg_op), 24);
    CHECK_EQ_U(OFF(vcr_reg_op, value), 12);
    CHECK_EQ_U(OFF(vcr_reg_op, vga_index), 16);
    CHECK_EQ_U(OFF(vcr_reg_op, kind), 20);
    CHECK_EQ_U(VCR_REG_VGA_PORT, 5);
    CHECK_EQ_U(VCR_REG_CLUT, 6);
    /* 0x200 on its own branch; renumbered at the integration (2026-09-28):
     * D3DBigTex holds 0x200-0x800 and DdHeapFloor 0x1000 */
    CHECK_EQ_U(VCR_INFO_F_CLUT_READ, 0x2000);
    CHECK((VCR_INFO_F_CLUT_READ & (VCR_INFO_F_ALLOW_POKE | VCR_INFO_F_NO_ACCEL2D | VCR_INFO_F_NO_D3D |
                                   VCR_INFO_F_NO_TEXPORT | VCR_INFO_F_D3D32 | VCR_INFO_F_RESET3D |
                                   VCR_INFO_F_TEXT2D | VCR_INFO_F_PAT2D | VCR_INFO_F_LINE2D)) == 0,
          "a bit of its own");
}

/* 2026-09-28 integration of three branches that each took 0x200 for their own
 * switch (D3DBigTex, DdHeapFloor, ClutRead). vcr_info.flags crosses the
 * miniport -> display driver -> vcrctl boundary: two switches on one bit would
 * arm one of them whenever the other is set - DdHeapFloor = 1 would have
 * turned on 2048 textures. The whole map is pinned, and every flag must own
 * exactly one bit no other flag has. */
TEST(every_vcr_info_flag_owns_one_bit) {
    static const unsigned f[] = {
        VCR_INFO_F_ALLOW_POKE, VCR_INFO_F_NO_ACCEL2D, VCR_INFO_F_NO_D3D, VCR_INFO_F_NO_TEXPORT,
        VCR_INFO_F_D3D32, VCR_INFO_F_RESET3D, VCR_INFO_F_TEXT2D, VCR_INFO_F_PAT2D,
        VCR_INFO_F_LINE2D, VCR_INFO_F_BIGTEX, VCR_INFO_F_TEXDXT, VCR_INFO_F_TEX32,
        VCR_INFO_F_DDHEAPFLOOR, VCR_INFO_F_CLUT_READ, VCR_INFO_F_NO_GDIGAMMA,
    };
    unsigned i, seen = 0;
    CHECK_EQ_U(VCR_INFO_F_BIGTEX, 0x200);
    CHECK_EQ_U(VCR_INFO_F_TEXDXT, 0x400);
    CHECK_EQ_U(VCR_INFO_F_TEX32, 0x800);
    CHECK_EQ_U(VCR_INFO_F_DDHEAPFLOOR, 0x1000);
    CHECK_EQ_U(VCR_INFO_F_CLUT_READ, 0x2000);
    CHECK_EQ_U(VCR_INFO_F_NO_GDIGAMMA, 0x4000);
    for (i = 0; i < sizeof f / sizeof f[0]; i++) {
        CHECK(f[i] != 0 && (f[i] & (f[i] - 1)) == 0, "a flag is one bit");
        CHECK((seen & f[i]) == 0, "no two flags share a bit");
        seen |= f[i];
    }
    CHECK_EQ_U(seen, 0x7fffu);
}

/* 2026-12-04, M0.1 (docs/d3d-plan.md 2.0): the Direct3D plan's switch words
 * travel as appended vcr_info FIELDS, not as more flag bits - the flag map
 * above stays full at 0x7fff and nothing takes 0x8000. vcr_info only ever
 * grows at its end: every older field keeps its offset, and a miniport that
 * predates the words answers the 444 bytes it knows (size 444), which
 * VCR_INFO_HAS reads as absent - i.e. off - never as stale buffer bytes. */
TEST(the_d3d_switch_words_are_appended_to_vcr_info) {
    vcr_info v;
    CHECK_EQ_U(OFF(vcr_info, flags), 152);
    CHECK_EQ_U(OFF(vcr_info, glide_chips), 228);
    CHECK_EQ_U(OFF(vcr_info, edid), 312);
    CHECK_EQ_U(OFF(vcr_info, mon_src), 440);
    CHECK_EQ_U(OFF(vcr_info, d3dsafe), 444);    /* right where mon_src ended */
    CHECK_EQ_U(OFF(vcr_info, d3dfeat), 448);
    CHECK_EQ_U(sizeof(vcr_info), 452);          /* was 444, ending at mon_src */
    CHECK_EQ_U(VCR_D3DSAFE_FIFO, 0x1u);         /* Diag\D3DSafe bit 0: G01 */
    memset(&v, 0xa5, sizeof v);                 /* a reader's buffer, not zeroed */
    v.size = 444;                               /* the answer of a miniport before M0.1 */
    CHECK(VCR_INFO_HAS(v, mon_src), "mon_src was there");
    CHECK(!VCR_INFO_HAS(v, d3dsafe), "an older miniport's answer has no D3DSafe word");
    CHECK(!VCR_INFO_HAS(v, d3dfeat), "nor a D3DFeat word");
    v.size = 440;                               /* before mon_src */
    CHECK(!VCR_INFO_HAS(v, mon_src), "the field before is judged the same way");
    v.size = sizeof v;
    CHECK(VCR_INFO_HAS(v, d3dsafe) && VCR_INFO_HAS(v, d3dfeat), "a new miniport fills both");
}

/* the stale command FIFO guard's IOCTL and escape (G01): the next free codes,
 * and requests that never move once a tool is built against them */
TEST(the_fifo_guard_ioctl_escape_and_structs) {
    static const unsigned ioctls[] = {
        IOCTL_VCR_INFO, IOCTL_VCR_LOG_WRITE, IOCTL_VCR_LOG_READ, IOCTL_VCR_MAP_GLIDE,
        IOCTL_VCR_UNMAP_GLIDE, IOCTL_VCR_PCI_OP, IOCTL_VCR_REG, IOCTL_VCR_SLI, IOCTL_VCR_BOOT_OK,
        IOCTL_VCR_SNAPSHOT, IOCTL_VCR_CTX_DWORD, IOCTL_VCR_RESTORE_MODE, IOCTL_VCR_RESET_ENGINE,
        IOCTL_VCR_DDFLIP, IOCTL_VCR_VBLANK, IOCTL_VCR_CLOCK,
    };
    unsigned i;
    CHECK_EQ_U(IOCTL_VCR_FIFO_GUARD, (0x23u << 16) | (0xa10u << 2));
    CHECK_EQ_U(IOCTL_VCR_FIFO_GUARD, 0x232840u);
    CHECK_EQ_U(IOCTL_VCR_CLOCK, (0x23u << 16) | (0xa0fu << 2));    /* the last one before it */
    for (i = 0; i < sizeof ioctls / sizeof ioctls[0]; i++)
        CHECK(ioctls[i] != IOCTL_VCR_FIFO_GUARD, "an IOCTL code of its own");
    CHECK_EQ_U(VCR_ESC_FIFO, VCR_ESC_BASE + 12);
    CHECK_EQ_U(VCR_ESC_FIFO, 0x5643000cu);
    CHECK_EQ_U(VCR_ESC_CLOCK + 1, VCR_ESC_FIFO);
    CHECK_EQ_U(VCR_FG_OP_QUERY, 0);
    CHECK_EQ_U(VCR_FG_OP_GUARD, 1);
    CHECK_EQ_U(sizeof(vcr_fifo_guard_req), 20);
    CHECK_EQ_U(OFF(vcr_fifo_guard_req, op), 4);
    CHECK_EQ_U(OFF(vcr_fifo_guard_req, where), 8);
    CHECK_EQ_U(OFF(vcr_fifo_guard_req, pid), 12);
    CHECK_EQ_U(OFF(vcr_fifo_guard_req, excl_pid), 16);
    CHECK_EQ_U(sizeof(vcr_cmdfifo_regs), 28);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, basesize), 4);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, readptr), 8);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, amin), 12);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, amax), 16);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, depth), 20);
    CHECK_EQ_U(OFF(vcr_cmdfifo_regs, holes), 24);
    /* 124 -> 256 in stage C (G01): the owner slot table vcrctl fifo prints
     * was appended. Deliberate, and before any build shipped the IOCTL - the
     * prefix below keeps every offset stage A pinned. */
    CHECK_EQ_U(sizeof(vcr_fifo_guard_res), 256);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, result), 4);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, fifo[0].basesize), 12);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, fifo[1].basesize), 40);     /* cmdFifo1, whole */
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, fifo[1].holes), 60);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, basesize_after), 64);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, status_before), 72);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, status_after), 76);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, owners), 80);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, owner_pid), 84);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, forgotten), 88);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, sli_chips), 92);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, nchips), 96);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, slave_basesize), 100);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, resets), 112);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, fails), 116);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, refusals), 120);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, nslots), 124);
    CHECK_EQ_U(OFF(vcr_fifo_guard_res, slot), 128);
    CHECK_EQ_U(VCR_FG_MAX_SLOTS, 8);
    CHECK_EQ_U(sizeof(vcr_fifo_slot), 16);
    CHECK_EQ_U(OFF(vcr_fifo_slot, views), 4);
    CHECK_EQ_U(OFF(vcr_fifo_slot, verdict), 8);
    CHECK_EQ_U(OFF(vcr_fifo_slot, forgotten), 12);
}

/* the tiled buffer lab (MEASUREMENT ONLY, display/vcrdd_lab.c): escape +14,
 * event 514 'what' 24 - past the codes M0.1 gave G01 (+12, 'what' 2-6) and
 * past those it holds for G02/G03 (+13, 'what' 7-23); no IOCTL, no Diag bit,
 * no vcr_info field. vcrctl lab speaks these structs, so every field's offset
 * is pinned: two swapped fields keep the size and turn an older vcrctl's
 * "refused" into "tiled". The #ifdef lines are tripwires for the rebase onto
 * G01, whose vcr_ioctl.h names its next free 'what' and its G02 escape: they
 * compile to nothing until those names exist, then fail while the lab's codes
 * are still counted as free */
TEST(the_tiled_lab_escape_what_and_structs) {
    CHECK_EQ_U(VCR_ESC_LAB, VCR_ESC_BASE + 14);
    CHECK_EQ_U(VCR_ESC_LAB, 0x5643000eu);
    CHECK(VCR_ESC_LAB != VCR_ESC_BASE + 13, "+13 stays G02's (VCR_ESC_ENGINE_FAULT)");
    CHECK(VCR_ESC_LAB != VCR_ESC_FIFO && VCR_ESC_LAB != VCR_ESC_CLOCK &&
          VCR_ESC_LAB != VCR_ESC_2D_STATS && VCR_ESC_LAB > VCR_ESC_FIFO, "a new escape");
    CHECK_EQ_U(VCR_DDE_LAB, 24u);
    CHECK_EQ_U(VCR_LAB_TILED_Z, 0x1u);
    CHECK_EQ_U(VCR_LAB_TILED_RT, 0x2u);
    CHECK_EQ_U(VCR_LAB_MASK, 0x3u);
    CHECK(VCR_LABR_OK == 0u && VCR_LABR_NOT_VSA100 != VCR_LABR_BAD_VALUE &&
          VCR_LABR_BAD_MASK != VCR_LABR_BAD_SIZE && VCR_LABR_BAD_RESERVED != VCR_LABR_BAD_VALUE,
          "distinct answers");
    /* the answers vcrctl turns into its exit codes: 0 OK, 1 NOT_VSA100, 3 BUSY */
    CHECK_EQ_U(VCR_LABR_BAD_SIZE, 1u);
    CHECK_EQ_U(VCR_LABR_BAD_MASK, 2u);
    CHECK_EQ_U(VCR_LABR_BAD_VALUE, 3u);
    CHECK_EQ_U(VCR_LABR_BAD_RESERVED, 4u);
    CHECK_EQ_U(VCR_LABR_NOT_VSA100, 5u);
    CHECK_EQ_U(VCR_LABR_BUSY, 6u);
#ifdef VCR_DDE_NEXT_FREE
    CHECK(VCR_DDE_LAB < VCR_DDE_NEXT_FREE, "the lab's 'what' is not the next free one");
#endif
#ifdef VCR_DDE_G03_LAST
    CHECK(VCR_DDE_LAB > VCR_DDE_G03_LAST, "the lab's 'what' is past G02/G03's");
#endif
#ifdef VCR_RESERVED_ESC_G02
    CHECK(VCR_ESC_LAB != VCR_RESERVED_ESC_G02, "the lab's escape is not G02's");
#endif
    CHECK(VCR_LABE_BITS != VCR_LABE_TARGET && VCR_LABE_TARGET != VCR_LABE_CPU, "distinct lines");
    CHECK(VCR_LABT_LINEAR == 0u && VCR_LABT_TILED == 1u && (VCR_LABT_REFUSED & 0xfu) == 0u,
          "a refusal code carries its reason in the low nibble");
    CHECK_EQ_U(VCR_LABW_COUNT, 4u);
    CHECK_EQ_U(sizeof(vcr_lab_req), 16);
    CHECK_EQ_U(OFF(vcr_lab_req, mask), 4);
    CHECK_EQ_U(OFF(vcr_lab_req, value), 8);
    CHECK_EQ_U(OFF(vcr_lab_req, reserved), 12);
    CHECK_EQ_U(sizeof(vcr_lab_res), 96);
    CHECK_EQ_U(OFF(vcr_lab_res, size), 0);
    CHECK_EQ_U(OFF(vcr_lab_res, result), 4);
    CHECK_EQ_U(OFF(vcr_lab_res, bits), 8);
    CHECK_EQ_U(OFF(vcr_lab_res, before), 12);
    CHECK_EQ_U(OFF(vcr_lab_res, changes), 16);
    CHECK_EQ_U(OFF(vcr_lab_res, targets), 20);
    CHECK_EQ_U(OFF(vcr_lab_res, rt_tiled), 24);
    CHECK_EQ_U(OFF(vcr_lab_res, rt_refused), 28);
    CHECK_EQ_U(OFF(vcr_lab_res, z_tiled), 32);
    CHECK_EQ_U(OFF(vcr_lab_res, z_refused), 36);
    CHECK_EQ_U(OFF(vcr_lab_res, writes_tiled), 40);
    CHECK_EQ_U(OFF(vcr_lab_res, last_why), 44);
    CHECK_EQ_U(OFF(vcr_lab_res, last_off), 48);
    CHECK_EQ_U(OFF(vcr_lab_res, last_pitch), 52);
    CHECK_EQ_U(OFF(vcr_lab_res, last_rows), 56);
    CHECK_EQ_U(OFF(vcr_lab_res, warn), 60);
    CHECK_EQ_U(sizeof(((vcr_lab_res *)0)->warn), 4u * VCR_LABW_COUNT);
    CHECK_EQ_U(OFF(vcr_lab_res, regions), 76);
    CHECK_EQ_U(OFF(vcr_lab_res, whole_fills), 80);
    CHECK_EQ_U(OFF(vcr_lab_res, untracked), 84);
    CHECK_EQ_U(OFF(vcr_lab_res, contexts), 88);
    CHECK_EQ_U(OFF(vcr_lab_res, owner_pid), 92);
}

/* the allocation table's event ids (vcr_events.h): G01's three, and one
 * case per id - two entries sharing a code are a "duplicate case value"
 * compile error here, so a colliding design cannot land unnoticed (the
 * enum alone would accept the duplicate silently) */
static unsigned event_id_known(unsigned code)
{
    switch (code) {
#define VCR_EVENT(name, code, desc) case code:
    VCR_EVENT_TABLE
#undef VCR_EVENT
        return 1;
    }
    return 0;
}

TEST(the_d3d_plan_event_ids_are_allocated_once) {
    CHECK_EQ_U(VCR_EV_FIFO_GUARD, 309);        /* miniport, HW range */
    CHECK_EQ_U(VCR_EV_GLIDE_GONE, 406);        /* miniport, IOCTL range */
    CHECK_EQ_U(VCR_EV_DD_ENGINE, 514);         /* display DLL engine events, by 'what' */
    CHECK_EQ_U(VCR_EV_ENGINE_RESET, 308);      /* the neighbours stay where they were */
    CHECK_EQ_U(VCR_EV_POKE, 405);
    CHECK_EQ_U(VCR_EV_DD_D3D, 513);
    CHECK(event_id_known(309) && event_id_known(406) && event_id_known(514), "in the table");
    CHECK(!event_id_known(310) && !event_id_known(407) && !event_id_known(515), "the next ids are free");
}

MUNIT_MAIN("vcr-kmd HWCEXT ABI", {
    RUN(request_and_result_sizes);
    RUN(request_offsets_match_glide);
    RUN(result_offsets_match_glide);
    RUN(escape_codes_and_ioctls);
    RUN(the_2d_stats_struct_only_ever_grows_at_the_end);
    RUN(the_clut_read_kind_leaves_the_reg_op_as_it_was);
    RUN(every_vcr_info_flag_owns_one_bit);
    RUN(the_d3d_switch_words_are_appended_to_vcr_info);
    RUN(the_tiled_lab_escape_what_and_structs);
    RUN(the_fifo_guard_ioctl_escape_and_structs);
    RUN(the_d3d_plan_event_ids_are_allocated_once);
})
