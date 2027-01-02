"""The capability markers our ICD and our h5 Glide declare, and the values the
3dfx Control Panel gates on them, agree - on both sides (clean-room lane; panel
2.3.0+, this file since panel 2.4.0, 2026-12-16).

The fork's own fxcaps.h (retro3dfx-gl, ICD 0.1.93+) names this file as the test
that every marker is a value its parser maps to a known mode; until 2026-12-16 the
file did not exist.

AUDIT FINDING (ICD 0.1.93 / panel 2.3.0): no test linked the panel's gated
markers to the ICD's fxcaps.h, and the ICD's marker check
(test_icd_doom3_source.py) skips every variable whose parser is not in fxdoom3.h -
9 of 37 markers, RETROGL_TEXCOMPRESS=force (the first gated value) among them.
Two mutations passed every test: the panel's two-sided stencil "Off" written as
"off" (a word the parser reads, a marker nothing declares - Off hidden on every
box), and fxcaps.h's "RETROGL_CAP:RETROGL_TEXCOMPRESS=force" typed "=frce" (Force
hidden on every box). So, here:

 (a) every marker of the clone checkout's fxcaps.h is a value its variable's
     parser reads, for EVERY variable - one with no parser registered below fails,
     so a new switch cannot slip past unchecked;
 (b) every value the panel gates on our ICD (CTL_CAP_ICD in
     scripts/3dfx/3dfxctl/ctl_logic.h) is declared by the checkout's fxcaps.h or
     by the fork branch named for it (fork_source_support.PENDING_MARKERS) - a
     marker no branch is named for must be in the checkout;
 (c) the same for our h5 Glide (CTL_CAP_GLIDE: gcaps.h, hwcaaf.c's blob);
 (d) the panel never gates a value its build declares as the DEFAULT: that value
     is the panel's absent choice (writing it is pointless, and for the AA filter
     trio any written value arms the hooks);
 (e) tests/native/fxcaps_pin.h is the checkout's fxcaps.h byte for byte (the
     native panel test builds the ICD's real table from it where no clone exists).

The clones are the gitignored ones under voodoo-cleanroom/build/ (the main
tree's when a worktree has none); a branch is read through the clone's object
store, never its working tree. Without them a check SKIPS loudly - it does not pass.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
LOGIC = (REPO / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h").read_text()
PIN = REPO / "tests" / "native" / "fxcaps_pin.h"
GL_DIR = "src/mesa/drivers/glide"
H5 = "glide3x/h5"
ICD = fss.clone_root("retro3dfx-gl", GL_DIR + "/fxcaps.h", REPO)
GLIDE = fss.clone_root("retro3dfx-glide", H5 + "/glide3/src", REPO)

# variable -> (header under src/mesa/drivers/glide, its parser, the pattern of the
# words it reads in that body). None = a number, read with atof (any value). A
# header that is not in this clone (a switch newer than the checkout) is skipped
# for that variable - its markers are not in this fxcaps.h either.
WORD = r'fxdm_word\(e, "([^"]*)"\)'
PARSERS = {
    "RETROGL_TEXCOMPRESS": ("fxtexcomp.h", "fxtc_mode", r'fxtc_word\(e, "([^"]*)"\)'),
    "RETROGL_COLOR16": ("fxcolor16.h", "fxc16_switch", r"e\[0\] == '(.)'"),
    "RETROGL_EXT_SHADOW": ("fxstatetex.h", "fxst_shadow_switch", r'"([^"]*)"'),
    "RETROGL_EMULATE": ("fxdoom3.h", "fxem_mode", WORD),
    "RETROGL_DOT3": ("fxdoom3.h", "fxd3_mode", WORD),
    "RETROGL_CUBEMAP": ("fxdoom3.h", "fxcm_mode", WORD),
    "RETROGL_STENCIL2S": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    "RETROGL_ZBIAS": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    "RETROGL_TNL_COMPACT": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    # ICD 0.1.100: the light split, opt-in (fxdm_offon reads the same words)
    "RETROGL_LIGHTSPLIT": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    # ICD 0.1.94 (fork branches retro3dfx-094-reuse / -palette)
    "RETROGL_TNL_REUSE": ("../../tnl/t_reuse.h", "tnlr_mode", r'tnlr_word\(e, "([^"]*)"\)'),
    "RETROGL_DOT3PAL": ("fxd3pal.h", "fxd3p_mode", WORD),
    # ICD 0.1.95: who is offered vertex buffers (tnl/t_vboguard.h)
    "RETROGL_VBO": ("../../tnl/t_vboguard.h", "tnlv_vbo_mode", r'tnlv_word\(e, "([^"]*)"\)'),
    # ICD 0.1.104 declares the switches the 0.1.101-0.1.103 candidates added. CULL and
    # UBCOLOR read the on/off words (fxdm_offon / fxdm_onoff); TRILINEAR reads "dither"
    # itself and the rest through fxdm_offon; STRIPS reads 0..64 itself - 0 is off, 1 the
    # default chain, 2.. that chain - and the on/off words through fxdm_offon
    "RETROGL_CULL": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    "RETROGL_UBCOLOR": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    "RETROGL_TRILINEAR": (("fxtrilin.h", "fxdoom3.h"), ("fxtri_mode", "fxdm_on_word", "fxdm_off_word"),
                          r'(?:strcmp|fxdm_word)\(e, "([^"]*)"\)'),
    "RETROGL_STRIPS": (("fxstrip.h", "fxdoom3.h"), ("fxstrip_mode", "fxdm_on_word", "fxdm_off_word"),
                       r'fxdm_word\(e, "([^"]*)"\)|v <= (FXSTRIP_MIN_MAX)'),
    # ICD 0.1.105 declares the switches of its three candidates, each on unless 0 or an
    # off word: TEXROUND and COMPACT2 are read with fxdm_onoff in fxsetup.c, D3PALSSE
    # with fxd3s_mode (fxd3psse.h), which hands the string to fxdm_onoff
    "RETROGL_TEXROUND": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    "RETROGL_D3PALSSE": (("fxd3psse.h", "fxdoom3.h"), ("fxd3s_mode", "fxdm_on_word", "fxdm_off_word"),
                         WORD),
    "RETROGL_COMPACT2": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    # ICD 0.1.106-wbuf16 candidate (fork branch retro3dfx-0107-wbuf16): opt-in, fxwb_mode hands
    # the string to fxdm_offon
    "RETROGL_WBUFFER": ("fxdoom3.h", ("fxdm_on_word", "fxdm_off_word"), WORD),
    # numbers: fxaalb_bias ("auto", "0", [-2, 0], "*") and FX_LOD_BIAS (atof)
    "RETROGL_AA_LOD_BIAS": None,
    "FX_LOD_BIAS": None,
}


def _icd():
    if ICD is None:
        pytest.skip("no retro3dfx-gl clone carrying fxcaps.h (ICD 0.1.93+) under "
                    "voodoo-cleanroom/build/ - the ICD capability markers were NOT checked")
    return ICD


def _glide():
    if GLIDE is None:
        pytest.skip("no retro3dfx-glide clone under voodoo-cleanroom/build/ - the Glide "
                    "capability markers were NOT checked")
    return GLIDE


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _panel_gates(macro):
    """{marker} the panel gates a value on, for CTL_CAP_ICD or CTL_CAP_GLIDE (comments
    stripped: a marker in a comment gates nothing)."""
    prefix = {"CTL_CAP_ICD": "RETROGL_CAP:", "CTL_CAP_GLIDE": "RETRO3DFX_CAP:"}[macro]
    logic = fss.strip_comments(LOGIC)
    assert re.search(r'#define\s+%s\(var,\s*val\)\s+"%s"\s+var\s+"="\s+val' % (macro, prefix),
                     LOGIC), f"{macro} no longer spells {prefix}<var>=<val>"
    return {f"{prefix}{v}={x}" for v, x in
            re.findall(r'\b%s\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)' % macro, logic)}


def _icd_checkout_markers():
    return fss.declared_markers((_icd() / GL_DIR / "fxcaps.h").read_text(errors="replace"),
                                "RETROGL_")


def _icd_judged_markers():
    """The markers of the ICD the panel is judged against: the checkout's, or - while the
    checkout is behind the pending pin branch (fss.pending_icd_ref) - that branch's."""
    root = _icd()
    ref = fss.pending_icd_ref(root)
    if ref:
        return fss.declared_markers(fss.show(root, ref, GL_DIR + "/fxcaps.h"), "RETROGL_")
    return _icd_checkout_markers()


