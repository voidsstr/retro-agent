#!/usr/bin/env python3
r"""sfstep.py - the 094m shadow-FIFO gate's own chores and verdicts (clean-room lane, OUR h5 Glide on .124,
fork voidsstr/retro3dfx-glide branch retro3dfx-094m-shadow e3c0992; 2026-12-23).

Every cell sets FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log (mkcells.py). The DLL appends a line
there when the switch asks for the shadow - `at=open` when the context arms or refuses, `at=close` at
grSstWinClose (DLL detach closes an open context too) - and writes NOTHING when the switch is 0. So:

  sfstep.py files <cells.json|shots.json>...         every log path the cells name: under C:\RETRO_AGENT\cr,
                                                     sf_<cell>.log, one per cell; exit 1 otherwise
  sfstep.py clear [--host H] <files>...              before the rounds: each such log on the box deleted and
                                                     LISTED gone (an earlier run's line must not pass for this
                                                     run's); exit 1 when one stays, 2 when the folder cannot
                                                     be listed
  sfstep.py fetch <dir> [--host H] <files>...        after a round: each listed log DOWNLOADed into <dir>, and
                                                     deleted on the box once the copy is whole (listed gone);
                                                     <dir>/absent.txt names the cells that left none. A folder
                                                     that cannot be listed is exit 2 - never "absent"
  sfstep.py judge <logdir> <root> [--aa] <files>...  the verdict per cell (below); exit 1 on any FAIL
  sfstep.py sum <logdir> <root> <files>...           the table: per title and arm the runs' fps, the means
                                                     against m0, the frame counts, and the simulator's bound
                                                     for mode 2 beside them (shadowsim results); report only
  sfstep.py selftest                                 every chore against a simulated box, every verdict on
                                                     synthetic logs and rows; no network
  sfstep.py --plan                                   what each chore asks the box; no connection

THE VERDICT PER CELL (judge). From the cell's fetched log, and its own results.csv row and log
(<root>/<round>/<cell>/results.csv, <root>/<round>/<cell>.log, as v56k_aa_round writes them):
  * m0: NO log. A line in an off cell means the DLL armed on something the cell did not give;
  * m2/m3 (cfg 5): at least one `at=open` line, each `mode=<the arm> armed=1 refused=- badknob=0 alias=1`,
    and at least one `at=close` line - a cell whose game was ended without closing Glide (a forced end)
    has none - with bytes carried (bytes_sites + bytes_forced > 0) and, in mode 3, packet-end drains.
    A close line whose `disarm` is not `close` (the shadow went off mid-run: packet-over-window,
    transport) or with `discards` > 0 (a lost context) is said (NOTE), not failed;
  * --aa (the cfg 7 round): every line `armed=0 refused=aa` - the shadow must refuse multi-chip AA;
  * every cell: the row's status ok and an avg_fps; the Glide the game loaded (glide3x_md5) is this
    gate's 1cc1e525; the row's engine text carries the cell's FX_GLIDE_SHADOWFIFO value (the bench
    records the environment it gave); no WEDGE / FORCE / hung / Traceback / wrong- line in the cell's
    log, and no `!!!` line naming Glide;
  * per title: every cell's `frames` the same (a timedemo always draws the same frames - one fewer is a
    lost frame).
Talks to the box only in clear and fetch, through v56k_bench.Box (DIRLIST, DELETE, DOWNLOAD - never
EXEC type).
"""
import argparse
import asyncio
import csv
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
HOST = "192.168.1.124"
CR = "C:\\RETRO_AGENT\\cr"
GLIDE = "1cc1e525"
ARM_VALUE = {"m0": "0", "m2": "2", "m3": "3"}
NAME = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>m[023])_(?P<n>\d+)|warm\d*)$")
LOGNAME = re.compile(r"^sf_[A-Za-z0-9_]+\.log$")
# what a cell log must not hold - case-sensitive and exact: TSE's log says "Glide settings in force" every run.
# FORCE-killed = v56k_bench.graceful_kill forced the game (a forced end writes no `at=close` line, and skips the
# Glide's unmap); WEDGE = THE BOARD IS WEDGED; hung-unkillable, Traceback and wrong- (a wrong-* status) as the
# earlier gates grep them. Of these only FORCE-killed appeared in the 094i, 094k and icd0105_rtcs rounds.
BAD_LOG = re.compile(r"FORCE-killed|WEDGE|hung-unkillable|Traceback|wrong-")
GLIDE_ERR = re.compile(r"GLIDE (?:FATAL|non-fatal) ERROR|GLIDE FATAL:")
RETROGL_LOG = "C:\\retrogl.log"
MAPLOG = CR + "\\maplog.txt"
SIM = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim/results"
SIM_OF = {"rt16": "rt", "q3_16": "q3", "tse": "tse", "ut": "ut", "d3": "d3"}
# titles whose timed run draws a FIXED number of frames (a recorded demo): one frame fewer is a lost frame.
# Unreal Gold and Deus Ex time a flyby, so their count follows the speed (17117-19185 across the 094i
# gate's dx cells); TSE records no count. Those are reported, never judged.
FIXED_FRAMES = {"cs", "q2", "q3_16", "q3_32", "rt16", "d3", "ut", "aa_q3"}


# --------------------------------------------------------------------------- the cells
def load(files):
    """[(name, round file stem, arm, env dict)] for every cell of the cells or shots files"""
    out = []
    for f in files:
        f = Path(f)
        for c in json.loads(f.read_text()):
            if f.name == "shots.json":
                name, extra = c[0], c[4]
                arm = c[3]
            else:
                name, extra = c[0], c[4]
                m = NAME.match(name)
                arm = (m.group("arm") if m and m.group("arm") else
                       "m2" if name.startswith("aa_") else "m0")
            env = {}
            for i, x in enumerate(extra):
                if x == "--env" and i + 1 < len(extra):
                    k, _, v = extra[i + 1].partition("=")
                    env[k] = v
            out.append((name, f.stem, arm, env))
    return out


