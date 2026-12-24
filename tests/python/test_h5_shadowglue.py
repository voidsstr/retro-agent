"""h5 Glide SHADOWFIFO P1 (FX_GLIDE_SHADOWFIFO=2|3): the TRUE glue against a simulated kernel32 and registry.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow, the
clean-room lane (NOT the vintage retro-3dfx Glide). Built and host-tested; NOT run on silicon.
Design: voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md (9.1 the switch, 9.3 the tests).

test_h5_shadowfifo.py drives the shadow's ENGINE against a simulated chip. This drives its GLUE,
shadowfifo.c - the switch and its knobs, the mirror's Win32 allocation, the refusals, the log line -
which is where the two reviews of 2026-12-23 found two faults the engine harness cannot see:
  * the aliased mirror's section handle lived in ONE global: a second context's arm overwrote it
    (the first handle leaked for the life of the process) and the first context's close closed the
    second's; and
  * the four knobs were handed to h5sfConfigure as four hwcGetenv answers, which point into ONE
    static buffer when they come from the registry (minihwc's strval).
The TRUE code is read from a clone's object store at test time (git show <commit>:<path>; no fork
source is copied into this repo) - shadowfifo.c, h5shadow.h, h5shadowx.h, fxglide.h's H5SF block,
fxcmd.h's FIFO_END_ADJUST and minihwc.c's Win32 hwcGetenv - and compiled into
tests/native/harness/h5_shadowglue.c, whose fakes follow Win32's rules (a section lives while its
handle is open or a view maps it; RegQueryValueEx copies a value whatever its type and answers
ERROR_MORE_DATA when it does not fit). What the harness checks on every run is listed at its top.

Here: every case in CASES on the pinned build (h5shadow_support.SHADOW), each against its own
expectations - the off spellings, every refusal, every Win32 failure path, the registry knobs, the
log lines, two contexts; the reviewed build (SHADOW_R1, e3c0992) FAILS the two cases that encode
the reviews' findings; every mutation in MUTATIONS is caught; and golden_lines.txt in the gate
folder (the log lines sfstep.py's selftest judges) is what the TRUE glue writes today.

  python3 tests/python/test_h5_shadowglue.py --golden    rewrite golden_lines.txt from the pinned build
Skips loudly without a clone that has the commits or without a host C compiler.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import ROOT, SRC, SHADOW, SHADOW_R1, need as _need  # noqa: E402

HARNESS = ROOT / "tests" / "native" / "harness" / "h5_shadowglue.c"
GOLDEN = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/glide094m_shadow/golden_lines.txt"
MINIHWC = "glide3x/h5/minihwc/minihwc.c"
RUN_TIMEOUT = 120
MAX_PATH = 260


def _one(text, needle, what):
    n = text.count(needle)
    assert n == 1, f"{what}: {needle[:70]!r} occurs {n} times (the extraction no longer fits the source)"
    return text.index(needle)


def _span(text, start, end, what):
    """from `start` (unique) to the first `end` after it, `end` excluded"""
    i = _one(text, start, what)
    j = text.find(end, i + len(start))
    assert j >= 0, f"{what}: no {end[:40]!r} after the start"
    return text[i:j]


def extract(commit):
    """name -> generated source: the TRUE glue of `commit` and what it includes"""
    fxglide = _need(commit, f"{SRC}/fxglide.h")
    fxcmd = _need(commit, f"{SRC}/fxcmd.h")
    hwc = _need(commit, MINIHWC)
    sf = _span(fxglide, "#if GLIDE_SHADOWFIFO /* [retro3dfx SHADOWFIFO] */\nextern unsigned long _grShadowArmed;",
               "#endif /* __FXGLIDE_H__ */", "fxglide.h H5SF block")
    adjust = re.findall(r"^#define FIFO_END_ADJUST\b.*$", fxcmd, re.M)
    assert len(adjust) == 1, f"fxcmd.h: {len(adjust)} FIFO_END_ADJUST definitions"
    head = "#if __WIN32__\nchar *\nhwcGetenv(const char *a) \n{\n"
    getenv = _span(hwc, head, "\n#elif (GLIDE_PLATFORM & GLIDE_OS_UNIX)\nextern char *file_getenv",
                   "minihwc.c Win32 hwcGetenv")[len("#if __WIN32__\n"):]
    assert "static char strval[255];" in getenv, "minihwc.c hwcGetenv: its one buffer is not where it was"
    return {
        "shadowfifo_true.c": _need(commit, f"{SRC}/shadowfifo.c"),
        "h5shadow.h": _need(commit, f"{SRC}/h5shadow.h"),
        "h5shadowx.h": _need(commit, f"{SRC}/h5shadowx.h"),
        "fxglide_sf.inc": sf,
        "fxcmd.h": adjust[0] + "\n",
        "fxglide.h": '#include "fxglide_sf.inc"\n',
        "minihwc_getenv.inc": getenv + "\n}\n",
        "3dfx.h": "", "glidesys.h": "", "fxdll.h": "", "glide.h": "",
    }


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the shadow FIFO's glue was NOT checked")
    return cc


def build(out, sources, defines=()):
    out.mkdir(parents=True, exist_ok=True)
    for name, text in sources.items():
        (out / name).write_text(f"/* generated from the TRUE fork source - do not edit */\n{text}\n",
                                encoding="latin-1")
    exe = out / "h5_shadowglue"
    cmd = [_cc(), "-std=gnu11", "-O1", "-g", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
           "-Wno-unused-but-set-variable", "-Wno-pointer-to-int-cast", "-Wno-int-to-pointer-cast",
           "-Wno-pointer-sign", *defines, f"-I{out}", "-o", str(exe), str(HARNESS)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, "the glue harness did not build:\n" + r.stderr[-4000:]
    return exe


# ---------------------------------------------------------------- the cases
A2 = ["env:FX_GLIDE_SHADOWFIFO=2"]
OPEN_ARMED = {"at": "open", "armed": "1", "refused": "-", "disarm": "-", "badknob": "0", "pid": "4242"}
CLOSE_OK = {"at": "close", "armed": "1", "refused": "-", "disarm": "-", "views": "0"}


def refused_lines(why, mode="2"):
    return [{"at": "open", "armed": "0", "refused": why, "views": "0", "fence": "0", "mode": mode},
            {"at": "close", "armed": "0", "refused": why, "views": "0", "mode": mode}]


def C(args, ops, cfg=None, ctx=None, result=None, lines=(), defines=(), log=True, extra=None, why=""):
    """args: harness arguments ({log} = the log path); ops; expectations: cfg / ctx {n: fields} / result
    (subsets of the harness's CFG / CTX / RESULT lines), lines (the log, line by line, each a subset of its
    fields; None = no log file at all)"""
    return {"args": list(args), "ops": ops, "cfg": cfg or {}, "ctx": ctx or {}, "result": result or {},
            "lines": lines, "defines": tuple(defines), "log": log, "extra": extra, "why": why}


LONG_CAP = "0x" + "0" * 61 + "12"          # 65 characters, a number: never cut to its first 63
CAP_63 = "0x" + "0" * 57 + "2000"          # 63 characters: the longest kept
LONG_MODE = "0" * 63 + "2"                 # 64 characters

CASES = {
    # off, in every spelling: no kernel32 call, gc->sf all zero, no log (the log path is set)
    "off_unset": C([], "o1w1d1c1", cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}}, result={"calls": "0"},
                   lines=None),
    "off_empty": C(["env:FX_GLIDE_SHADOWFIFO="], "o1w1d1c1", cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}},
                   result={"calls": "0"}, lines=None),
    "off_0": C(["env:FX_GLIDE_SHADOWFIFO=0"], "o1w1t1c1", cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}},
               result={"calls": "0"}, lines=None),
    "off_00": C(["env:FX_GLIDE_SHADOWFIFO=00"], "o1w1c1", cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}},
                result={"calls": "0"}, lines=None),
    "off_0x0": C(["env:FX_GLIDE_SHADOWFIFO=0x0"], "o1w1c1", cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}},
                 result={"calls": "0"}, lines=None),
    "off_reg_0": C(["hkcu:FX_GLIDE_SHADOWFIFO=0", "hkcu:FX_GLIDE_SHADOWFIFO_CAP=8192"], "o1w1c1",
                   cfg={"requested": "0"}, ctx={1: {"sfzero": "1"}}, result={"calls": "0"}, lines=None),
    # armed
    "arm_alias": C(A2, "o1w1w1d1w1c1", cfg={"requested": "1", "mode": "2", "alias": "1", "badknob": "0"},
                   ctx={1: {"on": "0", "refused": "-", "disarm": "-", "keep": "0", "cap": "16384", "slice": "896",
                            "window": "65536", "opens": "1"}},
                   result={"sections": "1", "sections_open": "0", "sections_alive": "0", "armed": "0"},
                   lines=[dict(OPEN_ARMED, mode="2", alias="1", views="17", cap="16384", slice="896", fence="65536",
                               open="1"),
                          dict(CLOSE_OK, mode="2", alias="1", cap="16384", fence="65536", open="1")],
                   extra=lambda L: [] if "d_swap" in L[1] and "d_packet" not in L[1] else ["d_swap / d_packet"]),
    "arm_plain": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0"], "o1w1w1d1w1c1", cfg={"alias": "0"},
                   ctx={1: {"window": "0", "keep": "0"}}, result={"sections": "0", "allocs_live": "0"},
                   lines=[dict(OPEN_ARMED, mode="2", alias="0", views="0"), dict(CLOSE_OK, alias="0")]),
    "arm_mode3": C(["env:FX_GLIDE_SHADOWFIFO=3"], "o1w1w1w1c1", cfg={"mode": "3"},
                   lines=[dict(OPEN_ARMED, mode="3", views="17"), dict(CLOSE_OK, mode="3")],
                   extra=lambda L: [] if "d_packet" in L[1] else ["mode 3's close line has no d_packet"]),
    "fence_low": C(A2 + ["fence=8"], "o1w1d1c1", ctx={1: {"on": "0"}}, result={"fence": "8"},
                   lines=[dict(OPEN_ARMED, fence="16"), dict(CLOSE_OK, fence="16")],
                   why="a FX_GLIDE_FENCE_LIMIT under 16 is clamped for the card side; the real one comes back"),
    # disarmed at run time
    "transport": C(A2, "o1w1w1t1w1d1c1", ctx={1: {"on": "0", "disarm": "transport"}},
                   lines=[dict(OPEN_ARMED), dict(CLOSE_OK, disarm="transport")]),
    "window": C(A2, "o1w1W1w1c1", ctx={1: {"on": "0", "disarm": "packet-over-window"}},
                lines=[dict(OPEN_ARMED), dict(CLOSE_OK, disarm="packet-over-window")]),
    "window_plain": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0"], "o1w1W1w1c1", ctx={1: {"disarm": "-"}},
                      lines=[dict(OPEN_ARMED, alias="0"), dict(CLOSE_OK, alias="0", disarm="-")],
                      why="a plain mirror has no window: the big packet stays shadowed"),
    "reopen": C(A2, "o1w1r1w1c1", ctx={1: {"opens": "2"}},
                lines=[dict(OPEN_ARMED, open="1"), dict(CLOSE_OK, at="reopen", open="1"),
                       dict(OPEN_ARMED, open="2"), dict(CLOSE_OK, open="2")]),
    # two contexts
    "second_refused": C(A2, "o1o2w1w2c2c1", ctx={1: {"refused": "-"}, 2: {"refused": "fence-taken", "on": "0"}},
                        result={"sections": "1", "sections_open": "0"},
                        lines=[dict(OPEN_ARMED), refused_lines("fence-taken")[0],
                               refused_lines("fence-taken")[1], dict(CLOSE_OK)],
                        why="a second context while one is armed: fenceLimit is INT_MIN, refused fence-taken"),
    "second_after_transport": C(A2, "o1w1t1o2w2c1w2c2", ctx={1: {"disarm": "transport"}, 2: {"refused": "-"}},
                                result={"sections": "2", "sections_open": "0", "sections_alive": "0"},
                                lines=[dict(OPEN_ARMED), dict(OPEN_ARMED, open="1"),
                                       dict(CLOSE_OK, disarm="transport"), dict(CLOSE_OK)],
                                why="the reviewed build's leak: context 1 aliased and given up, context 2 armed - "
                                    "one global handle"),
    # refusals
    "refuse_windowed": C(A2 + ["windowed=1"], "o1w1c1", ctx={1: {"refused": "windowed"}},
                         result={"sections": "0", "allocs_live": "0"}, lines=refused_lines("windowed")),
    "refuse_aa": C(A2 + ["pixel=2"], "o1w1c1", ctx={1: {"refused": "aa"}}, lines=refused_lines("aa")),
    "refuse_aa4": C(A2 + ["pixel=4"], "o1w1c1", ctx={1: {"refused": "aa"}}, lines=refused_lines("aa")),
    "refuse_aaf": C(A2 + ["aaf=1"], "o1w1c1", ctx={1: {"refused": "aaf"}}, lines=refused_lines("aaf")),
    "refuse_nohw": C(A2 + ["nohw=1"], "o1w1c1", ctx={1: {"refused": "nohw"}}, lines=refused_lines("nohw")),
    "refuse_bump": C(A2 + ["bump=0"], "o1w1c1", ctx={1: {"refused": "bump"}}, lines=refused_lines("bump")),
    "refuse_trickle": C(["env:FX_GLIDE_SHADOWFIFO=1"], "o1w1c1", ctx={1: {"refused": "trickle-is-p2"}},
                        lines=refused_lines("trickle-is-p2", "1")),
    "refuse_badvalue": C(["env:FX_GLIDE_SHADOWFIFO=x"], "o1w1c1", cfg={"requested": "1", "mode": "-1"},
                         ctx={1: {"refused": "badvalue"}}, lines=refused_lines("badvalue", "bad")),
    "refuse_mode4": C(["env:FX_GLIDE_SHADOWFIFO=4"], "o1w1c1", ctx={1: {"refused": "badvalue"}},
                      lines=refused_lines("badvalue", "bad")),
    "refuse_fifo": C(A2 + ["fifo=0x10000"], "o1w1c1", ctx={1: {"refused": "fifo"}}, lines=refused_lines("fifo")),
    "refuse_fence0": C(A2 + ["fence=0"], "o1w1c1", ctx={1: {"refused": "fence-taken"}},
                       lines=refused_lines("fence-taken")),
    "refuse_asm": C(A2, "o1w1c1", ctx={1: {"refused": "asm-build"}}, lines=refused_lines("asm-build"),
                    defines=("-DGLIDE_USE_C_TRISETUP=0",)),
    # Win32 failure paths: refused with the reason, nothing left behind
    "k32_missing": C(A2 + ["nok32"], "o1w1c1", ctx={1: {"refused": "kernel32"}}, result={"sections": "0"},
                     lines=None, why="no kernel32: no WriteFile either, so no log"),
    "proc_missing_alias": C(A2 + ["noproc=MapViewOfFileEx"], "o1w1c1", ctx={1: {"refused": "kernel32"}},
                            result={"sections": "0"}, lines=refused_lines("kernel32")),
    "proc_missing_plain": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0", "noproc=MapViewOfFileEx"], "o1w1d1c1",
                            ctx={1: {"refused": "-"}}, lines=[dict(OPEN_ARMED, alias="0"), dict(CLOSE_OK)]),
    "proc_missing_write": C(A2 + ["noproc=WriteFile"], "o1w1d1c1", ctx={1: {"refused": "-"}},
                            result={"sections": "1", "file_opens": "0"}, lines=None),
    "section_fail": C(A2 + ["nosection"], "o1w1c1", ctx={1: {"refused": "section"}}, result={"sections": "0"},
                      lines=refused_lines("section")),
    "views_fail": C(A2 + ["viewfail=100000"], "o1w1c1", ctx={1: {"refused": "views"}},
                    result={"sections": "1", "sections_open": "0", "view_calls": "16"}, lines=refused_lines("views")),
    "views_retry": C(A2 + ["viewfailat=5"], "o1w1d1w1c1", ctx={1: {"refused": "-"}},
                     result={"view_calls": "22", "sections": "1"}, lines=[dict(OPEN_ARMED, views="17"), dict(CLOSE_OK)],
                     why="the first range takes 4 views and fails on the 5th: undone, the second takes all 17"),
    "reserve_fail": C(A2 + ["noreserve"], "o1w1c1", ctx={1: {"refused": "views"}},
                      result={"view_calls": "0", "sections": "1"}, lines=refused_lines("views")),
    "proof_fail": C(A2 + ["noalias"], "o1w1c1", ctx={1: {"refused": "alias-proof"}},
                    result={"view_calls": "17"}, lines=refused_lines("alias-proof")),
    "plain_fail": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0", "noplain"], "o1w1c1",
                    ctx={1: {"refused": "plain-alloc"}}, lines=refused_lines("plain-alloc")),
    # the knobs: environment first, then HKCU, then HKLM - and each one copied out of hwcGetenv's buffer
    "reg_knobs": C(["hkcu:FX_GLIDE_SHADOWFIFO=2", "hkcu:FX_GLIDE_SHADOWFIFO_SLICE=128",
                    "hkcu:FX_GLIDE_SHADOWFIFO_CAP=8192", "hkcu:FX_GLIDE_SHADOWFIFO_ALIAS=0"], "o1w1d1c1",
                   cfg={"requested": "1", "mode": "2", "slice": "128", "cap": "8192", "alias": "0", "badknob": "0"},
                   ctx={1: {"cap": "8192", "slice": "128", "window": "0"}},
                   lines=[dict(OPEN_ARMED, mode="2", alias="0", views="0", cap="8192", slice="128"), dict(CLOSE_OK)],
                   why="four registry knobs, one minihwc buffer: the reviewed build read them all as one value"),
    "reg_dword": C(["hkcu:FX_GLIDE_SHADOWFIFO=2", "hkcudw:FX_GLIDE_SHADOWFIFO_SLICE=128",
                    "hkcu:FX_GLIDE_SHADOWFIFO_CAP=8192"], "o1w1c1",
                   cfg={"mode": "2", "slice": "896", "cap": "8192", "alias": "1", "badknob": "0"},
                   lines=[dict(OPEN_ARMED, slice="896", cap="8192"), dict(CLOSE_OK)],
                   why="a REG_DWORD reads as absent (and overwrites minihwc's buffer on the way)"),
    "reg_hklm": C(["hklm:FX_GLIDE_SHADOWFIFO=3"], "o1w1c1", cfg={"mode": "3"},
                  lines=[dict(OPEN_ARMED, mode="3"), dict(CLOSE_OK)]),
    "reg_hkcu_first": C(["hkcu:FX_GLIDE_SHADOWFIFO=3", "hklm:FX_GLIDE_SHADOWFIFO=2"], "o1w1c1", cfg={"mode": "3"},
                        lines=[dict(OPEN_ARMED, mode="3"), dict(CLOSE_OK)]),
    "reg_env_first": C(["env:FX_GLIDE_SHADOWFIFO=2", "hkcu:FX_GLIDE_SHADOWFIFO=3",
                        "hklm:FX_GLIDE_SHADOWFIFO_CAP=4096"], "o1w1c1", cfg={"mode": "2", "cap": "4096"},
                       lines=[dict(OPEN_ARMED, mode="2", cap="4096"), dict(CLOSE_OK)]),
    "reg_log": C(["hkcu:FX_GLIDE_SHADOWFIFO=2", "hkcu:FX_GLIDE_SHADOWFIFO_LOG={log}"], "o1w1c1", log=False,
                 lines=[dict(OPEN_ARMED), dict(CLOSE_OK)], why="the log's path from the registry, read last"),
    "knob_long_cap": C(A2 + [f"env:FX_GLIDE_SHADOWFIFO_CAP={LONG_CAP}"], "o1w1c1",
                       cfg={"badknob": "1", "cap": "16384"}, lines=[dict(OPEN_ARMED, badknob="1", cap="16384"),
                                                                   dict(CLOSE_OK)],
                       why="a knob over 63 characters is a bad knob, never a number cut short"),
    "knob_63": C(A2 + [f"env:FX_GLIDE_SHADOWFIFO_CAP={CAP_63}"], "o1w1c1", cfg={"badknob": "0", "cap": "8192"},
                 lines=[dict(OPEN_ARMED, cap="8192"), dict(CLOSE_OK)]),
    "knob_long_mode": C([f"env:FX_GLIDE_SHADOWFIFO={LONG_MODE}"], "o1w1c1", cfg={"requested": "1", "mode": "-1"},
                        ctx={1: {"refused": "badvalue"}}, lines=refused_lines("badvalue", "bad")),
    "log_too_long": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_LOG={long_log}"], "o1w1c1", log=False,
                      ctx={1: {"refused": "-"}}, result={"file_opens": "0"}, lines=None,
                      why="a log path over MAX_PATH: no log, never a path cut short"),
    "log_max_path": C(A2 + ["env:FX_GLIDE_SHADOWFIFO_LOG={max_log}"], "o1w1c1", log=False,
                      lines=[dict(OPEN_ARMED), dict(CLOSE_OK)]),
}

# the log lines sfstep.py's selftest judges: what each scenario writes (golden_lines.txt)
GOLDEN_SCENARIOS = ("arm_alias", "arm_mode3", "arm_plain", "fence_low", "transport", "window", "reopen",
                    "second_refused", "refuse_windowed", "refuse_aa", "refuse_badvalue", "knob_long_cap",
                    "proof_fail")


def paths(tmp):
    tmp = Path(tmp)
    prefix = str(tmp) + "/"
    long_log = prefix + "L" * (MAX_PATH + 1 - len(prefix))
    max_log = prefix + "M" * (MAX_PATH - len(prefix))
    assert len(long_log) == MAX_PATH + 1 and len(max_log) == MAX_PATH
    return {"log": str(tmp / "sf.log"), "long_log": long_log, "max_log": max_log}


def run_case(exe, case, tmp):
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    for f in tmp.iterdir():
        if f.is_file():
            f.unlink()
    p = paths(tmp)
    args = [a.format(**p) for a in case["args"]] + [f"ops={case['ops']}"]
    if case["log"]:
        args.append(f"env:FX_GLIDE_SHADOWFIFO_LOG={p['log']}")
    r = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=RUN_TIMEOUT, cwd=str(tmp))
    return collect(tmp, r.stdout, r.stderr, r.returncode)


def collect(tmp, stdout, stderr, rc):
    """a run's result from what the harness printed and the files in its folder (the log)"""
    out = stdout.strip().splitlines()
    res = {"_out": stdout + stderr, "_rc": rc, "_last": out[-1] if out else "", "ctx": {}}
    for line in out:
        w = line.split()
        if line.startswith("CFG "):
            res["cfg"] = dict(kv.split("=", 1) for kv in w[1:])
        elif line.startswith("CTX "):
            res["ctx"][int(w[1])] = dict(kv.split("=", 1) for kv in w[2:])
        elif line.startswith("RESULT "):
            res["result"] = dict(kv.split("=", 1) for kv in w[1:])
    files = sorted(f for f in Path(tmp).iterdir() if f.is_file())
    res["files"] = files
    logs = [f for f in files if f.name in ("sf.log",) or f.name.startswith(("L", "M"))]
    res["log_text"] = logs[0].read_bytes().decode("latin-1") if len(logs) == 1 else None
    res["log_files"] = logs
    return res


