"""The h5 Glide INTEGRATION build, fork voidsstr/retro3dfx-glide branch
retro3dfx-094g (2026-12-16, clean-room lane; NOT yet run on silicon):
104fa84 (the code of .124's system32 glide3x.dll, md5 0fa2da0a) + TLS64-GUARD
(1ac2d04 cherry-picked) + the three Glide tracks merged - retro3dfx-osd 60f2a0e
(FX_GLIDE_OSD), retro3dfx-quincunx 1addbe8 (the AA resolve filters),
retro3dfx-asm-104fa84 b11235b (PARTIALROW-4BIT, CPU-PATH, LFB-DSTALIGN) - + the
integration's own commits: ONE RETRO3DFX_CAPS table (gcaps.h) for the whole
build. Design note
and the .124 test plan: voodoo-cleanroom/docs/research/doom3-v5/impl-glide094.md.
Built artifacts: voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/.

Each track's own tests (test_h5_glide_osd.py, test_h5_glide_aafilter.py,
test_h5_glide_asm_build.py and the native ones) run against the integration as
well - h5_glide_integration.py tells them when the clone is the integration.
This file checks what no single track can:

  (a) the branch IS the four tracks: each tip is an ancestor of the built
      commit, and the TLS64-GUARD cherry-pick is 1ac2d04's change exactly;
  (b) OFF IS THE OLD CODE, tree-wide: in every file the integration shares
      with 104fa84, deleting the OSD's and the AA filters' marked lines gives
      the asm track's tip b11235b back byte for byte (its changes are not
      marked line by line); nothing outside the tracks' files changed;
  (c) ONE capability table: gcaps.h's r3dfx_caps_blob, defined in exactly one
      translation unit (gosd.c, under GCAPS_DEFINE), no other marker literal in
      the tree - the plain merge carried two (hwcaaf.c's hwcAafCaps too);
  (d) the AA log prints that table without cutting a marker: hwcaaf.c's
      aafLogCapsOnce, extracted from the TRUE source and run natively, emits
      every marker exactly once, on lines that fit aafEmit's buffer; the
      branch's version (1addbe8, one 1024-byte line) dropped the table's tail;
  (e) the BUILT DLLs (out/ and the evidence copies): one format line, every
      marker a whole C string the 3dfx Control Panel's scanner collects, the
      export table of 104fa84's build (names and ordinals), the imports of the
      tracks' own builds, nothing past SSE1 but the asm build's CPUID-guarded
      probe, and each track's code present (the asm-only parts only in the asm
      build) - LFB-DSTALIGN's bit-2 tests in the asm build's __grLfbWriteRegion,
      where the b9f3343 build (before the merge of b11235b) tested bit 0;
  (f) the evidence folder's MD5SUMS, BUILT_FROM and README agree with the files.

Source checks read the fork clone under voodoo-cleanroom/build/ (this
worktree's, else the main tree's) and SKIP loudly when no clone carries the
integration; DLL checks SKIP loudly when no build is present.
"""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h5_glide_integration as INTEG  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
EVID = CR / "vcr-kmd/evidence/perf_1216/glide094"
ASM_EVID = CR / "vcr-kmd/evidence/perf_1216/asmglide"
NOTE = CR / "docs/research/doom3-v5/impl-glide094.md"
SRC, HWC, H5 = INTEG.SRC, INTEG.HWC, INTEG.H5
GIT = shutil.which("git")
CC = shutil.which("gcc") or shutil.which("cc")

# each track's final tip (the asm track's moved 7af6bd5 -> b11235b LFB-DSTALIGN in its second
# review, merged as dd7bd26; the 094g final review moved all three: osd 60f2a0e -> db99bd6
# OSD-FRAMEGATE, quincunx 1addbe8 -> af8d5ce AAF-KILLREAD, asm b11235b -> 57fed0a
# PARTIALROW-TEXBYTES, merged as 334f795, cc72588 and a845115)
TIPS = {"retro3dfx-osd": "db99bd6", "retro3dfx-quincunx": "af8d5ce", "retro3dfx-asm-104fa84": "57fed0a"}
# the tips the integration merged first (the final review's fixes sit on top of them)
FIRST_TIPS = {"retro3dfx-osd": "60f2a0e", "retro3dfx-quincunx": "1addbe8", "retro3dfx-asm-104fa84": "b11235b"}
TLS_PICK = "1ac2d04"

sys.path.insert(0, str(CR / "tools"))
try:
    import glide_dll_check as GC  # noqa: E402
except Exception:                  # pefile absent: the DLL checks skip below
    GC = None


def _clone():
    for p in (CR, MAIN_CR):
        c = p / "build/retro3dfx-glide"
        if (c / ".git").exists() and INTEG.is_integration(c):
            return c
    return None


CLONE = _clone()


def need_clone():
    if CLONE is None or GIT is None:
        pytest.skip("no retro3dfx-glide clone whose working tree is the 094g integration (gosd.h + "
                    "h5aafilter.h + h5partialrow.h) - the integration's source was NOT checked")