def _glide_checkout_markers():
    out = set()
    for p in sorted((_glide() / H5).rglob("*.[ch]")):
        t = p.read_text(encoding="latin-1")
        if "RETRO3DFX_" in t:
            out |= fss.declared_markers(t, "RETRO3DFX_")
    return out


def _at_ref(root, ref, paths, prefix):
    """The markers `ref` declares (the files under `paths` that carry `prefix`)."""
    got = set()
    for f in fss.files_containing(root, ref, prefix, paths):
        if f.endswith((".c", ".h")):
            got |= fss.declared_markers(fss.show(root, ref, f), prefix)
    return got


# ---- (a) the ICD's markers are values their parsers read ------------------------------

def test_every_icd_marker_is_a_value_its_parser_reads():
    d = _icd() / GL_DIR
    markers = sorted(_icd_checkout_markers())
    assert "RETROGL_CAPS 1" in markers
    seen = {}
    for m in markers:
        if m == "RETROGL_CAPS 1":
            continue
        kind, rest = m.split(":", 1)
        var, val = rest.split("=", 1)
        assert len(m) <= 96, m
        seen.setdefault(var, set()).add((kind, val))
        assert var in PARSERS, f"{m}: no parser registered for {var} here - its markers go unchecked"
        p = PARSERS[var]
        if p is None:
            assert val in ("auto", "*") or re.fullmatch(r"-?\d+(\.\d+)?", val), m
            if var == "RETROGL_AA_LOD_BIAS" and val not in ("auto", "*"):
                assert -2.0 <= float(val) <= 0.0, m
            continue
        hdr, fn, rx = p
        hdrs = (hdr,) if isinstance(hdr, str) else hdr
        for h in hdrs:
            assert (d / h).is_file(), f"{m}: {h} (its parser's header) is not in this clone"
        src = "".join((d / h).read_text(errors="replace") for h in hdrs)
        body = "".join(_func_body(src, f) for f in ((fn,) if isinstance(fn, str) else fn))
        words = {w for g in re.findall(rx, body) for w in ((g,) if isinstance(g, str) else g) if w}
        assert words, f"{fn}: the word pattern no longer matches its body"
        if var == "RETROGL_STRIPS" and "FXSTRIP_MIN_MAX" in words:
            # fxstrip_mode reads a number up to FXSTRIP_MIN_MAX itself
            top = int(re.search(r"#define\s+FXSTRIP_MIN_MAX\s+(\d+)", src).group(1))
            if re.fullmatch(r"\d+", val):
                assert int(val) <= top, f"{m}: {val} is past FXSTRIP_MIN_MAX ({top})"
                continue
        assert val in words, f"{m}: '{val}' is not a word {fn} ({hdrs}) reads"
    for var, kinds in seen.items():
        assert any(k == "RETROGL_DEFAULT" for k, _ in kinds), f"{var}: no default marker"
        assert any(k == "RETROGL_CAP" for k, _ in kinds), f"{var}: a default and no value"


