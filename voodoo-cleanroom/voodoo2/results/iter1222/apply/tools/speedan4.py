#!/usr/bin/env python3
"""The speed batch, run by run: what drew it, its fps, and every host contact inside its timed demo.
usage: speedan4.py <batch dir> <contacts.jsonl> <anchor state json>... -> JSON on stdout

A copy of ../../../dither1222/measure/tools/speedan.py for the iter1222 Apply stage's four arms. The
one change: a run with no trace.log (3dfx's own Glide, which writes none) has no grSstWinClose time,
so its demo's end is placed from its qconsole.log time with the delay the traced runs of the same
batch showed between their close and their qconsole.log (min..max), and every contact in that wider
window is reported as 'possible', never 'certain'."""
import json, os, re, statistics, sys, time

KNOWN = {2872: "chat daemon (PROMPT_WAIT long-poll)", 1014221: "retro-gameindex", 3814676: "retro-autodeploy"}
QUIT_S = 1.5        # the most the demo can have ended before grSstWinClose (quit path)

def fit(samples):
    lo, hi = -1e18, 1e18
    for s in samples:
        k = s["uptime_s"]
        lo, hi = max(lo, s["t0"] - k - 1), min(hi, s["t1"] - k)
    return lo, hi

def contacts(path):
    recs = [json.loads(l) for l in open(path)]
    out = []
    evs = [r for r in recs if "ev" in r]
    for i, r in enumerate(evs):
        if r["ev"].startswith("\t"):
            continue
        info = evs[i + 1]["ev"] if i + 1 < len(evs) and evs[i + 1]["ev"].startswith("\t") else ""
        kv = {k: int(v) for k, v in re.findall(r"\b(bytes_sent|bytes_received|data_segs_out|data_segs_in):(\d+)", info)}
        m = re.search(r":(\d+) 192\.168\.1\.243:(\d+)", r["ev"])
        sig = (kv.get("bytes_sent", 0), kv.get("bytes_received", 0))
        kind = {(27, 23): "AUTH only (retro-dashboard-collector, every ~49 s)",
                (35, 32): "AUTH + PING (retro-autodeploy discovery, every 90 s)",
                (0, 0): "bare connect, no data"}.get(sig)
        out.append({"t": r["t"], "type": "closed", "lport": m.group(1) if m else None, "bytes": sig,
                    "kind": kind or "closed connection %s B out / %s B in" % sig})
    for r in recs:
        if "conn" in r and not r.get("gone"):
            pid = int(r["proc"].split("/")[1]) if r.get("proc") else None
            out.append({"t": r["t"], "type": "segs", "conn": r["conn"], "pid": pid, "new": r.get("new"),
                        "segs": (r.get("data_segs_out"), r.get("data_segs_in"))})
    return sorted(out, key=lambda x: x["t"])

