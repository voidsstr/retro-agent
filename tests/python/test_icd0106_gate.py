"""ICD candidate 0.1.106 and its .124 gate (clean-room lane, 2026-12-23).

0.1.106 = ICD 0.1.105 (fork voidsstr/retro3dfx-gl, retro3dfx-0105 b42ed8d, DLL a73eb2b5) merged with
0.1.106-quality (retro3dfx-0106-quality 455aae9) in 61e0fb9, plus 88d45a2 (fxSetupLodBias returns at
once for a TMU no bias touched; the I4 fields moved into struct padding). Branch retro3dfx-0106,
DLL 8b5f1da7. `voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/run_gate.sh` times it against
0.1.105 on the V5 6000 and compares frames; it is written and dry-run here, NOT armed.

What this file checks, none of it over a network:
* the DLL (never committed: skipped LOUDLY when absent): md5, the build tag, the I4 log line, the
  new functions, no SSE2 anywhere, and exactly 0.1.105's imports;
* the candidate clone (gitignored: skipped LOUDLY when absent): the merge's two parents, the exit
  commit, the conflict resolutions;
* the gate, run for real in a scratch repo with python3 replaced by a recorder (0106q's harness):
  the put-back on every way out (end path, failed piece, refused or lost hold, a wedged board, a game
  that stays, a system ICD that does not install, signals INT/TERM/HUP/USR1/ALRM to the group or the
  gate alone, signals bash does not trap, signals during the put-back), the refusals before the box is
  read (a candidate DLL that is not 8b5f1da7, a bench without master's DOOM 3 close and CD-key guard),
  every box step in its own session, which ICD and which downgrade permission every piece and shot
  runs with, each piece's hold, the system ICD before every Counter-Strike and TSE round, the page
  reads around every P piece;
* the dry run (no network, every Python step under checks/guard.py), g106sum.py on synthetic sets
  (each of the eleven planted faults found by name) and on 0.1.106-quality's real Quake II rows (its
  -0.45 % must fail), the Counter-Strike warm rule on real cold and slowed rounds, DOOM 3 and TSE
  timed from frames and seconds, forced closes marked as kills, checks/benchfeat.py on master's bench
  and on benches without the allowance or the key guard, the helpers' selftests.

ICD0106_GATE_UNDER_TEST=<file> runs the harness cases on that file instead of run_gate.sh (the
gate's mutation run, README.md).
"""
import hashlib
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GREL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106"
G = REPO / GREL
GATE = G / "run_gate.sh"
README = G / "README.md"
DLL = G / "opengl32_retail_v0.1.106_8b5f1da7.dll"
DLL105 = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
CLONE = REPO / "voodoo-cleanroom/build/cand-0106/build/retro3dfx-gl"
UNDER_TEST = os.environ.get("ICD0106_GATE_UNDER_TEST")
HOST = "192.168.1.124"
ALLOW = {"main_a2/q2rt", "main_a2/q3_32_warm", "shot:q3a32r", "shot:q3a16r", "shot:rta16r"}
ORDER = "cs_a1 cs_b cs_a2 main_a1 main_b main_a2 tse_a1 d3_a1 tse_b d3_b tse_a2 d3_a2".split()
ARM = {r: ("B" if "_b" in r else "A") for r in ORDER}
DLLNAME = {"A": "opengl32_retail_v0.1.105_a73eb2b5.dll", "B": "opengl32_retail_v0.1.106_8b5f1da7.dll"}
MD5 = {"A": "a73eb2b5", "B": "8b5f1da7"}
SHOTS = [("q3a32", "A"), ("q3b32", "B"), ("q3a32r", "A"), ("q3a16", "A"), ("q3b16", "B"), ("q3a16r", "A"),
         ("rta16", "A"), ("rtb16", "B"), ("rta16r", "A"), ("q3a32L", "A"), ("q3b32L", "B")]

MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MNM = shutil.which("i686-w64-mingw32-nm")


def _gate_text():
    return Path(UNDER_TEST).read_text() if UNDER_TEST else GATE.read_text()


def _pieces(rnd):
    """[(piece, 'P'|'-', [cells])] from the gate's pieces_<round>.txt"""
    out = []
    for line in (G / f"pieces_{rnd}.txt").read_text().splitlines():
        p, pr, cells = line.split()
        out.append((p, pr, cells.split(",")))
    return out


# =================================================================== the DLL
PD_SD = re.compile(r"^(?:add|sub|mul|div|sqrt|max|min|and|andn|or|xor|cmp\w*|u?comi|shuf|"
                   r"unpck[hl]|mov[auhl]?|movmsk|movnt)(?:pd|sd)$")
CVT2 = re.compile(r"^cvtt?(?:dq2pd|dq2ps|pd2dq|pd2pi|pd2ps|pi2pd|ps2dq|ps2pd|sd2si|sd2ss|si2sd|"
                  r"ss2sd)[lq]?$")
SSE2_ALWAYS = {"movdqa", "movdqu", "movq2dq", "movdq2q", "pshufd", "pshufhw", "pshuflw",
               "punpckhqdq", "punpcklqdq", "pslldq", "psrldq", "paddq", "psubq", "pmuludq",
               "clflush", "lfence", "mfence", "movnti", "maskmovdqu", "movntdq", "movntpd", "pause"}


def _sse2(mn, ops):
    """True = an SSE2 instruction (AT&T, objdump's spelling): #UD on .124's Athlon XP (SSE1 only)."""
    if mn in SSE2_ALWAYS or CVT2.match(mn):
        return True
    xmm = "%xmm" in ops
    if xmm and PD_SD.match(mn):
        return True
    if xmm and mn.startswith("p") and not mn.startswith("prefetch"):
        return True
    return xmm and mn in ("movd", "movq")


def test_the_sse2_check_knows_sse2_from_sse1():
    assert all(_sse2(*i) for i in [("addsd", "%xmm1,%xmm0"), ("movdqu", "%xmm0,(%eax)"), ("pxor", "%xmm0,%xmm0"),
                                   ("movd", "%eax,%xmm0"), ("cvtsi2sd", "%eax,%xmm0"), ("pmuludq", "%mm1,%mm0")])
    assert not any(_sse2(*i) for i in [("addss", "%xmm1,%xmm0"), ("movaps", "%xmm0,%xmm1"), ("pxor", "%mm0,%mm0"),
                                       ("cvttss2si", "%xmm0,%eax"), ("prefetchnta", "(%eax)"), ("sfence", "")])


def _disasm(path):
    out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", str(path)],
                         capture_output=True, text=True, check=True).stdout
    funcs, cur = {}, None
    for ln in out.splitlines():
        m = re.match(r"^([0-9a-f]+) <([^>]+)>:$", ln)
        if m:
            cur = funcs.setdefault(m.group(2), [])
            continue
        m = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", ln)
        if m and cur is not None:
            mn, ops = m.group(2), m.group(3)
            if mn in ("rep", "repz", "repnz", "lock", "data16") and ops:
                mn, _, ops = ops.partition(" ")
            cur.append((int(m.group(1), 16), mn, ops.strip()))
    return funcs


def _imports(path):
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True, check=True).stdout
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


