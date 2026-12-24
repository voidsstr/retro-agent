#!/usr/bin/env python3
"""gate.py - the mglx M1 gate (docs/v2-minigl-plan.md 1.3) from one v2batch.py batch.

    python3 voodoo-cleanroom/voodoo2/gate.py results/batch_<stamp>_mglx_gate \\
        --shots <shotmatch verdict>.json [--shots ...] [--json]

The batch is plans/mglx_gate.json, or plans/mglx_gate_c.json (step C, three arms), run with
v2batch.py --reboot - or, on a night with no reboot, as the FIRST Glide batch of a boot that
tools/box243.py proved Glide-free, with that proof read before it and a check after it
(--boot-proof BEFORE.json --boot-after AFTER.json; tools/bootproof.py says what is required).
It prints PASS or FAIL with the numbers - both medians, the ratio, min(mglx)
against max(332ee07b), the pixel table - and every check that failed. Exit 0 PASS, 1 FAIL, 2 when
the batch cannot be read.

The arms are told apart by what the runs staged, never by their labels: A is Quake II's own
MiniGL 332ee07b (a --gl-dll whose md5 is A_MD5), B is mglx (v2run.py read an mglx RT_VERSION in
the staged file and fetched its log), T is mglx whose run set MGLX_TRANSPORT=0 (--env; mglx reads
it as log.c's env_int does). A batch with a T run is a three-arm batch (WP8, mglx_gate_c.json):
B is then mglx as built over a glide2x that offers the transport, so step C, and T the same build
held to step B - the extra arm, measured beside the gate and never part of its speed condition.
Each mglx run's own log says which step it drew with ("pkt: step C - ..." or "pkt: step B -
<why>" at each context, "pkts=N" in its summary) and which switches it read ("switches: ..."), and
the "mglx steps" check holds the arms to it: in a three-arm batch every B run drew step C and wrote
packets, every T run drew step B because of MGLX_TRANSPORT=0 and wrote none, and every timed mglx
run read the same switches but transport (so no MGLX_VALIDATE, MGLX_EMIT or MGLX_CULL in a
timing, and no MGLX_HDRFIRST: that is the 86Box VM's store order, plan 6.4); in a two-arm batch
the B runs agree on one step. The gate:

- speed: the timed sound-off runs come in the order A B B A A B B A A B (three arms: A B T T B A
  A B T T B A A B T, ABBA mirrored over three, five runs each) after a warm-up A that is not a
  timing; median(B) >= 1.08 x median(A), and min(B) > max(A). T's median, its ratio to A and B's
  ratio to T (what step C buys over step B) are reported, not judged;
- the same glide2x file in every run of every arm (staged, not stock), 640x480, 688 frames of
  demo1, one mglx build (both mglx arms) and the twelve MGLX_PINS confirmed held in every run;
- correctness: no '!!!' line in any run (v2run.py's, which include mglx.log's STUB, UNSUPPORTED
  and truncation lines - and the saved mglx.log is read again here), no dialog left open, nothing
  left unrestored, no stopped batch, one clean boot, and config.cfg naming 3dfxgl after the last
  cell (the z_restore cell, R21);
- sound on: mglx not slower than 332ee07b in the one sound-on pair;
- pixels: the shot windows' verdicts from shotmatch.py (plans/mglx_shot.json, a separate batch),
  given with --shots. Without them the gate FAILS: the pixels are not proven.

Kingpin's MiniGL 1.48 (4cfb7da7, out/minigl/mgl148.dll staged as mgl148: Quake II's 3dfxgl.dll on
.243 since 2026-12) may run as an extra arm M instead of T (plans/mglx_gate.json): reported - its
median, mglx / 1.48 and 332ee07b / 1.48 - never judged; the order is then A B M M B A A B M M B A A B
M.

No step C on silicon (the .243 rule until the 86Box VM's clean step C, with the user present -
plan 6.5): gate.py REFUSES a batch in which any mglx run's own log does not prove it wrote no
packet (v2run.mglx_packet_proof: a whole log, no "pkt: step C" line, a step B line and a summary
whose pkt counters are 0 - only a build shown to have no emitter may leave the step line out),
and so with every --other-batch given (the shot batch, the load batch). --step-c lifts that for
plans/mglx_gate_c.json, the attended step C gate - and on any host but the 86Box VMs only when
the batch's summary.json carries the attended record v2batch.py wrote for it (an operator, and a
step C record: a passing VM step C batch, a passing inert check on this host and the asm
packet diff; attended_problems). verdict() takes allow_packets=False by default (the review of
2026-12-23): step C is an explicit opt-in from Python too.

Every batch must also carry v2batch.py's box_final (the game folder read back after the last
cell and matched against the plan's "box_final", or against what the batch found before its
first cell): a batch without a matching one FAILS "box put back".

A plan with "step": "B" (plans/mglx_gate.json, mglx_shot.json, mglx_m1load.json) holds every mglx
cell at step B by its own --env (MGLX_TRANSPORT=0, FX_V2_CMD_TRANSPORT=0): those runs are arm B,
not the three-arm batch's T.

G-A (after step A, the parity build) is reported beside it: mglx more than 5 % slower than
332ee07b means stop and profile before step B.

The shot verdict this reads (v2/tools/shotmatch.py, WP1 - one file per run of it, or several
windows in one):

    {"windows": [{"name": "340-365", "pass": true, "clean_frames": 24, "noisy_frames": 2,
                  "ambiguous_frames": 0, "differing_pixels": 0,
                  "covers": ["world", "alias_model", ...]}, ...]}

A window passes with "pass" true, at least MIN_CLEAN clean frames, no ambiguous frame and no
differing pixel in a clean frame; together the windows must cover every item of COVERAGE (6.6).
"""
import argparse
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2run  # noqa: E402  (MGLX_PINS, mglx_log_checks, config_cvars)
sys.path.insert(0, os.path.join(HERE, "tools"))
import bootproof  # noqa: E402  (clean_boot: --reboot, or a boot box243.py proved - finding B)

