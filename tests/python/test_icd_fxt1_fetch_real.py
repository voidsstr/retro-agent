"""voodoo-cleanroom ICD 0.1.106-quality, the FXT1 fetch row (fork retro3dfx-gl, branch
retro3dfx-0106-quality, commit 4ee3ce5 on retro3dfx-0104 372aa8a): every FXT1 texel fetch hands
fxt1_decode_1 the width rounded up to a whole 8x4 block - run through the REAL code.

Mesa stores a compressed level at ceil(width / 8) blocks per block row
(_mesa_compressed_row_stride) and fxt1_decode_1 finds texel (i, j)'s block as
(j / 4) * (width / 8) + i / 8, so with the level's true width a level narrower than 8 and taller
than 4 decodes row 4 and below from the first block row. 0.1.92 fixed that for the force path's
turn-back (fxtexcomp.h fxtc_fxt1_row_width in fxtc_unforce_level; the decoder half is pinned by
tests/python/test_icd_fxt1_codec_host.py); up to 0.1.105 the six texel FETCHES still passed the
true width: Mesa's four (main/texcompress_fxt1.c fetch_texel_2d_{rgba,f_rgba,rgb,f_rgb}_fxt1 -
what glGetTexImage of a compressed level and swrast read through) and the glide driver's two
(fxddtex.c fetch_rgb_fxt1 / fetch_rgba_fxt1, its FetchTexelc). They are software-fallback and
readback paths: nothing the card draws changes.

This test builds Mesa's FXT1 codec from the fork (as test_icd_fxt1_codec_host.py does) plus the six
fetches extracted VERBATIM, and runs tests/native/harness/icd_fxt1_fetch_real.c over every
power-of-two level 1..64 a side, one flat colour per 8x4 block:
  new  0.1.106-quality (4ee3ce5): every fetch right on every level;
  old  0.1.104 (372aa8a): every fetch wrong on exactly the levels narrower than 8 and taller
       than 4, and right on all others - the check sees the defect and nothing else.
Skips loudly without a fork clone holding both commits, or without a host C compiler.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
import test_icd_fxt1_codec_host as codec_host  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_fxt1_fetch_real.c"
NEW = "4ee3ce5068a7061717eb1b2d45d4fe9742013a21"     # the FXT1 fetch row
OLD = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"     # retro3dfx-0104, ICD 0.1.104
PATHS = ("src/mesa/main/texcompress_fxt1.c", "src/mesa/main/texstore.c",
         "src/mesa/drivers/glide/fxtexcomp.h", "src/mesa/drivers/glide/fxddtex.c")
MESA_FETCH = ("fetch_texel_2d_rgba_fxt1", "fetch_texel_2d_f_rgba_fxt1", "fetch_texel_2d_rgb_fxt1",
              "fetch_texel_2d_f_rgb_fxt1")
FX_FETCH = ("fetch_rgb_fxt1", "fetch_rgba_fxt1")
NAMES = ("mesa_rgba", "mesa_f_rgba", "mesa_rgb", "mesa_f_rgb", "fx_rgb", "fx_rgba")


def _clone():
    if shutil.which("git") is None:
        pytest.skip("no git - the FXT1 fetch test did NOT run")
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and fss.has_ref(c, NEW) and fss.has_ref(c, OLD):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {NEW[:8]} (ICD 0.1.106-quality FXT1 fetch row) and "
                f"{OLD[:8]} - the real-code FXT1 fetch test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the FXT1 fetch test did NOT run")
    return cc


def _func(src, name):
    """the whole definition of `name` (return type on the line before, or on the same line)"""
    pats = (r"(?m)^(?:static\s+)?[A-Za-z_][\w \t\*]*\n%s\s*\(" % re.escape(name),
            r"(?m)^(?:static\s+)?(?:[A-Za-z_]\w*[ \t]+\**)+%s\s*\(" % re.escape(name))
    for pat in pats:
        for m in re.finditer(pat, src):
            i, depth = m.end(), 1
            while depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            if not src[i:].lstrip().startswith("{"):
                continue
            j = src.index("{", i) + 1
            depth = 1
            while depth:
                depth += {"{": 1, "}": -1}.get(src[j], 0)
                j += 1
            return src[m.start():j]
    raise AssertionError(f"{name}: no definition found")


def _run(tmp, tag, ref):
    cc = _cc()
    root = fss.export_tree(_clone(), ref, tmp / f"src_{tag}", PATHS)
    d = tmp / tag
    d.mkdir()
    fxt1 = (root / PATHS[0]).read_text(encoding="latin-1")
    ddtex = (root / PATHS[3]).read_text(encoding="latin-1")
    parts = []
    if "fxt1_fetch_width(" in fxt1:
        parts.append(_func(fxt1, "fxt1_fetch_width"))
    parts += [_func(fxt1, n) for n in MESA_FETCH] + [_func(ddtex, n) for n in FX_FETCH]
    (d / "fxt1_fetch_extract.inc").write_text("\n\n".join(parts) + "\n")
    (d / "codec.c").write_text(codec_host._host_codec(root))
    exe = d / "h"
    r = subprocess.run([cc, "-O1", "-w", "-I", str(d), "-I", str(root / "src/mesa/drivers/glide"),
                        str(d / "codec.c"), str(HARNESS), "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{tag}: the harness did not build:\n{r.stderr[-3000:]}"
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.rstrip().endswith("done"), out.stdout[-2000:] + out.stderr
    rows = re.findall(r"^fetch (\w+) (\d+) (\d+) bad (\d)$", out.stdout, re.M)
    assert len(rows) == 6 * 49, len(rows)
    return [(n, int(w), int(h), b == "1") for n, w, h, b in rows]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("fxt1fetch")
    return {"new": _run(tmp, "new", NEW), "old": _run(tmp, "old", OLD)}


def test_the_six_fetches_are_the_ones_the_fix_changed():
    c = _clone()
    for path, names in ((PATHS[0], MESA_FETCH), (PATHS[3], FX_FETCH)):
        new, old = fss.show(c, NEW, path), fss.show(c, OLD, path)
        for n in names:
            fn_new = fss.strip_comments(_func(new, n))
            fn_old = fss.strip_comments(_func(old, n))
            assert "fxt1_decode_1(" in fn_new and "fxt1_decode_1(" in fn_old, n
            # 0.1.104: the level's true width; 0.1.106: rounded up to a whole block
            assert re.search(r"fxt1_decode_1\(texImage->Data,\s*(texImage->Width|mml->width),", fn_old), n
            assert re.search(r"fxt1_decode_1\(texImage->Data,\s*(fxt1_fetch_width\(texImage->Width\)|"
                             r"\(GLint\) fxtc_fxt1_row_width\(\(unsigned int\) mml->width\)),", fn_new), n
    assert "return (width + 7) & ~7;" in fss.strip_comments(_func(fss.show(c, NEW, PATHS[0]),
                                                                 "fxt1_fetch_width"))
    # fxt1_decode_1 itself is unchanged (test_icd_fxt1_codec_host.py pins its arithmetic)
    assert _func(fss.show(c, NEW, PATHS[0]), "fxt1_decode_1") == _func(fss.show(c, OLD, PATHS[0]),
                                                                       "fxt1_decode_1")


def test_new_every_fetch_decodes_every_level(runs):
    bad = [(n, w, h) for n, w, h, b in runs["new"] if b]
    assert bad == [], bad
    assert {n for n, _, _, _ in runs["new"]} == set(NAMES)


def test_old_every_fetch_is_wrong_exactly_on_narrow_tall_levels(runs):
    for n, w, h, b in runs["old"]:
        assert b == (w < 8 and h > 4), (n, w, h, b)
    assert sum(b for *_, b in runs["old"]) == 6 * 3 * 4     # w 1,2,4 x h 8..64, six fetches
