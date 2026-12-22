#!/usr/bin/env python3
r"""xssum.py - the xstrips gate's results, read from the files it leaves (clean-room lane, 2026-12-21;
rewritten for xstrips3 after the review of xstrips2).

Reads nothing from the box. Exits 1 when a result the claim needs is missing, unmeasured or wrong;
every such line carries "!!!". "NO VERDICT" means the files cannot show the claim either way (a
frame that sent no fan, a positive control that saw no change, a shot whose exit lines were
lost). It fails the gate too: 0 differing pixels between two frames that sent no fan prove nothing.

SPEED. For every round_xs_*/round.json: the cells by name (<group>_<arm><n>: x = RETROGL_STRIPS
unset, the exact rule the candidate makes the default; o = RETROGL_STRIPS=0, the list path = ICD
0.1.104; s = RETROGL_STRIPS=2, 0.1.102's strips), each arm's runs, its median and the difference
from o (from x in DOOM 3's group, which has no o arm). Warm-up and *_xlog cells are listed, not
counted.

THE ICD LOGS (icdlog_*.log: C:\retrogl.log as fetched after a round or a shot). A log is cut into
the processes that loaded the ICD: one "### DllMain PROCESS_ATTACH ... (pid=N) ###" block each (a
block that a FreeLibrary ended and the same pid opened again is the same process). A log with text
but no such header is unreadable. Per process:
  * the builder each of its contexts ran: "strips: RETROGL_STRIPS=.. (fxstrip.h) exact|0.1.102|off
    - ..." (no earlier ICD prints those words, so the line also shows the candidate drew the log);
  * whether it EXITED: a "### DllMain PROCESS_DETACH" line. A process that was terminated (a
    forced close, a crash) has none, and lost its exit lines;
  * its exit lines, printed while a builder ran: "strip totals:" (the WHOLE PROCESS: listed
    triangles, those sent in fans, the fans the rule cut at a tie, an area or a culled triangle)
    and "strip last frame:" (xstrips3: the frame the last buffer swap closed - the frame a capture
    of a frozen demo shows).
The totals are the process's, so the pictures are judged on the last-frame line, not on them.

What each log must show:
  main, rt   the round's last cell (x; the Quake and RtCW bench classes delete the log at every
             run, so it holds that cell alone): the exact rule, exited, totals with fans > 0 -
             else the round timed the list path against itself;
  d3         the last cell (s: RETROGL_STRIPS=2): strips off for DOOM 3's reason, no exit lines;
  tse        one process per cell, in cell order, each with its cell's builder (TSE keeps every
             run's block). A strips-on process that exited has its exit lines. One that did not
             must have been FORCE-killed after WM_CLOSE (its cell log says so) - else it may have
             crashed. At least one exact process must have exited with fans > 0, else TSE is
             unmeasured: re-run the TSE round;
  shot_<l>   one per frozen frame: the title's exe and the arm's builder. x must have exited with
             its last frame counted, and that frame must have sent a fan. An s frame that was
             counted must have sent a strip (an s process that was terminated is noted: the control
             rests on its pixels, and a change in them shows the strips were drawn).

THE PICTURES (framecmp.txt, and each shot's shots/<label>/run.json). A pair is compared over the
rows both labels' own captures agree on; fewer than half the frame's rows is no comparison.
  * o against its repeat: 0 pixels - the frame repeats;
  * o against s, the POSITIVE CONTROL of its title and depth: more than 0 pixels, from an s frame
    that sent strips - a change of vertex order is visible in that frame;
  * x against o, THE CLAIM: 0 pixels, counted only when x's frame sent a fan and its title and
    depth's control saw a change.
Each shot's run.json must name its arm's RETROGL_STRIPS and depth; "close" says whether the game
closed by itself (a forced close loses the exit lines).

    xssum.py [folder]          (default: the folder this script is in)
"""
import json
import re
import statistics
import sys
from pathlib import Path

