#!/usr/bin/env python3
"""inertjudge.py - the fps half of an inert check (plans/xport2_inert.json, mglx plan 6.5): is a
glide2x with the transport (X) inert for a MiniGL that never asks for it, against the lane's
deployed glide2x (R)?

    python3 tools/inertjudge.py results/batch_<stamp>_xport2_inert [--ref MD5] [--cand MD5]
                                [--gl MD5] [--json out.json]

R and X are told apart by the glide2x.dll md5 each run staged (results.json "glide"): by default
R is cff8df2d (out/glide2x_v2.dll, fork voodoo2-g3-iter e2706dd) and X is 91c78e4a
(results/xport2_1223/out/glide2x_v2.dll, voodoo2-g3-xport2 2c02e4c). Every run must stage the
same MiniGL (--gl; default Kingpin's 1.48, 4cfb7da7) and no mglx: no mglx run, no step C.

PASS needs every check: the batch ran whole after one clean boot (v2batch.py --reboot, or the
first Glide batch of a boot tools/box243.py proved Glide-free: --boot-proof BEFORE.json
--boot-after AFTER.json, tools/bootproof.py); a warm-up over R first, not a
timing; per sound setting (s_initsound 0, and the launcher's sound) the timed runs in the order
R X X R R X X R R X; every run 688 frames of demo1 at 640x480, the plan's pins held, no '!!!'
line, no dialog left open, the game folder and config.cfg put back; config.cfg names 3dfxgl
after the last cell; the batch's own read of the game folder after the last cell matching
(summary.json box_final: glide2x.dll cff8df2d, 3dfxgl.dll 4cfb7da7, nothing staged left); and per
sound setting BOTH |median(X) / median(R) - 1| <= 1 % AND |median(X) - median(R)| no larger than
the spread (max - min) of the R runs - a noisy R alone cannot pass a slower X (the review of
2026-12-23). Untimed cells (the warm-ups: one before each sound setting) are not in the order.
The pixel half is tools/shotmatch.py --batch on the xport2_inert_shot batch: every window PASS.
Exit 0 PASS, 1 FAIL, 2 unreadable.
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
sys.path.insert(0, V2)
import gate     # noqa: E402  (load_batch, glide2x_md5, sound_off, v2run)
sys.path.insert(0, HERE)
import bootproof  # noqa: E402  (clean_boot: --reboot, or a boot box243.py proved - finding B)

REF_MD5 = "cff8df2dc0681bf6608c34b6b32f42da"     # out/glide2x_v2.dll, fork e2706dd (deployed)
CAND_MD5 = "91c78e4aef8adf72ede5a15063f5ec2b"    # results/xport2_1223/out/glide2x_v2.dll, 2c02e4c
GL_MD5 = gate.M_MD5                               # Kingpin's MiniGL 1.48 (out/minigl/mgl148.dll)
ORDER = "RXXRRXXRRX"
MAX_REL = 0.01          # |median X / median R - 1| at most 1 %, as well as inside R's spread


def verdict(batch, ref=REF_MD5, cand=CAND_MD5, gl=GL_MD5, boot=None):
    """boot: (BEFORE, AFTER) tools/box243.py records for a batch run without --reboot"""
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    summ, cells = batch["summary"], batch["cells"]
    check("batch ran whole", not summ.get("stopped") and cells,
          "stopped: %s" % summ.get("stopped") if summ.get("stopped") else "%d cells" % len(cells))
    check("one clean boot", *bootproof.clean_boot(batch, boot))
    arms = []
    for c in cells:
        # z_restore puts .243 back as it was - 3dfxgl over cff8df2d - so it carries R's glide2x
        # md5 but is no R run (gate.arm: None for z_restore)
        md5 = None if c["row"].get("label") == "z_restore" else gate.glide2x_md5(c["res"])
        arms.append("R" if md5 == ref else "X" if md5 == cand else None)
    arm_cells = [(a, c) for a, c in zip(arms, cells) if a]
    odd = [c["row"].get("label") for a, c in zip(arms, cells)
           if not a and c["row"].get("label") != "z_restore"]
    check("arms", not odd and "R" in arms and "X" in arms,
          "cells with neither glide2x: %s" % ", ".join(map(str, odd)) if odd else
          "%d over R (%s), %d over X (%s)" % (arms.count("R"), ref[:8], arms.count("X"), cand[:8]))
    bad_gl = [c["row"].get("label") for _, c in arm_cells
              if (c["res"].get("gl_dll") or {}).get("md5") != gl or "mglx" in c["res"]
              or "mglx_log" in c["res"]]
    check("one MiniGL, no mglx", not bad_gl, "not %s, or an mglx run: %s" % (gl[:8], ", ".join(map(str, bad_gl)))
          if bad_gl else "every run staged %s and no mglx (no step C possible)" % gl[:8])
    first = cells[0] if cells else None
    check("warm-up", first is not None and arms[0] == "R" and first["row"].get("timing") is False,
          "the first cell is an R run that is not a timing" if first is not None and arms[0] == "R"
          and first["row"].get("timing") is False else "no R warm-up cell first")
    bad_mode = [c["row"].get("label") for _, c in arm_cells if c["res"].get("mode_ran") != gate.MODE]
    bad_frames = [c["row"].get("label") for _, c in arm_cells
                  if c["res"].get("frames") != gate.FRAMES.get(c["res"].get("demo", "demo1"))]
    check("640x480, 688 frames", not bad_mode and not bad_frames,
          "; ".join(x for x in ("not %s: %s" % (gate.MODE, ", ".join(map(str, bad_mode))) if bad_mode else "",
                                "short or missing timedemo: %s" % ", ".join(map(str, bad_frames))
                                if bad_frames else "") if x) or "every run: 688 frames of demo1 at 640x480")
    want = dict(gate.v2run.MGLX_PINS)
    bad_pins = [c["row"].get("label") for _, c in arm_cells
                if c["res"].get("pins") != want or (c["res"].get("config_cfg") or {}).get("pins_held") is not True]
    check("pins", not bad_pins, "not pinned, or not confirmed held: %s" % ", ".join(map(str, bad_pins))
          if bad_pins else "the %d pins held in every run" % len(want))
    bang = ["%s: %s" % (c["row"].get("label"), x) for c in cells for x in (c["res"].get("unverified") or [])]
    no_res = [c["row"].get("label") for c in cells if not c["res"]]
    check("no !!!", not bang and not no_res, "; ".join(bang[:6]) if bang else
          ("no results.json: %s" % ", ".join(map(str, no_res)) if no_res else "no run has an unverified line"))
    rest = ["%s: %s" % (c["row"].get("label"), c["res"]["restore_error"]) for c in cells
            if c["res"].get("restore_error")]
    rest += ["%s: config.cfg not put back" % c["row"].get("label") for _, c in arm_cells
             if (c["res"].get("config_cfg") or {}).get("restored") is not True]
    rest += ["%s: killed" % c["row"].get("label") for c in cells if "killed" in (c["res"].get("note") or "")]
    check("game folder put back", not rest, "; ".join(rest[:6]) if rest else
          "every staged file and config.cfg put back, no kill")
    dlg = ["%s: %s" % (c["row"].get("label"), "no WINLIST record" if c["res"].get("dialogs_after") is None
                       else ", ".join(d.get("title", "?") for d in c["res"]["dialogs_after"]))
           for c in cells if c["res"].get("dialogs_after") != []]
    check("no dialog", not dlg, "; ".join(dlg[:6]) if dlg else "no #32770 window after any run")
    after_cfg = ((summ.get("config_cfg") or {}).get("after") or {}).get("gl_driver")
    if after_cfg is None and batch["config_after"] is not None:
        after_cfg = gate.v2run.config_cvars(batch["config_after"]).get("gl_driver")
    check("config.cfg names 3dfxgl", after_cfg == "3dfxgl",
          "after the last cell config.cfg says gl_driver %s" % after_cfg)
    bfp = gate.box_final_problems(summ)
    check("box put back", not bfp, "; ".join(bfp[:4]) if bfp else
          "after the last cell the game folder read back as it should be (summary.json box_final)")

    speed = {}
    for setting, off in (("sound off", True), ("sound on", False)):
        timed = [(a, c) for a, c in arm_cells
                 if c["row"].get("timing", True) and gate.sound_off(c["res"]) == off]
        order = "".join(a for a, _ in timed)
        check("order, %s" % setting, order == ORDER, "timed runs: %s (want %s)" % (order or "none", ORDER))
        fr = [c["res"].get("fps") for a, c in timed if a == "R"]
        fx = [c["res"].get("fps") for a, c in timed if a == "X"]
        s = {"r_fps": fr, "x_fps": fx}
        if len(fr) >= 2 and fx and None not in fr + fx:
            mr, mx = statistics.median(fr), statistics.median(fx)
            spread = max(fr) - min(fr)
            rel = mx / mr - 1
            s.update(median_r=mr, median_x=mx, spread_r=spread, diff=mx - mr, ratio=mx / mr, rel=rel)
            in_spread, in_rel = abs(mx - mr) <= spread, abs(rel) <= MAX_REL
            check("speed, %s" % setting, in_spread and in_rel,
                  "median R %.3f, median X %.3f (%+.3f, %+.2f %%: %s 1 %%); R's spread %.3f (%s)" % (
                      mr, mx, mx - mr, 100 * rel, "within" if in_rel else "OUTSIDE", spread,
                      "the difference is inside it" if in_spread else "the difference is OUTSIDE it"))
        else:
            check("speed, %s" % setting, False, "no complete set of timed runs (R %s, X %s)" % (fr, fx))
        speed[setting] = s
    return {"pass": all(c["ok"] for c in checks), "checks": checks, "speed": speed,
            "ref": ref, "cand": cand, "gl": gl}


def render(v, bdir=""):
    out = ["inert check, fps half (plans/xport2_inert.json; mglx plan 6.5) - %s" % bdir,
           "  R %s, X %s, MiniGL %s" % (v["ref"][:8], v["cand"][:8], v["gl"][:8])]
    for c in v["checks"]:
        out.append("  %-24s %s  %s" % (c["name"], "ok  " if c["ok"] else "FAIL", c["detail"]))
    out.append("  the pixel half: tools/shotmatch.py --batch <the xport2_inert_shot batch>, every window PASS")
    out.append("VERDICT %s" % ("PASS" if v["pass"] else "FAIL"))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("batch")
    ap.add_argument("--ref", default=REF_MD5)
    ap.add_argument("--cand", default=CAND_MD5)
    ap.add_argument("--gl", default=GL_MD5)
    ap.add_argument("--json")
    ap.add_argument("--boot-proof", metavar="BEFORE.json",
                    help="a batch run without --reboot: tools/box243.py check --require-boot-proven, "
                         "read just before it (tools/bootproof.py)")
    ap.add_argument("--boot-after", metavar="AFTER.json", help="with --boot-proof: box243.py check, read just after it")
    a = ap.parse_args(argv)
    if bool(a.boot_proof) != bool(a.boot_after):
        ap.error("--boot-proof and --boot-after go together")
    try:
        batch = gate.load_batch(a.batch)
        boot = (bootproof.load(a.boot_proof), bootproof.load(a.boot_after)) if a.boot_proof else None
    except (OSError, ValueError) as e:
        print("cannot read %s: %s" % (a.batch, e))
        return 2
    v = verdict(batch, a.ref, a.cand, a.gl, boot=boot)
    print(render(v, a.batch))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(v, f, indent=1)
    return 0 if v["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