def log_path(env):
    return env.get("FX_GLIDE_SHADOWFIFO_LOG", "")


def do_files(files):
    bad, seen = [], set()
    cells = load(files)
    for name, rnd, arm, env in cells:
        p = log_path(env)
        folder, _, base = p.rpartition("\\")
        if folder.lower() != CR.lower() or base.lower() != f"sf_{name}.log".lower() or not LOGNAME.match(base):
            bad.append(f"{rnd}/{name}: log {p!r} is not {CR}\\sf_{name}.log")
        if base.lower() in seen:
            bad.append(f"{rnd}/{name}: log {base} named twice")
        seen.add(base.lower())
        if env.get("FX_GLIDE_SHADOWFIFO") != ARM_VALUE[arm]:
            bad.append(f"{rnd}/{name}: FX_GLIDE_SHADOWFIFO={env.get('FX_GLIDE_SHADOWFIFO')!r}, arm {arm}")
    for b in bad:
        print("!!! " + b)
    print(f"{len(cells)} cell(s), {len(seen)} log name(s) under {CR}: " + ("ok" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


# --------------------------------------------------------------------------- the box
async def listing(b, folder):
    """{lower-case name: entry} or None when the agent will not list the folder"""
    st, out = await b.cmd(f"DIRLIST {folder}")
    if st != 0:
        return None
    try:
        return {str(e.get("name") or "").lower(): e for e in json.loads(out or "[]")}
    except (ValueError, AttributeError):
        return None


async def do_clear(b, files):
    names = [f"sf_{n}.log" for n, _, _, _ in load(files)]
    have = await listing(b, CR)
    if have is None:                       # the folder may not be there yet: the DLL makes no folder
        st, out = await b.cmd(f"MKDIR {CR}")
        print(f"clear: {CR} could not be listed - MKDIR: {str(out).strip()[:120]}")
        have = await listing(b, CR)
    if have is None:
        print(f"!!! {CR} could not be listed (nor made) - nothing deleted, NOT cleared")
        return 2
    old = [n for n in names if n.lower() in have]
    for n in old:
        st, out = await b.cmd(f"DELETE {CR}\\{n}")
        if st != 0:
            print(f"    DELETE {CR}\\{n}: {str(out).strip()[:160]}")
    after = await listing(b, CR)
    if after is None:
        print(f"!!! {CR} could not be listed after the deletes - NOT known to be cleared")
        return 2
    left = [n for n in names if n.lower() in after]
    for n in left:
        print(f"!!! {CR}\\{n} is STILL THERE after DELETE")
    print(f"clear: {len(names)} name(s); {len(old)} old cop{'y' if len(old) == 1 else 'ies'} found, "
          f"{len(old) - len([n for n in left if n in old])} deleted and listed gone; "
          + ("none left" if not left else f"{len(left)} LEFT"))
    return 1 if left else 0


async def do_fetch(b, outdir, files):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cells = load(files)
    have = await listing(b, CR)
    if have is None:
        print(f"!!! {CR} could not be listed - nothing fetched (that is NOT 'no log')")
        return 2
    bad, got, absent = 0, [], []
    for name, _, _, _ in cells:
        n = f"sf_{name}.log"
        e = have.get(n.lower())
        if e is None:
            absent.append(name)
            continue
        data = await b.download(f"{CR}\\{n}")
        size = e.get("size")
        if data is None or (isinstance(size, int) and len(data) != size):
            print(f"!!! {CR}\\{n}: listed ({size} bytes) but the DOWNLOAD came back "
                  f"{'empty' if data is None else f'{len(data)} bytes'} - left on the box")
            bad += 1
            continue
        (outdir / n).write_bytes(data)
        got.append(n)
        st, out = await b.cmd(f"DELETE {CR}\\{n}")
        if st != 0:
            print(f"    DELETE {CR}\\{n}: {str(out).strip()[:160]}")
    after = await listing(b, CR)
    left = [n for n in got if after is None or n.lower() in after]
    for n in left:
        print(f"!!! {CR}\\{n} saved here but STILL THERE on the box (or the folder could not be listed again)")
    # absent.txt: the cells whose log the box did not have at their LAST fetch - a cell fetched now leaves it
    prev = (outdir / "absent.txt").read_text().split() if (outdir / "absent.txt").is_file() else []
    now = {n[len("sf_"):-len(".log")] for n in got}
    (outdir / "absent.txt").write_text("".join(f"{x}\n" for x in sorted((set(prev) - now) | set(absent))))
    print(f"fetch: {len(got)} log(s) saved in {outdir}, {len(absent)} cell(s) left none"
          + (f", {bad} could not be read" if bad else "") + (f", {len(left)} not removed" if left else ""))
    return 1 if bad or left else 0


async def do_glidelog(b, outdir, tag):
    """C:\\retrogl.log (the ICD's: its Glide error callback logs every Glide error there) and our Glide's
    C:\\RETRO_AGENT\\cr\\maplog.txt (RETRO_GLIDE_MAPLOG, the allours lanes: the default callback's fatal
    error) into <outdir>/<name>_<tag>, and the Glide error lines in what each gained since this chore last read
    it (<outdir>/<name>.last: the new part is what follows that copy when the file still begins with it, else
    the whole file - the Quake, RtCW and DOOM 3 lanes delete retrogl.log at every run, so after a round it holds
    that round's last cell only; the CS and TSE lanes append). Nothing is deleted on the box. Exit 1 on a Glide
    error line, 2 when a log could not be read, else 0."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    bad, found = 0, []
    for folder, name, local in (("C:\\", "retrogl.log", f"retrogl_{tag}.log"), (CR, "maplog.txt", f"maplog_{tag}.txt")):
        have = await listing(b, folder)
        if have is None:
            print(f"!!! {folder} could not be listed - {name} not read")
            bad = 2
            continue
        e = have.get(name)
        if e is None:
            print(f"glidelog {tag}: {folder.rstrip(chr(92))}\\{name} absent")
            continue
        data = await b.download(f"{folder.rstrip(chr(92))}\\{name}")
        if data is None or (isinstance(e.get("size"), int) and len(data) != e["size"]):
            print(f"!!! {name}: listed ({e.get('size')} bytes) but the DOWNLOAD came back "
                  f"{'empty' if data is None else f'{len(data)} bytes'}")
            bad = 2
            continue
        (outdir / local).write_bytes(data)
        last = outdir / f"{name}.last"
        prev = last.read_bytes() if last.is_file() else b""
        text = data[len(prev):] if prev and data.startswith(prev) else data
        last.write_bytes(data)
        for ln in text.decode("latin-1").splitlines():
            if GLIDE_ERR.search(ln):
                found.append(f"{name}: {ln.strip()[:160]}")
    for f in found:
        print(f"!!! GLIDE ERROR {tag}: {f}")
    print(f"glidelog {tag}: {len(found)} Glide error line(s)" + (" - a log could not be read" if bad else ""))
    return 1 if found else bad


# --------------------------------------------------------------------------- the verdicts
KV = re.compile(r"(\w+)=(\S+)")


def parse_lines(text):
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        if not ln.startswith("h5shadow v"):
            out.append({"_bad": ln[:120]})
            continue
        d = dict(KV.findall(ln))
        d["_v"] = ln.split()[1][1:]
        out.append(d)
    return out


def last_row(path):
    try:
        rows = list(csv.DictReader(path.open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def cell_dir(root, rnd, name):
    """<root>/round_<rnd>/ for a cells file cells_<rnd>.json; <root>/shots/ for the shots (v56k_shots --outdir
    <root>/shots/<cell>, its output in <root>/shots/<cell>.log)"""
    return Path(root) / ("shots" if rnd == "shots" else f"round_{rnd[len('cells_'):]}")


def judge_log(arm, lines, aa):
    """(fails, notes) for one cell's shadow-log lines"""
    fails, notes = [], []
    if arm == "m0":
        if lines is not None:
            fails.append(f"an OFF cell left a shadow log ({len(lines)} line(s))")
        return fails, notes
    if lines is None:
        return [f"no shadow log - the {arm} arm is NOT proven to have run"], notes
    if any("_bad" in d for d in lines):
        fails.append("a line that is not the DLL's: " + next(d["_bad"] for d in lines if "_bad" in d))
    lines = [d for d in lines if "_bad" not in d]
    opens = [d for d in lines if d.get("at") == "open"]
    closes = [d for d in lines if d.get("at") in ("close", "reopen")]
    if not opens:
        fails.append("no at=open line")
    for d in lines:
        if d.get("_v") != "1":
            fails.append(f"log version {d.get('_v')}")
        if d.get("mode") != ARM_VALUE[arm]:
            fails.append(f"mode={d.get('mode')} in a {arm} cell")
        if d.get("badknob") != "0":
            fails.append(f"badknob={d.get('badknob')}")
        if aa:
            if d.get("armed") != "0" or d.get("refused") not in ("aa", "aaf"):
                fails.append(f"under AA the shadow did not refuse (armed={d.get('armed')} refused={d.get('refused')})")
        else:
            if d.get("armed") != "1" or d.get("refused") != "-":
                fails.append(f"not armed (armed={d.get('armed')} refused={d.get('refused')})")
            if d.get("alias") != "1":
                fails.append(f"alias={d.get('alias')} (the aliased mirror is the default)")
    if aa:
        return list(dict.fromkeys(fails)), notes
    if not closes:
        fails.append("no at=close line - the game ended without closing Glide (a forced end?)")
    for d in closes:
        carried = int(d.get("bytes_sites", "0")) + int(d.get("bytes_forced", "0"))
        if carried <= 0:
            fails.append("a close line with no bytes carried")
        if arm == "m3" and not d.get("d_packet", "0/0").split("/")[0].strip("0"):
            fails.append("mode 3 with no packet-end drain")
        if d.get("disarm") != "close":
            notes.append(f"the shadow went off before the close: disarm={d.get('disarm')}")
        if d.get("discards", "0") != "0":
            notes.append(f"discards={d.get('discards')} (a lost context)")
        if arm == "m2" and d.get("d_packet", "0/0").split("/")[0].strip("0"):
            fails.append("mode 2 drained at packet ends (d_packet) - that is mode 3's path")
    return list(dict.fromkeys(fails)), list(dict.fromkeys(notes))


def judge_row(arm, env, row, log_text, shot):
    fails = []
    for ln in (log_text or "").splitlines():
        if BAD_LOG.search(ln) or (ln.lstrip().startswith("!!!") and "glide" in ln.lower()):
            fails.append("log: " + ln.strip()[:140])
            break
    if shot:
        return fails
    if row is None:
        return ["no results.csv row (the cell never ran)"]
    if (row.get("status") or "").strip() != "ok":
        fails.append(f"row status {row.get('status')!r}")
    try:
        float(row.get("avg_fps") or "")
    except ValueError:
        fails.append("no avg_fps")
    # the column, or the engine text where the lane writes it (TSE's column reads "-": "OUR h5 glide3x md5 <md5>
    # game-local in Bin"; DOOM 3's text says "glide3x (game-local) md5 <md5>")
    md5 = (row.get("glide3x_md5") or "").strip().lower()
    md5 = md5 if re.fullmatch(r"[0-9a-f]{8,32}", md5) else ""
    m = re.search(r"glide3x(?: \([^)]*\))? md5 ([0-9a-f]{8,32})", row.get("engine") or "")
    seen = md5 or (m.group(1) if m else "")
    if not seen.startswith(GLIDE):
        fails.append(f"glide3x {seen[:8] or 'not recorded'} (want {GLIDE})")
    want = f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}"
    if want not in (row.get("engine") or ""):
        fails.append(f"the row's environment does not carry {want}")
    if "FORCE-killed" in (row.get("notes") or ""):
        fails.append("the row says the game was FORCE-killed")
    return list(dict.fromkeys(fails))


def facts(logdir, root, files):
    """[(cell, rnd, arm, lines or None or 'unknown', row, log text)]"""
    logdir = Path(logdir)
    absent = set((logdir / "absent.txt").read_text().split()) if (logdir / "absent.txt").is_file() else set()
    out = []
    for name, rnd, arm, env in load(files):
        f = logdir / f"sf_{name}.log"
        if f.is_file():
            lines = parse_lines(f.read_text(errors="replace"))
        elif name in absent:
            lines = None
        else:
            lines = "unknown"
        d = cell_dir(root, rnd, name)
        row = last_row(d / name / "results.csv")
        lt = (d / f"{name}.log").read_text(errors="replace") if (d / f"{name}.log").is_file() else ""
        out.append((name, rnd, arm, env, lines, row, lt))
    return out


def do_judge(logdir, root, files, aa=False):
    fails_total, rows = 0, []
    frames = {}
    for name, rnd, arm, env, lines, row, lt in facts(logdir, root, files):
        shot = rnd == "shots"
        if lines == "unknown":
            lf, ln = [f"its log was never fetched (not saved, and not listed absent)"], []
        else:
            lf, ln = judge_log(arm, lines, aa)
        rf = judge_row(arm, env, row, lt, shot)
        if shot:   # a capture: its log says the arm was set, and it left a frame
            want = f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}"
            if not lt:
                rf.append("no log of the capture (it never ran)")
            elif want not in lt:
                rf.append(f"the capture's log does not carry {want} (v56k_shots' --env line)")
            if not any((cell_dir(root, rnd, name) / name).rglob("*.png")):
                rf.append("no PNG captured")
        f = lf + rf
        fails_total += len(f)
        if row is not None and not shot:
            m = NAME.match(name)
            t = m.group("t") if m else name
            frames.setdefault(t, {})[name] = (row.get("frames") or "").strip()
        rows.append(f"  {'FAIL' if f else 'ok  '} {rnd:11s} {name:16s} {arm}  " + ("; ".join(f + ln) if f or ln else "")
                    + (("  NOTE: " + "; ".join(ln)) if ln and not f else ""))
    print("\n".join(rows))
    knobs = sorted({(d.get("alias"), d.get("cap"), d.get("slice"), d.get("views"), d.get("fence"))
                    for _, _, _, _, lines, _, _ in facts(logdir, root, files) if isinstance(lines, list)
                    for d in lines if "_bad" not in d and d.get("armed") == "1"})
    if knobs:
        print("  knobs the armed contexts ran with (alias cap slice views fence): "
              + "; ".join(" ".join(str(x) for x in k) for k in knobs))
    # the LFB lock drains, said (not judged): the engine captures read the frame through grLfbLock, the only
    # lock window this gate has (README.md, "No glidelab lock cell")
    for name, rnd, arm, env, lines, row, lt in facts(logdir, root, files):
        if isinstance(lines, list):
            closes = [d for d in lines if "_bad" not in d and d.get("at") in ("close", "reopen")]
            locks = {k: sum(int(d.get(k, "0/0").split("/")[0]) for d in closes) for k in ("d_lock", "d_unlock", "d_lockwt")}
            if any(locks.values()) or rnd == "shots":
                print(f"  lock drains {name}: " + ", ".join(f"{k}={v}" for k, v in locks.items()))
    for t, fr in frames.items():
        vals = {v for v in fr.values() if v}
        if t not in FIXED_FRAMES:
            print(f"  --   frames of {t}: {', '.join(sorted(vals)) or 'none recorded'} - not judged (a timed flyby, or no count)")
            continue
        if not vals:
            fails_total += 1
            print(f"  FAIL frames of {t}: no cell recorded a frame count")
            continue
        if len(vals) > 1:
            fails_total += 1
            print(f"  FAIL frames of {t}: " + ", ".join(f"{k}={v}" for k, v in fr.items()) + " - a lost frame?")
        else:
            print(f"  ok   frames of {t}: {', '.join(vals) or 'none recorded'} in all {len(fr)} cell(s)")
    print("JUDGE: " + ("every cell proves its arm, ran, loaded 1cc1e525 and lost no frame" if not fails_total
                       else f"{fails_total} FAIL(s)"))
    return 1 if fails_total else 0


