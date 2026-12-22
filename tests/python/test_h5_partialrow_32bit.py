"""h5 Glide PARTIALROW-32BIT, H9 (fork voidsstr/retro3dfx-glide, branch retro3dfx-094k-h9, commit
83a06f2 on 094i 2b5366c; clean-room lane; built and host-tested, NOT run on silicon).

grTexDownloadMipMapLevelPartialRowExt (glide3/src/gtexdl.c) aligns min_s down to an even texel
at 32 bpp, rounds a width above one up to even and picks the download routine's column as
width >> 1. A 32-bit row patch two texels wide after the alignment - two texels at an even s,
or ONE texel at an odd s (aligned down to s - 1) - went to column 1, _grTexDownload_Default_32_1
in every table (C, 3DNow!, MMX, SSE2), which sends ONE dword: the second texel never reached
texture memory. Our ICD sends every glTexSubImage2D patch narrower than its level this way, a
row a call (fxtexman.c fxTMReloadSubRect): Quake II's dynamic lightmaps at 32 bpp. Upstream
code, in every build we have shipped (voodoo-cleanroom README 16.1 H9).

The fix (h5partialrow.h h5PartialRow32WidthSel, one call in gtexdl.c) sends a 32-bit row of
two dwords through column 2 - the column the whole-level download gives a 2-wide 32-bit level:
_grTexDownload_Default_32_WideS in the C build, _grTexDownload_3DNow_MMX / _grTexDownload_MMX in
the asm build. This test runs the TRUE code, read from a clone's object store: the function's
"Do the download" block of the fix commit and of 094i side by side, the whole-level download's
block, the whole xtexdl_def.c (the C routines) and gpci.c's C table, over a simulated texture
memory that applies packet-5 writes the way the chip does (tests/native/harness/
h5_partialrow_32bit.c): the fixed block lands every texel of every 8/16/32-bit row patch, the
094i block misses exactly the H9 rows and differs nowhere else, a full row sends the whole-level
download's packets, and the asm tables (looked up by name in gpci.c) send every row the fixed
block selects whole. The model-level test is tests/native/test_h5_partialrow_32bit.c; its pinned
header h5partialrow_h9_pin.h is checked equal to the fix commit's here. Skips loudly without a
clone that has the commits, or without a host C compiler.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-glide",
              ROOT / "voodoo-cleanroom/build/cand-h9/build/retro3dfx-glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide"))
HARNESS = ROOT / "tests" / "native" / "harness" / "h5_partialrow_32bit.c"
PIN = ROOT / "tests" / "native" / "h5partialrow_h9_pin.h"
SRC = "glide3x/h5/glide3/src"
GTEXDL = f"{SRC}/gtexdl.c"
PRH = f"{SRC}/h5partialrow.h"
XTEXDL = f"{SRC}/xtexdl_def.c"
GPCI = f"{SRC}/gpci.c"
XASM = f"{SRC}/xtexdl.asm"
FIX = "83a06f24503bacbec7f947d5e684fcf7d21fa292"     # h5: PARTIALROW-32BIT (H9)
BASE = "2b5366c"                                     # retro3dfx-094i, the commit it is on
ROW_ENTRY = "GR_EXT_ENTRY(grTexDownloadMipMapLevelPartialRowExt"
LEVEL_ENTRY = "GR_ENTRY(grTexDownloadMipMapLevelPartial,"
CALL_H10 = "        widthSel = (FxU32) h5PartialRowWidthSel(formatSel, widthSel, (unsigned long) max_s);\n"
INSERTED = ("        /* [retro3dfx PARTIALROW-32BIT] H9: a 32-bit row of two dwords goes\n"
            "         * to column 2, not to _grTexDownload_Default_32_1, which sent its\n"
            "         * first dword only - h5partialrow.h. */\n"
            "        widthSel = (FxU32) h5PartialRow32WidthSel(formatSel, widthSel, (unsigned long) max_s);\n")
INCLUDES = ("#include <3dfx.h>\n", "#include <fxdll.h>\n", "#include <glide.h>\n", "#include \"fxglide.h\"\n")
GIT = shutil.which("git")


def _clones():
    for c in CANDIDATES:
        if (c / ".git").exists():
            yield c


def _show(commit, rel):
    if GIT is None:
        return None
    for c in _clones():
        r = subprocess.run([GIT, "-C", str(c), "show", f"{commit}:{rel}"], capture_output=True)
        if r.returncode == 0:
            return r.stdout.decode("latin-1")
    return None


def _need(commit, rel):
    text = _show(commit, rel)
    if text is None:
        pytest.skip(f"no retro3dfx-glide clone has {commit[:7]}:{rel} - the H9 fix was NOT checked")
    return text


def _function(src, entry):
    assert src.count(entry) == 1, f"{entry} is not in the source once"
    return src.split(entry, 1)[1].split("\nGR_", 1)[0]


def _braced(text, start):
    """the brace-matched {...} that opens at or after `start`"""
    i = text.index("{", start)
    depth, j = 0, i
    while True:
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
        if depth == 0:
            return text[i:j]


def _block(src, entry):
    fn = _function(src, entry)
    assert fn.count("/* Do the download */") == 1, "one download block in the function"
    return _braced(fn, fn.index("/* Do the download */"))


def _tables(gpci):
    """gpci.c _texDownloadProcs: {'C': 4x5 names, 'AMD3D': ..., 'MMX': ..., 'SSE2': ..., 'null': ...}"""
    head = "static GrTexDownloadProc _texDownloadProcs[][4][5] ="
    assert gpci.count(head) == 1
    init = _braced(gpci, gpci.index(head))
    out = {}
    for name, marker in (("C", "/* Default Procs */"), ("AMD3D", "#if GL_AMD3D"), ("MMX", "#if GL_MMX"),
                         ("SSE2", "#if GL_SSE2"), ("null", "/* NULL download procs */")):
        assert init.count(marker) == 1, marker
        body = _braced(init, init.index(marker))
        names = re.findall(r"\b_grTexDownload_\w+", re.sub(r"/\*.*?\*/", "", body, flags=re.S))
        assert len(names) == 20, (name, names)
        out[name] = [names[i * 5:i * 5 + 5] for i in range(4)]
        if name == "C":
            out["C_text"] = body
    return out


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the H9 fix was NOT checked")
    return cc


def build_and_run(out, fixed_gtexdl, old_gtexdl, prh, xtexdl, gpci, cc):
    """write the generated sources into `out`, build the harness, run it (also used by the
    mutation check, which hands it planted code)"""
    (out / "pr_new.inc").write_text("/* generated from the TRUE source - do not edit */\n%s\n"
                                    % _block(fixed_gtexdl, ROW_ENTRY), encoding="latin-1")
    (out / "pr_old.inc").write_text("/* generated from %s - do not edit */\n%s\n"
                                    % (BASE, _block(old_gtexdl, ROW_ENTRY)), encoding="latin-1")
    (out / "level.inc").write_text("/* generated - do not edit */\n%s\n" % _block(fixed_gtexdl, LEVEL_ENTRY),
                                   encoding="latin-1")
    body = xtexdl
    for inc in INCLUDES:
        assert body.count(inc) == 1, inc
        body = body.replace(inc, "")
    (out / "xtexdl_def.inc").write_text(body, encoding="latin-1")
    (out / "procs_c.inc").write_text(_tables(gpci)["C_text"] + "\n", encoding="latin-1")
    (out / "h5partialrow.h").write_text(prh, encoding="latin-1")
    exe = out / "pr32"
    r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wno-unused-label", "-Wno-unused-variable",
                        "-Wno-unused-but-set-variable", "-I", str(out),
                        f'-DPR_HEADER="{out / "h5partialrow.h"}"', str(HARNESS), "-o", str(exe)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=900), r.stderr


@pytest.fixture(scope="module")
def sources():
    return {"fixed": _need(FIX, GTEXDL), "old": _need(BASE, GTEXDL), "prh": _need(FIX, PRH),
            "old_prh": _need(BASE, PRH), "xtexdl": _need(FIX, XTEXDL), "gpci": _need(FIX, GPCI)}


@pytest.fixture(scope="module")
def harness_run(tmp_path_factory, sources):
    cc = _cc()
    out = tmp_path_factory.mktemp("pr32")
    run, err = build_and_run(out, sources["fixed"], sources["old"], sources["prh"], sources["xtexdl"],
                             sources["gpci"], cc)
    assert run is not None, f"the harness did not build:\n{err[-3000:]}"
    return run


# ---- the fix is what it says -----------------------------------------------------------------
def test_the_fix_is_one_call_and_one_header_function(sources):
    """gtexdl.c gains exactly the marked call after the H10 one; h5partialrow.h gains exactly
    h5PartialRow32WidthSel, its H10 function byte-identical; no other file changed"""
    fixed, old = sources["fixed"], sources["old"]
    assert fixed.count(INSERTED) == 1 and old.count(CALL_H10) == 1
    assert fixed.replace(INSERTED, "") == old
    assert fixed.index(CALL_H10) + len(CALL_H10) == fixed.index(INSERTED)
    prh, old_prh = sources["prh"], sources["old_prh"]
    end = "#endif /* H5PARTIALROW_H */\n"
    assert old_prh.endswith(end) and prh.endswith(end)
    assert prh.startswith(old_prh[:-len(end)])
    added = prh[len(old_prh) - len(end):-len(end)]
    assert "[retro3dfx PARTIALROW-32BIT] H9" in added
    assert re.search(r"h5PartialRow32WidthSel\(unsigned long formatSel, unsigned long widthSel,\s*"
                     r"unsigned long max_s\)\n\{\n  if \(formatSel == 3 && max_s == 2\)\n    return 2;\n"
                     r"  return widthSel;\n\}\n", added), added
    files = None
    for c in _clones():
        r = subprocess.run([GIT, "-C", str(c), "diff", "--name-only", BASE, FIX], capture_output=True, text=True)
        if r.returncode == 0:
            files = r.stdout.split()
            break
    assert files == [GTEXDL, PRH]


def test_the_pin_is_the_fix_commits_header(sources):
    """tests/native/test_h5_partialrow_32bit.c compiles this pin: it must be the real header"""
    assert PIN.read_text(encoding="latin-1") == sources["prh"]


def test_the_prologue_the_harness_replicates_is_the_sources(sources):
    """the harness replicates the lines before the block: `int max_t = t;` and `max_s++;`"""
    fn = _function(sources["fixed"], ROW_ENTRY)
    pos = fn.index("int max_t = t;")
    assert fn.index("// We increment this\n  max_s++;", pos) < fn.index("/* Do the download */")
    assert "max_s" not in fn[fn.index("max_s++;") + 8:fn.index("/* Do the download */")]


def test_the_harness_stands_in_for_exactly_the_includes(sources):
    """xtexdl_def.c's routines use only the names the harness defines: its four #include lines are
    the only lines taken out, and the macintosh-only variants are the #if'd-out ones"""
    x = sources["xtexdl"]
    for inc in INCLUDES:
        assert x.count(inc) == 1
    assert x.count("#if macintosh && !DEBUG && !PCI_BUMP_N_GRIND") == 2
    used = set(re.findall(r"\b(LINEAR_WRITE_\w+|SET_LINEAR\w*|GR_\w+|GDBG_\w+)\b", re.sub(r"/\*.*?\*/", "", x, flags=re.S)))
    assert used <= {"LINEAR_WRITE_BEGIN", "LINEAR_WRITE_SET", "LINEAR_WRITE_SET_8", "LINEAR_WRITE_SET_16",
                    "LINEAR_WRITE_END", "GR_ASSERT", "GDBG_INFO", "SET_LINEAR_8", "SET_LINEAR_16",
                    "GR_CHECK_FOR_ROOM"}, used


