"""dryrun.py - the night's .243 job judged on the host, with nothing sent to any box.

    python3 voodoo-cleanroom/voodoo2/results/mglx1223/night_prep/dryrun.py   (from the repo root)

1. every plan the night runs, through v2batch.py's own plan judge (plan_problems, as v2batch
   calls it for 192.168.1.243:9898 without --step-c), with the md5 pins checked against the
   files here and the v2run.py command line v2batch.py builds for each cell;
2. whether v2batch.py would refuse to run without --reboot (previous_batch, previous_needs_reboot);
3. gate.py, tools/inertjudge.py and tools/probejudge.py on synthetic batches shaped as the night's
   (tests/python/test_v2_gate_stepb.py's builders), run with and without --reboot;
4. the F7 pkttime plan: minigl/tools/pkttime/run243.py without --go (a dry run) against the
   committed dry run in results/f7_1223/plan/dryrun.txt.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
MINIGL = ROOT / "voodoo-cleanroom" / "minigl"
HOST, PORT = "192.168.1.243", 9898
F7_PINS = [("pkttime.exe", "ec926a6d80131d92818138f2199e274f"), ("demo1.pktrec", "e18f7e4a2d8376f62b61bed1e8691bc7")]
PLANS = ["xport2_inert", "xport2_inert_shot", "xport2_probe", "mglx_m1load", "mglx_shot", "mglx_gate"]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(ROOT))
import v2batch  # noqa: E402

out = print


def rel(a):
    """a v2run.py argument, with the worktree's own path left out"""
    return a.replace(str(ROOT) + os.sep, "")


def plans():
    v2run = v2batch.v2run_module()
    for name in PLANS:
        plan = json.load(open(V2 / "plans" / (name + ".json")))
        cells = plan["cells"]
        out("== plans/%s.json: %d cell(s), step %s, game dir %s" % (
            name, len(cells), plan.get("step") or "none", v2batch.game_dir_of(plan)))
        probs = v2batch.plan_problems(plan, False, "", None, HOST, PORT)
        out("   plan_problems: %s" % ("none" if not probs else "; ".join(probs)))
        for f, want in sorted(plan.get("md5", {}).items()):
            p = V2 / f
            got = hashlib.md5(p.read_bytes()).hexdigest() if p.is_file() else "MISSING"
            out("   md5 pin %-28s %s  %s" % (f, want[:8], "OK" if got == want else "WRONG: " + got))
        out("   box_final: %s" % json.dumps(plan.get("box_final")))
        for c in cells:
            args = v2batch.cell_args(plan, c)
            mg = v2batch.stages_mglx(plan, c)
            held = v2run.step_b_by_env(v2batch.cell_env(args)) if mg else None
            argv = ["v2run.py", "--host", HOST, "--port", str(PORT), "--label", c["label"]] + \
                v2batch.absolutize(plan.get("common", [])) + v2batch.absolutize(c.get("args", []))
            out("   %-12s timing=%-5s mglx=%-5s held_at_B=%-5s %s" % (
                c["label"], c.get("timing", True), mg, held, " ".join(rel(a) for a in argv)))
        out("")


def no_reboot_refusal():
    d, summ = v2batch.previous_batch(HOST, "batch_99999999")
    out("== v2batch.py without --reboot")
    out("   previous batch on %s: %s" % (HOST, d))
    out("   its summary: reboot %s, needs_reboot %s, stopped %r, %d cell(s)" % (
        (summ or {}).get("reboot"), (summ or {}).get("needs_reboot"), (summ or {}).get("stopped"),
        len((summ or {}).get("cells") or [])))
    need = v2batch.previous_needs_reboot(summ)
    out("   previous_needs_reboot: %s -> %s" % (
        need, "REFUSED without --reboot" if need else "runs without --reboot (not refused)"))
    out("")


def judges():
    spec = importlib.util.spec_from_file_location("stepb", ROOT / "tests" / "python" / "test_v2_gate_stepb.py")
    sys.path.insert(0, str(ROOT / "tests" / "python"))
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    gate = t.load("gate_dry", t.V2 / "gate.py")
    inert = t.load("inert_dry", t.V2 / "tools" / "inertjudge.py")
    probe = t.load("probe_dry", t.V2 / "tools" / "probejudge.py")

    def no_reboot(b):
        p = b / "summary.json"
        s = json.loads(p.read_text())
        s["reboot"] = False
        p.write_text(json.dumps(s))

    def failed(v):
        return [(c["name"], c["detail"]) for c in v["checks"] if not c["ok"]] or "none"

    out("== the judges on synthetic batches shaped as the night's (test_v2_gate_stepb.py)")
    tmp = Path(tempfile.mkdtemp(prefix="v2dry_"))
    try:
        for reboot in (True, False):
            d = tmp / ("gate_%s" % reboot)
            d.mkdir()
            b = t.write_batch(d, t.cells_for(gate, gate.ORDER_M))
            if not reboot:
                no_reboot(b)
            v = gate.verdict(gate.load_batch(str(b)), gate.load_shots([str(t.shots(d))]))
            out("   gate.py       mglx_gate   reboot=%-5s pass=%-5s failed: %s" % (reboot, v["pass"], failed(v)))
        for reboot in (True, False):
            d = tmp / ("inert_%s" % reboot)
            d.mkdir()
            b = t.write_batch(d, t.inert_cells(gate, inert), name="xport2_inert")
            if not reboot:
                no_reboot(b)
            v = inert.verdict(gate.load_batch(str(b)))
            out("   inertjudge.py xport2_inert reboot=%-5s pass=%-5s failed: %s" % (reboot, v["pass"], failed(v)))
        for reboot in (True, False):
            d = tmp / ("probe_%s" % reboot)
            d.mkdir()
            cells, logs = t.probe_cells(gate)
            b = t.write_batch(d, cells, logs=logs, plan={"step": "B"}, name="xport2_probe")
            if not reboot:
                no_reboot(b)
            v = probe.verdict(gate.load_batch(str(b)))
            out("   probejudge.py xport2_probe reboot=%-5s pass=%-5s failed: %s" % (reboot, v["pass"], failed(v)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out("")


def f7():
    cmd = [sys.executable, "tools/pkttime/run243.py", "out/pkttime_f7r", "--ux", "--host", HOST,
           "--reps", "5", "--wait", "150"]
    r = subprocess.run(cmd, cwd=MINIGL, capture_output=True, text=True)
    ref = V2 / "results" / "f7_1223" / "plan" / "dryrun.txt"
    same = r.stdout == ref.read_text()
    out("== F7 pkttime: (cd voodoo-cleanroom/minigl && %s)" % " ".join(cmd[1:]))
    out("   exit %d; %d line(s); %s results/f7_1223/plan/dryrun.txt (md5 %s)" % (
        r.returncode, len(r.stdout.splitlines()), "IDENTICAL to" if same else "DIFFERS from",
        hashlib.md5(r.stdout.encode()).hexdigest()))
    for line in r.stdout.splitlines():
        out("   | " + line)
    for f, want in F7_PINS:                     # plan_243.md, precondition 4
        q = MINIGL / "out" / "pkttime_f7r" / f
        got = hashlib.md5(q.read_bytes()).hexdigest() if q.is_file() else "MISSING"
        out("   md5 pin out/pkttime_f7r/%-12s %s  %s" % (f, want[:8], "OK" if got == want else "WRONG: " + got))
    out("")


if __name__ == "__main__":
    plans()
    no_reboot_refusal()
    judges()
    f7()