LINE_VERSION = "v1"          # P1's line; test_h5_shadowglue_p2.py sets "v2" (094n appends mode 1's fields)


def parse_line(line):
    w = line.split()
    assert w[:2] == ["h5shadow", LINE_VERSION], f"not a {LINE_VERSION} shadow log line: {line!r}"
    return dict(kv.split("=", 1) for kv in w[2:])


def problems(name, case, res):
    """what is wrong with a run against its case's expectations ([] = it verifies)"""
    out = []
    if res["_rc"] != 0 or res["_last"] != "PASSED: 0 failure(s)":
        out.append(f"the harness did not pass (exit {res['_rc']}): {res['_last']}")
    for k, v in case["cfg"].items():
        if res.get("cfg", {}).get(k) != v:
            out.append(f"CFG {k}={res.get('cfg', {}).get(k)}, want {v}")
    for n, want in case["ctx"].items():
        got = res["ctx"].get(n, {})
        for k, v in want.items():
            if got.get(k) != v:
                out.append(f"CTX {n} {k}={got.get(k)}, want {v}")
    for k, v in case["result"].items():
        if res.get("result", {}).get(k) != v:
            out.append(f"RESULT {k}={res.get('result', {}).get(k)}, want {v}")
    if case["lines"] is None:
        if res["log_files"]:
            out.append(f"a log file was written: {[f.name[:40] for f in res['log_files']]}")
    else:
        if res["log_text"] is None:
            out.append(f"no single log file (found {[f.name[:40] for f in res['files']]})")
        else:
            raw = res["log_text"]
            if raw and not raw.endswith("\r\n"):
                out.append("the log does not end in CRLF")
            lines = [ln for ln in raw.split("\r\n") if ln]
            if len(lines) != len(case["lines"]):
                out.append(f"{len(lines)} log line(s), want {len(case['lines'])}: {lines}")
            for i, (ln, want) in enumerate(zip(lines, case["lines"])):
                got = parse_line(ln)
                for k, v in want.items():
                    if got.get(k) != v:
                        out.append(f"log line {i + 1} {k}={got.get(k)}, want {v}")
            if case["extra"] and len(lines) == len(case["lines"]):
                out += case["extra"](lines)
    return out


