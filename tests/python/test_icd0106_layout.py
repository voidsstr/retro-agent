"""voodoo-cleanroom ICD 0.1.106 (fork retro3dfx-gl, branch retro3dfx-0106): no field of 0.1.105's context
moves.

0.1.106-quality (fork 455aae9, I4) declared lodBiasSet[2] and lodBiasWritten after
haveGlobalPaletteTexture in struct tfxMesaContext (fxdrv.h). The two bytes of padding there could not
hold three, so 40 later fields moved 4 bytes, five of them onto the next 64-byte line. That was one
candidate for its Quake II cost. 0.1.106 (fork 88d45a2) declares them in the three bytes after fsaa.

The layout is measured, not read off the source: vcr-kmd/evidence/perf_1223/icd0106/checks/ctxlayout.py
compiles an offsetof/sizeof probe with the ICD build's own compiler, flags, defines and include paths
(i686-w64-mingw32-gcc, build-mesafx-retail.sh's rendererString[96]). It reads the numbers back from the
probe's assembly and checks the member list against the probe's DWARF.

Checks: 88d45a2 against 0.1.105 (b42ed8d): every member at the same offset and size, the same sizeof,
and the two new fields inside 0.1.105's padding. The positive control: 455aae9 and the merge 61e0fb9
(which carries 0.1.106-quality's placement) do move members, so the tool sees a move. The mutation:
88d45a2 with the fields put back after haveGlobalPaletteTexture is caught.

Skips loudly without i686-w64-mingw32-gcc or a retro3dfx-gl clone holding the commits.
"""
import importlib.util
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
TOOL = CR / "vcr-kmd" / "evidence" / "perf_1223" / "icd0106" / "checks" / "ctxlayout.py"
BASE = "b42ed8da30da757a88d430e12394751b4f8ef2da"    # retro3dfx-0105, ICD 0.1.105 (DLL a73eb2b5)
QUAL = "455aae9b8db9f2c32cb265d460ce8a0df6c9c84e"    # retro3dfx-0106-quality (I4 after its review)
MERGE = "61e0fb9826dcb4d25c180ff5b690e4a1278efe38"   # retro3dfx-0106: the merge commit
CAND = "88d45a2226304b65c39b60d6ea65a8cdf878f81a"    # retro3dfx-0106: the exit + the layout fix
NEW = ("lodBiasSet", "lodBiasWritten")


def _tool():
    spec = importlib.util.spec_from_file_location("ctxlayout", TOOL)
    m = importlib.util.module_from_spec(spec)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in the evidence folder
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = keep
    return m


def _clone():
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (BASE, QUAL, MERGE, CAND)):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {BASE[:8]}, {QUAL[:8]}, {MERGE[:8]} and {CAND[:8]} - the "
                f"ICD 0.1.106 layout test did NOT run")


@pytest.fixture(scope="module")
def lay(tmp_path_factory):
    if shutil.which("git") is None:
        pytest.skip("no git - the ICD 0.1.106 layout test did NOT run")
    t = _tool()
    if shutil.which(t.CROSS + "gcc") is None:
        pytest.skip(f"no {t.CROSS}gcc - the ICD 0.1.106 layout test did NOT run")
    c = _clone()
    work = tmp_path_factory.mktemp("ctxlayout")
    out = {"tool": t, "clone": c, "work": work}
    for tag, ref in (("base", BASE), ("qual", QUAL), ("merge", MERGE), ("cand", CAND)):
        out[tag] = t.measure_ref(c, ref, work)
    return out


def test_no_field_of_0_1_105_moves_in_0_1_106(lay):
    t, base, cand = lay["tool"], lay["base"], lay["cand"]
    rows, added = t.compare(base, cand)
    assert t.moved(rows) == [], t.table(base, cand, "0.1.105", "0.1.106", only_moved=True)
    assert (cand["sizeof"], cand["align"]) == (base["sizeof"], base["align"]) == (2828, 4)
    assert sorted(n for n, _, _, _ in added) == sorted(NEW)


def test_the_new_fields_sit_in_0_1_105s_padding_after_fsaa(lay):
    t, base, cand = lay["tool"], lay["base"], lay["cand"]
    at = {n: (o, s) for n, o, s in cand["members"]}
    fsaa_end = at["fsaa"][0] + at["fsaa"][1]
    assert at["lodBiasSet"] == (fsaa_end, 2) and at["lodBiasWritten"] == (fsaa_end + 2, 1)
    holes = [(o, o + n) for o, n, _ in t.holes(base)]
    for name in NEW:
        o, s = at[name]
        assert any(a <= o and o + s <= b for a, b in holes), (name, o, s, holes)
    # on fsaa's and type's line (40), the one the single-TMU setup already reads type from
    assert {at[n][0] // t.LINE for n in NEW + ("fsaa", "type")} == {40}


def test_0_1_106_quality_and_the_merge_move_fields(lay):
    """the positive control: the tool sees 0.1.106-quality's move (40 fields, +4 bytes)"""
    t, base = lay["tool"], lay["base"]
    for tag in ("qual", "merge"):
        rows, _ = t.compare(base, lay[tag])
        mv = t.moved(rows)
        assert len(mv) == 40 and {r[5] for r in mv} == {4}, (tag, len(mv))
        assert mv[0][0] == "d3state" and mv[-1][0] == "rendererString", tag
        assert lay[tag]["sizeof"] == 2832
        assert sorted(r[0] for r in mv if r[6] != r[7]) == sorted(
            ["cfRasterOK", "cfFaceSetup", "lsCandidate", "d3palInHw", "clipMinX"]), tag


def test_the_fields_put_back_mid_struct_are_caught(lay):
    """the mutation: 88d45a2's fxdrv.h with the two fields back after haveGlobalPaletteTexture"""
    t, c, work = lay["tool"], lay["clone"], lay["work"]
    dest = t.export(c, CAND, work / "mutant")
    p = dest / t.FXDRV
    text = p.read_text(encoding="latin-1")
    decl = re.compile(r"(?m)^   GLboolean (lodBiasSet\[2\]|lodBiasWritten);\n")
    assert len(decl.findall(text)) == 2
    text = decl.sub("", text)
    anchor = "   GLboolean haveGlobalPaletteTexture;\n"
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + "   GLboolean lodBiasSet[2];\n   GLboolean lodBiasWritten;\n")
    p.write_text(text, encoding="latin-1")
    mut = t.measure(dest)
    rows, _ = t.compare(lay["base"], mut)
    assert len(t.moved(rows)) == 40
