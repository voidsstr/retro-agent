#!/usr/bin/env python3
"""eval_run.py - judge a vcrsamp run against vstarget.exe (wine_check.sh, or
the XP build VM): read every case's files with icdprof.py's own parsers and
say, per case, whether vcrsamp found what the target is known to do.

    python3 test/eval_run.py <out dir> --target test/vstarget.exe [--exports ntdll.dll=<copy>]

Cases it knows (a case whose files are absent is reported "absent", never ok):
  spin   busiest = the main thread; most samples in spin_leaf; the EBP chain
         reaches level2, level1 and main; the target's own iteration rate with
         vcrsamp attached against the same run after it stopped
  exit   the target exited while sampled: end=process-exit, rc=0
  deep   every chain walk stopped at the depth limit, inside deep()
  wait   --thread first on a thread blocked in WaitForSingleObject
  decoy  --thread <decoy tid>: the decoy thread, decoy_leaf in its samples
  idle / none / args   the refusals: rc 7 / 4 / 2 and a reason printed
  stopf  the stop file ended the run: end=stop-file, rc 0
Exit 1 when any present case fails.
"""
import argparse
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
import icdprof                     # noqa: E402  (the parser the profiles are for)
from v56k_diag import nm_table, nearest   # noqa: E402


def kv(text):
    """key=value pairs of the FIRST line (a .done file's second line is prose)"""
    return dict(re.findall(r"(\w+)=(\S+)", (text or "").split("\n", 1)[0]))


def load(out, name):
    p = out / f"{name}.txt"
    d = {"name": name, "prof": p.read_text(errors="replace") if p.exists() else None}
    s = out / f"{name}.txt.stk"
    d["stk"] = icdprof.parse_stk(s.read_bytes()) if s.exists() else None
    for suffix, key in ((".txt.done", "done"), (".stdout", "stdout"), (".vstarget.txt", "vt"),
                        (".vstarget.log", "vlog"), (".log", "log")):
        f = out / f"{name}{suffix}"
        d[key] = f.read_text(errors="replace") if f.exists() else None
    return d


def rcs(out):
    f = out / "rc.txt"
    if not f.exists():
        return {}
    return {a: int(b) for a, b in (ln.split() for ln in f.read_text().splitlines() if ln.strip())}


class Namer:
    """icdprof's tables (names) and images (the CALL-before test), as its main()
    builds them from --dll / --exports"""
    def __init__(self, target, exports):
        self.tables = {"vstarget.exe": nm_table(target)}
        self.images = {"vstarget.exe": icdprof.Image(Path(target).read_bytes())}
        for spec in exports:
            mod, local = spec.split("=", 1)
            data = Path(local).read_bytes()
            self.tables[mod.lower()] = icdprof.pe_exports(data)
            self.images[mod.lower()] = icdprof.Image(data)

    def name(self, mods, addr):
        return icdprof.name_at(self.tables, mods, addr)

    def path(self, mods, rec, depth=4):
        """icdprof's call path for one record, as bare function names"""
        return [fn(self.name(mods, a)) for a in icdprof.call_path(rec, mods, self.images, depth)]


def fn(name):
    """'vstarget.exe!_spin_leaf' -> 'spin_leaf': i686 mingw puts '_' before a C
    name and '@N' after a stdcall one; a .isra/.constprop clone suffix goes too"""
    s = name.split("!", 1)[-1].split(".", 1)[0].split("@", 1)[0]
    return s[1:] if s.startswith("_") else s


def leaf_share(d, namer, want):
    hdr, rows = icdprof.parse_profile(d["prof"])
    mods = icdprof.parse_mods(d["prof"])
    tot = sum(c for _, c, _, _ in rows) or 1
    hit = sum(c for eip, c, _, _ in rows if fn(namer.name(mods, eip)) == want)
    return hdr, hit / tot, tot


def chains(d, namer):
    """per record: the EBP chain's functions, nearest first"""
    mods = icdprof.parse_mods(d["prof"])
    return [[fn(namer.name(mods, a)) for a in r[4] if a] for r in d["stk"]["recs"]], mods


def paths(d, namer, depth=4):
    """per record: icdprof's call path (words at ESP that follow a CALL, then the chain)"""
    mods = icdprof.parse_mods(d["prof"])
    return [namer.path(mods, r, depth) for r in d["stk"]["recs"]]


