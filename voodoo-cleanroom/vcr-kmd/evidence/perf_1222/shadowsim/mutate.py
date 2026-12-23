#!/usr/bin/env python3
"""mutate.py - break each rule of shadowsim.py / gentrace.py in turn and confirm a test catches it.

For every mutation below: copy the module to a temporary folder with ONE rule broken, run
tests/python/test_shadowsim.py against the copy (SHADOWSIM_PATH / GENTRACE_PATH), and record the first
test that fails. The originals are never edited. A mutation whose text is not found exactly once is
reported BAD (the table is stale); one that no test catches is SURVIVED and the run exits 1.

  python3 -B mutate.py [--only M1,M7] [--markdown]

Nothing here talks to a network or a fleet box.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TEST = REPO / "tests/python/test_shadowsim.py"

S, G = "shadowsim.py", "gentrace.py"

MUTATIONS = [
    # (id, file, the rule it breaks, old text, new text)
    ("M1", S, "the cap is enforced at the room check",
     '                if st["pending"] > S.cap:                       # the cap: copy down to cap - L, stalling',
     '                if False:'),
    ("M2", S, "the cap copies down to cap - L (not to cap)",
     '                    n = st["pending"] - max(0.0, S.cap - S.policy_lead)',
     '                    n = st["pending"] - S.cap'),
    ("M3", S, "a lock window writes through at every session end",
     '                if S.lock_wt and st["lock"] > 0 and st["zero"] == 0:     # lfbLockCount != 0 (sec. 4.2)',
     '                if False:'),
    ("M4", S, "only a lock that succeeded opens a window",
     '            if (a >> 16) & 1:                                   # it succeeded: lfbLockCount + 1 at its end',
     '            if True:'),
    ("M5", S, "grLfbUnlock is a drain point",
     '            if S.unlock_drain:\n                out.append((ts, 2, ("es", ts, ty)))',
     '            if False:\n                out.append((ts, 2, ("es", ts, ty)))'),
    ("M6", S, "a site copies only what is pending (the ICD covers only its backlog)",
     '        n = min(S.slice, st["pending"], max(0.0, S.policy_lead - st["Q"]))',
     '        n = min(S.slice, max(0.0, S.policy_lead - st["Q"]))'),
    ("M7", S, "a site copies at most one lead (never stalls)",
     '        n = min(S.slice, st["pending"], max(0.0, S.policy_lead - st["Q"]))',
     '        n = min(S.slice, st["pending"])'),
    ("M8", S, "no ICD sites in the stretch after the swap",
     '        if s > cur and s - cur >= gap_min and (include_first or not first):',
     '        if s > cur and s - cur >= gap_min:'),
    ("M9", S, "the ICD's stretch is the END of each gap",
     '    st = [(e - share * (e - s), e) for s, e, _ in gaps] if share > 0 else []',
     '    st = [(s, s + share * (e - s)) for s, e, _ in gaps] if share > 0 else []'),
    ("M10", S, "the stretches add up to the ICD's share of the frame",
     '    share = min(1.0, want / total) if total > 0 else 0.0',
     '    share = min(1.0, frac)'),
    ("M11", S, "sparse: three sites a stretch",
     '        out += [s + k * (e - s) / n for k in range(n)]',
     '        out += [s]'),
    ("M12", S, "spread: the placement's own period",
     '            sites[row["frame"]] = sites_spread(st, float(placement.split(":", 1)[1]) * P.hz / 1e6)',
     '            sites[row["frame"]] = sites_spread(st, 2.0 * P.hz / 1e6)'),
    ("M13", S, "absent marks are reported, never faked",
     '        return (sites if n else None), {"marks": n}',
     '        return (sites if n else placement_sites(trace, rows, P, "sparse", frac, gap_min_us, include_first, '
     'mark_type, sparse_n)[0]), {"marks": n}'),
    ("M14", S, "the self-check can FAIL",
     '    res["verdict"] = "FAIL" if res["failed_on"] else "PASS"',
     '    res["verdict"] = "PASS"'),
    ("M15", S, "a prediction carries UNVERIFIED when the self-check did not PASS",
     '    if verdict != "PASS":\n        tags.append(f"UNVERIFIED: the self-check said {verdict}")',
     '    if False:\n        tags.append(f"UNVERIFIED: the self-check said {verdict}")'),
    ("M16", S, "GO at +3 % exactly (>=)",
     '    if sp >= go_pct:',
     '    if sp > go_pct:'),
    ("M17", S, "the threshold is +3 %",
     'GO_PCT = 3.0                    # sec. 7.4: go at +3 % frame rate',
     'GO_PCT = 2.0                    # sec. 7.4: go at +3 % frame rate'),
    ("M18", S, "spread alone means RECORD THE MARKS FIRST, not GO",
     '        return ("RECORD THE MARKS FIRST", f"no marks; sparse',
     '        return ("GO", f"no marks; sparse'),
    ("M19", S, "marks decide when the trace has them",
     '    if mk is not None:',
     '    if False:'),
    ("M20", S, "unmeasured costs are marked PROVISIONAL",
     '    if not measured:\n        tags.append("PROVISIONAL: costs UNMEASURED")',
     '    if False:\n        tags.append("PROVISIONAL: costs UNMEASURED")'),
    ("M21", S, "the mirror's misses and per-packet cost are charged",
     '                acc["miss"] += extra\n                st["off"] += extra\n',
     '                acc["miss"] += extra\n'),
    ("M22", S, "the copy-out is charged at its rate",
     '    Pc = Params(P.hz, P.bus_mbps, P.L, S.slice, costs["copy_mbps"], S.site, P.hook)',
     '    Pc = Params(P.hz, P.bus_mbps, P.L, S.slice, 1e12, S.site, P.hook)'),
    ("M23", S, "a site check costs time",
     '            st["off"] += S.site\n            st["tq"] += S.site\n',
     ''),
    ("M24", S, "MakeRoom's stall loop drains",
     '                if S.mr_drain and st["pending"] > 0:',
     '                if False:'),
    ("M25", S, "MakeRoom's drain runs inside the measured wait",
     '                    extra = max(0.0, t - it[2])                 # the copy runs inside the measured wait',
     '                    extra = t'),
    ("M26", S, "a read of the card waits for the bytes copied ahead of it",
     '                if S.read_wait:',
     '                if False:'),
    ("M27", S, "a site copies whole 64-byte lines",
     '            n = math.floor(n / S.line) * S.line',
     '            n = n'),
    ("M28", S, "the default costs are sec. 7.2's estimates",
     '    "mid": {"miss_cpb": {"plain": _cpb(0.5), "aliased": _cpb(0.05)}, "copy_mbps": _mbps(0.125),',
     '    "mid": {"miss_cpb": {"plain": _cpb(0.2), "aliased": _cpb(0.05)}, "copy_mbps": _mbps(0.125),'),
    ("M29", S, "RtCW's ICD share is 2.04 of 9.45 ms",
     '    "wolfmp.exe": (2.04 / 9.45,',
     '    "wolfmp.exe": (2.04 / 20.2,'),
    ("M30", S, "the shadow removes today's measured stall",
     '                    gone = d - I - delta\n                    acc["removed"] += gone\n                    st["off"] -= gone',
     '                    gone = d - I - delta\n                    acc["removed"] += gone'),
    ("M31", S, "a sync point drains what is pending",
     '                if st["pending"] > 0:\n                    push(st["pending"], "unlock_drained" if it[2] == T_LFBUNLOCK '
     'else "drained")',
     '                if False:\n                    push(st["pending"], "unlock_drained" if it[2] == T_LFBUNLOCK '
     'else "drained")'),
    # the review of dee260df (2026-12-22): the overall's tags, the CSV, the costs file, the mark type,
    # NO DECISION, INVALID, NOTHING TO CHECK, and the lock count as glfb.c keeps it
    ("M32", S, "the overall decision carries its kind's tags",
     '        "gonogo_overall": text + (f"  [{\'; \'.join(otags)}]" if otags else ""),',
     '        "gonogo_overall": text,'),
    ("M33", S, "the overall's tags are the deciding kind's (or the run's)",
     '    otags = list(gg[kind_o]["tags"]) if kind_o else list(tags)',
     '    otags = []'),
    ("M34", S, "every CSV row carries the self-check's verdict",
     '            v = [t["frame"], verdict, cstate,',
     '            v = [t["frame"], "PASS", cstate,'),
    ("M35", S, "every CSV row carries the costs' state",
     '    cstate = "MEASURED" if sh.get("costs", {}).get("measured") else "UNMEASURED"',
     '    cstate = "MEASURED"'),
    ("M36", S, "a costs file must say \"measured\": true, the bool",
     '    return {"measured": c.get("measured") is True, "source": c.get("source", path),',
     '    return {"measured": bool(c.get("measured", True)), "source": c.get("source", path),'),
    ("M37", S, "costs_state: anything but measured True is UNMEASURED",
     '    if costs.get("measured") is not True:\n        why.insert(0,',
     '    if costs.get("measured") is False:\n        why.insert(0,'),
    ("M38", S, "a costs file with no site_cycles is UNMEASURED",
     '    if "site_cycles" not in c:',
     '    if False:'),
    ("M39", S, "a costs file with no tsc_hz is UNMEASURED",
     '    if not (isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > 0):',
     '    if False:'),
    ("M40", S, "costs counted on another clock are UNMEASURED",
     '            and abs(hz / tsc_hz - 1.0) > TSC_TOL:',
     '            and False:'),
    ("M41", S, "the TSC tolerance is 2 %",
     'TSC_TOL = 0.02 ',
     'TSC_TOL = 0.10 '),
    ("M42", S, "--mark-type refuses a type a23e3d1 defines",
     '        if a.mark_type in TYPE_NAMES:',
     '        if False:'),
    ("M43", S, "--mark-type is 4 bits",
     '        if not 0 <= a.mark_type < (1 << TYPE_BITS):',
     '        if False:'),
    ("M44", S, "no marks and no sparse is NO DECISION, never NO-GO",
     '        return NO_DECISION, ("neither marks nor sparse',
     '        return "NO-GO", ("neither marks nor sparse'),
    ("M45", S, "a trace with marks that --placements leaves out decides nothing",
     '        elif marks_n and "marks" not in plist:',
     '        elif False:'),
    ("M46", S, "records of an undefined type that are not the marks decide nothing",
     '        elif not marks_n and summ["shadow"]["unknown_record_types"]:',
     '        elif False:'),
    ("M47", S, "a kind whose cap breaks sec. 5.3 is INVALID",
     '        if kind in invalid:\n            dec, why = INVALID, invalid[kind]',
     '        if False:\n            dec, why = INVALID, invalid[kind]'),
    ("M48", S, "an aliased mirror needs cap + the largest packet < 64 KB",
     '"(sec. 5.3)" if not cap + largest < ALIAS_LIMIT else None)',
     '"(sec. 5.3)" if not cap + largest <= ALIAS_LIMIT else None)'),
    ("M49", S, "every mirror needs cap + 2 x the largest packet < the FIFO - 32",
     '        elif not cap + 2 * largest < fifo - FIFO_MARGIN:',
     '        elif not cap + largest < fifo - FIFO_MARGIN:'),
    ("M50", S, "the FIFO limit makes BOTH kinds INVALID",
     '    for kind, whys in (("plain", [both]), ("aliased", [both, alias])):',
     '    for kind, whys in (("plain", []), ("aliased", [both, alias])):'),
    ("M51", S, "no cap (--no-cap) is INVALID",
     '    if not math.isfinite(cap):\n        both = (',
     '    if False:\n        both = ('),
    ("M52", S, "a trace with no FIFO size cannot pass sec. 5.3",
     '        if fifo <= 0:\n            both = (',
     '        if False:\n            both = ('),
    ("M53", S, "NOTHING TO CHECK is UNVERIFIED too (only PASS verifies)",
     '    if verdict != "PASS":\n        tags.append(',
     '    if verdict == "FAIL":\n        tags.append('),
    ("M54", S, "a nested lock's own packets are written with the count at 0",
     '                out.append((ts, 2.05, ("ls", ts)))              # its own packets with the count at 0\n',
     ''),
    ("M55", S, "an unlock's own packets are written with the count at 0",
     '            elif k in ("ls", "us", "rs"):                       # its own packets with the count at 0',
     '            elif k in ("ls", "rs"):'),
    ("M56", S, "a region's own packets are written with the count at 0",
     '            elif k in ("ls", "us", "rs"):                       # its own packets with the count at 0',
     '            elif k in ("ls", "us"):'),
    ("M57", S, "the count is back after a region",
     '            elif k == "re":                                     # a region\'s lock and unlock: the count as it was\n'
     '                st["zero"] = max(0, st["zero"] - 1)',
     '            elif k == "re":\n                pass'),
    ("M58", S, "a failed unlock leaves the count",
     '            if (a >> 16) & 1:                                   # glfb.c: a failed unlock leaves the count',
     '            if True:'),
    ("M59", S, "a lock that succeeded adds one to the count",
     '                st["lock"] += 1',
     '                st["lock"] = 1'),
    ("M60", S, "an unlock that succeeded takes one away",
     '                st["lock"] = max(0, st["lock"] - 1)',
     '                st["lock"] = 0'),
    ("M61", S, "an idle lock's read waits for its own last drain",
     '                out.append((ts + dur, 3.5, ("r", ts + dur)))    # after the lock\'s last drain (key 3)',
     '                out.append((ts + dur, 0, ("r", ts + dur)))'),
    ("M62", S, "a region read's reads wait for its own last drain",
     '        elif ty == T_LFBREAD:                                   # its reads follow its inner lock\'s drain\n'
     '            out.append((ts + dur, 3.5, ("r", ts + dur)))',
     '        elif ty == T_LFBREAD:\n            out.append((ts + dur, 0, ("r", ts + dur)))'),
    ("G1", G, "the generator: the per-type event cap (seen >= cap)",
     '        if seen >= self.ev_cap:',
     '        if seen > self.ev_cap:'),
    ("G2", G, "the generator: the window ends at its last frame",
     '((self.frame - self.first) & U32) == self.count - 1) else 0',
     '((self.frame - self.first) & U32) == self.count) else 0'),
    ("G3", G, "the generator: a session stalls when the CPU is a lead ahead of the bus",
     '        e = max(s + I, Tp - self.L / self.R)',
     '        e = s + I'),
]


def run_tests(env_key, path):
    env = dict(os.environ)
    env[env_key] = str(path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", str(TEST)],
                       cwd=str(REPO / "tests"), env=env, capture_output=True, text=True, timeout=900)
    failed = [ln.split(" ", 1)[1].split(" - ")[0].split("::")[-1] for ln in r.stdout.splitlines()
              if ln.startswith("FAILED ")]
    errored = [ln for ln in r.stdout.splitlines() if ln.startswith("ERROR ")]
    return r.returncode, failed, errored, r.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="")
    ap.add_argument("--markdown", action="store_true")
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    rc0, failed0, err0, out0 = run_tests("SHADOWSIM_PATH", HERE / S)
    if rc0 != 0:
        print("the UNMUTATED modules fail their tests - fix that first", file=sys.stderr)
        print(out0[-3000:], file=sys.stderr)
        return 2
    rows = []
    bad = 0
    tmp = Path(tempfile.mkdtemp(prefix="shadowsim-mut-"))
    try:
        for mid, fn, rule, old, new in MUTATIONS:
            if only and mid not in only:
                continue
            src = (HERE / fn).read_text()
            n = src.count(old)
            if n != 1:
                rows.append((mid, rule, f"BAD: the text occurs {n} times", ""))
                bad += 1
                continue
            mp = tmp / fn
            mp.write_text(src.replace(old, new))
            key = "SHADOWSIM_PATH" if fn == S else "GENTRACE_PATH"
            rc, failed, errored, out = run_tests(key, mp)
            if rc != 0 and failed:
                rows.append((mid, rule, "caught", failed[0]))
            elif rc != 0:
                rows.append((mid, rule, "ERROR (not a test failure)", (errored or ["?"])[0][:80]))
                bad += 1
            else:
                rows.append((mid, rule, "SURVIVED", ""))
                bad += 1
            print(f"{mid}: {rows[-1][2]} {rows[-1][3]}", file=sys.stderr, flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if args.markdown:
        print("| id | rule broken | result | first failing test |")
        print("|---|---|---|---|")
        for mid, rule, res, t in rows:
            print(f"| {mid} | {rule} | {res} | {('`' + t + '`') if t else ''} |")
    else:
        for mid, rule, res, t in rows:
            print(f"{mid:<4} {res:<10} {t:<70} {rule}")
    print(f"{len(rows)} mutations, {len(rows) - bad} caught", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
