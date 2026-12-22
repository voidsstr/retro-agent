"""voodoo-cleanroom ICD 0.1.105 release (fork voidsstr/retro3dfx-gl, branch retro3dfx-0105: build tag
b42ed8d over ICD 0.1.104's build tag 372aa8a; clean-room lane, 2026-12-22).

0.1.105 is 0.1.104 plus three candidates, each with its own switch, on by default:

  TEXROUND  RETROGL_TEXROUND  54b8096                    perf_1221/icd0105tr (16-bit texels rounded)
  D3SSE     RETROGL_D3PALSSE  23cec7e                    perf_1221/icd0105_d3sse (DOOM 3 palettes, SSE)
  COMPACT2  RETROGL_COMPACT2  a3ae636 + e4ab146 + 75bdf70  perf_1221/icd0105_compact2 (one-pass compaction)

and NOT the exact-strips candidate (retro3dfx-0105-xstrips). This file proves the release is those
three and nothing else, and that the DLL in perf_1221/icd0105 is that source:

* the history: three merges of the candidates' SOURCE commits over 372aa8a (54b8096, then 23cec7e,
  then e4ab146), 75bdf70's counters cherry-picked (its parent is COMPACT2's build tag 472d311, so it
  is not merged: the patch ids match), one commit declaring the switches in fxcaps.h, one build tag.
  No candidate build tag (088f007, 3e1020c, 472d311) and no XSTRIPS commit is reachable;
* the tree: every file the release changes from 0.1.104 is a file a candidate changed, fxcaps.h or
  fxdd.c. A file one candidate changed is that candidate's byte for byte; a file several changed
  (fxapi.c, fxsetup.c, fxdrv.h) is git merge-file's conflict-free three-way merge of them over
  0.1.104, in the order they were merged;
* fxcaps.h: the switches commit changes only that file, only by adding lines, and declares exactly
  each switch's 0, 1 and DEFAULT 1 - and the release's fxsetup.c reads each with getenv;
* the build tag commit changes the one rgl_build_tag line, 0.1.104 -> 0.1.105, and nothing before it
  touched fxdd.c;
* the DLL (a73eb2b5, never committed: it lives on the dev host), when its evidence folder holds it:
  its name and MD5SUMS carry its md5, it says 0.1.105 once and no candidate's tag, it holds every
  marker the release's fxcaps.h declares and every switch's log line, it imports exactly what
  0.1.104's DLL imports, it has no SSE2 instruction (.124's Athlon XP has SSE1 and 3DNow! only; the
  classifier is checked against known instructions first), and each candidate's hot functions are
  that candidate's DLL's machine code (addresses aside) - the comparison itself shown to see a
  difference on functions 0.1.105 changed from 0.1.104.

The commit checks read the commits from any fork clone that has them (worktrees share one object
store) and SKIP loudly when none does; the DLL checks SKIP loudly without the DLL or mingw's
objdump/nm.
"""
import functools
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
GL = "src/mesa/drivers/glide"
FXDD = GL + "/fxdd.c"
FXCAPS = GL + "/fxcaps.h"
FXSETUP = GL + "/fxsetup.c"

