#!/usr/bin/env python3
"""bootproof.py - "one clean boot" for a v2batch.py batch run WITHOUT --reboot (Voodoo 2 lane).

    python3 voodoo-cleanroom/voodoo2/tools/bootproof.py <batch dir> --boot-proof BEFORE.json --boot-after AFTER.json

gate.py and tools/inertjudge.py take it as --boot-proof / --boot-after. Exit 0 proven, 1 not, 2
unreadable.

WHY (the review of 2026-12-23, finding B). gate.py and inertjudge.py passed "one clean boot" only
on summary.json "reboot": true or "safe-reboot" in batch.log. On a night with no reboot of any
kind neither can hold, so every verdict of that night failed by construction. The boot .243 is in
can count as clean - but for ONE batch: the first that runs Glide in it. This proves that from
two tools/box243.py reads, never from the batch's own word:

  BEFORE  `box243.py check --require-boot-proven` (or `pre`), read before the batch: no stop, and
          the boot PROVEN Glide-free (box243.boot_proof: the agent's own log since this boot's
          AGENTRUN.BAT line, and the Quake II folder's write times);
  AFTER   `box243.py check`, read after the batch: no stop;
  and between them:
  - the same box: host and port as the batch's summary.json, the same hostname;
  - BEFORE ended before the first cell began, AFTER began after the last cell ended, each within
    MAX_GAP_S of it (a person could start a game from the desktop in a gap; the log would not show
    it - keep the gaps short);
  - the same boot: the same boot start (box clock, within SLACK_S) and an uptime that grew by the
    time that passed on the host (within SLACK_S) - a restart in between shows as a shorter one;
  - every Glide LAUNCH the agent logged in this boot, as AFTER reads it, is the batch's own:
    v2run.py's RUN.BAT launch, exactly one per cell whose results.json says "launched": true, its
    DESKFIX9 in the batch's game folder, and glreset9x. Anything else Glide - another batch, a
    tool, a game started through the agent - fails it, and so does a cell with no "launched"
    field (a v2run.py from before 2026-12-23 does not record it);
  - every other command of this boot box243 counts as able to start a program (EXEC, EXECW, a
    UIKEY, a click) is one v2run.py sends: its console quit, and two clicks per fault dialog of
    quake2.exe's that a cell closed ("fault_close"). The commands box243 clears (pkttime's RUN.BAT,
    WINTEXT9, the chat client) run no Glide and may be there.

If the boot's AGENTRUN.BAT line has rolled out of agent.log + agent.log.1 by the AFTER read (512 KB
each), AFTER cannot list the boot's commands and the proof FAILS: run the read soon after the batch.

Not covered [I]: a Glide game a person starts from the desktop in a gap leaves no line in the
agent's log (v2run.py refuses a run with a window that is not the job's up, and box243.py reads
the windows, but a game started and quit inside a gap is not seen).
"""
import argparse
import calendar
import json
import os
import re
import sys
import time

MAX_GAP_S = 900          # BEFORE's end to the first cell, the last cell to AFTER's start
SLACK_S = 120            # box243.SLACK_S: the box's clock, the log's write time and uptime sampling
RUN_RE = re.compile(r"^LAUNCH C:\\WINDOWS\\COMMAND\.COM /E:4096 /C C:\\V2\\RUN\.BAT$", re.I)   # v2run.main
GLRESET_RE = re.compile(r"^LAUNCH C:\\RETRO_AGENT\\GLRESET9\.EXE$", re.I)                    # v2run.glreset
# the rest of what v2run.py sends that box243 counts as able to start a program: the console quit it
# types into quake2.exe when that has the focus (quit_game), and the two clicks on quake2.exe's own
# fault dialog (fault_close: Details, Close) - recorded in that cell's results.json "fault_close"
OWN_KEYS = ("UIKEY TEXT:quit", "UIKEY RETURN", "UIKEY TILDE")
CLICK_RE = re.compile(r"^UICLICK \d+ \d+$")