A_MD5 = "332ee07bf420eae26476223be1cbab1d"     # Quake II 3.20's own 3dfxgl.dll (out/minigl/q2_3dfxgl.dll)
M_MD5 = "4cfb7da7421ae4f7b919a1b9d30b5128"     # Kingpin's MiniGL 1.48 (out/minigl/mgl148.dll), .243's 3dfxgl.dll
ORDER = "ABBAABBAAB"
ORDER3 = "ABTTBAABTTBAABT"      # with T, mglx at MGLX_TRANSPORT=0 (plans/mglx_gate_c.json)
ORDER_M = "ABMMBAABMMBAABM"     # with M, MiniGL 1.48 (plans/mglx_gate.json since 2026-12-23)
RATIO = 1.08
GA_STOP = 0.95
MODE = "640x480"
FRAMES = {"demo1": 688}
MIN_CLEAN = 20
# what the shot windows must show between them (6.6, step 4)
COVERAGE = ("world", "alias_model", "weapon", "hud", "pic_2d", "polyblend", "warp",
            "alpha_surface", "sky", "sprite_or_beam", "dynamic_light", "console_text")


def load_batch(bdir):
    """summary.json, plan.json, batch.log, config_after.cfg and each cell's results.json and mglx.log"""
    with open(os.path.join(bdir, "summary.json")) as f:
        summ = json.load(f)
    plan = {}
    if os.path.exists(os.path.join(bdir, "plan.json")):
        with open(os.path.join(bdir, "plan.json")) as f:
            plan = json.load(f)
    blog = ""
    if os.path.exists(os.path.join(bdir, "batch.log")):
        with open(os.path.join(bdir, "batch.log")) as f:
            blog = f.read()
    after = None
    if os.path.exists(os.path.join(bdir, "config_after.cfg")):
        with open(os.path.join(bdir, "config_after.cfg"), "rb") as f:
            after = f.read()
    cells = []
    for row in summ.get("cells", []):
        run = os.path.join(HERE, row["run"]) if row.get("run") else None
        res, log = {}, None
        if run and os.path.exists(os.path.join(run, "results.json")):
            with open(os.path.join(run, "results.json")) as f:
                res = json.load(f)
        if run and os.path.exists(os.path.join(run, "mglx.log")):
            with open(os.path.join(run, "mglx.log"), "rb") as f:
                log = f.read()
        cells.append({"row": row, "res": res, "mglx_log": log})
    return {"dir": bdir, "summary": summ, "plan": plan, "batch_log": blog, "config_after": after,
            "cells": cells}


def env_zero(env, name):
    """True when the run's environment (results.json "env", from --env) sets `name` to a value
    mglx reads as 0: decimal, or hex after 0x, with an optional '-', and nothing else around it
    (minigl/src/log.c env_int; a value it cannot read leaves the default)"""
    for k, v in (env or {}).items():
        if k.upper() == name:
            return v2run.mglx_env_int(v) == 0
    return False