def test_the_parser_registry_fails_a_typo_and_an_unregistered_switch():
    """The checker itself: the audit's mutation (b) - "=frce" - and a marker of a
    variable nobody registered must both be caught, not skipped."""
    d = _icd() / GL_DIR
    hdr, fn, rx = PARSERS["RETROGL_TEXCOMPRESS"]
    words = set(re.findall(rx, _func_body((d / hdr).read_text(errors="replace"), fn)))
    assert "force" in words and "frce" not in words
    assert "RETROGL_NOBODY_PARSES_THIS" not in PARSERS


# ---- (b)/(c) every value the panel gates is declared by the build that implements it --

def _check_declared(macro, checkout, root, paths, prefix):
    """Every marker the panel gates on with `macro` is declared by the checkout - or,
    for a marker fork_source_support.PENDING_MARKERS names, by THAT branch."""
    gated = _panel_gates(macro)
    missing = gated - checkout
    unexcused = sorted(m for m in missing if m not in fss.PENDING_MARKERS)
    assert not unexcused, (f"gated in the panel, not declared by the clone's checkout "
                           f"(hidden on every box that runs that build): {unexcused}")
    unchecked = []
    for ref in sorted({fss.PENDING_MARKERS[m] for m in missing}):
        if not fss.has_ref(root, ref):
            unchecked.append(ref)
            continue
        want = {m for m in missing if fss.PENDING_MARKERS[m] == ref}
        lack = want - _at_ref(root, ref, paths, prefix)
        assert not lack, f"gated in the panel, not declared by {ref}, the branch named for it: {sorted(lack)}"
    if unchecked:
        pytest.skip(f"{unchecked} not in {root} - the markers the panel expects from them were "
                    f"NOT checked")
    return gated


def test_every_gated_icd_value_is_declared_by_the_icd():
    gated = _check_declared("CTL_CAP_ICD", _icd_checkout_markers(), _icd(),
                            [GL_DIR + "/fxcaps.h"], "RETROGL_")
    # the 2.3.0 values (13), 2.4.0's face mode and the two reuse values
    assert len(gated) >= 16, "the CTL_CAP_ICD pattern no longer matches ctl_logic.h"
    assert "RETROGL_CAP:RETROGL_TEXCOMPRESS=force" in gated


