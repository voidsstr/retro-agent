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
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import ROOT, SRC, SHADOW, SHADOW_R1, K094, need as _need  # noqa: E402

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
    return {"094m": extract(SHADOW, True), "094k": extract(K094, False)}


@pytest.fixture(scope="module")
def exes(srcs, tmp_path_factory):
    base = tmp_path_factory.mktemp("h5sf")
    return {
        "094m": build(base / "m", srcs["094m"], True),
        "094m_nofs": build(base / "m_nofs", srcs["094m"], True, ("-DGLIDE_FIFOSTAT=0",)),
        "094k": build(base / "k", srcs["094k"], False),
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


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_true_code_passes(exes, name):
    spec, drains = CONFIGS[name]
    res = run(exes["094m"], *_args(spec, name))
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


@pytest.mark.parametrize("name", NOFS)
def test_true_code_passes_without_fifostat(exes, name):
    """the plain GR_CHECK_FOR_FENCE / GR_END variants (GLIDE_FIFOSTAT=0) carry the same hooks"""
    res = run(exes["094m_nofs"], *_args(CONFIGS[name][0], name))
    assert passed(res), f"{name}: {res['_out'][-3000:]}"


OFF_RUNS = ("chips=4 big=1 seed=21", "chips=1 big=2 seed=22 ops=40000",
            "chips=4 fifo=0x20000 big=3 seed=23 ops=8000", "chips=4 big=1 prearm=1 seed=24 ops=20000",
            "chips=4 big=1 rate=256 bg=2 seed=25")


@pytest.mark.parametrize("spec", OFF_RUNS)
def test_off_stores_exactly_094k(exes, spec):
    """FX_GLIDE_SHADOWFIFO unset: the same card stores, values and fences, in the same order"""
    args = ["off", "mode=0"] + spec.split()
    k = run(exes["094k"], *args)
    m = run(exes["094m"], *args)
    n = run(exes["094m_nofs"], *args)
    for r in (k, m, n):
        assert passed(r), r["_out"][-2000:]
    assert int(k["jumps"]) > 0, "the run never wrapped: the wrap is not compared"
    for key in ("trace", "stores", "fences", "jumps", "data", "stream", "makerooms", "regreads"):
        assert k[key] == m[key] == n[key], (key, k[key], m[key], n[key])
    assert "_log" not in m and int(m["sh_data"]) == 0


def test_stream_is_the_same_in_every_mode(exes):
    """the chips consume the same stream whether the FIFO is written directly or through the shadow"""
    for seed in (31, 32):
        base = None
        for mode in (0, 2, 3):
            for alias in ((0,) if mode == 0 else (0, 1)):
                for chips in (1, 4):
                    res = run(exes["094m"], "same", f"mode={mode}", f"alias={alias}", f"chips={chips}",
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
)
# a mutation must be caught by the check that exists for it, not only by another one
EXPECT = {
    "keep_cap_minus_slice": "the copy pointer stands inside a packet",
    "fence_limit_not_restored": "fenceLimit is -2147483648, expected",
    "cap_not_clamped": "the arm took cap",
}


@pytest.mark.parametrize("mut", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_is_caught(srcs, tmp_path, mut):
    name, fname, old, new, spec = mut[:5]
    sources = dict(srcs["094m"])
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