def verdicts(out, namer):
    res, rc = [], rcs(out)

    def add(case, ok, why):
        res.append((case, ok, why))

    d = load(out, "spin")
    if d["prof"] and d["stk"]:
        hdr, share, tot = leaf_share(d, namer, "spin_leaf")
        vt = kv(d["vt"] or "")
        h = kv(d["prof"].splitlines()[0])
        ch, _ = chains(d, namer)
        cp = paths(d, namer)
        full = sum(1 for c in cp if c[:3] == ["level2", "level1", "main"]) / max(len(cp), 1)
        to_main = sum(1 for c in ch if "main" in c) / max(len(ch), 1)
        why = (f"rc={rc.get('spin')} samples={hdr.get('samples')} picked tid={h.get('tid')} "
               f"(main {vt.get('main_tid')}) spin_leaf {100 * share:.1f} % of {tot}; icdprof call "
               f"path spin_leaf <- level2 <- level1 <- main in {100 * full:.1f} % of {len(cp)} "
               f"records; the EBP chain alone reaches main in {100 * to_main:.1f} %")
        if d["vlog"]:
            it = [(int(a), int(b)) for a, b in re.findall(r"t=(\d+) iter=(\d+)", d["vlog"])]
            # sampled: target seconds ~4-10 (vcrsamp: 2 s head start, --delay 2, 1 s pick,
            # 8 s); free: 13-23
            on = [b for a, b in it if 5 <= a <= 10]
            off = [b for a, b in it if 14 <= a <= 23]
            if on and off:
                why += (f"; target iter/s sampled {statistics.median(on)} vs not "
                        f"{statistics.median(off)} ({100 * (statistics.median(on) / statistics.median(off) - 1):+.1f} %)")
        add("spin", rc.get("spin") == 0 and h.get("tid") == vt.get("main_tid") and share >= 0.8
            and full >= 0.8 and to_main >= 0.8, why)
    else:
        add("spin", None, "absent")

    d = load(out, "exit")
    if d["done"]:
        k = kv(d["done"])
        add("exit", rc.get("exit") == 0 and k.get("end") == "process-exit" and k.get("rc") == "0",
            f"rc={rc.get('exit')} done: {d['done'].splitlines()[0]}")
    else:
        add("exit", None, "absent")

    # --nth 2: the first new instance is seen and skipped, the second is the one sampled
    d = load(out, "nth")
    first = out / "nth1.vstarget.txt"
    if d["prof"] and d["vt"] and first.exists():
        h = kv(d["prof"].splitlines()[0])
        info = kv(next((ln for ln in d["prof"].splitlines() if ln.startswith("# vcrsamp v1 ")), ""))
        p1, p2 = kv(first.read_text(errors="replace")).get("pid"), kv(d["vt"]).get("pid")
        skipped = bool(re.search(r"pid %s started: instance 1 .*not sampled" % re.escape(str(p1)),
                                 (d["log"] or "") + (d["stdout"] or "")))
        add("nth", rc.get("nth") == 0 and h.get("pid") == p2 and p1 != p2
            and info.get("instance") == "2" and skipped,
            f"rc={rc.get('nth')} sampled pid {h.get('pid')} = the second run's {p2} (the first "
            f"was {p1}, logged as skipped: {skipped}); instance={info.get('instance')} "
            f"instances_seen={info.get('instances_seen')}")
    else:
        add("nth", None, "absent")

    d = load(out, "deep")
    if d["prof"] and d["stk"]:
        st = kv(next((ln for ln in d["prof"].splitlines() if ln.startswith("# vcrsamp stack")), ""))
        ch, _ = chains(d, namer)
        in_deep = sum(1 for c in ch if len(c) == d["stk"]["chain"] and all(x in ("deep", "spin_leaf") for x in c))
        add("deep", rc.get("deep") == 0 and int(st.get("chain_depth", 0)) > 0
            and in_deep >= 0.8 * max(len(ch), 1),
            f"rc={rc.get('deep')} walks: depth {st.get('chain_depth')} off-stack "
            f"{st.get('chain_off_stack')} down {st.get('chain_down')} read-fail "
            f"{st.get('chain_read_fail')}; {in_deep}/{len(ch)} chains are {d['stk']['chain']} "
            f"frames all in deep()")
    else:
        add("deep", None, "absent")

    d = load(out, "wait")
    if d["prof"] and d["stk"]:
        hdr, rows = icdprof.parse_profile(d["prof"])
        mods = icdprof.parse_mods(d["prof"])
        per = {}
        for eip, c, _, mod in rows:
            per[mod] = per.get(mod, 0) + c
        ch, _ = chains(d, namer)
        cp = paths(d, namer, 8)
        reach = sum(1 for c in ch if "wait_leaf" in c or "level2" in c) / max(len(ch), 1)
        named = sum(1 for c in cp if "wait_leaf" in c) / max(len(cp), 1)
        top = sorted(per.items(), key=lambda x: -x[1])[:4]
        add("wait", rc.get("wait") == 0 and reach >= 0.8,
            f"rc={rc.get('wait')} EIP by module {top}; chain reaches wait_leaf/level2 in "
            f"{100 * reach:.1f} % of {len(ch)} records; icdprof's 8-deep call path names "
            f"wait_leaf in {100 * named:.1f} %")
    else:
        add("wait", None, "absent")

    d = load(out, "decoy")
    if d["prof"]:
        h = kv(d["prof"].splitlines()[0])
        vt = kv(d["vt"] or "")
        hdr, share, tot = leaf_share(d, namer, "decoy_leaf")
        ok = rc.get("decoy") == 0 and h.get("tid") == vt.get("decoy_tid")
        extra = ""
        if d["stk"]:
            ch, _ = chains(d, namer)
            reach = sum(1 for c in ch if "decoy_main" in c) / max(len(ch), 1)
            busy = sum(1 for c in ch if "decoy_leaf" in c) / max(len(ch), 1)
            ok = ok and reach >= 0.8
            extra = (f"; chain reaches decoy_main in {100 * reach:.1f} % of {len(ch)}, through "
                     f"decoy_leaf (its 1 ms busy loop, mostly inside QueryPerformanceCounter) in "
                     f"{100 * busy:.1f} %")
        # the decoy is ~90 % asleep: what proves the right thread is its chain, not its leaf
        add("decoy", ok, f"rc={rc.get('decoy')} tid={h.get('tid')} (decoy {vt.get('decoy_tid')}) "
            f"EIP in decoy_leaf {100 * share:.1f} % of {tot}{extra}")
    else:
        add("decoy", None, "absent")

    for case, want in (("idle", 7), ("none", 4), ("args", 2)):
        d = load(out, case)
        if case in rc:
            said = (d["stdout"] or "").strip().splitlines()
            add(case, rc[case] == want and any("ERROR" in s for s in said),
                f"rc={rc[case]} (want {want}): {said[-1] if said else '(nothing printed)'}")
        else:
            add(case, None, "absent")

    # the sampler's cost to the target: the spin case's sampled seconds against the same target
    # run alone (xp_cases.bat case 10) - and against the spin run's own unsampled tail
    a, sp = load(out, "alone"), load(out, "spin")
    if a["vlog"] and sp["vlog"]:
        it_a = [int(b) for t, b in re.findall(r"t=(\d+) iter=(\d+)", a["vlog"]) if 2 <= int(t) <= 11]
        it_s = [int(b) for t, b in re.findall(r"t=(\d+) iter=(\d+)", sp["vlog"]) if 5 <= int(t) <= 10]
        if it_a and it_s:
            ma, ms = statistics.median(it_a), statistics.median(it_s)
            add("cost", True, f"target iter/s alone {ma} (median of {len(it_a)} s) vs sampled "
                f"{ms} ({len(it_s)} s): {100 * (ms / ma - 1):+.1f} %")
    d = load(out, "resume")
    if "resume" in rc:
        said = (d["stdout"] or "").strip().splitlines()
        add("resume", rc["resume"] == 0 and any("not suspended" in x for x in said),
            f"rc={rc['resume']}: {said[-1] if said else '(nothing printed)'}")
    else:
        add("resume", None, "absent")

    d = load(out, "stopf")
    if d["done"]:
        k = kv(d["done"])
        add("stopf", rc.get("stopf") == 0 and k.get("end") == "stop-file",
            f"rc={rc.get('stopf')} done: {d['done'].splitlines()[0]}")
    else:
        add("stopf", None, "absent")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--target", required=True)
    ap.add_argument("--exports", action="append", default=[])
    a = ap.parse_args()
    namer = Namer(a.target, a.exports)
    bad = 0
    for case, ok, why in verdicts(Path(a.out), namer):
        tag = "absent" if ok is None else "ok" if ok else "FAIL"
        bad += ok is False
        print(f"{tag:6s} {case:6s} {why}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
