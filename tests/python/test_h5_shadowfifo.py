"""h5 Glide SHADOWFIFO P1 (FX_GLIDE_SHADOWFIFO=2|3): the TRUE transport against a simulated chip.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow, the
clean-room lane (NOT the vintage retro-3dfx Glide). Built and host-tested; NOT run on silicon.
Design: voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md (9.1 the switch, 9.3 the tests).

With the shadow armed the command FIFO is written to a cached mirror at the card's offsets and
copied to the card in order, once, before anything reads or writes the card directly. This test
compiles the TRUE fork code, read from a clone's object store at test time (git show
<commit>:<path>; no fork source is copied into this repo), into tests/native/harness/
h5_shadowfifo.c:
  fxcmd.h   the USE_PACKET_FIFO block (GR_CHECK_FOR_ROOM, GR_CHECK_FOR_FENCE and the shadow's
            room hook), the release GR_CHECK_SIZE (the packet-end hook), the TRI_* packet writer
  fxglide.h GR_BEGIN_NOFIFOCHECK (GLIDE_ALT_TAB), GR_BEGIN, GR_END, the H5SF_* hooks
  fifo.c    _grCommandTransportMakeRoom, _grHwFifoPtr, _grHwFifoPtrSlave
  h5shadow.h, h5shadowx.h  the shadow's policy and engine
against 1 or 4 simulated chips that consume the FIFO in order, a dword only once it has been
stored (the hole counter), following the jump; an aliased mirror is one 64 KB memfd mapped back
to back, as the glue maps one section on Windows. What the harness checks is listed at its top:
the stream every chip consumes, no store to an unconsumed dword, the fence spacing and the
fences around the jump, every byte on the card at every sync point / swap / LFB access / mode-3
packet end, the cap and the alias window, the ring bounds, a lost context (no card store, the
writer kept inside the mirror, re-armed after the reopen) and the drained close. Since the two
reviews (2026-12-23) also: the copy pointer stands on a packet boundary whenever a packet starts
(P1's cap copies the whole backlog - the reviewed build e3c0992 copied down to cap - slice, which
ends inside a packet, and FAILS here: test_the_reviewed_build_splits_packets), the fence limit is
INT_MIN only while armed and FX_GLIDE_FENCE_LIMIT again after every disarm, the arm's cap is
min(cap, h5sfCapMax) with keep 0, and when a context is lost every chip, run out on what reached
the card before the loss, stops on a packet boundary (lost_split=0; the reviewed build leaves
chips mid-packet there in mode 2).

Also: FX_GLIDE_SHADOWFIFO off stores exactly 094k's (83a06f2) card stores and fences, in the
same order (a trace hash over a run that wraps the ring); the stream is the same in every mode;
the shadow's own log line (h5sfFormat, TRUE) accounts for every byte it copied; and every
mutation listed in MUTATIONS - each one a real way to break the transport - makes the harness
FAIL. Skips loudly without a clone that has the commits or without a host C compiler.

P2 (094n, SHADOW_P2, branch retro3dfx-094n-trickle; 2026-12-24): FX_GLIDE_SHADOWFIFO=1, the trickle.
The same harness builds the P2 source with mode 1's hooks (H5SF_TSC, H5SF_TRICKLE_BEGIN/END,
H5SF_COPY_TIMED): a simulated TSC that moves with the work, and a simulated posted-write buffer
of L bytes draining at BW (by default exactly the knobs', so a model that keeps its promise never
stalls a trickle copy). On top of every P1 check, mode 1 is held to: every trickle copy starts and
ENDS on a packet end (design 5.3, the packet-bounded arm); its budget is whole lines, at most the
slice and L; by a reference model in doubles (design 5.2, with the feedback) the model never has
more than L bytes outstanding, its tDrain stays within the fixed-point drift of the reference, and
it starts full; no card fence at a trickle but the 64K rule's (3.3: no fence per slice); one TSC
read at a room check that copies nothing (two more a timed copy), and none at all outside mode 1;
the packet-end ring holds only packet ends of the lap; the arm trickles in mode 1 only. Modes 2
and 3 of 094n store exactly what 094m's do, and mode 0 exactly 094k's. MUTATIONS_P2 breaks each
mode-1 rule in turn; every one must make the harness FAIL, most by their own check (EXPECT_P2).
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import ROOT, SRC, SHADOW, SHADOW_R1, SHADOW_P2, K094, need as _need  # noqa: E402

HARNESS = ROOT / "tests" / "native" / "harness" / "h5_shadowfifo.c"
RUN_TIMEOUT = 300


def _one(text, needle, what):
    n = text.count(needle)
    assert n == 1, f"{what}: {needle[:70]!r} occurs {n} times (the extraction no longer fits the source)"
    return text.index(needle)


def _span(text, start, end, what, keep_end=True):
    """from `start` (unique) to the first `end` after it"""
    i = _one(text, start, what)
    j = text.find(end, i + len(start))
    assert j >= 0, f"{what}: no {end[:40]!r} after the start"
    return text[i:j + (len(end) if keep_end else 0)]


def _pp_block(text, first_line, what):
    """the #if line `first_line` (unique) through its matching #endif"""
    i = _one(text, "\n" + first_line + "\n", what) + 1
    depth = 0
    pos = i
    for line in text[i:].splitlines(True):
        if re.match(r"\s*#\s*(if|ifdef|ifndef)\b", line):
            depth += 1
        elif re.match(r"\s*#\s*endif\b", line):
            depth -= 1
        pos += len(line)
        if depth == 0:
            return text[i:pos]
    raise AssertionError(f"{what}: unbalanced #if")