def _need_dll():
    if not DLL.exists():
        pytest.skip(f"SKIPPED LOUDLY: {DLL.name} is absent (never committed; it lives on the dev host) - "
                    f"the candidate DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("SKIPPED LOUDLY: no i686-w64-mingw32-objdump/nm - the candidate DLL was NOT checked")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest() == "8b5f1da7c7a72098219d5c37441ffd48", "not the candidate DLL"
    assert len(data) == 2941498
    return data


def test_the_candidate_dll_is_the_merge_with_the_exit_and_holds_no_sse2():
    data = _need_dll()
    assert b"[voodoo-cleanroom 0.1.106]" in data
    assert b"[voodoo-cleanroom 0.1.105]" not in data and b"[voodoo-cleanroom 0.1.106-quality]" not in data
    assert (b"lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT %g on unit %u - that unit's "
            b"texture gets it from now on (0.1.106 I4)") in data
    out = subprocess.run([MNM, str(DLL)], capture_output=True, text=True, check=True).stdout
    syms = {p[2] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3 and p[1] in "tT"}
    # 88d45a2: the rule is out of line (the exit test stays inline in each setup), texenv drops the entries
    for s in ("_fxSetupLodBiasRule", "_fxSetupLodBiasChanged", "_fxDDTexEnv", "_rgl_unsubclass",
              "_fetch_rgb_fxt1", "_wglCreateContext@4", "_wglDeleteContext@4"):
        assert s in syms, s
    funcs = _disasm(DLL)
    assert len(funcs) > 3000 and sum(len(v) for v in funcs.values()) > 200000, "the DLL was not disassembled"
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"
    # the exit: each setup compares fxShadow.sh_lbidle[tmu] with the context before calling the rule
    calls = [f for f, v in funcs.items() if any("_fxSetupLodBiasRule" in i[2] for i in v)]
    assert calls, "nothing calls fxSetupLodBiasRule"


def test_the_candidate_dll_imports_exactly_what_0_1_105_imports():
    _need_dll()
    if not DLL105.exists():
        pytest.skip(f"SKIPPED LOUDLY: {DLL105.name} absent - the imports were NOT compared")
    mine, theirs = _imports(DLL), _imports(DLL105)
    assert len(theirs) > 150, "0.1.105's import table was not read"
    assert mine == theirs, (sorted(mine - theirs), sorted(theirs - mine))


def test_the_gate_folder_holds_what_its_md5sums_say():
    n = 0
    for line in (G / "MD5SUMS").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        p = G / name.strip()
        if name.strip().endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        if p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
            n += 1
    if not n:
        pytest.skip("SKIPPED LOUDLY: no file MD5SUMS names is in this checkout (the DLL lives on the dev host) "
                    "- NOT checked")


# =================================================================== the candidate clone
def _git(*a):
    return subprocess.run(["git", "-C", str(CLONE), *a], capture_output=True, text=True, check=True).stdout.strip()


def _need_clone():
    if not (CLONE / "src/mesa/drivers/glide/fxsetup.c").is_file():
        pytest.skip(f"SKIPPED LOUDLY: the candidate clone {CLONE} is absent (gitignored) - the merge was NOT "
                    f"checked")


def test_the_merge_has_both_parents_and_the_exit_commit_sits_on_it():
    _need_clone()
    merge = "61e0fb9826dcb4d25c180ff5b690e4a1278efe38"
    assert _git("rev-parse", f"{merge}^1").startswith("b42ed8d")         # 0.1.105
    assert _git("rev-parse", f"{merge}^2").startswith("455aae9")         # 0.1.106-quality
    assert _git("rev-parse", "88d45a2^") == merge
    assert _git("merge-base", "--is-ancestor", "88d45a2", "HEAD") == ""   # check=True: 0 = an ancestor


def test_the_conflicts_resolved_to_both_parents():
    _need_clone()
    show = lambda path: _git("show", f"88d45a2:src/mesa/drivers/glide/{path}")
    fxdd, fxsetup, fxdrv, fxddtex = show("fxdd.c"), show("fxsetup.c"), show("fxdrv.h"), show("fxddtex.c")
    assert 'rgl_build_tag[] = "[voodoo-cleanroom 0.1.106]"' in fxdd
    assert '#include "fxd3psse.h"' in fxsetup and '#include "fxlodbias.h"' in fxsetup   # 0.1.105 and I4
    assert "sh_lbidle[2]" in fxsetup and "fxSetupLodBiasChanged" in fxddtex
    # the I4 fields sit after the last 0.1.105 field, not among them (the layout test measures it)
    assert fxdrv.index("GLboolean fsaa;") < fxdrv.index("lodBiasWritten")


# =================================================================== the gate, run with python3 recorded
LINKS = (
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll",
    GREL + "/opengl32_retail_v0.1.106_8b5f1da7.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll",
)
STANDINS = (
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_xstrips/xshot.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate/icdlog.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py",
    GREL + "/checks/guard.py", GREL + "/g106sum.py", GREL + "/pagereads.py", GREL + "/games_gone.py",
    GREL + "/checks/icdpick.py", GREL + "/checks/mksyn.py", GREL + "/checks/mkcells.py", GREL + "/checks/benchfeat.py",
    "scripts/benchmarks/v56k_aa_round.py", "scripts/benchmarks/v56k_bench.py", "scripts/fleet/deployhold.py",
)
# copied for real: the gate reads the pieces files itself (mapfile)
COPIES = tuple(f"{GREL}/pieces_{r}.txt" for r in ORDER) + tuple(f"{GREL}/cells_{r}.json" for r in ORDER)

# python3 as the gate sees it: record every call (and, for a round or shot, the ICD and downgrade
# permission it got); SHIM_RC_<tool>="rc1 rc2 ..." answers that tool's calls in order (the last
# repeats); a round in SHIM_FAKE_ROUNDS or a shot in SHIM_FAKE_SHOTS runs the real-Python fake.
SHIM = r'''#!/bin/bash
printf '%s\n' "$*" >> "$SHIM_LOG"
if [ "$(ps -o sid= -p $$ | tr -d ' ')" = "$$" ]; then o=own; else o=shared; fi
printf '%s %s\n' "$o" "$*" >> "$SHIM_LOG.sid"
rc_of() {
  local var="SHIM_RC_${1^^}" n=0 list
  list=${!var:-0}
  [ -f "$SHIM_LOG.n.$1" ] && n=$(cat "$SHIM_LOG.n.$1")
  echo $((n + 1)) > "$SHIM_LOG.n.$1"
  set -- $list
  shift $(( n < $# ? n : $# - 1 ))
  return $1
}
case "$*" in
  *v56k_aa_round.py*|*xshot.py*)
    printf 'allow=%s icd=%s %s\n' "${V56K_ALLOW_ICD_DOWNGRADE:-}" "$(basename "${V56K_CLEANROOM_ICD:-none}")" \
      "$*" >> "$SHIM_LOG.env";;
esac
case "$*" in
  *v56k_aa_round.py*)
    for r in $SHIM_FAKE_ROUNDS; do
      case "$*" in *"/round_$r/"*) exec "$SHIM_REAL_PY" "$SHIM_FAKE" round "$r";; esac
    done
    for r in $SHIM_FAIL_ROUNDS; do case "$*" in *"/round_$r/"*) exit 1;; esac; done
    exit 0;;
  *xshot.py*)
    for l in $SHIM_FAKE_SHOTS; do case "$*" in *"trishot.py $l "*) exec "$SHIM_REAL_PY" "$SHIM_FAKE" shot "$l";; esac; done
    exit 0;;
  *"gatebox.py hold"*) rc_of hold; exit $?;;
  *"gatebox.py alive"*) echo "ALIVE: (shim)"; rc_of alive; exit $?;;
  *"gatebox.py release"*) exit 0;;
  *games_gone.py*) rc_of games_gone; exit $?;;
  *restore_icd.py*--local*)
    if [ -n "${SHIM_SLOW_RESTORE:-}" ]; then
      echo "RESTORE START" >> "$SHIM_LOG"; sleep "$SHIM_SLOW_RESTORE"; echo "RESTORE DONE" >> "$SHIM_LOG"
    fi
    rc_of restore_local; exit $?;;
  *restore_icd.py*) rc_of restore_sys; exit $?;;
  *box_state.py*)
    n=$(( $(cat "$SHIM_LOG.n.box_state" 2>/dev/null || echo 0) + 1 ))
    if [ -n "${SHIM_SLOW_BOX:-}" ]; then
      echo "BOXSTATE START $n" >> "$SHIM_LOG"; sleep "$SHIM_SLOW_BOX"; echo "BOXSTATE DONE $n" >> "$SHIM_LOG"
    fi
    echo "box_state.py says: call $n"
    rc_of box_state; exit $?;;
  *local_glides.py*) echo "LOCAL GLIDES: (shim)"; rc_of local_glides; exit $?;;
  *pagereads.py*) echo "pagereads (shim)"; rc_of pagereads; exit $?;;
  *g106sum.py*) echo "PROBLEMS: none (shim)"; rc_of g106sum; exit $?;;
  *mkcells.py*) rc_of mkcells; exit $?;;
  *benchfeat.py*) echo "benchfeat (shim)"; rc_of benchfeat; exit $?;;
esac
exit 0
'''

# shaped like v56k_aa_round (asyncio.run, each cell a subprocess.run(capture_output=True) of an asyncio
# child - v56k_bench - inside a finally) and like trishot (asyncio.run, the game closed in a finally)
FAKE = r'''import asyncio, os, signal, subprocess, sys
LOG = os.environ["SHIM_LOG"]
BENCH_S = float(os.environ.get("SHIM_BENCH_SECONDS", "60"))
def log(s):
    with open(LOG, "a") as f:
        f.write(s + "\n")
kind, name = sys.argv[1], sys.argv[2]
async def round_():
    log(f"FAKE ROUND START {name} pid={os.getpid()} pgid={os.getpgid(0)} sid={os.getsid(0)} sigint={SIGINT0}")
    try:
        for i in range(3):
            r = subprocess.run([sys.executable, __file__, "bench", name], capture_output=True, text=True,
                               timeout=300)
            log(f"FAKE ROUND CELL {name} {i} bench rc={r.returncode}")
            await asyncio.sleep(0.1)
    finally:
        log(f"FAKE ROUND FINALLY {name}")
async def bench():
    log(f"FAKE BENCH RUNNING {name} pid={os.getpid()}")
    try:
        await asyncio.sleep(BENCH_S)
    finally:
        log(f"FAKE BENCH FINALLY {name}")
async def shot():
    log(f"FAKE SHOT START {name} pid={os.getpid()} sid={os.getsid(0)} sigint={SIGINT0}")
    try:
        await asyncio.sleep(BENCH_S)
    finally:
        log(f"FAKE SHOT FINALLY {name} (graceful_kill)")
SIGINT0 = getattr(signal.getsignal(signal.SIGINT), "__name__", str(signal.getsignal(signal.SIGINT)))
sys.exit(asyncio.run({"round": round_, "bench": bench, "shot": shot}[kind]()))
'''


def _need_tools():
    if not shutil.which("setsid"):
        pytest.skip("SKIPPED LOUDLY: no setsid on this host - the gate refuses to run here, nothing checked")
    if subprocess.run(["env", "--default-signal=INT", "true"], capture_output=True).returncode != 0:
        pytest.skip("SKIPPED LOUDLY: env --default-signal is missing - the gate refuses to run here")
    missing = [rel for rel in LINKS if not (REPO / rel).is_file()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: the gate md5-checks {missing} first and this tree does not have it - "
                    f"run_gate.sh's put-back, arms and signal handling were NOT checked")


def _gate_repo(tmp, text, pre=None):
    _need_tools()
    root = (tmp / "repo").resolve()
    g = root / GREL
    (g / "checks").mkdir(parents=True)
    (g / "run_gate.sh").write_text(text)
    for rel in LINKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            dst.symlink_to(REPO / rel)
    for rel in STANDINS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("")
    for rel in COPIES:
        shutil.copyfile(REPO / rel, root / rel)
    if pre:
        pre(g)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    (tmp / "fake.py").write_text(FAKE)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_", "V56K_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"),
               SHIM_REAL_PY=sys.executable, SHIM_FAKE=str(tmp / "fake.py"),
               GATE_STOP_WAIT="20", GATE_RETRY_WAIT="1")
    return root, g, env