# ---- the true code over the texture-memory model -------------------------------------------------
def test_every_check_passes(harness_run):
    assert harness_run.returncode == 0, harness_run.stdout[-4000:] + harness_run.stderr
    assert harness_run.stdout.rstrip().splitlines()[-1] == "PASSED: 0 failure(s)", harness_run.stdout[-2000:]


@pytest.mark.parametrize("line", [
    "ok: fixed: every texel of every row patch lands, every byte written is the source's and in its row",
    "ok: old block: exactly the ",
    "ok: fixed: an H9 row is one packet of 2 dwords, byte masks 0, at base + row + 8*(s0/2)",
    "ok: fixed: a full row sends the whole-level download's packets for that row",
])
def test_each_check_ran(harness_run, line):
    assert any(line in ln for ln in harness_run.stdout.splitlines()), f"not run: {line}\n{harness_run.stdout[-3000:]}"


def test_the_old_block_is_shown_wrong(harness_run):
    """the check bites: 094i's block leaves the H9 texel stale - the witness exactly, and every H9
    row of the sweep - and nothing else"""
    out = harness_run.stdout
    assert ("witness 32 bpp: a 1-texel patch at s=5, t=3 of a 128-wide level: fixed 1 packet(s) of 2 dword(s) "
            "at +0x610, texel 5 sent; old 1 packet(s) of 1 dword(s) at +0x610, texel 5 STALE") in out, out
    m = re.search(r"report: old \(094i\): (\d+) rows miss a texel: (\d+) H9 rows \(of (\d+)\), (\d+) tiny rows, "
                  r"(\d+) other; (\d+) H9 rows not missed", out)
    assert m, out
    miss, h9, h9_rows, tiny, other, not_missed = map(int, m.groups())
    assert h9 == h9_rows > 5000 and other == 0 and not_missed == 0
    assert miss == h9 + tiny