def sim_bound(title):
    """(text, percent or None): the simulator's mode-2 cost for a title - its aliased mirror's copy and
    misses per frame (the second P2 row of shadowsim's results), against today's frame"""
    f = SIM_OF.get(title)
    if not f or not (SIM / f"{f}.txt").is_file():
        return "no trace", None
    text = (SIM / f"{f}.txt").read_text()
    today = re.search(r"^TODAY .*?frame ([0-9.]+) ms", text, re.M)
    p2 = [ln for ln in text.splitlines() if ln.strip().startswith("P2 ")]
    if not today or len(p2) < 2:
        return "unreadable", None
    copy = float(re.search(r"copy ([0-9.]+)", p2[1]).group(1))
    miss = float(re.search(r"misses ([0-9.]+)", p2[1]).group(1))
    t = float(today.group(1))
    pct = -100.0 * (copy + miss) / (t + copy + miss)
    return f"{pct:+.1f}% (copy {copy:.3f} + misses {miss:.3f} ms on {t:.3f})", pct


def do_sum(logdir, root, files):
    per = {}
    for name, rnd, arm, env, lines, row, lt in facts(logdir, root, files):
        m = NAME.match(name)
        if rnd == "shots" or not m or not m.group("arm") or row is None:
            continue
        try:
            fps = float(row.get("avg_fps") or "")
        except ValueError:
            continue
        per.setdefault(m.group("t"), {}).setdefault(arm, []).append(fps)
    print(f"{'title':7} {'m0 fps':24} {'m2 fps':24} {'m3 fps':24} {'m2/m0':>7} {'m3/m0':>7} {'m0 spread':>9}  "
          "simulator, mode 2 (cost bound) [I]")
    for t, p in per.items():
        if "m0" not in p:
            print(f"{t:7} no off runs")
            continue
        m0 = statistics.mean(p["m0"])
        spread = (max(p["m0"]) - min(p["m0"])) / m0 * 100 if len(p["m0"]) > 1 else 0.0
        rel = {a: (statistics.mean(p[a]) - m0) / m0 * 100 for a in ("m2", "m3") if p.get(a)}
        bound, pct = sim_bound(t)
        # the design's P1 reading (shadow-fifo.md 9.2): no slower than off by more than the copy cost - taken
        # here as the bound less the off arm's own spread; said, not judged
        vs = ""
        if pct is not None:
            vs = "  [" + ", ".join(f"{a} {'within' if rel[a] >= pct - spread else 'BEYOND'}" for a in ("m2", "m3")
                                   if a in rel) + "]"
        print(f"{t:7} {' / '.join(f'{x:g}' for x in p['m0']):24} {' / '.join(f'{x:g}' for x in p.get('m2', [])):24} "
              f"{' / '.join(f'{x:g}' for x in p.get('m3', [])):24} "
              f"{(f'{rel[chr(109)+chr(50)]:+.2f}%' if 'm2' in rel else '-'):>7} "
              f"{(f'{rel[chr(109)+chr(51)]:+.2f}%' if 'm3' in rel else '-'):>7} {spread:8.2f}%  {bound}{vs}")
    print("(the bound: mode 2 still sends every byte over the bus and adds the mirror's copy and misses - shadowsim's "
          "aliased P2 row, perf_1222/shadowsim/results; the design's P1 pass reads 'modes 2/3 no slower than off by "
          "more than the copy cost': [within] = the arm's mean is no lower than the bound less the off arm's spread. "
          "Speed is REPORTED here, not judged: the gate's exit does not depend on it.)")
    return 0