def _read(tmp, suffix=""):
    p = tmp.resolve() / f"calls.log{suffix}"
    return p.read_text().splitlines() if p.exists() else []


def _pids(calls, tag):
    return [int(m.group(1)) for c in calls for m in [re.search(tag + r".* pid=(\d+)", c)] if m]


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _kill(pids):
    for pid in pids:
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)


def _run_gate(tmp, text=None, signal_at=None, sig=signal.SIGTERM, whole_group=True, second=None, burst=1,
              ignore=(), pre=None, **shim):
    """0106q's harness: run the gate with python3 recorded; signal_at=<regex>: once a recorded line
    matches, send sig to the gate's whole process group (or to run_gate.sh alone), burst times; second=
    (regex, sig): one more to the group. The gate starts with SIGINT and SIGHUP at their defaults, as
    from an operator's shell (ignore= starts it with those ignored). Returns (rc, output, calls, gate
    pid, fake processes still running when the gate ended - killed)."""
    tmp = tmp.resolve()
    root, g, env = _gate_repo(tmp, text if text is not None else _gate_text(), pre)
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})

    def dispositions():
        for s in (signal.SIGINT, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN if s in ignore else signal.SIG_DFL)
    p = subprocess.Popen(["bash", str(g / "run_gate.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True, preexec_fn=dispositions)
    try:
        for want, s, group, n in ((signal_at, sig, whole_group, burst), (second or (None, None))[:2] + (True, 1)):
            if not want:
                continue
            end = time.time() + 90
            while not any(re.search(want, c) for c in _read(tmp)):
                assert p.poll() is None and time.time() < end, f"the gate never reached {want}: {_read(tmp)[-5:]}"
                time.sleep(0.05)
            for k in range(n):
                time.sleep(0.3 if k == 0 else 0.5)
                (os.killpg if group else os.kill)(p.pid, s)
        out, _ = p.communicate(timeout=240)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    calls = _read(tmp)
    left = [pid for pid in _pids(calls, "FAKE (?:ROUND|BENCH|SHOT)") if _alive(pid)]
    _kill(left)
    return p.returncode, out, calls, p.pid, left


def _idx(calls, pat, start=0):
    for i in range(max(start, 0), len(calls)):
        if re.search(pat, calls[i]):
            return i
    return -1


def _count(calls, pat):
    return sum(bool(re.search(pat, c)) for c in calls)


GONE_CALL = r"icd0106/games_gone\.py --host 192\.168\.1\.124$"
RESTORE_LOCAL = r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.100\.dll --want aa5b20e2 --local$"
BOX_STATE_AFTER = r"box_state\.py ?$"
LOCAL_AFTER = r"local_glides\.py$"
RELEASE = r"gatebox\.py release --by icd0106/run_gate\.sh pid \d+$"
BOX_STEP = (r"icdlog\.py|v56k_aa_round\.py|restore_icd\.py|xshot\.py|games_gone\.py|box_state\.py|"
            r"local_glides\.py|pagereads\.py|gatebox\.py (?:alive|release)")


def _put_back_after(calls, start):
    """Indexes of games_gone, restore --local, box_state, local_glides in that order after start."""
    g = _idx(calls, GONE_CALL, start)
    r = _idx(calls, RESTORE_LOCAL, g)
    b = _idx(calls, BOX_STATE_AFTER, r)
    lg = _idx(calls, LOCAL_AFTER, b)
    return g, r, b, lg


def _released_last(calls):
    hold = [c for c in calls if "gatebox.py hold" in c]
    by = re.search(r"--by (icd0106/run_gate\.sh pid \d+) ", hold[0]).group(1)
    assert all(f"--by {by} " in c for c in hold), hold           # one holder name all through
    assert re.search(RELEASE, calls[-1]) and calls[-1].endswith(by), calls[-3:]


# ----------------------------------------------------------------- the end path and the refusals
def test_a_full_run_puts_the_box_back_before_it_is_marked_clean(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    g, r, b, lg = _put_back_after(calls, _idx(calls, r"framecmp\.py"))
    assert 0 < g < r < b < lg, calls[-12:]
    assert _idx(calls, r"g106sum\.py \S+ --glide d2c099dc$", lg) > lg        # the table after the box is back
    _released_last(calls)
    assert _count(calls, GONE_CALL) == 1 + 6 and _count(calls, RESTORE_LOCAL) == 1   # 6 = before each CS/TSE round
    assert "putting the box back" not in out
    # every round, every piece, every shot ran, in the plan's order
    env = _read(tmp_path, ".env")
    rounds = [re.search(r"/round_(\w+?)/(\w+)$", e).groups() for e in env if "v56k_aa_round" in e]
    assert rounds == [(rnd, p) for rnd in ORDER for p, _, _ in _pieces(rnd)]
    assert [re.search(r"trishot\.py (\w+) ", e).group(1) for e in env if "xshot" in e] == [l for l, _ in SHOTS]


def test_the_box_state_the_gate_found_decides_what_goes_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_box_state="1 0 0")     # not 0100, then 0104, then after ok
    assert rc == 0, out
    assert "box state 0104" in out
    r = _idx(calls, r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.104\.dll --want c8a1f86d --local$")
    assert r > 0 and _idx(calls, r"box_state\.py --glide 877684c2 --icd c8a1f86d$", r) > r
    assert _idx(calls, r"g106sum\.py \S+ --glide 877684c2$") > r


def test_a_box_in_neither_known_state_is_refused_untouched(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_box_state="1")
    assert rc == 1 and "is neither 094g" in out, out
    assert _idx(calls, r"gatebox\.py|games_gone|restore_icd|v56k_aa_round") == -1, calls


def test_a_glide_left_beside_a_game_is_refused_before_the_hold(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_local_glides="1")
    assert rc == 1 and "a glide3x.dll is already beside a game - not run" in out, out
    assert _idx(calls, r"gatebox\.py|games_gone|restore_icd|v56k_aa_round") == -1, calls


def test_evidence_of_an_earlier_run_is_refused_before_the_box_is_read(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, pre=lambda g: (g / "round_cs_a1").mkdir())
    assert rc == 1 and "evidence of an earlier run of this gate is here" in out, out
    assert _idx(calls, r"box_state|gatebox|v56k_aa_round") == -1, calls


def test_plan_files_that_are_not_the_plan_are_refused(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_mkcells="1")
    assert rc == 1 and "the cells/pieces files are not the plan - not run" in out, out
    assert _idx(calls, r"box_state|gatebox|v56k_aa_round") == -1, calls


def test_a_bench_without_masters_doom3_close_or_key_guard_is_refused_before_the_box_is_read(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_benchfeat="1")
    assert rc == 1 and "is not master's: no 60 s DOOM 3 close or no CD-key guard - not run" in out, out
    assert _count(calls, r"checks/benchfeat\.py$") == 1
    assert _idx(calls, r"box_state|gatebox|games_gone|restore_icd|v56k_aa_round") == -1, calls


def test_a_candidate_that_is_not_8b5f1da7_is_refused_before_anything_runs(tmp_path):
    def flip(g):                     # the candidate, one byte changed (its last: not the build tag)
        db = g / DLL.name
        data = bytearray(db.read_bytes())
        data[-1] ^= 0xFF
        db.unlink()
        db.write_bytes(bytes(data))
    rc, out, calls, _, left = _run_gate(tmp_path, pre=flip)
    assert rc == 1 and f"{DLL.name} is not 8b5f1da7 - not run" in out, out
    assert calls == [], calls


def test_a_refused_hold_touches_nothing(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_hold="3")
    assert rc == 1, out
    assert _idx(calls, r"games_gone|restore_icd|gatebox\.py release|v56k_aa_round|icdlog") == -1, calls


def test_a_hold_lost_mid_gate_stops_it_and_the_box_still_goes_back(tmp_path):
    # calls 1-3 ok (the gate's hold, the refresh before cs_a1's system ICD and before its piece); the
    # 4th - before cs_b's system ICD - finds another job's hold
    rc, out, calls, _, left = _run_gate(tmp_path, rc_hold="0 0 0 3")
    assert rc == 1, out
    assert "autodeploy hold could not be refreshed before the system ICD for round cs_b" in out
    assert _idx(calls, r"round_cs_b|xshot") == -1, calls
    g, r, b, lg = _put_back_after(calls, _idx(calls, r"round_cs_a1/all"))
    assert 0 < g < r < b < lg, calls
    _released_last(calls)


def test_a_failed_piece_ends_the_gate_and_still_puts_the_box_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, fail_rounds="main_b")
    assert rc == 1, out
    assert "!!! round main_b piece q2rt rc=1" in out and "round main_b did not finish" in out
    k = _idx(calls, r"v56k_aa_round\.py .*round_main_b/q2rt$")
    assert _idx(calls, r"round_main_b/q3_32|round_main_a2|xshot\.py", k) == -1      # nothing after it
    assert _idx(calls, r"icdlog\.py fetch \S+icdlog_main_b\.log", k) > k              # its log is still fetched
    g, r, b, lg = _put_back_after(calls, k)
    assert k < g < r < b < lg, calls
    _released_last(calls)


def test_a_game_that_stays_keeps_the_icd_untouched_and_fails_the_gate_loudly(tmp_path):
    # the six system-ICD rounds see no game; the put-back's three tries all find one
    rc, out, calls, _, left = _run_gate(tmp_path, rc_games_gone="0 0 0 0 0 0 1")
    assert rc == 1, out
    k = _idx(calls, r"framecmp\.py")
    assert _count(calls[k:], GONE_CALL) == 3
    assert _idx(calls, r"restore_icd\.py .*--local") == -1
    assert "was NOT put back" in out and "a game that loads the ICD is still running" in out
    assert _idx(calls, BOX_STATE_AFTER, k) > 0
    _released_last(calls)


def test_a_game_running_before_a_system_icd_round_stops_the_gate_without_touching_the_icd(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_games_gone="0 0 1 0")       # before cs_a2
    assert rc == 1, out
    assert "games_gone.py rc=1 - the system ICD is not touched" in out
    assert _idx(calls, r"round_cs_a2|round_main") == -1
    assert _count(calls, r"restore_icd\.py --icd \S+a73eb2b5\.dll --want a73eb2b5$") == 1   # cs_a1's only
    g, r, b, lg = _put_back_after(calls, _idx(calls, r"round_cs_b/all"))
    assert 0 < g < r < b < lg, calls


def test_a_failed_restore_is_tried_again_after_the_games_are_checked_again(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_restore_local="1 0")
    assert rc == 0, out
    first = _idx(calls, RESTORE_LOCAL)
    assert _idx(calls, GONE_CALL, first) > first and _count(calls, RESTORE_LOCAL) == 2
    assert "restore_icd.py rc=1 (try 1 of 3)" in out


def test_a_system_icd_that_does_not_install_stops_the_gate_before_its_round_and_puts_the_box_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_restore_sys="0 1")       # cs_a1's installs, cs_b's not
    assert rc == 1, out
    assert "the B ICD could not be installed as the system ICD for round cs_b" in out, out
    k = _idx(calls, r"restore_icd\.py --icd \S+8b5f1da7\.dll --want 8b5f1da7$")
    assert k > _idx(calls, r"round_cs_a1/all$") > 0
    assert _idx(calls, r"/round_cs_b/|/round_cs_a2/|/round_main|xshot\.py") == -1, calls
    g, r, b, lg = _put_back_after(calls, k)
    assert k < g < r < b < lg, calls
    _released_last(calls)


def test_a_box_not_as_found_fails_the_gate(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_box_state="0 1")
    assert rc == 1 and "!!! .124 is NOT as the gate found it" in out


def test_a_glide_left_beside_a_game_at_the_end_fails_the_gate(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_local_glides="0 1")
    assert rc == 1 and "!!! a glide3x.dll is left beside a game" in out


def test_a_wedged_board_after_a_shot_stops_the_shots_and_puts_the_box_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_alive="0 1")
    assert rc == 1, out
    assert "after shot q3b32" in out
    assert _idx(calls, r"trishot\.py q3a32r ") == -1 and _idx(calls, r"framecmp\.py") == -1
    g, r, b, lg = _put_back_after(calls, _idx(calls, r"trishot\.py q3b32 "))
    assert 0 < g < r < b < lg, calls


def test_a_board_whose_health_is_unknown_lets_the_shots_go_on(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_alive="2")
    assert rc == 0, out
    assert _count(calls, r"xshot\.py") == 11 and out.count("could not be determined - going on") == 11


def test_a_page_read_that_fails_is_reported_and_the_gate_goes_on(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_pagereads="1")
    assert rc == 0, out
    assert "pagereads.py rc=1 (main_a1/q3_32_warm before) - reported only" in out
    assert _count(calls, r"xshot\.py") == 11


# ----------------------------------------------------------------- what each step runs with
def test_every_piece_and_shot_runs_on_its_arm_with_the_downgrade_permission_only_where_needed(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    env = _read(tmp_path, ".env")
    seen, first = [], True
    for e in env:
        m = re.match(r"allow=(\S*) icd=(\S+) (.*)$", e)
        allow, icd, args = m.groups()
        if "v56k_aa_round" in args:
            rnd, piece = re.search(r"/round_(\w+?)/(\w+)$", args).groups()
            step, arm = f"{rnd}/{piece}", ARM[rnd]
            cells = dict((p, c) for p, _, c in _pieces(rnd))[piece]
            assert f"--only {','.join(cells)} " in args, args
            assert f"--cells-file {GREL}/cells_{rnd}.json " in args, args
            assert "--cfg 5 " in args and "--no-shots" in args and f"--host {HOST} " in args
            assert ("--no-reboot" not in args) == first, args       # one clean boot: the gate's first piece only
            first = False
        else:
            label = re.search(r"trishot\.py (\w+) ", args).group(1)
            step, arm = f"shot:{label}", dict(SHOTS)[label]
            assert "--lane retrogl --at 300" in args
            assert ("FX_LOD_BIAS=1" in args) == label.endswith("L")
            assert ("GL_LINEAR_MIPMAP_NEAREST" in args) == label.startswith("rt")
        assert icd == DLLNAME[arm], (step, icd)
        assert (allow == "1") == (step in ALLOW), (step, allow)
        seen.append(step)
    assert set(ALLOW) <= set(seen) and len(seen) == 30 + 11


def test_the_system_icd_is_the_rounds_arm_before_every_counter_strike_and_tse_round(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    for rnd in ORDER:
        k = _idx(calls, rf"v56k_aa_round\.py .*/round_{rnd}/")
        prev = [i for i in range(k) if re.search(r"restore_icd\.py|v56k_aa_round\.py|xshot\.py", calls[i])]
        last = calls[prev[-1]] if prev else ""
        if rnd.startswith(("cs_", "tse_")):
            arm = ARM[rnd]
            assert re.search(rf"restore_icd\.py --icd \S+{DLLNAME[arm]} --want {MD5[arm]}$", last), (rnd, last)
            assert re.search(GONE_CALL, calls[prev[-1] - 1]), (rnd, calls[prev[-1] - 1])   # no game holds it
        else:
            assert "restore_icd" not in last, (rnd, last)          # the lanes stage their own ICD


def test_page_reads_bracket_every_p_piece_and_nothing_else(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    want = [f"{rnd}/{p}" for rnd in ORDER for p, pr, _ in _pieces(rnd) if pr == "P"]
    assert len(want) == 18
    got = [re.search(r"--step (\S+) --when (\w+)$", c).groups() for c in calls if "pagereads.py" in c and "--step" in c]
    assert got == [(s, w) for s in want for w in ("before", "after")]
    for s in want:
        rnd, piece = s.split("/")
        b = _idx(calls, rf"pagereads\.py .*--step {s} --when before$")
        a = _idx(calls, rf"v56k_aa_round\.py .*/round_{rnd}/{piece}$")
        assert b < a < _idx(calls, rf"pagereads\.py .*--step {s} --when after$"), s
    cal = [i for i, c in enumerate(calls) if "pagereads.py" in c and "--calib" in c]
    assert [calls[i].split()[-1] for i in cal] == ["after_cs", "after_d3"]
    assert _idx(calls, r"/round_cs_a2/") < cal[0] < _idx(calls, r"/round_main_a1/")
    assert _idx(calls, r"/round_d3_a2/") < cal[1] < _idx(calls, r"xshot\.py")


def test_the_hold_is_refreshed_before_every_step(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    major = r"v56k_aa_round\.py|xshot\.py|pagereads\.py .*--calib|restore_icd\.py --icd \S+ --want \w+$"
    last, n = 0, 0
    for i, c in enumerate(calls):
        if re.search(major, c):
            assert any("gatebox.py hold" in x for x in calls[last:i]), f"no hold refresh before {c}"
            last, n = i, n + 1
    assert n == 30 + 11 + 2 + 6


def test_each_pieces_hold_outlasts_every_cell_timing_out(tmp_path):
    """review 1, finding 6: a piece's hold covers its cells x the 40 min cell timeout + 30 min (300 at
    least, deployhold's 720 at most); every other refresh is 300"""
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    seen = {}
    for i, c in enumerate(calls):
        m = re.search(r"v56k_aa_round\.py .*--cell-timeout (\d+) .*--only (\S+) .*/round_(\w+?)/(\w+)$", c)
        if not m:
            continue
        hold = [x for x in calls[:i] if "gatebox.py hold" in x][-1]
        minutes = int(re.search(r"--by icd0106/run_gate\.sh pid \d+ (\d+) ", hold).group(1))
        n = len(m.group(2).split(","))
        assert m.group(1) == "2400"
        assert minutes == min(720, max(300, n * 40 + 30)), (m.group(3), m.group(4), n, minutes)
        seen[f"{m.group(3)}/{m.group(4)}"] = minutes
    assert len(seen) == 30 and seen["cs_a1/all"] == 11 * 40 + 30 == max(seen.values()), seen
    assert seen["cs_b/all"] == 8 * 40 + 30 and seen["d3_a1/d3_warm"] == 300, seen
    assert sorted(seen.values())[-3:] == [350, 430, 470] and sorted(seen.values())[-4] == 300   # cs_b, main_b/q2rt
    holds = [int(re.search(r"pid \d+ (\d+) ", c).group(1)) for c in calls if "gatebox.py hold" in c]
    # every other refresh is 300; the put-back takes its own short hold (60) once
    assert sorted(set(holds)) == [60, 300, 350, 430, 470] and holds.count(60) == 1, holds
    assert sum(h > 300 for h in holds) == 3, holds
    assert "gate hold 470 min" in out


# ----------------------------------------------------------------- signals
@pytest.mark.parametrize("sig,rc_want", [(signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129),
                                         (signal.SIGUSR1, 138), (signal.SIGALRM, 142)])
def test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back(tmp_path, sig, rc_want):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                        fake_rounds="main_b")
    assert rc == rc_want, out
    bf, rf = _idx(calls, r"FAKE BENCH FINALLY main_b"), _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert 0 < bf < rf, calls                        # v56k_bench's and v56k_aa_round's finally both ran
    g, r, b, lg = _put_back_after(calls, rf)
    assert rf < g < r < b < lg, calls                # ... and only then the box was put back
    _released_last(calls)
    assert _idx(calls, r"round_main_b/q3_32|round_main_a2|xshot\.py", rf) == -1
    assert "putting the box back" in out and "SIGINT to the running step" in out
    plog = (tmp_path.resolve() / "repo" / GREL / "round_main_b" / "q2rt.log").read_text()
    assert "putting the box back" not in plog and "SIGINT to the running step" not in plog
    assert left == []
    sids = [ln.split(" ", 1) for ln in _read(tmp_path, ".sid")]
    k = max(i for i, (o, c) in enumerate(sids) if "round_main_b" in c)
    late = [(o, c) for o, c in sids[k + 1:] if re.search(BOX_STEP, c)]
    assert len(late) >= 5 and [c for o, c in late if o != "own"] == [], sids[k:]


def test_sigterm_to_the_gate_alone_stops_its_round_before_the_box_is_touched(tmp_path):
    rc, out, calls, gate, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", whole_group=False,
                                           fake_rounds="main_b")
    assert rc == 143, out
    rf = _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert rf > 0 and _idx(calls, r"games_gone|restore_icd", _idx(calls, r"FAKE BENCH RUNNING main_b")) > rf
    assert _count(calls, r"FAKE ROUND CELL main_b") == 1
    assert left == []


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGHUP])
def test_a_signal_ignored_when_the_gate_started_changes_nothing_and_the_box_still_goes_back(tmp_path, sig):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                        fake_rounds="main_b", bench_seconds="0.2", ignore=(sig,))
    assert rc == 0, out
    assert _count(calls, r"FAKE ROUND CELL main_b \d bench rc=0") == 3 * len(_pieces("main_b")), calls
    g, r, b, lg = _put_back_after(calls, _idx(calls, r"framecmp\.py"))
    assert 0 < g < r < b < lg, calls
    _released_last(calls)
    assert "stopping the gate" not in out and left == []