def mglx_switches_env(res):
    """the MGLX_* variables the run set itself, but its log's (v2run.py sets MGLX_LOG)"""
    return {k.upper(): v for k, v in (res.get("env") or {}).items()
            if k.upper().startswith("MGLX_") and k.upper() != "MGLX_LOG"}


def arm(res, step=None):
    """'B' for an mglx run, 'T' for an mglx run at MGLX_TRANSPORT=0, 'A' for a 332ee07b run, 'M'
    for a MiniGL 1.48 run, None for anything else (z_restore). step: the plan's "step" - in a
    step B plan every mglx run is B, whatever holds it at step B"""
    if "mglx_log" in res or res.get("mglx"):
        if step == "B":
            return "B"
        return "T" if env_zero(res.get("env"), "MGLX_TRANSPORT") else "B"
    md5 = (res.get("gl_dll") or {}).get("md5")
    if md5 == A_MD5:
        return "A"
    if md5 == M_MD5:
        return "M"
    return None


def packet_problems(batches):
    """the mglx runs of these batches whose own logs do not prove that no packet was written
    (v2run.mglx_packet_proof), as 'batch/label: why', and how many runs were read"""
    bad, n = [], 0
    for b in batches:
        for c in b["cells"]:
            if not ("mglx_log" in c["res"] or c["res"].get("mglx")):
                continue
            n += 1
            ok, why, _ = v2run.mglx_packet_proof(c["mglx_log"], c["res"].get("mglx_emitter"))
            if not ok:
                bad.append("%s/%s: %s" % (os.path.basename(os.path.normpath(b["dir"])),
                                          c["row"].get("label"), why))
    return bad, n


def step_of(info):
    """'C' or 'B' when every "pkt: step" line of an mglx log names that step, 'mixed' when they
    differ, None when there is none (an mglx from before step C)"""
    steps = set(info.get("pkt_steps") or [])
    return None if not steps else steps.pop() if len(steps) == 1 else "mixed"


def steps_problems(three, arm_cells, infos, step=None):
    """what the "mglx steps" check finds: each mglx arm drew with the step it stands for (step: the
    plan's "step"; in a step B plan the B runs set MGLX_TRANSPORT themselves)"""
    bad = []
    seen = {}
    timed_sw = {}
    for (a, c), info in zip(arm_cells, infos):
        if a not in ("B", "T") or info is None:
            continue
        lab = c["row"].get("label")
        st = step_of(info)
        seen.setdefault(a, set()).add(st)
        lines = info.get("pkt_step_lines") or []
        if st == "mixed":
            bad.append("%s: drew with both steps (%s)" % (lab, "; ".join(lines[:2])))
            continue
        if a == "T":
            if st != "B" or not all("pkt: step B - MGLX_TRANSPORT=0" in x for x in lines):
                bad.append("%s: MGLX_TRANSPORT=0, but its log says %s" % (
                    lab, "; ".join(lines[:2]) or "no pkt: step line"))
            elif info.get("pkts"):
                bad.append("%s: MGLX_TRANSPORT=0, but its summary counts pkts=%d" % (lab, info["pkts"]))
        elif step == "B" and st == "C":
            bad.append("%s: a step B plan, but its log says %s" % (lab, "; ".join(lines[:2])))
        elif three:
            if st != "C":
                bad.append("%s: the step C arm, but its log says %s" % (
                    lab, "; ".join(lines[:2]) or "no pkt: step line (an mglx from before step C?)"))
            elif not info.get("pkts"):
                bad.append("%s: step C attached and wrote no packet (pkts=%s)" % (lab, info.get("pkts")))
        if c["row"].get("timing", True):
            sw = info.get("switches")
            env = mglx_switches_env(c["res"])
            if a == "T" or step == "B":
                env = {k: v for k, v in env.items() if k != "MGLX_TRANSPORT"}
            if env:
                bad.append("%s: a timing with %s set" % (lab, ", ".join("%s=%s" % kv for kv in sorted(env.items()))))
            if sw is None:
                if three:
                    bad.append("%s: its log has no switches line" % lab)
                continue
            if info.get("switches_differ"):
                bad.append("%s: its log has two different switches lines" % lab)
            if sw.get("validate", "0") != "0":
                bad.append("%s: a timing with the validator on" % lab)
            if sw.get("hdrfirst", "0") != "0":       # mglx logs it only when set (minigl/src/log.c)
                bad.append("%s: a timing with MGLX_HDRFIRST on (the VM's header-first store order, "
                           "not silicon's)" % lab)
            held = a == "T" or (step == "B" and env_zero(c["res"].get("env"), "MGLX_TRANSPORT"))
            if sw.get("transport") != ("0" if held else "1"):
                bad.append("%s: its log says transport=%s" % (lab, sw.get("transport")))
            timed_sw[lab] = {k: v for k, v in sw.items() if k not in ("log", "transport")}
    if three and seen.get("B") and "T" not in seen:
        bad.append("no T run")
    if not three and len(seen.get("B", set())) > 1:
        bad.append("the mglx runs drew with different steps: %s" % ", ".join(sorted(map(str, seen["B"]))))
    if len({json.dumps(v, sort_keys=True) for v in timed_sw.values()}) > 1:
        first = next(iter(timed_sw.items()))
        other = [(k, v) for k, v in timed_sw.items() if v != first[1]][0]
        bad.append("the timed mglx runs read different switches (%s: %s; %s: %s)" % (
            first[0], " ".join("%s=%s" % kv for kv in sorted(first[1].items())),
            other[0], " ".join("%s=%s" % kv for kv in sorted(other[1].items()))))
    return bad


