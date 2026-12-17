"""voodoo-cleanroom ICD 0.1.94: what the INTEGRATION of its four tracks must keep
true (fork retro3dfx-gl branch retro3dfx-094 = retro3dfx-093-fixes2 +
retro3dfx-094-reuse + retro3dfx-094-palette + retro3dfx-094-cube).

Each track's own tests check its own change. These check what only the merge
can break, each found while merging:

  - every reason fxd3_classify gives for dropping a draw (fxMesa->d3why) has its
    OWN code, and fxRunPipeline's skip block counts each in its OWN counter - the
    one its name says (SKIP_COUNTERS). The auditfix and cube tracks both took
    reason 4 (a DOT3 state fxd3_state_served refuses / FXD3_WHY_CF_NOTREADY):
    merged textually, the first branch of the skip block that tests 4 took both,
    so one reason was counted as the other and the totals line lied. The merge
    gave auditfix's reason its own code, FXD3_WHY_D3_UNSERVED (7).
  - every rgl_log line still has one argument per conversion. Three tracks
    added counters to the same "doom3 totals" line (22 %lu, 22 arguments after
    the merge); a shifted %lu prints the wrong counter under the wrong name and
    nothing notices. fxrlog.h now declares rgl_log / rgl_sync printf-checked, so
    the compiler checks every call; these tests run that check with the
    retail build's compiler (i686 mingw, -Werror=format) and, compiler-free, a
    conversion count of every rgl_log call in the driver.
  - [0.1.94 review] ... and every LABEL of the totals lines the .124 plan reads
    ("doom3 totals", "cubeface totals") prints its own counter (DOOM3_TOTALS,
    CUBEFACE_TOTALS). The counts and the compiler cannot see two counters of
    the same type trading places - fxcm_freed printed as "cube draw(s)
    dropped", RETROGL_DOT3=skip drops counted as "normal map not paletted" -
    and the review showed both mutations passing every test.

Each check is shown to FAIL on the defect it guards (run on a mutated copy of
the merged source in each test).

WHICH TREE (0.1.94 review): this checkout's own fork clone when it has one,
else the shared clone - chosen by EXISTENCE only, never by what the tree
contains, so a worktree's own defect is never checked against another tree.
The checks that are 0.1.94's own run when that clone's git HISTORY is at or
after the integration (icd_fork_history INTEGRATION_094, 43b2e84) and skip
loudly before it; until the review they asked for FXD3_WHY_D3_UNSERVED - the
name the first check guards - so losing it skipped every check here (the
format checks too) or ran them on the shared clone. The conversion scan of
every rgl_log call needs no release and always runs on the chosen clone.
Skips loudly when there is no clone, or - the mingw check only - when the
cross compiler is missing.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import icd_fork_history as ifh  # noqa: E402

ROOT = HERE.parents[1]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
MINGW = "i686-w64-mingw32-gcc"


def _clone():
    """the glide directory of this checkout's fork clone, else the shared one: the
    first that EXISTS - never another tree while this checkout has its own"""
    d = next((p for p in CANDIDATES if (p / "fxdrv.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone - the merge and log-format checks did NOT run")
    return d


def _glide_dir():
    """_clone(), for the checks that are 0.1.94's own: only when that clone's git
    history is at or after the integration (never judged by the code under test)"""
    d = _clone()
    state = ifh.at_or_after(d, ifh.INTEGRATION_094)
    if not state:
        pytest.skip(f"{d}: {'history unreadable' if state is None else 'before'} "
                    f"{ifh.INTEGRATION_094['name']} - the 0.1.94 merge checks did NOT run")
    return d


def _code(src):
    """src without its comments"""
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", src, flags=re.S))


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


# ---------------------------------------------------------------------------
# 1. the drop reasons
# ---------------------------------------------------------------------------

# [0.1.94 review] each reason (the literal or FXD3_WHY_* name fxd3_classify /
# fxCheckIsInHardware give) and the counter the doom3/cubeface totals name it by
SKIP_COUNTERS = {"1": "fxd3_skipped",                  # RETROGL_DOT3=skip
                 "2": "fxd3_nopal",                    # DOT3 on an unpaletted normal map
                 "FXD3_WHY_D3_UNSERVED": "fxd3_unserved",
                 "FXD3_WHY_CF_NOTREADY": "fxcf_notready",
                 "FXD3_WHY_CF_SOFT": "fxcf_soft",
                 "FXD3_WHY_CF_PALETTE": "fxcf_paletted"}


def check_skip_reasons(drv, dd, tris):
    """drv/dd/tris = the text of the headers (fxdrv.h, fxdoom3.h, fxcube.h), fxdd.c,
    fxtris.c. Raises AssertionError unless every drop reason has its own code and
    its own counter - the one SKIP_COUNTERS names."""
    drv, dd, tris = _code(drv), _code(dd), _code(tris)
    named = {m.group(1): int(m.group(2))
             for m in re.finditer(r"#define\s+(FXD3_WHY_\w+)\s+(\d+)", drv)}
    assert named, "no FXD3_WHY_* code in the headers"

    def value(tok):
        return int(tok) if tok.isdigit() else named[tok]

    classify = _func_body(dd, "fxd3_classify")
    set_at = re.findall(r"\*why\s*=\s*(\w+)\s*;", classify)
    set_at += re.findall(r"fxMesa->d3why\s*=\s*(FXD3_WHY_\w+|\d+)\s*;", tris)
    reasons = sorted({t for t in set_at if t != "0"})
    assert set(named) <= set(reasons), \
        f"a defined reason is never given: {sorted(set(named) - set(reasons))}"
    by_value = {}
    for t in reasons:
        by_value.setdefault(value(t), []).append(t)
    shared = {v: ts for v, ts in by_value.items() if len(ts) > 1}
    assert not shared, f"two drop reasons share a d3why code (one is counted as the other): {shared}"

    run = _func_body(tris, "fxRunPipeline")
    i = run.index("if (fxMesa->d3state == FXD3S_SKIP && !fxMesa->fallback)")
    block = run[i:run.index("return;", i)]
    chain = re.findall(r"if\s*\(\s*fxMesa->d3why\s*==\s*(\w+)\s*\)\s*(\w+)\+\+\s*;", block)
    tail = re.search(r"else\s+(\w+)\+\+\s*;\s*$", block)
    assert tail, "the skip block's final else (the cube draws dropped) is gone"
    tested = [value(t) for t, _ in chain]
    assert len(set(tested)) == len(tested), f"a d3why code is tested twice: {chain}"
    counters = [c for _, c in chain] + [tail.group(1)]
    assert len(set(counters)) == len(counters), f"two reasons share a counter: {counters}"
    untested = sorted(v for v in by_value if v not in tested)
    assert untested == [3], \
        f"every reason but 3 (any other cube/DOT3 use: {tail.group(1)}) needs its own branch; " \
        f"left to the final else: {untested}"
    assert tail.group(1) == "fxcm_skipped"
    # [0.1.94 review] ... and each reason's counter is the one its name says
    got = {value(t): c for t, c in chain}
    want = {value(t): c for t, c in SKIP_COUNTERS.items()}
    assert got == want, f"a drop reason is counted in another reason's counter: {got} != {want}"
    # reasons 1 and 2 are literals: pinned where they are SET, too
    assert re.search(r"if \(fxd3_mode_cur == FXD3_SKIP\)\s*\{\s*\*why = 1;\s*return FXD3S_SKIP;",
                     classify), "reason 1 is RETROGL_DOT3=skip"
    assert re.search(r"return FXD3S_DOT3V;\s*\*why = 2;\s*return FXD3S_SKIP;", classify), \
        "reason 2 is a DOT3 draw whose normal map is not paletted (outside the vertex mode)"


def _skip_sources(d):
    hdr = "\n".join((d / n).read_text(errors="replace") for n in ("fxdrv.h", "fxdoom3.h", "fxcube.h")
                    if (d / n).is_file())
    return (hdr,) + tuple((d / n).read_text(errors="replace") for n in ("fxdd.c", "fxtris.c"))


def test_every_drop_reason_has_its_own_code_and_its_own_counter():
    check_skip_reasons(*_skip_sources(_glide_dir()))


def test_the_reason_check_fails_on_the_textual_merge():
    """The merge as git made it: auditfix's `*why = 4` beside the cube's
    FXD3_WHY_CF_NOTREADY 4 - and the skip block that tested 4 for auditfix
    before the cube's branch. Both must fail the check."""
    drv, dd, tris = _skip_sources(_glide_dir())
    assert "*why = FXD3_WHY_D3_UNSERVED;" in dd
    # as git merged it: auditfix's literal 4, no name, tested as 4
    with pytest.raises(AssertionError, match="share a d3why code"):
        check_skip_reasons(re.sub(r"#define\s+FXD3_WHY_D3_UNSERVED\s+\d+", "", drv),
                           dd.replace("*why = FXD3_WHY_D3_UNSERVED;", "*why = 4;"),
                           tris.replace("fxMesa->d3why == FXD3_WHY_D3_UNSERVED", "fxMesa->d3why == 4"))
    # the name kept, its value the cube's
    with pytest.raises(AssertionError, match="share a d3why code"):
        check_skip_reasons(re.sub(r"(#define\s+FXD3_WHY_D3_UNSERVED\s+)\d+", r"\g<1>4", drv), dd, tris)
    # a reason the skip block forgets falls into the final else (counted as a cube draw)
    i = tris.index("else if (fxMesa->d3why == FXD3_WHY_CF_PALETTE)")
    j = tris.index(";", i) + 1
    with pytest.raises(AssertionError, match="left to the final else"):
        check_skip_reasons(drv, dd, tris[:i] + tris[j:])