@pytest.fixture(scope="module")
def exes(tmp_path_factory):
    if not HARNESS.exists():
        pytest.fail(f"{HARNESS} is missing")
    base = tmp_path_factory.mktemp("h5glue")
    src = extract(SHADOW)
    return {(): build(base / "c", src), ("-DGLIDE_USE_C_TRISETUP=0",): build(base / "asm", src,
                                                                         ("-DGLIDE_USE_C_TRISETUP=0",))}


@pytest.mark.parametrize("name", sorted(CASES))
def test_case(exes, tmp_path, name):
    case = CASES[name]
    res = run_case(exes[case["defines"]], case, tmp_path / "run")
    assert problems(name, case, res) == [], f"{name}: {problems(name, case, res)}\n{res['_out'][-3000:]}"


def test_the_reviewed_glue_leaks_a_section(tmp_path):
    """e3c0992 kept the aliased section's handle in one global: context 1 armed and gave the transport
    out, context 2 armed and overwrote the global - context 1's handle was never closed, and context 1's
    close closed context 2's. The pinned build passes this case (test_case[second_after_transport])."""
    exe = build(tmp_path / "r1", extract(SHADOW_R1))
    res = run_case(exe, CASES["second_after_transport"], tmp_path / "run")
    assert res["_rc"] != 0 and "handle was never closed" in res["_out"], res["_out"][-2000:]