VM_AGENTS = v2run.VM_AGENTS


def box_final_problems(summ):
    """why v2batch.py's end-of-batch read of the box (summary.json "box_final") does not show the
    game folder as it should be; [] when it does"""
    bf = summ.get("box_final")
    if not isinstance(bf, dict):
        return ["no box_final in summary.json: nothing read the game folder back after the last cell"]
    if bf.get("match") is not True:
        return ["box_final: %s" % ("; ".join(bf.get("why") or []) or "no match")]
    return []


def on_a_vm(summ):
    return (summ.get("host"), summ.get("port")) in VM_AGENTS


def stepc_record_problems(path, host):
    """what is missing from an attended step C record (plan 6.5) for a step C batch on `host`:
    {"vm_batch": a step C batch run in an 86Box VM, "vm_gate": gate.py --step-c --json PASS over it,
     "inert_batch": an inert check on `host`, "inert_verdict": inertjudge.py --json PASS over it,
     "asm_diff": {"verdict": "SAME", ...} - mglx's step C words against the shipped DLL's own
     packets (the asm triangle setup, R1 3)}; paths relative to voodoo2/ or absolute. [] = complete."""
    def rd(p):
        with open(p if os.path.isabs(p) else os.path.join(HERE, p)) as f:
            return json.load(f)
    try:
        rec = rd(path)
    except (OSError, ValueError, TypeError) as e:
        return ["the step C record %s cannot be read (%s)" % (path, e)]
    bad = []
    for key in ("vm_batch", "vm_gate", "inert_batch", "inert_verdict", "asm_diff"):
        if not rec.get(key):
            bad.append("the step C record names no %s" % key)
    if bad:
        return bad
    try:
        vm = rd(os.path.join(rec["vm_batch"], "summary.json"))
        vplan = rd(os.path.join(rec["vm_batch"], "plan.json"))
        if not on_a_vm(vm):
            bad.append("vm_batch ran on %s:%s, not an 86Box VM" % (vm.get("host"), vm.get("port")))
        if vm.get("stopped") or vplan.get("step") != "C":
            bad.append("vm_batch stopped, or is not a step C plan")
        g = rd(rec["vm_gate"])
        if g.get("pass") is not True or g.get("batch") != os.path.basename(os.path.normpath(rec["vm_batch"])):
            bad.append("vm_gate is not a PASS of gate.py --step-c over vm_batch")
        ib = rd(os.path.join(rec["inert_batch"], "summary.json"))
        if ib.get("host") != host or ib.get("stopped"):
            bad.append("inert_batch is not a whole batch on %s" % host)
        iv = rd(rec["inert_verdict"])
        if iv.get("pass") is not True:
            bad.append("inert_verdict is not a PASS")
        ad = rd(rec["asm_diff"])
        if ad.get("verdict") != "SAME":
            bad.append("asm_diff does not say SAME (%s)" % ad.get("verdict"))
    except (OSError, ValueError, TypeError, AttributeError) as e:
        bad.append("the step C record's evidence cannot be read (%s)" % e)
    return bad