def test_the_tiny_rows_are_untouched_by_the_fix(harness_run):
    """REPORTED, not fixed: a level whose row is 2 bytes (8 bpp 2 wide, 16 bpp 1 wide) at an odd
    row gets a packet address 2 mod 4 - the same rows fail in 094i and in the fix"""
    m = re.search(r"report: tiny rows .*: fixed fails (\d+)/(\d+)/(\d+), old fails (\d+)/(\d+)/(\d+)",
                  harness_run.stdout)
    assert m, harness_run.stdout
    fixed, old = m.groups()[:3], m.groups()[3:]
    assert fixed == old and int(fixed[2]) == 0
    assert int(fixed[0]) > 0 and int(fixed[1]) > 0


def test_the_asm_tables_send_every_selected_row_whole(harness_run, sources):
    """the asm build (glide3x_h5_x86.dll) runs the same block with gpci.c's 3DNow! or MMX table: for
    every column the fixed block selected, that table names either the C table's routine (the
    harness ran it) or the asm routine, which needs an even dword count - and got one. The H9
    column (32 bpp, 2) is the asm routine there; 094i's (32 bpp, 1) was _grTexDownload_Default_32_1
    in every table, so the asm build missed the texel too."""
    tabs = _tables(sources["gpci"])
    sel = [tuple(map(int, m)) for m in re.findall(r"^sel f=(\d) w=(\d) even=(\d+) odd=(\d+)$",
                                                   harness_run.stdout, flags=re.M)]
    assert sel, harness_run.stdout
    asm = {"AMD3D": "_grTexDownload_3DNow_MMX", "MMX": "_grTexDownload_MMX"}
    for f, w, even, odd in sel:
        for t, routine in asm.items():
            name = tabs[t][f][w]
            if name == routine:
                assert odd == 0, f"{t}[{f}][{w}] = {name} got an odd max_s {odd} time(s)"
            else:
                assert name == tabs["C"][f][w], f"{t}[{f}][{w}] = {name}, C table {tabs['C'][f][w]}"
    h9 = [s for s in sel if s[:2] == (3, 2)]
    assert h9 and h9[0][2] > 0 and h9[0][3] == 0
    assert tabs["AMD3D"][3][2] == "_grTexDownload_3DNow_MMX" and tabs["MMX"][3][2] == "_grTexDownload_MMX"
    assert tabs["C"][3][2] == "_grTexDownload_Default_32_WideS"
    for t in ("C", "AMD3D", "MMX", "SSE2"):
        assert tabs[t][3][1] == "_grTexDownload_Default_32_1"
    assert tabs["null"][3][2] == "_grTexDownload_null"