def test_the_reason_check_fails_on_two_reasons_trading_counters():
    """[0.1.94 review] A merge that pairs a reason with ANOTHER reason's counter
    keeps every code and every counter distinct - only the pairing sees it:
    RETROGL_DOT3=skip drops counted as "normal map not paletted", and two cube
    reasons swapped. Also the literal reasons moved where they are set."""
    drv, dd, tris = _skip_sources(_glide_dir())
    old = ("if (fxMesa->d3why == 1)\n         fxd3_skipped++;\n      else if (fxMesa->d3why == 2)\n"
           "         fxd3_nopal++;")
    assert old in tris
    new = old.replace("fxd3_skipped", "@").replace("fxd3_nopal", "fxd3_skipped").replace("@", "fxd3_nopal")
    with pytest.raises(AssertionError, match="another reason's counter"):
        check_skip_reasons(drv, dd, tris.replace(old, new))
    soft = "fxMesa->d3why == FXD3_WHY_CF_SOFT)\n         fxcf_soft++;"
    pal = "fxMesa->d3why == FXD3_WHY_CF_PALETTE)\n         fxcf_paletted++;"
    assert soft in tris and pal in tris
    swapped = tris.replace(soft, "@1").replace(pal, soft.replace("fxcf_soft", "fxcf_paletted")) \
        .replace("@1", pal.replace("fxcf_paletted", "fxcf_soft"))
    with pytest.raises(AssertionError, match="another reason's counter"):
        check_skip_reasons(drv, dd, swapped)
    # the codes swapped where they are set (the skip block untouched)
    assert "*why = 1;" in dd and "*why = 2;" in dd
    with pytest.raises(AssertionError, match="reason 1 is RETROGL_DOT3=skip"):
        check_skip_reasons(drv, dd.replace("*why = 1;", "*why = @;").replace("*why = 2;", "*why = 1;")
                           .replace("*why = @;", "*why = 2;"), tris)