def test_a_shot_interrupted_closes_its_game_in_its_finally_first(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE SHOT START q3b16", fake_shots="q3b16")
    assert rc == 143, out
    sf = _idx(calls, r"FAKE SHOT FINALLY q3b16 \(graceful_kill\)")
    g, r, b, lg = _put_back_after(calls, sf)
    assert 0 < sf < g < r < b < lg, calls
    assert _idx(calls, r"trishot\.py q3a16r ", sf) == -1


def test_every_box_step_runs_in_its_own_session_with_sigint_at_its_default(tmp_path):
    rc, out, calls, gate, left = _run_gate(tmp_path, fake_rounds="cs_b", bench_seconds="0.05")
    assert rc == 0, out
    line = calls[_idx(calls, r"FAKE ROUND START cs_b")]
    pid, pgid, sid = (int(re.search(k + r"=(\d+)", line).group(1)) for k in ("pid", "pgid", "sid"))
    assert pid == pgid == sid and sid != gate
    assert "sigint=default_int_handler" in line, line


def test_every_step_that_talks_to_the_box_after_the_hold_runs_in_its_own_session(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    sids = [ln.split(" ", 1) for ln in _read(tmp_path, ".sid")]
    hold = next(i for i, (o, c) in enumerate(sids) if "gatebox.py hold" in c)
    steps = [(o, c) for o, c in sids[hold + 1:] if re.search(BOX_STEP, c)]
    assert len(steps) > 120, len(steps)
    assert [c for o, c in steps if o != "own"] == []
    assert all(o == "shared" for o, c in sids[:hold + 1])           # read-only steps before the hold: plain


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGUSR1])
def test_a_signal_during_the_final_put_back_is_reported_and_the_restore_finishes(tmp_path, sig):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", sig=sig, slow_restore="3")
    assert rc == 0, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    _released_last(calls)
    assert "a signal came while the box is being put back - ignored" in out


