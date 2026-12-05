#!/usr/bin/env python3
"""residue_ab.py - the G03 residue A/B on a box (G03.md 4.4, d3d-plan M1.2):
does 3D state a Glide session leaves behind reach a Direct3D draw, and does
Diag\\D3DSafe bit 1 - the Direct3D-owned 3D baseline - stop it?

    residue_ab.py 192.168.1.124                                  # stencil,all,tmu
    residue_ab.py 192.168.1.124 --classes all,stencil,tmu,tmuconst --label armed

NOT RUN YET. Written with the driver change (2026-12-04), to be run on .124
with the operator per G03.md section 5, one Diag change per clean boot:
  - boot 1, the new build with bit 1 OFF, the default classes (stencil
    FIRST - see CONFOUNDED below): the stencil class at 16 bpp is RECORDED (it
    settles hw-41 S2 either way) and at 32 bpp must pass (the HAL's existing
    32 bpp stencil write); 'all' is the negative control at BOTH depths - its
    named checks (NAMED) must fail, at 32 bpp too, since with bit 1 off
    nothing writes combineMode and the 32 bpp target clears only the stencil;
    fbi, tmu and tmuconst are RECORDED, with which of their named checks held
    (G03.md section 5 names only 'all' as boot 1's negative control, and
    open question 5 makes the per-class runs measurements: which end states
    are hostile and which benign);
  - boot 2, Diag\\D3DSafe = 2: every d3dprobe residue run passes at 16 and
    32 bpp, and stencilMode, stencilOp and clip rectangle 1 read 0 after each
    (armed, the class order does not matter: the baseline clears each class
    before anything draws).
It changes no Diag value and never reboots. It needs OUR driver (vcr-kmd):
the register reads and the ring are vcrctl's.

Per class, every step paced at >= 5 s (--pace, at least 5) - and every mode
switch too: both runners get the pace, so d3dprobe and glidelab each wait it
since the last switch before switching in and hold their mode that long
before switching out. Four sessions a class, each a switch in and out: the
plan states the count before the first step (SESSIONS, switch_count):
  1. cmdFifo0/1 baseSize (`vcrctl reg 80024`, `80054`). A FIFO ON (bit 8) -
     or one that cannot be read - STOPS the run: while a Glide command FIFO is
     on every Direct3D triangle is dropped, so the residue found would be the
     FIFO's (G01's problem, not this one's)
  2. the R/W registers: renderMode 2001e0, fbzMode 200110, stencilMode 2001e4,
     stencilOp 2001e8, clipLeftRight1 200200, clipBottomTop1 200204
  3. the control: d3dprobe_run.py render --full --res 640x480 --bpp 16
     --tests residue --pace <pace> - before this class's Glide session
  4. glidelab_run.py residue --leave <class> --close clean --bpp 32
     --res 640x480 --refresh 60 --pace <pace>
  5. the FIFOs and the R/W registers again: the post-condition that the
     residue is there - after a class that leaves the stencil, stencilMode
     reads 01ffff00 and stencilOp 00000222 (Glide: func NEVER, ref 0, masks
     ff, ENABLE; REPLACE x3 - glidelab.c LEAVE_STENCIL_MODE / _OP)
  6. d3dprobe residue at 16 bpp, the registers, then at 32 bpp, the registers
     (armed: stencilMode, stencilOp and clip1 read 0 after each)
Then the ring (`vcrctl log`, read before the first class as well): 514/1 -
the display DLL's "armed: ... D3D baseline ON|off" - 514/16, a context's
residue read (armed only, log-only), and 513/2's ", N baselines".

A CONTROL THAT FAILS with bit 1 off means an earlier class's residue (or
whatever ran before) is still there: that class's results are CONFOUNDED and
only recorded, never judged - and when that leaves an expectation unjudged
(the stencil's 32 bpp pass, 'all''s negative control) the run SAYS so: a
NOT JUDGED banner, summary.json "not_judged", exit 1. A run cannot report
ok while a proof it was asked for never ran. With bit 1 off nothing on the
Direct3D side writes combineMode, so every class but stencil leaves a
combine residue that confounds the control of the class right AFTER it (the
next Glide session's open writes combineMode 0 before it leaves its own -
gsst.c's _grTex2ppc(FXFALSE) - so a class confounds only its successor). The
stencil class leaves only stencilMode/Op, which its own 32 bpp run clears
(vcr_3d_target_seq), so it goes FIRST: the default stencil,all,tmu judges
stencil and 'all', and records tmu (confounded by 'all'). To judge another
class, run it first after a clean boot, or alone.
`--reset-between` runs `vcrctl reset-engine` before each class's FIFO read
(opt-in: whether a 3D engine reset clears these registers is unmeasured - the
register reads and the control that follow it say).

Every step goes through the runners, which gate their own modes and clean up
after themselves; this script gates every mode either runner will open BEFORE
the first step as well (d3dprobe 640x480 at 16 and 32 bpp at the refresh the
driver picks, glidelab 640x480 at 32 and 16 bpp at 60 Hz), and stops at the
first step that did not end cleanly - an error, a halt (focus lost, the pace
lock busy, another refresh), a timeout, a survivor, a stale FIFO - with a
banner, and without starting anything else.

Evidence (never a scratchpad): KMD/evidence/d3d_residue_<YYYYMMDD>/
<HHMMSS>_<host>[_<label>]/ - steps.jsonl (one line per step, as it happens),
each runner's output (<nn>_<class>_<what>.out), the ring (ring_start.tsv,
ring_end.tsv) and summary.json (the verdicts). Exit 0 when every judged
expectation held, none was left unjudged and nothing stopped; 1 otherwise; 2
when refused before anything switched.
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KMD = HERE.parent
REPO = KMD.parents[1]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
import v56k_bench as vb  # noqa: E402
import mode_sweep as ms  # noqa: E402  (the monitor gate every switching tool shares)
import glidelab_run  # noqa: E402  (residue's classes, depths and the modes it opens)
import vcrlog  # noqa: E402  (the ring's TSV)

VCRCTL = r"C:\vcr\vcrctl.exe"
RES = "640x480"
GLIDE_HZ = 60                    # 640x480@60: VGA timing, in every monitor's range
GLIDE_BPP = 32                   # the residue session's depth (the stencil class's aux buffer)
CONTROL_BPP = 16                 # the control before each class
PROBE_BPPS = (16, 32)            # the Direct3D runs after it
PACE_MIN_S = glidelab_run.RESIDUE_PACE_MIN_S
# stencil FIRST: with bit 1 off every other class confounds the control of the
# class after it, and only stencil's residue is gone by then (its own 32 bpp
# run clears it) - so this judges stencil (32 bpp) and 'all' (the negative
# control); tmu, after 'all', is recorded
DEFAULT_CLASSES = "stencil,all,tmu"
# what every class runs, in order - each session a mode switch in and one out
# (d3dprobe --full: CreateDevice / Release; glidelab: grSstWinOpen / close)
SESSIONS = ("control", "glidelab") + tuple(f"residue{b}" for b in PROBE_BPPS)
SWITCHES_PER_SESSION = 2
# The d3dprobe checks a class's residue must break with bit 1 off - G03.md
# 4.3's "fails under" column, by d3dprobe's own names: every name of the first
# tuple, and at least one of each tuple after it; a class of several parts
# ('all') needs what each part needs (named_checks).
#   fbi: combineMode bit 31 with every input ZERO blanks EVERY draw, at both
#     depths - "fbi combine" is the check that isolates the FBI.
#   tmu: TMU0's local select is left on the OTHER texture (OTHER_TRGB, TMU1's
#     output), so the two-stage MODULATE multiplies one texture by itself
#     (never 800000), while a tmu0 cell can match by chance - whatever TMU1
#     then puts out - so one of the four is enough.
#   tmuconst: the TMU constant 0xffffffff (bit 30, chromaKey/chromaRange) -
#     a white texel reads the same either way, so the white cell is not named.
#   stencil: names nothing - at 16 bpp its effect is hw-41 S2's question
#     (recorded either way); at 32 bpp the target writes stencilMode/Op 0 and
#     the run must pass.
# With bit 1 off only 'all' is judged by them (the negative control); for
# fbi, tmu and tmuconst they are measured - which held is recorded
# ("not_failed") - since G03.md section 5 makes those runs measurements.
NAMED = {"fbi": (("fbi combine",),),
         "tmu": (("tmu1 two-stage",), ("tmu0 white", "tmu0 red", "tmu0 green", "tmu0 grey")),
         "tmuconst": (("tmu1 two-stage",), ("tmu0 red", "tmu0 green", "tmu0 grey")),
         "stencil": ()}
# SstCRegs cmdFifo0/1 baseSize (vcr_fifoguard.h VCR_CMD_BASESIZE(n)); bit 8 = on
CMDFIFO_BASESIZE = (0x80024, 0x80054)
CMDFIFO_EN = 0x100
# the six 3D registers that read back (vcr_3dseq.h, the residue read), BAR0 + 0x200000
REGS = (("renderMode", 0x2001e0), ("fbzMode", 0x200110), ("stencilMode", 0x2001e4),
        ("stencilOp", 0x2001e8), ("clipLeftRight1", 0x200200), ("clipBottomTop1", 0x200204))
# what the baseline writes 0 to that reads back (vcr_3d_d3d_baseline_seq 18, 19, 21, 22)
ZERO_WHEN_ARMED = ("stencilMode", "stencilOp", "clipLeftRight1", "clipBottomTop1")
# what the stencil class leaves (glidelab.c LEAVE_STENCIL_MODE / LEAVE_STENCIL_OP)
STENCIL_LEFT = {"stencilMode": 0x01ffff00, "stencilOp": 0x00000222}
# a runner that has not finished in this long is abandoned: its own EXECW
# budgets and cleanup fit well inside it
RUNNER_TIMEOUT_S = ms.EXECW_CEILING + 4 * ms.HOST_SLACK_S
EV_D3D, EV_ENGINE = 513, 514


def classes_arg(text):
    """--classes: a comma list of glidelab residue classes, each once."""
    out = [c.strip() for c in str(text).split(",") if c.strip()]
    bad = [c for c in out if c not in glidelab_run.RESIDUE_LEAVES]
    if not out or bad or len(set(out)) != len(out):
        raise argparse.ArgumentTypeError(
            f"--classes {text!r}: a comma list of {', '.join(glidelab_run.RESIDUE_LEAVES)}, "
            "each at most once")
    return out


def leaves_stencil(cls):
    return "stencil" in glidelab_run.RESIDUE_LEAVES[cls]


def switch_count(classes):
    """The most mode switches a run of `classes` makes: every class runs
    SESSIONS, each a switch in and one out (fewer when it stops early)."""
    return SWITCHES_PER_SESSION * len(SESSIONS) * len(classes)


def expectation(armed, cls, bpp):
    """What a d3dprobe residue run after `cls` must show (G03.md section 5):
    "pass", "fail" (the class's named checks must fail - named_checks), or
    "record" (a measurement either way)."""
    if armed:
        return "pass"                   # boot 2: the baseline clears every class
    if cls == "all":
        return "fail"                   # boot 1's negative control - at 32 bpp too: with
                                        # bit 1 off nothing writes combineMode
    if cls == "stencil" and bpp == 32:
        return "pass"                   # the HAL's own 32 bpp stencil write
    return "record"                     # stencil at 16 bpp (hw-41 S2) and fbi/tmu/tmuconst:
                                        # measurements (G03.md open question 5)


def named_checks(cls):
    """The d3dprobe checks `cls`'s residue must break with bit 1 off ->
    (every, groups): each name in `every` must fail, and at least one name
    of each group. A class of several parts needs what each part needs."""
    every, groups = [], []
    for part in glidelab_run.RESIDUE_LEAVES[cls]:
        named = NAMED[part]
        if named:
            every += [n for n in named[0] if n not in every]
            groups += [g for g in named[1:] if g not in groups]
    return tuple(every), tuple(groups)


def not_failed(cls, res):
    """The named checks of `cls` that did NOT fail in a d3dprobe RESULT - []
    when its residue broke all it must. A group none of whose checks failed
    reads "one of a/b/c"."""
    failed = set(failed_checks(res, None))
    every, groups = named_checks(cls)
    return ([n for n in every if n not in failed]
            + ["one of " + "/".join(g) for g in groups if not failed & set(g)])


def verdict(res):
    """A d3dprobe RESULT as "pass", "fail" (residue checks failed - a
    measurement) or "error" (no result, an error, or no check ran)."""
    if not isinstance(res, dict) or "error" in res:
        return "error"
    try:
        fail, passed = int(res.get("fail") or 0), int(res.get("pass") or 0)
    except (TypeError, ValueError):
        return "error"
    if fail > 0:
        return "fail"
    return "pass" if passed > 0 else "error"


def failed_checks(res, limit=40):
    """The named checks a d3dprobe RESULT failed: the first `limit` for the
    summary, every one with limit None."""
    checks = res.get("checks") if isinstance(res, dict) else None
    return [str(c.get("at")) for c in checks or () if isinstance(c, dict) and not c.get("ok")][:limit]


def stop_reason(what, rc, res):
    """None, or why the A/B stops after this runner's step: anything but a
    clean end - the host gave up, no RESULT, a refusal, a halt, a timeout, a
    survivor, a stale FIFO, any error. Failed residue CHECKS are a
    measurement, not a reason to stop."""
    if rc is None:
        return (f"{what}: the runner did not finish in {RUNNER_TIMEOUT_S} s and was abandoned - "
                "its tool may still hold the box; check PROCLIST before anything else switches")
    if not isinstance(res, dict):
        return f"{what}: no RESULT line from the runner (rc {rc})"
    for key in ("refused", "halt", "timed_out", "wedged", "stale_cmdfifo"):
        if res.get(key):
            return f"{what}: {key}: {res.get('error') or res.get(key)}"
    if "error" in res:
        return f"{what}: {res['error']}"
    return None


def last_result(text):
    """The runner's RESULT: the last JSON object line naming a "mode"."""
    lines = ms.json_lines(text)
    return next((j for j in reversed(lines) if "mode" in j), None)


async def run_tool(argv, timeout):
    """Run one host runner (d3dprobe_run.py / glidelab_run.py) to its end.
    -> (rc, its output); rc None when it was abandoned after `timeout` s (our
    own child, killed by its handle - the tool it started on the box is NOT
    killed, and the caller stops)."""
    proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        out, _ = await proc.communicate()
        return None, (out or b"").decode("latin1", "replace") + f"\n[host gave up after {timeout} s]"
    return proc.returncode, (out or b"").decode("latin1", "replace")


async def read_reg(box, tool, off):
    """One register through `vcrctl reg` -> int, or None when it was not read."""
    try:
        st, txt = await box.cmd(f"EXEC {tool} reg {off:x}", 60)
    except Exception:
        return None
    j = next((x for x in reversed(ms.json_lines(txt)) if x.get("cmd") == "reg"), None)
    if not j or not j.get("ok"):
        return None
    try:
        return int(str(j.get("value")), 16)
    except ValueError:
        return None


async def read_regs(box, tool):
    """The six R/W 3D registers -> {name: int or None}."""
    return {name: await read_reg(box, tool, off) for name, off in REGS}


async def read_fifos(box, tool):
    """cmdFifo0/1 baseSize -> ({"size0": int|None, "size1": ..}, on): on is
    True when either has bit 8 set OR could not be read (an unread FIFO is not
    a clean one)."""
    vals = {f"size{i}": await read_reg(box, tool, off) for i, off in enumerate(CMDFIFO_BASESIZE)}
    on = any(v is None or v & CMDFIFO_EN for v in vals.values())
    return vals, on


def hexed(regs):
    return {k: (None if v is None else f"{v:08x}") for k, v in (regs or {}).items()}


async def pull_ring(box, tool, after=0):
    """`vcrctl log <after>` -> (text, header, entries); text None when the
    ring could not be read."""
    try:
        st, txt = await box.cmd(f"EXEC {tool} log {after}", 60)
    except Exception as e:
        return None, {}, [f"{type(e).__name__}: {e}"]
    if "#vcrlog" not in txt:
        return None, {}, [txt.strip()[-200:]]
    hdr, entries = vcrlog.parse_tsv(txt)
    return txt, hdr, entries


def armed_from_ring(entries):
    """The display DLL's last 514/1: True "D3D baseline ON", False "off",
    None when the ring holds none."""
    hits = [e for e in entries if isinstance(e, dict) and e.get("code") == EV_ENGINE
            and e.get("a") == 1]
    if not hits:
        return None
    return "D3D baseline ON" in hits[-1].get("msg", "")


def g03_events(entries):
    """The ring's G03 lines: 514/1 (armed), 514/16 (a context's residue read:
    b = what was found - 1 stencil, 2 clip1, 4 renderMode, 8 fbzMode - c =
    the context) and 513/2 (context gone) with its ", N baselines"."""
    out = {"armed": [], "residue_read": [], "context_gone": []}
    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("code") == EV_ENGINE and e.get("a") == 1:
            out["armed"].append({"seq": e["seq"], "d3dsafe": e["b"], "msg": e["msg"]})
        elif e.get("code") == EV_ENGINE and e.get("a") == 16:   # VCR_DDE_G03_RESIDUE
            out["residue_read"].append({"seq": e["seq"], "found": e["b"], "context": e["c"],
                                        "stencil_mode": f"{e['d']:08x}", "msg": e["msg"]})
        elif e.get("code") == EV_D3D and e.get("a") == 2:
            m = re.search(r", (\d+) baselines", e.get("msg", ""))
            out["context_gone"].append({"seq": e["seq"], "baselines": int(m.group(1)) if m else None,
                                        "msg": e["msg"]})
    return out


def judge(armed, cls, rec):
    """The verdicts of one class's record: [{what, want, got, ok}], ok None
    for what is only recorded. Sets rec["confounded"]. A residue verdict
    also carries "failed" (the checks that failed); with bit 1 off and an
    honest control, "not_failed" (the class's named checks that held - a
    "fail" holds only when that is empty: some other check failing is not
    this class's residue); and when a failed control demoted a judged
    expectation to "record", "not_judged" (what it wanted) - the run must
    say that, not pass over it."""
    out = []
    rec["confounded"] = False
    if "control" in rec:                # judged only when it ran (a stop may come first)
        control = verdict(rec["control"].get("result"))
        rec["confounded"] = not armed and control != "pass"
        out.append({"what": f"control {CONTROL_BPP} bpp", "want": "pass" if armed else "record",
                    "got": control, "ok": (control == "pass") if armed else None})
    if leaves_stencil(cls) and "regs_left" in rec:
        left = rec["regs_left"]
        got = "/".join("--------" if left.get(k) is None else f"{left[k]:08x}" for k in STENCIL_LEFT)
        out.append({"what": "stencil left (stencilMode/stencilOp after the session)",
                    "want": "/".join(f"{v:08x}" for v in STENCIL_LEFT.values()), "got": got,
                    "ok": all(left.get(k) == v for k, v in STENCIL_LEFT.items())})
    for bpp in PROBE_BPPS:
        run = rec.get("probe", {}).get(str(bpp))
        if run is None:
            continue
        res = run.get("result")
        want, got = expectation(armed, cls, bpp), verdict(res)
        v = {"what": f"residue {bpp} bpp", "want": want, "got": got, "failed": failed_checks(res)}
        if rec["confounded"]:
            if want != "record":
                v["not_judged"] = want  # a proof asked for that this run cannot give
            v["want"] = want = "record"
        elif not armed and named_checks(cls) != ((), ()):
            v["not_failed"] = not_failed(cls, res)
        if want == "record":
            v["ok"] = None
        elif want == "fail":            # only the named checks count: never "any check"
            v["ok"] = got == "fail" and v.get("not_failed") == []
        else:
            v["ok"] = got == want
        out.append(v)
        regs = rec.get("regs_after", {}).get(str(bpp))
        if regs is not None:
            zero = all(regs.get(k) == 0 for k in ZERO_WHEN_ARMED)
            out.append({"what": f"stencilMode/stencilOp/clip1 after the {bpp} bpp run",
                        "want": "0" if armed else "record",
                        "got": "/".join("--------" if regs.get(k) is None else f"{regs[k]:08x}"
                                        for k in ZERO_WHEN_ARMED),
                        "ok": zero if armed else None})
    return out


class Evidence:
    """The run's directory in the repo tree: steps.jsonl appended as each
    step ends, runner output, the ring and summary.json."""

    def __init__(self, root):
        self.dir = Path(root)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def step(self, rec):
        self.n += 1
        rec = dict(rec, n=self.n, t=time.strftime("%Y-%m-%d %H:%M:%S"))
        with open(self.dir / "steps.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec

    def save(self, name, text):
        (self.dir / name).write_text(text if text is not None else "")
        return name


def evidence_dir(a):
    stamp = time.strftime("%Y%m%d")
    name = time.strftime("%H%M%S") + f"_{a.host}" + (f"_{a.label}" if a.label else "")
    base = Path(a.evidence_dir) if a.evidence_dir else KMD / "evidence" / f"d3d_residue_{stamp}"
    return base / name


def probe_argv(a, bpp):
    # --pace: d3dprobe's own switches (CreateDevice in, Release out) wait it
    # too, not only vcr_pace.h's 3 s floor. d3dprobe_run.py takes MILLISECONDS
    # (d3dprobe.exe's unit); glidelab_run.py takes seconds
    return [sys.executable, str(HERE / "d3dprobe_run.py"), a.host, "render", "--full",
            "--res", RES, "--bpp", str(bpp), "--tests", "residue", "--pace", str(int(round(a.pace * 1000))),
            "--timeout", str(a.timeout), "--tool", a.tool]


def glide_argv(a, cls):
    return [sys.executable, str(HERE / "glidelab_run.py"), a.host, "residue", "--res", RES,
            "--refresh", str(GLIDE_HZ), "--leave", cls, "--close", "clean", "--bpp",
            str(GLIDE_BPP), "--pace", f"{a.pace:g}", "--timeout", str(a.timeout),
            "--tool", a.tool]


async def gate(box, a):
    """Every mode either runner will open, checked before the first step.
    -> (live vcrctl info, plan text, None) or (.., why)."""
    live = await ms.box_json(box.cmd, f"EXEC {a.tool} info")
    if not (isinstance(live, dict) and live.get("ok")):
        return live, None, ("the residue A/B needs vcr-kmd on the box (its register reads and "
                            f"ring are vcrctl's): `vcrctl info` answered {live!r}")
    _, _, probe_modes, why = await ms.fullscreen_gate(
        box.cmd, a.tool, [(640, 480, b, False) for b in dict.fromkeys((CONTROL_BPP,) + PROBE_BPPS)])
    if why:
        return live, None, why
    glide_modes = glidelab_run.glide_modes([RES], GLIDE_HZ, glidelab_run.residue_bpps(GLIDE_BPP))
    rng, _, why = await ms.gate_on_box(box.cmd, a.tool, glide_modes, live=live)
    if why:
        return live, None, why
    plan = (f"d3dprobe at {', '.join(probe_modes)}; glidelab at {', '.join(glide_modes)}"
            f"\n  monitor {ms.describe(rng)}")
    return live, plan, None


async def main_async(a):
    box = vb.Box(a.host)
    a.pace = max(a.pace, PACE_MIN_S)
    live, plan, why = await gate(box, a)
    if why:
        ms.refuse(why)
        return 2
    asked = live.get("d3dsafe")
    asked_bit1 = bool(asked & 2) if isinstance(asked, int) else False
    ev = Evidence(evidence_dir(a))
    switches = switch_count(a.classes)
    print(f"plan: residue A/B, classes {','.join(a.classes)}, every step >= {a.pace:g} s apart"
          f"\n  at most {switches} mode switches = {ms.TIMING_CHANGES_PER_SWITCH * switches} "
          f"timing changes on the cable ({len(a.classes)} classes x {', '.join(SESSIONS)}, "
          f"each in and out through the driver's 31.5 kHz VGA reset), every switch >= "
          f"{a.pace:g} s from the last"
          f"\n  {plan}\n  Diag\\D3DSafe from vcrctl info: {asked} (bit 1 "
          f"{'asked' if asked_bit1 else 'NOT asked'})\n  evidence: {ev.dir}", flush=True)
    summary = {"host": a.host, "label": a.label, "classes": a.classes, "pace_s": a.pace,
               "switches": switches, "d3dsafe": asked, "reset_between": a.reset_between,
               "class_results": [], "stopped": None}
    text, _, start_entries = await pull_ring(box, a.tool, 0)
    ev.save("ring_start.tsv", text or "\n".join(map(str, start_entries)))
    ring_armed = armed_from_ring(start_entries) if text else None
    # bit 1 asked AND the display DLL did not say it stayed off (not a VSA-100)
    armed = asked_bit1 and ring_armed is not False
    summary.update(armed=armed, armed_confirmed=asked_bit1 and ring_armed is True,
                   ring_armed=ring_armed)
    if asked_bit1 and ring_armed is not True:
        ms.banner("BASELINE NOT CONFIRMED", "Diag\\D3DSafe bit 1 is asked but the ring's last "
                  "514/1 " + ("says 'D3D baseline off'" if ring_armed is False else
                              "was not found") + " - judged as " + ("armed" if armed else "off"))
    last_seq = max((e["seq"] for e in start_entries if isinstance(e, dict)), default=0) if text else 0
    first = True

    async def pause():
        nonlocal first
        if not first:
            await asyncio.sleep(a.pace)
        first = False

    async def runner(cls, what, argv):
        await pause()
        rc, out = await run_tool(argv, RUNNER_TIMEOUT_S)
        res = last_result(out)
        name = ev.save(f"{ev.n + 1:02d}_{cls}_{what}.out", out)
        ev.step({"class": cls, "step": what, "argv": argv[1:], "rc": rc, "result": res,
                 "out": name})
        print(json.dumps({"class": cls, "step": what, "rc": rc,
                          "verdict": verdict(res) if what != "glidelab" else
                          ("ok" if isinstance(res, dict) and "error" not in res else "error")}),
              flush=True)
        return {"rc": rc, "result": res}, stop_reason(f"{cls} {what}", rc, res)

    async def regs(cls, when):
        await pause()
        vals = await read_regs(box, a.tool)
        ev.step({"class": cls, "step": "regs", "when": when, "values": hexed(vals)})
        return vals

    async def fifos(cls, when):
        await pause()
        vals, on = await read_fifos(box, a.tool)
        ev.step({"class": cls, "step": "fifo", "when": when, "values": hexed(vals), "on": on})
        if on:
            return (f"{cls} {when}: a command FIFO is ON or unread "
                    f"({hexed(vals)}) - every Direct3D triangle would be dropped; the residue "
                    "found would be the FIFO's (G01). Stopped")
        return None

    stopped = None
    for cls in a.classes:
        rec = {"class": cls}
        summary["class_results"].append(rec)
        if a.reset_between:
            await pause()
            try:
                st, txt = await box.cmd(f"EXEC {a.tool} reset-engine", 60)
            except Exception as e:
                txt = f"{type(e).__name__}: {e}"
            ev.step({"class": cls, "step": "reset-engine", "answer": txt.strip()[-300:]})
        stopped = await fifos(cls, "before")
        if stopped:
            break
        rec["regs_before"] = await regs(cls, "before")
        rec["control"], stopped = await runner(cls, "control", probe_argv(a, CONTROL_BPP))
        if stopped:
            break
        rec["glidelab"], stopped = await runner(cls, "glidelab", glide_argv(a, cls))
        if stopped:
            break
        stopped = await fifos(cls, "left")
        if stopped:
            break
        rec["regs_left"] = await regs(cls, "left")
        rec["probe"], rec["regs_after"] = {}, {}
        for bpp in PROBE_BPPS:
            rec["probe"][str(bpp)], stopped = await runner(cls, f"residue{bpp}", probe_argv(a, bpp))
            if stopped:
                break
            rec["regs_after"][str(bpp)] = await regs(cls, f"after {bpp} bpp")
        if stopped:
            break
    # the ring, after everything (read-only: switches nothing, also after a stop)
    text, _, end_entries = await pull_ring(box, a.tool, last_seq)
    ev.save("ring_end.tsv", text or "\n".join(map(str, end_entries)))
    summary["ring"] = g03_events(start_entries + end_entries)
    summary["ring_read"] = text is not None
    for rec in summary["class_results"]:
        rec["verdicts"] = judge(armed, rec["class"], rec)
        for key in ("regs_before", "regs_left"):
            if key in rec:
                rec[key] = hexed(rec[key])
        if "regs_after" in rec:
            rec["regs_after"] = {k: hexed(v) for k, v in rec["regs_after"].items()}
    summary["stopped"] = stopped
    bad = [f"{r['class']}: {v['what']} wanted {v['want']}, got {v['got']}"
           + (f" (named checks that did not fail: {', '.join(v['not_failed'])})"
              if v.get("not_failed") else "")
           for r in summary["class_results"] for v in r["verdicts"] if v["ok"] is False]
    summary["unexpected"] = bad
    # an expectation a failed control demoted to "record": a proof that was
    # asked for and never ran - the run cannot call itself ok
    not_judged = [f"{r['class']}: {v['what']} (wanted {v['not_judged']})"
                  for r in summary["class_results"] for v in r["verdicts"] if v.get("not_judged")]
    summary["not_judged"] = not_judged
    summary["ok"] = not stopped and not bad and not not_judged
    (ev.dir / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({"host": a.host, "armed": armed, "ok": summary["ok"],
                      "stopped": stopped, "unexpected": bad, "not_judged": not_judged,
                      "evidence": str(ev.dir)}), flush=True)
    if stopped:
        ms.banner("RESIDUE A/B STOPPED", stopped)
    elif bad:
        ms.banner("RESIDUE A/B: NOT AS EXPECTED", "; ".join(bad))
    if not_judged:
        ms.banner("CONFOUNDED - NOT JUDGED", "; ".join(not_judged) + " - its control failed (an "
                  "earlier class's residue is still there); run that class first after a clean "
                  "boot, or alone")
    return 0 if summary["ok"] else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--classes", type=classes_arg, default=classes_arg(DEFAULT_CLASSES),
                    help=f"comma list of {', '.join(glidelab_run.RESIDUE_LEAVES)} "
                         f"(default {DEFAULT_CLASSES}: stencil first, since with bit 1 off a "
                         "class confounds the control of the one after it; boot 2 adds tmuconst)")
    ap.add_argument("--pace", type=float, default=PACE_MIN_S,
                    help=f"seconds between steps, and both runners' own pace before every mode "
                         f"switch (at least {PACE_MIN_S:g}, at most {ms.PACE_MAX_S:g})")
    ap.add_argument("--timeout", type=int, default=180,
                    help="seconds of WORK per runner step (each runner adds its pace budget)")
    ap.add_argument("--tool", default=VCRCTL, help="vcrctl.exe on the box")
    ap.add_argument("--label", help="appended to the evidence directory's name (e.g. armed)")
    ap.add_argument("--reset-between", action="store_true",
                    help="`vcrctl reset-engine` before each class (opt-in: its effect on these "
                         "registers is unmeasured - the reads after it say)")
    ap.add_argument("--evidence-dir", help="instead of evidence/d3d_residue_<date>/")
    a = ap.parse_args()
    if not a.pace <= ms.PACE_MAX_S:     # also NaN: no comparison holds for it
        ap.error(f"--pace {a.pace:g} REFUSED: glidelab.exe and d3dprobe.exe take at most "
                 f"{ms.PACE_MAX_S:g} s")
    if a.label and not re.fullmatch(r"[\w.-]+", a.label):
        ap.error(f"--label {a.label!r}: letters, digits, '_', '.', '-' only (a directory name)")
    sys.exit(asyncio.run(main_async(a)))


if __name__ == "__main__":
    main()