BASE = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"      # retro3dfx-0104: ICD 0.1.104's build tag
TR = "54b8096b8c91e419bbca588713f9b0f1e14ee8a7"        # TEXROUND's source
TR_TAG = "088f007c875065dd3e33365a26c5cf34846e1c38"    # its build tag (not merged)
D3 = "23cec7eb65541250044f45993d82cae1a4d433bb"        # D3SSE's source
D3_TAG = "3e1020c8e7d0d8af8912a2509725090faf35cc07"    # its build tag (not merged)
C2A = "a3ae636e74a5a33b8e4fddba998a76a4e3897dbf"       # COMPACT2's source
C2B = "e4ab146d1929793c0906575c034f121632ccc8c7"       # its prefetch kept (always-inline)
C2_TAG = "472d31128b6441baf95fd056e53ce7bbd75ab684"    # its build tag (not merged)
C2CNT = "75bdf70ad3eecc18ba99825c391d8da734dab5c4"     # its counters, on top of 472d311 (picked)
XSTRIPS = ("5e8bcdff67bb7e73290f3e37964b4ab19b392c2a", "f8ddc65933ae7cdd56deb3c1b0959fb1c0d551d1",
           "887dd1b8f102f962033ed6e0ff75af8d0264704a", "b2a4b000fca51b250da7f174a2d5c356d6dc20e5",
           "0963f1086cd03eacbe8430f881a6e294ede82834", "384814b14fd6ffb2428687a27fea6e8d35544e38",
           "3b19bdfc3e922cde5137e212b4dda7b76695b74c", "24232e6474d7d60f2cb181ac31cba9621e34459d")
# the release, tip first: build tag, switches, the pick of 75bdf70, the three merges
REL = "b42ed8da30da757a88d430e12394751b4f8ef2da"
CHAIN = {"switches": "01a38501350a676ebcf01bea111efc528a7194c1",
         "pick": "f2bf8de664049d3ff7a4beda65c98a47ee177972",
         "merge compact2": "fe42fab51480883c99df09397ecd491457df9629",
         "merge d3sse": "a9981a04832e572d2dbc5318244499eee1198987",
         "merge texround": "13a3694dcb32975265cc778ec8900771dc807fb6"}
# each candidate's source, in the order the release merged them (COMPACT2's with its counters)
SOURCES = (("TEXROUND", TR), ("D3SSE", D3), ("COMPACT2", C2CNT))
SWITCHES = ("RETROGL_TEXROUND", "RETROGL_D3PALSSE", "RETROGL_COMPACT2")
NEW_MARKERS = ({f"RETROGL_CAP:{v}={n}" for v in SWITCHES for n in (0, 1)}
               | {f"RETROGL_DEFAULT:{v}=1" for v in SWITCHES})
TAG_OLD = 'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.104]";'
TAG_NEW = 'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.105]";'

EVID = CR / "vcr-kmd/evidence/perf_1221"
DLL = EVID / "icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
DLL_MD5 = "a73eb2b53d134e16d83e492016f6dbf2"
DLL104 = EVID / "icd0104/opengl32_retail_v0.1.104.dll"
DLL104_MD5 = "c8a1f86d"
# each candidate's DLL (its own evidence folder) and the functions its source added or changed
CAND_DLLS = {
    "TEXROUND": (EVID / "icd0105tr/opengl32_retail_v0.1.105tr.dll", "d5f799ba",
                 ("__mesa_texstore_rgb565", "__mesa_texstore_argb4444", "__mesa_texstore_argb1555",
                  "_texround_init.part.0")),
    "D3SSE": (EVID / "icd0105_d3sse/opengl32_retail_v0.1.105-d3sse_68ab24f1.dll", "68ab24f1",
              ("_fxd3s_build", "_fxd3s_build_ratio", "_fxd3_ensure")),
    "COMPACT2": (EVID / "icd0105_compact2/opengl32_retail_v0.1.105-compact2_aef9f5ec.dll", "aef9f5ec",
                 ("_tnl_compact2_drawelements", "_tnl_compact_drawelements_0104", "_tnlc_gather2")),
}
# functions 0.1.105 changed from 0.1.104 under the same name: the comparison must see that
CHANGED_FROM_104 = ("__mesa_texstore_rgb565", "__mesa_texstore_argb4444", "__mesa_texstore_argb1555",
                    "_fxd3_ensure")
