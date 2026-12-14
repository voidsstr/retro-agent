"""vcr-kmd: no 8 bpp palette in the colour table a Glide game reads (clean-room
lane, 2026-12-14), and fbshot's 15-32 bpp colours through that table.

The user saw Quake III's colours "all inverted" on .124 (V5 6000) on 12-05 and
"all mixed up" on 12-11, while the engine's screenshot and `vcrctl fbshot`
looked right. Most likely cause (every code link confirmed; the XP step - a
DrvSetPalette during the Glide session - not yet observed on the card): with
the desktop at 1024x768, Glide's same-mode hack ran every Quake III session
over a 1024x768x8 PDEV, and an 8 bpp palette write landed in colour-table bank
0, which the Glide overlay reads as a per-channel lookup. Every capture reads
memory BEFORE that table, so none could see it.

The decisions are run by tests/native/test_vcr_kmd_palguard.c; these pin the
glue that cannot run on the host: the switch (default OFF until it has run on
the card), DrvSetPalette's guard and its once-per-owner INFO line, the reload
at the owner's release, the corrected vcr_gamma.h note, and fbshot applying the
table (or saying it did not).
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
VCRDD = (KMD / "display" / "vcrdd.c").read_text()
ESC = (KMD / "display" / "vcrdd_escape.c").read_text()
G2D = (KMD / "display" / "vcrdd_2d.c").read_text()
HDR = (KMD / "display" / "vcrdd.h").read_text()
MP = (KMD / "miniport" / "vcrmp.c").read_text()
IOCTL = (KMD / "include" / "vcr_ioctl.h").read_text()
GAMMA = (KMD / "include" / "vcr_gamma.h").read_text()
GUARD = (KMD / "include" / "vcr_palguard.h").read_text()
EVENTS = (KMD / "include" / "vcr_events.h").read_text()
CTL = (KMD / "tools" / "vcrctl.c").read_text()
FBH = (KMD / "include" / "vcr_fbshot.h").read_text()
README = (KMD / "README.md").read_text()


def func(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i)]


def code(s):
    """the C without its comments"""
    return re.sub(r"/\*.*?\*/", "", s, flags=re.S)


# ---- the switch ---------------------------------------------------------------------------

def test_the_switch_is_a_positive_flag_off_by_default_read_at_every_mode_change():
    assert re.search(r"#define VCR_INFO_F_PALGUARD\s+0x8000\b", IOCTL)
    fill = code(func(MP, "static void fill_info("))
    assert '(VcrDiagGet(L"PalGuard", 0) ? VCR_INFO_F_PALGUARD : 0)' in fill
    # read in fill_info (every IOCTL_VCR_INFO), not latched at boot: the 8 bpp
    # PDEV of Glide's same-mode open is a new one and asks again
    reads = sum(code(f.read_text()).count('L"PalGuard"') for f in (KMD / "miniport").glob("*.c"))
    assert reads == 1
    init = code(func(G2D, "void VcrDd2dInit(VCR_PDEV *pd)"))
    assert "pd->pal_guard = 0;" in init
    assert init.index("pd->pal_guard = 0;") < init.index("IOCTL_VCR_INFO")
    assert "pd->pal_guard = (info.flags & VCR_INFO_F_PALGUARD) ? 1 : 0;" in init
    assert "ULONG       pal_guard;" in HDR


def test_the_readme_row_says_off_and_why():
    row = next(ln for ln in README.splitlines() if ln.startswith("| `PalGuard` |"))
    assert "default OFF" in row and "0x8000" in row
    assert "vcr_palguard.h" in row


# ---- DrvSetPalette ------------------------------------------------------------------------

def test_drvsetpalette_holds_the_write_under_a_glide_owner_when_armed():
    fn = code(func(VCRDD, "BOOL APIENTRY DrvSetPalette("))
    # the colours are always taken into the PDEV's palette first ...
    get = fn.index("PALOBJ_cGetColors(")
    gate = fn.index("vcr_pal_may_load(pd->bpp, pd->exclusive_pid, pd->pal_guard)")
    load = fn.index("VcrDdLoadPalette(pd, iStart, cColors);")
    assert get < gate < load
    # ... and only the hardware write is held, counted, and reported TRUE
    held = fn[gate:load]
    assert "pd->pal_held++;" in held and "return TRUE;" in held
    # the polarity: hold when the guard says NO (a dropped `!` would swallow
    # every 8 bpp palette with the switch OFF, and write under the owner ON)
    assert "if (!vcr_pal_may_load(pd->bpp, pd->exclusive_pid, pd->pal_guard)) {" in fn
    # one INFO line per owner, armed or not (LogLevel 2 must see it): the
    # switch appears only in the message's ?:, never in the condition
    assert "if (vcr_pal_log_owner_write(pd->exclusive_pid, pd->pal_logged_for)) {" in fn
    say = fn[fn.index("vcr_pal_log_owner_write(pd->exclusive_pid, pd->pal_logged_for)"):gate]
    assert "VCR_LV_INFO" in say and "pd->pal_logged_for = pd->exclusive_pid;" in say
    assert '"DrvSetPalette %u+%u under Glide owner %u: %s"' in say
    assert 'pd->pal_guard ? "held (Diag\\\\PalGuard)" : "WRITTEN"' in say


def test_the_palette_comes_back_at_the_owners_release_and_at_reassert():
    rls = code(ESC[ESC.index("case VCR_HWC_HWCRLSEXCLUSIVE:"):ESC.index("case VCR_HWC_UNMAP_MEMORY:")])
    # after RESTORE_MODE succeeded and the owner was cleared - never on the
    # refused (non-owner) or failed paths, which break out before it
    tail = rls[rls.rindex("pd->exclusive_pid = 0;"):]
    assert "vcr_pal_reload_at_release(pd->bpp, pd->pal_guard)" in tail
    assert "VcrDdLoadPalette(pd, 0, 256);" in tail
    assert "pd->pal_held = 0;" in tail and "pd->pal_logged_for = 0;" in tail
    assert rls.index("IOCTL_VCR_RESTORE_MODE") < rls.index("vcr_pal_reload_at_release(")
    # DrvAssertMode(TRUE) clears a stale owner and its mode set loads the
    # palette; the held count is said and reset there
    am = code(func(VCRDD, "BOOL APIENTRY DrvAssertMode("))
    assert am.index("held = pd->pal_held;") < am.index("pd->pal_held = 0;") < \
        am.index("ok = VcrDdSetMode(pd);") < am.index('"palette %s at re-assert')
    assert 'ok ? "back" : "NOT back - mode set failed"' in am
    assert "VcrDdLoadPalette(pd, 0, 256);" in code(func(VCRDD, "BOOL VcrDdSetMode("))


def test_the_new_log_lines_fit_the_ring():
    """VCR_LOG_MSG_LEN is 96: each new line's text, expanded at its largest
    values (a ULONG is 10 digits, %s the longer of its two words), must stay
    within 95 characters - read from the source, not retyped."""
    fmts = {
        VCRDD: [('"DrvSetPalette %u+%u under Glide owner %u: %s"', "held (Diag\\PalGuard)"),
                ('"palette %s at re-assert (%u write(s) held for owner %u)"',
                 "NOT back - mode set failed")],
        ESC: [('"palette reloaded at the Glide release (%u write(s) held)"', "")],
    }
    for src, wanted in fmts.items():
        for f, longest_s in wanted:
            assert f in src, f
            text = f.strip('"').replace("\\\\", "\\")
            n = len(text) + text.count("%u") * (10 - 2) + text.count("%s") * (len(longest_s) - 2)
            assert n <= 95, (n, f)
    assert "4 palette reloaded" in EVENTS and "3 a palette write under a Glide owner" in EVENTS


def test_the_gamma_hook_is_still_offered_at_16_and_32_bpp_only():
    """the guard leaves GDI gamma alone: at 16/32 bpp a game's ramp is how id
    Tech 3 gets hardware gamma under Glide (vcr_gamma.h); at 8 bpp the cap
    stays off (the table is the palette there)"""
    dev = func(VCRDD, "static void fill_devinfo(")
    assert re.search(r"if \(vcr_gamma_depth_ok\(pd->bpp\)\)\s+di->flGraphicsCaps2 \|= GCAPS2_CHANGEGAMMARAMP;", dev)
    assert "pal_guard" not in func(VCRDD, "BOOL APIENTRY DrvIcmSetDeviceGammaRamp(")


def test_the_wrong_8bpp_note_in_vcr_gamma_h_is_corrected():
    assert "GDI does not offer one at 8 bpp either" not in GAMMA
    assert "include/vcr_palguard.h" in GAMMA
    assert "GLIDE_EXCLUSION" in GUARD     # the vendor driver's own guard, cited


# ---- fbshot: the colour table at 15-32 bpp -------------------------------------------------

def test_fbshot_applies_the_layers_table_or_says_the_colours_are_unverified():
    fb = code(func(CTL, "static int cmd_fbshot("))
    # the layer's own bank and bypass bit
    assert "tc_first = vcr_fb_clut_first(vpc, is_overlay);" in fb
    assert "tc_bypass = vcr_fb_clut_bypassed(vpc, is_overlay);" in fb
    # only the kernel's read-only kind (1 = kernel): no dacAddr left moved
    assert "clut_read(tc_first, 1, clut, &tc_why)" in fb
    # with the overlay ON (a Glide session) only when asked - by the register,
    # not the layer name, so an overlay over a desktop is covered too
    assert "else if ((vpc & VCR_VPC_OVERLAY_EN) && !want_clut)" in fb
    # applied per pixel, after the decode
    assert "c = vcr_fb_clut_apply(c, clut);" in fb
    # unread: said in the JSON - never a frame passed off as proof - and NOT on
    # stderr: the agent's EXEC gives the child one pipe for stdout and stderr,
    # so a banner there lands inside the JSON object (review, 2026-12-14)
    assert '\\"colours\\":\\"UNVERIFIED - the colour table was not applied: %s\\",' in fb
    assert '\\"tc_clut_applied\\":%s,' in fb
    assert "stderr" not in fb and "CLUT NOT APPLIED" not in CTL
    # an applied table says whether the picture is exact (24/32 bpp, point)
    assert "tc_exact = vcr_fb_clut_exact(fmt, vpc, is_overlay);" in fb
    assert '\\"tc_clut_exact\\":%s,' in fb
    # the CLI
    assert 'if (!strcmp(argv[i], "--clut"))' in CTL
    assert "rc = cmd_fbshot(fbpath, fbprobe, fbclut);" in CTL


def test_fbshot_header_no_longer_says_15_32_bpp_are_raw():
    assert "32 bpp are raw (the identity/gamma CLUT is not applied)" not in FBH
    for name in ("vcr_fb_clut_first", "vcr_fb_clut_bypassed", "vcr_fb_clut_apply",
                 "vcr_fb_clut_kind", "vcr_fb_clut_exact"):
        assert f"static __inline" in FBH and name in FBH, name