ARMS = ("x", "o", "s")
NAME = {"x": "unset (default)", "o": "RETROGL_STRIPS=0", "s": "RETROGL_STRIPS=2"}
BUILDER_OF = {"x": "exact", "o": "off", "s": "0.1.102", "d3": "off"}
STRIPS_ENV = {"o": "0", "s": "2"}          # x: unset
CELL = re.compile(r"^(?P<group>.+)_(?P<arm>[xos])(?P<n>\d+)$")
ATTACH = re.compile(r"### DllMain PROCESS_ATTACH: retrogl LOADED by '([^']*)' \(pid=(\d+)\) ###")
DETACH = re.compile(r"### DllMain PROCESS_DETACH: retrogl (process exit|FreeLibrary) \(pid=(\d+)\) ###")
BUILDER = re.compile(r"strips: RETROGL_STRIPS=(\d+)[^(]*\(fxstrip\.h\) (exact|off|0\.1\.102) - (.*)")
TOTALS = re.compile(r"strip totals: (\d+) of (\d+) listed triangles sent in (\d+) strip\(s\), "
                    r"(\d+) in (\d+) fan\(s\), the rest in (\d+) list call\(s\); the exact rule "
                    r"ended (\d+) fan\(s\) at a y tie(?:,| and) (\d+) at an area in doubt"
                    r"(?: and (\d+) at a triangle Glide culls)?")
LAST = re.compile(r"strip last frame: swap (\d+) sent (\d+) of (\d+) listed triangles in (\d+) "
                  r"fan\(s\) and (\d+) in (\d+) strip\(s\)")
D3 = "strips stay off in DOOM 3"
PAIR = re.compile(r"^(\S+) vs (\S+): (\d+) pixel\(s\) differ in (\d+) of (\d+) rows compared "
                  r"\((\d+)x(\d+);")
LABEL = re.compile(r"^(?P<title>q3|rt)(?P<arm>[xos])(?P<depth>\d+)(?P<rep>b?)$")
EXE = {"q3": "quake3", "rt": "wolf"}
SHOTS = ("q3x32", "q3o32", "q3s32", "q3o32b", "q3x16", "q3o16", "q3s16", "rtx16", "rto16", "rts16")
REPEATS = (("q3o32", "q3o32b"),)
CLAIMS = (("q3x32", "q3o32"), ("q3x16", "q3o16"), ("rtx16", "rto16"))
CONTROLS = {("q3", "32"): ("q3o32", "q3s32"), ("q3", "16"): ("q3o16", "q3s16"),
            ("rt", "16"): ("rto16", "rts16")}
ROUND_LOGS = {"icdlog_main.log": "quake3", "icdlog_rt.log": "wolf"}   # the last cell: x


# ---- speed ------------------------------------------------------------------------------------

def rounds(root):
    for p in sorted(root.glob("round_xs_*/round.json")):
        try:
            yield p.parent.name, json.loads(p.read_text())
        except ValueError as e:
            print(f"{p}: unreadable ({e})")


def arm_of(extra):
    """the arm a cell's extra arguments run: x (RETROGL_STRIPS unset or empty), o (0), s (2), ? (else)"""
    extra, val = list(extra or []), None
    for flag, kv in zip(extra, extra[1:]):
        if flag == "--env" and kv.startswith("RETROGL_STRIPS="):
            val = kv.split("=", 1)[1]
    return "x" if val in (None, "") else {v: k for k, v in STRIPS_ENV.items()}.get(val, "?")


def fps_table(root):
    bad = 0
    for rname, rec in rounds(root):
        print(f"== {rname}: {len(rec.get('cells', []))} cell(s)"
              + (f"  STOPPED: {rec['stopped']}" if rec.get("stopped") else ""))
        groups, other = {}, []
        for c in rec.get("cells", []):
            m = CELL.match(c.get("name", ""))
            if m and arm_of(c.get("extra")) != m["arm"]:
                print(f"   !!! {c['name']}: named the {m['arm']} arm, but its arguments run the "
                      f"{arm_of(c.get('extra'))} arm")
                bad = 1
            elif m and c.get("fps") is not None:
                groups.setdefault(m["group"], {}).setdefault(m["arm"], []).append(c["fps"])
            else:
                other.append(f"{c.get('name')} {c.get('fps')}")
        if other:
            print("   not counted: " + ", ".join(other))
        for g, arms in groups.items():
            med = {a: statistics.median(v) for a, v in arms.items() if v}
            # against o (the list path) where the group has it; DOOM 3's round has no o arm - there
            # the default IS the list path (strips stay off in its process), so s is read against x
            ref = "o" if "o" in med else "x"
            for a in ARMS:
                if a not in arms:
                    continue
                d = ""
                if a != ref and med.get(ref):
                    d = f"  {100.0 * (med[a] - med[ref]) / med[ref]:+.1f} % vs {ref}"
                runs = ", ".join(f"{v:.1f}" for v in arms[a])
                print(f"   {g:7s} {a} {NAME[a]:17s} {runs:28s} median {med[a]:7.2f}{d}")
            if "x" not in arms or len(arms) < 2:
                print(f"   {g:7s} !!! an arm is missing - no verdict")
                bad = 1
    return bad