# ---------------------------------------------------------------------------
# 2. the log lines
# ---------------------------------------------------------------------------

def _call_args(src, start):
    """the top-level arguments of the call whose '(' is at src[start]"""
    args, cur, depth, i = [], [], 0, start
    while True:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == "\\" else 1
            cur.append(src[i:j + 1])
            i = j + 1
            continue
        if c == "(":
            depth += 1
            if depth > 1:
                cur.append(c)
        elif c == ")":
            depth -= 1
            if depth == 0:
                args.append("".join(cur).strip())
                return args
            cur.append(c)
        elif c == "," and depth == 1:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1


CONV = re.compile(r"%(%|[-+ #0]*(\*|\d+)?(\.(\*|\d+))?(hh|h|ll|l|L|I64|I32|j|z|t)?[diouxXeEfFgGaAcspn])")


def check_log_calls(src):
    """every rgl_log / rgl_sync call (and fxwgl.c's rgl_log_x / rgl_sync_x
    wrappers, which fxdd.c, fxddtex.c and fxcube.c log through) in src (a .c
    file) whose format is literal
    text: as many arguments as its conversions take. Returns how many calls
    were checked; raises AssertionError naming every one that is off."""
    src = _code(src)
    bad, checked = [], 0
    for m in re.finditer(r"\b(rgl_log|rgl_sync|rgl_log_x|rgl_sync_x)\s*\(", src):
        args = _call_args(src, m.end() - 1)
        fmt = args[0]
        if not re.fullmatch(r'(\s*"(?:[^"\\]|\\.)*")+\s*', fmt):
            continue                      # a computed format (none in the driver today)
        text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', fmt))
        want = 0
        for c in CONV.finditer(text):
            if c.group(1) == "%":
                continue
            want += 1 + (c.group(2) == "*") + (c.group(4) == "*")
        checked += 1
        if want != len(args) - 1:
            line = src.count("\n", 0, m.start()) + 1
            bad.append(f"line {line}: {want} conversion(s), {len(args) - 1} argument(s): {text[:70]!r}")
    assert not bad, "rgl_log calls whose arguments do not match their format:\n" + "\n".join(bad)
    return checked


