"""The inverted / garbled Quake III colours on .124 (V5 6000), as VERIFIED on the card
2026-12-15 - and the user's directive that the harness keeps seeing the video output.

The logic of both fixes is pinned elsewhere:
  * tests/native/test_vcr_kmd_palguard.c - Diag\\PalGuard's decisions and the 3-3-2 palette
    arithmetic (include/vcr_palguard.h);
  * tests/native/test_h5_glide_guards.c + test_h5_glide_fixes.py - the Glide same-mode depth.

This file pins what the HARDWARE said, from the evidence committed with the fix
(voodoo-cleanroom/vcr-kmd/evidence/colours_1214/hw/), so the README's claims cannot drift
from the measurement, and the documents that tell a later session how to LOOK at the
output cannot silently lose it:

  T1  PalGuard off, Glide 07c96fd9: an 8 bpp PDEV under the game, a palette write under the
      Glide owner WRITTEN, and the overlay's colour-table bank holds a PALETTE (the user's
      "mainly bright yellow and garbled" picture).
  T2  PalGuard on:  the same 8 bpp PDEV, the write HELD, the bank holds Glide's own ramp.
  T3  PalGuard on + the samemode Glide: a 16 bpp PDEV, Quake III's 2x ramp through the gamma
      hook (entry 128 = ffffff), the bank holds that ramp.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HW = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "colours_1214" / "hw"


def run(label):
    return json.loads((HW / label / "run.json").read_text())


def ring(label):
    """The ring lines of THIS run only. A `vcrctl log` holds the whole boot, so T2's dump
    still carries T1's lines: keep the entries from the run's own start (its `vcrctl info`
    log_next_seq, taken before the game was launched)."""
    first = run(label)["info_before"]["log_next_seq"]
    out = []
    for ln in (HW / label / "ring.txt").read_text().splitlines():
        p = ln.split()
        if p and p[0].isdigit() and int(p[0]) >= first:
            out.append(ln)
    assert out, label
    return "\n".join(out)


def entries(r, key):
    return r["clut"][key]["entries"]


def test_t1_the_fault_a_palette_in_the_overlays_bank():
    r = run("T1_guardoff_glide07c9")
    fb = r["fbshot"]
    assert fb["ok"] and fb["layer"] == "overlay" and fb["sli_chips"] == 4
    assert fb["tc_clut_applied"] and fb["tc_clut_bank"] == 0 and fb["tc_clut_bypass"] == 0
    assert fb["tc_clut_kind"] == "palette"
    # Windows' reserved colours 0-7 at Quake III's 2x ramp (800000 -> ff0000, c0c0c0 -> ffffff)
    assert entries(r, "0+16")[:8] == ["000000", "ff0000", "00ff00", "ffff00",
                                      "0000ff", "ff00ff", "00ffff", "ffffff"]
    # bank 1 (the other bank) untouched: identity
    assert entries(r, "256+16") == ["%02x%02x%02x" % (i, i, i) for i in range(16)]
    t = ring("T1_guardoff_glide07c9")
    assert "mode 52: 1024x768x8@100" in t
    assert "under Glide owner" in t and ": WRITTEN" in t


def test_t2_the_guard_holds_the_write_and_glides_ramp_stays():
    r = run("T2_guardon_glide07c9")
    fb = r["fbshot"]
    assert fb["tc_clut_kind"] == "ramp" and fb["tc_clut_128"] == "969696"
    t = ring("T2_guardon_glide07c9")
    assert "mode 52: 1024x768x8@100" in t          # the hack still fires with the old Glide
    assert "held (Diag\\PalGuard)" in t
    assert ": WRITTEN" not in t


def test_t3_the_samemode_glide_gets_a_truecolour_pdev_and_full_brightness():
    r = run("T3_guardon_glidesamemode")
    fb = r["fbshot"]
    assert fb["tc_clut_kind"] == "ramp" and fb["tc_clut_128"] == "ffffff"
    e = entries(r, "120+16")
    assert e[:8] == ["f0f0f0", "f2f2f2", "f4f4f4", "f6f6f6", "f8f8f8", "fafafa", "fcfcfc", "fefefe"]
    assert e[8:] == ["ffffff"] * 8                   # the 2x overbright ramp clamps at 128
    t = ring("T3_guardon_glidesamemode")
    assert "mode 120: 1024x768x16@100" in t
    assert "mode 52:" not in t
    assert "gamma ramp loaded (entry 64 808080, 128 ffffff)" in t


def test_the_readme_states_what_the_card_said():
    s = (HW.parent / "README.md").read_text()
    assert "Hardware results (2026-12-15)" in s
    for needle in ("WRITTEN", "held (Diag\\PalGuard)", "mode 120", "128 `ffffff`"):
        assert needle in s, needle


def test_claude_md_and_the_driver_skill_keep_the_way_to_see_the_output():
    """User directive 2026-12-15: 'in the driver development skill make sure this is
    referenced and in the claude md so we can have you visually see output to verify
    quality'."""
    cm = (ROOT / "CLAUDE.md").read_text()
    assert "SEE WHAT THE MONITOR GETS" in cm
    assert "fbshot C:\\vcr\\fb_<label>.bmp --clut" in cm
    assert "ClutRead = 1" in cm
    sk = (ROOT / ".claude" / "skills" / "voodoo3-driver-dev" / "SKILL.md").read_text()
    assert "SEE THE VIDEO OUTPUT" in sk and "--clut" in sk and "q3_clut_run.py" in sk
    for other in ("voodoo5-driver-dev", "driver-bench"):
        assert "fbshot --clut" in (ROOT / ".claude" / "skills" / other / "SKILL.md").read_text(), other
    # the template the documents point at exists and takes any title
    tool = (HW / "q3_clut_run.py").read_text()
    for flag in ('"--dir"', '"--bat"', '"--image"', "--clut"):
        assert flag in tool, flag