# ---- the ICD's logs ---------------------------------------------------------------------------

def processes(text):
    """(the processes that loaded the ICD, in log order; non-blank lines before the first header)"""
    procs, cur, stray = [], None, 0
    for line in text.splitlines():
        m = ATTACH.search(line)
        if m:
            pid = int(m[2])
            if cur is not None and cur["pid"] == pid and cur["detach"] == "FreeLibrary":
                cur["loads"] += 1            # the same process opened the ICD again
                cur["detach"], cur["last"] = None, None
            else:
                cur = {"exe": m[1], "pid": pid, "loads": 1, "builders": [], "detach": None,
                       "totals": [], "last": None}
                procs.append(cur)
            continue
        if cur is None:
            stray += bool(line.strip())
            continue
        b = BUILDER.search(line)
        if b:
            cur["builders"].append((b[2], b[3]))
            continue
        d = DETACH.search(line)
        if d:
            cur["detach"] = d[1]
            continue
        t = TOTALS.search(line)
        if t:
            cur["totals"].append([None if g is None else int(g) for g in t.groups()])
            continue
        last = LAST.search(line)
        if last:
            cur["last"] = [int(g) for g in last.groups()]
    return procs, stray


def read_log(path):
    """(processes, problems) of one fetched ICD log"""
    if not path.is_file():
        return [], [f"{path.name} is missing"]
    text = path.read_text(encoding="latin-1", errors="replace")
    procs, stray = processes(text)
    probs = []
    if stray:
        probs.append(f"{stray} line(s) before the first PROCESS_ATTACH header - not a log this gate "
                     "cleared and the ICD wrote")
    if not procs:
        probs.append("no process loaded the ICD in it (no PROCESS_ATTACH header)")
    return procs, probs


def builders(p):
    return sorted({w for w, _ in p["builders"]})


def total_fans(p):
    """(listed triangles, in fans, fans, in strips) over the process's totals lines"""
    tris = fanned = fans = stripped = 0
    for t in p["totals"]:
        stripped += t[0]; tris += t[1]; fanned += t[3]; fans += t[4]
    return tris, fanned, fans, stripped


def describe(p):
    s = (f"{Path(p['exe'].replace(chr(92), '/')).name} pid {p['pid']}"
         + (f" ({p['loads']} loads)" if p["loads"] > 1 else "")
         + f": {'/'.join(builders(p)) or 'NO strips: line'}, "
         + (f"exited ({p['detach']})" if p["detach"] else "TERMINATED (no PROCESS_DETACH)"))
    for t in p["totals"]:
        stripped, tris, strips, fanned, fans, lists, ties, areas, culls = t
        if not tris:
            s += "; strip totals: no listed triangle"
            continue
        saved = 2 * fanned - 2 * fans + 2 * stripped - 2 * strips
        s += (f"\n      totals (the whole process): {tris} listed triangles; {fanned} "
              f"({100.0 * fanned / tris:.1f} %) in {fans} fan(s) ({fanned / fans if fans else 0:.2f} a "
              f"fan), {stripped} in {strips} strip(s), {lists} list call(s); fans cut at a tie {ties}, "
              f"at an area {areas}, at a culled triangle {'-' if culls is None else culls}; vertices not "
              f"sent {saved} of {3 * tris} ({100.0 * saved / (3 * tris):.1f} %; Glide culls part of a "
              f"list before the FIFO, so the list path sends fewer than that)")
    if p["last"] is not None:
        swap, fanned, tris, fans, stripped, strips = p["last"]
        s += (f"\n      last frame (swap {swap}): {tris} listed triangles, {fanned} in {fans} fan(s), "
              f"{stripped} in {strips} strip(s)")
    return s