def test_every_log_call_has_one_argument_per_conversion():
    """No release needed: every rgl_log call of the chosen clone, whatever its
    history (0 mismatches on 0.1.93 r10 26d6ee5 as on 0.1.94)."""
    d = _clone()
    total = 0
    for p in sorted(d.glob("*.c")):
        total += check_log_calls(p.read_text(errors="replace"))
    assert total >= 100, f"only {total} rgl_log calls found - the scan is not reading the driver"


def test_the_doom3_totals_line_carries_its_22_counters():
    api = _func_body(_code((_glide_dir() / "fxapi.c").read_text(errors="replace")),
                     "fxMesaDestroyContext")
    i = api.index('"doom3 totals: ')
    args = _call_args(api, api.rindex("(", 0, i))
    assert len(args) - 1 == 22, f"the doom3 totals line carries {len(args) - 1} counters, 0.1.94 has 22"


# [0.1.94 review] each label of a totals line - its text with the conversion
# where its value goes - and the argument that must fill it
DOOM3_TOTALS = (
    ("DOT3 draws %lu", "fxd3_draws"),
    ("with %lu palette download(s)", "fxd3_pals"),
    ("%lu kept the last palette", "fxd3_noL"),
    ("%lu dropped by RETROGL_DOT3=skip", "fxd3_skipped"),
    ("%lu dropped (normal map not paletted", "fxd3_nopal"),
    ("%lu drawn with the per-vertex term alone", "fxd3_vonly"),
    ("%lu dropped (a unit-0 env", "fxd3_unserved"),
    ("%lu with a primary colour that is not white", "fxd3_tinted"),
    ("cube faces stored %lu", "fxcm_faces"),
    ("(%lu too large", "fxcm_big"),
    ("%lu given no texels", "fxcm_nulls"),
    ("classified %lu normalisation", "fxcm_kinds[1]"),
    ("/ %lu one colour", "fxcm_kinds[2]"),
    ("/ %lu per-vertex lookup", "fxcm_kinds[0]"),
    ("%lu cube object(s) freed", "fxcm_freed"),
    ("%lu cube draw(s) dropped", "fxcm_skipped"),
    ("%lu DOT3-state change(s)", "fxd3_resetups"),
    ("stencil draws %lu walked twice", "fxs2_draws"),
    ("(%lu point/line run(s)", "fxs2_prims"),
    ("%lu state(s) sent to software", "fxs2_soft"),
    ("in hardware: %lu state(s)", "fxzb_states"),
    ("%lu left to the per-triangle path", "fxzb_inexact"),
)
CUBEFACE_TOTALS = (
    ("RETROGL_CUBEMAP=face - %lu cube draw(s) drawn", "fxcf_draws"),
    ("(%lu in submission order", "fxcf_ordered"),
    ("order matters), %lu triangle(s)", "fxcf_tris"),
    ("%lu of them split along the face boundaries", "fxcf_split"),
    ("into %lu piece(s)", "fxcf_pieces"),
    ("%lu face texture switch(es)", "fxcf_switches"),
    ("%lu split batch(es) drawn LEQUAL", "fxcf_relaxed"),
    ("LEQUAL %d steps nearer", "FXCF_SPLIT_BIAS"),
    ("%lu split triangle(s) drawn whole first", "fxcf_primed"),
    ("%lu time(s) the bins were drawn early", "fxcf_early"),
    ("%lu face level(s) stored", "fxcf_levels"),
    ("%lu left stale", "fxcf_stale"),
    ("dropped: %lu draw(s) whose faces were not all stored", "fxcf_notready"),
    ("%lu flat/two-side-lit", "fxcf_noraster"),
    ("%lu needing software for another reason", "fxcf_soft"),
    ("%lu whose vertex layout did not", "fxcf_layout"),
    ("%lu of a paletted cube", "fxcf_paletted"),
    ("%lu point/line(s)", "fxcf_prims"),
    ("%lu triangle(s) without a face texture", "fxcf_lost"),
)