def test_three_signals_during_one_put_back_step_neither_cut_it_short_nor_start_it_twice(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", burst=3, slow_restore="4")
    assert rc == 0, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert out.count("a signal came while the box is being put back - ignored") == 3, out
    assert "restore_icd.py rc=" not in out and "NOT put back" not in out, out


def test_a_signal_during_the_last_box_state_reaches_neither_it_nor_its_file(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^BOXSTATE START 2$", slow_box="2")
    assert rc == 0, out
    assert _count(calls, r"^BOXSTATE DONE 2$") == 1
    after = (tmp_path.resolve() / "repo" / GREL / "box_state_after.txt").read_text()
    assert after == "box_state.py says: call 2\n", after


UNTRAPPED = "a signal the gate does not trap - bash ends with it after this"


@pytest.mark.parametrize("sig", [signal.SIGPIPE, signal.SIGXCPU, signal.SIGVTALRM])
def test_a_signal_the_gate_does_not_trap_still_stops_the_round_before_the_box_is_touched(tmp_path, sig):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                        whole_group=False, fake_rounds="main_b", bench_seconds="2")
    assert rc == -sig, out
    run, rf = _idx(calls, r"FAKE BENCH RUNNING main_b"), _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert run < rf, calls
    g, r, b, lg = _put_back_after(calls, rf)
    assert rf < g < r < b < lg and _idx(calls, r"games_gone|restore_icd", run) == g, calls
    _released_last(calls)
    assert left == [] and UNTRAPPED in out, out


def test_a_signal_the_gate_does_not_trap_mid_put_back_starts_the_put_back_over(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", sig=signal.SIGVTALRM,
                                        whole_group=False, slow_restore="3")
    assert rc == -signal.SIGVTALRM, out
    assert _count(calls, r"^RESTORE START$") == 2 and _count(calls, r"^RESTORE DONE$") == 1, calls   # stopped,
    k = _idx(calls, r"framecmp\.py")
    assert _count(calls[k:], GONE_CALL) == 2, calls                                     # then begun again
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    after = (tmp_path.resolve() / "repo" / GREL / "box_state_after.txt").read_text()
    assert after == "box_state.py says: call 2\n", after
    _released_last(calls)
    assert UNTRAPPED in out and "SIGINT to the running step" in out, out


@pytest.mark.parametrize("sig2", [signal.SIGTERM, signal.SIGUSR1])
def test_a_second_signal_while_the_exit_trap_puts_the_box_back_does_not_cut_it_short(tmp_path, sig2):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", fake_rounds="main_b",
                                        second=(r"^RESTORE START$", sig2), slow_restore="3")
    assert rc == 143, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    _released_last(calls)