# --------------------------------------------------------------------------- selftest
class FakeBox:
    """DIRLIST / MKDIR / DELETE / DOWNLOAD over C:\\RETRO_AGENT\\cr (files) and C:\\ (root). unlistable: no folder
    lists until a MKDIR (when mkdir_fixes); sticky: DELETE refused; liar: DELETE answers OK and leaves it;
    short: DOWNLOAD one byte short."""

    def __init__(self, files=(), sticky=(), liar=(), short=(), unlistable=False, root=(), mkdir_fixes=False):
        self.disk = {n.lower(): (n, d) for n, d in files}
        self.root = {n.lower(): (n, d) for n, d in root}
        self.sticky, self.liar, self.short = set(sticky), set(liar), set(short)
        self.unlistable, self.mkdir_fixes = unlistable, mkdir_fixes
        self.log = []

    def folder(self, path):
        f = path.rstrip("\\").lower()
        return self.disk if f == CR.lower() else self.root if f == "c:" else None

    async def cmd(self, command, timeout=60.0):
        self.log.append(command)
        verb, _, arg = command.partition(" ")
        if verb == "DIRLIST":
            d = self.folder(arg)
            if self.unlistable or d is None:
                return 1, "ERR cannot list"
            return 0, json.dumps([{"name": n, "size": len(x)} for n, x in d.values()])
        if verb == "MKDIR":
            if self.mkdir_fixes:
                self.unlistable = False
            return 0, "OK"
        if verb == "DELETE":
            n = arg.rpartition("\\")[2].lower()
            if n in self.sticky:
                return 1, "ERR access denied"
            if n in self.liar:
                return 0, "OK"
            return (0, "OK") if self.disk.pop(n, None) else (1, "ERR not found")
        return 1, "ERR unknown"

    async def download(self, remote):
        self.log.append("DOWNLOAD " + remote)
        d = self.folder(remote.rpartition("\\")[0])
        n = remote.rpartition("\\")[2].lower()
        e = d.get(n) if d is not None else None
        if e is None:
            return None
        return e[1][:-1] if n in self.short else e[1]