def extract(commit, shadow):
    """name -> generated source, the TRUE code of `commit`"""
    fxcmd = _need(commit, f"{SRC}/fxcmd.h")
    fxglide = _need(commit, f"{SRC}/fxglide.h")
    fifo = _need(commit, f"{SRC}/fifo.c")
    room = _span(fxcmd, "#elif USE_PACKET_FIFO\n", "#else\n#error \"GR_CHECK_FOR_ROOM not defined\"",
                 "fxcmd.h room", keep_end=False)
    room = room[len("#elif USE_PACKET_FIFO\n"):]
    _one(fxcmd, "#error \"GR_CHECK_FOR_ROOM not defined\"", "fxcmd.h room end")
    size = _pp_block(fxcmd, "#if GLIDE_SANITY_SIZE", "fxcmd.h GLIDE_SANITY_SIZE")
    tri = _span(fxcmd, "#define TRI_PACKET_BEGIN(", "\n#ifdef FAST_C_CLIP", "fxcmd.h TRI_*", keep_end=False)
    begin = _span(fxglide, "#ifdef GLIDE_ALT_TAB\n#define GR_BEGIN_NOFIFOCHECK(name,level)",
                  "\n#define GR_RETURN(val)", "fxglide.h GR_BEGIN/GR_END", keep_end=False)
    mr_head = "void FX_CALL\n_grCommandTransportMakeRoom(const FxI32 blockSize, const char* fName, const int fLine)\n"
    makeroom = _span(fifo, mr_head, "\n}\n", "fifo.c MakeRoom")
    makeroom = makeroom.replace(mr_head, mr_head.replace("_grCommandTransportMakeRoom", "hxTrueMakeRoom"), 1)
    hwptr = _span(fifo, "unsigned long\n_grHwFifoPtr(FxBool ignored)\n", "} /* _grHwFifoPtr */", "fifo.c _grHwFifoPtr")
    slave = _span(fifo, "unsigned long\n_grHwFifoPtrSlave(FxU32 slave, FxBool ignored)\n", "} /* _grHwFifoPtr */",
                  "fifo.c _grHwFifoPtrSlave")
    out = {
        "fxcmd_room.inc": room,
        "fxcmd_size.inc": size,
        "fxcmd_tri.inc": tri,
        "fxglide_begin.inc": begin,
        "fifo_fns.inc": makeroom + "\n\n" + hwptr + "\n\n" + slave + "\n",
    }
    if shadow:
        out["fxglide_sf.inc"] = _span(
            fxglide, "#if GLIDE_SHADOWFIFO /* [retro3dfx SHADOWFIFO] */\nextern unsigned long _grShadowArmed;",
            "#endif /* __FXGLIDE_H__ */", "fxglide.h H5SF block", keep_end=False)
        out["h5shadow.h"] = _need(commit, f"{SRC}/h5shadow.h")
        out["h5shadowx.h"] = _need(commit, f"{SRC}/h5shadowx.h")
    return out


# ---------------------------------------------------------------- build and run
def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the shadow FIFO was NOT checked")
    return cc


def build(out, sources, shadow, defines=()):
    """write the generated sources into `out` and build the harness there; returns the binary"""
    out.mkdir(parents=True, exist_ok=True)
    for name, text in sources.items():
        (out / name).write_text(f"/* generated from the TRUE fork source - do not edit */\n{text}\n",
                                encoding="latin-1")
    exe = out / "h5_shadowfifo"
    cmd = [_cc(), "-std=gnu11", "-O2", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
           "-Wno-unused-but-set-variable", "-Wno-unused-label", "-Wno-unused-value",
           "-Wno-pointer-to-int-cast", "-Wno-int-to-pointer-cast",
           f"-DHX_SHADOW={1 if shadow else 0}", *defines, f"-I{out}", "-o", str(exe), str(HARNESS)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, "the harness did not build:\n" + r.stderr[-4000:]
    return exe


def run(exe, *args):
    r = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=RUN_TIMEOUT)
    lines = r.stdout.strip().splitlines()
    assert lines, f"no output (exit {r.returncode}): {r.stderr[-2000:]}"
    res = {"_out": r.stdout, "_rc": r.returncode, "_last": lines[-1]}
    for line in lines:
        if line.startswith("RESULT "):
            res.update(dict(kv.split("=", 1) for kv in line.split()[1:]))
        elif line.startswith("LOG "):
            res["_log"] = dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
    return res


def passed(res):
    return res["_rc"] == 0 and res["_last"] == "PASSED: 0 failure(s)"


def failed(res):
    return res["_rc"] != 0 and res["_last"].startswith("FAILED:")


@pytest.fixture(scope="module")
def srcs():
    if not HARNESS.exists():
        pytest.fail(f"{HARNESS} is missing")
    return {"094m": extract(SHADOW, True), "094k": extract(K094, False), "094n": extract(SHADOW_P2, True)}


@pytest.fixture(scope="module")
def exes(srcs, tmp_path_factory):
    base = tmp_path_factory.mktemp("h5sf")
    return {
        "094m": build(base / "m", srcs["094m"], True),
        "094m_nofs": build(base / "m_nofs", srcs["094m"], True, ("-DGLIDE_FIFOSTAT=0",)),
        "094k": build(base / "k", srcs["094k"], False),
        "094n": build(base / "n", srcs["094n"], True),
        "094n_nofs": build(base / "n_nofs", srcs["094n"], True, ("-DGLIDE_FIFOSTAT=0",)),
    }


# ---------------------------------------------------------------- the configurations
M2 = "cap lockwt room wrap swap pending hwptr status flush lock get"   # close: only if a backlog is left
M3 = "packet wrap"
CONFIGS = {
    # name: (harness arguments, drain types the log must show). All must pass on the TRUE code.
    # rate: dwords a chip takes per step (x1..x16 per chip); bg: chip steps per packet. Slow chips
    # fill the ring (MakeRoom's drain); fast ones leave the backlog to the cap.
    "m2_alias_4chip": ("mode=2 alias=1 chips=4 big=1 seed=1", M2),
    "m2_alias_4chip_fast": ("mode=2 alias=1 chips=4 big=1 rate=256 bg=2 seed=101", M2),
    "m2_plain_4chip": ("mode=2 alias=0 chips=4 big=1 seed=2", M2),
    "m2_plain_4chip_fast": ("mode=2 alias=0 chips=4 big=1 rate=256 bg=2 seed=102", M2),
    "m3_alias_4chip": ("mode=3 alias=1 chips=4 big=1 seed=3", M3),
    "m3_alias_4chip_fast": ("mode=3 alias=1 chips=4 big=1 rate=256 bg=2 seed=103", M3),
    "m2_alias_1chip": ("mode=2 alias=1 chips=1 big=1 seed=4", M2),
    "m2_alias_1chip_slow": ("mode=2 alias=1 chips=1 big=1 rate=1 seed=104", M2),
    "m3_plain_1chip": ("mode=3 alias=0 chips=1 big=1 seed=5", M3),
    # every packet 30-40 KB, a 32 KB cap, a 64 KB window: the cap alone would let a packet
    # overwrite bytes not yet copied; the alias drain copies everything first
    "m2_alias_big": ("mode=2 alias=1 chips=4 big=3 cap=0x8000 rate=1024 bg=4 seed=6 ops=20000", "alias " + M2),
    # a 68-80 KB packet: over the window, drained and disarmed; direct mode for the rest
    "m2_alias_huge": ("mode=2 alias=1 chips=4 big=1 huge=1 seed=7", "alias lockwt cap"),
    "m2_plain_huge": ("mode=2 alias=0 chips=4 big=1 huge=1 rate=128 seed=8", M2),
    "m2_lost": ("mode=2 alias=1 chips=4 big=1 lost=1 seed=9", "cap lockwt room wrap"),
    "m3_lost_plain": ("mode=3 alias=0 chips=1 big=1 lost=1 seed=10", M3),
    "m2_lost_fast": ("mode=2 alias=0 chips=4 big=2 lost=1 rate=256 bg=2 seed=110", "cap lockwt room wrap"),
    "m2_fence_small": ("mode=2 alias=1 chips=4 big=1 fence=0x100 rate=64 seed=11", M2),
    "m2_prearm": ("mode=2 alias=1 chips=4 big=1 prearm=1 seed=12", M2),
    # cap + 2 packets > the ring (design 4.5's bound broken on purpose): MakeRoom's drain carries it
    "m2_smallring_plain": ("mode=2 alias=0 chips=4 fifo=0x20000 cap=0x10000 big=3 seed=13 ops=20000", M2),
    "m2_smallring_alias": ("mode=2 alias=1 chips=4 fifo=0x20000 big=1 seed=14", M2),
    "m3_cap0": ("mode=3 alias=1 chips=4 cap=0 slice=0 big=1 seed=15", M3),
    "m2_cap0": ("mode=2 alias=0 chips=4 cap=0 big=1 rate=256 bg=2 seed=16", M2),
    "m2_bigcap_plain": ("mode=2 alias=0 chips=4 cap=0x7f000 big=2 rate=256 bg=2 seed=17", "lockwt room wrap swap"),
    "m2_slice_big": ("mode=2 alias=1 chips=4 cap=0x8000 slice=0x8000 big=1 rate=256 bg=2 seed=18", M2),
}
NOFS = ("m2_alias_4chip", "m3_plain_1chip", "m2_lost", "m2_alias_huge", "m2_smallring_plain", "m2_alias_big")