LOG_LINES = (b"texround: RETROGL_TEXROUND=%d%s (texround16.h) - %s",
             b"d3palsse: RETROGL_D3PALSSE=%d%s (fxd3psse.h) - %s",
             b"compact2: RETROGL_COMPACT2=%d%s (tnl/t_array_api.c) - %s",
             b"ubcolor: RETROGL_UBCOLOR=%d%s (fxubcol.h) - %s",
             b"compact2 totals: RETROGL_COMPACT2=1 - of the gathered draws above, %.0f ",
             b"d3palsse totals: RETROGL_D3PALSSE=%d - %lu of the %lu palette(s) built above ")
GIT = shutil.which("git")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MNM = shutil.which("i686-w64-mingw32-nm")


# ---- the commits ------------------------------------------------------------------------------

def _git(c, *args, check=True):
    r = subprocess.run([GIT, "-C", str(c), *args], capture_output=True)
    if check:
        assert r.returncode == 0, f"git {' '.join(args)}: {r.stderr.decode('latin-1')[-500:]}"
    return r.stdout.decode("latin-1")


def _clones():
    out, seen = [], set()
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and c.resolve() not in seen:
                seen.add(c.resolve())
                out.append(c)
    return out


@functools.lru_cache(maxsize=None)
def _clone():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in (BASE, TR, D3, C2A, C2B, C2_TAG, C2CNT, REL)):
            return c
    return None


def _need():
    c = _clone()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"the 0.1.105 release {REL[:8]} and its candidates' commits - the ICD 0.1.105 "
                    "release checks did NOT run")
    return c