def test_the_asm_routine_sends_its_dword_count_in_one_packet(sources):
    """xtexdl.asm _grTexDownload_3DNow_MMX / _MMX: one packet-5 header a row with nWords = maxS, then
    8 bytes a step until exactly zero are left - so an even max_s (the H9 row's is 2) is sent whole"""
    asm = _need(FIX, XASM)
    proc = asm.split("proc _grTexDownload_MMX, 24", 1)[1].split("endp", 1)[0]
    norm = re.sub(r"[ \t]+", " ", re.sub(r";[^\n]*", "", proc))
    for ins in ("mov edx, curS", "shl edx, 3", "or edx, 00000005h", "movq [fifo], mm1", "add fifo, 8",
                "movq mm0, [dataPtr]", "sub curS, 8", "jnz .loopS", "shl curS, 2"):
        assert ins in norm, ins


def test_the_whole_level_16bpp_2wide_report_ran(harness_run):
    """REPORTED, not fixed: _grTexDownload_Default_16_2 starts a whole-level download at
    tmuBaseAddr + (t << 1) for a level whose row stride is 4 bytes"""
    m = re.search(r"report: whole-level download, 16 bpp 2-wide level, one row t = 1\.\.4: (\d) of 4 start at "
                  r"the wrong address", harness_run.stdout)
    assert m and m.group(1) == "4", harness_run.stdout