def _args(spec, name):
    return [name] + spec.split()


@pytest.mark.parametrize("build_", ("094m", "094n"))
@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_true_code_passes(exes, name, build_):
    spec, drains = CONFIGS[name]
    res = run(exes[build_], *_args(spec, name))
    assert passed(res), f"{name}: {res['_out'][-3000:]}"
    log = res["_log"]
    assert log["armed"] == "1" and log["refused"] == "-", log
    # every byte the shadow put on the card is in its own log line (the wrap counts its jump)
    copied = int(log["bytes_sites"]) + int(log["bytes_forced"])
    assert copied == 4 * (int(res["sh_data"]) + int(res["sh_jumps"])), (copied, res)
    for d in drains.split():
        assert f"d_{d}" in log, f"{name}: no {d} drain in {log}"
    assert int(res["regreads"]) > 0 and int(res["checks"]) > 0
    if "huge" in name and "alias" in name:
        assert log["disarm"] == "packet-over-window" and res["armed_at_end"] == "0", log
    else:
        assert log["disarm"] == "-", log
        assert int(log["wraps"]) > 0 and int(res["sh_jumps"]) == int(log["wraps"]), "the shadow never wrapped"
    if "lost" in name:
        assert int(res["epochs"]) > 1 and int(log["recycles"]) > 0 and int(log["discards"]) > 0, log
        assert int(res["lost_stores"]) == 0
        # (7b): the chips were run out at every loss and each stopped on a packet boundary
        assert int(res["lost_checks"]) > 0 and res["lost_split"] == "0", res
    else:
        assert log["discards"] == "0" and log["recycles"] == "0", log
    if int(res["mode"]) == 3:
        assert "d_lockwt" not in log and "d_cap" not in log and "d_alias" not in log, log


@pytest.mark.parametrize("build_", ("094m_nofs", "094n_nofs"))
@pytest.mark.parametrize("name", NOFS)
def test_true_code_passes_without_fifostat(exes, name, build_):
    """the plain GR_CHECK_FOR_FENCE / GR_END variants (GLIDE_FIFOSTAT=0) carry the same hooks"""
    res = run(exes[build_], *_args(CONFIGS[name][0], name))
    assert passed(res), f"{name}: {res['_out'][-3000:]}"


OFF_RUNS = ("chips=4 big=1 seed=21", "chips=1 big=2 seed=22 ops=40000",
            "chips=4 fifo=0x20000 big=3 seed=23 ops=8000", "chips=4 big=1 prearm=1 seed=24 ops=20000",
            "chips=4 big=1 rate=256 bg=2 seed=25")


@pytest.mark.parametrize("spec", OFF_RUNS)
def test_off_stores_exactly_094k(exes, spec):
    """FX_GLIDE_SHADOWFIFO unset: the same card stores, values and fences, in the same order"""
    args = ["off", "mode=0"] + spec.split()
    k = run(exes["094k"], *args)
    runs = [run(exes[b], *args) for b in ("094m", "094m_nofs", "094n", "094n_nofs")]
    for r in [k] + runs:
        assert passed(r), r["_out"][-2000:]
    assert int(k["jumps"]) > 0, "the run never wrapped: the wrap is not compared"
    for key in ("trace", "stores", "fences", "jumps", "data", "stream", "makerooms", "regreads"):
        assert all(r[key] == k[key] for r in runs), (key, k[key], [r[key] for r in runs])
    for r in runs:
        assert "_log" not in r and int(r["sh_data"]) == 0
    # 094n off reads no clock and starts no trickle
    assert runs[2]["tsc_reads"] == "0" and runs[2]["trickles"] == "0", runs[2]


def test_stream_is_the_same_in_every_mode(exes):
    """the chips consume the same stream whether the FIFO is written directly or through the shadow"""
    for seed in (31, 32):
        base = None
        for build_, mode in (("094m", 0), ("094m", 2), ("094m", 3), ("094n", 0), ("094n", 1), ("094n", 2),
                             ("094n", 3)):
            for alias in ((0,) if mode == 0 else (0, 1)):
                for chips in (1, 4):
                    res = run(exes[build_], "same", f"mode={mode}", f"alias={alias}", f"chips={chips}",
                              "big=2", f"seed={seed}", "ops=30000")
                    assert passed(res), res["_out"][-2000:]
                    got = (res["stream"], res["data"], res["packets"])
                    if base is None:
                        base = got
                    assert got == base, (seed, mode, alias, chips, got, base)