def attended_problems(summ):
    """for a step C batch on real hardware: what its summary.json lacks of the attended record"""
    if on_a_vm(summ):
        return []
    att = summ.get("attended") or {}
    if not (att.get("operator") or "").strip():
        return ["a step C batch on %s with no operator recorded (v2batch.py --attended)" % summ.get("host")]
    return stepc_record_problems(att.get("stepc_record"), summ.get("host"))


def sound_off(res):
    return (res.get("cvars") or {}).get("s_initsound") == "0"


def glide2x_md5(res):
    v = (res.get("glide") or {}).get("glide2x.dll") or ""
    return v.split(" md5 ")[-1] if " md5 " in v else None


def load_shots(paths):
    windows = []
    for p in paths:
        with open(p) as f:
            j = json.load(f)
        ws = j.get("windows") if isinstance(j, dict) else j
        if not isinstance(ws, list):
            raise ValueError("%s: no list of windows" % p)
        windows += ws
    return windows


def pixel_verdict(windows):
    rows = []
    for w in windows or []:
        clean = int(w.get("clean_frames") or 0)
        amb = int(w.get("ambiguous_frames") or 0) + (1 if w.get("ambiguous") is True else 0)
        diff = int(w.get("differing_pixels") or 0)
        ok = w.get("pass") is True and clean >= MIN_CLEAN and amb == 0 and diff == 0
        rows.append({"name": str(w.get("name")), "pass": ok, "clean_frames": clean,
                     "noisy_frames": w.get("noisy_frames"), "ambiguous_frames": amb,
                     "differing_pixels": diff, "covers": list(w.get("covers") or [])})
    covered = set()
    for r in rows:
        covered.update(r["covers"])
    missing = [c for c in COVERAGE if c not in covered]
    ok = bool(rows) and all(r["pass"] for r in rows) and not missing
    why = ("no shotmatch verdict given (--shots): the pixel gate is not proven" if not rows else
           "; ".join(["window %s: %s" % (r["name"], "pass" if r["pass"] else
                      "FAIL (pass flag, >= %d clean frames, no ambiguous frame, 0 differing pixels)" % MIN_CLEAN)
                      for r in rows if not r["pass"]]
                     + (["coverage missing: " + ", ".join(missing)] if missing else [])) or "every window passes")
    return {"pass": ok, "windows": rows, "missing": missing, "why": why}


