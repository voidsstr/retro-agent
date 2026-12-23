#!/usr/bin/env python3
"""speedtable.py speed_analysis.json ARM_A_MD5 ARM_B_MD5 > speed_table.md (+ rule.json beside it)

The per-run table and the A/B rule of the iter1222 Measure stage, from speedan.py's output
(dither1222/measure/tools/speedan.py). Arm by the md5 the run read back after staging it.
Rule (the lane's): B is not slower when B mean >= A mean - A spread (spread = max - min of A's
timed runs); B is faster by the strict rule only when every timed B run is above every timed A run.
"""
import json
import os
import statistics
import sys

WHO = {"chat daemon (PROMPT_WAIT long-poll)": "chat daemon PROMPT_WAIT turnover",
       "AUTH only (retro-dashboard-collector, every ~49 s)": "dashboard AUTH",
       "AUTH + PING (retro-autodeploy discovery, every 90 s)": "autodeploy AUTH+PING",
       "retro-gameindex": "retro-gameindex"}


def arm_of(row, a, b):
    s = json.dumps(row.get("staged") or {})
    return "A" if a in s else "B" if b in s else "?"


def main():
    rows = json.load(open(sys.argv[1]))
    a_md5, b_md5 = sys.argv[2], sys.argv[3]
    out = ["| # | run | arm | condition | fps | frames / seconds | glide2x.dll that drew | game-local before / after "
           "| trace lines | GL_RENDERER | runner polls in demo | host contacts in the demo |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    per = {}
    for i, r in enumerate(rows, 1):
        arm = arm_of(r, a_md5, b_md5)
        cond = "renderer only (s_initsound 0)" if (r.get("cvars") or {}).get("s_initsound") == "0" \
            else "sound (s_khz 22, s_primary 0)"
        timed = r.get("timing")
        staged = (r.get("staged") or {}).get("glide2x.dll", "")
        md = staged.split(" md5 ")[-1][:8] if " md5 " in staged else staged
        bf = (r.get("before") or {}).get("glide2x.dll") or {}
        af = (r.get("after") or {}).get("glide2x.dll") or {}
        cs = []
        for c in r.get("contacts_in_demo") or []:
            if c["who"].startswith("this runner"):
                continue
            w = WHO.get(c["who"], c["who"])
            cs.append("%s %s%s" % (c["clock"], w, "" if c["inside"] == "certain" else " (edge: possible)"))
        polls = r.get("runner_polls_in_demo")
        out.append("| %d | %s | %s | %s%s | %s | %s / %s | %s (staged, read back) | %s / %s | %s | %s | %s | %s |" % (
            i, r["cell"], arm, cond, ", timed" if timed else ", warm-up, untimed", r.get("fps"), r.get("frames"),
            r.get("seconds"), md, (bf.get("md5") or "-")[:8], (af.get("md5") or "-")[:8], r.get("trace_lines"),
            (r.get("renderer") or "").replace("^", "\\^"), polls if timed else "%s (polled every 4 s)" % polls,
            "; ".join(cs) or "none"))
        if timed and r.get("fps") is not None:
            per.setdefault(cond, {}).setdefault(arm, []).append(r["fps"])
    rule = {}
    out += ["", "| condition | A runs | A mean | A spread | B runs | B mean | B spread | B mean >= A mean - A spread? "
            "| every B above every A? | every A above every B? |", "|---|---|---|---|---|---|---|---|---|---|"]
    for cond, d in per.items():
        A, B = d.get("A", []), d.get("B", [])
        ma, mb = statistics.mean(A), statistics.mean(B)
        sa, sb = max(A) - min(A), max(B) - min(B)
        ok = mb >= ma - sa - 1e-9
        fast = min(B) > max(A)
        slow = min(A) > max(B)
        rule[cond] = {"A": A, "B": B, "A_mean": round(ma, 4), "B_mean": round(mb, 4), "A_spread": round(sa, 3),
                      "B_spread": round(sb, 3), "B_not_slower": ok, "B_faster_strict": fast, "A_faster_strict": slow,
                      "A_sd": round(statistics.stdev(A), 4) if len(A) > 1 else None,
                      "B_sd": round(statistics.stdev(B), 4) if len(B) > 1 else None}
        out.append("| %s | %s | **%.3f** | %.1f | %s | **%.3f** | %.1f | %s (%.3f %s %.3f) | %s | %s |" % (
            cond, ", ".join(map(str, A)), ma, sa, ", ".join(map(str, B)), mb, sb, "yes" if ok else "**NO**",
            mb, ">=" if ok else "<", ma - sa, "yes" if fast else "no", "yes" if slow else "no"))
    print("\n".join(out))
    json.dump(rule, open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "rule.json"), "w"), indent=1)


main()