def synth_line(at, mode, armed=1, refused="-", disarm=None, sites=1000, forced=0, packet=False, discards=0):
    d = (f"h5shadow v1 pid=4242 at={at} open=1 mode={mode} armed={armed} refused={refused} "
         f"disarm={disarm or ('close' if at == 'close' else '-')} alias=1 views=17 cap=32768 slice=4096 "
         f"fence=-1 badknob=0 bytes_sites={sites if at == 'close' else 0} bytes_forced={forced if at == 'close' else 0}")
    if at == "close":
        d += " d_swap=100/900" + (" d_packet=500/100" if packet else "")
    return d + f" maxbacklog=4096 maxpacket=64 fences=1 wraps=3 discards={discards} discard_bytes=0 recycles=0\r\n"


def synth_row(name, arm, fps=100.0, frames=1000, md5=GLIDE + "0" * 24, status="ok"):
    return {"stamp": "x", "engine": f"t (over OUR h5 glide3x md5 {md5[:8]}) [env FX_GLIDE_SWAPINTERVAL=0 "
                                    f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]} FX_GLIDE_SHADOWFIFO_LOG=x]",
            "avg_fps": f"{fps}", "frames": f"{frames}", "glide3x_md5": md5, "status": status}


def envlist(arm, name):
    return ["--env", f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}", "--env", f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_{name}.log"]