# =================================================================== the dry run and the helpers
@pytest.mark.parametrize("state", ["0104", "0100"])
def test_the_dry_run_plans_every_step_and_talks_to_nothing(tmp_path, state):
    if UNDER_TEST:
        pytest.skip("the dry run checks run_gate.sh itself, not a mutant")
    _need_tools()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_", "V56K_"))}
    env.update(DRY_RUN="1", DRY_STATE=state, DRY_OUT=str(tmp_path / "dry"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run(["bash", str(GATE)], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "DRY RESULT: every step planned, nothing talked to the box" in r.stdout
    assert f"box state {state}:" in r.stdout
    assert r.stdout.count("ICD choice and downgrade guard") == 41
    assert "DRY: the gate's 41 steps are icdpick.py's plan in its order" in r.stdout
    assert "DRY: g106sum.py reports all eleven planted faults (thirteen problem lines) and exits 1" in r.stdout
    assert "benchfeat: ok" in r.stdout and "gate hold 470 min" in r.stdout
    assert "GUARD BLOCKED" not in r.stdout + r.stderr


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(m)
    return m


def test_the_speed_rule_fails_0_1_106_qualitys_real_quake_ii_cost():
    s = _load("g106sum_t", G / "g106sum.py")
    q = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0106q"
    rows = {}
    for rnd, arm in (("main_a1", "A"), ("main_b", "B"), ("main_a2", "A")):
        for d in sorted((q / f"round_{rnd}").glob("q2_32_[ab][0-9]")):
            row = s.read_row(d / "results.csv")
            rows.setdefault(arm, []).append((d.name, float(row["avg_fps"]), s.stamp_of(row)))
    assert [len(rows["A"]), len(rows["B"])] == [4, 4]
    lines, probs = s.speed_verdict(rows["A"], rows["B"], "q2_32")
    assert any("beyond A's own spread" in p for p in probs), lines         # S1
    assert any(p.startswith("Quake II: B slower than A in every pair") and "-0.45 %" in p for p in probs), lines


def test_the_speed_rule_passes_b_inside_as_spread_and_needs_a_on_both_sides():
    s = _load("g106sum_t2", G / "g106sum.py")
    from datetime import datetime, timedelta, timezone
    t = lambda m: datetime(2026, 12, 23, tzinfo=timezone.utc) + timedelta(minutes=m)
    a = [("q2_32_a1", 173.6, t(0)), ("q2_32_a2", 173.4, t(1)), ("q2_32_a3", 173.9, t(10)), ("q2_32_a4", 173.5, t(11))]
    b = [("q2_32_b1", 173.5, t(5)), ("q2_32_b2", 173.7, t(6)), ("q2_32_b3", 173.3, t(7)), ("q2_32_b4", 173.6, t(8))]
    assert s.speed_verdict(a, b, "q2_32")[1] == []
    # a B slower in every pair but by less than -0.25 % and inside A's spread: no fault
    b2 = [(n, fa - 0.2, st) for (n, _, st), (_, fa, _) in zip(b, a)]
    assert s.speed_verdict(a, b2, "q2_32")[1] == []
    # A only before B: no verdict, a problem
    early = [(n, f, t(-5 + i)) for i, (n, f, _) in enumerate(a)]
    assert any("not on both sides" in p for p in s.speed_verdict(early, b, "q2_32")[1])
    assert any("no verdict" in p for p in s.speed_verdict(a[:1], b, "rt16")[1])


def _guarded(*args, timeout=300):
    r = subprocess.run([sys.executable, str(G / "checks/guard.py"), *map(str, args)], capture_output=True,
                       text=True, timeout=timeout, cwd=str(REPO), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return r.returncode, r.stdout, r.stderr


# the eleven planted faults and the one problem line each names (two: the TSE row and Quake II)
FAULT_LINES = (
    "round_cs_b/all/cs_b3: icd md5 a73eb2b5 (want B 8b5f1da7)",                          # 1
    "round_tse_a2/all/tse_a2: no results.csv row", "speed tse: A 1 run(s), B 2",       # 2
    "I7: tse_a1 process #1 (SeriousSam.exe) wrote 193 lines, one of them x150",       # 3
    "main_a1: a 'lodbias:' line in an A (0.1.105) process",                            # 4
    "Quake III 1024x768x16: B differs from both A shots in 3 px",                     # 5
    "shot q3a32: its game log names build 0.1.106 (want 0.1.105)",                      # 6
    "control: FX_LOD_BIAS=1 made no B-specific pixel",                                 # 7
    "speed q2_32: B's mean 172.800", "Quake II: B slower than A in every pair",        # 8
    "speed d3: B's mean 11.802 is 0.118 fps below A's 11.920",                         # 9
    "RtCW 1024x768x16: B differs from both A shots in 1 px",                           # 10
    "speed cs: a round was still warming up (or slowed) when it was timed - cs_a1 (first timed 76.6", # 11
)


def test_g106sum_finds_each_planted_fault_by_name_and_passes_the_good_set(tmp_path):
    for kind in ("good", "faults"):
        rc, out, err = _guarded(G / "checks/mksyn.py", tmp_path / kind, kind)
        assert rc == 0, out + err
    rc, out, err = _guarded(G / "g106sum.py", tmp_path / "good", "--glide", "d2c099dc")
    assert rc == 0 and "\nPROBLEMS: none" in out, out[-3000:] + err
    # the good set's Counter-Strike rounds are real warm sequences, and every title gets a verdict
    assert "cs cs_a1: 43.5 60.3 60.3 62.1 67.4 87.1 111.7 130.2 130.2 131.8 131.7  -> " in out
    for key in ("cs", "d3", "q2_32", "q3_16", "q3_32", "rt16", "tse"):
        assert re.search(rf"(?m)^  {key} +A mean .*-> within A's spread", out), key
    assert "CONTROL (FX_LOD_BIAS=1 as B): q3a32/q3a32L/q3a32r" in out and "B-specific 7 px" in out
    rc, out, err = _guarded(G / "g106sum.py", tmp_path / "faults", "--glide", "d2c099dc")
    probs = [ln[6:] for ln in out.splitlines() if ln.startswith("  !!! ")]
    assert rc == 1 and len(probs) == 13, probs
    for want in FAULT_LINES:
        assert sum(p.startswith(want) for p in probs) == 1, (want, probs)
    assert "cs_a2 (first timed 108.8" in probs[[p.startswith("speed cs:") for p in probs].index(True)]
    assert "cs     NO VERDICT" in out
    assert "GUARD: nothing tried to leave the process (rc 1)" in err


def test_g106sum_counter_strike_rule_refuses_rounds_timed_cold_or_slowed():
    """review 1, finding 1: real 0.1.105 rounds from perf_1222/icd0105_rtcs (fps as the rows print them)"""
    s = _load("g106sum_t3", G / "g106sum.py")
    from datetime import datetime, timedelta, timezone

    def rnd(fps, timed_from):
        t0 = datetime(2026, 12, 23, tzinfo=timezone.utc)
        return [(f"cs_warm{i}" if i < timed_from else f"cs_a{i}", f, t0 + timedelta(minutes=i)) for i, f in enumerate(fps)]
    boot2 = [43.478, 60.286, 60.263, 62.064, 67.387, 87.127, 111.733, 130.238, 130.206, 131.769, 131.678]
    # the first plan: 4 warm-ups after the reboot, then the two timed runs (rtcs boot 1's runs 5 and 6)
    lines, probs = s.warm_verdict({"cs_a1": rnd([46.699, 59.933, 62.661, 60.965, 76.645, 84.889], 4)})
    assert probs and "cs_a1 (first timed 76.6" in probs[0] and "no verdict" in probs[0], lines
    # this plan: 9 warm-ups, then timed (rtcs boot 2) - warm
    lines, probs = s.warm_verdict({"cs_a1": rnd(boot2, 9)})
    assert probs == [] and lines[0].endswith("(cs_a9): warm"), lines
    # a warm round that slowed after it warmed (rtcs sys_105b): the first timed run is 17 % below
    lines, probs = s.warm_verdict({"cs_a2": rnd([117.388, 130.075, 131.479, 106.329, 112.199, 108.784, 110.523], 5)})
    assert probs and "cs_a2 (first timed 108.8, 17.3 % below" in probs[0], lines
    # exactly at the bound: warm; just past it: not
    assert s.warm_verdict({"r": rnd([100.0, 97.0, 99.0], 1)})[1] == []
    assert s.warm_verdict({"r": rnd([100.0, 96.9, 99.0], 1)})[1] != []


def test_g106sum_times_doom3_and_tse_from_frames_and_seconds_so_one_printed_step_is_seen():
    """review 1, finding 3: DOOM 3's avg_fps has one decimal (0.84 % at 11.9 fps); frames/seconds has a
    resolution near 0.012 fps. Real 0106q rows: A 2148 frames in 180.0 and 180.4 s"""
    s = _load("g106sum_t4", G / "g106sum.py")
    from datetime import datetime, timedelta, timezone
    t0 = datetime(2026, 12, 23, tzinfo=timezone.utc)
    row = lambda fps, frames, secs: {"avg_fps": fps, "frames": frames, "seconds": secs, "notes": ""}  # noqa: E731
    fa = [s.run_fps("d3", row("11.9", "2148", sec)) for sec in ("180.0", "180.4")]
    assert [round(f, 3) for f, _, _ in fa] == [11.933, 11.907] and fa[0][2] == "frames/seconds"
    assert 0.010 < fa[0][1] < 0.013
    a = [("d3_a1", fa[0][0], t0), ("d3_a2", fa[1][0], t0 + timedelta(minutes=40))]
    slow = s.run_fps("d3", row("11.8", "2148", "182.0"))[0]
    b = [("d3_b1", slow, t0 + timedelta(minutes=10)), ("d3_b2", slow, t0 + timedelta(minutes=15))]
    assert s.speed_verdict(a, b, "d3", fa[0][1])[1], "one printed step slower must fail"
    # the old rule (avg_fps, floor 0.1) passed the same rows
    old_a = [(n, 11.9, st) for n, _, st in a]
    old_b = [(n, 11.8, st) for n, _, st in b]
    assert s.speed_verdict(old_a, old_b, "d3", 0.1)[1] == []
    same = s.run_fps("d3", row("11.9", "2148", "180.5"))[0]
    assert s.speed_verdict(a, [(n, same, st) for n, _, st in b], "d3", fa[0][1])[1] == []
    # TSE: its note's frames and seconds (frames/seconds columns empty in its rows)
    f, res, how = s.run_fps("tse", {"avg_fps": "50.3", "frames": "", "seconds": "",
                                    "notes": "8350 frames in 166.1 s; without excessive peaks 50.3"})
    assert abs(f - 8350 / 166.1) < 1e-9 and how == "the note's frames in s" and res < 0.05
    assert s.run_fps("q2_32", {"avg_fps": "173.6"})[:3] == (173.6, s._unit("173.6"), "avg_fps")
    assert abs(s._unit("8.007") - 0.001) < 1e-12
    with pytest.raises(ValueError):
        s.run_fps("q2_32", {"avg_fps": ""})


def test_g106sum_marks_a_forced_close_as_the_kill_and_never_calls_a_missing_line_forced():
    """review 1, finding 2: the ring cannot say whether a close was forced; the row's note can"""
    s = _load("g106sum_t5", G / "g106sum.py")
    c = {"pid": 7, "start": 1000, "start_text": "SLI/AA off: display reset", "mode": 1200, "released": None}
    for forced in (True, False, None):
        line = s.close_line(c, None, forced)
        assert "no 'released views' line in the window" in line and "force" not in line.lower().replace(
            "(the kill, not a close)", ""), line
        assert line.endswith("(the kill, not a close)") == bool(forced), line
    c["released"] = 10940
    assert "Glide's views released +9.94 s" in s.close_line(c, None, False)
    assert s.close_line(c, None, True).endswith("+9.94 s (the kill, not a close)")


def test_g106sum_reads_the_benchs_cd_key_guard_in_its_own_words_and_never_needs_the_key(tmp_path):
    """review 1, finding 4: what the bench's CD-key guard said for each DOOM 3 cell is reported from the
    row's note and the cell's bench log; a key the bench could not put back is a problem. The words
    g106sum looks for must be master's bench's own (read from its source, never run)."""
    s = _load("g106sum_t6", G / "g106sum.py")
    src = (REPO / "scripts/benchmarks/v56k_bench.py").read_text()
    if "def ensure_key(" not in src:
        pytest.skip("SKIPPED LOUDLY: this checkout's v56k_bench.py has no CD-key guard (not master's) - "
                    "g106sum's CD-key words were NOT checked against it")
    flat = src.replace("\\\\", "\\")
    for needle, _ in s.KEY_NOTES:
        assert needle in flat, needle
    for line in ('    !!! DOOM 3 CD KEY AFTER THE CLOSE: C:\\x\\base\\doomkey missing - putting the library\'s copy back',
                 "    !!! DOOM 3 CD KEY PUT BACK from the library: C:\\x now ok",
                 "    !!! DOOM 3 CD KEY NOT PUT BACK: C:\\x still missing"):
        assert s.KEY_LOG.search(line), line
    assert [s.KEY_LOG.search(x).group(1).strip() for x in (
        "!!! DOOM 3 CD KEY BEFORE THE LAUNCH: p", "!!! DOOM 3 CD KEY PUT BACK from the library: p",
        "!!! DOOM 3 CD KEY NOT PUT BACK: p")] == ["BEFORE THE LAUNCH", "PUT BACK", "NOT PUT BACK"]
    for frag in ('log(f"    !!! DOOM 3 CD KEY {when}: ', 'log(f"    !!! DOOM 3 CD KEY PUT BACK from the library: ',
                 'log(f"    !!! DOOM 3 CD KEY NOT PUT BACK: '):
        assert frag in src, frag
    # key_part on made-up cells: (row note, bench log lines) -> a problem or not
    gate = tmp_path / "gate"
    cases = {
        "d3_a1": ("DOOM3.exe was still running 60 s after WM_CLOSE", None, False),
        "d3_b1": (r"the close left base\doomkey without its CD key - put back from the library",
                  ["!!! DOOM 3 CD KEY AFTER THE CLOSE: p missing - putting the library's copy back",
                   "!!! DOOM 3 CD KEY PUT BACK from the library: p"], False),
        "d3_b2": (r"the close left base\doomkey without its CD key and the library's copy could NOT be put back (x)",
                  ["!!! DOOM 3 CD KEY NOT PUT BACK: p", "!!! DOOM 3 CD KEY AFTER THE CELL: p missing - putting",
                   "!!! DOOM 3 CD KEY PUT BACK from the library: p"], False),      # the after-cell check fixed it
        "d3_a2": ("", ["!!! DOOM 3 CD KEY AFTER THE CELL: p missing - putting", "!!! DOOM 3 CD KEY NOT PUT BACK: p"], True),
        "d3_warm": (r"the close left base\doomkey without its CD key and the library's copy could NOT be put back (x)",
                    None, True),                                                    # no log: the row decides
    }
    every = {}
    for name, (note, log, _) in cases.items():
        every[("r", name)] = (name, {"notes": note, "status": "ok"})
        if log is not None:
            d = gate / "round_r" / name
            d.mkdir(parents=True)
            (d / f"{name}.log").write_text("\n".join(log) + "\n")
    probs = []
    s.key_part(gate, every, probs)
    assert sorted(p.split(" - ")[0] for p in probs) == ["DOOM 3's CD key: r/d3_a2", "DOOM 3's CD key: r/d3_warm"], probs


def test_benchfeat_passes_masters_bench_and_refuses_one_without_the_allowance_or_the_key_guard(tmp_path):
    bench = REPO / "scripts/benchmarks/v56k_bench.py"
    src = bench.read_text()
    rc, out, err = _guarded(G / "checks/benchfeat.py")
    if rc != 0 and "close_allowance_s" not in src:
        pytest.skip("SKIPPED LOUDLY: this checkout's v56k_bench.py is not master's (no close_allowance_s) - "
                    "benchfeat's pass case was NOT checked here")
    assert rc == 0 and "benchfeat: ok" in out, out + err
    assert "GUARD: nothing tried to leave the process (rc 0)" in err
    cases = {
        "allowance 10": src.replace("close_allowance_s = 60", "close_allowance_s = 10"),
        "no allowance": re.sub(r"(?m)^    close_allowance_s = 60.*\n", "", src),
        "no key guard": src.replace("def ensure_key(", "def ensure_key_gone("),
        "no check after the close": src.replace('"AFTER THE CLOSE"', '"LATER"'),
        "no library copy": re.sub(r"(?m)^DOOM3_KEY_LIBRARY\b", "DOOM3_KEY_COPY", src),
    }
    for i, (what, text) in enumerate(cases.items()):
        assert text != src, what
        p = tmp_path / f"bench_{i}.py"
        p.write_text(text)
        rc, out, err = _guarded(G / "checks/benchfeat.py", "--bench", p)
        assert rc == 1 and "MISSING" in out, (what, out, err)
    rc, out, err = _guarded(G / "checks/benchfeat.py", "--bench", tmp_path / "absent.py")
    assert rc == 2, out + err


def test_icdpick_lists_exactly_the_gates_downgrade_steps_for_both_box_states():
    for state in ("0100", "0104"):
        r = subprocess.run([sys.executable, str(G / "checks/guard.py"), str(G / "checks/icdpick.py"), "--list",
                            "--state", state], capture_output=True, text=True, timeout=120, cwd=str(REPO),
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        assert r.returncode == 0, r.stdout + r.stderr
        needs = {ln.split()[0] for ln in r.stdout.splitlines() if "NEEDS V56K_ALLOW_ICD_DOWNGRADE=1" in ln}
        assert needs == ALLOW, (state, needs)
        assert "GUARD: nothing tried to leave the process (rc 0)" in r.stdout + r.stderr
    m = re.search(r'^ALLOW="([^"]*)"$', GATE.read_text(), re.M)
    assert m and set(m.group(1).split()) == ALLOW, "run_gate.sh's ALLOW is not the list icdpick derives"


@pytest.mark.parametrize("tool", ["games_gone.py", "pagereads.py"])
def test_the_helpers_selftests_pass_and_talk_to_nothing(tool):
    r = subprocess.run([sys.executable, str(G / "checks/guard.py"), str(G / tool), "--selftest"],
                       capture_output=True, text=True, timeout=120, cwd=str(REPO),
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0 and "SELFTEST ok" in r.stdout, r.stdout + r.stderr
    assert "GUARD: nothing tried to leave the process (rc 0)" in r.stdout + r.stderr


def test_the_readme_names_the_candidate_the_order_and_what_is_not_proven():
    t = README.read_text()
    for s in ("8b5f1da7c7a72098219d5c37441ffd48", "2,941,498", "61e0fb9", "88d45a2", "b42ed8d", "455aae9",
              "a73eb2b5", "games_gone.py", "CLEANED", "NOT armed", "V56K_ALLOW_ICD_DOWNGRADE",
              "PageReadsPersec", "PageWritesPersec", "benchfeat.py", "After the review",
              "../perf_1223/icd0106 ../perf_1223/icd0106/run_gate.sh"):
        assert s in t, s
    order = [t.index(f"`{r}`") for r in ORDER]
    assert order == sorted(order), "the README's run order is not the gate's"
    assert not (G / "READY").exists(), "the gate is armed - its author may not arm it"