def check_totals_labels(api_src, prefix, table):
    """the totals line of fxMesaDestroyContext whose format starts with `prefix`:
    every label of `table` prints the argument the table gives it - once."""
    api = _func_body(_code(api_src), "fxMesaDestroyContext")
    i = api.index('"' + prefix)
    args = _call_args(api, api.rindex("(", 0, i))
    text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', args[0]))
    convs = [c for c in CONV.finditer(text) if c.group(1) != "%"]
    assert len(convs) == len(args) - 1 == len(table), \
        f"{prefix!r}: {len(convs)} conversion(s), {len(args) - 1} argument(s), {len(table)} label(s)"
    assert len({c for _, c in table}) == len(table), "a counter named twice in the table"
    filled, pos = [], 0
    for c, a in zip(convs, args[1:]):
        filled += [text[pos:c.start()], "{%s}" % a]
        pos = c.end()
    filled = "".join(filled + [text[pos:]])
    bad = []
    for label, ctr in table:
        conv = CONV.search(label)
        want = label[:conv.start()] + "{%s}" % ctr + label[conv.end():]
        if filled.count(want) != 1:
            bad.append(f"{label!r} -> {ctr}")
    assert not bad, f"{prefix!r} labels printing another counter:\n" + "\n".join(bad)


def test_every_totals_label_prints_its_own_counter():
    api = (_glide_dir() / "fxapi.c").read_text(errors="replace")
    check_totals_labels(api, "doom3 totals: ", DOOM3_TOTALS)
    check_totals_labels(api, "cubeface totals: ", CUBEFACE_TOTALS)


def test_the_label_check_fails_on_counters_trading_places():
    """[0.1.94 review] The two mutations the review ran (both passed every test
    then): cube objects freed printed as "cube draw(s) dropped", and the reverse;
    the too-large and NULL face counts swapped. And one in the cubeface line."""
    src = (_glide_dir() / "fxapi.c").read_text(errors="replace")
    assert "fxcm_freed, fxcm_skipped," in src
    with pytest.raises(AssertionError, match="cube draw"):
        check_totals_labels(src.replace("fxcm_freed, fxcm_skipped,", "fxcm_skipped, fxcm_freed,"),
                            "doom3 totals: ", DOOM3_TOTALS)
    assert "fxcm_faces, fxcm_big, fxcm_nulls," in src
    with pytest.raises(AssertionError, match="too large"):
        check_totals_labels(src.replace("fxcm_faces, fxcm_big, fxcm_nulls,",
                                        "fxcm_faces, fxcm_nulls, fxcm_big,"),
                            "doom3 totals: ", DOOM3_TOTALS)
    assert "fxcf_primed, fxcf_early, fxcf_levels," in src
    with pytest.raises(AssertionError, match="drawn early"):
        check_totals_labels(src.replace("fxcf_primed, fxcf_early, fxcf_levels,",
                                        "fxcf_primed, fxcf_levels, fxcf_early,"),
                            "cubeface totals: ", CUBEFACE_TOTALS)


