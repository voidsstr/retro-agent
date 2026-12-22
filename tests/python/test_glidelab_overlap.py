"""glidelab overlap (2026-12-22): how far the CPU runs ahead of the V5 6000's bus.

On .124 our Glide sends its commands as write-combined CPU stores into a FIFO in
card memory, over PCI-66 at ~230 MB/s, and the chip cannot fetch them itself
(voodoo-cleanroom/docs/research/v5-1221/host-fifo.md) - so the transfer can only
be hidden under CPU work done while the stores drain, as far as the CPU's lead
on the bus allows. overlap measures that lead: tris's grDrawTriangle in groups
of K, each group followed by S us of register-only spin, against the triangles
alone and the spin alone.

Pinned here, without a board (tests/native/test_glidelab_overlap.c runs the
arithmetic itself):
- glidelab.c: the --ov-* options and the two tris options overlap does not take
  are refused, and a list out of glidelab_ov.h's limits refused, before the DLL
  loads; the argv loop only stores the lists (parsed after it); the timed
  regions end at grFinish after a warm batch; every loop watches the focus; the
  spin has no memory operand, no LOCK, no CPUID, no fence;
- glidelab_run.py: the host parses the lists exactly as glidelab_ov.h does
  (compiled and run on many strings), refuses what glidelab refuses before
  anything connects, refuses a sweep its --timeout cannot hold, passes the
  options to the overlap session only, fails a RESULT that does not show what
  was asked (one glidelab_ov.h itself formatted passes), and uploads the
  --exe it is given;
- perf_1221/overlap: the queue step's checks (the committed exe and the 094i
  DLL by md5, the box state before and after, the hold, the AA value put back)
  and ovstep.py's chores against a fake agent.

Nothing here touches the network: the agent is a fake.
"""
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
TOOLS = KMD / "tools"
STEP = KMD / "evidence" / "perf_1221" / "overlap"
sys.path.insert(0, str(TOOLS))

import glidelab_run  # noqa: E402
import lab_run  # noqa: E402
import mode_sweep  # noqa: E402

GLIDELAB = (TOOLS / "glidelab.c").read_text()
OV_H = (TOOLS / "glidelab_ov.h").read_text()


def _blank(text):
    """text with comments and string/char literals blanked (newlines kept)"""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _func(text, header):
    """Definition of the C function whose header line contains `header`."""
    s = text.index(header)
    b = _blank(text)
    o = b.index("{", s)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[s:i + 1]
    raise AssertionError(header)


def _block(text, at):
    """text[at:] up to the end of the first {...} block opening after `at`"""
    b = _blank(text)
    o = b.index("{", at)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[at:i + 1]
    raise AssertionError(text[at:at + 60])


def _cc_or_skip(what):
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip(f"no host C compiler - {what} NOT run")
    return cc


MAIN = _func(GLIDELAB, "int main(int argc, char **argv)")
LOOP = _block(MAIN, MAIN.index("for (i = 1; i < argc; i++) {"))
DO_OVERLAP = _func(GLIDELAB, "static int do_overlap(void)")


# ---- glidelab.c ------------------------------------------------------------------


def test_overlap_options_are_refused_before_anything_loads():
    """--ov-* in another mode, --tris-cull / --tris-kinds in overlap, and a list
    glidelab_ov.h refuses: each a RESULT and exit 2 before LoadLibraryA - never
    a session that measured something else under the cells asked."""
    load = MAIN.index("LoadLibraryA(O.dll)")
    for cond in ('if (g_tris && strcmp(O.mode, "tris") && strcmp(O.mode, "overlap")) {',
                 'if (g_tris_only && strcmp(O.mode, "tris")) {',
                 'if (g_ov && strcmp(O.mode, "overlap")) {',
                 '(g_ov_nk = ov_parse_k(g_ov_k_arg, g_ov_k, &why)) < 0 ||',
                 '(g_ov_ns = ov_parse_spin(g_ov_spin_arg, g_ov_s, &why)) < 0)) {'):
        at = MAIN.index(cond)
        assert at < load, cond
        body = _block(MAIN, at)
        assert "return 2;" in body and "RESULT" in body, cond
    # the two tris options overlap does not take mark themselves; the other four do not
    for opt in ("--tris-cull", "--tris-kinds"):
        branch = _block(LOOP, LOOP.index(f'!strcmp(a, "{opt}")'))
        assert "g_tris_only = 1;" in branch, opt
    for opt in ("--tris-tex", "--tris-z", "--tris-rounds", "--tris-batches"):
        branch = _block(LOOP, LOOP.index(f'!strcmp(a, "{opt}")'))
        assert "g_tris_only" not in branch, opt


def test_the_argv_loop_only_stores_the_lists():
    """The lists are parsed after the loop (where a bad one is refused): the loop
    calls nothing of glidelab_ov.h, sets g_ov for either option, and consumes a
    value whatever it is - an option with nothing after it is the empty list,
    which the parser refuses, never glidelab's default."""
    assert not re.search(r"\bov_\w+\s*\(", _blank(LOOP))
    for opt, var in (("--ov-k", "g_ov_k_arg"), ("--ov-spin", "g_ov_spin_arg")):
        branch = _block(LOOP, LOOP.index(f'!strcmp(a, "{opt}")'))
        assert "g_ov = 1;" in branch and f'{var} = v ? v : "";' in branch, opt
        assert re.search(r"if \(v\)\s+i\+\+;", branch), opt
    assert 'g_ov_k_arg = "1,2,4,8,16,32", *g_ov_spin_arg = "0,0.5,1,2,4";' in GLIDELAB