def check_proc(p, arm, exe_word):
    """(problems, notes) for process p having run arm x / o / s, or d3 (DOOM 3, any value)"""
    probs, notes = [], []
    if exe_word not in p["exe"].lower():
        probs.append(f"the process is {p['exe']!r}, not the title's (*{exe_word}*)")
    want, words = BUILDER_OF[arm], builders(p)
    if not words:
        probs.append("no strips: line - this process made no context with the candidate")
    elif words != [want]:
        probs.append(f"ran {'/'.join(words)}, not {want}")
    reasons = [r for _, r in p["builders"]]
    if arm == "d3" and not all(D3 in r for r in reasons):
        probs.append(f"a strips: line without DOOM 3's reason ('{D3}')")
    if arm != "d3" and any(D3 in r for r in reasons):
        probs.append("strips turned off for DOOM 3's reason in a process that is not DOOM 3")
    if p["detach"] is None:
        if arm in ("x", "s"):
            probs.append("TERMINATED (no PROCESS_DETACH): its exit lines were lost")
        else:
            notes.append("terminated (no PROCESS_DETACH); nothing at its exit is needed")
    elif arm in ("x", "s"):
        if not p["totals"]:
            probs.append("exited without its strip totals: line")
        if p["last"] is None:
            probs.append("exited without its strip last frame: line")
    elif p["totals"] or p["last"] is not None:
        probs.append("strip totals or last frame printed with strips off")
    return probs, notes


def report(title, procs, probs, notes=()):
    print(f"== {title}")
    for p in procs:
        print("   " + describe(p))
    for n in notes:
        print(f"   note: {n}")
    for pr in probs:
        print(f"   !!! {pr}")
    return 1 if probs else 0


def round_log(root, name, exe_word):
    """the round's last cell (x): exact, exited, totals with fans"""
    procs, probs = read_log(root / name)
    notes = []
    if procs:
        if len(procs) > 1:
            notes.append(f"{len(procs)} processes in the log; the last is the round's last cell")
        p = procs[-1]
        pp, nn = check_proc(p, "x", exe_word)
        probs += pp
        notes += nn
        if not pp:
            tris, fanned, _, _ = total_fans(p)
            if not fanned:
                probs.append(f"NO FANS: the exact rule sent none of {tris} listed triangles in fans - "
                             "the round timed the list path against itself")
    return report(f"{name}: the round's last cell (x)", procs, probs, notes)


def d3_log(root):
    procs, probs = read_log(root / "icdlog_d3.log")
    notes = []
    if procs:
        if len(procs) > 1:
            notes.append(f"{len(procs)} processes in the log; the last is the round's last cell")
        pp, nn = check_proc(procs[-1], "d3", "doom3")
        probs += pp
        notes += nn
    return report("icdlog_d3.log: the round's last cell (s: RETROGL_STRIPS=2 - DOOM 3 must still get "
                  "the list path)", procs, probs, notes)


def cell_arms(path):
    """[(cell name, arm)] from a cells file: the arm its RETROGL_STRIPS runs (a warm-up runs x), or
    ? when that is no arm or not the one its name says"""
    out = []
    for cell in json.loads(path.read_text()):
        name, arm = cell[0], arm_of(cell[4] if len(cell) > 4 else [])
        m = CELL.match(name)
        if m and m["arm"] != arm:
            arm = "?"
        out.append((name, arm))
    return out


def force_killed(path):
    """True / False: the cell's log says the game was FORCE-killed; None: no cell log"""
    if not path.is_file():
        return None
    return "FORCE-killed" in path.read_text(encoding="latin-1", errors="replace")