# ---------------------------------------------------------------- mutations
# (name, generated file, old text, new text, harness arguments): each must make the harness FAIL
MUTATIONS = (
    ("copy_one_dword_past_fifoptr", "h5shadowx.h",
     "if (gc->sf.copyPtr != gc->cmdTransportInfo.fifoPtr) b = h5sfCopy(gc, gc->cmdTransportInfo.fifoPtr);",
     "if (gc->sf.copyPtr != gc->cmdTransportInfo.fifoPtr) b = h5sfCopy(gc, gc->cmdTransportInfo.fifoPtr + 1);",
     "mode=2 seed=41 ops=20000"),
    ("copy_skips_a_line", "h5shadowx.h",
     "  H5SF_WORD *p = gc->sf.copyPtr;\n  const long most",
     "  H5SF_WORD *p = gc->sf.copyPtr + 16;\n  const long most",
     "mode=2 seed=42 ops=20000"),
    ("copy_drops_a_store", "h5shadowx.h",
     "H5SF_CARD_STORE(c + 6, p[6]); H5SF_CARD_STORE(c + 7, p[7]);",
     "H5SF_CARD_STORE(c + 6, p[6]);",
     "mode=2 seed=43 ops=20000"),
    ("wrap_without_fences", "h5shadowx.h",
     "    h5sfFence(gc);\n    H5SF_CARD_STORE(H5SF_CARD_OF(gc, fp), jmp);\n    *fp = jmp;\n    h5sfFence(gc);\n",
     "    H5SF_CARD_STORE(H5SF_CARD_OF(gc, fp), jmp);\n    *fp = jmp;\n",
     "mode=2 seed=44 ops=30000"),
    ("lost_context_still_copies", "h5shadowx.h",
     "  if (h5sfLost(gc)) { h5sfDiscard(gc); return; }\n  h5sfDrainAll(gc, type);",
     "  h5sfDrainAll(gc, type);",
     "mode=2 lost=1 seed=45 ops=30000"),
    ("no_cap", "h5shadowx.h",
     "  end = h5sfCapEnd((unsigned long) gc->sf.copyPtr, (unsigned long) fp, gc->sf.cap, gc->sf.keep);",
     "  end = (unsigned long) gc->sf.copyPtr;",
     "mode=2 alias=0 seed=46 ops=20000"),
    ("no_packet_end_in_gr_check_size", "fxcmd_size.inc",
     "#  define GR_CHECK_SIZE() do { H5SF_PACKET_END(gc); /* [retro3dfx SHADOWFIFO] */ if (H5FS_ON())",
     "#  define GR_CHECK_SIZE() do { if (H5FS_ON())",
     "mode=3 seed=47 ops=20000"),
    ("no_packet_end_in_gr_end", "fxglide_begin.inc",
     "#define GR_END()        {H5SF_PACKET_END(gc); GR_TRACE_EXIT(myName);}",
     "#define GR_END()        {GR_TRACE_EXIT(myName);}",
     "mode=3 seed=48 ops=20000"),
    ("no_write_through_under_a_lock", "fxglide_sf.inc",
     "((__gc)->sf.wtAlways || (__gc)->cmdTransportInfo.lfbLockCount)",
     "((__gc)->sf.wtAlways)",
     "mode=2 seed=49 ops=20000"),
    ("lost_context_no_recycle", "h5shadowx.h",
     "      gc->cmdTransportInfo.fifoPtr = gc->cmdTransportInfo.fifoStart;\n"
     "      gc->cmdTransportInfo.lastFence = gc->cmdTransportInfo.fifoStart;\n"
     "      gc->sf.copyPtr = gc->cmdTransportInfo.fifoStart;\n      gc->sf.recycles++;",
     "      gc->sf.recycles++;",
     "mode=2 lost=1 seed=50 ops=30000"),
    ("no_alias_drain", "h5shadowx.h",
     "  if (h5sfAliasDrain(backlog, (unsigned long) writeSize, gc->sf.window)) {",
     "  if (0 && h5sfAliasDrain(backlog, (unsigned long) writeSize, gc->sf.window)) {",
     "mode=2 alias=1 big=3 cap=0x8000 rate=1024 bg=4 seed=51 ops=20000"),
    # MakeRoom's own drain is backed by _grHwFifoPtr's (design 4.5: belt and braces), so the
    # mutation takes all three: the read pointers are then polled with bytes still in the mirror
    ("no_drain_before_makeroom_polls", "fifo_fns.inc",
     "          _grShadowDrain(gc, H5SF_D_ROOM); /* [retro3dfx SHADOWFIFO] */",
     "          (void) 0;",
     "mode=2 alias=0 fifo=0x20000 cap=0x10000 big=3 seed=52 ops=20000",
     ("  H5SF_DRAIN(gc, H5SF_D_HWPTR); /* [retro3dfx SHADOWFIFO] the read pointer is read: every byte to the card first */",
      "  (void) 0;"),
     ("  H5SF_DRAIN(gc, H5SF_D_HWPTR); /* [retro3dfx SHADOWFIFO] */\n", "  (void) 0;\n")),
    ("no_fence_at_arm", "h5shadowx.h",
     "  h5sfFence(gc);\n  gc->sf.on = 1;",
     "  gc->sf.on = 1;",
     "mode=2 prearm=1 seed=53 ops=2000"),
    ("wrap_not_shadowed", "fifo_fns.inc",
     "        if (gc->sf.on) /* [retro3dfx SHADOWFIFO] (design 3.4); the jump is kept in the mirror too */\n"
     "          _grShadowWrap(gc); /* [retro3dfx SHADOWFIFO] */\n        else /* [retro3dfx SHADOWFIFO] */\n",
     "",
     "mode=2 seed=54 ops=30000"),
    ("no_drain_in_hwfifoptr", "fifo_fns.inc",
     "  H5SF_DRAIN(gc, H5SF_D_HWPTR); /* [retro3dfx SHADOWFIFO] the read pointer is read: every byte to the card first */",
     "  (void) 0;",
     "mode=2 seed=55 ops=20000"),
    ("no_drain_in_hwfifoptrslave", "fifo_fns.inc",
     "  H5SF_DRAIN(gc, H5SF_D_HWPTR); /* [retro3dfx SHADOWFIFO] */\n",
     "  (void) 0;\n",
     "mode=2 chips=4 seed=56 ops=20000"),
    ("no_room_hook", "fxcmd_room.inc",
     "    H5SF_ROOM_HOOK(__writeSize) /* [retro3dfx SHADOWFIFO] */ \\\n    if (H5FS_ON())",
     "    if (H5FS_ON())",
     "mode=2 seed=57 ops=20000"),
    ("disarm_does_not_drain", "h5shadowx.h",
     "  if (h5sfLost(gc)) h5sfDiscard(gc); else h5sfDrainAll(gc, why == H5SF_X_CLOSE ? H5SF_D_CLOSE : H5SF_D_DISARM);",
     "  if (h5sfLost(gc)) h5sfDiscard(gc);",
     "mode=2 alias=1 seed=58 ops=20000"),
    ("cap_copies_past_fifoptr", "h5shadow.h",
     "  if (!keep) return fp;",
     "  if (!keep) return fp + H5SF_LINE;",
     "mode=2 alias=0 cap=0 seed=59 ops=20000"),
    # the reviews (2026-12-23): the reviewed build's cap - copy down to cap - slice, whole lines - ends
    # inside a packet; the boundary check (5b) must say so (EXPECT), not only the arm's keep check
    ("keep_cap_minus_slice", "h5shadowx.h",
     "  gc->sf.keep = 0;\n",
     "  gc->sf.keep = (gc->sf.cap > slice) ? gc->sf.cap - slice : 0;\n",
     "mode=2 alias=1 chips=4 big=1 rate=256 bg=2 seed=60 ops=20000"),
    # a disarm that leaves fenceLimit at INT_MIN: every room check of the direct-mode rest would run
    # FIFOSTAT's branch and never fence by count
    ("fence_limit_not_restored", "h5shadowx.h",
     "  _GlideRoot.environment.fenceLimit = gc->sf.savedFenceLimit;\n",
     "",
     "mode=2 alias=1 seed=61 ops=5000"),
    ("cap_not_clamped", "h5shadowx.h",
     "  gc->sf.cap = (cap > capMax) ? capMax : cap;\n",
     "  gc->sf.cap = cap;\n",
     "mode=2 alias=0 cap=0x80000 big=2 rate=256 bg=2 seed=62 ops=5000"),
    # review 2026-12-24: a sync drain that stores every byte and never fences passed every configuration - the
    # write-combining tail would wait in the CPU past the uncached read, the LFB access, the swap or the close
    ("drain_without_fence", "h5shadowx.h",
     "  if (gc->sf.unfenced) { h5sfFence(gc); fenced = 1; }",
     "  (void) fenced;",
     "mode=2 alias=1 chips=4 big=1 seed=1"),
)
# a mutation must be caught by the check that exists for it, not only by another one
EXPECT = {
    "keep_cap_minus_slice": "the copy pointer stands inside a packet",
    "fence_limit_not_restored": "fenceLimit is -2147483648, expected",
    "cap_not_clamped": "the arm took cap",
    "drain_without_fence": "card stores since the last card fence",
}