def test_overlap_runs_do_overlap():
    dispatch = re.search(r'else if \(!strcmp\(O\.mode, "overlap"\)\) \{\s*rc = do_overlap\(\);',
                         MAIN)
    assert dispatch
    # the same batch as tris, held by the compiler as well
    assert "#define TRIS_BATCH       1536" in GLIDELAB or re.search(
        r"#define TRIS_BATCH\s+1536\b", GLIDELAB)
    assert "typedef char ov_batch_is_the_tris_batch[TRIS_BATCH == OV_TRIS_BATCH ? 1 : -1];" \
        in GLIDELAB


def test_the_timed_regions_end_at_grfinish_and_every_loop_watches_the_focus():
    """A cell's two timings each start on an idle FIFO (the warm batch finished)
    and end at grFinish, so a transfer still in the bus is in the time; the
    round and cell loops stop on a lost foreground (vcr_pace.h's rule)."""
    body = _blank(DO_OVERLAP)
    assert "for (r = 0; r < g_tris_rounds && !g_focus_lost; r++) {" in body
    assert "for (i = 0; i < n && !g_focus_lost; i++) {" in body
    warm = body.index("ov_batch(q->k, q->groups, ticks[i]);")
    t1 = body.index("t0 = now_s();", warm)
    assert "p_grFinish();" in body[warm:t1]
    comb = body[t1:body.index("q->comb[r] =", t1)]
    assert "ov_batch(q->k, q->groups, ticks[i]);" in comb and comb.rstrip().endswith(
        "p_grFinish();")
    t2 = body.index("t0 = now_s();", t1 + 1)
    spin = body[t2:body.index("q->spin[r] =", t2)]
    assert "ov_spins(q->groups, ticks[i]);" in spin and spin.rstrip().endswith("p_grFinish();")
    assert "ov_batch" not in spin
    # a round cut short is not counted, and the RESULT is cut to the rounds counted
    assert "full = r + 1;" in body and "r = full;" in body
    # the TSC measured twice, refused outside glidelab_ov.h's band
    assert body.count("ov_calibrate()") == 2
    assert "!(mhz >= OV_MIN_MHZ && mhz <= OV_MAX_MHZ)" in body


def test_the_result_says_what_was_asked_and_fits():
    """The keys the host's echo check reads are written; a RESULT that did not fit
    its buffer is an error, never a cut-off line."""
    for key in ('\\"mode\\":\\"overlap\\"', '\\"tex\\":%d', '\\"z\\":%d', '\\"rounds\\":%d',
                '\\"rounds_run\\":%d', '\\"batches\\":%d', '\\"tsc_mhz\\":%.3f',
                '\\"tsc_mhz_end\\":%.3f', '\\"bytes_per_tri\\":%.1f'):
        assert key in DO_OVERLAP, key
    assert "ov_format_lists(out + at" in DO_OVERLAP and "ov_format_cells(out + at" in DO_OVERLAP
    assert 'the result did not fit' in DO_OVERLAP
    assert re.search(r"#define OV_OUT_BYTES\s+98304", OV_H)


def test_the_spin_touches_registers_only():
    """RDTSC, MOV, SUB, CMP, JB on registers: nothing that serializes, nothing
    uncached, no memory operand - the stores before the spin keep draining
    while it runs. The "memory" clobber is the compiler's barrier only."""
    fn = _func(OV_H, "OV_API void ov_spin(uint32_t ticks)")
    asm = re.search(r"__asm__ __volatile__\((.*?)\);", fn, re.S).group(1)
    # the template: the string literals before the first ':' outside them (its label
    # "1:" is inside one)
    head = asm[:_blank(asm).index(":")]
    template = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', head))
    insns = [ln.strip().split()[0] for ln in template.replace("\\n", "\n").replace(
        "\\t", "").splitlines() if ln.strip() and not ln.strip().endswith(":")]
    assert insns == ["rdtsc", "movl", "rdtsc", "subl", "cmpl", "jb"], insns
    low = template.lower()
    for bad in ("lock", "cpuid", "fence", "xchg", "(%", "in ", "out ", "wbinvd", "clflush"):
        assert bad not in low, bad
    # the count comes in a register, never from memory
    assert ': : "r"(ticks) : "eax", "ecx", "edx", "cc", "memory"' in fn
    # and glidelab.c builds the header with msvcrt's _snprintf, as every other RESULT
    assert GLIDELAB.index("#define OV_SNPRINTF _snprintf") < GLIDELAB.index(
        '#include "glidelab_ov.h"')


def test_tris_state_errors_name_the_mode_that_ran():
    """tris_state() serves both modes: its RESULTs say O.mode - "tris" in tris, as
    before - and no tris RESULT is hardcoded there any more."""
    fn = _func(GLIDELAB, "static int tris_state(void)")
    assert 'RESULT {\\"mode\\":\\"tris\\"' not in fn
    assert fn.count('RESULT {\\"mode\\":\\"%s\\"') == 4 and fn.count("O.mode") == 4


