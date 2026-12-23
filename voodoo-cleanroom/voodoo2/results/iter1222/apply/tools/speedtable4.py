#!/usr/bin/env python3
"""speedtable4.py speed_analysis.json > speed_table.md (+ rule.json beside it)

The iter1222 Apply stage's speed tables, from speedan4.py's output: four arms, by the md5 each run read
back after staging (A f469ceea = deployed, B 593e9493 = Measure's candidate, B2 cff8df2d = the
candidate with its own unpacked-colour setup procs, S = 3dfx's system GLIDE2X.DLL, nothing staged).
Rule (the lane's): X is not slower than A when X mean >= A mean - A spread (spread = max - min of A's
timed runs); X is faster by the strict rule only when every timed X run is above every timed A run.
"""
import json
import os
import statistics
import sys

ARM = (("f469ceea", "A"), ("593e9493", "B"), ("cff8df2d", "B2"))
WHO = {"chat daemon (PROMPT_WAIT long-poll)": "chat", "AUTH only (retro-dashboard-collector, every ~49 s)": "dashboard",
       "AUTH + PING (retro-autodeploy discovery, every 90 s)": "autodeploy", "retro-gameindex": "gameindex"}


def arm_of(r):
    s = json.dumps(r.get("staged") or {})
    if "stock (SYSTEM)" in s:
        return "S"
    for m, a in ARM:
        if m in s:
            return a
    return "?"


def rule(A, X):
    ma, mx = statistics.mean(A), statistics.mean(X)
    sa = max(A) - min(A)
    return {"A": A, "X": X, "A_mean": round(ma, 4), "X_mean": round(mx, 4), "A_spread": round(sa, 3),
            "X_spread": round(max(X) - min(X), 3), "X_not_slower": mx >= ma - sa - 1e-9,
            "X_faster_strict": min(X) > max(A), "A_faster_strict": min(A) > max(X),
            "delta_fps": round(mx - ma, 4), "delta_pct": round(100.0 * (mx - ma) / ma, 2)}


def main():
    rows = json.load(open(sys.argv[1]))
    out = ["| # | cell | arm | glide2x that drew | condition | timed | fps | frames / s | host contacts in the demo |",
           "|---|---|---|---|---|---|---|---|---|"]
    per = {}
    for i, r in enumerate(rows, 1):
        arm = arm_of(r)
        cond = "renderer only" if (r.get("cvars") or {}).get("s_initsound") == "0" else "sound"
        timed = r.get("timing")
        cs = ["%s %s%s" % (c["clock"], WHO.get(c["who"], c["who"]), "" if c["inside"] == "certain" else " (possible)")
              for c in r.get("contacts_in_demo") or [] if not c["who"].startswith("this runner")]
        st = (r.get("staged") or {}).get("glide2x.dll", "")
        md = "3dfx system GLIDE2X.DLL" if "stock" in st else st.split(" md5 ")[-1][:8]
        out.append("| %d | %s | %s | %s | %s | %s | %s | %s / %s | %s |" % (
            i, r["cell"], arm, md, cond, "yes" if timed else "warm-up", r.get("fps"), r.get("frames"), r.get("seconds"),
            "; ".join(cs) or "none"))
        if timed and r.get("fps") is not None:
            per.setdefault(cond, {}).setdefault(arm, []).append(r["fps"])
    res = {}
    out += ["", "| condition | arm | runs | mean | spread | vs A: mean >= A mean - A spread? | every run above every A? "
                "| every A above every run? | difference from A |", "|---|---|---|---|---|---|---|---|---|"]
    for cond, d in per.items():
        A = d["A"]
        res[cond] = {"A": {"runs": A, "mean": round(statistics.mean(A), 4), "spread": round(max(A) - min(A), 3)}}
        out.append("| %s | A | %s | **%.3f** | %.1f | - | - | - | - |" % (
            cond, ", ".join(map(str, A)), statistics.mean(A), max(A) - min(A)))
        for arm in ("B", "B2", "S"):
            if arm not in d:
                continue
            rr = rule(A, d[arm])
            res[cond][arm] = rr
            out.append("| %s | %s | %s | **%.3f** | %.1f | %s (%.3f %s %.3f) | %s | %s | %+.3f fps (%+.2f %%) |" % (
                cond, arm, ", ".join(map(str, d[arm])), rr["X_mean"], rr["X_spread"],
                "yes" if rr["X_not_slower"] else "**NO**", rr["X_mean"], ">=" if rr["X_not_slower"] else "<",
                rr["A_mean"] - rr["A_spread"], "yes" if rr["X_faster_strict"] else "no",
                "yes" if rr["A_faster_strict"] else "no", rr["delta_fps"], rr["delta_pct"]))
        if "B2" in d and "S" in d:
            S, B2 = d["S"], d["B2"]
            res[cond]["B2_vs_S"] = {"S_mean": round(statistics.mean(S), 4), "B2_mean": round(statistics.mean(B2), 4),
                                    "B2_minus_S": round(statistics.mean(B2) - statistics.mean(S), 4),
                                    "every_S_above_every_B2": min(S) > max(B2), "every_B2_above_every_S": min(B2) > max(S)}
        if "B" in d and "B2" in d:
            res[cond]["B2_minus_B"] = round(statistics.mean(d["B2"]) - statistics.mean(d["B"]), 4)
    print("\n".join(out))
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "rule.json"), "w"), indent=1)


main()
