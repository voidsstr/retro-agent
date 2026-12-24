"""The mutation check of tests/python/test_icd_0108_int_source.py (clean-room lane, 2026-12-24): every test
must fail on at least one deliberate mutant, and every mutant must make at least one test fail. A skip
is not a kill. Output: py_mutants_0108.txt beside this file.

  - G1-G5: git's answers (_parents, _merge_base, _blob, _changed, _is_ancestor) edited;
  - W1-W11: the fork's text at the merge (15a6742) edited through fork_source_support.show (and
    export_tree, for the FXT1 harness's tree): what every test and every reused harness reads;
  - P1-P3: a pin in a copy of tests/native edited;
  - L1-L3: the measured context layout of the merge replaced (the I4 fields moved, the size grown;
    0.1.106's layout; two NV members of one size swapped, the size kept);
  - B1-B7: the DLL replaced (S5's), or a copy patched with its md5 and size made the copy's own (an
    import renamed, an export renamed, the tag replaced, one SSE1 movss made the SSE2 movsd, one fldcw
    made an fnstcw); B6: the reference finder answering 0.1.106's DLL for S5's;
  - V1-V12: the Wine evidence (logs/wine) edited, in a copy of the evidence folder;
  - D1-D9: the DOOM 3 evidence (logs/d3) edited, in a copy;
  - M0-M5: MD5SUMS: a control copy of the folder (its own MD5SUMS; any file the test names that is not
    written yet - this log, the test log, the final key scan - is a placeholder there) passes; M1-M5 edit
    that copy and run the MD5SUMS test alone.
Every test but the MD5SUMS one runs against each mutant. The harness results are cached by the source
they were built from, so a mutant that changes no source reuses them; one that does is rebuilt.
Usage: python3 py_mutants_0108.py <scratch dir>   (not under -I: pytest is a user-site install here)"""
import hashlib
import importlib.util
import inspect
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WT = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108")
sys.path.insert(0, str(WT / "tests" / "python"))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("t0108", WT / "tests/python/test_icd_0108_int_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
fss, lbr = t.fss, t.lbr
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(OUT / "tmp")
os.makedirs(tempfile.tempdir, exist_ok=True)
G, INT, S5R, CAND, BASE = t.GLIDE, t.INT, t.S5R, t.CAND, t.BASE
MD5T = "test_int_the_evidence_folder_holds_what_its_md5sums_say"
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_int_") and n != MD5T]
assert len(TESTS) == 14, [f.__name__ for f in TESTS]
_n = [0]


def _tmp():
    _n[0] += 1
    d = OUT / f"run{_n[0]:03d}"
    d.mkdir()
    return d


WHY = {}   # the first line of each failure's message, by (mutant number, test): what fired


def _why(e):
    """the test file's line that failed (its text), and the message when there is one"""
    import traceback
    fr = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == t.__file__]
    where = f"line {fr[-1].lineno}: {fr[-1].line.strip()[:110]}" if fr else "(outside the test file)"
    msg = (str(e).strip().splitlines() or [""])[0]
    return f"{type(e).__name__} at {where}" + (f" -> {msg[:110]}" if msg else "")


def run(tests=TESTS):
    fails, skips = [], []
    for f in tests:
        kw = {"tmp_path": _tmp()} if "tmp_path" in inspect.signature(f).parameters else {}
        try:
            f(**kw)
        except t.pytest.skip.Exception as e:
            skips.append(f"{f.__name__} ({e})")
        except Exception as e:
            fails.append(f.__name__)
            WHY[(_n[0], f.__name__)] = _why(e)
    return fails, skips


base, skips = run()
print(f"unmutated: failing {base}, skipped {skips}", flush=True)
assert base == [] and skips == [], "the unmutated tests must pass, none skipped"
log, killed, n = [f"unmutated: the {len(TESTS)} tests pass, none skipped"], 0, 0
per = {f.__name__: [] for f in TESTS + [getattr(t, MD5T)]}