def test_the_count_check_fails_on_a_shifted_totals_line():
    src = (_glide_dir() / "fxapi.c").read_text(errors="replace")
    assert "fxs2_draws, fxs2_prims, fxs2_soft, fxzb_states, fxzb_inexact);" in src
    with pytest.raises(AssertionError, match="22 conversion"):
        check_log_calls(src.replace("fxs2_draws, fxs2_prims, fxs2_soft, fxzb_states, fxzb_inexact);",
                                    "fxs2_draws, fxs2_soft, fxzb_states, fxzb_inexact);"))


def test_rgl_log_and_rgl_sync_are_printf_checked():
    d = _glide_dir()
    rl = (d / "fxrlog.h").read_text(errors="replace")
    for fn in ("rgl_log", "rgl_sync"):
        assert re.search(r"static void %s\(const char \*fmt, \.\.\.\)\s*__attribute__\(\(format\(printf, 1, 2\)\)\);"
                         % fn, rl), f"{fn} must be declared format(printf, 1, 2)"
    # every local declaration of fxwgl.c's wrappers carries it as well
    seen = 0
    for p in sorted(d.glob("*.c")):
        for m in re.finditer(r"(?m)^extern void (rgl_log_x|rgl_sync_x)\(const char \*fmt, \.\.\.\)([^;]*);",
                             p.read_text(errors="replace")):
            seen += 1
            assert "format(printf, 1, 2)" in m.group(2), f"{p.name}: {m.group(1)} is not printf-checked"
    assert seen >= 4, f"only {seen} wrapper declarations found"


def _checked_files(d):
    """the driver files whose log calls the compiler checks: those including
    fxrlog.h, and those declaring the printf-checked wrappers"""
    out = []
    for p in sorted(d.glob("*.c")):
        t = p.read_text(errors="replace")
        if '#include "fxrlog.h"' in t or re.search(r"(?m)^extern void rgl_(log|sync)_x\(.*format\(printf", t):
            out.append(p)
    return out


def _mingw_check(glide, src_path):
    mesa = glide.parents[1]
    tree = glide.parents[3]
    inc = [f"-I{glide}", f"-I{tree / 'include'}", f"-I{mesa}", f"-I{mesa / 'main'}",
           f"-I{mesa / 'glapi'}", f"-I{mesa / 'math'}", f"-I{mesa / 'tnl'}", f"-I{mesa / 'shader'}",
           f"-I{mesa / 'swrast'}", f"-I{mesa / 'swrast_setup'}", f"-I{tree / 'glide3/include'}"]
    return subprocess.run([MINGW, "-fsyntax-only", "-Wall", "-Werror=format", "-fcommon",
                           "-O2", "-march=pentium3", "-DNDEBUG", "-DBUILD_GL32", "-D_OPENGL32_",
                           "-DFX", "-DUSE_X86_ASM", "-DUSE_MMX_ASM", "-DUSE_SSE_ASM", "-DUSE_3DNOW_ASM",
                           *inc, str(src_path)], capture_output=True, text=True, timeout=600)


def test_the_retail_compiler_finds_no_format_mismatch(tmp_path):
    """Every driver file that includes fxrlog.h, through the retail build's
    compiler with -Werror=format - and a copy of fxapi.c whose doom3 totals
    line lost one counter must NOT compile (the check is live)."""
    if not shutil.which(MINGW):
        pytest.skip(f"no {MINGW} - the printf check of the log lines did NOT run")
    d = _glide_dir()
    if not (d.parents[3] / "glide3/include/glide.h").is_file():
        pytest.skip("the clone has no glide3/include - the printf check did NOT run")
    files = _checked_files(d)
    assert {"fxapi.c", "fxwgl.c", "fxdd.c", "fxddtex.c", "fxcube.c"} <= {p.name for p in files}, files
    for p in files:
        r = _mingw_check(d, p)
        assert r.returncode == 0, f"{p.name}:\n{r.stderr[-3000:]}"
    bad = tmp_path / "fxapi.c"
    bad.write_text((d / "fxapi.c").read_text(errors="replace").replace(
        "fxs2_draws, fxs2_prims, fxs2_soft, fxzb_states, fxzb_inexact);",
        "fxs2_draws, fxs2_soft, fxzb_states, fxzb_inexact);"))
    r = _mingw_check(d, bad)
    assert r.returncode != 0 and re.search(r"-W(error=)?format", r.stderr), \
        "a totals line missing a counter compiled cleanly: the format check is not live"