def test_the_makefile_rebuilds_glidelab_when_the_header_changes():
    mk = (KMD / "Makefile").read_text()
    assert re.search(r"^\$\(OUT\)/glidelab\.exe: tools/glidelab\.c tools/glidelab_ov\.h ", mk, re.M)


# ---- the host's mirrors of glidelab_ov.h ------------------------------------------


def _define(name):
    return int(re.search(rf"#define {name}\s+(\d+)u?\b", OV_H).group(1))


def test_the_host_constants_are_glidelab_ovs():
    assert glidelab_run.OV_TRIS_BATCH == _define("OV_TRIS_BATCH") == 1536
    assert glidelab_run.OV_MAX_LIST == _define("OV_MAX_LIST") == 8
    assert glidelab_run.OV_MAX_SPIN_NS == _define("OV_MAX_SPIN_NS") == 100000
    assert _define("OV_MAX_ROUNDS") == 32
    m = re.search(r'g_ov_k_arg = "([^"]*)", \*g_ov_spin_arg = "([^"]*)";', GLIDELAB)
    assert (glidelab_run.OV_K_DEFAULT, glidelab_run.OV_SPIN_DEFAULT) == m.groups()


PARSE_HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include "glidelab_ov.h"
int main(void)
{
    char line[4096];
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strlen(line);
        const char *why = 0;
        int k[OV_MAX_LIST], c, i;
        unsigned s[OV_MAX_LIST];
        if (n && line[n - 1] == '\n')
            line[--n] = 0;
        if (line[0] == 'k') {
            c = ov_parse_k(line + 1, k, &why);
            if (c < 0) { printf("-\n"); continue; }
            for (i = 0; i < c; i++) printf("%s%d", i ? "," : "", k[i]);
        } else {
            c = ov_parse_spin(line + 1, s, &why);
            if (c < 0) { printf("-\n"); continue; }
            for (i = 0; i < c; i++) printf("%s%u", i ? "," : "", s[i]);
        }
        printf("\n");
    }
    return 0;
}
'''

K_CASES = ["1,2,4,8,16,32", "1", "1536", "3", "1,3", "768,1536", "2,1", "1,1", "0", "01", "-1",
           "+1", "5", "1,5", "3072", "12345", "1,", ",1", "1,,2", "1;2", "1 ,2", " 1", "1.0",
           "1,2,3,4,6,8,12,16", "1,2,3,4,6,8,12,16,24", "", "a", "1,2,4,8,16,32,64,128",
           "64,128,256,512", "96", "97", "1,2\t", "0x10", "1e3", "１"]
SPIN_CASES = ["0,0.5,1,2,4", "0", "0,100", "0,100.000", "0,100.001", "0,101", "0,0.001",
              "0,0.0001", "0,.5", "0,1.", "0,00.5", "0,01", "00", "0.0", "0,0", "0,0.000",
              "0.5", "1,2", "0,2,1", "0,1,1", "0,1.5,1.50", "0,1,2,3,4,5,6,7", "0,1,2,3,4,5,6,7,8",
              "0,99.999", "0,12.25", "", "0,", ",0", "0,,1", "0;1", "0, 1", "-0", "+0", "0,1e1",
              "0,1000", "0,0.5,0.75,0.875", "0,0.10,0.2", "0,9.9999"]


def _fuzz_cases(rng):
    alphabet = "0123456789,.-; "
    out = []
    for _ in range(400):
        out.append("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 14))))
    for _ in range(200):     # mostly well-formed: ascending divisors / spins with typos
        ks = sorted(rng.sample([1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384,
                                512, 768, 1536, 5, 7, 10, 100, 1000, 2048], rng.randint(1, 9)))
        out.append(",".join(map(str, ks)))
        sp = sorted(rng.sample(range(0, 120000, 125), rng.randint(1, 9)))
        out.append(",".join(f"{v // 1000}.{v % 1000:03d}".rstrip("0").rstrip(".") for v in sp))
    return out


def test_the_host_parses_the_lists_exactly_as_glidelab_does(tmp_path):
    """glidelab_run.ov_k_list / ov_spin_list against glidelab_ov.h's parsers,
    compiled and run on the same strings - the hand-picked edges and a few
    hundred random ones: the same lists, the same refusals. A host that
    accepted what glidelab refuses would start a session to see it fail on
    the box; one that refused what glidelab takes would be a wrong refusal."""
    import random
    cc = _cc_or_skip("glidelab_ov.h's list parsers")
    src, exe = tmp_path / "parse.c", tmp_path / "parse"
    src.write_text(PARSE_HARNESS)
    r = subprocess.run([cc, "-std=c11", "-Wall", "-Werror", "-I", str(TOOLS), "-o", str(exe),
                        str(src)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rng = random.Random(20261222)
    fuzz = _fuzz_cases(rng)
    cases = [("k", s) for s in K_CASES + fuzz] + [("s", s) for s in SPIN_CASES + fuzz]
    cases = [(w, s) for w, s in cases if "\n" not in s and s.isascii()]
    out = subprocess.run([str(exe)], input="".join(f"{w}{s}\n" for w, s in cases),
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(cases)
    bad, accepted = [], 0
    for (w, s), c in zip(cases, out):
        py = glidelab_run.ov_k_list(s) if w == "k" else glidelab_run.ov_spin_list(s)
        want = None if c == "-" else [int(x) for x in c.split(",")]
        accepted += want is not None
        if py != want:
            bad.append(f"{w} {s!r}: glidelab {want}, host {py}")
    assert not bad, "\n".join(bad[:20])
    assert accepted > 100       # the fuzz reached the accepting side, not only refusals
    # the non-ASCII case the harness skips: refused by the host outright
    assert glidelab_run.ov_k_list("１") is None


RESULT_HARNESS = r'''
#include <stdio.h>
#include "glidelab_ov.h"
int main(void)
{
    static char out[OV_OUT_BYTES];
    static ov_cell_t c[OV_MAX_CELLS];
    int k[OV_MAX_LIST], nk, ns, n, at, len, i, r;
    unsigned s[OV_MAX_LIST];
    const char *why;
    nk = ov_parse_k("1,2,4,8,16,32", k, &why);
    ns = ov_parse_spin("0,0.5,1,2,4", s, &why);
    n = ov_cells(k, nk, s, ns, c);
    for (i = 0; i < n; i++)
        for (r = 0; r < 5; r++) {
            c[i].comb[r] = 0.486 * c[i].k + c[i].s_ns / 2000.0 + r * 0.001;
            c[i].spin[r] = c[i].s_ns / 1000.0;
        }
    at = snprintf(out, sizeof out, "{\"mode\":\"overlap\",\"tex\":2,\"z\":1,\"rounds\":5,"
                  "\"rounds_run\":5,\"batches\":100,");
    len = ov_format_lists(out + at, sizeof out - at, k, nk, s, ns);
    if (len < 0) return 1;
    at += len;
    len = ov_format_cells(out + at, sizeof out - at, c, n, 5, 112.0);
    if (len < 0) return 1;
    printf("%s,\"no2ppc\":0}\n", out);
    return 0;
}
'''


def test_a_result_glidelab_ov_formats_is_json_and_passes_the_echo_check(tmp_path):
    """The lists and cells as glidelab_ov.h writes them: valid JSON (nulls, not
    nan), the cells K-major with S = 0 first, and the host's echo check content
    with them - while a RESULT whose lists or rounds differ from what was asked
    (a glidelab.exe that ignored an option) is an error."""
    cc = _cc_or_skip("glidelab_ov.h's RESULT")
    src, exe = tmp_path / "res.c", tmp_path / "res"
    src.write_text(RESULT_HARNESS)
    r = subprocess.run([cc, "-std=c11", "-Wall", "-Werror", "-I", str(TOOLS), "-o", str(exe),
                        str(src)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    res = json.loads(subprocess.run([str(exe)], capture_output=True, text=True,
                                    check=True).stdout)
    assert res["k"] == [1, 2, 4, 8, 16, 32] and res["spin_us"] == [0, 0.5, 1, 2, 4]
    cells = res["cells"]
    assert [(c["k"], c["spin_us"]) for c in cells] == [(k, s) for k in res["k"]
                                                      for s in res["spin_us"]]
    for c in cells:
        assert c["groups"] == 1536 // c["k"] and c["bytes_per_group"] == 112 * c["k"]
        assert len(c["comb"]) == len(c["spin"]) == 5
        if c["spin_us"] == 0:
            assert c["hidden_frac"] is None and c["hidden_bytes"] is None
        else:
            # comb = tri + S/2: half the spin hidden
            assert c["hidden_us"] == pytest.approx(c["spin_us"] / 2, abs=1e-3)
            assert c["hidden_frac"] == pytest.approx(
                c["hidden_us"] / min(c["tri_us"], c["spin_alone_us"]), abs=2e-3)
    a = types.SimpleNamespace(mode="overlap", tris_tex=None, tris_z=None, tris_rounds=None,
                              tris_batches=None, ov_k=None, ov_spin=None, no2ppc=False)
    assert glidelab_run.option_echo_error(res, a, "overlap") is None
    a.ov_spin = "0,0.5,1,2,4"
    a.ov_k = "1,2,4,8,16,32"
    assert glidelab_run.option_echo_error(res, a, "overlap") is None
    for field, value, key in (("ov_k", "1,2,4", "k"), ("ov_spin", "0,1", "spin_ns"),
                              ("tris_rounds", 3, "rounds"), ("tris_batches", 50, "batches"),
                              ("tris_tex", 0, "tex"), ("tris_z", 0, "z")):
        b = types.SimpleNamespace(**dict(vars(a), **{field: value}))
        why = glidelab_run.option_echo_error(res, b, "overlap")
        assert why and f"{key}: asked" in why, field
    # an older glidelab.exe that does not know overlap: no lists at all
    assert "k: asked" in glidelab_run.option_echo_error({"mode": "overlap", "no2ppc": 0}, a,
                                                        "overlap")


# ---- glidelab_run.py ---------------------------------------------------------------


def _parsed(argv, monkeypatch=None):
    """The Namespace glidelab_run.main() builds for argv and its exit code,
    without connecting to anything."""
    got = {}

    def fake_run(coro):
        got["a"] = coro.cr_frame.f_locals["a"]
        coro.close()
        return 0
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sys, "argv", ["glidelab_run.py"] + argv)
        m.setattr(glidelab_run.asyncio, "run", fake_run)
        with pytest.raises(SystemExit) as ex:
            glidelab_run.main()
    return got.get("a"), ex.value.code


def _ok(*extra):
    a, code = _parsed(["h", "overlap"] + list(extra))
    assert code == 0, extra
    return a


def _refused(argv, capsys, words):
    a, code = _parsed(argv)
    err = capsys.readouterr().err
    assert code == 2 and a is None, argv
    assert words in err, (argv, err)


def test_the_runner_takes_overlap_with_its_options():
    a = _ok()
    assert (a.ov_k, a.ov_spin, a.exe) == (None, None, None)
    a = _ok("--ov-k", "4,8", "--ov-spin", "0,2.5", "--tris-tex", "0", "--tris-z", "0",
            "--tris-rounds", "3", "--tris-batches", "50", "--no2ppc")
    assert (a.ov_k, a.ov_spin, a.tris_tex, a.tris_rounds) == ("4,8", "0,2.5", 0, 3)


@pytest.mark.parametrize("argv,words", [
    (["fill", "--ov-k", "1,2"], "they are overlap options"),
    (["tris", "--ov-spin", "0,1"], "they are overlap options"),
    (["overlap", "--then", "fill", "--ov-k", "1"], "overlap runs alone"),
    (["overlap", "--tris-cull"], "--tris-cull / --tris-kinds REFUSED"),
    (["overlap", "--tris-kinds", "tri"], "--tris-cull / --tris-kinds REFUSED"),
    (["fill", "--tris-tex", "0"], "they are tris options"),
    (["overlap", "--then", "fill", "--tris-tex", "0"], "they are tris options"),
    (["overlap", "--tris-rounds", "33"], "--tris-rounds 33 REFUSED"),
    (["overlap", "--ov-k", "5"], "--ov-k '5' REFUSED"),
    (["overlap", "--ov-k", "2,1"], "--ov-k '2,1' REFUSED"),
    (["overlap", "--ov-k", ""], "--ov-k '' REFUSED"),
    (["overlap", "--ov-k", "1,2,3,4,6,8,12,16,24"], "REFUSED"),
    (["overlap", "--ov-spin", "0.5"], "the first 0"),
    (["overlap", "--ov-spin", "0,100.5"], "--ov-spin '0,100.5' REFUSED"),
    (["overlap", "--ov-spin", "0,1.2345"], "REFUSED"),
    (["overlap", "--ov-spin", "0,1,1"], "REFUSED"),
])
def test_the_runner_refuses_what_glidelab_refuses(argv, words, capsys):
    _refused(["h"] + argv, capsys, words)


def test_a_sweep_the_timeout_cannot_hold_is_refused(capsys):
    """The default sweep fits the default --timeout with room; a sweep that can
    outlast it is refused before anything connects (its EXECW would kill
    glidelab mid-session and revert the mode unpaced), and passes with a
    --timeout that holds it."""
    k, s = glidelab_run.ov_k_list(glidelab_run.OV_K_DEFAULT), glidelab_run.ov_spin_list(
        glidelab_run.OV_SPIN_DEFAULT)
    work = glidelab_run.overlap_work_s(k, s, 5, 100)
    assert 30 < work < 180 / 2
    # its parts: 1536 triangles at the bound and every spin whole, warm batch included
    one = glidelab_run.overlap_work_s([1536], [0], 1, 1)
    assert one == pytest.approx(2 * 1536e-6 * glidelab_run.OV_TRI_US_BOUND
                                + glidelab_run.OV_CELL_S + glidelab_run.OV_CALIBRATE_S)
    big = ["--ov-k", "1,2,3,4", "--ov-spin", "0,50,100", "--tris-batches", "1000"]
    _refused(["h", "overlap"] + big, capsys, "--timeout is 180 s")
    assert glidelab_run.overlap_work_s([1, 2, 3, 4], [0, 50000, 100000], 5, 1000) > 180
    _refused(["h", "overlap", "--timeout", "600"] + big, capsys, "--timeout is 600 s")
    a = _ok("--ov-k", "1,2", "--ov-spin", "0,50", "--timeout", "400")
    assert glidelab_run.overlap_option_refusal(a) is None


def test_the_exe_option_names_a_file(tmp_path, capsys):
    _refused(["h", "overlap", "--exe", str(tmp_path / "nope.exe")], capsys,
             "not an .exe file on this host")
    (tmp_path / "lab.bin").write_bytes(b"MZ")
    _refused(["h", "overlap", "--exe", str(tmp_path / "lab.bin")], capsys, "not an .exe")
    (tmp_path / "lab.exe").write_bytes(b"MZ")
    assert _ok("--exe", str(tmp_path / "lab.exe")).exe == str(tmp_path / "lab.exe")
    a = types.SimpleNamespace()
    assert glidelab_run.lab_exe(a) == glidelab_run.KMD / "out" / "glidelab.exe"


LOG = r"C:\vcr\glidelab\overlap.log"


class FakeBox:
    """v56k_bench.Box's interface; records every command and upload in order"""

    def __init__(self, files=None):
        self.files = dict(files or {})
        self.timeline, self.uploads = [], {}

    async def cmd(self, command, timeout=60.0):
        self.timeline.append(command)
        if command == "PROCLIST":
            return 0, json.dumps([{"name": "explorer.exe", "pid": 1}])
        return 0, ""

    async def text(self, command, timeout=60.0):
        return (await self.cmd(command, timeout))[1]

    async def exec_(self, cmdline, timeout=90.0):
        return (await self.cmd(f"EXEC {cmdline}", timeout))[1]

    async def upload(self, remote, data):
        self.timeline.append(f"UPLOAD {remote}")
        self.uploads[remote] = data

    async def download(self, remote):
        self.timeline.append(f"DOWNLOAD {remote}")
        return self.files.get(remote)


@pytest.fixture(autouse=True)
def _no_host_waits(monkeypatch):
    async def no_wait(*a, **k):
        return None
    monkeypatch.setattr(mode_sweep.asyncio, "sleep", no_wait)


def _good_log(**over):
    res = {"mode": "overlap", "res": "640x480", "cfg": -1, "tex": 2, "z": 1, "rounds": 5,
           "rounds_run": 5, "batches": 100, "k": [1, 2, 4, 8, 16, 32],
           "spin_us": [0.0, 0.5, 1.0, 2.0, 4.0], "cells": [], "opened_hz": 60, "no2ppc": 0}
    res.update(over)
    return ("step: grSstWinOpen\nRESULT " + json.dumps(res) + "\n").encode()


def test_the_session_gets_the_overlap_options_and_only_overlap_does():
    a = _ok("--ov-k", "8,32", "--ov-spin", "0,1", "--tris-tex", "0", "--tris-z", "0",
            "--tris-rounds", "3", "--tris-batches", "40")
    box = FakeBox({LOG: _good_log(k=[8, 32], spin_us=[0.0, 1.0], tex=0, z=0, rounds=3,
                                  rounds_run=3, batches=40)})
    res = asyncio.run(glidelab_run.run_mode(box, a, "overlap"))
    assert "error" not in res, res
    cmd = next(c for c in box.timeline if c.startswith("EXECW"))
    assert cmd.endswith(" overlap --res 640x480 --refresh 60 --dll "
                        r"C:\Games\Quake2Complete\glide3x.dll --log C:\vcr\glidelab\overlap.log"
                        " --frames 200 --layers 4 --cycles 2 --tris-tex 0 --tris-z 0"
                        " --tris-rounds 3 --tris-batches 40 --ov-k 8,32 --ov-spin 0,1"), cmd
    # the EXECW holds the work: session_budget on --timeout, as every mode
    assert cmd.startswith(f"EXECW {glidelab_run.session_budget('overlap', 2, 180)} ")
    # nothing of overlap's reaches a tris or fill session
    for mode in ("tris", "fill"):
        box = FakeBox({rf"C:\vcr\glidelab\{mode}.log": b""})
        asyncio.run(glidelab_run.run_mode(box, a, mode))
        cmd = next(c for c in box.timeline if c.startswith("EXECW"))
        assert "--ov-" not in cmd, mode
    # the default sweep passes no list at all: glidelab's own defaults, no comma on a
    # command line cmd.exe's START re-parses
    box = FakeBox({LOG: _good_log()})
    res = asyncio.run(glidelab_run.run_mode(box, _ok(), "overlap"))
    assert "error" not in res, res
    cmd = next(c for c in box.timeline if c.startswith("EXECW"))
    assert "--ov-" not in cmd and "--tris-" not in cmd and "," not in cmd


def test_a_result_that_does_not_show_the_cells_asked_fails_the_session():
    a = _ok("--ov-k", "8,32")
    res = asyncio.run(glidelab_run.run_mode(FakeBox({LOG: _good_log()}), a, "overlap"))
    assert "k: asked [8, 32]" in res["error"]
    res = asyncio.run(glidelab_run.run_mode(FakeBox({LOG: _good_log(spin_us=[0.0, 0.5])}),
                                            _ok(), "overlap"))
    assert "spin_ns: asked" in res["error"]
    # glidelab's own refusal is the session's error, as it came
    res = asyncio.run(glidelab_run.run_mode(
        FakeBox({LOG: b'RESULT {"mode":"overlap","error":"--ov-k: at most 8 entries"}\n'}),
        _ok(), "overlap"))
    assert res["error"] == "--ov-k: at most 8 entries"


def _main(monkeypatch, tmp_path, box, argv):
    a, code = _parsed(argv)
    assert code == 0
    (tmp_path / "out").mkdir(exist_ok=True)
    (tmp_path / "out" / "glidelab.exe").write_bytes(b"MZ this tree's build")
    monkeypatch.setattr(glidelab_run, "KMD", tmp_path)
    monkeypatch.setattr(glidelab_run.vb, "Box", lambda ip: box)

    async def gate(b, a, modes):
        return {}, {}, None
    monkeypatch.setattr(glidelab_run, "gate", gate)
    monkeypatch.setattr(glidelab_run.ms, "rates", lambda calc, m: "")
    monkeypatch.setattr(glidelab_run.ms, "describe", lambda rng: "")
    return asyncio.run(glidelab_run.main_async(a))


def test_the_run_uploads_the_exe_it_is_given(monkeypatch, tmp_path, capsys):
    """--exe: the committed build a step names is what reaches the box, and the
    run's own log says which (md5); without it, this tree's out/glidelab.exe -
    and no extra line, as before."""
    exe = tmp_path / "glidelab_overlap_test.exe"
    exe.write_bytes(b"MZ a committed build")
    box = FakeBox({LOG: _good_log()})
    assert _main(monkeypatch, tmp_path, box, ["h", "overlap", "--exe", str(exe)]) == 0
    assert box.uploads[r"C:\vcr\glidelab\glidelab.exe"] == b"MZ a committed build"
    out = capsys.readouterr().out
    assert f"glidelab.exe: {exe} md5 {hashlib.md5(b'MZ a committed build').hexdigest()}" in out
    box = FakeBox({LOG: _good_log()})
    assert _main(monkeypatch, tmp_path, box, ["h", "overlap"]) == 0
    assert box.uploads[r"C:\vcr\glidelab\glidelab.exe"] == b"MZ this tree's build"
    assert "glidelab.exe:" not in capsys.readouterr().out


def test_lab_run_reads_the_overlap_values_as_values():
    assert {"--ov-k", "--ov-spin"} <= lab_run.VALUE_OPTS
    p = lab_run.lab_argv("glidelab", ["--ov-k", "1,2", "overlap", "--ov-spin", "0,1",
                                      "--res", "800x600"])
    assert (p["mode"], p["--res"]) == ("overlap", "800x600")


# ---- the queue step (perf_1221/overlap) --------------------------------------------


SCRIPT = (STEP / "run_overlap.sh").read_text() if (STEP / "run_overlap.sh").is_file() else ""


def test_the_step_runs_the_committed_build_it_names():
    """The glidelab.exe the step uploads is the committed copy whose md5 the
    script, glidelab.md5 and the file itself agree on - never whatever
    out/glidelab.exe is when the queue reaches it."""
    assert SCRIPT, "perf_1221/overlap/run_overlap.sh is missing"
    md5 = re.search(r"^EXE_MD5=([0-9a-f]{32})$", SCRIPT, re.M).group(1)
    exe = STEP / re.search(r"^EXE=\$D/(\S+)$", SCRIPT, re.M).group(1)
    assert exe.name == f"glidelab_overlap_{md5[:8]}.exe"
    assert hashlib.md5(exe.read_bytes()).hexdigest() == md5
    assert (STEP / "glidelab.md5").read_text().split()[0] == md5
    assert exe.read_bytes()[:2] == b"MZ"
    # the 094i candidate, by md5 as well
    dll = REPO / re.search(r"^G94I=(\S+)$", SCRIPT, re.M).group(1)
    assert hashlib.md5(dll.read_bytes()).hexdigest().startswith("877684c2")
    assert "--exe $EXE" in SCRIPT


def test_the_step_checks_the_box_and_holds_it():
    """box_state before (not run if not the gates' state) and after; no
    game-local Glide; the AA value 5 before, and put back after; the hold
    taken before the reboot and released on every exit; the three rows, the
    094i one on the staged DLL, which is removed afterwards."""
    s = SCRIPT
    state = "box_state.py --glide d2c099dc --icd aa5b20e2"
    assert s.count(state) == 2
    hold = s.index("deployhold.py hold 192.168.1.124")
    trap = s.index("trap finish EXIT")
    reboot = s.index("safe-reboot.py 192.168.1.124")
    assert s.index(state) < hold < trap < reboot
    assert s.index("$LG > $D/local_glides_before.txt") < hold
    assert s.index('[ "$AA0" = 5 ]') < hold
    finish = s[s.index("finish() {"):trap]
    for step in ("$OV unstage", "$OV aa-ensure 5", "local_glides_after.txt",
                 "box_state_after.txt", "deployhold.py release 192.168.1.124"):
        assert step in finish, step
    rows = re.findall(r"^run (\S+) (.*)$", s, re.M)
    assert rows == [("c0_sys", '--cfg 0 --glide "$SYS"'), ("c5_sys", '--cfg 5 --glide "$SYS"'),
                    ("c5_094i", '--cfg 5 --glide "$STAGED"')]
    assert s.index("staged=1") < s.index("$OV stage $G94I") < s.index("run c5_094i")
    assert "SYS='C:\\WINDOWS\\system32\\glide3x.dll'" in s
    assert "STAGED='C:\\vcr\\glidelab\\g094i\\glide3x.dll'" in s
    # the old log goes before every row; a row that fails stops the step
    run = s[s.index("run() {"):s.index("run c0_sys")]
    assert run.index("$OV rmlog") < run.index("glidelab_run.py 192.168.1.124 overlap")
    assert 'exit 1; }' in run
    # never the queue's files
    for f in ("READY", "QUEUE.txt", "QUEUE.done", "queue_main"):
        assert f not in s, f
    r = subprocess.run(["bash", "-n", str(STEP / "run_overlap.sh")], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stderr


def _ovstep():
    sys.path.insert(0, str(STEP))
    import ovstep  # noqa: E402
    return ovstep


class AgentBox(FakeBox):
    """FakeBox with a file system ({path: bytes}), DELETE and DIRLIST, a registry
    value, and HWPROFILE; text() raises like v56k_bench.Box on an error status."""

    def __init__(self, files=None, aa="5", dirs=(), delete_fails=False):
        super().__init__(files)
        self.aa, self.dirs, self.delete_fails = aa, set(dirs), delete_fails

    async def cmd(self, command, timeout=60.0):
        self.timeline.append(command)
        if command == "HWPROFILE":
            return 0, json.dumps({"video_cards": [{"attached_to_desktop": True,
                                                   "instance": "0003"}]})
        if command.startswith("REGREAD "):
            vals = [] if self.aa is None else [{"name": "SSTH3_SLI_AA_CONFIGURATION",
                                                "data": self.aa}]
            return 0, json.dumps({"values": vals})
        if command.startswith("REGWRITE "):
            self.aa = command.split()[-1]
            return 0, "OK"
        if command.startswith("MKDIR "):
            self.dirs.add(command[6:].lower())
            return 0, "OK"
        if command.startswith("DELETE "):
            path = command[7:]
            if path not in self.files or self.delete_fails:
                return 1, "ERR delete failed"
            del self.files[path]
            return 0, "OK"
        if command.startswith("DIRLIST "):
            d = command[8:].lower()
            names = [p.rsplit("\\", 1)[1] for p in self.files if p.rsplit("\\", 1)[0].lower() == d]
            names += [x.rsplit("\\", 1)[1] for x in self.dirs if x.rsplit("\\", 1)[0] == d]
            if d not in self.dirs:
                return 1, "ERR path not found"
            return 0, json.dumps([{"name": n} for n in names])
        return 0, ""

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise glidelab_run.vb.RetroProtocolError(out)
        return out

    async def upload(self, remote, data):
        await super().upload(remote, data)
        self.files[remote] = data


def test_ovstep_puts_the_aa_value_back_and_reads_it_back(capsys):
    ov = _ovstep()
    box = AgentBox(aa="5")
    assert asyncio.run(ov.aa_ensure(box, 5)) == 0
    assert not [c for c in box.timeline if c.startswith("REGWRITE")]      # as wanted: no write
    box = AgentBox(aa="0")                                                # a row failed at cfg 0
    assert asyncio.run(ov.aa_ensure(box, 5)) == 0 and box.aa == "5"
    assert [c for c in box.timeline if c.startswith("REGWRITE")]
    assert asyncio.run(ov.aa(AgentBox(aa="5"))) == 0 and capsys.readouterr().out.strip().endswith(
        "5")
    assert asyncio.run(ov.aa(AgentBox(aa=None))) == 1


def test_ovstep_stages_and_unstages_with_proof(tmp_path):
    ov = _ovstep()
    dll = tmp_path / "g.dll"
    dll.write_bytes(b"MZ glide")
    box = AgentBox(dirs=[r"c:\vcr\glidelab"])
    assert asyncio.run(ov.stage(box, str(dll))) == 0
    assert box.files[ov.STAGED] == b"MZ glide"
    assert asyncio.run(ov.unstage(box)) == 0 and ov.STAGED not in box.files
    # a DELETE that did not take: the listing says so
    box = AgentBox(files={ov.STAGED: b"x"}, dirs=[r"c:\vcr\glidelab", r"c:\vcr\glidelab\g094i"],
                   delete_fails=True)
    assert asyncio.run(ov.unstage(box)) == 1
    # the old log: gone, or never there, or its folder never made - all absent
    box = AgentBox(files={ov.LAB_LOG: b"RESULT {}"}, dirs=[r"c:\vcr", r"c:\vcr\glidelab"])
    assert asyncio.run(ov.rmlog(box)) == 0 and ov.LAB_LOG not in box.files
    assert asyncio.run(ov.rmlog(AgentBox(dirs=[r"c:\vcr", r"c:\vcr\glidelab"]))) == 0
    assert asyncio.run(ov.rmlog(AgentBox(dirs=[r"c:\vcr"]))) == 0
    # nothing listable: no proof, a failure
    assert asyncio.run(ov.rmlog(AgentBox(dirs=[]))) == 1


def test_ovstep_tables_a_result(tmp_path, capsys):
    ov = _ovstep()
    log = tmp_path / "c0.log"
    cell = {"k": 4, "spin_us": 1.0, "comb_us": 2.1, "tri_us": 1.95, "spin_alone_us": 1.0,
            "hidden_us": 0.85, "hidden_frac": 0.85, "hidden_bytes": 195}
    row = {"mode": "overlap", "cfg": 0, "chips": 1, "cells": [cell, dict(
        cell, spin_us=0.0, hidden_frac=None, hidden_bytes=None)]}
    log.write_text("plan: ...\n" + json.dumps(row) + "\n")
    assert ov.table(str(log)) == 0
    out = capsys.readouterr().out
    assert "cfg 0 chips 1" in out and " 0.850 " in out and "   195" in out
    log.write_text(json.dumps({"mode": "overlap", "error": "no RESULT line"}) + "\n")
    assert ov.table(str(log)) == 1
    log.write_text("nothing\n")
    assert ov.table(str(log)) == 1