def _stamp(text):
    try:
        return calendar.timegm(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


def game_dir(batch):
    """the batch's game folder: v2batch's own read of it, else the plan's --game-dir (as v2batch
    takes it: the last one in common + the first cell's args), else v2run's default"""
    gd = ((batch.get("summary") or {}).get("box_initial") or {}).get("game_dir")
    if gd:
        return gd.rstrip("\\")
    plan = batch.get("plan") or {}
    args = list(plan.get("common", [])) + list((plan.get("cells") or [{}])[0].get("args", []))
    gd = r"C:\Games\Quake2Win9x"
    for i, x in enumerate(args[:-1]):
        if x == "--game-dir":
            gd = args[i + 1]
    return gd.rstrip("\\")


def judge(batch, before, after):
    """{"ok", "detail", "problems", ...}: is `batch` (gate.load_batch) the first Glide work of a
    boot `before` proved Glide-free, with `after` read in the same boot once it had ended?"""
    probs = []
    summ, cells = batch.get("summary") or {}, batch.get("cells") or []
    out = {"ok": False, "problems": probs}
    b, a = before or {}, after or {}
    # BEFORE: what it was, and what it found
    if b.get("what") == "pre":
        pass
    elif b.get("what") == "check":
        if b.get("require_boot_proven") is not True:
            probs.append("the read before was a check without --require-boot-proven")
    else:
        probs.append("the read before is not a box243.py pre or check record (what %r)" % b.get("what"))
    if b.get("stop") != []:
        probs.append("the read before said STOP: %s" % ("; ".join(map(str, b.get("stop") or []))[:300]
                                                       or "no stop list"))
    bb, ab = b.get("boot") or {}, a.get("boot") or {}
    if bb.get("verdict") != "PROVEN":
        probs.append("the boot was %s before the batch: %s" % (bb.get("verdict"), bb.get("why")))
    if a.get("what") != "check":
        probs.append("the read after is not a box243.py check record (what %r)" % a.get("what"))
    if a.get("stop") != []:
        probs.append("the read after said STOP: %s" % ("; ".join(map(str, a.get("stop") or []))[:300]
                                                      or "no stop list"))
    # the same box
    for name, r in (("before", b), ("after", a)):
        if (r.get("host"), r.get("port")) != (summ.get("host"), summ.get("port")):
            probs.append("the read %s is of %s:%s, the batch ran on %s:%s" % (
                name, r.get("host"), r.get("port"), summ.get("host"), summ.get("port")))
    if not b.get("hostname") or b.get("hostname") != a.get("hostname"):
        probs.append("the box answered as %r before and %r after" % (b.get("hostname"), a.get("hostname")))
    # when
    starts = [c["row"].get("start") for c in cells]
    ends = [c["row"].get("end") for c in cells]
    t_b, t_a = b.get("t_end"), a.get("t")
    if not cells or None in starts + ends:
        probs.append("the batch has no cell times (summary.json cells start/end)")
    elif not isinstance(t_b, (int, float)) or not isinstance(t_a, (int, float)) \
            or not isinstance(b.get("t"), (int, float)):
        probs.append("a read carries no read time (t, t_end: a box243.py from before 2026-12-24)")
    else:
        first, last = min(starts), max(ends)
        if not 0 <= first - t_b <= MAX_GAP_S:
            probs.append("the read before ended %+.0f s from the first cell's start (it must end before it, "
                         "and at most %d s before)" % (t_b - first, MAX_GAP_S))
        if not 0 <= t_a - last <= MAX_GAP_S:
            probs.append("the read after began %+.0f s from the last cell's end (it must begin after it, and "
                         "at most %d s after)" % (t_a - last, MAX_GAP_S))
        out["gaps_s"] = [round(first - t_b, 1), round(t_a - last, 1)]
        # the same boot
        bt, at = _stamp(bb.get("boot_began")), _stamp(ab.get("boot_began"))
        if bt is None or at is None:
            probs.append("a boot start cannot be read (before %r, after %r)" % (bb.get("boot_began"),
                                                                                ab.get("boot_began")))
        elif abs(at - bt) > SLACK_S:
            probs.append("not the same boot: it began %s before the batch and %s after it" % (
                bb.get("boot_began"), ab.get("boot_began")))
        ub, ua = b.get("uptime_s"), a.get("uptime_s")
        if not isinstance(ub, (int, float)) or not isinstance(ua, (int, float)):
            probs.append("an uptime cannot be read (before %r, after %r)" % (ub, ua))
        elif ua - ub < (t_a - b["t"]) - SLACK_S:
            probs.append("the uptime grew %d s while %d s passed on the host: the box restarted" % (
                ua - ub, t_a - b["t"]))
    # every Glide LAUNCH of this boot is the batch's own
    glide = ab.get("glide_commands")
    if not isinstance(glide, list):
        probs.append("the read after cannot list this boot's Glide launches: %s" % ab.get("why"))
        glide = []
    no_field = [c["row"].get("label") for c in cells if not isinstance(c.get("res", {}).get("launched"), bool)]
    if no_field:
        probs.append("cells without results.json \"launched\" (a v2run.py from before 2026-12-23): %s"
                     % ", ".join(map(str, no_field[:6])))
    launched = sum(1 for c in cells if c.get("res", {}).get("launched") is True)
    desk = re.compile(r"^LAUNCH %s\\DESKFIX9\.EXE$" % re.escape(game_dir(batch)), re.I)
    runs = [x for x in glide if RUN_RE.match(x)]
    other = [x for x in glide if not (RUN_RE.match(x) or desk.match(x) or GLRESET_RE.match(x))]
    if other:
        probs.append("a Glide launch in this boot that is not the batch's: %s" % other[0])
    if len(runs) != launched:
        probs.append("%d RUN.BAT launch(es) in this boot, the batch's cells launched %d - Glide ran in this "
                     "boot outside the batch, or the log lost a line" % (len(runs), launched))
    # and every other command of this boot that can start a program is one v2run.py sends
    unclear = ab.get("uncleared_commands")
    if not isinstance(unclear, list):
        probs.append("the read after cannot list this boot's other program-starting commands")
        unclear = []
    faults = sum(1 for c in cells if (c.get("res") or {}).get("fault_close"))
    clicks = [x for x in unclear if CLICK_RE.match(x)]
    foreign = [x for x in unclear if x not in OWN_KEYS and not CLICK_RE.match(x)]
    if foreign:
        probs.append("a command in this boot that can start a program and is not one v2run.py sends: %s "
                     "(%d such)" % (foreign[0], len(foreign)))
    if len(clicks) > 2 * faults:
        probs.append("%d UICLICK(s) in this boot, and the batch closed %d fault dialog(s) (2 clicks each)" % (
            len(clicks), faults))
    out.update(ok=not probs, launched=launched, run_launches=len(runs), glide_launches=len(glide),
               boot_began=bb.get("boot_began"), uptime_s=[b.get("uptime_s"), a.get("uptime_s")],
               before=b.get("label"), after=a.get("label"))
    out["detail"] = ("; ".join(probs) if probs else
                     "boot PROVEN Glide-free by %s (began %s, box clock), %s s before the first cell; %s read "
                     "%s s after the last, in the same boot (uptime %s -> %s s); its %d Glide launch(es) are "
                     "the batch's own: %d RUN.BAT for %d launched cell(s)" % (
                         b.get("label"), bb.get("boot_began"), out["gaps_s"][0], a.get("label"),
                         out["gaps_s"][1], b.get("uptime_s"), a.get("uptime_s"), len(glide), len(runs),
                         launched))
    return out


def load(path):
    with open(path) as f:
        return json.load(f)


def clean_boot(batch, boot=None):
    """the "one clean boot" check gate.py and inertjudge.py make: (ok, detail). boot: (BEFORE,
    AFTER) box243 records, or None"""
    summ = batch.get("summary") or {}
    if summ.get("reboot") is True:
        return True, "v2batch.py --reboot"
    if "safe-reboot" in (batch.get("batch_log") or ""):
        return True, "batch.log names safe-reboot"
    if boot is None:
        return False, ("the batch was not run with --reboot, and no boot proof was given (--boot-proof "
                       "BEFORE.json --boot-after AFTER.json: tools/box243.py reads either side of it)")
    v = judge(batch, *boot)
    return v["ok"], ("a proven boot, not a reboot: " if v["ok"] else "no proven boot: ") + v["detail"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("batch")
    ap.add_argument("--boot-proof", required=True, metavar="BEFORE.json")
    ap.add_argument("--boot-after", required=True, metavar="AFTER.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import gate
    try:
        batch = gate.load_batch(a.batch)
        before, after = load(a.boot_proof), load(a.boot_after)
    except (OSError, ValueError, KeyError) as e:
        print("cannot read: %s" % e, file=sys.stderr)
        return 2
    v = judge(batch, before, after)
    print(json.dumps(v, indent=1) if a.json else "%s: %s" % ("PROVEN" if v["ok"] else "NOT PROVEN", v["detail"]))
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
