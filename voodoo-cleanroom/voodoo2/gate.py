#!/usr/bin/env python3
"""gate.py - the mglx M1 gate (docs/v2-minigl-plan.md 1.3) from one v2batch.py batch.

    python3 voodoo-cleanroom/voodoo2/gate.py results/batch_<stamp>_mglx_gate \\
        --shots <shotmatch verdict>.json [--shots ...] [--json]

The batch is plans/mglx_gate.json, run with v2batch.py --reboot. It prints PASS or FAIL with the
numbers - both medians, the ratio, min(mglx) against max(332ee07b), the pixel table - and every
check that failed. Exit 0 PASS, 1 FAIL, 2 when the batch cannot be read.

The arms are told apart by what the runs staged, never by their labels: A is Quake II's own
MiniGL 332ee07b (a --gl-dll whose md5 is A_MD5), B is mglx (v2run.py read an mglx RT_VERSION in
the staged file and fetched its log). The gate:

- speed: the timed sound-off runs come in the order A B B A A B B A A B after a warm-up A that is
  not a timing; median(B) >= 1.08 x median(A), and min(B) > max(A);
- the same glide2x file in every run of both arms (staged, not stock), 640x480, 688 frames of
  demo1, one mglx build and the twelve MGLX_PINS confirmed held in every run;
- correctness: no '!!!' line in any run (v2run.py's, which include mglx.log's STUB, UNSUPPORTED
  and truncation lines - and the saved mglx.log is read again here), no dialog left open, nothing
  left unrestored, no stopped batch, one clean boot, and config.cfg naming 3dfxgl after the last
  cell (the z_restore cell, R21);
- sound on: mglx not slower than 332ee07b in the one sound-on pair;
- pixels: the shot windows' verdicts from shotmatch.py (plans/mglx_shot.json, a separate batch),
  given with --shots. Without them the gate FAILS: the pixels are not proven.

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
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2run  # noqa: E402  (MGLX_PINS, mglx_log_checks, config_cvars)

A_MD5 = "332ee07bf420eae26476223be1cbab1d"     # Quake II 3.20's own 3dfxgl.dll (out/minigl/q2_3dfxgl.dll)
ORDER = "ABBAABBAAB"
RATIO = 1.08
GA_STOP = 0.95
MODE = "640x480"
FRAMES = {"demo1": 688}
MIN_CLEAN = 20
# what the shot windows must show between them (6.6, step 4)
COVERAGE = ("world", "alias_model", "weapon", "hud", "pic_2d", "polyblend", "warp",
            "alpha_surface", "sky", "sprite_or_beam", "dynamic_light", "console_text")


def load_batch(bdir):
    """summary.json, batch.log, config_after.cfg and each cell's results.json and mglx.log"""
    with open(os.path.join(bdir, "summary.json")) as f:
        summ = json.load(f)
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
    return {"dir": bdir, "summary": summ, "batch_log": blog, "config_after": after, "cells": cells}


def arm(res):
    """'B' for an mglx run, 'A' for a 332ee07b run, None for anything else (z_restore)"""
    if "mglx_log" in res or res.get("mglx"):
        return "B"
    if (res.get("gl_dll") or {}).get("md5") == A_MD5:
        return "A"
    return None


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


def verdict(batch, windows=None):
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    summ = batch["summary"]
    cells = batch["cells"]
    check("batch ran whole", not summ.get("stopped") and cells,
          "stopped: %s" % summ.get("stopped") if summ.get("stopped") else "%d cells" % len(cells))
    check("one clean boot", summ.get("reboot") is True or "safe-reboot" in batch["batch_log"],
          "v2batch.py --reboot" if summ.get("reboot") is True else
          ("batch.log names safe-reboot" if "safe-reboot" in batch["batch_log"] else
           "the batch was not run with --reboot"))
    arms = [arm(c["res"]) for c in cells]
    unknown = [c["row"].get("label") for c, a in zip(cells, arms)
               if a is None and c["res"].get("gl_dll")]
    check("arms", not unknown and "A" in arms and "B" in arms,
          "cells staged with neither 332ee07b nor mglx: %s" % ", ".join(unknown) if unknown else
          "%d 332ee07b, %d mglx" % (arms.count("A"), arms.count("B")))
    first = cells[0] if cells else None
    check("warm-up", first is not None and arms[0] == "A" and first["row"].get("timing") is False,
          "the first cell is a 332ee07b run that is not a timing" if first is not None and arms[0] == "A"
          and first["row"].get("timing") is False else "no 332ee07b warm-up cell first")

    timed = [(a, c) for a, c in zip(arms, cells)
             if a and c["row"].get("timing", True) and sound_off(c["res"])]
    order = "".join(a for a, _ in timed)
    check("interleave", order == ORDER, "timed sound-off runs: %s (want %s)" % (order or "none", ORDER))

    arm_cells = [(a, c) for a, c in zip(arms, cells) if a]
    g2 = {glide2x_md5(c["res"]) for _, c in arm_cells}
    check("same glide2x", len(g2) == 1 and None not in g2,
          "glide2x.dll md5: %s" % ", ".join(sorted(x or "stock/kept - not staged" for x in g2)))
    b_md5 = {(c["res"].get("gl_dll") or {}).get("md5") for a, c in arm_cells if a == "B"}
    b_ver = {(c["res"].get("mglx") or {}).get("expected") for a, c in arm_cells if a == "B"}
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
    logs = []
    for a, c in arm_cells:
        if a != "B":
            continue
        m = c["res"].get("mglx") or {}
        if not m:
            logs.append("%s: no mglx log record" % c["row"].get("label"))
            continue
        _, lines = v2run.mglx_log_checks(m.get("expected") or "", c["mglx_log"],
                                         c["res"].get("mglx_log") or v2run.MGLX_LOG_PATH)
        if c["mglx_log"] is None:
            lines = ["mglx.log is not in the run folder"]
        logs += ["%s: %s" % (c["row"].get("label"), x) for x in lines]
    check("mglx log", not logs, "; ".join(logs[:6]) if logs else
          "every mglx run: its log names the staged build, no STUB, no UNSUPPORTED, no cap")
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
            "pixels": pix, "ga": ga, "order": order}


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
    a = ap.parse_args(argv)
    try:
        batch = load_batch(a.batch)
        windows = load_shots(a.shots)
    except (OSError, ValueError, KeyError) as e:
        print("cannot read the batch: %s" % e, file=sys.stderr)
        return 2
    v = verdict(batch, windows)
    print(json.dumps(v, indent=1) if a.json else render(v, a.batch))
    return 0 if v["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