def verdict(batch, windows=None, allow_packets=False, others=(), boot=None):
    """boot: (BEFORE, AFTER) tools/box243.py records for a batch run without --reboot
    (tools/bootproof.py: the first Glide batch of a boot proven Glide-free)"""
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    summ = batch["summary"]
    cells = batch["cells"]
    check("batch ran whole", not summ.get("stopped") and cells,
          "stopped: %s" % summ.get("stopped") if summ.get("stopped") else "%d cells" % len(cells))
    check("one clean boot", *bootproof.clean_boot(batch, boot))
    step = (batch.get("plan") or {}).get("step")
    arms = [arm(c["res"], step) for c in cells]
    three = "T" in arms
    has_m = "M" in arms
    unknown = [c["row"].get("label") for c, a in zip(cells, arms)
               if a is None and c["res"].get("gl_dll")]
    check("arms", not unknown and "A" in arms and "B" in arms and not (three and has_m),
          "cells staged with neither 332ee07b, MiniGL 1.48 nor mglx: %s" % ", ".join(unknown) if unknown else
          "both extra arms in one batch (T and M): one at most" if three and has_m else
          "%d 332ee07b, %d mglx%s%s" % (arms.count("A"), arms.count("B"),
                                        ", %d mglx at MGLX_TRANSPORT=0" % arms.count("T") if three else "",
                                        ", %d MiniGL 1.48" % arms.count("M") if has_m else ""))
    first = cells[0] if cells else None
    check("warm-up", first is not None and arms[0] == "A" and first["row"].get("timing") is False,
          "the first cell is a 332ee07b run that is not a timing" if first is not None and arms[0] == "A"
          and first["row"].get("timing") is False else "no 332ee07b warm-up cell first")

    timed = [(a, c) for a, c in zip(arms, cells)
             if a and c["row"].get("timing", True) and sound_off(c["res"])]
    order = "".join(a for a, _ in timed)
    want_order = ORDER3 if three else ORDER_M if has_m else ORDER
    check("interleave", order == want_order, "timed sound-off runs: %s (want %s)" % (order or "none", want_order))

    arm_cells = [(a, c) for a, c in zip(arms, cells) if a]
    g2 = {glide2x_md5(c["res"]) for _, c in arm_cells}
    check("same glide2x", len(g2) == 1 and None not in g2,
          "glide2x.dll md5: %s" % ", ".join(sorted(x or "stock/kept - not staged" for x in g2)))
    b_md5 = {(c["res"].get("gl_dll") or {}).get("md5") for a, c in arm_cells if a in ("B", "T")}
    b_ver = {(c["res"].get("mglx") or {}).get("expected") for a, c in arm_cells if a in ("B", "T")}
    check("one mglx build", len(b_md5) == 1 and len(b_ver) == 1 and None not in b_ver,
          "mglx.dll md5 %s, %s" % (", ".join(sorted(str(x) for x in b_md5)),
                                   ", ".join(sorted(str(x) for x in b_ver))))
    bad_mode = [c["row"].get("label") for _, c in arm_cells if c["res"].get("mode_ran") != MODE]
    check("640x480", not bad_mode, "not %s: %s" % (MODE, ", ".join(map(str, bad_mode))) if bad_mode
          else "every run set mode 3, 640 480")
    bad_frames = [c["row"].get("label") for _, c in arm_cells
                  if c["res"].get("frames") != FRAMES.get(c["res"].get("demo", "demo1"))]
    check("688 frames", not bad_frames, "short or missing timedemo: %s" % ", ".join(map(str, bad_frames))
          if bad_frames else "every run: 688 frames of demo1")
    want = dict(v2run.MGLX_PINS)
    bad_pins = [c["row"].get("label") for _, c in arm_cells
                if c["res"].get("pins") != want or (c["res"].get("config_cfg") or {}).get("pins_held") is not True]
    check("pins", not bad_pins, "not pinned, or not confirmed held: %s" % ", ".join(map(str, bad_pins))
          if bad_pins else "the %d MGLX_PINS held in every run" % len(want))

    bang = ["%s: %s" % (c["row"].get("label"), x) for c in cells for x in (c["res"].get("unverified") or [])]
    no_res = [c["row"].get("label") for c in cells if not c["res"]]
    check("no !!!", not bang and not no_res, "; ".join(bang[:6]) if bang else
          ("no results.json: %s" % ", ".join(map(str, no_res)) if no_res else "no run has an unverified line"))
    rest = ["%s: %s" % (c["row"].get("label"), c["res"]["restore_error"]) for c in cells if c["res"].get("restore_error")]
    rest += ["%s: config.cfg not put back" % c["row"].get("label") for _, c in arm_cells
             if (c["res"].get("config_cfg") or {}).get("restored") is not True]
    kills = [c["row"].get("label") for c in cells if "killed" in (c["res"].get("note") or "")]
    check("game folder put back", not rest and not kills, "; ".join(rest + ["%s: killed" % k for k in kills])
          if rest or kills else "every staged file and config.cfg put back, no kill")
    bfp = box_final_problems(summ)
    check("box put back", not bfp, "; ".join(bfp[:4]) if bfp else
          "after the last cell the game folder read back as it should be (summary.json box_final)")
    logs = []
    infos = []
    for a, c in arm_cells:
        infos.append(None)
        if a not in ("B", "T"):
            continue
        m = c["res"].get("mglx") or {}
        if not m:
            logs.append("%s: no mglx log record" % c["row"].get("label"))
            continue
        info, lines = v2run.mglx_log_checks(m.get("expected") or "", c["mglx_log"],
                                            c["res"].get("mglx_log") or v2run.MGLX_LOG_PATH)
        if c["mglx_log"] is None:
            lines = ["mglx.log is not in the run folder"]
        else:
            infos[-1] = info
        logs += ["%s: %s" % (c["row"].get("label"), x) for x in lines]
    check("mglx log", not logs, "; ".join(logs[:6]) if logs else
          "every mglx run: its log names the staged build, no STUB, no UNSUPPORTED, no cap")
    sp = steps_problems(three, arm_cells, infos, step)
    steps_seen = sorted({"%s:%s" % (a, step_of(i)) for (a, _), i in zip(arm_cells, infos) if i is not None})
    check("mglx steps", not sp, "; ".join(sp[:6]) if sp else
          "%s; every timed mglx run read the same switches but transport, without the validator" % (
              ", ".join({"B:C": "mglx drew step C", "B:B": "mglx drew step B",
                         "B:None": "mglx logs no step (built before step C)",
                         "T:B": "T drew step B (MGLX_TRANSPORT=0)"}.get(x, x) for x in steps_seen)
              or "no mglx log read"))
    pk, pk_n = packet_problems([batch] + list(others))
    if allow_packets:
        att = attended_problems(summ)
        check("step C attended", not att, "; ".join(att[:4]) if att else
              ("an 86Box VM" if on_a_vm(summ) else "operator %s, step C record complete"
               % (summ.get("attended") or {}).get("operator")))
    check("no packet", allow_packets or not pk,
          ("step C allowed (--step-c); " if allow_packets else "") +
          ("; ".join(pk[:6]) if pk else
           "%d mglx run(s) in %d batch(es): every log proves no packet (no step C line, pkt counters 0)"
           % (pk_n, 1 + len(others))))
    dlg = ["%s: %s" % (c["row"].get("label"), "no WINLIST record" if c["res"].get("dialogs_after") is None
                       else ", ".join(d.get("title", "?") for d in c["res"]["dialogs_after"]))
           for c in cells if c["res"].get("dialogs_after") != []]
    check("no dialog", not dlg, "; ".join(dlg[:6]) if dlg else "no #32770 window after any run")
    after_cfg = ((summ.get("config_cfg") or {}).get("after") or {}).get("gl_driver")
    if after_cfg is None and batch["config_after"] is not None:
        after_cfg = v2run.config_cvars(batch["config_after"]).get("gl_driver")
    check("config.cfg names 3dfxgl", after_cfg == "3dfxgl",
          "after the last cell config.cfg says gl_driver %s" % after_cfg)

    fa = [c["res"].get("fps") for a, c in timed if a == "A"]
    fb = [c["res"].get("fps") for a, c in timed if a == "B"]
    speed = {"a_fps": fa, "b_fps": fb}
    if fa and fb and None not in fa + fb:
        ma, mb = statistics.median(fa), statistics.median(fb)
        speed.update(median_a=ma, median_b=mb, ratio=mb / ma, min_b=min(fb), max_a=max(fa))
        ok = mb >= RATIO * ma and min(fb) > max(fa)
        check("speed", ok, "median 332ee07b %.2f, median mglx %.2f, ratio %.3f (>= %.2f), min mglx %.2f %s "
              "max 332ee07b %.2f" % (ma, mb, mb / ma, RATIO, min(fb), ">" if min(fb) > max(fa) else "<=", max(fa)))
    else:
        check("speed", False, "no complete set of timed runs (332ee07b %s, mglx %s)" % (fa, fb))
    ft = [c["res"].get("fps") for a, c in timed if a == "T"]
    t_arm = None
    if three:
        t_arm = {"t_fps": ft}
        if ft and None not in ft:
            t_arm["median_t"] = statistics.median(ft)
            if "median_a" in speed:
                t_arm["ratio_t_a"] = t_arm["median_t"] / speed["median_a"]
                t_arm["ratio_b_t"] = speed["median_b"] / t_arm["median_t"]
    m_arm = None
    if has_m:
        fm = [c["res"].get("fps") for a, c in timed if a == "M"]
        sm = [c["res"].get("fps") for a, c in zip(arms, cells)
              if a == "M" and c["row"].get("timing", True) and not sound_off(c["res"])]
        m_arm = {"m_fps": fm, "m_sound_fps": sm}
        if fm and None not in fm:
            m_arm["median_m"] = statistics.median(fm)
            if "median_a" in speed:
                m_arm["ratio_b_m"] = speed["median_b"] / m_arm["median_m"]
                m_arm["ratio_a_m"] = speed["median_a"] / m_arm["median_m"]
    snd = [(a, c) for a, c in zip(arms, cells) if a and c["row"].get("timing", True) and not sound_off(c["res"])]
    sa = [c["res"].get("fps") for a, c in snd if a == "A"]
    sb = [c["res"].get("fps") for a, c in snd if a == "B"]
    sound = {"a_fps": sa, "b_fps": sb}
    if len(sa) == 1 and len(sb) == 1 and None not in sa + sb:
        check("sound on", sb[0] >= sa[0], "mglx %.2f, 332ee07b %.2f" % (sb[0], sa[0]))
    else:
        check("sound on", False, "not one sound-on pair (332ee07b %s, mglx %s)" % (sa, sb))
    pix = pixel_verdict(windows)
    check("pixels", pix["pass"], pix["why"])

    ga = None
    if "ratio" in speed:
        ga = {"ratio": speed["ratio"], "stop": speed["ratio"] < GA_STOP}
    return {"pass": all(c["ok"] for c in checks), "checks": checks, "speed": speed, "sound": sound,
            "pixels": pix, "ga": ga, "order": order, "t_arm": t_arm, "m_arm": m_arm,
            "batch": os.path.basename(os.path.normpath(batch["dir"])), "host": summ.get("host"),
            "step_c": bool(allow_packets)}