# where 094n moved a P1 mutation's anchor (the same rule, its own text in P2's source)
ANCHORS_094N = {
    "no_fence_at_arm": ("  h5sfFence(gc);\n  if (gc->sf.trickle) {", "  if (gc->sf.trickle) {"),
}


@pytest.mark.parametrize("build_", ("094m", "094n"))
@pytest.mark.parametrize("mut", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_is_caught(srcs, tmp_path, mut, build_):
    name, fname, old, new, spec = mut[:5]
    if build_ == "094n" and name in ANCHORS_094N:
        old, new = ANCHORS_094N[name]
    sources = dict(srcs[build_])
    for o, n in ((old, new),) + tuple(mut[5:]):
        assert sources[fname].count(o) == 1, f"{name}: the mutation's target is not in {fname} once"
        sources[fname] = sources[fname].replace(o, n)
    exe = build(tmp_path / name, sources, True)
    res = run(exe, name, *spec.split())
    assert failed(res), f"{name} was NOT caught: {res['_last']}\n{res['_out'][-1500:]}"
    if name in EXPECT:
        assert EXPECT[name] in res["_out"], f"{name} was caught, but not by its own check: {res['_out'][-1500:]}"


def test_the_reviewed_build_splits_packets(tmp_path):
    """the build the reviews read (e3c0992) armed keep = cap - slice: its cap copy ends on a 64-byte line inside
    the backlog, so a packet's header reaches the card while its payload waits in the mirror. The TRUE e3c0992
    engine in this harness must FAIL the boundary check (and nothing else need be wrong with it); the current
    pin passes the same run (test_true_code_passes, m2_alias_4chip_fast's workload)."""
    exe = build(tmp_path / "r1", extract(SHADOW_R1, True), True)
    res = run(exe, "r1", "mode=2", "alias=1", "chips=4", "big=1", "rate=256", "bg=2", "seed=101")
    assert failed(res) and "the copy pointer stands inside a packet" in res["_out"], res["_out"][-1500:]
    assert "the arm took keep" in res["_out"], res["_out"][-1500:]
    # review 1's other half: a context lost (or a program ended) with that backlog leaves the chips
    # mid-packet - the (7b) count, since the FAIL lines above use up the printed ones. m2_lost_fast's
    # workload; the pinned build passes it with lost_split=0 (test_true_code_passes)
    res = run(exe, "r1", *CONFIGS["m2_lost_fast"][0].split())
    assert failed(res) and int(res["lost_checks"]) > 0 and int(res["lost_split"]) > 0, res["_out"][-1500:]


# ---------------------------------------------------------------- P2: mode 1, the trickle (094n)
M1 = "trickle cap room wrap swap pending hwptr status flush lock get lockwt"
QUIET = "syncs=2 locks=1 swaps=2"
CONFIGS_P2 = {
    # name: (harness arguments, drain types the log must show). The simulated bus is the model's
    # unless simbw/simlead say otherwise; cpuw scales the CPU's own work between packets.
    "m1_alias_4chip": ("mode=1 alias=1 chips=4 big=1 seed=201", M1),
    "m1_alias_4chip_fast": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 seed=202", M1),
    "m1_plain_4chip_fast": ("mode=1 alias=0 chips=4 big=1 rate=256 bg=2 seed=203", M1),
    "m1_alias_1chip": ("mode=1 alias=1 chips=1 big=1 seed=204", M1),
    "m1_alias_1chip_slow": ("mode=1 alias=1 chips=1 big=1 rate=1 seed=205", "trickle room wrap"),
    # few sync points: the trickle and the cap carry the bytes
    "m1_quiet": (f"mode=1 alias=1 chips=4 big=1 rate=256 bg=2 cpuw=2000 {QUIET} seed=206", "trickle cap wrap"),
    "m1_quiet_small": (f"mode=1 alias=1 chips=4 big=0 rate=1024 bg=4 cpuw=8000 {QUIET} seed=207", "trickle cap wrap"),
    # a slice and L larger than a packet: the trickle carries most of a quiet run
    "m1_quiet_bigslice": (f"mode=1 alias=0 chips=4 big=0 rate=1024 bg=4 cpuw=8000 slice=4096 lead=4000 cap=0x8000 {QUIET} "
                          "seed=208", "trickle wrap"),
    # the knobs: a small slice and L, a slow and a fast BW, another TSC rate
    "m1_small_lead": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 slice=128 lead=200 seed=209", M1),
    "m1_bw_low": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 bw=60 seed=210", M1),
    "m1_bw_high": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 bw=2000 cpuw=100 seed=211", M1),
    "m1_tsc_slow": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 tsc=500 seed=212", M1),
    # the bus is not the model's: slower (the feedback must carry it) and faster
    "m1_bus_slower": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 simbw=115 seed=213", M1),
    "m1_bus_faster": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 simbw=460 seed=214", M1),
    "m1_bus_shallower": ("mode=1 alias=1 chips=4 big=1 rate=256 bg=2 simlead=470 seed=215", M1),
    # the cap: small, none, large (UE1's texture bursts), and the cap + 2 packets over the ring
    "m1_cap0": ("mode=1 alias=0 chips=4 cap=0 big=1 rate=256 bg=2 seed=216", "cap room wrap"),
    "m1_cap4k": ("mode=1 alias=1 chips=4 cap=0x1000 big=1 rate=256 bg=2 seed=217", M1),
    "m1_bigcap_plain": ("mode=1 alias=0 chips=4 cap=0x40000 big=2 rate=256 bg=2 seed=218", "trickle room wrap swap"),
    "m1_alias_big": ("mode=1 alias=1 chips=4 big=3 cap=0x8000 rate=1024 bg=4 seed=219 ops=20000", "alias wrap"),
    # a 68-80 KB packet: over the window, drained and disarmed; direct mode for the rest
    "m1_alias_huge": ("mode=1 alias=1 chips=4 big=1 huge=1 seed=220", "trickle"),
    "m1_smallring_plain": ("mode=1 alias=0 chips=4 fifo=0x20000 cap=0x10000 big=3 seed=221 ops=20000", "room wrap"),
    # lost contexts, a small fence limit (the 64K rule inside a trickle), the arm near the limit
    "m1_lost": ("mode=1 alias=1 chips=4 big=1 lost=1 seed=222", "trickle cap room wrap"),
    "m1_lost_fast": ("mode=1 alias=0 chips=4 big=2 lost=1 rate=256 bg=2 seed=223", "trickle cap wrap"),
    "m1_fence_small": ("mode=1 alias=1 chips=4 big=1 fence=0x40 rate=64 seed=224", M1),
    "m1_prearm": ("mode=1 alias=1 chips=4 big=1 prearm=1 seed=225", M1),
}


@pytest.mark.parametrize("name", sorted(CONFIGS_P2))
def test_p2_true_code_passes(exes, name):
    spec, drains = CONFIGS_P2[name]
    for build_ in ("094n", "094n_nofs"):
        res = run(exes[build_], *_args(spec, name))
        assert passed(res), f"{name} ({build_}): {res['_out'][-3000:]}"
        assert res.get("p2") == "1", "the harness did not build mode 1's checks"
        log = res["_log"]
        assert log["armed"] == "1" and log["refused"] == "-" and log["mode"] == "1", log
        # every byte on the card is in the log line, and the split adds up
        copied = int(log["bytes_sites"]) + int(log["bytes_forced"])
        assert copied == 4 * (int(res["sh_data"]) + int(res["sh_jumps"])), (copied, res)
        assert int(log["bytes_trickle"]) + int(log["bytes_sync"]) == int(log["bytes_sites"]), log
        assert int(log["bytes_trickle"]) == int(res["trickle_bytes"]), (log, res["trickle_bytes"])
        assert int(log["trickle_copies"]) == int(res["trickles"]), (log, res["trickles"])
        assert log["lead"] == res["lead"] and log["bw"] == res["bw"] and log["tsc"] == res["tsc"], log
        # (18) the timed cycles (6d23793): the harness's own sums, the trickle's apart
        assert (log["cyc_trickle"], log["cyc_other"], log["timed_copies"]) == (res["cyc_tr"], res["cyc_ot"], res["timed"]), log
        assert int(log["cyc_trickle"]) > 0 or int(res["trickles"]) == 0, log
        # (17) the liveness check ran where the trickle could copy
        if int(res["trickles"]) > 10:              # m1_alias_huge disarms after one trickle
            assert int(res["live_checks"]) > 0 and int(res["live_copied"]) > 0, res
        for d in drains.split():
            assert f"d_{d}" in log, f"{name}: no {d} drain in {log}"
        if "huge" in name:
            assert log["disarm"] == "packet-over-window" and res["armed_at_end"] == "0", log
        else:
            assert log["disarm"] == "-", log
            assert int(log["wraps"]) > 0 and int(res["sh_jumps"]) == int(log["wraps"]), "the shadow never wrapped"
        if "huge" not in name and "big=3" not in spec:
            assert int(res["trickles"]) > 0 and int(res["room_checks"]) > 0, res
        # the busmatch runs: the harness's own stall check ran (the bus is the model's)
        if "simbw" not in spec and "simlead" not in spec:
            assert int(res["trickle_stall"]) <= int(res["trickles"]), res
        if "lost" in name:
            assert int(log["recycles"]) > 0 and res["lost_split"] == "0", res
        # the model never had more than L outstanding by the reference
        lead = int(res["lead"])
        assert float(res["max_out"]) <= lead * 1.02 + 2, res   # the harness holds it exactly, in cycles


def test_p2_the_trickle_carries_a_quiet_run(exes):
    """with few sync points, a slice and L larger than most packets and time between them, the trickle
    sends most of the bytes - the machinery is not just correct but working"""
    res = run(exes["094n"], *_args(CONFIGS_P2["m1_quiet_bigslice"][0], "quiet"))
    assert passed(res), res["_out"][-2000:]
    log = res["_log"]
    total = int(log["bytes_sites"]) + int(log["bytes_forced"])
    assert int(log["bytes_trickle"]) > total // 2, log


def test_p2_a_slower_bus_is_caught_by_the_feedback(exes):
    """a bus at half the modelled BW: trickle copies stall and the feedback (design 5.2) marks copies slow;
    on the model's own bus no trickle copy stalls"""
    slow = run(exes["094n"], *_args(CONFIGS_P2["m1_bus_slower"][0], "slower"))
    same = run(exes["094n"], *_args(CONFIGS_P2["m1_alias_4chip_fast"][0], "same"))
    assert passed(slow) and passed(same)
    assert int(slow["trickle_stall"]) > 0 and int(slow["_log"]["slow_copies"]) > 0, slow
    assert int(same["trickle_stall"]) == 0, same


@pytest.mark.parametrize("spec", ("mode=2 alias=1 chips=4 big=1 seed=1", "mode=2 alias=0 chips=4 big=1 rate=256 bg=2 seed=102",
                                  "mode=3 alias=1 chips=4 big=1 seed=3", "mode=2 alias=1 chips=4 big=1 lost=1 seed=9",
                                  "mode=3 alias=0 chips=1 big=1 lost=1 seed=10",
                                  "mode=2 alias=1 chips=4 big=3 cap=0x8000 rate=1024 bg=4 seed=6 ops=20000"))
def test_p2_modes_2_and_3_store_exactly_what_p1_does(exes, spec):
    """094n's modes 2 and 3 are 094m's: the same card stores, values and fences in the same order, the same
    stream, the same drains (the log line minus v2's fields)"""
    m = run(exes["094m"], "m", *spec.split())
    n = run(exes["094n"], "n", *spec.split())
    assert passed(m) and passed(n), (m["_out"][-1500:], n["_out"][-1500:])
    for key in ("trace", "stores", "fences", "jumps", "data", "stream", "makerooms", "regreads", "sh_data"):
        assert m[key] == n[key], (key, m[key], n[key])
    assert n["tsc_reads"] == "0" and n["trickles"] == "0", n
    for k, v in m["_log"].items():
        if k not in ("h5shadow",):
            assert n["_log"].get(k) == v, (k, v, n["_log"].get(k))
    assert n["_log"]["bytes_trickle"] == "0" and n["_log"]["trickle_copies"] == "0", n["_log"]


def test_p1_build_refuses_mode_1_in_the_harness(exes):
    """the harness builds P1 (094m) without mode 1's checks, and says so rather than run it"""
    r = subprocess.run([str(exes["094m"]), "x", "mode=1"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "mode 1 is P2's" in r.stdout, r.stdout


# (name, generated file, old text, new text, harness arguments): each must make the harness FAIL
MUTATIONS_P2 = (
    ('trickle_ends_mid_packet', 'h5shadowx.h', '  b = h5sfCopyOut(gc, (H5SF_WORD *) (base + endOff));', '  b = h5sfCopyOut(gc, (H5SF_WORD *) (base + copyOff + budget));', 'mode=1 rate=256 bg=2 seed=71 ops=20000'),
    ('ring_take_a_line_not_a_packet_end', 'h5shadow.h', '  return best;\n}', '  return best ? limit : 0;\n}', 'mode=1 rate=256 bg=2 seed=72 ops=20000'),
    ('fence_per_slice', 'h5shadowx.h', '  H5SF_TRICKLE_END(gc, b);\n', '  H5SF_TRICKLE_END(gc, b);\n  h5sfFence(gc);\n', 'mode=1 rate=256 bg=2 seed=73 ops=20000'),
    ('budget_ignores_the_model', 'h5shadowx.h', '  budget = h5sfBudget(gc->sf.lead, gc->sf.slice, out, fpOff - copyOff);', '  budget = h5sfBudget(gc->sf.lead, gc->sf.slice, 0, fpOff - copyOff);', 'mode=1 rate=256 bg=2 cpuw=100 seed=74 ops=20000'),
    ('budget_ignores_the_slice', 'h5shadow.h', '  if (n > slice) n = slice;\n', '', 'mode=1 rate=256 bg=2 slice=128 seed=75 ops=20000'),
    ('budget_not_whole_lines', 'h5shadow.h', '  return n & ~(H5SF_LINE - 1);', '  return n;', 'mode=1 rate=256 bg=2 seed=76 ops=20000'),
    ('no_feedback', 'h5shadow.h', '  if (*slow) return full;\n', '', 'mode=1 rate=256 bg=2 simbw=115 seed=77 ops=20000'),
    ('trickle_untimed', 'h5shadowx.h', '  h5sfModelCopy(gc, now, b, 1);\n  h5sfRingDrop', '  h5sfRingDrop', 'mode=1 rate=256 bg=2 cpuw=100 seed=78 ops=20000'),
    ('other_copies_untimed', 'h5shadowx.h', '  if (!gc->sf.trickle) return h5sfCopyOut(gc, end);', '  return h5sfCopyOut(gc, end);', 'mode=1 rate=256 bg=2 cpuw=100 seed=79 ops=20000'),
    ('a_second_clock_read', 'h5shadowx.h', '  h5sfRingPush(&gc->sf, copyOff, fpOff);\n', '  h5sfRingPush(&gc->sf, copyOff, fpOff);\n  (void) H5SF_TSC();\n', 'mode=1 rate=256 bg=2 seed=80 ops=20000'),
    ('clock_in_mode_2', 'h5shadowx.h', '  if (!gc->sf.trickle) return h5sfCopyOut(gc, end);', '  if (!gc->sf.trickle) { (void) H5SF_TSC(); return h5sfCopyOut(gc, end); }', 'mode=2 rate=256 bg=2 seed=81 ops=20000'),
    ('ring_not_cleared_at_the_wrap', 'h5shadowx.h', "  h5sfRingClear(&gc->sf);                               /* the lap's packet ends are all copied */\n", '', 'mode=1 rate=256 bg=2 seed=82 ops=30000'),
    ('ring_records_inside_a_packet', 'h5shadow.h', '  s->ring[s->ringTail & (H5SF_RING - 1)] = (unsigned int) fpOff;', '  s->ring[s->ringTail & (H5SF_RING - 1)] = (unsigned int) fpOff - 4;', 'mode=1 rate=256 bg=2 seed=83 ops=20000'),
    ('feedback_threshold_wrong', 'h5shadow.h', '  *slow = (t1 - t0) > (busy >> 2) + H5SF_SLOW_CYC;', '  *slow = (t1 - t0) > busy * 4 + H5SF_SLOW_CYC;', 'mode=1 rate=256 bg=2 simbw=115 seed=84 ops=20000'),
    ('drain_not_queued_behind', 'h5shadow.h', '  t = ((tDrain > t0) ? tDrain : t0) + busy;', '  t = t0 + busy;', 'mode=1 rate=256 bg=2 cpuw=100 seed=85 ops=20000'),
    ('model_not_capped_at_l', 'h5shadow.h', '  return (t < full) ? t : full;', '  return t;', 'mode=1 rate=256 bg=2 simbw=460 seed=86 ops=20000'),
    ('mode1_never_trickles', 'h5shadowx.h', '  gc->sf.trickle = (mode == H5SF_MODE_TRICKLE && gc->sf.ring', '  gc->sf.trickle = (0 && gc->sf.ring', 'mode=1 rate=256 bg=2 seed=87 ops=20000'),
    ('mode2_trickles', 'h5shadowx.h', '  gc->sf.trickle = (mode == H5SF_MODE_TRICKLE && gc->sf.ring', '  gc->sf.trickle = (mode != H5SF_MODE_BISECT && gc->sf.ring', 'mode=2 rate=256 bg=2 seed=88 ops=20000'),
    ('mode1_no_cap', 'h5shadowx.h', '  end = h5sfCapEnd((unsigned long) gc->sf.copyPtr, (unsigned long) fp, gc->sf.cap, gc->sf.keep);', '  end = (unsigned long) gc->sf.copyPtr;', 'mode=1 alias=0 seed=89 ops=20000'),
    ('trickle_before_the_alias_window', 'h5shadowx.h', '  if (h5sfAliasDrain(backlog, (unsigned long) writeSize, gc->sf.window)) {', '  if (gc->sf.trickle) h5sfTrickle(gc, fp);\n  if (h5sfAliasDrain(backlog, (unsigned long) writeSize, gc->sf.window)) {', 'mode=1 alias=1 big=3 cap=0x8000 rate=1024 bg=4 seed=90 ops=20000'),
    ('model_starts_empty', 'h5shadowx.h', '    gc->sf.tDrain = H5SF_TSC() + gc->sf.leadCyc;', '    gc->sf.tDrain = H5SF_TSC();', 'mode=1 rate=256 bg=2 seed=91 ops=2000'),
    # the two reviews (2026-12-24). The sync drain's fence is a trickle's only flush (its copies end mid-line)
    ('mode1_drain_without_fence', 'h5shadowx.h', '  if (gc->sf.unfenced) { h5sfFence(gc); fenced = 1; }',
     '  if (gc->sf.unfenced && !gc->sf.trickle) { h5sfFence(gc); fenced = 1; }',
     'mode=1 alias=1 chips=4 big=1 rate=256 bg=2 seed=301 ops=20000'),
    # every ring entry lies in (copy, fp]: a push that keeps the copied entries leaves a stale head, and every
    # later room check misses - mode 1 runs as mode 2 with no wrong copy
    ('ring_push_does_not_drop', 'h5shadow.h', '  h5sfRingDrop(s, copyOff);\n  if (fpOff <= copyOff) return;',
     '  if (fpOff <= copyOff) return;', 'mode=1 alias=0 chips=4 big=0 rate=1024 bg=4 cpuw=8000 slice=4096 lead=4000 '
     'cap=0x8000 syncs=2 locks=1 swaps=2 seed=208'),
    # efficiency faults: each is safe and sends less than the policy allows (liveness, check 17)
    ('ready_waits_until_empty', 'h5shadow.h', '  return (tDrain > d) ? tDrain - d : 0;', '  return tDrain;',
     'mode=1 rate=256 bg=2 seed=302 ops=20000'),
    ('ring_four_lines_apart', 'h5shadow.h', '  if (n && (fpOff < s->ringLast + H5SF_LINE || n >= H5SF_RING)) return;',
     '  if (n && (fpOff < s->ringLast + 4 * H5SF_LINE || n >= H5SF_RING)) return;', 'mode=1 rate=256 bg=2 seed=303 ops=20000'),
    ('ring_never_records', 'h5shadow.h', '  h5sfRingDrop(s, copyOff);\n  if (fpOff <= copyOff) return;',
     '  h5sfRingDrop(s, copyOff);\n  if (1) return;', 'mode=1 rate=256 bg=2 seed=304 ops=20000'),
    ('miss_at_a_line', 'h5shadowx.h', '  if (h5sfRingFirst(&gc->sf, fpOff) - copyOff > gc->sf.slice) {',
     '  if (h5sfRingFirst(&gc->sf, fpOff) - copyOff > H5SF_LINE) {', 'mode=1 rate=256 bg=2 seed=305 ops=20000'),
    ('half_budget', 'h5shadowx.h', '  budget = h5sfBudget(gc->sf.lead, gc->sf.slice, out, fpOff - copyOff);',
     '  budget = (h5sfBudget(gc->sf.lead, gc->sf.slice, out, fpOff - copyOff) / 2) & ~(H5SF_LINE - 1);',
     'mode=1 rate=256 bg=2 seed=306 ops=20000'),
    # the log line's timed cycles (6d23793): the trickle's and the rest, apart
    ('cyc_swapped', 'h5shadowx.h', '  if (trickle) gc->sf.cycTrickle += took; else gc->sf.cycOther += took;',
     '  if (!trickle) gc->sf.cycTrickle += took; else gc->sf.cycOther += took;', 'mode=1 rate=256 bg=2 seed=307 ops=5000'),
    ('timed_not_counted', 'h5shadowx.h', '  gc->sf.timedCopies++;\n', '', 'mode=1 rate=256 bg=2 seed=308 ops=5000'),
)
# a mutation must be caught by the check that exists for it, not only by another one
EXPECT_P2 = {
    "trickle_ends_mid_packet": "a trickle copy ends inside a packet",
    "ring_take_a_line_not_a_packet_end": "a trickle copy ends inside a packet",
    "fence_per_slice": "takes no fence per slice",
    "budget_ignores_the_model": "more than L",
    "budget_ignores_the_slice": "at most the slice",
    "budget_not_whole_lines": "whole 64-byte lines",
    "no_feedback": "the reference at",
    "trickle_untimed": "the model let more than L be outstanding",
    "other_copies_untimed": "the model let more than L be outstanding",
    "a_second_clock_read": "reads the clock at most once",
    "clock_in_mode_2": "a TSC read while the trickle is not armed",
    "ring_not_cleared_at_the_wrap": "the packet-end ring holds",
    "ring_records_inside_a_packet": "a trickle copy ends inside a packet",
    "feedback_threshold_wrong": "(the feedback rule)",
    "drain_not_queued_behind": "the reference at",
    "model_not_capped_at_l": "the reference at",
    "mode1_never_trickles": "the arm in mode 1 set trickle 0",
    "mode2_trickles": "the arm in mode 2 set trickle 1",
    "mode1_no_cap": "over the cap",
    "model_starts_empty": "it must start full",
    "mode1_drain_without_fence": "card stores since the last card fence",
    "ring_push_does_not_drop": "the packet-end ring holds a copied entry",
    "ready_waits_until_empty": "the trickle does less than the model lets it",
    "ring_four_lines_apart": "the trickle does less than the model lets it",
    "ring_never_records": "the trickle does less than the model lets it",
    "miss_at_a_line": "the trickle does less than the model lets it",
    "half_budget": "the trickle does less than the model lets it",
    "cyc_swapped": "the log counts cyc_trickle",
    "timed_not_counted": "the log counts cyc_trickle",
}


@pytest.mark.parametrize("mut", MUTATIONS_P2, ids=[m[0] for m in MUTATIONS_P2])
def test_p2_mutation_is_caught(srcs, tmp_path, mut):
    name, fname, old, new, spec = mut[:5]
    sources = dict(srcs["094n"])
    assert sources[fname].count(old) == 1, f"{name}: the mutation's target is not in {fname} once"
    sources[fname] = sources[fname].replace(old, new)
    exe = build(tmp_path / name, sources, True)
    res = run(exe, name, *spec.split())
    assert failed(res), f"{name} was NOT caught: {res['_last']}\n{res['_out'][-1500:]}"
    if name in EXPECT_P2:
        assert EXPECT_P2[name] in res["_out"], f"{name} was caught, but not by its own check: {res['_out'][-1500:]}"