def _blob(ref, path):
    """A file's bytes at `ref`, or None where the commit has no such file."""
    r = subprocess.run([GIT, "-C", str(_need()), "show", f"{ref}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _changed(a, b):
    return set(_git(_need(), "diff", "--name-only", a, b).split())


def _parents(ref):
    return _git(_need(), "rev-list", "--parents", "-n", "1", ref).split()[1:]


def _ancestor(older, newer):
    return subprocess.run([GIT, "-C", str(_need()), "merge-base", "--is-ancestor", older, newer],
                          capture_output=True).returncode == 0


def _patch_id(ref):
    c = _need()
    diff = subprocess.run([GIT, "-C", str(c), "diff-tree", "-p", ref], capture_output=True,
                          check=True).stdout
    out = subprocess.run([GIT, "-C", str(c), "patch-id", "--stable"], input=diff,
                         capture_output=True, check=True).stdout.decode()
    return out.split()[0] if out else None


def _walk():
    """The release's commits found from REL alone, by their shape: {role: sha}."""
    roles = {}
    p = _parents(REL)
    assert len(p) == 1, f"the build tag {REL[:8]} has parents {p}"
    roles["switches"] = p[0]
    p = _parents(roles["switches"])
    assert len(p) == 1, f"the switches commit has parents {p}"
    roles["pick"] = p[0]
    p = _parents(roles["pick"])
    assert len(p) == 1, f"the pick of 75bdf70 has parents {p}"
    roles["merge compact2"] = p[0]
    for role, nxt in (("merge compact2", "merge d3sse"), ("merge d3sse", "merge texround")):
        p = _parents(roles[role])
        assert len(p) == 2, f"{role} {roles[role][:8]} is not a two-parent merge: {p}"
        roles[nxt] = p[0]
    return roles


def test_the_release_is_three_merges_one_pick_the_switches_and_the_tag():
    roles = _walk()
    assert _parents(roles["merge texround"]) == [BASE, TR], \
        "the first merge is not TEXROUND's source 54b8096 over 0.1.104's 372aa8a"
    assert _parents(roles["merge d3sse"])[1] == D3, "the second merge is not D3SSE's source 23cec7e"
    assert _parents(roles["merge compact2"])[1] == C2B, \
        "the third merge is not COMPACT2's source e4ab146 (its build tag 472d311 is its child)"
    assert _patch_id(roles["pick"]) == _patch_id(C2CNT), \
        "the commit after the merges is not 75bdf70's change (the compact2 counters)"
    want = {REL, *roles.values(), TR, D3, C2A, C2B}
    got = set(_git(_need(), "rev-list", f"{BASE}..{REL}").split())
    assert got == want, (f"commits in the release that are not its own or a candidate's source: "
                         f"{sorted(x[:8] for x in got - want)}; missing: "
                         f"{sorted(x[:8] for x in want - got)}")
    # each candidate's commits are what their branches say: sources on 0.1.104, tags on top
    assert _parents(TR) == [BASE] and _parents(D3) == [BASE] and _parents(C2A) == [BASE]
    assert _parents(C2B) == [C2A] and _parents(C2_TAG) == [C2B] and _parents(C2CNT) == [C2_TAG]
    for tag in (TR_TAG, D3_TAG, C2_TAG, C2CNT):
        if fss.has_ref(_need(), tag):
            assert not _ancestor(tag, REL), f"{tag[:8]} (a candidate's build tag) is in the release"
    held = [x for x in XSTRIPS if fss.has_ref(_need(), x)]
    for x in held:
        assert not _ancestor(x, REL), f"the exact-strips candidate's {x[:8]} is in the release"


def test_the_release_commits_are_the_ones_this_file_names():
    """The walk above judges any release by its shape; these are the commits it found in
    retro3dfx-0105 (2026-12-22), so a moved branch is a decision, not an accident."""
    assert _walk() == CHAIN


def _merge(tmp, ours, base, theirs):
    files = []
    for name, data in (("ours", ours), ("base", base), ("theirs", theirs)):
        p = tmp / name
        p.write_bytes(data)
        files.append(str(p))
    r = subprocess.run([GIT, "merge-file", "-p", *files], capture_output=True)
    assert r.returncode == 0, f"git merge-file: {r.returncode} conflict(s) or an error"
    return r.stdout


def test_the_release_tree_is_the_candidates_merged_over_0_1_104(tmp_path):
    rel = _changed(BASE, REL)
    by = {name: _changed(BASE, src) - {FXDD} for name, src in SOURCES}   # 472d311's tag aside
    union = set().union(*by.values())
    assert rel == union | {FXCAPS, FXDD}, (
        f"the release changes {sorted(rel - union - {FXCAPS, FXDD})} that no candidate changed; "
        f"leaves {sorted(union - rel)} as 0.1.104's")
    shared = {p for p in union if sum(p in f for f in by.values()) > 1}
    assert shared == {GL + "/fxapi.c", GL + "/fxsetup.c", GL + "/fxdrv.h"}, sorted(shared)
    for path in sorted(union):
        base = _blob(BASE, path) or b""
        want = base
        for name, src in SOURCES:
            if path in by[name]:
                theirs = _blob(src, path)
                assert theirs is not None, f"{path}: deleted by {name}"
                want = _merge(tmp_path, want, base, theirs)
        assert _blob(REL, path) == want, (
            f"{path}: not {'the candidates merged' if path in shared else 'its candidate'}'s "
            f"bytes ({', '.join(n for n, _ in SOURCES if path in by[n])})")


def test_the_switches_commit_declares_the_three_switches_and_nothing_else():
    sw = _walk()["switches"]
    before_sha = _parents(sw)[0]
    assert _changed(before_sha, sw) == {FXCAPS}, "the switches commit changes more than fxcaps.h"
    assert _changed(sw, REL) == {FXDD}
    diff = _git(_need(), "diff", "-U0", before_sha, sw, "--", FXCAPS)
    removed = [ln for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---")]
    assert not removed, f"the switches commit removes or edits fxcaps.h lines: {removed}"
    base = fss.declared_markers(_blob(BASE, FXCAPS).decode("latin-1"), "RETROGL_")
    before = fss.declared_markers(_blob(before_sha, FXCAPS).decode("latin-1"), "RETROGL_")
    after = fss.declared_markers(_blob(sw, FXCAPS).decode("latin-1"), "RETROGL_")
    assert before == base, "something before the switches commit changed fxcaps.h's markers"
    assert len(NEW_MARKERS) == 9
    assert after - before == NEW_MARKERS, (sorted(after - before - NEW_MARKERS),
                                           sorted(NEW_MARKERS - after))
    assert before <= after
    setup = strip_comments(_blob(REL, FXSETUP).decode("latin-1"))
    for var in SWITCHES:
        assert f'getenv("{var}")' in setup, f"the release's fxsetup.c never reads {var}"


def test_the_build_tag_commit_changes_only_the_tag_line():
    p = _parents(REL)
    assert len(p) == 1
    assert _changed(p[0], REL) == {FXDD}, "the build tag commit changes more than fxdd.c"
    assert FXDD not in _changed(BASE, p[0]), "fxdd.c was changed before the build tag (a merged tag?)"
    diff = _git(_need(), "diff", "-U0", p[0], REL, "--", FXDD).splitlines()
    minus = [ln[1:] for ln in diff if ln.startswith("-") and not ln.startswith("---")]
    plus = [ln[1:] for ln in diff if ln.startswith("+") and not ln.startswith("+++")]
    assert (minus, plus) == ([TAG_OLD], [TAG_NEW]), (minus, plus)


# ---- the DLL ----------------------------------------------------------------------------------

def _need_dll():
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (it is never committed) - the 0.1.105 DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-objdump/nm - the 0.1.105 DLL was NOT checked")
    data = DLL.read_bytes()
    md5 = hashlib.md5(data).hexdigest()
    assert md5 == DLL_MD5, f"{DLL.name} is {md5}, not the 0.1.105 release DLL"
    assert md5[:8] in DLL.name
    return data


def test_the_release_dll_is_0_1_105_with_its_switches():
    data = _need_dll()
    assert data.count(b"[voodoo-cleanroom 0.1.105]") == 1
    for other in (b"[voodoo-cleanroom 0.1.104]", b"0.1.105-d3sse", b"0.1.105-compact2",
                  b"0.1.105-xstrips", b"0.1.105tr"):
        assert other not in data, other
    for line in LOG_LINES:
        assert line in data, f"the DLL does not log {line[:40]!r}"
    if _clone() is not None:      # every marker the release declares, as its own string
        markers = fss.declared_markers(_blob(REL, FXCAPS).decode("latin-1"), "RETROGL_")
        assert NEW_MARKERS <= markers
        missing = sorted(m for m in markers if m.encode() + b"\0" not in data)
        assert not missing, f"markers fxcaps.h declares that the DLL does not hold: {missing}"
    else:
        for m in sorted(NEW_MARKERS):
            assert m.encode() + b"\0" in data, m


def _imports(path):
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True,
                         check=True).stdout
    dll, res = None, set()
    for ln in out.splitlines():
        m = re.match(r"\s*DLL Name:\s*(\S+)", ln)
        if m:
            dll = m.group(1).lower()
            continue
        if dll is None:
            continue
        m = re.match(r"\s+[0-9a-f]{8}\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if m:
            res.add((dll, m.group(1)))
        elif re.match(r"\S", ln):
            dll = None
    return res


def _need_104():
    if not DLL104.exists():
        pytest.skip(f"{DLL104} absent - NOT compared with 0.1.104")
    assert hashlib.md5(DLL104.read_bytes()).hexdigest().startswith(DLL104_MD5)
    return DLL104


def test_the_release_dll_imports_what_0_1_104_imports():
    _need_dll()
    theirs = _imports(_need_104())
    mine = _imports(DLL)
    assert len(theirs) > 150, "0.1.104's import table was not read"
    assert mine == theirs, (sorted(mine - theirs), sorted(theirs - mine))


PD_SD = re.compile(r"^(?:add|sub|mul|div|sqrt|max|min|and|andn|or|xor|cmp\w*|u?comi|shuf|"
                   r"unpck[hl]|mov[auhl]?|movmsk|movnt)(?:pd|sd)$")
CVT2 = re.compile(r"^cvtt?(?:dq2pd|dq2ps|pd2dq|pd2pi|pd2ps|pi2pd|ps2dq|ps2pd|sd2si|sd2ss|si2sd|"
                  r"ss2sd)[lq]?$")
SSE2_ALWAYS = {"movdqa", "movdqu", "movq2dq", "movdq2q", "pshufd", "pshufhw", "pshuflw",
               "punpckhqdq", "punpcklqdq", "pslldq", "psrldq", "paddq", "psubq", "pmuludq",
               "clflush", "lfence", "mfence", "movnti", "maskmovdqu", "movntdq", "movntpd",
               "pause"}


def _sse2(mn, ops):
    """1 = an SSE2 instruction (AT&T, objdump's spelling): on the Athlon XP it is #UD."""
    if mn in SSE2_ALWAYS or CVT2.match(mn):
        return True
    xmm = "%xmm" in ops
    if xmm and PD_SD.match(mn):
        return True
    if xmm and mn.startswith("p") and not mn.startswith("prefetch"):
        return True                                  # integer SIMD on xmm registers
    return xmm and mn in ("movd", "movq")


def test_the_sse2_check_knows_sse2_from_sse1():
    sse2 = [("addsd", "%xmm1,%xmm0"), ("movsd", "0x10(%esp),%xmm0"), ("mulpd", "%xmm1,%xmm0"),
            ("ucomisd", "%xmm1,%xmm0"), ("paddd", "%xmm1,%xmm0"), ("pxor", "%xmm0,%xmm0"),
            ("movdqu", "%xmm0,(%eax)"), ("movd", "%eax,%xmm0"), ("movq", "%xmm0,(%eax)"),
            ("pmuludq", "%mm1,%mm0"), ("paddq", "%mm1,%mm0"), ("cvtsi2sd", "%eax,%xmm0"),
            ("cvttsd2si", "%xmm0,%eax"), ("cvtps2pd", "%xmm0,%xmm1"), ("mfence", ""),
            ("lfence", ""), ("clflush", "(%eax)"), ("movnti", "%eax,(%edx)"),
            ("pause", ""), ("cvtpd2pi", "%xmm0,%mm0")]
    sse1 = [("addss", "%xmm1,%xmm0"), ("movss", "(%eax),%xmm0"), ("mulps", "%xmm1,%xmm0"),
            ("movups", "%xmm0,(%eax)"), ("movaps", "%xmm0,%xmm1"), ("cvtsi2ss", "%eax,%xmm0"),
            ("cvttss2si", "%xmm0,%eax"), ("prefetcht0", "(%eax)"), ("prefetchnta", "(%eax)"),
            ("sfence", ""), ("paddd", "%mm1,%mm0"), ("pxor", "%mm0,%mm0"),
            ("movd", "%eax,%mm0"), ("movq", "%mm0,(%eax)"), ("pshufw", "$0x0,%mm1,%mm0"),
            ("movsl", "%ds:(%esi),%es:(%edi)"), ("cmpsl", "%es:(%edi),%ds:(%esi)"),
            ("pfadd", "%mm1,%mm0"), ("femms", ""), ("prefetchw", "(%eax)"),
            ("cvttps2pi", "%xmm0,%mm0"), ("cvtpi2ps", "%mm0,%xmm0"), ("packssdw", "%mm1,%mm0"),
            ("punpcklwd", "%mm1,%mm0"), ("emms", ""), ("shufps", "$0x0,%xmm1,%xmm0")]
    assert [i for i in sse2 if not _sse2(*i)] == []
    assert [i for i in sse1 if _sse2(*i)] == []


def _instructions(path, extra=()):
    out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", *extra, str(path)],
                         capture_output=True, text=True, check=True).stdout
    res = []
    for ln in out.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", ln)
        if m:
            mn, ops = m.group(2), m.group(3)
            if mn in ("rep", "repz", "repnz", "lock", "data16") and ops:
                mn, _, ops = ops.partition(" ")
            res.append((int(m.group(1), 16), mn, ops.strip()))
    return res


def test_the_release_dll_has_no_sse2_instruction():
    _need_dll()
    ins = _instructions(DLL)
    assert len(ins) > 300000, "the DLL's code was not read"
    bad = [f"{a:08x}: {mn} {ops}" for a, mn, ops in ins if _sse2(mn, ops)]
    assert not bad, bad[:20]


def _image(path):
    hdr = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True,
                         check=True).stdout
    base = int(re.search(r"^ImageBase\s+([0-9a-f]+)", hdr, re.M).group(1), 16)
    size = int(re.search(r"^SizeOfImage\s+([0-9a-f]+)", hdr, re.M).group(1), 16)
    return base, size


def _function(path, name):
    """A text symbol's instructions, addresses inside the image replaced: calls and jumps by their
    <symbol+offset>, data addresses by ADDR. None when the DLL has no single such symbol."""
    out = subprocess.run([MNM, "-n", str(path)], capture_output=True, text=True, check=True).stdout
    text = [(int(p[0], 16), p[2]) for p in (ln.split() for ln in out.splitlines())
            if len(p) == 3 and p[1] in "tT"]
    hits = [i for i, (_, n) in enumerate(text) if n == name]
    if len(hits) != 1:
        return None
    start = text[hits[0]][0]
    stop = next((a for a, _ in text[hits[0] + 1:] if a > start), None)
    if stop is None:
        return None
    base, size = _image(path)

    def addr(m):
        v = int(m.group(0), 16)
        return "ADDR" if base <= v < base + size else m.group(0)

    res = []
    for _, mn, ops in _instructions(path, (f"--start-address=0x{start:x}",
                                           f"--stop-address=0x{stop:x}")):
        ops = re.sub(r"\b[0-9a-f]{8} <", "<", ops)
        ops = re.sub(r"\b0x[0-9a-f]{7,8}\b", addr, ops)
        res.append(f"{mn} {ops}")
    return res


def test_the_release_dll_runs_each_candidates_code():
    _need_dll()
    ran = 0
    for cand, (path, md5, funcs) in CAND_DLLS.items():
        if not path.exists():
            continue                 # said below if none was there
        assert hashlib.md5(path.read_bytes()).hexdigest().startswith(md5), path.name
        for fn in funcs:
            mine, theirs = _function(DLL, fn), _function(path, fn)
            assert mine is not None and theirs is not None, f"{fn}: not one symbol in both DLLs"
            assert len(mine) > 30, f"{fn}: {len(mine)} instructions - not read"
            assert mine == theirs, f"{fn}: not {cand}'s machine code ({path.name})"
            ran += 1
    if not ran:
        pytest.skip("no candidate DLL is in its evidence folder - NOT compared")


def test_the_function_comparison_sees_what_0_1_105_changed():
    _need_dll()
    old = _need_104()
    for fn in CHANGED_FROM_104:
        mine, theirs = _function(DLL, fn), _function(old, fn)
        assert mine is not None and theirs is not None, fn
        assert mine != theirs, f"{fn} reads the same in 0.1.104: the comparison sees nothing"


def test_the_evidence_folder_holds_what_its_md5sums_say():
    sums = DLL.parent / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1221/icd0105/MD5SUMS absent - NOT checked")
    n, named = 0, set()
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        name = name.strip()
        named.add(name)
        if name.endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        p = DLL.parent / name
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        n += 1
    assert DLL.name in named, "MD5SUMS does not name the release DLL"
    if not n:
        pytest.skip("perf_1221/icd0105: no file MD5SUMS names is in this checkout "
                    "(the DLL lives on the dev host only) - NOT checked")