def render(v, bdir=""):
    out = ["mglx M1 gate (docs/v2-minigl-plan.md 1.3) - %s" % bdir]
    for c in v["checks"]:
        out.append("  %-24s %s  %s" % (c["name"], "ok  " if c["ok"] else "FAIL", c["detail"]))
    if v["pixels"]["windows"]:
        out.append("  pixel windows:")
        out.append("    %-12s %-5s %6s %6s %6s %6s  covers" % ("window", "pass", "clean", "noisy", "ambig", "diff"))
        for r in v["pixels"]["windows"]:
            out.append("    %-12s %-5s %6d %6s %6d %6d  %s" % (r["name"], "yes" if r["pass"] else "NO",
                                                         r["clean_frames"], r["noisy_frames"],
                                                         r["ambiguous_frames"], r["differing_pixels"],
                                                         ", ".join(r["covers"])))
    t = v.get("t_arm")
    if t:
        if "ratio_b_t" in t:
            out.append("  extra arm T (mglx at MGLX_TRANSPORT=0, step B; not a gate condition): median %.2f, "
                       "%.3f x 332ee07b; step C / step B %.3f" % (t["median_t"], t["ratio_t_a"], t["ratio_b_t"]))
        else:
            out.append("  extra arm T (mglx at MGLX_TRANSPORT=0): no complete set of timed runs (%s)" % t["t_fps"])
    mm = v.get("m_arm")
    if mm:
        if "ratio_b_m" in mm:
            out.append("  extra arm M (Kingpin's MiniGL 1.48, 4cfb7da7; not a gate condition): median %.2f; "
                       "mglx / 1.48 %.3f, 332ee07b / 1.48 %.3f; sound on: %s" % (
                           mm["median_m"], mm["ratio_b_m"], mm["ratio_a_m"],
                           ", ".join("%.2f" % x for x in mm["m_sound_fps"] if x is not None) or "none"))
        else:
            out.append("  extra arm M (MiniGL 1.48): no complete set of timed runs (%s)" % mm["m_fps"])
    if v["ga"]:
        out.append("  G-A: mglx/332ee07b %.3f - %s" % (
            v["ga"]["ratio"], "STOP: more than 5 % slower; profile before step B" if v["ga"]["stop"]
            else "within 5 % (no G-A stop)"))
    failed = [c["name"] for c in v["checks"] if not c["ok"]]
    out.append("VERDICT: %s" % ("PASS" if v["pass"] else "FAIL (%s)" % ", ".join(failed)))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("batch", help="results/batch_<stamp>_<name>/ of the mglx_gate.json batch")
    ap.add_argument("--shots", action="append", default=[], help="a shotmatch.py verdict JSON (repeatable)")
    ap.add_argument("--json", action="store_true", help="print the verdict as JSON")
    ap.add_argument("--other-batch", action="append", default=[],
                    help="another batch of the same build (the shot batch, the load batch) whose mglx "
                         "logs must prove no packet too (repeatable)")
    ap.add_argument("--step-c", action="store_true",
                    help="allow mglx runs that wrote packets (plans/mglx_gate_c.json only: after the "
                         "86Box VM's clean step C, with the user present - plan 6.5)")
    ap.add_argument("--boot-proof", metavar="BEFORE.json",
                    help="a batch run without --reboot: tools/box243.py check --require-boot-proven, "
                         "read just before it (tools/bootproof.py)")
    ap.add_argument("--boot-after", metavar="AFTER.json", help="with --boot-proof: box243.py check, read just after it")
    a = ap.parse_args(argv)
    if bool(a.boot_proof) != bool(a.boot_after):
        ap.error("--boot-proof and --boot-after go together")
    try:
        batch = load_batch(a.batch)
        others = [load_batch(d) for d in a.other_batch]
        windows = load_shots(a.shots)
        boot = (bootproof.load(a.boot_proof), bootproof.load(a.boot_after)) if a.boot_proof else None
    except (OSError, ValueError, KeyError) as e:
        print("cannot read the batch: %s" % e, file=sys.stderr)
        return 2
    v = verdict(batch, windows, allow_packets=a.step_c, others=others, boot=boot)
    print(json.dumps(v, indent=1) if a.json else render(v, a.batch))
    return 0 if v["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