def git(*args, check=True):
    r = subprocess.run([GIT, "-C", str(CLONE), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        pytest.skip(f"git {' '.join(args)} failed in {CLONE}: {r.stderr.strip()} - NOT checked")
    return r


def now(rel):
    return (CLONE / rel).read_text(encoding="latin-1")


def code_only(text):
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


# ---- (a) the branch is the four tracks ---------------------------------------------------
def test_every_track_tip_is_merged():
    need_clone()
    for branch, tip in list(TIPS.items()) + list(FIRST_TIPS.items()) + [("base", INTEG.BASE)]:
        r = git("merge-base", "--is-ancestor", tip, "HEAD", check=False)
        assert r.returncode == 0, f"{branch} {tip} is not in the integration's history"


def _patch_id(*diff_args):
    diff = git("diff", *diff_args).stdout
    r = subprocess.run([GIT, "-C", str(CLONE), "patch-id", "--stable"], input=diff, capture_output=True,
                       text=True)
    return r.stdout.split()[0] if r.stdout.strip() else None


def test_the_tls64_guard_is_1ac2d04s_change_exactly():
    need_clone()
    # the integration's first commit on 104fa84 is the cherry-pick: the same change as 1ac2d04
    first = git("rev-list", "--first-parent", "--reverse", f"{INTEG.BASE}..HEAD").stdout.split()
    assert first, "no commit on 104fa84?"
    pick = first[0]
    assert git("rev-parse", f"{pick}^").stdout.strip().startswith(INTEG.BASE)
    want = _patch_id(f"{TLS_PICK}^", TLS_PICK)
    assert want and _patch_id(INTEG.BASE, pick) == want, "the cherry-pick is not 1ac2d04's change"
    # and the asm track's own pick of it (383140a) is the same change, so the merge holds it once
    assert _patch_id("383140a^", "383140a") == want
    for rel in (f"{SRC}/gthread.c", f"{SRC}/diglide.c"):
        added = [l[1:] for l in git("diff", f"{TLS_PICK}^", TLS_PICK, "--", rel).stdout.splitlines()
                 if l.startswith("+") and not l.startswith("+++")]
        text = now(rel)
        assert added and all(l in text for l in added), rel
    assert now(f"{SRC}/gthread.c").count("[retro3dfx TLS64-GUARD]") == 1


# ---- (b) off is the old code, tree-wide --------------------------------------------------
def _changed_vs(ref):
    names = set(git("diff", "--name-only", ref, "--", "glide3x", "swlibs").stdout.split())
    names |= set(git("ls-files", "--others", "--exclude-standard", "--", "glide3x/h5").stdout.split())
    # build products the Makefile writes and `make clean` deletes are not the source
    return {n for n in names if not re.search(r"\.(o|res|def|dll|a|exe)$", n) and "/lib/" not in n}


def test_nothing_outside_the_tracks_files_changed():
    need_clone()
    changed = _changed_vs(INTEG.BASE)
    allowed = INTEG.all_track_files()
    assert changed <= allowed, sorted(changed - allowed)


def test_off_is_the_asm_tip_in_every_shared_file():
    need_clone()
    checked = 0
    for rel in sorted(_changed_vs(INTEG.UNMARKED_TIP)):
        old = INTEG.show(CLONE, INTEG.UNMARKED_TIP, rel)
        if old is None or rel.endswith("Makefile.mingw"):
            continue                      # a new file, or the objects list (below)
        assert INTEG.strip_track_lines(now(rel)) == old, \
            f"{rel}: outside the OSD's and the AA filters' marked lines it is not {INTEG.UNMARKED_TIP}'s"
        checked += 1
    assert checked >= 8, checked          # fxglide.h gdraw.c gglide.c gpci.c gsst.c gtex.c distate.c minihwc.c


def test_the_makefile_gains_exactly_the_tracks_objects():
    need_clone()
    rel = f"{SRC}/Makefile.mingw"
    old = INTEG.show(CLONE, INTEG.UNMARKED_TIP, rel).split("\n")
    new = now(rel).split("\n")
    added = [l for l in new if l not in old]
    assert added == INTEG.all_track_objects(), added
    assert [l for l in new if l not in added] == old


# ---- (c) one capability table --------------------------------------------------------------
def test_one_table_defined_in_one_translation_unit():
    need_clone()
    defines, literals = [], []
    for path in sorted((CLONE / H5).rglob("*")):
        if path.suffix.lower() not in (".c", ".h"):
            continue
        code = code_only(path.read_text(encoding="latin-1"))
        if re.search(r"^\s*#\s*define\s+GCAPS_DEFINE\b", code, re.M):
            defines.append(path.name)
        if re.search(r'"\\0RETRO3DFX_|"RETRO3DFX_(CAPS|CAP:|DEFAULT:)', code):
            literals.append(path.name)
    assert defines == ["gosd.c"], defines
    assert literals == ["gcaps.h"], literals
    gosd = code_only(now(f"{SRC}/gosd.c"))
    assert re.search(r'#define GCAPS_DEFINE\s*\n#include "gcaps.h"', gosd)
    caps = now(f"{SRC}/gcaps.h")
    assert re.search(r"#ifndef GCAPS_DEFINE\s*\nextern const char r3dfx_caps_blob\[\];\s*\n#else\s*\n"
                     r"const char r3dfx_caps_blob\[\]", caps), "extern unless GCAPS_DEFINE, else the definition"
    assert caps.count("\"\\0RETRO3DFX_CAPS 1\"") == 1
    hwc = now(f"{HWC}/hwcaaf.c")
    assert '#include "gcaps.h"' in hwc and "hwcAafCaps" not in code_only(hwc)


def _table_markers():
    caps = now(f"{SRC}/gcaps.h")
    start = re.search(r"^const char r3dfx_caps_blob\[\]", caps, re.M).start()
    return re.findall(r'"\\0(RETRO3DFX_[^"]*)"', code_only(caps[start:caps.index(";", start)]))


def test_the_table_is_both_branches_markers_under_one_format_line():
    need_clone()
    markers = _table_markers()
    osd = re.findall(r'"\\0(RETRO3DFX_[^"]*)"', INTEG.show(CLONE, TIPS["retro3dfx-osd"], f"{SRC}/gcaps.h"))
    aaf_src = INTEG.show(CLONE, TIPS["retro3dfx-quincunx"], f"{HWC}/hwcaaf.c")
    aaf_blob = aaf_src[aaf_src.index("static const char hwcAafCaps[]"):]
    aaf = re.findall(r'"\\0(RETRO3DFX_[^"]*)"', aaf_blob[:aaf_blob.index(";")])
    assert osd[0] == aaf[0] == markers[0] == "RETRO3DFX_CAPS 1"
    assert markers == osd + aaf[1:], "the one table = the overlay's, then the AA filters', verbatim"
    assert len(markers) == 29


# ---- (d) the AA log prints the table without cutting a marker ------------------------------
HARNESS = r'''
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#define GCAPS_DEFINE
#include "%(gcaps)s"
%(alias)s
static int aafCapsLogged;
static char lines[32][4096];
static int nlines;
static void hwcAafLog(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    if (nlines < 32)
        vsnprintf(lines[nlines++], sizeof lines[0], fmt, ap);
    va_end(ap);
}
%(func)s
int main(void)
{
    int i;
    aafLogCapsOnce();
    aafLogCapsOnce();                  /* once per process */
    for (i = 0; i < nlines; i++)
        printf("%%s\n", lines[i]);
    return 0;
}
'''

# aafEmit (hwcaaf.c): line[1024] = "<yyyy-mm-dd hh:mm:ss.mmm> pid=<n> " + the text, cut at
# sizeof line - 3 (room for CR LF NUL). The prefix is at most 39 characters (a 10-digit pid).
AAF_LINE_ROOM = 1024 - 3 - 39


def _logger(src, alias=""):
    start = src.index("static void\naafLogCapsOnce(void)\n{")
    func = src[start:src.index("\n}\n", start) + 3]
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "log.c"
        c.write_text(HARNESS % {"gcaps": CLONE / SRC / "gcaps.h", "alias": alias, "func": func})
        exe = Path(d) / "log"
        r = subprocess.run([CC, "-std=c11", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines()


def test_the_aa_log_prints_every_marker_once_and_cuts_none():
    need_clone()
    if not CC:
        pytest.skip("no host C compiler - the AA log's caps lines were NOT checked")
    lines = _logger(now(f"{HWC}/hwcaaf.c"))
    assert len(lines) >= 2, lines                     # the table no longer fits one line
    assert lines[0].startswith("caps: ") and all(l.startswith("caps (more): ") for l in lines[1:]), lines
    printed = [m for l in lines for m in l.split(": ", 1)[1].split(" ")]
    # "RETRO3DFX_CAPS 1" holds a blank: put it back together
    joined = " ".join(printed).replace("RETRO3DFX_CAPS 1", "RETRO3DFX_CAPS_1").split(" ")
    want = [m.replace("RETRO3DFX_CAPS 1", "RETRO3DFX_CAPS_1") for m in _table_markers()]
    assert joined == want, (joined, want)
    assert all(len(l) <= AAF_LINE_ROOM for l in lines), [len(l) for l in lines]


def test_the_branchs_logger_dropped_the_tables_tail():
    """1addbe8's aafLogCapsOnce over the one table (its own blob renamed to it): one
    line, a 1024-byte buffer, `break` when full - the markers past it never printed.
    This is the check above biting on the code the integration replaced."""
    need_clone()
    if not CC:
        pytest.skip("no host C compiler - NOT checked")
    old = INTEG.show(CLONE, FIRST_TIPS["retro3dfx-quincunx"], f"{HWC}/hwcaaf.c")
    lines = _logger(old, alias="#define hwcAafCaps r3dfx_caps_blob")
    assert len(lines) == 1 and lines[0].startswith("caps: ")
    printed = lines[0][len("caps: "):].replace("RETRO3DFX_CAPS 1", "RETRO3DFX_CAPS_1").split(" ")
    want = [m.replace("RETRO3DFX_CAPS 1", "RETRO3DFX_CAPS_1") for m in _table_markers()]
    assert printed == want[:len(printed)] and len(printed) < len(want), (len(printed), len(want))


# ---- (e) the built DLLs ----------------------------------------------------------------------
SCAN_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ctl_logic.h"
int main(int argc, char **argv)
{
    static char list[CTL_CAPS_MAX];
    FILE *f = fopen(argv[1], "rb");
    long n;
    char *img, *ren;
    const char *p;
    size_t i = 0, o = 0;
    int got;
    if (!f) return 2;
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
    img = malloc((size_t) n); ren = malloc((size_t) n);
    if (!img || !ren || fread(img, 1, (size_t) n, f) != (size_t) n) return 3;
    fclose(f);
    while (i < (size_t) n) {
        if ((size_t) n - i >= 10 && memcmp(img + i, "RETRO3DFX_", 10) == 0) {
            memcpy(ren + o, "RETROGL_", 8); o += 8; i += 10;
        } else {
            ren[o++] = img[i++];
        }
    }
    got = ctl_caps_collect(ren, (unsigned long) o, list, sizeof list);
    printf("collected %d\n", got);
    for (p = list; *p; p += strlen(p) + 1)
        printf("%s\n", p);
    return 0;
}
'''


def _is_094g(img):
    return b"RETRO3DFX_CAP:FX_GLIDE_OSD=fps" in img and b"RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp" in img


def built_dlls():
    """every 094g build here: (path, 'asm'|'c')"""
    cands = sorted(set((CR / "out").glob("glide3x_h5*.dll")) | set(EVID.glob("glide3x_h5_094g_*.dll")))
    out = []
    for p in cands:
        img = p.read_bytes()
        if _is_094g(img):
            out.append((p, "asm" if b"__trisetup_3DNow" in img or b"3DNow!+MMX" in img else "c"))
    return out


def need_dlls():
    dlls = built_dlls()
    if not dlls:
        pytest.skip("no 094g glide3x_h5*.dll in voodoo-cleanroom/out or the evidence folder - the built "
                    "DLLs were NOT checked")
    if GC is None or not shutil.which(GC.OBJDUMP):
        pytest.skip("pefile or i686-w64-mingw32-objdump absent - the built DLLs were NOT checked")
    return dlls


WANT_MARKERS = [
    "RETRO3DFX_CAPS 1",
    "RETRO3DFX_CAP:FX_GLIDE_OSD=0", "RETRO3DFX_CAP:FX_GLIDE_OSD=fps", "RETRO3DFX_CAP:FX_GLIDE_OSD=full",
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0", "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*",
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br", "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl",
    "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock", "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp",
    "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth", "RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0", "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25", "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75", "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5", "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=*", "RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0",
    "RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0", "RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1",
    "RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0",
]


def test_the_wanted_markers_are_the_sources_table():
    need_clone()
    assert _table_markers() == WANT_MARKERS


def test_the_built_dlls_carry_one_table_the_panel_collects_whole():
    dlls = need_dlls()
    if not CC:
        pytest.skip("no host C compiler - the panel's scanner was NOT run over the built DLLs")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "scan.c"
        src.write_text(SCAN_C)
        exe = Path(d) / "scan"
        r = subprocess.run([CC, "-std=c11", "-O1", "-Wall", f"-I{ROOT / 'scripts/3dfx/3dfxctl'}", str(src),
                            "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for dll, _ in dlls:
            img = dll.read_bytes()
            whole = re.findall(rb"(?<=\x00)RETRO3DFX_(?:CAPS|CAP:|DEFAULT:)[A-Za-z0-9_.:=*+\- ]{1,96}(?=\x00)", img)
            every = re.findall(rb"RETRO3DFX_(?:CAPS|CAP:|DEFAULT:)", img)
            assert len(whole) == len(every) == len(WANT_MARKERS), (dll, len(whole), len(every))
            assert [w.decode() for w in whole] == WANT_MARKERS, dll
            r = subprocess.run([str(exe), str(dll)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            out = r.stdout.splitlines()
            assert out[0] == f"collected {len(WANT_MARKERS)}", (dll, out[0])
            got = [l.replace("RETROGL_", "RETRO3DFX_", 1) for l in out[1:]]
            assert got == WANT_MARKERS, dll
            assert got.count("RETRO3DFX_CAPS 1") == 1, dll


def test_the_built_dlls_export_104fa84s_table_and_import_what_the_tracks_did():
    dlls = need_dlls()
    ref_c, ref_asm = ASM_EVID / "glide3x_h5.dll", ASM_EVID / "glide3x_h5_x86.dll"
    if not (ref_c.is_file() and ref_asm.is_file()):
        pytest.skip("the asm track's evidence DLLs (104fa84 C build fc681e11, b11235b asm build 9f294b84) are "
                    "absent - the export/import comparison was NOT run")
    pc, pa = GC._pe(ref_c), GC._pe(ref_asm)
    flat = lambda d: {f"{k}!{n}" for k, v in d.items() for n in v}
    for dll, kind in dlls:
        pe = GC._pe(dll)
        exports = GC.exports_of(pe)
        assert exports == GC.exports_of(pc) and len(exports) == 392, dll        # names AND ordinals
        imports = GC.imports_of(pe)
        assert flat(imports) == flat(GC.imports_of(pa if kind == "asm" else pc)), (dll, kind)
        assert GC.xp_problems(imports) == [], (dll, GC.xp_problems(imports))
        assert pe.OPTIONAL_HEADER.MajorSubsystemVersion < 6, dll


def test_the_built_dlls_need_nothing_past_sse1_but_the_asm_probe():
    for dll, kind in need_dlls():
        isa = GC.isa_report(dll)
        assert isa["sse2_unexpected"] == [], (dll, isa["sse2_unexpected"])
        assert isa["undecodable"] == 0 and "avx" not in isa["classes"], dll
        if kind == "asm":
            assert [h.split()[0] + " " + " ".join(h.split()[2:]) for h in isa["sse2_or_later"]] == \
                ["_check_feature xorpd %xmm0,%xmm0"], dll
            assert isa["classes"].get("3dnow", 0) >= 80, dll
        else:
            assert isa["sse2_or_later"] == [], dll
            assert not {"3dnow", "mmx", "mmxext", "cpuid"} & set(isa["classes"]), (dll, isa["classes"])


# each track's code in the image, by a string only its code carries (the last two: the final
# review's AAF-KILLREAD, af8d5ce - not in the dd7bd26 pair 7a2f2f69 / 3812581d)
EVERY_BUILD = [b"glide3x h5 OSD session:", b"glide3x h5 caps:", b"caps (more): %s",
               b"the board never went idle", b"FX_GLIDE_AA_FILTER_MODE",
               b"UNREADABLE (type %lu, %lu bytes, open %ld, query %ld): read as 0, the kill switch",
               b"Diag\\AaFilter is set but is not a 4-byte REG_DWORD"]
ASM_ONLY = [b"the asm triangle setup reads TLS slots 0-63 only", b"cpu: pid=%lu",
            b"FX_GLIDE_NO_CPU_EXTENSIONS"]


def test_every_tracks_code_is_in_the_build_it_belongs_to():
    for dll, kind in need_dlls():
        img = dll.read_bytes()
        for s in EVERY_BUILD:
            assert s in img, (dll, s)
        for s in ASM_ONLY:
            assert (s in img) == (kind == "asm"), (dll, kind, s)


# LFB-DSTALIGN (the asm track's b11235b, merged into the integration as dd7bd26): the `test
# $imm,%edi` steps of __grLfbWriteRegion, in order - the 16 bpp row copies (MMX_DSTLINE2 /
# FPU_DSTLINE2: bit 1, then bit 2) and the 32 bpp ones (MMX_DSTLINE4 / FPU_DSTLINE4: bit 2, as
# 3dfx's MSVC and Watcom `test edi, 4`). The b9f3343 build tested bit 0 there, which a dword-
# aligned LFB pointer never sets. The C build expands none of these macros.
LFBW_EDI_ASM = ["2", "4", "2", "4", "4", "4"]
LFBW_EDI_B9F3343 = ["2", "4", "2", "4", "1", "1"]
OLD_ASM_094G = "c3f5e2a9:voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_x86_d6aaea31.dll"


def _lfbw_edi_tests(path):
    """the immediates of every `test $imm,%edi` in __grLfbWriteRegion, in order"""
    r = subprocess.run([GC.OBJDUMP, "-d", "--no-show-raw-insn", str(path)], capture_output=True, text=True,
                       timeout=1800)
    assert r.returncode == 0, r.stderr
    body, on = [], False
    for ln in r.stdout.splitlines():
        if re.match(r"^[0-9a-f]+ <__grLfbWriteRegion>:$", ln):
            on = True
        elif on and not ln.strip():
            break
        elif on:
            body.append(ln)
    assert body, f"{path}: no __grLfbWriteRegion in the disassembly"
    return re.findall(r"\btest\s+\$0x([0-9a-f]+),%edi\b", "\n".join(body))


def test_the_asm_build_aligns_the_lfb_destination_like_b11235b():
    seen = set()
    for dll, kind in need_dlls():
        md5 = hashlib.md5(dll.read_bytes()).hexdigest()
        if md5 in seen:                     # out/ and the evidence folder hold the same files
            continue
        seen.add(md5)
        assert _lfbw_edi_tests(dll) == (LFBW_EDI_ASM if kind == "asm" else []), (dll, kind)
    # the same check on the integration's build BEFORE it merged b11235b (kept in git)
    if GIT is None:
        pytest.skip("git absent - the b9f3343 build was NOT checked")
    old = subprocess.run([GIT, "-C", str(ROOT), "show", OLD_ASM_094G], capture_output=True)
    if old.returncode != 0 or not old.stdout:
        pytest.skip(f"{OLD_ASM_094G} unreadable here - the check was NOT shown to bite on the old build")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "glide3x_h5_094g_x86_d6aaea31.dll"
        p.write_bytes(old.stdout)
        assert hashlib.md5(old.stdout).hexdigest() == "d6aaea312c1acaf7d1f11046ad560c92"
        got = _lfbw_edi_tests(p)
        assert got == LFBW_EDI_B9F3343 and got != LFBW_EDI_ASM, got


# ---- (g) the asm-vs-C A/B of the 094g pair: the asm track's run_ab.sh, pointed here -------------
RUN_094G = EVID / "run_ab_094g.sh"
FAKE_PY = r'''#!/bin/bash
# stub interpreter: record the call and the arms the A/B was handed, answer 0
echo "$* || GLIDE=$V56K_CLEANROOM_GLIDE ASM=$AB_ASM_DLL CMD5=$AB_C_MD5" >> "$FAKE_LOG"
exit 0
'''


def _ab_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ab_check_094g", ASM_EVID / "ab_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pair():
    c = sorted(EVID.glob("glide3x_h5_094g_c_*.dll"))
    x = sorted(EVID.glob("glide3x_h5_094g_x86_*.dll"))
    if len(c) != 1 or len(x) != 1 or not RUN_094G.is_file():
        pytest.skip("the 094g evidence pair or run_ab_094g.sh is absent - NOT checked")
    return c[0], x[0]


def test_run_ab_094g_hands_the_asm_tracks_ab_this_pair(tmp_path):
    if shutil.which("bash") is None or shutil.which("md5sum") is None:
        pytest.skip("bash/md5sum absent - run_ab_094g.sh NOT exercised")
    c, x = _pair()
    stub = tmp_path / "fakepy"
    stub.write_text(FAKE_PY)
    stub.chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("")
    env = {k: v for k, v in __import__("os").environ.items()
           if k not in ("SUPERVISED", "AB_C_MD5", "AB_ASM_DLL", "ASM_DLL", "C_DLL", "V56K_CLEANROOM_GLIDE")}
    env.update({"PYTHON": str(stub), "FAKE_LOG": str(log), "OUTROOT": str(tmp_path / "out"),
                "HOST": "192.0.2.1",                        # TEST-NET: nothing real is addressed
                "ICD": str(c)})                             # any existing file: the stub never reads it
    r = subprocess.run(["bash", str(RUN_094G), "quake"], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = log.read_text().splitlines()
    steps = [Path(l.split()[0]).name + (" " + l.split()[1] if l.split()[0].endswith("ab_check.py") else "")
             for l in calls]
    assert steps == ["ab_check.py commands", "ab_check.py preflight", "v56k_aa_round.py", "ab_check.py post",
                     "ab_check.py report", "icdprof.py", "icdprof.py", "v56k_shots.py", "v56k_shots.py",
                     "ab_check.py post", "ab_check.py report"], steps
    md5c = hashlib.md5(c.read_bytes()).hexdigest()
    for l in calls:                         # every step was handed THIS pair
        assert f"GLIDE={x} " in l and f"ASM={x} " in l and l.endswith(f"CMD5={md5c}"), l
    prof = [l for l in calls if "icdprof.py" in l]
    assert f"--dll glide3x.dll={c} " in prof[0] and f"--dll glide3x.dll={x} " in prof[1], prof
    assert "--cfg 5" in calls[2] and "cells_ab_quake.json" in calls[2]
    assert "--stop-on-cell-failure" in calls[2]             # the asm track's round stop (review 2)
    assert f"C arm system32 = {c.name}" in r.stdout
    # STAGE_OK binds the pass to THIS pair's asm DLL (run_ab.sh's ASM_MD5 is the md5 of whatever
    # V56K_CLEANROOM_GLIDE stages - the merge put the asm track's line after ASM_DLL's)
    ok = (tmp_path / "out" / "ab_quake" / "STAGE_OK").read_text().splitlines()
    assert f"asm_glide_md5={hashlib.md5(x.read_bytes()).hexdigest()}" in ok and "host=192.0.2.1" in ok, ok


def _run_094g(tmp_path, stage, stub_text, extra_env=None, script=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    stub = tmp_path / "fakepy"
    stub.write_text(stub_text)
    stub.chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("")
    env = {k: v for k, v in __import__("os").environ.items()
           if k not in ("SUPERVISED", "AB_C_MD5", "AB_ASM_DLL", "ASM_DLL", "C_DLL", "V56K_CLEANROOM_GLIDE",
                        "ALLOW_ICD_RESTAGE")}
    env.update({"PYTHON": str(stub), "FAKE_LOG": str(log), "OUTROOT": str(tmp_path / "out"),
                "HOST": "192.0.2.1", "ICD": str(_pair()[0])})
    env.update(extra_env or {})
    r = subprocess.run(["bash", str(script or RUN_094G), stage], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, timeout=180)
    return r, log.read_text().splitlines()


def test_run_ab_094g_doom3_needs_a_quake_pass_of_this_pair(tmp_path):
    """the first DOOM 3 run on an asm Glide may only follow a quake stage that ran the same asm
    DLL: a pass of the asm track's own pair (9f294b84) does not unlock the 094g pair's"""
    if shutil.which("bash") is None or shutil.which("md5sum") is None:
        pytest.skip("bash/md5sum absent - run_ab_094g.sh NOT exercised")
    c, x = _pair()
    q = tmp_path / "out" / "ab_quake" / "STAGE_OK"
    q.parent.mkdir(parents=True)
    md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
    kv = {"stage": "quake", "host": "192.0.2.1", "asm_glide_md5": md5(ASM_EVID / "glide3x_h5_x86.dll"),
          "icd": str(c), "icd_md5": md5(c), "when": "2026-12-16T00:00:00+00:00"}
    q.write_text("".join(f"{k}={v}\n" for k, v in kv.items()))
    r, calls = _run_094g(tmp_path, "doom3", FAKE_PY, {"SUPERVISED": "1"})
    assert r.returncode != 0 and calls == [] and "not asm_glide_md5=" in r.stdout, r.stdout + r.stderr
    kv["asm_glide_md5"] = md5(x)
    q.write_text("".join(f"{k}={v}\n" for k, v in kv.items()))
    r, calls = _run_094g(tmp_path, "doom3", FAKE_PY, {"SUPERVISED": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert [Path(l.split()[0]).name for l in calls][:3] == ["ab_check.py", "ab_check.py", "v56k_aa_round.py"]
    assert "cells_ab_doom3.json" in calls[2] and all(l.endswith(f"CMD5={md5(c)}") for l in calls)


STOP_ROUND_PY = r'''#!/bin/bash
# stub interpreter: like FAKE_PY, but the round stops after a failed cell (exit 10)
echo "$* || GLIDE=$V56K_CLEANROOM_GLIDE ASM=$AB_ASM_DLL CMD5=$AB_C_MD5" >> "$FAKE_LOG"
case "$1" in *v56k_aa_round.py) exit 10;; esac
exit 0
'''


def test_a_stopped_094g_round_prints_a_follow_up_that_checks_the_094g_c_build(tmp_path):
    """after a stopped round run_ab.sh prints `python3 .../ab_check.py post ...` to run by
    hand. Run outside the wrapper, that command has no AB_C_MD5 unless it says so - and then
    compares system32 with the deployed 0fa2da0a and reports the 094g C build there as a
    finding. Under run_ab_094g.sh the printed command carries the C arm's md5; under the asm
    track's own run_ab.sh it is unchanged."""
    if shutil.which("bash") is None or shutil.which("md5sum") is None:
        pytest.skip("bash/md5sum absent - run_ab_094g.sh NOT exercised")
    c, _ = _pair()
    md5c = hashlib.md5(c.read_bytes()).hexdigest()
    r, calls = _run_094g(tmp_path / "a", "quake", STOP_ROUND_PY)
    assert r.returncode == 10 and len(calls) == 3, r.stdout + r.stderr
    m = re.search(r"then `([^`]*)` \(read-only\)", r.stdout)
    assert m, r.stdout
    assert m.group(1).startswith(f"AB_C_MD5={md5c} python3 ") and " post --host 192.0.2.1 " in m.group(1), m.group(1)
    # the asm track's own pair: no prefix, the command exactly as its review fixed it
    r, calls = _run_094g(tmp_path / "b", "quake", STOP_ROUND_PY, script=ASM_EVID / "run_ab.sh")
    assert r.returncode == 10 and len(calls) == 3, r.stdout + r.stderr
    m = re.search(r"then `([^`]*)` \(read-only\)", r.stdout)
    assert m and m.group(1).startswith("python3 ") and "AB_C_MD5" not in m.group(1), r.stdout


def test_run_ab_094g_refuses_a_pair_that_is_not_the_one_described(tmp_path):
    if shutil.which("bash") is None or shutil.which("md5sum") is None:
        pytest.skip("bash/md5sum absent - run_ab_094g.sh NOT exercised")
    _pair()
    text = RUN_094G.read_text()
    assert 'md5sum -c --quiet MD5SUMS' in text.split("exec bash")[0], "the pair is checked before the A/B"
    assert "export C_DLL=$PWD/$C ASM_DLL=$PWD/$X" in text and "export AB_C_MD5=" in text


def test_ab_check_demands_the_094g_c_build_in_system32_when_told_to(monkeypatch, tmp_path):
    """AB_C_MD5 makes the C arm's system32 Glide the 094g C build: the deployed 0fa2da0a
    (or anything else) there is refused - the A/B would measure the wrong pair"""
    c, x = _pair()
    ab = _ab_module()
    monkeypatch.delenv("AB_C_MD5", raising=False)
    monkeypatch.delenv("AB_ASM_DLL", raising=False)
    assert ab.c_md5() == ab.DEPLOYED_C_MD5 and ab.asm_dll() == ab.ASM_DLL
    assert ab.c_arm_name() == "the deployed C build"
    md5c = hashlib.md5(c.read_bytes()).hexdigest()
    monkeypatch.setenv("AB_C_MD5", md5c.upper())
    monkeypatch.setenv("AB_ASM_DLL", str(x))
    assert ab.c_md5() == md5c and ab.asm_dll() == x
    # report: each row's glide3x_md5 is its arm's - here the 094g pair's
    cells = [("q3_c", "quake3:retrogl", "640x480", 32, []), ("q3_x86", "quake3:allours", "640x480", 32, [])]
    md5x = hashlib.md5(x.read_bytes()).hexdigest()
    good = {"q3_c": [md5c], "q3_x86": [md5x]}
    _, problems, _ = ab.analyze(cells, {"q3_c": 100.0, "q3_x86": 101.0}, good, md5x)
    assert not [p for p in problems if "glide3x_md5" in p], problems
    old = {"q3_c": [ab.DEPLOYED_C_MD5], "q3_x86": [md5x]}
    _, problems, _ = ab.analyze(cells, {"q3_c": 100.0, "q3_x86": 101.0}, old, md5x)
    assert any("q3_c" in p and md5c in p and "the C arm's build (AB_C_MD5)" in p for p in problems), problems


# ---- (h) the rounds' cells files -----------------------------------------------------------------
def _round_tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location("v56k_aa_round_094g", ROOT / "scripts/benchmarks/v56k_aa_round.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _envs(cell):
    extra = list(cell[4])
    return [extra[i + 1] for i, a in enumerate(extra[:-1]) if a == "--env"]


def test_the_rounds_cells_load_and_switch_only_where_they_say():
    files = [EVID / n for n in ("cells_094g_off.json", "cells_094g_osd.json", "cells_094g_aa.json")]
    if not all(f.is_file() for f in files):
        pytest.skip("the 094g cells files are absent - NOT checked")
    rt = _round_tool()
    off, osd, aa = (rt.load_cells(f) for f in files)      # the round's own loader: warm-up first per title
    # round 1, off = old: no Glide switch anywhere; each title's old (system32) and new (game-local
    # 094g C) cells pair up one to one
    for c in off:
        assert not any(e.split("=")[0].startswith(("FX_GLIDE_OSD", "FX_GLIDE_AA", "FX_GLIDE_NO_CPU"))
                       for e in _envs(c)), c
    for t in ("quake3", "quake2", "doom3v5"):
        old = [c for c in off if c[1] == f"{t}:retrogl" and not c[0].endswith("_warm")]
        new = [c for c in off if c[1] == f"{t}:allours"]
        assert old and len(old) == len(new), t
        assert {(c[2], c[3]) for c in old} == {(c[2], c[3]) for c in new}, t
    # round 2, the overlay: system32 lanes only; FX_GLIDE_OSD exactly where the name says, every
    # cell logging to the map log (an off cell that wrote an OSD line would show)
    for c in osd:
        assert c[1].endswith(":retrogl"), c
        modes = [e.split("=", 1)[1] for e in _envs(c) if e.startswith("FX_GLIDE_OSD=")]
        want = "fps" if "_fps" in c[0] else "full" if "_full" in c[0] else None
        assert modes == ([want] if want else []), c
        assert "RETRO_GLIDE_MAPLOG=C:\\RETRO_AGENT\\cr\\maplog.txt" in _envs(c), c
    assert {c[1].split(":")[0] for c in osd if "_full" in c[0]} == {"quake3", "quake2", "doom3v5"}
    # rounds 4-6: the round tool's own AAF cells, so control and filters run the same cells
    assert [tuple(c[:4]) + (tuple(c[4]),) for c in aa] == \
        [tuple(c[:4]) + (tuple(c[4]),) for c in rt.AAF_CELLS]


# ---- (f) the evidence folder -------------------------------------------------------------------
def test_the_evidence_folder_names_its_files():
    if not EVID.is_dir():
        pytest.skip(f"{EVID} is absent - NOT checked")
    sums = (EVID / "MD5SUMS").read_text().split()
    pairs = dict(zip(sums[1::2], sums[0::2]))
    files = {p.name for p in EVID.iterdir() if p.suffix.lower() in (".dll", ".exe")}
    assert set(pairs) == files, (sorted(pairs), sorted(files))
    readme = (EVID / "README.md").read_text(encoding="utf-8")
    for name, md5 in pairs.items():
        assert hashlib.md5((EVID / name).read_bytes()).hexdigest() == md5, name
        assert md5 in readme and name in readme, name
        assert md5[:8] in name, f"{name}: the file name carries its md5's first 8 digits"
    built = (EVID / "BUILT_FROM").read_text()
    m = re.search(r"^fork ([0-9a-f]{40}) retro3dfx-094g$", built, re.M)
    assert m, "BUILT_FROM names the fork commit the DLLs were built from"
    if CLONE is not None and GIT is not None:
        r = git("merge-base", "--is-ancestor", m.group(1), "HEAD", check=False)
        assert r.returncode == 0, f"the clone's integration does not contain {m.group(1)[:7]}"


def test_the_design_note_names_the_build_switches_and_plan():
    assert NOTE.is_file(), "the design note is missing"
    text = NOTE.read_text(encoding="utf-8")
    for word in ("retro3dfx-094g", "1ac2d04", "60f2a0e", "1addbe8", "b11235b", "db99bd6", "af8d5ce", "57fed0a",
                 "FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY",
                 "FX_GLIDE_OSD_POS", "FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS",
                 "FX_GLIDE_NO_CPU_EXTENSIONS", "RETRO_GLIDE_MAPLOG", "AaFilter", "qx_sharp", "qx_smooth",
                 "v56k_aa_round.py", "v56k_shots.py", "run_ab.sh", "safe-reboot.py", "0fa2da0a",
                 "test_h5_glide_094g"):
        assert word in text, word
    if EVID.is_dir():
        for name in (p.name for p in EVID.iterdir() if p.suffix.lower() in (".dll", ".exe")):
            assert name in text, f"the note does not name the build {name}"