def selftest():
    ok = [0, 0]

    def expect(what, got, want):
        ok[0 if got == want else 1] += 1
        print(f"  {'ok  ' if got == want else 'FAIL'} {what}" + ("" if got == want else f": got {got!r}, want {want!r}"))

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cells = [["q2_warm", "x:allours", "1024x768", 16, ["--env", "FX_GLIDE_SHADOWFIFO=0", "--env",
                                                          f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_q2_warm.log"]]]
        for arm, n in (("m0", 1), ("m2", 1), ("m3", 1)):
            nm = f"q2_{arm}_{n}"
            cells.append([nm, "x:allours", "1024x768", 16, ["--env", f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}",
                                                            "--env", f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_{nm}.log"]])
        cf = td / "cells_t.json"
        cf.write_text(json.dumps(cells))
        expect("files: the selftest's cells are well formed", do_files([cf]), 0)
        bad = json.loads(cf.read_text())
        bad[2][4][1] = "FX_GLIDE_SHADOWFIFO=3"
        bf = td / "cells_bad.json"
        bf.write_text(json.dumps(bad))
        expect("files: an arm's value that is not its name's is refused", do_files([bf]), 1)
        bad = json.loads(cf.read_text())
        bad[1][4][3] = f"FX_GLIDE_SHADOWFIFO_LOG=C:\\elsewhere\\sf_q2_m0_1.log"
        bf.write_text(json.dumps(bad))
        expect("files: a log outside C:\\RETRO_AGENT\\cr is refused", do_files([bf]), 1)
        # every mkcells file passes
        real = sorted(HERE.glob("cells_*.json")) + [HERE / "shots.json"]
        expect("files: every cells file of this gate is well formed", do_files([p for p in real if p.is_file()]), 0)

        run = asyncio.run
        b = FakeBox([("sf_q2_m2_1.log", b"old"), ("other.bin", b"x")])
        expect("clear: an old log deleted, listed gone, others left", (run(do_clear(b, [cf])), sorted(b.disk)),
               (0, ["other.bin"]))
        b = FakeBox([("sf_q2_m2_1.log", b"old")], liar={"sf_q2_m2_1.log"})
        expect("clear: a DELETE that answers OK and leaves the file fails", run(do_clear(b, [cf])), 1)
        expect("clear: an unlistable folder is not 'cleared'", run(do_clear(FakeBox(unlistable=True), [cf])), 2)
        b = FakeBox(unlistable=True, mkdir_fixes=True)
        expect("clear: a missing folder is made, then cleared", (run(do_clear(b, [cf])), f"MKDIR {CR}" in b.log), (0, True))
        gl = td / "gl"
        icd = b"### DllMain PROCESS_ATTACH\r\nold block\r\n"
        ml = b"pid=1 GLIDE FATAL: an earlier gate's\n"
        b = FakeBox([("maplog.txt", ml)], root=[("retrogl.log", icd)])
        expect("glidelog: a first read with an old fatal line reports it", run(do_glidelog(b, gl, "before")), 1)
        b = FakeBox([("maplog.txt", ml + b"UNMAP9x pid=2\n")], root=[("retrogl.log", icd + b"new block\r\n")])
        expect("glidelog: only what was added since is judged", run(do_glidelog(b, gl, "r1")), 0)
        b = FakeBox([("maplog.txt", ml + b"UNMAP9x pid=2\n")],
                    root=[("retrogl.log", b"### DllMain PROCESS_ATTACH\r\nGLIDE non-fatal ERROR: x\r\n")])
        expect("glidelog: a log the lane deleted and wrote again is judged whole", run(do_glidelog(b, gl, "r2")), 1)
        b = FakeBox([("maplog.txt", ml + b"UNMAP9x pid=2\n")], root=[("retrogl.log", icd)], short={"retrogl.log"})
        expect("glidelog: a short DOWNLOAD is exit 2", run(do_glidelog(b, gl, "r3")), 2)
        b = FakeBox(root=[])
        expect("glidelog: both logs absent is 0", run(do_glidelog(b, td / "gl2", "r4")), 0)

        good = {"sf_q2_m2_1.log": (synth_line("open", 2) + synth_line("close", 2)).encode(),
                "sf_q2_m3_1.log": (synth_line("open", 3) + synth_line("close", 3, packet=True)).encode()}
        b = FakeBox(list(good.items()))
        out = td / "logs"
        expect("fetch: two logs saved and removed", (run(do_fetch(b, out, [cf])), sorted(b.disk)), (0, []))
        expect("fetch: absent.txt names the cells that left none",
               sorted((out / "absent.txt").read_text().split()), ["q2_m0_1", "q2_warm"])
        b = FakeBox([("sf_q2_m0_1.log", (synth_line("open", 0)).encode())])
        run(do_fetch(b, out, [cf]))
        expect("fetch: a cell fetched later leaves absent.txt",
               sorted((out / "absent.txt").read_text().split()), ["q2_m2_1", "q2_m3_1", "q2_warm"])
        (out / "sf_q2_m0_1.log").unlink()
        (out / "absent.txt").write_text("q2_m0_1\nq2_warm\n")
        expect("fetch: an unlistable folder is exit 2, never 'absent'",
               run(do_fetch(FakeBox(unlistable=True), td / "l2", [cf])), 2)
        b = FakeBox(list(good.items()), short={"sf_q2_m2_1.log"})
        expect("fetch: a short DOWNLOAD is left on the box and fails",
               (run(do_fetch(b, td / "l3", [cf])), "sf_q2_m2_1.log" in b.disk), (1, True))
        b = FakeBox(list(good.items()), liar={"sf_q2_m3_1.log"})
        expect("fetch: a copy not removed on the box fails", run(do_fetch(b, td / "l4", [cf])), 1)

        # judge on the fetched logs and synthetic rows
        root = td / "root"
        rdir = root / "round_t"
        for _, _, arm, _ in load([cf]):
            pass
        for name, _, arm, _ in load([cf]):
            (rdir / name).mkdir(parents=True)
            with (rdir / name / "results.csv").open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(synth_row(name, arm)))
                w.writeheader()
                w.writerow(synth_row(name, arm))
            (rdir / f"{name}.log").write_text("cell ok\n")
        expect("judge: a good set passes", do_judge(out, root, [cf]), 0)
        (out / "sf_q2_m0_1.log").write_text(synth_line("open", 0))
        expect("judge: an off cell with a log fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m0_1.log").unlink()
        (out / "sf_q2_m2_1.log").write_text(synth_line("open", 2))
        expect("judge: no close line (a forced end) fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m2_1.log").write_text(synth_line("open", 2, armed=0, refused="kernel32") + synth_line("close", 2))
        expect("judge: a refusal in a cfg 5 cell fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m2_1.log").write_text(synth_line("open", 3) + synth_line("close", 3))
        expect("judge: the wrong mode fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m2_1.log").write_text(good["sf_q2_m2_1.log"].decode())
        (out / "sf_q2_m3_1.log").write_text(synth_line("open", 3) + synth_line("close", 3, packet=False))
        expect("judge: mode 3 with no packet drain fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m3_1.log").write_text(good["sf_q2_m3_1.log"].decode())
        (out / "sf_q2_m2_1.log").unlink()
        expect("judge: an armed cell whose log was never fetched fails", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m2_1.log").write_text(good["sf_q2_m2_1.log"].decode())
        with (rdir / "q2_m2_1" / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(synth_row("q2_m2_1", "m2")))
            w.writeheader()
            w.writerow(synth_row("q2_m2_1", "m2", frames=999))
        expect("judge: one frame fewer in one cell fails", do_judge(out, root, [cf]), 1)
        with (rdir / "q2_m2_1" / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(synth_row("q2_m2_1", "m2")))
            w.writeheader()
            w.writerow(synth_row("q2_m2_1", "m2", md5="1a9c053b" + "0" * 24))
        expect("judge: another Glide loaded fails", do_judge(out, root, [cf]), 1)
        with (rdir / "q2_m2_1" / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(synth_row("q2_m2_1", "m2")))
            w.writeheader()
            w.writerow(synth_row("q2_m2_1", "m2"))
        (rdir / "q2_m2_1.log").write_text("  q2_m2_1 FORCE-killed after 60 s\n")
        expect("judge: a FORCE line in a cell's log fails", do_judge(out, root, [cf]), 1)
        (rdir / "q2_m2_1.log").write_text("cell ok\n")
        expect("judge: the good set passes again", do_judge(out, root, [cf]), 0)
        (out / "sf_q2_m2_1.log").write_text(synth_line("open", 2) + synth_line("close", 2, packet=True))
        expect("judge: mode 2 with packet-end drains fails (mode 3's path)", do_judge(out, root, [cf]), 1)
        (out / "sf_q2_m2_1.log").write_text(good["sf_q2_m2_1.log"].decode())
        (rdir / "q2_m2_1.log").write_text("[22:38:26]   Glide settings in force (env > HKCU > HKLM): FX_GLIDE_BPP=16\n")
        expect("judge: TSE's 'Glide settings in force' line is no forced close", do_judge(out, root, [cf]), 0)
        with (rdir / "q2_m2_1" / "results.csv").open("w", newline="") as fh:
            r = synth_row("q2_m2_1", "m2")
            r["notes"] = "SeriousSam.exe was still running 10 s after WM_CLOSE and was FORCE-killed"
            w = csv.DictWriter(fh, fieldnames=list(r))
            w.writeheader()
            w.writerow(r)
        expect("judge: a row noting a forced close fails", do_judge(out, root, [cf]), 1)
        with (rdir / "q2_m2_1" / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(synth_row("q2_m2_1", "m2")))
            w.writeheader()
            w.writerow(synth_row("q2_m2_1", "m2"))
        # the AA round: every armed line must be a refusal
        acf = td / "cells_aa.json"
        acf.write_text(json.dumps([["aa_q3_m2_1", "x:allours", "1024x768", 16,
                                    ["--env", "FX_GLIDE_SHADOWFIFO=2", "--env", f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_aa_q3_m2_1.log"]]]))
        (root / "round_aa" / "aa_q3_m2_1").mkdir(parents=True)
        with (root / "round_aa" / "aa_q3_m2_1" / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(synth_row("aa_q3_m2_1", "m2")))
            w.writeheader()
            w.writerow(synth_row("aa_q3_m2_1", "m2"))
        (out / "sf_aa_q3_m2_1.log").write_text(synth_line("open", 2, armed=0, refused="aa"))
        expect("judge --aa: a refusal under AA passes", do_judge(out, root, [acf], aa=True), 0)
        (out / "sf_aa_q3_m2_1.log").write_text(synth_line("open", 2) + synth_line("close", 2))
        expect("judge --aa: a shadow armed under AA fails", do_judge(out, root, [acf], aa=True), 1)
        expect("sum: runs", do_sum(out, root, [cf]), 0)
        ucf = td / "cells_u.json"
        ucf.write_text(json.dumps([["dx_m0_1", "x:glide+ours", "1024x768", 16, ["--env", "FX_GLIDE_SHADOWFIFO=0", "--env",
                                    f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_dx_m0_1.log"]],
                                   ["dx_m2_1", "x:glide+ours", "1024x768", 16, ["--env", "FX_GLIDE_SHADOWFIFO=2", "--env",
                                    f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_dx_m2_1.log"]]]))
        for nm, arm, fr in (("dx_m0_1", "m0", 17117), ("dx_m2_1", "m2", 17403)):
            (root / "round_u" / nm).mkdir(parents=True)
            with (root / "round_u" / nm / "results.csv").open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(synth_row(nm, arm)))
                w.writeheader()
                w.writerow(synth_row(nm, arm, frames=fr))
        (out / "sf_dx_m2_1.log").write_text(synth_line("open", 2) + synth_line("close", 2))
        (out / "absent.txt").write_text((out / "absent.txt").read_text() + "dx_m0_1\n")
        sh = td / "shots.json"
        sh.write_text(json.dumps([["shot_quake2_m0_1", "quake2", 32, "m0", envlist("m0", "shot_quake2_m0_1")],
                                  ["shot_quake2_m2_1", "quake2", 32, "m2", envlist("m2", "shot_quake2_m2_1")]]))
        sroot = td / "sroot"
        (sroot / "shots" / "shot_quake2_m0_1").mkdir(parents=True)
        (sroot / "shots" / "shot_quake2_m2_1").mkdir(parents=True)
        for n, v in (("shot_quake2_m0_1", "0"), ("shot_quake2_m2_1", "2")):
            (sroot / "shots" / f"{n}.log").write_text(
                f"[09:49:21] every capture's launch batch sets: X=1  (--env: FX_GLIDE_SHADOWFIFO={v} "
                f"FX_GLIDE_SHADOWFIFO_LOG=C:\\RETRO_AGENT\\cr\\sf_{n}.log)\n")
        (sroot / "shots" / "shot_quake2_m0_1" / "quake2_1024x768x32_cfg5_4chip-noaa.png").write_bytes(b"png")
        slog = td / "slog"
        slog.mkdir()
        (slog / "absent.txt").write_text("shot_quake2_m0_1\n")
        (slog / "sf_shot_quake2_m2_1.log").write_text(synth_line("open", 2) + synth_line("close", 2))
        expect("judge: a capture with no PNG fails", do_judge(slog, sroot, [sh]), 1)
        tr = synth_row("q2_m2_1", "m2")
        tr["glide3x_md5"] = "-"
        tr["engine"] = (f"SeriousSam.exe (opengl, speed preset; Demos\\auto-demo0001, dem_bProfile; OUR h5 glide3x md5 "
                        f"{GLIDE}0000 game-local in Bin) [env FX_GLIDE_SWAPINTERVAL=0 FX_GLIDE_SHADOWFIFO=2]")
        expect("judge: TSE's md5 in the engine text (column '-') is read", judge_row("m2", {}, tr, "", False), [])
        tr["engine"] = tr["engine"].replace(f"md5 {GLIDE}", "md5 877684c2")
        expect("judge: TSE's engine text naming another Glide fails",
               judge_row("m2", {}, tr, "", False), ["glide3x 877684c2 (want 1cc1e525)"])
        dr = synth_row("q2_m2_1", "m2")
        dr["glide3x_md5"] = ""
        dr["engine"] = (f"DOOM3.exe (timedemo demo1 usecache; system ICD retroicd.dll = voodoo-cleanroom 0.1.100 over OUR "
                        f"h5 glide3x (game-local) md5 {GLIDE}) [env FX_GLIDE_SHADOWFIFO=2]")
        expect("judge: DOOM 3's '(game-local) md5' text is read", judge_row("m2", {}, dr, "", False), [])
        (sroot / "shots" / "shot_quake2_m2_1" / "quake2_1024x768x32_cfg5_4chip-noaa.png").write_bytes(b"png")
        expect("judge: two captures, each with its arm and a frame, pass", do_judge(slog, sroot, [sh]), 0)
        (sroot / "shots" / "shot_quake2_m2_1.log").write_text("[09:49:21] every capture's launch batch sets: X=1\n")
        expect("judge: a capture whose log lacks its arm fails", do_judge(slog, sroot, [sh]), 1)
        expect("judge: a timed flyby's frame count is reported, not judged", do_judge(out, root, [ucf]), 0)
        expect("the simulator's bound for RtCW reads", sim_bound("rt16")[1] is not None, True)
    print(f"SELFTEST: {ok[0]} ok, {ok[1]} FAIL")
    return 1 if ok[1] else 0


# --------------------------------------------------------------------------- main
def real_box(host):
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    sys.path.insert(0, str(REPO))
    from v56k_bench import Box
    return Box(host)


PLAN = (f"PLAN clear: DIRLIST {CR} (MKDIR {CR} when it cannot be listed); DELETE {CR}\\sf_<cell>.log for each "
        f"listed; DIRLIST {CR}\n"
        f"PLAN glidelog: DIRLIST C:\\ and {CR}; DOWNLOAD {RETROGL_LOG} and {MAPLOG} when listed; nothing deleted\n"
        f"PLAN fetch: DIRLIST {CR}; DOWNLOAD {CR}\\sf_<cell>.log for each listed, then DELETE it; DIRLIST {CR}\n"
        "PLAN files, judge, sum, selftest: no box contact")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    sub = ap.add_subparsers(dest="what")
    p = sub.add_parser("files")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("clear")
    p.add_argument("--host", default=HOST)
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("fetch")
    p.add_argument("dir")
    p.add_argument("--host", default=HOST)
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("judge")
    p.add_argument("logdir")
    p.add_argument("root")
    p.add_argument("--aa", action="store_true")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("sum")
    p.add_argument("logdir")
    p.add_argument("root")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("glidelog")
    p.add_argument("dir")
    p.add_argument("tag")
    p.add_argument("--host", default=HOST)
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.plan:
        print(PLAN)
        return 0
    if a.what == "files":
        return do_files(a.cells)
    if a.what == "clear":
        return asyncio.run(do_clear(real_box(a.host), a.cells))
    if a.what == "fetch":
        return asyncio.run(do_fetch(real_box(a.host), a.dir, a.cells))
    if a.what == "glidelog":
        return asyncio.run(do_glidelog(real_box(a.host), a.dir, a.tag))
    if a.what == "judge":
        return do_judge(a.logdir, a.root, a.cells, aa=a.aa)
    if a.what == "sum":
        return do_sum(a.logdir, a.root, a.cells)
    if a.what == "selftest":
        return selftest()
    ap.error("a subcommand or --plan")


if __name__ == "__main__":
    sys.exit(main())