def test_every_gated_glide_value_is_declared_by_our_glide():
    gated = _check_declared("CTL_CAP_GLIDE", _glide_checkout_markers(), _glide(),
                            [H5], "RETRO3DFX_")
    # 2.4.0: OSD 2, its hotkeys 1 (three keys, one "=*" marker), corner 3, the AA
    # filter 2, its texture bias 7, the rook pattern 1
    assert len(gated) >= 16, "the CTL_CAP_GLIDE pattern no longer matches ctl_logic.h"
    assert "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*" in gated     # a key code: any value


def test_the_cross_check_fails_an_undeclared_marker():
    """The audit's mutation (a): Off written as "off" gates on a marker nothing
    declares - it must be missing from every declaration the check accepts."""
    declared = _icd_checkout_markers()
    assert "RETROGL_CAP:RETROGL_STENCIL2S=0" in declared
    assert "RETROGL_CAP:RETROGL_STENCIL2S=off" not in declared
    assert "RETROGL_CAP:RETROGL_TEXCOMPRESS=frce" not in declared


# ---- (d) a gated value is never the build's declared default --------------------------

def _defaults(markers):
    return {m.split(":", 1)[1].split("=", 1)[0]: m.split("=", 1)[1]
            for m in markers if ":" in m and m.split(":", 1)[0].endswith("_DEFAULT")}


def test_no_gated_value_is_the_declared_default():
    defaults = {}
    branches = sorted(set(fss.PENDING_MARKERS.values()))
    for root, paths, prefix, ours in ((_icd(), [GL_DIR + "/fxcaps.h"], "RETROGL_",
                                       _icd_judged_markers()),
                                      (GLIDE, [H5], "RETRO3DFX_",
                                       _glide_checkout_markers() if GLIDE else set())):
        if root is None:
            continue
        for ref in branches:
            if fss.has_ref(root, ref):
                defaults.update(_defaults(_at_ref(root, ref, paths, prefix)))
        defaults.update(_defaults(ours))        # the checkout's last: it wins
    assert defaults.get("RETROGL_TEXCOMPRESS") == "game"
    for m in _panel_gates("CTL_CAP_ICD") | _panel_gates("CTL_CAP_GLIDE"):
        var, val = m.split(":", 1)[1].split("=", 1)
        assert defaults.get(var) != val, (
            f"the panel gates {m}, which its build declares as the DEFAULT: that is the "
            f"panel's absent choice, never a value to write")


# ---- (e) the native test's pin ------------------------------------------------------------

def test_the_pin_is_the_forks_fxcaps_byte_for_byte():
    """The pin is the clone's fxcaps.h - or, while the fork branch it was copied from is
    pending (fork_source_support.PENDING_ICD_PIN_REF), that branch's, with the clone's
    checkout BEHIND the branch (an ancestor of it: the same line, not another one)."""
    root = _icd()
    pin = PIN.read_bytes()
    if pin == (root / GL_DIR / "fxcaps.h").read_bytes():
        return
    ref = fss.PENDING_ICD_PIN_REF
    assert ref, "tests/native/fxcaps_pin.h differs from the fork's fxcaps.h - copy it again"
    if not fss.has_ref(root, ref):
        pytest.skip(f"the pin is not this clone's fxcaps.h, and {ref}, the pending branch it "
                    f"was copied from, is not in {root} - the pin was NOT checked")
    assert fss.show(root, ref, GL_DIR + "/fxcaps.h") == pin.decode("latin-1"), \
        f"tests/native/fxcaps_pin.h is neither the clone's fxcaps.h nor {ref}'s - copy it again"
    assert fss.is_ancestor(root, "HEAD", ref), \
        f"the clone's checkout is not behind {ref}: the pin came from another line"


def test_the_pending_pin_branch_is_not_an_excuse_once_it_is_checked_out():
    """PENDING_ICD_PIN_REF names a branch the main tree's clone is BEHIND. Once a clone's
    checkout is at or past it (the 0.1.95 release moved the clone), the excuse is stale:
    a later pin from another branch would pass against the old one's fxcaps.h. Clear it
    in the release that moves the clone."""
    ref = fss.PENDING_ICD_PIN_REF
    if not ref:
        return
    root = _icd()
    if not fss.has_ref(root, ref):
        pytest.skip(f"{ref} is not in {root} - NOT checked")
    main = fss.MAIN_CR / "build" / "retro3dfx-gl"
    if root.resolve() != main.resolve():
        pytest.skip("this checkout reads its own retro3dfx-gl clone, not the main tree's - "
                    "whether the main tree's clone is past the pending pin branch was NOT checked")
    assert not fss.is_ancestor(root, ref, "HEAD"), (
        f"the main tree's clone is at or past {ref}: clear "
        f"fork_source_support.PENDING_ICD_PIN_REF")
