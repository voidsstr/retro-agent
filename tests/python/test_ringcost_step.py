"""rcstep.py and run_ringcost.sh - the shadow FIFO's P0 ring-cost microbench step for .124 (clean-room lane,
2026-12-22; shadow-fifo.md sec. 9.2's P0 row).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost/` holds an UNARMED queue step. It runs OUR
ringcost.exe (vcr-kmd/tools/ringcost.c) once on .124 after a clean boot and turns its JSON lines into
the costs shadowsim.py takes. Nothing here arms it or talks to a network or a fleet box. Pinned here:

* rcstep.py's selftest passes under guard.py (any socket, subprocess or exec is refused). It runs
  every box chore against a simulated box with the agent's failure shapes, and the reader and the
  costs on synthetic runs;
* the READER takes one whole run and refuses everything else: empty, torn, no end line, a count that
  disagrees, an error line, a second header, a line after the end, an unknown type, another tool or
  version, no write rows, no clock. It refuses another CPU's numbers as .124's: the committed Wine
  run of this exe, from an Intel host, is read whole and refused with --expect-cpu AuthenticAMD:6:8;
* the COSTS: miss = ring - base_16k at one temperature, clamped at 0 with a note; the copy's issue
  rate; the site stand-in; sec. 3.5's 0.3 ms rule on each side; the file is one shadowsim.py
  load_costs accepts. It says "measured": true only when the CPU was checked (--expect-cpu): then
  shadowsim.py takes it as MEASURED on a trace from the same clock; without the check it is NOT a
  measurement, and shadowsim.py says PROVISIONAL and why (the dry run's Wine chain shows that);
* the run script traps all twelve signals of retro-3dfx FINDINGS 2026-12-22 15:45 with their exit
  codes, quiets them for the put-back, and never arms itself;
* the DRY run is fully offline: every python3 it starts goes through guard.py (or is an ast parse),
  it writes nothing into the step's folder or the simulator's, and it plans both box states;
* the REAL path's control flow, over a scratch repo whose python3 is a logging stub. Nothing reaches
  a box, and only rcstep's offline read/costs run, under guard.py. It checks the order of every box
  step, each refusal before the hold, the box put back on every early exit, and each of the twelve
  signals during the bench stopping it (SIGINT to its session) before the put-back. A signal during
  the put-back is reported and ignored - after the end path, and after a FAILED step in the EXIT
  trap's own put-back. A bench that will not stop leaves the box and the hold alone;
* ringcost.c, ringcost_logic.h and the reader agree on the line types, the names and the frame, and
  the committed ringcost.md5 is what build.sh makes from the committed sources (when the same mingw
  is installed). exe_check.py fails a planted SSE2 instruction and an ungated MMX one.

RINGCOST_DIR / RINGCOST_SCRIPT override the folder / the script (for mutation runs).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost"
DIR = Path(os.environ.get("RINGCOST_DIR") or ROOT / REL)
STEP = DIR / "rcstep.py"
SCRIPT = Path(os.environ.get("RINGCOST_SCRIPT") or DIR / "run_ringcost.sh")
GUARD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan/checks/guard.py"
SRC = ROOT / "voodoo-cleanroom/vcr-kmd/tools/ringcost.c"
LOGIC = ROOT / "voodoo-cleanroom/vcr-kmd/tools/ringcost_logic.h"
SIMDIR = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim"
GUARD_OK = "GUARD: nothing tried to leave the process (rc 0)"
CPU = "AuthenticAMD:6:8"
# retro-3dfx FINDINGS 2026-12-22 15:45: every one of these is trapped, each with 128 + its number
SIGNALS = {"INT": 130, "TERM": 143, "HUP": 129, "QUIT": 131, "USR1": 138, "USR2": 140, "ALRM": 142,
           "PIPE": 141, "XCPU": 152, "XFSZ": 153, "VTALRM": 154, "PROF": 155}

pytestmark = pytest.mark.skipif(not STEP.is_file(), reason=f"{STEP} is not there")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in evidence folders
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = was
    return mod


@pytest.fixture(scope="module")
def rc():
    return load("rcstep_under_test", STEP)


def guarded(*args, timeout=300):
    return subprocess.run([sys.executable, "-B", str(GUARD), str(STEP), *map(str, args)], capture_output=True,
                          text=True, timeout=timeout, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))


def exe_of_record():
    """(md5, name) from ringcost.md5"""
    md5, name = (DIR / "ringcost.md5").read_text().split()
    return md5, name


# --------------------------------------------------------------------------- #
# rcstep.py: the chores, the reader, the costs
# --------------------------------------------------------------------------- #

def test_the_selftest_passes_every_case_and_never_leaves_the_process():
    r = guarded("selftest")
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert "SELFTEST: all ok" in out and GUARD_OK in out
    assert not re.search(r"^\s*FAIL", out, re.M)


def _rewrite(data, fn):
    """apply fn to the decoded records, renumber the end line, re-encode"""
    recs = [json.loads(ln) for ln in data.decode().splitlines()]
    recs = fn(recs)
    for r in recs:
        if r.get("type") == "end":
            r["lines"] = len(recs)
    return "".join(json.dumps(r) + "\n" for r in recs).encode()


def test_the_reader_takes_one_whole_run_and_refuses_everything_else(rc):
    good = rc.synth_jsonl()
    run = rc.read_jsonl(good, CPU)
    assert len(run["writes"]) == 5 * 3 * 3 and run["end"] and run["site"] and run["rdtsc"]
    assert set(run["rings"]) == set(rc.RINGS) and set(run["dsts"]) == set(rc.DSTS)
    lines = good.decode().splitlines()
    end = json.loads(lines[-1])
    miscount = "\n".join(lines[:-1] + [json.dumps(dict(end, lines=end["lines"] + 1))]) + "\n"
    bad = {
        "empty": b"",
        "torn": rc.synth_jsonl(torn=True),
        "no end line": rc.synth_jsonl(end=False),
        "an error line": rc.synth_jsonl(error=True),
        "a count that disagrees": miscount.encode(),
        "not JSON": ("\n".join(lines[:3] + ["{not json"] + lines[3:]) + "\n").encode(),
        "a line after the end": good + b'{"type": "site", "cycles_med_per_check": 1}\n',
        "a second header": _rewrite(good, lambda r: r[:5] + [r[0]] + r[5:]),
        "an unknown type": rc.synth_jsonl(extra=[{"type": "mystery"}]),
        "another tool": _rewrite(good, lambda r: [dict(r[0], tool="glidelab")] + r[1:]),
        "another version": _rewrite(good, lambda r: [dict(r[0], version="2")] + r[1:]),
        "no write rows": _rewrite(good, lambda r: [x for x in r if x["type"] != "write"]),
        "no clock": _rewrite(good, lambda r: [dict(r[0], tsc_hz=0)] + r[1:]),
        "a clock that is not one": _rewrite(good, lambda r: [dict(r[0], tsc_hz="2 GHz")] + r[1:]),
        "a first line that is not a header": _rewrite(good, lambda r: r[1:2] + r[0:1] + r[2:]),
    }
    for why, data in bad.items():
        with pytest.raises(rc.Refused):
            rc.read_jsonl(data)
            pytest.fail(f"read_jsonl accepted {why}")


def test_another_cpus_numbers_are_refused_as_124s(rc):
    assert rc.read_jsonl(rc.synth_jsonl(), CPU)
    with pytest.raises(rc.Refused, match="not that machine"):
        rc.read_jsonl(rc.synth_jsonl(cpu=("GenuineIntel", 6, 198)), CPU)
    with pytest.raises(rc.Refused, match="not that machine"):
        rc.read_jsonl(rc.synth_jsonl(cpu=("AuthenticAMD", 6, 10)), CPU)   # a Barton is not .124
    with pytest.raises(rc.Refused):
        rc.parse_cpu("AuthenticAMD:6")
    # the committed Wine run of this exe (an Intel host): read whole, refused as .124's
    wine = DIR / "wine_check/wine.jsonl"
    run = rc.read_jsonl(wine.read_bytes())
    assert run["header"]["cpu"]["vendor"] == "GenuineIntel" and run["end"]["ok"] is True
    with pytest.raises(rc.Refused, match="not that machine"):
        rc.read_jsonl(wine.read_bytes(), CPU)
    r = guarded("read", wine, "--expect-cpu", CPU)
    assert r.returncode == 1 and "REFUSED" in r.stdout
    assert "GUARD: nothing tried to leave the process (rc 1)" in r.stdout + r.stderr
    # Wine grants neither PAGE_NOCACHE nor PAGE_WRITECOMBINE: said, never measured as if granted
    assert {s["what"] for s in run["skipped"]} >= {"copy to uncached_64k", "copy to wc_64k"}
    assert {c["dst"] for c in run["copies"]} == {"cached_16k"}


def test_the_costs_are_ring_minus_base_and_shadowsim_takes_them(rc, tmp_path):
    hz = 2004.55e6
    run = rc.read_jsonl(rc.synth_jsonl(), CPU)
    c = rc.make_costs(run, expect_cpu=CPU)
    assert c["measured"] is True and c["variant"] == {"temp": "warm", "pfw": "none", "insn": "mov", "slice": 896}
    # without the CPU check the same numbers are some machine's: not a measurement, and it says why
    cu = rc.make_costs(run)
    assert cu["measured"] is False and "--expect-cpu" in cu["unmeasured_reason"]
    with pytest.raises(rc.Refused, match="not that machine"):
        rc.make_costs(rc.read_jsonl(rc.synth_jsonl(cpu=("GenuineIntel", 6, 198))), expect_cpu=CPU)
    assert c["miss_cpb"]["plain"] == pytest.approx(1.50 - 0.30)
    assert c["miss_cpb"]["aliased"] == pytest.approx(0.33 - 0.30)
    assert c["copy_mbps"] == pytest.approx(6000.0) and c["site_cycles"] == pytest.approx(41.0)
    assert c["rule_3_5"]["plain_ms_per_700kb"] == pytest.approx(1.2 * 699926 / hz * 1e3, abs=1e-4)
    assert c["rule_3_5"]["aliased_into_p1"] is True                     # 0.42 ms > 0.3 ms
    assert rc.make_costs(run, insn="movq")["copy_mbps"] == pytest.approx(9000.0)
    assert rc.make_costs(run, pfw="hook")["miss_cpb"]["plain"] == pytest.approx(1.45 - 0.30)
    assert rc.make_costs(run, temp="cold")["miss_cpb"]["plain"] == pytest.approx(1.60 - 0.30)
    # each side of sec. 3.5's 0.3 ms: 0.3 ms per 699,926 B is 0.859 cycles a byte at 2004.55 MHz
    lo = rc.make_costs(rc.read_jsonl(rc.synth_jsonl(plain=0.30 + 0.85), CPU))
    hi = rc.make_costs(rc.read_jsonl(rc.synth_jsonl(plain=0.30 + 0.87), CPU))
    assert lo["rule_3_5"]["aliased_into_p1"] is False and hi["rule_3_5"]["aliased_into_p1"] is True
    # a ring measured under the base is noise: 0, with a note, never a negative cost
    neg = rc.make_costs(rc.read_jsonl(rc.synth_jsonl(plain=0.20), CPU))
    assert neg["miss_cpb"]["plain"] == 0.0 and any("under the base" in n for n in neg["notes"])
    # no PREFETCHW on the CPU: no prefetch rows, and no costs pretend there were
    nopf = rc.read_jsonl(rc.synth_jsonl(pfw=False), CPU)
    with pytest.raises(rc.Refused):
        rc.make_costs(nopf, pfw="hook")
    # the file is what shadowsim.py --costs reads
    f = tmp_path / "costs.json"
    f.write_text(json.dumps(c))
    sim = load("shadowsim_for_ringcost", SIMDIR / "shadowsim.py")
    got = sim.load_costs(str(f))
    assert got["measured"] is True and got["miss_cpb"] == c["miss_cpb"]
    assert sim._REF_BYTES == rc.REF_BYTES == 699926
    # end to end on a trace from the same clock (2004.55 MHz): MEASURED, no PROVISIONAL tag anywhere
    gen = load("gentrace_for_ringcost", SIMDIR / "gentrace.py")
    tr = tmp_path / "rtcw.bin"
    tr.write_bytes(gen.demo("rtcw", 2)[1])

    def shadowsim(costs):
        f.write_text(json.dumps(costs))
        r = subprocess.run([sys.executable, "-B", str(SIMDIR / "shadowsim.py"), str(tr), "--costs", str(f)],
                           capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        assert r.returncode == 0, r.stderr
        return r.stdout
    out = shadowsim(c)
    assert "SHADOW costs (MEASURED: ringcost" in out and "PROVISIONAL" not in out and "UNMEASURED" not in out
    out = shadowsim(cu)
    assert "PROVISIONAL: costs UNMEASURED" in out and "UNMEASURED: rcstep.py costs ran without --expect-cpu" in out


def test_the_reader_and_the_program_agree(rc):
    src = SRC.read_text()
    emitted = set(re.findall(r'\\"type\\":\\"(\w+)\\"', src))
    assert emitted == {"header", "ring", "dst", "rdtsc", "write", "copy", "skipped", "site", "error", "end"}
    assert re.search(r'#define RC_VERSION "%s"' % rc.TOOL_VERSION, src)
    assert re.search(r"#define FRAME_BYTES\s+%d" % rc.REF_BYTES, src)
    for name in rc.RINGS + rc.DSTS + rc.TEMPS + rc.PFWS:
        assert f'"{name}"' in src, name
    exe, js = rc.box_names(b"MZ test")
    assert rc.OWNED.match(exe) and rc.OWNED.match(js) and exe[9:17] == hashlib.md5(b"MZ test").hexdigest()[:8]
    assert rc.RULE_MS == 0.3 and rc.HOST == "192.168.1.124"
    assert "ringcost_logic.h" in src and LOGIC.is_file()


# --------------------------------------------------------------------------- #
# the build
# --------------------------------------------------------------------------- #

def test_the_committed_md5_is_what_the_sources_build(tmp_path):
    md5, name = exe_of_record()
    check = (DIR / "exe_check.txt").read_text()
    assert re.search(rf"^{re.escape(name)}: .*; PASS$", check, re.M), "exe_check.txt holds no PASS for the exe"
    srcmd5 = hashlib.md5(SRC.read_bytes() + LOGIC.read_bytes()).hexdigest()
    m = re.search(r"from sources md5 ([0-9a-f]{32})", check)
    assert m and m.group(1) == srcmd5, \
        "ringcost.c or ringcost_logic.h changed since the exe was built: bash build.sh, bash wine_check.sh, commit"
    assert f'"exe_build":"sources md5 {srcmd5}"' in (DIR / "wine_check/wine.jsonl").read_text(), \
        "wine_check/ is from another build: bash wine_check.sh"
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("no i686-w64-mingw32-gcc here: the rebuild comparison did not run")
    ver = subprocess.run([cc, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    if f"with {ver}" not in check:
        pytest.skip(f"this mingw ({ver}) is not the one the exe was built with: the bytes would differ")
    r = subprocess.run(["bash", str(DIR / "build.sh")], capture_output=True, text=True, timeout=600,
                       env=dict(os.environ, RINGCOST_OUT=str(tmp_path), PYTHONDONTWRITEBYTECODE="1"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "ringcost.md5").read_text() == (DIR / "ringcost.md5").read_text()
    assert (tmp_path / "exe_check.txt").read_text() == check


def test_exe_check_fails_a_planted_sse2_or_ungated_mmx_instruction(tmp_path):
    pytest.importorskip("pefile")
    md5, name = exe_of_record()
    exe = DIR / name
    objdump = shutil.which("i686-w64-mingw32-objdump")
    if not exe.is_file() or not objdump:
        pytest.skip(f"{name} (never committed: build.sh makes it) or objdump is not here")
    dis = subprocess.run([objdump, "-d", str(exe)], capture_output=True, text=True, check=True).stdout
    ok = tmp_path / "ok.txt"
    ok.write_text(dis)

    def check(text):
        f = tmp_path / "dis.txt"
        f.write_text(text)
        return subprocess.run([sys.executable, "-B", str(DIR / "exe_check.py"), str(exe), "--disasm", str(f)],
                              capture_output=True, text=True, timeout=120)

    assert check(dis).returncode == 0
    head = re.search(r"^[0-9a-f]+ <_main>:\n", dis, re.M)
    assert head, "no _main in the disassembly"
    at = head.end()
    sse2 = dis[:at] + "  401000:\t66 0f 6f 00          \tmovdqa (%eax),%xmm0\n" + dis[at:]
    mmx = dis[:at] + "  401000:\t0f 6f 00             \tmovq   (%eax),%mm0\n" + dis[at:]
    for planted in (sse2, mmx):
        r = check(planted)
        assert r.returncode == 1, r.stdout + r.stderr


# --------------------------------------------------------------------------- #
# the run script: the signal set, never armed
# --------------------------------------------------------------------------- #

def code_lines(path):
    return [l for l in path.read_text().splitlines() if not l.lstrip().startswith("#")]


def test_all_twelve_signals_are_trapped_and_quieted_for_the_put_back():
    text = SCRIPT.read_text()
    traps = re.findall(r"^trap 'on_signal (\w+) (\d+)' (\w+)", text, re.M)
    assert all(a == b for a, _, b in traps), traps
    assert {a: int(n) for a, n, _ in traps} == SIGNALS
    q = re.search(r"^quiet_signals\(\) \{.*?^\}", text, re.M | re.S).group(0)
    quiet = re.search(r"trap '[^']*ignored[^']*' ([A-Z0-9 ]+)$", q, re.M).group(1).split()
    assert set(quiet) | {"PIPE", "XFSZ"} == set(SIGNALS) and "trap '' PIPE XFSZ" in q
    assert set(re.search(r"^trap - ([A-Z0-9 ]+?)\s+#", text, re.M).group(1).split()) == set(SIGNALS)
    # the REAL path's order (after the dry run's block): the hold, then the traps, then the reboot;
    # the put-back quieted, CLEANED after it, then the release, then the traps dropped
    real = text[text.index("  exit $DRYBAD\nfi\n"):]
    pos = {k: real.index(v) for k, v in {
        "hold": "deployhold.py hold $HOST", "exit_trap": "trap on_exit EXIT",
        "reboot": "run_step python3 scripts/fleet/safe-reboot.py", "run": "rcstep.py run $EXE",
        "quiet": "\nquiet_signals\nbox_cleanup", "after": "box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt 2>&1 || FAILED",
        "cleaned": "\nCLEANED=1\n", "release": "\nrun_step python3 scripts/fleet/deployhold.py release",
        "released": "\nRELEASED=1\n", "untrap": "\ntrap - INT"}.items()}
    order = sorted(pos, key=pos.get)
    assert order == ["hold", "exit_trap", "reboot", "run", "quiet", "after", "cleaned", "release",
                     "released", "untrap"], order


def test_the_script_never_arms_itself():
    for f in (SCRIPT, STEP, DIR / "build.sh", DIR / "wine_check.sh"):
        code = code_lines(f) if f.suffix == ".sh" else [l for l in f.read_text().splitlines()
                                                         if not l.lstrip().startswith("#")]
        assert not [l for l in code if "READY" in l], f"{f.name}: only the coordinator makes the step READY"
        assert not [l for l in code if "QUEUE" in l], f"{f.name}: only the coordinator adds a QUEUE.txt line"
    r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "192.168.1.124" in SCRIPT.read_text()


# --------------------------------------------------------------------------- #
# the dry run: offline, everything under the guard, nothing written into the folders
# --------------------------------------------------------------------------- #

def listing(d):
    return sorted((str(p.relative_to(d)), p.stat().st_mtime_ns) for p in d.rglob("*"))


@pytest.mark.parametrize("state, glide", [("0100", "d2c099dc"), ("0104", "877684c2")])
def test_the_dry_run_is_offline_and_touches_nothing(tmp_path, state, glide):
    md5, name = exe_of_record()
    if not (DIR / name).is_file():
        pytest.skip(f"{name} is not in this checkout (binaries are never committed): the dry run refuses "
                    f"without it - bash {REL}/build.sh makes it")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "python3").write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "$PYLOG"\nexec "$REALPY" "$@"\n')
    (bin_ / "python3").chmod(0o755)
    before = listing(DIR), listing(SIMDIR)
    env = dict(os.environ, DRY_RUN="1", DRY_STATE=state, DRY_OUT=str(tmp_path / "dry"), PYLOG=str(tmp_path / "py.log"),
               REALPY=sys.executable, PATH=f"{bin_}:{os.environ['PATH']}", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, timeout=600, cwd=str(ROOT), env=env)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert "DRY RESULT: every step planned, nothing talked to the box" in out and "!!!" not in out
    assert f"box state {state}: system32 glide3x {glide}" in out
    for step in ("safe-reboot.py 192.168.1.124", "deployhold.py hold 192.168.1.124", "rcstep.py stage",
                 "rcstep.py run", "rcstep.py clear --save", "deployhold.py release 192.168.1.124"):
        assert re.search(rf"^DRY \(not run\): .*{re.escape(step)}", out, re.M), step
    calls = (tmp_path / "py.log").read_text().splitlines()
    assert calls, "the dry run started no python3 at all"
    for c in calls:
        first = c.split()[0]
        assert first == "-c" or (ROOT / first).resolve() == GUARD.resolve(), f"a python3 outside guard.py: {c}"
    assert (listing(DIR), listing(SIMDIR)) == before, "the dry run wrote into the step's or the simulator's folder"
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, timeout=120, cwd=str(ROOT),
                       env=dict(env, DRY_STATE="0999"))
    assert r.returncode == 1 and "DRY_STATE must be 0100 or 0104" in r.stdout


# --------------------------------------------------------------------------- #
# the REAL path over a stub: a scratch repo, python3 a logging stub, nothing reaches a box
# --------------------------------------------------------------------------- #

STUB = r'''#!/bin/bash
# python3 stub: log the call, then do what the scenario asks. Only rcstep's OFFLINE read and costs
# run real Python, under guard.py.
args="$*"
short=$(echo "$args" | sed -E 's#[^ ]*/##g')
echo "CALL $short" >> "$STUBLOG"
if [ -n "${STUB_SIG_AT:-}" ] && [[ "$args" == *"$STUB_SIG_AT"* ]]; then
  for s in $STUB_SIGS; do kill -$s $PPID; sleep 0.2; done
  echo "STEP $STUB_SIG_AT ended" >> "$STUBLOG"
fi
case "$args" in
  *box_state.py*--glide\ 877684c2*) [ "$STUB_STATE" = 0104 ] && exit 0 || exit 1;;
  *box_state.py*--glide\ d2c099dc*) [ "$STUB_STATE" = 0100 ] && exit 0 || exit 1;;
  *box_state.py*) [ "$STUB_STATE" = 0100 ] && exit 0 || exit 1;;
  *local_glides.py*) exit ${STUB_LG_RC:-0};;
  *deployhold.py\ hold*) exit ${STUB_HOLD_RC:-0};;
  *deployhold.py\ release*) exit 0;;
  *safe-reboot.py*) exit ${STUB_REBOOT_RC:-0};;
  *rcstep.py\ clear*leftover*) [ "${STUB_PUTBACK_RC:-0}" = 0 ] && { echo "CLEAR: ok"; exit 0; } || { echo "!!! a file was left"; exit 1; };;
  *rcstep.py\ clear*) exit ${STUB_CLEAR_RC:-0};;
  *rcstep.py\ stage*) exit ${STUB_STAGE_RC:-0};;
  *rcstep.py\ run*)
    if [ -n "${STUB_HANG:-}" ]; then
      echo $$ > "$STUBLOG.run"
      stop=0
      trap 'echo "RUN got INT" >> "$STUBLOG"; [ "${STUB_DEAF:-0}" = 0 ] && stop=1' INT
      trap 'echo "RUN got TERM" >> "$STUBLOG"; [ "${STUB_DEAF:-0}" = 2 ] || stop=2' TERM
      [ -n "${STUB_KILL:-}" ] && kill -$STUB_KILL $PPID
      n=0
      while [ $stop = 0 ] && [ $n -lt 150 ]; do sleep 0.2; n=$((n+1)); done
      [ $stop = 0 ] && { echo "RUN never stopped" >> "$STUBLOG"; exit 99; }
      echo "RUN ended" >> "$STUBLOG"
      [ $stop = 1 ] && exit 130 || exit 143
    fi
    out=$(echo "$args" | sed -E 's#.* --out ([^ ]+).*#\1#')
    [ -n "${STUB_JSONL:-}" ] && cp "$STUB_JSONL" "$out/ringcost.jsonl"
    exit ${STUB_RUN_RC:-0};;
  *rcstep.py\ read*|*rcstep.py\ costs*) exec "$REALPY" -B "$STUB_GUARD" "$@";;
esac
echo "STUB: unexpected call" >> "$STUBLOG"
exit 97
'''


class Flow:
    """a scratch repo with run_ringcost.sh, rcstep.py, a stand-in exe and its records"""

    def __init__(self, tmp, rc):
        self.tmp = tmp
        self.repo = tmp / "repo"
        self.s = self.repo / REL
        self.s.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        shutil.copy(SCRIPT, self.s / "run_ringcost.sh")
        shutil.copy(STEP, self.s / "rcstep.py")
        exe = b"MZ a stand-in for ringcost.exe - never run"
        self.md5 = hashlib.md5(exe).hexdigest()
        self.name = f"ringcost_{self.md5[:8]}.exe"
        (self.s / self.name).write_bytes(exe)
        (self.s / "ringcost.md5").write_text(f"{self.md5}  {self.name}\n")
        (self.s / "exe_check.txt").write_text(f"# stand-in\n{self.name}: 1 import checked; PASS\n")
        self.jsonl = tmp / "synthetic.jsonl"
        self.jsonl.write_bytes(rc.synth_jsonl())
        self.bin = tmp / "bin"
        self.bin.mkdir()
        (self.bin / "python3").write_text(STUB)
        (self.bin / "python3").chmod(0o755)
        self.n = 0

    def run(self, timeout=120, **stub):
        self.n += 1
        log = self.tmp / f"calls{self.n}.log"
        log.write_text("")
        env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", STUBLOG=str(log), REALPY=sys.executable,
                   STUB_GUARD=str(GUARD), STUB_STATE="0100", STUB_JSONL=str(self.jsonl), RINGCOST_SETTLE="0",
                   RINGCOST_STOP_WAIT="6", RINGCOST_STOP_WAIT2="3", RINGCOST_TERM_WAIT="3",
                   PYTHONDONTWRITEBYTECODE="1")
        env.update({k: str(v) for k, v in stub.items()})
        p = subprocess.run(["setsid", "bash", str(self.s / "run_ringcost.sh")], capture_output=True, text=True,
                           timeout=timeout, env=env)
        pidf = Path(str(log) + ".run")
        alive = False
        if pidf.is_file():                       # a stub bench still running once the step ended
            pid = int(pidf.read_text())
            try:
                os.kill(pid, 0)
                alive = True
                os.killpg(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            pidf.unlink()
        calls = [l[5:] for l in log.read_text().splitlines() if l.startswith("CALL ")]
        return p.returncode, p.stdout + p.stderr, calls, log.read_text(), alive


@pytest.fixture
def flow(tmp_path, rc):
    return Flow(tmp_path, rc)


BEFORE = ["box_state.py", "local_glides.py", "deployhold.py hold 192.168.1.124 40"]
BOX = ["safe-reboot.py 192.168.1.124", "rcstep.py clear --save prev_box", "rcstep.py stage ringcost_",
       "rcstep.py run ringcost_"]
PUTBACK = ["rcstep.py clear --save leftover --wait-agent 300", "local_glides.py",
           "box_state.py --glide d2c099dc --icd aa5b20e2", "deployhold.py release 192.168.1.124"]


def starts(calls, want):
    assert len(calls) == len(want) and all(c.startswith(w) for c, w in zip(calls, want)), \
        "\n".join(["calls:"] + calls + ["want:"] + want)


def test_the_real_path_in_order_and_the_costs_written(flow):
    rcode, out, calls, log, alive = flow.run()
    assert rcode == 0, out[-3000:]
    assert "RESULT: ringcost ran on .124's Athlon XP, the box is put back" in out and "!!!" not in out
    host = calls[len(BEFORE) + len(BOX) + len(PUTBACK):]
    starts(calls[:len(BEFORE) + len(BOX) + len(PUTBACK)], BEFORE + BOX + PUTBACK)
    assert "--expect-cpu AuthenticAMD:6:8" in calls[len(BEFORE) + 3]
    assert host[0].startswith("rcstep.py read ringcost.jsonl --expect-cpu AuthenticAMD:6:8")
    assert len(host) == 7 and all(h.startswith("rcstep.py costs ringcost.jsonl") for h in host[1:])
    for f in ("costs.json", "costs_cold.json", "costs_polluted.json", "costs_movq.json", "costs_warm_hook.json",
              "costs_warm_block.json"):
        assert json.loads((flow.s / f).read_text())["measured"] is True, f
    assert "OVER 0.3 ms: the aliased mirror moves into P1" in (flow.s / "summary.txt").read_text()
    # the 0104 state: found by its own check, and read back as 0104 when the box is put back
    rcode, out, calls, log, alive = flow.run(STUB_STATE="0104")
    assert rcode == 0, out[-3000:]
    s0104 = "box_state.py --glide 877684c2 --icd c8a1f86d"
    pb = [s0104 if p.startswith("box_state.py") else p for p in PUTBACK]
    want = ["box_state.py", s0104] + BEFORE[1:] + BOX + pb
    starts(calls[:len(want)], want)
    # an earlier run's results are moved aside, never overwritten
    assert list(flow.s.glob("prev_*/costs.json")), "the earlier run's results were not kept"


@pytest.mark.parametrize("why, prepare, msg", [
    ("no md5 file", lambda f: (f.s / "ringcost.md5").unlink(), "cannot be read - not run"),
    ("no exe", lambda f: (f.s / f.name).unlink(), "is missing"),
    ("another exe", lambda f: (f.s / f.name).write_bytes(b"MZ another build"), "- not run"),
    ("no PASS", lambda f: (f.s / "exe_check.txt").write_text(f"{f.name}: 1 import checked; FAIL\n"), "has no PASS"),
])
def test_a_wrong_exe_is_refused_before_anything_runs(flow, why, prepare, msg):
    prepare(flow)
    rcode, out, calls, log, alive = flow.run()
    assert rcode == 1 and msg in out, out
    assert calls == [], f"{why}: the step went on to {calls}"


@pytest.mark.parametrize("stub, want", [
    ({"STUB_STATE": "none"}, ["box_state.py", "box_state.py --glide 877684c2 --icd c8a1f86d"]),
    ({"STUB_LG_RC": 1}, ["box_state.py", "local_glides.py"]),
    ({"STUB_HOLD_RC": 1}, BEFORE),        # a hold it did not take is not released
])
def test_refusals_before_the_hold_touch_nothing(flow, stub, want):
    rcode, out, calls, log, alive = flow.run(**stub)
    assert rcode == 1 and "!!!" in out
    starts(calls, want)


@pytest.mark.parametrize("stub, upto", [
    ({"STUB_REBOOT_RC": 1}, 1),
    ({"STUB_CLEAR_RC": 1}, 2),
    ({"STUB_STAGE_RC": 1}, 3),
])
def test_an_early_failure_puts_the_box_back_and_releases(flow, stub, upto):
    rcode, out, calls, log, alive = flow.run(**stub)
    assert rcode == 1 and "the step did NOT finish" in out, out[-2000:]
    starts(calls, BEFORE + BOX[:upto] + PUTBACK)


def test_a_failed_bench_still_puts_the_box_back_then_says_so(flow):
    rcode, out, calls, log, alive = flow.run(STUB_RUN_RC=1, STUB_JSONL="")
    assert rcode == 1 and "!!! FAILED: run no-jsonl" in out, out[-2000:]
    starts(calls, BEFORE + BOX + PUTBACK)
    rcode, out, calls, log, alive = flow.run(STUB_PUTBACK_RC=1)
    assert rcode == 1 and "FAILED: cleanup" in out


@pytest.mark.parametrize("sig", sorted(SIGNALS))
def test_a_signal_during_the_bench_stops_it_then_puts_the_box_back(flow, sig):
    rcode, out, calls, log, alive = flow.run(STUB_HANG=1, STUB_KILL=sig)
    assert rcode == SIGNALS[sig], f"SIG{sig}: rc {rcode}\n{out[-2000:]}"
    assert not alive and "RUN never stopped" not in log
    lines = log.splitlines()
    assert lines.index("RUN got INT") < lines.index("RUN ended") < \
        lines.index("CALL rcstep.py clear --save leftover --wait-agent 300"), log
    starts(calls, BEFORE + BOX + PUTBACK)


def test_signals_during_the_put_back_are_reported_and_ignored(flow):
    sigs = " ".join(sorted(SIGNALS))
    rcode, out, calls, log, alive = flow.run(STUB_SIG_AT="leftover", STUB_SIGS=sigs)
    assert rcode == 0, out[-3000:]
    assert out.count("a signal came while the box is being put back - ignored") == len(SIGNALS) - 2   # not PIPE, XFSZ
    starts(calls[:len(BEFORE) + len(BOX) + len(PUTBACK)], BEFORE + BOX + PUTBACK)
    # the same while the EXIT trap puts the box back after a signal
    rcode, out, calls, log, alive = flow.run(STUB_HANG=1, STUB_KILL="TERM", STUB_SIG_AT="leftover",
                                             STUB_SIGS="INT TERM QUIT PROF")
    assert rcode == 143 and not alive, out[-3000:]
    starts(calls, BEFORE + BOX + PUTBACK)


def test_a_failed_step_then_every_signal_during_the_exit_traps_put_back(flow):
    """the EXIT trap's own put-back (a step that failed: the stage) quiets all twelve signals as the
    end path's does: each is reported and ignored (PIPE and XFSZ silently), the put-back runs to its
    end, the hold is released, and the exit status is the failure's"""
    sigs = " ".join(sorted(SIGNALS))
    rcode, out, calls, log, alive = flow.run(STUB_STAGE_RC=1, STUB_SIG_AT="leftover", STUB_SIGS=sigs)
    assert rcode == 1, out[-3000:]
    assert "the step did NOT finish" in out and "STEP leftover ended" in log
    assert out.count("a signal came while the box is being put back - ignored") == len(SIGNALS) - 2   # not PIPE, XFSZ
    starts(calls, BEFORE + BOX[:3] + PUTBACK)


def test_a_bench_that_will_not_stop_leaves_the_box_and_the_hold_alone(flow):
    fast = {"RINGCOST_STOP_WAIT": 2, "RINGCOST_STOP_WAIT2": 1, "RINGCOST_TERM_WAIT": 2}
    rcode, out, calls, log, alive = flow.run(STUB_HANG=1, STUB_KILL="TERM", STUB_DEAF=2, **fast)
    assert rcode == 143 and "is STILL running" in out and "NOTHING was cleared" in out, out[-2000:]
    starts(calls, BEFORE + BOX)
    assert alive, "the stub bench should have outlived the step (the test ended it)"
    # only SIGTERM stops it: the second stage of stop_child, then the put-back
    rcode, out, calls, log, alive = flow.run(STUB_HANG=1, STUB_KILL="INT", STUB_DEAF=1, **fast)
    assert rcode == 130 and "RUN got TERM" in log and not alive, out[-2000:]
    starts(calls, BEFORE + BOX + PUTBACK)