def tse_log(root):
    procs, probs = read_log(root / "icdlog_tse.log")
    notes = []
    cf = root / "cells_xs_tse.json"
    try:
        cells = cell_arms(cf)
    except (OSError, ValueError, IndexError, TypeError) as e:
        return report("icdlog_tse.log", procs, probs + [f"{cf.name} unreadable ({e})"])
    used = [p for p in procs if p["builders"]]
    if len(used) != len(procs):
        notes.append(f"{len(procs) - len(used)} process(es) loaded the ICD and made no context - left out")
    if procs and len(used) != len(cells):
        probs.append(f"{len(used)} process(es) made a context for {len(cells)} cell(s): which run is "
                     "which cannot be told")
    elif procs:
        measured = 0
        for (cell, arm), p in zip(cells, used):
            if arm == "?":
                probs.append(f"{cell}: its RETROGL_STRIPS is no arm, or not the arm its name says")
                continue
            pp, nn = check_proc(p, arm, "serioussam")
            for n in nn:
                notes.append(f"{cell}: {n}")
            if p["detach"] is None and arm in ("x", "s"):
                pp = [x for x in pp if not x.startswith("TERMINATED")]
                fk = force_killed(root / "round_xs_tse" / f"{cell}.log")
                if fk is None:
                    pp.append("TERMINATED, and there is no cell log to say why")
                elif fk:
                    notes.append(f"{cell}: FORCE-killed after WM_CLOSE (its cell log) - its exit lines "
                                 "were lost")
                else:
                    pp.append("TERMINATED, and its cell log shows no FORCE-kill: did it crash?")
            probs += [f"{cell}: {x}" for x in pp]
            if arm == "x" and p["detach"] and total_fans(p)[1]:
                measured += 1
        exact_exited = [p for (c, a), p in zip(cells, used) if a == "x" and p["detach"]]
        if not exact_exited:
            probs.append("UNMEASURED: every exact process was terminated before its exit lines - "
                         "re-run the TSE round")
        elif not measured:
            probs.append("NO FANS: no exact process sent a triangle in a fan")
        else:
            notes.append(f"{measured} exact process(es) counted fans")
    return report("icdlog_tse.log: one process per cell, in cell order", procs, probs, notes)


# ---- the frozen frames -------------------------------------------------------------------------

def shot(root, label):
    """{'ok', 'problems', 'notes', 'proc'} for one shot: its run.json and its ICD log"""
    m = LABEL.match(label)
    arm, title = m["arm"], m["title"]
    probs, notes, proc = [], [], None
    rj = root / "shots" / label / "run.json"
    close = None
    try:
        rec = json.loads(rj.read_text())
        env = rec.get("env") or {}
        val = env.get("RETROGL_STRIPS")
        if (val not in (None, "")) if arm == "x" else (val != STRIPS_ENV[arm]):
            probs.append(f"run.json's RETROGL_STRIPS is {val!r}, not the {arm} arm's")
        if rec.get("depth") != int(m["depth"]):
            probs.append(f"run.json's depth is {rec.get('depth')}, not {m['depth']}")
        close = rec.get("close")
        notes.append("closed by itself" if close is True else
                     "FORCED close (run.json close=false)" if close is False else "close unknown")
    except (OSError, ValueError) as e:
        probs.append(f"{rj.relative_to(root)} unreadable ({e.__class__.__name__})")
    procs, lp = read_log(root / f"icdlog_shot_{label}.log")
    probs += lp
    if procs:
        if len(procs) > 1:
            notes.append(f"{len(procs)} processes in its log; the last is the shot's")
        proc = procs[-1]
        pp, nn = check_proc(proc, arm, EXE[title])
        if proc["detach"] is None and arm in ("x", "s"):
            why = (" - the close was forced" if close is False else
                   " - yet run.json says the game closed by itself: a crash?" if close is True else "")
            if arm == "x":      # the claim needs the fans behind the captured frame
                pp = [("NO VERDICT: " + x + why) if x.startswith("TERMINATED") else x for x in pp]
            else:               # a control rests on its pixels: a change shows the strips were drawn
                nn = nn + [f"terminated (no PROCESS_DETACH){why}: its last frame was not counted"]
                pp = [x for x in pp if not x.startswith("TERMINATED")]
        probs += pp
        notes += nn
        if not pp and arm == "x" and not proc["last"][1]:
            probs.append(f"NO VERDICT: the captured frame sent no fan ({proc['last'][2]} listed "
                         "triangles, none in fans)")
        if not pp and arm == "s" and proc["last"] is not None and not proc["last"][4]:
            probs.append("its frame sent no strip: as a control it cannot show a change")
    return {"ok": not probs, "problems": probs, "notes": notes, "proc": proc}