def test_the_reviewed_glue_reads_one_registry_buffer(tmp_path):
    """e3c0992 handed h5sfConfigure four hwcGetenv answers, which all point into minihwc's one static
    buffer when they come from the registry: the knobs are not what was stored."""
    exe = build(tmp_path / "r1", extract(SHADOW_R1))
    res = run_case(exe, CASES["reg_knobs"], tmp_path / "run")
    probs = problems("reg_knobs", CASES["reg_knobs"], res)
    assert any(p.startswith(("CFG ", "log line", "no single log")) for p in probs), (probs, res["_out"][-2000:])


# ---------------------------------------------------------------- mutations
SF = "shadowfifo_true.c"


def M(old, new, case, count=1):
    return (SF, old, new, case, count)


MUTATIONS = {
    # the reviews' finding: a handle that outlives the open
    "section_handle_kept_open": M("  CloseHandle(section);\n  return r;\n", "  return r;\n", "arm_alias"),
    "section_closed_twice": M("  CloseHandle(section);\n  return r;\n",
                              "  CloseHandle(section);\n  CloseHandle(section);\n  return r;\n", "arm_alias"),
    "refusal_not_freed": M("  if (r != H5SF_R_NONE) {\n    sfgFree(gc);\n", "  if (r != H5SF_R_NONE) {\n",
                           "proof_fail"),
    "close_not_freeing": M("  if (gc->sf.viewBase)\n    sfgFree(gc);\n", "", "arm_alias"),
    "partial_views_kept": M("    while (i-- > 0)\n      sfgUnview(base + i * H5SF_WINDOW);\n", "", "views_retry"),
    "proof_skipped": M("      if (last[0] != 0x5AD0F1F0ul || mid[16383] != 0x0F1F05ADul || last[16383] != 0x0F1F05ADul) {",
                       "      if (0) {", "proof_fail"),
    "kernel32_not_checked": M("    if (!sfgValloc || !sfgVfree || (sfgCfg.alias && (!sfgMap || !sfgView || !sfgUnview)))\n"
                              "      r = H5SF_R_KERNEL32;\n", "", "proc_missing_alias"),
    "log_pending_0": M("  gc->sf.logPending = 1;\n", "  gc->sf.logPending = 0;\n", "arm_alias"),
    "off_touches_state": M("  if (!sfgCfg.requested)\n    return;",
                           "  gc->sf.opens++;\n  if (!sfgCfg.requested)\n    return;", "off_unset"),
    "transport_not_disarming": M("  if (gc && gc->sf.on)\n    _grShadowDisarm(gc, H5SF_X_TRANSPORT);\n", "",
                                 "transport"),
    "windowed_not_handed": M("  e.windowed = gc->windowed;", "  e.windowed = 0;", "refuse_windowed"),
    "pixel_sample_not_handed": M("  e.pixelSample = (int) gc->grPixelSample;", "  e.pixelSample = 1;", "refuse_aa"),
    "aaf_not_handed": M("  e.aaf = hwcAafOn != 0;", "  e.aaf = 0;", "refuse_aaf"),
    "nohw_not_handed": M("  e.noHW = _GlideRoot.environment.noHW;", "  e.noHW = 0;", "refuse_nohw"),
    "bump_not_handed": M("  e.autoBump = gc->cmdTransportInfo.autoBump;", "  e.autoBump = 1;", "refuse_bump"),
    "fence_not_handed": M("  e.fenceLimit = _GlideRoot.environment.fenceLimit;", "  e.fenceLimit = 1;",
                          "second_refused"),
    # the reviews' other finding: the knobs read through one buffer
    "knobs_share_one_buffer": M("  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n"
                                "  s = sfgKnob(\"FX_GLIDE_SHADOWFIFO_SLICE\", slice);\n"
                                "  c = sfgKnob(\"FX_GLIDE_SHADOWFIFO_CAP\", cap);\n"
                                "  a = sfgKnob(\"FX_GLIDE_SHADOWFIFO_ALIAS\", alias);\n",
                                "  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n"
                                "  s = sfgKnob(\"FX_GLIDE_SHADOWFIFO_SLICE\", mode);\n"
                                "  c = sfgKnob(\"FX_GLIDE_SHADOWFIFO_CAP\", mode);\n"
                                "  a = sfgKnob(\"FX_GLIDE_SHADOWFIFO_ALIAS\", mode);\n", "reg_knobs"),
    "knob_cut_not_refused": M("  if (v[i]) {                                  /* longer than SFG_KNOB - 1 */\n"
                              "    buf[0] = '?';\n    i = 1;\n  }\n", "", "knob_long_cap"),
    "mode_knob_cut": M("  if (v[i]) {                                  /* longer than SFG_KNOB - 1 */\n"
                       "    buf[0] = '?';\n    i = 1;\n  }\n", "", "knob_long_mode"),
    "log_path_cut": M("    if (log[i])                                /* longer than MAX_PATH: no log, never a cut path */\n"
                      "      i = 0;\n", "", "log_too_long"),
    "log_read_first": M("  log = hwcGetenv(\"FX_GLIDE_SHADOWFIFO_LOG\");\n  sfgLog[0] = 0;\n",
                        "  sfgLog[0] = 0;\n", "reg_log"),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_mutation_is_caught(tmp_path, name):
    rel, old, new, case_name, count = MUTATIONS[name]
    src = extract(SHADOW)
    assert src[rel].count(old) == count, f"{name}: the anchor occurs {src[rel].count(old)} times in {rel}"
    if name == "log_read_first":
        # the log's path read FIRST and the knobs after it: minihwc's buffer then holds the last knob
        src[rel] = src[rel].replace(old, new).replace(
            "  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n",
            "  log = hwcGetenv(\"FX_GLIDE_SHADOWFIFO_LOG\");\n  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n", 1)
    else:
        src[rel] = src[rel].replace(old, new)
    case = CASES[case_name]
    exe = build(tmp_path / name, src, case["defines"])
    res = run_case(exe, case, tmp_path / "run")
    assert problems(case_name, case, res), f"{name} was NOT caught by {case_name}:\n{res['_out'][-2000:]}"


# ---------------------------------------------------------------- golden lines
GOLDEN_HEAD = """\
# golden_lines.txt - the shadow FIFO's log lines, as OUR h5 Glide 094m writes them (fork {commit}).
# GENERATED - never edit: python3 tests/python/test_h5_shadowglue.py --golden
# The TRUE glue (shadowfifo.c, with h5shadow.h's h5sfFormat) run against a simulated Win32 by
# tests/native/harness/h5_shadowglue.c; test_h5_shadowglue.py::test_golden_lines_are_current keeps it so.
# sfstep.py's selftest judges these lines (on the box each line ends in CRLF; here in LF).
# One block per scenario: "## <scenario> <ops>: <what>", then its lines.
"""

GOLDEN_WHAT = {
    "arm_alias": "mode 2, aliased: open, packets, a swap's drain, close",
    "arm_mode3": "mode 3: every packet end drained (d_packet)",
    "arm_plain": "mode 2 with FX_GLIDE_SHADOWFIFO_ALIAS=0 (a plain mirror)",
    "fence_low": "mode 2 with FX_GLIDE_FENCE_LIMIT=8 (the card side clamped to 16)",
    "transport": "mode 2, the transport handed out (grCommandTransportInfoExt2): disarm=transport",
    "window": "mode 2, a packet over the aliased window: disarm=packet-over-window",
    "reopen": "mode 2, grSstWinOpen of a context still open: at=reopen, then a second open",
    "second_refused": "a second context while the first is armed: refused fence-taken",
    "refuse_windowed": "a windowed context: refused",
    "refuse_aa": "grPixelSample 2 (AA): refused aa",
    "refuse_badvalue": "FX_GLIDE_SHADOWFIFO=x: refused badvalue",
    "knob_long_cap": "a CAP value over 63 characters: badknob=1, the default cap",
    "proof_fail": "aliased views that do not alias: refused alias-proof",
}


def golden_text(exe, tmp):
    out = [GOLDEN_HEAD.format(commit=SHADOW[:7])]
    for name in GOLDEN_SCENARIOS:
        case = CASES[name]
        res = run_case(exe, case, Path(tmp) / name)
        probs = problems(name, case, res)
        assert probs == [], f"golden scenario {name}: {probs}"
        out.append(f"## {name} {case['ops']}: {GOLDEN_WHAT[name]}\n")
        out += [ln + "\n" for ln in res["log_text"].split("\r\n") if ln]
    return "".join(out)


def test_golden_lines_are_current(exes, tmp_path):
    want = golden_text(exes[()], tmp_path)
    assert GOLDEN.exists(), f"{GOLDEN} is missing: python3 {Path(__file__).relative_to(ROOT)} --golden"
    assert GOLDEN.read_text() == want, (f"{GOLDEN.name} is not what the pinned glue writes: "
                                        f"python3 {Path(__file__).relative_to(ROOT)} --golden")


if __name__ == "__main__":
    import tempfile
    if sys.argv[1:] != ["--golden"]:
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as td:
        exe = build(Path(td) / "c", extract(SHADOW))
        GOLDEN.write_text(golden_text(exe, Path(td) / "g"))
    print(f"wrote {GOLDEN}")