def main():
    bdir, cpath, anchors = sys.argv[1], sys.argv[2], sys.argv[3:]
    fits = []
    for a in anchors:
        st = json.load(open(a))
        lo, hi = fit(st["anchor"])
        fits.append(((st["anchor"][0]["t0"] + st["anchor"][-1]["t1"]) / 2, lo, hi))
    fits.sort()
    def off_at(t):
        if len(fits) == 1 or t <= fits[0][0]:
            f = fits[0]
            return (f[1] + f[2]) / 2, (f[2] - f[1]) / 2
        for (ta, la, ha), (tb, lb, hb) in zip(fits, fits[1:]):
            if t <= tb or (ta, la, ha) == fits[-2]:
                w = (t - ta) / (tb - ta)
                mid = (la + ha) / 2 * (1 - w) + (lb + hb) / 2 * w
                err = max((ha - la) / 2, (hb - lb) / 2)
                return mid, err
    con = contacts(cpath)
    summ = json.load(open(os.path.join(bdir, "summary.json")))
    root = os.path.dirname(os.path.dirname(bdir))
    rows = []
    prev_segs = {}
    delays = []
    for c in summ["cells"]:
        run = os.path.join(root, c["run"])
        tp = os.path.join(run, "trace.log")
        if not os.path.isfile(tp):
            continue
        cl = re.search(r"^(\d+) grSstWinClose \(open 1\)", open(tp, encoding="latin-1").read(), re.M)
        if cl:
            tq = os.path.getmtime(os.path.join(run, "qconsole.log"))
            off, err = off_at(tq)
            delays.append(tq - (off + int(cl.group(1)) / 1000.0))
    for c in summ["cells"]:
        run = os.path.join(root, c["run"])
        res = json.load(open(os.path.join(run, "results.json")))
        tp = os.path.join(run, "trace.log")
        tr = open(tp, encoding="latin-1").read() if os.path.isfile(tp) else ""
        op = re.search(r"^(\d+) grSstWinOpen ok: (.*)$", tr, re.M)
        cl = re.search(r"^(\d+) grSstWinClose \(open 1\)", tr, re.M)
        g2 = re.search(r"g2shot: proxy for (.*?),", tr)
        row = {"cell": c["label"], "timing": c["timing"], "fps": res.get("fps"), "frames": res.get("frames"),
               "seconds": res.get("seconds"), "wall_s": res.get("wall_s"), "renderer": res.get("renderer"),
               "mode": res.get("mode_ran"), "staged": res.get("glide"), "cvars": res.get("cvars"),
               "before": res.get("game_local_before"), "after": res.get("game_local_after"),
               "trace_lines": res.get("trace_lines"), "unverified": res.get("unverified"),
               "note": res.get("note"), "restore_error": res.get("restore_error"),
               "win_open": op.group(2) if op else None, "g2shot": g2.group(1) if g2 else None,
               "run": c["run"]}
        if not cl and not tr and res.get("seconds") and delays:
            tq = os.path.getmtime(os.path.join(run, "qconsole.log"))
            s = res["seconds"]
            end_lo, end_hi = tq - max(delays) - QUIT_S, tq - min(delays)
            outer = (end_lo - s, end_hi)
            row.update(close_host=None, demo_window_host=(round(end_lo - s, 2), round(end_hi, 2)),
                       demo_window_note="no trace (3dfx's Glide): placed from qconsole.log with the traced "
                                        "runs' delay %.1f-%.1f s; every contact here is 'possible'"
                                        % (min(delays), max(delays)))
            cs = []
            for x in con:
                if not (outer[0] <= x["t"] <= outer[1]):
                    continue
                if x["type"] == "segs":
                    who = KNOWN.get(x["pid"]) or "this runner (v2run pid %s)" % x["pid"]
                    what = "connection opened" if x.get("new") else \
                        "request/response (data segs out/in now %s/%s)" % x["segs"]
                else:
                    who, what = x["kind"], "closed (%s B out / %s B in)" % x["bytes"]
                cs.append({"t": round(x["t"], 2), "clock": time.strftime("%H:%M:%S", time.localtime(x["t"])),
                           "who": who, "what": what, "inside": "possible"})
            row["contacts_in_demo"] = cs
            row["runner_polls_in_demo"] = sum(1 for x in cs if x["who"].startswith("this runner"))
        if cl and res.get("seconds"):
            tclose = int(cl.group(1)) / 1000.0
            # offset at the run's time: use the qconsole.log mtime (written right after the poll)
            tq = os.path.getmtime(os.path.join(run, "qconsole.log"))
            off, err = off_at(tq)
            end_hi = off + tclose
            end_lo = end_hi - QUIT_S
            s = res["seconds"]
            inner = (end_hi - s + err, end_lo - err)          # certainly inside the timed demo
            outer = (end_lo - s - err, end_hi + err)          # possibly inside
            row.update(close_host=round(end_hi, 2), anchor_err_s=round(err, 2),
                       demo_window_host=(round(end_hi - s - QUIT_S, 2), round(end_hi, 2)))
            cs = []
            for x in con:
                if not (outer[0] <= x["t"] <= outer[1]):
                    continue
                if x["type"] == "segs":
                    who = KNOWN.get(x["pid"])
                    if who is None:
                        who = "this runner (v2run pid %s)" % x["pid"]
                    if x.get("new"):
                        what = "connection opened"
                    else:
                        what = "request/response (data segs out/in now %s/%s)" % x["segs"]
                else:
                    who, what = x["kind"], "closed (%s B out / %s B in)" % x["bytes"]
                cert = "certain" if inner[0] <= x["t"] <= inner[1] else "possible"
                cs.append({"t": round(x["t"], 2), "clock": time.strftime("%H:%M:%S", time.localtime(x["t"])),
                           "who": who, "what": what, "inside": cert})
            row["contacts_in_demo"] = cs
            row["runner_polls_in_demo"] = sum(1 for x in cs if x["who"].startswith("this runner"))
        rows.append(row)
    json.dump(rows, sys.stdout, indent=1)

main()