def framecmp(root):
    """({(a, b): (pixels, rows compared, height)}, problems)"""
    p = root / "framecmp.txt"
    if not p.is_file():
        return {}, ["framecmp.txt is not there (the pictures did not run)"]
    res, probs = {}, []
    for line in p.read_text().splitlines():
        line = line.strip()
        m = PAIR.match(line)
        if m:
            res[(m[1], m[2])] = (int(m[3]), int(m[5]), int(m[7]), line)
        elif " vs " in line:
            probs.append(f"not compared: {line}")
    return res, probs


def first(s):
    """a shot's first problem, without its own NO VERDICT: prefix"""
    p = s["problems"][0]
    return p[len("NO VERDICT: "):] if p.startswith("NO VERDICT: ") else p


def pictures(root):
    bad = 0
    shots = {}
    for label in SHOTS:
        s = shots[label] = shot(root, label)
        bad |= report(f"shot {label}: icdlog_shot_{label}.log, shots/{label}/run.json",
                      [s["proc"]] if s["proc"] else [], s["problems"], s["notes"])
    res, probs = framecmp(root)
    print("== framecmp.txt")
    for pr in probs:
        print(f"   !!! {pr}")
        bad = 1

    def compared(a, b):
        """(result or None, why not)"""
        r = res.get((a, b))
        if r is None:
            return None, f"{a} vs {b} is not in framecmp.txt"
        n, rows, height, _ = r
        if 2 * rows < height:
            return None, f"only {rows} of {height} rows compared"
        return r, ""

    control = {}
    for key, (o, s) in CONTROLS.items():
        r, why = compared(o, s)
        if r is None:
            verdict, ok = f"NO CONTROL: {why}", False
        elif not shots[o]["ok"] or not shots[s]["ok"]:
            verdict, ok = f"NO CONTROL: {r[0]} px, but a shot of the pair is not valid (above)", False
        elif r[0] == 0:
            verdict, ok = ("NO CONTROL: 0 px - the s frame's strips changed no pixel, so this frame "
                           "cannot show a change of vertex order"), False
        else:
            verdict, ok = f"the control sees a change: {r[0]} px", True
        control[key] = ok
        print(f"   {o} vs {s} (positive control): {res[(o, s)][3] if (o, s) in res else '-'}")
        print(f"      {'' if ok else '!!! '}{verdict}")
        bad |= not ok
    for a, b in REPEATS:
        r, why = compared(a, b)
        if r is None:
            verdict = f"!!! {why}"
        elif r[0]:
            verdict = f"!!! {r[0]} pixel(s) differ: the frozen frame does not repeat"
        elif not shots[a]["ok"] or not shots[b]["ok"]:
            verdict = "!!! a shot of the pair is not valid (above)"
        else:
            verdict = "the frame repeats: 0 pixels differ"
        print(f"   {a} vs {b} (the repeat): {r[3] if r else '-'}")
        print(f"      {verdict}")
        bad |= verdict.startswith("!!!")
    for x, o in CLAIMS:
        t, d = LABEL.match(x)["title"], LABEL.match(x)["depth"]
        r, why = compared(x, o)
        print(f"   {x} vs {o} (THE CLAIM): {r[3] if r else '-'}")
        if r is not None and r[0] > 0:
            verdict = f"!!! FAIL: {r[0]} pixel(s) differ - the exact rule changed the picture"
        elif r is None:
            verdict = f"!!! NO VERDICT: {why}"
        elif not shots[x]["ok"]:
            verdict = f"!!! NO VERDICT: the x shot is not valid ({first(shots[x])})"
        elif not shots[o]["ok"]:
            verdict = f"!!! NO VERDICT: the o shot is not valid ({first(shots[o])})"
        elif not control.get((t, d)):
            verdict = "!!! NO VERDICT: its title and depth's positive control saw no change"
        else:
            last = shots[x]["proc"]["last"]
            verdict = (f"PASS: 0 pixels differ, with {last[1]} of the frame's {last[2]} listed "
                       f"triangles sent in {last[3]} fan(s)")
        print(f"      {verdict}")
        bad |= not verdict.startswith("PASS")
    return bad


def main(root):
    bad = fps_table(root)
    for name, exe in ROUND_LOGS.items():
        bad |= round_log(root, name, exe)
    bad |= d3_log(root)
    bad |= tse_log(root)
    bad |= pictures(root)
    print("== verdict: " + ("!!! a required result is missing, unmeasured or wrong" if bad else
                            "every required result is there and as it must be"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent))
