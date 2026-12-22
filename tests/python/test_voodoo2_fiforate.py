"""FX_V2_FIFORATE: our Voodoo 2 (cvg) Glide 2 times what one CMDFIFO word costs the CPU,
once, at the first grSstWinOpen - WP13 of voodoo-cleanroom/docs/v2-minigl-plan.md.

Fork voidsstr/retro3dfx-glide branch `voodoo2-g3-fiforate` (FIFORATE_PIN, one commit on
voodoo2-g3 9b594e6): swlibs/fxmisc/v2fifo.h (the timed loops) and
glide2x/cvg/glide/src/gsst.c (_grV2FifoRate: the room checks, the clears, the trace), built by
voodoo-cleanroom/voodoo2/build-v2.sh.

Why (plan 3.3, "If the bus is exposed", risk R4): mglx's step C writes about 48,000 FIFO words a
frame from its own emit loop, where Glide's triangle setup writes them today, and nothing
measured says what a word costs on .243 (Pentium 166 P54C, 430HX, PCI Voodoo 2). At 6 clocks a
word that is about 0.3M clocks a frame step C keeps; at about 15 the loop is bus-bound. The
reading - back to back, spread between x87 operations, the x87 work alone, and back to back
behind the chip's own clears - decides that before WP8 builds its asm loops.

The switch: FX_V2_FIFORATE=1 together with FX_V2_TRACE=<file> (the only output). Unset, empty
or "0": one GetEnvironmentVariable at the first open and nothing anywhere else.

Reads the fork at FIFORATE_PIN through the gitignored clone's object store (the clone's working
tree when its HEAD contains the pin, else that commit exported into
voodoo-cleanroom/build/v2fork-<pin>), as fork_source_support does for V2_PIN, and SKIPS LOUDLY
when there is no clone or it lacks the commit. The built-DLL checks read V2_OUT (the build
script's own override) or voodoo2/out, and skip loudly unless that build is from a tree that
contains the pin.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"

# The fork commit that adds FX_V2_FIFORATE (branch voodoo2-g3-fiforate, local to the clone's
# object store until it is pushed). Bump it in the commit whose tests need a newer one.
FIFORATE_PIN = "deaaaa4f5a93b3e07c285fd0277a443c9fc9b39f"
FIFORATE_BRANCH = "voodoo2-g3-fiforate"


def _fork():
    clone = fss.clone_root("retro3dfx-glide-v2", "glide2x/cvg", REPO)
    if clone is None:
        return None, None, ("retro3dfx-glide-v2 clone absent (git -C voodoo-cleanroom/build/"
                            "retro3dfx-glide worktree add ../retro3dfx-glide-v2 voodoo2-g3)")
    if not fss.has_ref(clone, FIFORATE_PIN):
        return None, clone, ("%s lacks the FX_V2_FIFORATE commit %s (branch %s)"
                             % (clone, FIFORATE_PIN[:7], FIFORATE_BRANCH))
    if fss.is_ancestor(clone, FIFORATE_PIN, "HEAD"):
        return clone, clone, None
    dest = CR / "build" / ("v2fork-" + FIFORATE_PIN[:12])
    return fss.export_tree(clone, FIFORATE_PIN, dest, fss.V2_EXPORT_PATHS), clone, None


FORK, FORK_GIT, FORK_WHY = _fork()


def text(rel):
    if FORK is None:
        pytest.skip(FORK_WHY + " - FX_V2_FIFORATE NOT checked")
    return (FORK / rel).read_text(errors="replace")


def header():
    return text("swlibs/fxmisc/v2fifo.h")


def gsst():
    return fss.strip_comments(text("glide2x/cvg/glide/src/gsst.c"))


def body(src, signature_re):
    """the braces of the function whose definition matches signature_re"""
    m = re.search(signature_re + r"[^;{]*\{", src)
    assert m, signature_re
    i, depth = m.end(), 1
    while depth:
        depth += (src[i] == "{") - (src[i] == "}")
        i += 1
    return src[m.start():i]


# ---- the switch: off unless set, read once, and at the open only -------------------------

def test_it_runs_once_at_the_end_of_the_first_successful_open_before_the_profilers():
    g = gsst()
    opn = g[g.index("GR_ENTRY(grSstWinOpen"):g.index("} ", g.index("BAILOUT:"))]
    ok = opn.index('V2TRACE("grSstWinOpen ok:')
    call = opn.index("_grV2FifoRate();")
    assert ok < call < opn.index("v2prof_open();") < opn.index("v2tgt_open();") < opn.index("BAILOUT:")
    assert "#ifdef V2FIFO_BUILT" in opn[ok:call]
    # one definition and one call in the whole Glide 2: never per swap, per triangle or at close
    srcdir = FORK / "glide2x/cvg/glide/src"
    calls = {p.name: fss.strip_comments(p.read_text(errors="replace")).count("_grV2FifoRate(")
             for p in srcdir.glob("*.c")}
    assert {k: v for k, v in calls.items() if v} == {"gsst.c": 2}, calls
    incl = [p.name for p in srcdir.glob("*.[ch]")
            if not p.name.startswith("xdraw2") and '"v2fifo.h"' in p.read_text(errors="replace")]
    assert incl == ["gsst.c"], incl
    rate = body(g, r"static void\s+_grV2FifoRate\(void\)")
    assert re.search(r"static int done;.*?if \(done\) return;\s*done = 1;", rate, re.S), "once per load"


def test_it_is_off_unless_set_and_does_nothing_before_it_knows():
    rate = body(gsst(), r"static void\s+_grV2FifoRate\(void\)")
    env = rate.index('GetEnvironmentVariableA("FX_V2_FIFORATE", val, sizeof val);')
    unset = rate.index("if (!len) return;")
    zero = rate.index("else if (!v2fifo_on(val)) return;")
    trace = rate.index('if (!GetEnvironmentVariableA("FX_V2_TRACE", tr, sizeof tr)) return;')
    tsc = rate.index("v2fifo_cpuid1_edx() & 0x10u")
    work = min(rate.index(w) for w in ("grSstIdle();", "_grV2FifoRun(", "v2fifo_fponly(",
                                       "grBufferClear(", "V2TRACE("))
    assert rate.index("done = 1;") < env < unset < zero < trace < tsc < work, \
        "every way out comes before the first FIFO write, idle, clear or trace line"
    assert "_GlideRoot.CPUType.family < 5" in rate[trace:work], "no CPUID before a Pentium"


def _cc():
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - FX_V2_FIFORATE helpers and loops NOT run")
    if not re.match(r"(x86_64|i[3-6]86|amd64)$", os.uname().machine):
        pytest.skip("not an x86 host - the RDTSC loops NOT run")
    return cc


def _run_c(prog, opt="-O2"):
    hdr = header()
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "v2fifo.h").write_text(hdr)
        c = Path(d) / "t.c"
        c.write_text(prog)
        exe = Path(d) / "t"
        r = subprocess.run([_cc(), opt, "-Wall", "-Werror", "-I", d, str(c), "-o", str(exe)],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, (out.returncode, out.stdout, out.stderr)
        return out.stdout.split()


def test_off_means_unset_empty_or_exactly_zero():
    got = _run_c(r'''
#include <stdio.h>
#include "v2fifo.h"
int main(void) {
  printf("%d %d %d %d %d %d %d\n", v2fifo_on(NULL), v2fifo_on(""), v2fifo_on("0"),
         v2fifo_on("1"), v2fifo_on("yes"), v2fifo_on("00"), v2fifo_on(" 0"));
  return 0;
}''')
    assert got == ["0", "0", "0", "1", "1", "1", "1"], got
    # a parse that read "0" as on would have started the self-test on every box told to stop
    assert got[2] != "1"


def test_clocks_per_word_and_the_exposed_cost_never_wrap():
    got = _run_c(r'''
#include <stdio.h>
#include "v2fifo.h"
int main(void) {
  printf("%lu %lu %lu %lu %lu %llu\n", v2fifo_x100(123456ULL, 16384UL), v2fifo_x100(5ULL, 0UL),
         v2fifo_exposed_x100(200000ULL, 98304ULL, 16384UL), v2fifo_exposed_x100(1ULL, 2ULL, 16384UL),
         v2fifo_x100(4000000000ULL, 16384UL), v2fifo_min(7ULL, 3ULL));
  return 0;
}''')
    # 123456 clocks over 16,384 words = 7.53; spread 200000 over the fp work's 98304 = 6.20 a word
    assert got == ["753", "0", "620", "0", "24414062", "3"], got
    # spread faster than fp (noise) must read 0, not 2^32 - 1 - an unsigned wrap would claim
    # every store costs forty million clocks
    assert got[3] == "0" and got[3] != str(2 ** 32 - 1)


LOOPS = r'''
#include <stdio.h>
#include "v2fifo.h"
#define GUARD 0xdeadbeefu
static unsigned int buf[1100];
static int top(void) { unsigned short sw; __asm__ __volatile__("fnstsw %0" : "=m"(sw)); return (sw >> 11) & 7; }
static int zeros(unsigned from, unsigned to) {   /* bad words: not 0 inside, not GUARD outside */
  unsigned i; int bad = 0;
  for (i = 0; i < 1100; i++) bad += (i >= from && i < to) ? buf[i] != 0u : buf[i] != GUARD;
  return bad;
}
static void fill(void) { unsigned i; for (i = 0; i < 1100; i++) buf[i] = GUARD; }
int main(void) {
  volatile unsigned int sink = 7;
  unsigned long long c;
  fill(); c = v2fifo_b2b(buf + 16, 1024);  printf("b2b %d %d %d\n", zeros(16, 1040), c > 0, top());
  fill(); c = v2fifo_b2b(buf + 16, 12);    printf("b2b12 %d %d\n", zeros(16, 24), top());
  fill(); c = v2fifo_b2b(buf + 16, 7);     printf("b2b7 %d %d %d\n", zeros(16, 16), c == 0, top());
  fill(); c = v2fifo_spread(buf + 16, 1001); printf("spread %d %d %d\n", zeros(16, 1017), c > 0, top());
  fill(); c = v2fifo_fponly(&sink, 1001);  printf("fp %d %u %d %d\n", zeros(0, 0), sink, c > 0, top());
  printf("tsc %u\n", (v2fifo_cpuid1_edx() >> 4) & 1u);
  return 0;
}'''


@pytest.mark.parametrize("opt", ["-O0", "-O2", "-Os"])
def test_the_loops_write_exactly_their_nops_and_leave_the_x87_stack_as_found(opt):
    got = " ".join(_run_c(LOOPS, opt))
    # b2b: all 1,024 words zeroed and not one past them - a word written past the room
    # _FifoMakeRoom made would land on a packet the chip has not read yet
    assert "b2b 0 1 0" in got, got
    # b2b writes whole groups of 8: asked for 12 it writes words 16..23 and leaves 24..27 as
    # they were (a loop that wrote all 12 would read 4 here), asked for 7 it writes none and
    # times nothing - which is why gsst.c's chunks are whole groups of 8
    assert "b2b12 0 0" in got and "b2b12 4 0" not in got, got
    assert "b2b7 0 1 0" in got, got
    assert "spread 0 1 0" in got, got
    # fp stores only to its cached word - nothing in the FIFO buffer, the sink zeroed. At -O2
    # without the early-clobbers, gcc gave the sink and the walking pointer one register and
    # the stores walked up the stack.
    assert "fp 0 0 1 0" in got, got
    assert "tsc 1" in got, got


def test_the_stores_are_rdtsc_timed_and_the_word_is_the_packet0_nop():
    h = fss.strip_comments(header())
    rd = body(h, r"static __inline__ unsigned long long\s+v2fifo_rdtsc\(void\)")
    assert re.search(r'__asm__ __volatile__\("rdtsc" : "=a"\(lo\), "=d"\(hi\) : : "memory"\);', rd), rd
    for fn in ("v2fifo_b2b", "v2fifo_spread", "v2fifo_fponly"):
        b = body(h, r"static unsigned long long __attribute__\(\(unused, noinline\)\)\s+" + fn + r"\(")
        t0, asm, t1 = b.index("t0 = v2fifo_rdtsc();"), b.index("__asm__ __volatile__("), b.index("t1 = v2fifo_rdtsc();")
        assert t0 < asm < t1, fn
        assert '"a"(0)' in b, fn + ": the stored word is 0 - packet type 0 (bits 2:0), NOP (bits 5:3)"
        assert re.search(r'"\+&r"\(\w+\), "\+&r"\(\w+\)', b), fn + ": walking registers early-clobbered"
        assert "return t1 - t0;" in b
    b2b = body(h, r"static unsigned long long __attribute__\(\(unused, noinline\)\)\s+v2fifo_b2b\(")
    assert len(re.findall(r'"mov %%eax, \d+\(%0\)\\n\\t"', b2b)) == 8, "eight stores a pass, back to back"
    sp = body(h, r"static unsigned long long __attribute__\(\(unused, noinline\)\)\s+v2fifo_spread\(")
    i_mul, i_st, i_add = sp.index('"fmul %%st(1), %%st'), sp.index('"mov %%eax, (%0)'), sp.index('"fadd %%st(2), %%st')
    assert i_mul < i_st < i_add, "the store sits between the fmul and the fadd that needs it"
    assert sp.count('"fstp %%st(0)') == 3 and sp.count('"fld1') == 2 and sp.count('"flds %3') == 1
    assert re.search(r'"st", "st\(1\)", "st\(2\)"', sp)


def test_the_room_checks_are_glides_own_and_outside_the_timed_stores():
    g = gsst()
    run = body(g, r"static unsigned long long\s+_grV2FifoRun\(int spread, FxU32 words, unsigned long long \*all\)")
    assert "const FxI32 bytes = (FxI32)(n << 2);" in run
    room = run.index("if (gc->cmdTransportInfo.fifoRoom < bytes) {")
    make = run.index("_FifoMakeRoom(bytes, __FILE__, __LINE__);")
    store = run.index("v2fifo_spread(gc->cmdTransportInfo.fifoPtr, n)")
    assert room < make < store < run.index("v2fifo_b2b(gc->cmdTransportInfo.fifoPtr, n)")
    adv = run.index("gc->cmdTransportInfo.fifoPtr += n;")
    assert store < adv < run.index("gc->cmdTransportInfo.fifoRoom -= bytes;")
    assert "MIN(words, V2FIFO_CHUNK)" in run
    # every word the pointer passes over is written: chunks are whole groups of eight
    assert re.search(r"typedef char v2fifo_chunks_are_whole\[\(\(V2FIFO_CHUNK % 8u\) == 0 &&\s*"
                     r"\(V2FIFO_WORDS % V2FIFO_CHUNK\) == 0\) \? 1 : -1\];", g)
    h = header()
    assert re.search(r"#define V2FIFO_WORDS\s+16384u", h) and re.search(r"#define V2FIFO_CHUNK\s+1024u", h)


def test_the_trace_carries_both_rates_and_the_busy_chip():
    rate = body(gsst(), r"static void\s+_grV2FifoRate\(void\)")
    for s in ('"FX_V2_FIFORATE pass %lu: b2b %lu clk = %lu.%02lu clk/word (%lu clk with %lu room check(s))"',
              '"FX_V2_FIFORATE pass %lu: spread %lu clk = %lu.%02lu clk/word (%lu clk with %lu room check(s)); "',
              '"the x87 work alone %lu clk = %lu.%02lu"',
              '"FX_V2_FIFORATE pass %lu: busy %lu clk = %lu.%02lu clk/word (%lu clk with %lu room check(s)), "',
              '"FX_V2_FIFORATE result: back to back %lu.%02lu clk/word with the chip idle, %lu.%02lu "'):
        assert s in rate, s
    clears = rate.index("grBufferClear(0, 0, GR_WDEPTHVALUE_FARTHEST);")
    busy = rate.index("busy = _grV2FifoRun(0, V2FIFO_WORDS, &busyAll);")
    assert clears < busy, "the clears are queued ahead of the busy stores"
    assert "v2fifo_exposed_x100(best_spread, best_fp, V2FIFO_WORDS)" in rate


# ---- the built DLL ------------------------------------------------------------------------

def _built():
    out = Path(os.environ.get("V2_OUT") or (CR / "voodoo2/out"))
    dll = out / "glide2x_v2.dll"
    if not dll.is_file():
        pytest.skip("%s absent - the built FX_V2_FIFORATE NOT checked" % dll)
    b = (out / "BUILD.txt").read_text(errors="replace") if (out / "BUILD.txt").is_file() else ""
    m = re.search(r"^tree: .* @ ([0-9a-f]{7,40}) \(", b, re.M)
    if m is None or FORK_GIT is None or not fss.has_ref(FORK_GIT, m.group(1)) \
            or not fss.is_ancestor(FORK_GIT, FIFORATE_PIN, m.group(1)):
        pytest.skip("%s was not built from a fork tree containing FX_V2_FIFORATE (%s) - the built "
                    "DLL NOT checked; build it with GLIDE_V2_TREE=<tree> V2_OUT=<dir> "
                    "voodoo-cleanroom/voodoo2/build-v2.sh and run with V2_OUT=<dir>"
                    % (out, FIFORATE_PIN[:7]))
    return out, dll


def test_the_built_glide2_carries_the_switch_and_its_lines():
    out, dll = _built()
    b = dll.read_bytes()
    for s in (b"FX_V2_FIFORATE\0", b"FX_V2_TRACE\0",
              b"FX_V2_FIFORATE result: back to back %lu.%02lu clk/word with the chip idle"):
        assert s in b, s


def test_the_built_loops_are_rdtsc_timed_and_the_p54c_audit_is_clean():
    out, dll = _built()
    full = out / "glide2x_v2.dll.full"
    od = shutil.which("i686-w64-mingw32-objdump")
    if not full.is_file() or not od:
        pytest.skip("glide2x_v2.dll.full or i686-w64-mingw32-objdump absent - the built loops NOT read")
    dis = subprocess.run([od, "-d", str(full)], capture_output=True, text=True).stdout
    fns = {}
    for m in re.finditer(r"^[0-9a-f]+ <(_v2fifo_\w+?)(?:\.constprop\.\d+)?>:\n(.*?)(?=\n\n|\n[0-9a-f]+ <)", dis, re.S | re.M):
        fns[m.group(1)] = m.group(2)
    for fn in ("_v2fifo_b2b", "_v2fifo_spread", "_v2fifo_fponly"):
        assert fn in fns, (fn, sorted(fns))
        assert fns[fn].count("rdtsc") == 2, fn
    # the audit build-v2.sh wrote: nothing but the guarded CPU probes and mingw's helpers
    audit = (out / "glide2x_v2.dll.audit").read_text().split("\n")
    assert all(re.search(r"<(_check_feature|_mark_section_writable|__GetPEImageBase)>", ln)
               for ln in audit if ln.strip()), audit