def record(tag, name, fails, sk=(), control=False):
    global n, killed
    if control:
        log.append(f"{tag} {name}: {'passed as it must' if not fails else 'KILLED - A CONTROL MUST PASS'}"
                   + (f" ({', '.join(fails)})" if fails else "") + (f" [skipped: {'; '.join(sk)}]" if sk else ""))
        print(log[-1], flush=True)
        WHY.clear()
        return
    n += 1
    killed += bool(fails)
    for f in fails:
        per[f].append(tag)
    log.append(f"{tag} {name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))
    for f in fails:
        w = [v for (k, fn), v in WHY.items() if fn == f]
        if w:
            log.append(f"    {f}: {w[-1]}")
    WHY.clear()
    print("\n".join(log[-1 - len(fails):]) if fails else log[-1], flush=True)


def patched(obj, **kv):
    """apply attribute patches, run every test, restore"""
    old = {k: getattr(obj, k) for k in kv}
    for k, v in kv.items():
        setattr(obj, k, v)
    try:
        return run()
    finally:
        for k, v in old.items():
            setattr(obj, k, v)


# ---- G: git's answers ----
WGL = f"{G}/fxwgl.c"
real = {k: getattr(t, k) for k in ("_parents", "_merge_base", "_blob", "_changed", "_is_ancestor")}
record("G1", "the merge's parents in the other order (0.1.106 first)",
       *patched(t, _parents=lambda ref: real["_parents"](ref)[::-1] if ref == INT else real["_parents"](ref)))
record("G2", "the merge base 0.1.106-quality's (455aae9), not 0.1.105's",
       *patched(t, _merge_base=lambda a, b: t.Q if {a, b} == {S5R, CAND} else real["_merge_base"](a, b)))
record("G3", "a 0.1.106-only path (fxwgl.c) taken from S5 in the merge",
       *patched(t, _blob=lambda ref, p: real["_blob"](S5R if (ref == INT and p == WGL) else ref, p)))
record("G4", "one more path changed in the merge than either line changed",
       *patched(t, _changed=lambda a, b: real["_changed"](a, b) | ({"src/mesa/main/stray.c"} if (a, b) == (BASE, INT) else set())))
record("G5", "S5 already holding 0.1.106-quality (455aae9 an ancestor of 30e2152)",
       *patched(t, _is_ancestor=lambda a, b: True if (a, b) == (t.Q, S5R) else real["_is_ancestor"](a, b)))

# ---- W: the fork's text at the merge ----
real_show, real_export = fss.show, fss.export_tree
c = t._clone()


def rep(old, new):
    """a text edit that must apply exactly once"""
    def f(txt):
        assert txt.count(old) == 1, (old[:70], txt.count(old))
        return txt.replace(old, new)
    return f


def edit(txt, old, new, what):
    assert txt.count(old) == 1, (what, old[:70], txt.count(old))
    return txt.replace(old, new)


def wrun(edits):
    """edits: (ref, path, fn text -> text, or a ref whose whole file replaces it). Every mutated text is
    made and checked to differ BEFORE a test runs, so a bad edit stops this script instead of reading
    as a kill"""
    want = {}
    for r, p, fn in edits:
        orig = real_show(c, r, p)
        new = real_show(c, fn, p) if isinstance(fn, str) else fn(orig)
        assert new != orig, ("the edit changes nothing", r[:8], p)
        want[(r, p)] = new

    def show(root, ref, path):
        if (ref, path) in want:
            return want[(ref, path)]
        return real_show(root, ref, path)

    def export_tree(root, ref, dest, paths):
        d = Path(real_export(root, ref, dest, paths))
        for (r, p), txt in want.items():
            if r == ref and p in paths and (d / p).is_file():
                (d / p).write_text(txt, encoding="latin-1")
        return d

    fss.show, fss.export_tree = show, export_tree
    try:
        return run()
    finally:
        fss.show, fss.export_tree = real_show, real_export


DD, SU, DT, AP, NR, ND, CP, FX = (f"{G}/fxdd.c", f"{G}/fxsetup.c", f"{G}/fxddtex.c", f"{G}/fxapi.c",
                                  f"{G}/fxnvratio.h", f"{G}/fxnvdraw.c", f"{G}/fxcaps.h",
                                  "src/mesa/main/texcompress_fxt1.c")
WGL = f"{G}/fxwgl.c"
su_int, su_s5 = real_show(c, INT, SU), real_show(c, S5R, SU)
WM = [
    ("W1", "the merge left on S5's build tag",
     [(INT, DD, rep('"[voodoo-cleanroom 0.1.108-int]"', '"[voodoo-cleanroom 0.1.107-nv10s5]"'))]),
    ("W2", "I4's rule reading unit 0's bias for every unit (fxSetupLodBiasRule)",
     [(INT, SU, rep("app_set ? ctx->Texture.Unit[unit].LodBias : 0.0f", "app_set ? ctx->Texture.Unit[0].LodBias : 0.0f"))]),
    ("W3", "I5 undone: S5's fx_sh_grColorCombineExt in the merge (the drop back inside the shadow block)",
     [(INT, SU, rep(lbr._func(su_int, "fx_sh_grColorCombineExt"), lbr._func(su_s5, "fx_sh_grColorCombineExt")))]),
    ("W4", "I10 undone: S5's fxwgl.c in the merge", [(INT, WGL, S5R)]),
    ("W5", "the FXT1 fetch-row fix undone: S5's texcompress_fxt1.c in the merge", [(INT, FX, S5R)]),
    ("W6", "GL_RENDERER changed (v0.62 -> v0.63 in fxapi.c's sprintf)",
     [(INT, AP, rep('"Mesa %s v0.62 %s%s"', '"Mesa %s v0.63 %s%s"'))]),
    ("W7", "the merge's fxnvratio.h not the pin (H0 from 16 samples)",
     [(INT, NR, rep("#define FXNVR_SAMPLES    32 ", "#define FXNVR_SAMPLES    16 "))]),
    ("W8", "0.1.106's fxcaps.h in the merge (the NV10 markers lost)", [(INT, CP, CAND)]),
    ("W9", "I8 undone at one site: fxDDTexImage2D reads FX_TRACE_TEX again",
     [(INT, DT, rep("if ((TDFX_DEBUG & VERBOSE_TEXTURE) || fx_trace_tex()) {",
                    'if ((TDFX_DEBUG & VERBOSE_TEXTURE) || getenv("FX_TRACE_TEX")) {'))]),
    ("W10", "an NV10 log line gone from fxnvDestroy (the ratio line printed, not logged)",
     [(INT, ND, rep('rgl_log("nv10 ratio: P4 render starts', 'fprintf(stderr, "nv10 ratio: P4 render starts'))]),
    ("W11", "a common pin's file edited in the merge only (fxdoom3.h, one trailing newline more)",
     [(INT, f"{G}/fxdoom3.h", lambda s: s + "\n")]),
]
for tag, name, edits in WM:
    record(tag, name, *wrun(edits))

# ---- P: the pins ----
NAT = OUT / "native"
shutil.copytree(t.NATIVE, NAT)


def prun(name, old, new, fn=None):
    p = NAT / name
    keep = p.read_bytes()
    txt = keep.decode("latin-1")
    now = fn(txt) if fn else edit(txt, old, new, name)
    assert now != txt, (name, "the edit changes nothing")
    p.write_bytes(now.encode("latin-1"))
    try:
        return patched(t, NATIVE=NAT)
    finally:
        p.write_bytes(keep)


record("P1", "fxnvspec_pin.h a stale copy (one byte)", *prun("fxnvspec_pin.h", None, None, fn=lambda s: s[:-2] + " \n"))
pin_lbx = (t.NATIVE / "fxlbexit_pin.h").read_text()
part2 = t.lbx.pin_part(pin_lbx, 2)
record("P2", "fxlbexit_pin.h's 0.1.106 setup text edited (the idle mark dropped)",
       *prun("fxlbexit_pin.h", None, None,
             fn=lambda s: s.replace(part2, edit(part2, "fxShadow.sh_lbidle[tmu] = fxMesa;", ";", "part2"))))
record("P3", "fxt1e_pin.h's encoder block edited", *prun("fxt1e_pin.h", "fxt1e_encode_block", "fxt1e_encode_blocks"))

# ---- L: the measured layout ----
tool = t._layout_tool()
real_layout = t._layout
work = OUT / "lay"
dest = tool.export(c, INT, work / "mut")
fp = dest / tool.FXDRV
txt = fp.read_text(encoding="latin-1")
decl = re.compile(r"(?m)^   GLboolean (lodBiasSet\[2\]|lodBiasWritten);\n")
assert len(decl.findall(txt)) == 2
txt = decl.sub("", txt)
anchor = "   GLboolean haveGlobalPaletteTexture;\n"
txt = edit(txt, anchor, anchor + "   GLboolean lodBiasSet[2];\n   GLboolean lodBiasWritten;\n", "fxdrv.h")
fp.write_text(txt, encoding="latin-1")
moved = tool.measure(dest)
record("L1", "the I4 fields after haveGlobalPaletteTexture in the merge (0.1.106-quality's placement)",
       *patched(t, _layout=lambda ref: moved if ref == INT else real_layout(ref)))
record("L2", "the merge's context measured as 0.1.106's (no NV10 members)",
       *patched(t, _layout=lambda ref: real_layout(CAND) if ref == INT else real_layout(ref)))
dest3 = tool.export(c, INT, work / "swap")
fp3 = dest3 / tool.FXDRV
txt3 = fp3.read_text(encoding="latin-1")
a3, b3 = "   struct fxnvm_ctx *nvm;\n", "   GLuint d3palDot3Key;\n"
txt3 = edit(edit(txt3, a3, "@A3@", "fxdrv.h"), b3, a3, "fxdrv.h").replace("@A3@", b3)
fp3.write_text(txt3, encoding="latin-1")
swapped = tool.measure(dest3)
assert swapped["sizeof"] == 2968 and swapped != real_layout(INT)
record("L3", "two NV members of one size swapped in the merge (nvm and d3palDot3Key: the size kept, two offsets moved)",
       *patched(t, _layout=lambda ref: swapped if ref == INT else real_layout(ref)))

# ---- B: the DLL ----
data = t.DLL.read_bytes()
d5 = t._ref_dll(t.DLL5, t.DLL5_MD5)
d106 = t._ref_dll(t.DLL106, t.DLL106_MD5)
assert d5 and d106


def bcopy(tag, patch):
    b = bytearray(data)
    patch(b)
    p = OUT / f"{tag}_{t.DLL.name}"
    p.write_bytes(bytes(b))
    return p, hashlib.md5(bytes(b)).hexdigest(), len(b)


def brun(p, md5, size):
    return patched(t, DLL=p, DLL_MD5=md5, DLL_SIZE=size)


record("B1", "the DLL replaced by S5's f4cc1a6b", *patched(t, DLL=d5))


def b_import(b):
    old = b"\x01\x00_grAADrawTriangle@24\x00"
    i = bytes(b).index(old)
    assert bytes(b).count(old) == 1
    b[i + 2:i + 2 + len(old) - 2] = b"_grAADrawTrianglf@24\x00"


def b_export(b):
    for name in sorted(t.nv._exports(t.DLL)):
        k = b"\x00" + name.encode() + b"\x00"
        if bytes(b).count(k) == 1 and len(name) > 4:
            i = bytes(b).index(k) + len(name)       # the name's last character
            b[i] = ord("Q") if b[i] != ord("Q") else ord("R")
            return
    raise AssertionError("no export name occurs once")


def b_tag(b):
    old = b"[voodoo-cleanroom 0.1.108-int]"
    assert bytes(b).count(old) == 1
    i = bytes(b).index(old)
    new = b"[voodoo-cleanroom 0.1.106]"
    b[i:i + len(old)] = new + b"\x00" * (len(old) - len(new))


hdr = subprocess.run([t.MOBJDUMP, "-h", str(t.DLL)], capture_output=True, text=True, check=True).stdout
m = re.search(r"\.text\s+[0-9a-f]+\s+([0-9a-f]+)\s+[0-9a-f]+\s+([0-9a-f]+)", hdr)
TVMA, TOFF = int(m.group(1), 16), int(m.group(2), 16)
funcs = t._disasm(t.DLL)


def first(mn):
    for f in sorted(funcs):
        for a, x, ops in funcs[f]:
            if x == mn:
                return f, a, ops
    raise AssertionError(mn)


def b_sse2(b):
    f, a, ops = first("movss")
    o = a - TVMA + TOFF
    assert b[o] == 0xF3 and b[o + 1] == 0x0F and b[o + 2] in (0x10, 0x11), (f, hex(a), bytes(b[o:o + 4]))
    b[o] = 0xF2                                    # movss -> movsd (SSE2)


def b_fpctl(b):
    f, a, ops = first("fldcw")
    o = a - TVMA + TOFF
    assert b[o] == 0xD9 and (b[o + 1] >> 3) & 7 == 5, (f, hex(a), bytes(b[o:o + 3]))
    b[o + 1] = (b[o + 1] & ~0x38) | (7 << 3)      # fldcw m16 -> fnstcw m16


for tag, name, patch, check in (
        ("B2", "one import renamed (_grAADrawTriangle@24)", b_import,
         lambda p: t._named_imports(p) != t._named_imports(t.DLL)),
        ("B3", "one export renamed", b_export, lambda p: t.nv._exports(p) != t.nv._exports(t.DLL)),
        ("B4", "the tag replaced by 0.1.106's", b_tag, lambda p: b"0.1.108-int]" not in p.read_bytes()),
        ("B5", "one SSE1 movss made the SSE2 movsd", b_sse2,
         lambda p: any(x == "movsd" for v in t._disasm(p).values() for _, x, _o in v)),
        ("B7", "one fldcw made an fnstcw", b_fpctl,
         lambda p: sum(t._fpctl(t._disasm(p)).values()) == 603)):
    p, md5, size = bcopy(tag, patch)
    assert check(p), (tag, "the patch did not take")
    record(tag, name, *brun(p, md5, size))
record("B6", "the reference finder answering 0.1.106's DLL for S5's",
       *patched(t, _ref_dll=lambda name, md5: d106))

# ---- V, D: the evidence, in a copy ----
real_evid = t.EVID


def ecopy(tag):
    d = OUT / f"evid_{tag}"
    shutil.copytree(real_evid, d, ignore=shutil.ignore_patterns("*.dll"))
    return d


def erun(tag, rel, fn):
    d = ecopy(tag)
    p = d / rel
    was = p.read_text(encoding="latin-1")
    now = fn(was)
    assert now != was, (tag, "the edit changes nothing")
    p.write_text(now, encoding="latin-1")
    return patched(t, EVID=d)


def sub1(old, new):
    return lambda s: edit(s, old, new, old[:40])


arms = (real_evid / "logs/wine/arms_md5.txt").read_text()
u1 = re.search(r"(?m)^R1/s4h/u1 .*$", arms).group(0)
u5 = re.search(r"(?m)^R4/s5/u5 .*$", arms).group(0)
r1u3 = re.search(r"(?m)^R1/s4h/u3 .*$", arms).group(0)
r8r5 = re.search(r"(?m)^R8/s5/r5 .*$", arms).group(0)
r1r5 = re.search(r"(?m)^R1/s5/r5 .*$", arms).group(0)
V = [
    ("V1", "R1 s4h/u1's dump differs from S5's", "logs/wine/arms_md5.txt",
     sub1(u1, re.sub(r"dump ([0-9a-f])", lambda m: "dump " + ("0" if m.group(1) != "0" else "1"), u1))),
    ("V2", "one of R1's checkers FAIL", "logs/wine/R1.log", lambda s: s.replace("RESULT: PASS", "RESULT: FAIL", 1)),
    ("V3", "0.1.106's unset s5/u5 output differs from the merge's", "logs/wine/arms_md5.txt",
     sub1(u5, re.sub(r"out-without-ICD ([0-9a-f])", lambda m: "out-without-ICD " + ("0" if m.group(1) != "0" else "1"), u5))),
    ("V4", "the merge's unset extension string not 0.1.106's (R1 u3)", "logs/wine/extstr.txt",
     lambda s: re.sub(r"(?m)^(R1/s4h +u3 +)2717a965", r"\g<1>2717a966", s)),
    ("V5", "one log delta not S5's", "logs/wine/logdelta.txt", lambda s: s.replace("rc=0", "rc=1", 1)),
    ("V6", "0.1.105's tnlreuse verdict different from the merge's", "logs/wine/R7.log",
     lambda s: s.replace("d3skip: cube_dropped=0", "d3skip: cube_dropped=1")),
    ("V7", "cmp_R1_R2.txt without its verdict", "logs/wine/cmp_R1_R2.txt",
     lambda s: s.replace("armcmp: every out and dump EQUAL", "armcmp: 1 dump DIFFERS")),
    ("V8", "an arm of R1 run on S5's DLL (its ICD line names 0.1.107-nv10s5)", "logs/wine/arms_md5.txt",
     sub1(r1u3, r1u3.replace("tag 0.1.108-int", "tag 0.1.107-nv10s5"))),
    ("V9", "0.1.106 passing a checker under all 42 arms (R8)", "logs/wine/R8.log",
     lambda s: s.replace("RESULT: FAIL", "RESULT: PASS", 1)),
    ("V10", "0.1.106's s5/r5 (ratio) recording the merge's draws (R8)", "logs/wine/arms_md5.txt",
     sub1(r8r5, r8r5.replace(r8r5.split()[4], r1r5.split()[4]))),
    ("V11", "the merge differing from 0.1.106 in an unset arm (cmp_R1_R8)", "logs/wine/cmp_R1_R8.txt",
     sub1("s5/u5: out EQUAL", "s5/u5: out DIFFER")),
    ("V12", "0.1.106 advertising GL_NV_register_combiners under RETROGL_NV10=flat (R8 f3)",
     "logs/wine/extstr.txt",
     lambda s: re.sub(r"(?m)^(R8/s4h +f3 +)2717a965da2ffc202cc8659e4508babc 1441$",
                      r"\g<1>a1b07cafb9d5981dc112b5401ed5a40e 1466", s)),
]
for tag, name, rel, fn in V:
    record(tag, name, *erun(tag, rel, fn))


def jedit(fn):
    import json

    def f(s):
        j = json.loads(s)
        fn(j)
        return json.dumps(j)
    return f


D = [
    ("D1", "S5's checker failing run 1", "logs/d3/run1_check.json", jedit(lambda j: j.update({"pass": False}))),
    ("D2", "run 1 on S5's DLL", "logs/d3/run1_run.txt",
     lambda s: s.replace(f"opengl32.dll in the tree {t.DLL_MD5}", f"opengl32.dll in the tree {t.DLL5_MD5}")),
    ("D3", "S4's checker passing run 1 (the old value lost)", "logs/d3/run1_s4checker.json",
     jedit(lambda j: j.update({"pass": True, "failed": []}))),
    ("D4", "run 1's decisions outside the run-to-run variance (5,000 more calls)", "logs/d3/run1_check.json",
     jedit(lambda j: j["s5"]["ratio_line"].update(calls=j["s5"]["ratio_line"]["calls"] + 5000))),
    ("D5", "a LOD-bias line in run 1's retrogl.log", "logs/d3/run1_retrogl.log",
     lambda s: s + "lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT 0.5 on unit 0 - ...\n"),
    ("D6", "an unredacted GUID in run 1's qconsole", "logs/d3/run1_qconsole.log",
     lambda s: s + "guid set to MUTANT-not-a-real-guid\n"),
    ("D7", "run 2 in the ratio mode", "logs/d3/run2_check.json", jedit(lambda j: j["header"].update(mode="ratio"))),
    ("D8", "a key-scan hit in run 1's trace", "logs/d3/keyscan_trace.txt",
     lambda s: s.replace("files 5, with a hit 0", "files 5, with a hit 1")),
    ("D9", "GL_RENDERER changed in run 1's qconsole", "logs/d3/run1_qconsole.log",
     lambda s: s.replace("GL_RENDERER: Mesa Glide v0.62 Voodoo5 (tm)", "GL_RENDERER: Mesa Glide v0.62 Voodoo5 (tm) SLI")),
]
for tag, name, rel, fn in D:
    record(tag, name, *erun(tag, rel, fn))

# ---- M: MD5SUMS ----
MT = getattr(t, MD5T)


def write_sums(d):
    lines = []
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.name != "MD5SUMS" and not p.name.endswith(".dll"):
            lines.append(f"{hashlib.md5(p.read_bytes()).hexdigest()}  {p.relative_to(d)}")
    (d / "MD5SUMS").write_text("\n".join(lines) + "\n")


ctl = ecopy("M0")
for rel in t.INTEVID:
    p = ctl / rel
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("placeholder for the mutation run's control (with a hit 0)\n" if rel == "logs/keyscan.txt"
                     else "placeholder for the mutation run's control\n")
write_sums(ctl)
old_evid = t.EVID
t.EVID = ctl
try:
    fails, sk = [], []
    try:
        MT()
    except t.pytest.skip.Exception as e:
        sk.append(f"{MT.__name__} ({e})")
    except Exception:
        fails.append(MT.__name__)
finally:
    t.EVID = old_evid
record("M0", "control: a copy of the folder with its own MD5SUMS", fails, sk, control=True)
assert not fails and not sk


def mrun(tag, fn):
    d = OUT / f"evid_{tag}"
    shutil.copytree(ctl, d)
    fn(d)
    t.EVID = d
    try:
        try:
            MT()
            return [], []
        except t.pytest.skip.Exception as e:
            return [], [f"{MT.__name__} ({e})"]
        except Exception as e:
            WHY[(0, MT.__name__)] = _why(e)
            return [MT.__name__], []
    finally:
        t.EVID = old_evid


def m1(d):
    p = d / "MD5SUMS"
    p.write_text("".join(ln + "\n" for ln in p.read_text().splitlines() if not ln.endswith("  README.md")))


def m2(d):
    (d / "logs/wine/R1.log").write_text((d / "logs/wine/R1.log").read_text() + "changed after MD5SUMS\n")


def m3(d):
    (d / t.DLL.name).write_bytes(b"MZ not a DLL")
    lines = (d / "MD5SUMS").read_text()
    (d / "MD5SUMS").write_text(lines + f"{hashlib.md5(b'MZ not a DLL').hexdigest()}  {t.DLL.name}\n")


def m4(d):
    (d / ".gitignore").write_text("*.dll\n*.txt\n")
    write_sums(d)


def m5(d):
    (d / "logs/keyscan.txt").write_text("runs used 2 of 4, windows 14\nfiles 60, with a hit 1\n")
    write_sums(d)


for tag, name, fn in (("M1", "MD5SUMS without README.md", m1), ("M2", "a Wine log changed after MD5SUMS", m2),
                      ("M3", "MD5SUMS listing a DLL", m3), ("M4", "the .gitignore ignoring more than the DLL", m4),
                      ("M5", "the final key scan with a hit (MD5SUMS rewritten to match)", m5)):
    f, s = mrun(tag, fn)
    record(tag, name, f, s)

log.append(f"TOTAL {n} mutants, {killed} killed")
log.append(f"per test ({len(per)}): the mutants each one fails under")
for k in sorted(per):
    log.append(f"  {k}: {len(per[k])} ({', '.join(per[k])})")
none = [k for k in per if not per[k]]
log.append(f"tests no mutant fails: {len(none)}" + (f" {none}" if none else ""))
Path(__file__).with_suffix(".txt").write_text("\n".join(log) + "\n")
print("\n".join(log[-(len(per) + 3):]))
assert killed == n and not none
