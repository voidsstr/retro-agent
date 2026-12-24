#!/usr/bin/env python3
r"""predict_p2.py - what the re-calibrated simulator predicts for the 094n build (P2, FX_GLIDE_SHADOWFIFO=1), per
title, for the P2 step on .124 (clean-room lane, OUR h5 Glide; 2026-12-24). HOST ONLY: no box, no network.

It runs ../shadowsim2/shadowsim2.py AS COMMITTED (md5 checked) on the archived FIFOSTAT traces
(~/.retro-fleet/v5-evidence/2026-12-23/fifostat-traces, read-only, every file checked against its MD5SUMS) under
the central calibration A and every calibration within the 1-point tolerance (results/shadowsim2.json's
decision.packet_bounded.within_tol), two arms:

  sim    shadowsim2's own P2 arm with packet-bounded copies (model2 policy "p2", pkt_bound=True): a trickle at
         every Glide room check of min(slice 896, L 896 - queue, pending) whole lines, rounded DOWN to the last
         packet end; the cap at 16 KB copies down to cap - 896, rounded UP to a packet end. This is the arm the
         re-calibration's README predicts (RtCW central +5.9 %).
  built  the same with what 094n (185e733, 6d23793) does differently: the cap copies the WHOLE backlog (keep 0, P1's
         forced drain, h5shadowx.h _grShadowRoom) and L is 940 B (FX_GLIDE_SHADOWFIFO_LEAD's default), the
         slice 896. For Unreal Gold the step runs a plain mirror with a 256 KB cap
         (FX_GLIDE_SHADOWFIFO_ALIAS=0, _CAP=0x40000) so a texture burst fits: built_ug is that arm on the UT 436
         trace (the only UE1 trace; Unreal Gold has none) with the plain mirror's measured misses.
  built_cost_*  RtCW only: `built` with each calibration's copy call dearer by 100, 200 or 300 cycles (and one with a
         60-cycle site check), the as-built trickle path's estimated cost (review 2026-12-24) [I] - the band the
         RtCW cell is read against: a reading near +4 % is the central world at the as-built cost, not a shortfall.

Per title and arm: the frame-rate change against direct mode (central, and the range over the calibrations
within the tolerance, and over the five NO-GO calibrations of the re-calibration), and the SPLIT the step's
judge compares with the log line: the share of the bytes copied at Glide's sites (trickled) against forced
(the cap) and sync drains (drains, the wrap, MakeRoom, the lock window). The simulator covers the demo's frames;
the log line covers the whole run, loading included; P1's mode-2 logs split within 0.3 points of the simulator's
demo frames, so sfstep.py judges the measured site share against the calibrations' range +- 2 points.

    predict_p2.py            write results/predictions.json and results/predictions.txt
    predict_p2.py --check    exit 1 if results/ differ from a fresh run (about 2 minutes, 4 jobs)
"""
import concurrent.futures
import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SIM2 = HERE.parent / "shadowsim2"
SIM2_PY = SIM2 / "shadowsim2.py"
SIM2_JSON = SIM2 / "results" / "shadowsim2.json"
TITLES = ("rt", "q3", "tse", "ut")
# RtCW at the AS-BUILT cost (review 2026-12-24): every arm above charges a copy call the calibration's copy_cycles and a
# site check its room_cycles (central A: 34.9, ringcost's stand-in). 094n's trickle path is two calls (h5sfCopyOut,
# h5sfModelCopy - not inlined), two rdtsc, 64-bit multiplies and the ring's push/drop/take: roughly 250-330
# instructions a copy outside the store loop and 70-90 with one rdtsc at a site that copies nothing, ~150-250 cycles
# a copy on an Athlon XP [I: an instruction count, not a measurement]. So the deciding title also runs `built` with
# copy_cycles + dc and (s60) a 60-cycle site check, on every calibration: the band a cell is read against.
COST_SWEEP = (("built_cost_c100", 100.0, None), ("built_cost_c200", 200.0, None), ("built_cost_c300", 300.0, None),
              ("built_cost_c200_s60", 200.0, 60.0))
COST_TITLES = ("rt",)
ARMS = ("sim", "built", "built_ug") + tuple(a for a, _, _ in COST_SWEEP)   # the text's order
NOGO = ("B-call", "B-call-rt3+", "B-call-rt3-", "B-call-last3", "B-joint")
BUILT_LEAD = 940.0          # FX_GLIDE_SHADOWFIFO_LEAD's default in 094n (h5shadow.h H5SF_DEF_LEAD)
UG_CAP = 262144.0           # the step's Unreal Gold cells: FX_GLIDE_SHADOWFIFO_CAP=0x40000, ALIAS=0
SITE = ("trickled", "icd")
FORCED = ("forced",)
SYNC = ("drained", "through", "packet", "wrapped", "mr_drained", "unlock_drained")
JOBS = 4


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def load_module(name, path, edits=()):
    """a module from `path`'s text with each (old, new) applied once (asserted)"""
    text = Path(path).read_text()
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"predict_p2: {old[:60]!r} occurs {n} times in {path} - the arm no longer fits it")
        text = text.replace(old, new)
    m = types.ModuleType(name)
    m.__file__ = str(path)
    sys.modules[name] = m
    exec(compile(text, str(path), "exec"), m.__dict__)
    return m


# the as-built arm: 094n's cap (the whole backlog, keep 0) and its L (940)
BUILT_EDITS = (
    ('                    n = st["pending"] if not trickle else st["pending"] - max(0.0, S.cap - S.policy_lead)\n',
     '                    n = st["pending"]                      # 094n: the cap copies the whole backlog\n'),
    ("    return ss.ShadowParams(cap=ss.CAP_BYTES, policy_lead=ss.POLICY_LEAD, slice_bytes=ss.SLICE_BYTES,\n",
     "    return ss.ShadowParams(cap=globals().get('BUILT_CAP', ss.CAP_BYTES), policy_lead=BUILT_LEAD,"
     " slice_bytes=ss.SLICE_BYTES,\n"),
)

_W = {}


def _init():
    s = load_module("shadowsim2", SIM2_PY)
    b = load_module("shadowsim2_built", SIM2_PY, BUILT_EDITS)
    b.BUILT_LEAD = BUILT_LEAD
    ss = s.load_p0()
    _W.update(s=s, b=b, ss=ss, d=json.loads(SIM2_JSON.read_text()), T={})


def title(key, bus):
    k = (key, tuple(bus))
    if k not in _W["T"]:
        s = _W["s"]
        _W["T"][k] = s.Title(_W["ss"], key, s.TRACE_DIR / s.TRACES[key], *bus)
    return _W["T"][k]


def split(pf):
    tot = sum(pf[k] for k in SITE + FORCED + SYNC)
    if tot <= 0:
        return {"bytes": 0.0, "site_pct": None, "forced_pct": None, "sync_pct": None}
    return {"bytes": tot, "site_pct": 100.0 * sum(pf[k] for k in SITE) / tot,
            "forced_pct": 100.0 * sum(pf[k] for k in FORCED) / tot,
            "sync_pct": 100.0 * sum(pf[k] for k in SYNC) / tot}


def one(job):
    if not _W:
        _init()
    cal_id, key = job
    s, b, ss, d = _W["s"], _W["b"], _W["ss"], _W["d"]
    cal = d["calibrations"][cal_id]
    K = s.costs_from_json(cal["costs"])
    rem, wr = cal["costs"]["removed"], cal["costs"]["wraps"]
    T = title(key, cal["bus"])
    out = {}
    r = s.run(ss, T, K, "p2", None, rem, K.miss_cpb, wr, pkt_bound=True)
    out["sim"] = {"rate_pct": r["rate_pct"], **split(r["per_frame"]), "cap_copies": r["per_frame"]["forced_n"],
                  "copies": r["per_frame"]["copies"]}
    b.__dict__.pop("BUILT_CAP", None)          # the 16 KB default cap, aliased
    r = b.run(ss, T, K, "p2", None, rem, K.miss_cpb, wr, pkt_bound=True)
    out["built"] = {"rate_pct": r["rate_pct"], **split(r["per_frame"]), "cap_copies": r["per_frame"]["forced_n"],
                    "copies": r["per_frame"]["copies"]}
    if key in COST_TITLES:
        for arm, dc, site in COST_SWEEP:
            Kc = K.copy(copy_cycles=K.copy_cycles + dc, **({"room_cycles": site} if site is not None else {}))
            r = b.run(ss, T, Kc, "p2", None, rem, Kc.miss_cpb, wr, pkt_bound=True)
            out[arm] = {"rate_pct": r["rate_pct"], **split(r["per_frame"]), "cap_copies": r["per_frame"]["forced_n"],
                        "copies": r["per_frame"]["copies"],
                        "cost": f"copy call +{dc:.0f} cycles" + (f", site check {site:.0f}" if site is not None else "")}
    if key == "ut":
        b.BUILT_CAP = UG_CAP
        miss_plain = d["ringcost"]["miss_cpb"]["plain"]
        r = b.run(ss, T, K, "p2", None, rem, miss_plain, wr, pkt_bound=True)
        b.__dict__.pop("BUILT_CAP", None)
        out["built_ug"] = {"rate_pct": r["rate_pct"], **split(r["per_frame"]), "cap_copies": r["per_frame"]["forced_n"],
                           "copies": r["per_frame"]["copies"]}
    return cal_id, key, out


def compute():
    d = json.loads(SIM2_JSON.read_text())
    within = list(d["decision"]["packet_bounded"]["within_tol"])
    cals = ["A"] + [c for c in within if c != "A"]
    jobs = [(c, k) for c in cals for k in TITLES]
    res = {}
    with concurrent.futures.ProcessPoolExecutor(JOBS) as ex:
        for cal_id, key, out in ex.map(one, jobs):
            res.setdefault(key, {})[cal_id] = out
    summ = {}
    for key in TITLES:
        summ[key] = {}
        for arm in res[key]["A"]:
            w = [res[key][c][arm]["rate_pct"] for c in within]
            ng = [res[key][c][arm]["rate_pct"] for c in NOGO if c in res[key]]
            sp = [res[key][c][arm]["site_pct"] for c in within if res[key][c][arm]["site_pct"] is not None]
            summ[key][arm] = {"central_pct": res[key]["A"][arm]["rate_pct"],
                              "within_range_pct": [min(w), max(w)],
                              "nogo_range_pct": [min(ng), max(ng)] if ng else None,
                              "central_split": {k: res[key]["A"][arm][k] for k in ("site_pct", "forced_pct", "sync_pct")},
                              "site_pct_range": [min(sp), max(sp)] if sp else None,
                              "central_cap_copies_a_frame": res[key]["A"][arm]["cap_copies"],
                              "central_copies_a_frame": res[key]["A"][arm]["copies"],
                              "central_bytes_a_frame": res[key]["A"][arm]["bytes"]}
            if "cost" in res[key]["A"][arm]:
                summ[key][arm]["cost"] = res[key]["A"][arm]["cost"]
    return {"what": "the simulator's predictions for 094n (P2), per title: sim = shadowsim2's packet-bounded P2 arm; "
                    "built = 094n's cap (the whole backlog) and L 940; built_ug = built with a 256 KB cap and a plain "
                    "mirror (the step's Unreal Gold cells), on the UT 436 trace",
            "shadowsim2_md5": md5(SIM2_PY), "shadowsim2_json_md5": md5(SIM2_JSON),
            "calibrations": cals, "nogo_calibrations": list(NOGO),
            "summary": summ, "per_calibration": res}


def text_of(p):
    names = {"rt": "RtCW 1024x768x16", "q3": "Quake III 1024x768x16", "tse": "Serious Sam TSE 1024x768x32",
             "ut": "UT 436 1024x768x16 (UE1; the proxy for Unreal Gold)"}
    out = [f"predict_p2.py - the re-calibrated simulator (shadowsim2.py md5 {p['shadowsim2_md5'][:8]}) on the archived "
           "FIFOSTAT traces",
           f"frame-rate change against direct mode, %; central = calibration A; within = the {len(p['calibrations'])} "
           f"calibrations within the 1-point tolerance; NO-GO = {', '.join(p['nogo_calibrations'])}",
           "split = the share of the copied bytes at Glide's sites (the trickle) / forced (the cap) / at sync drains", ""]
    for key in TITLES:
        out.append(names[key])
        for arm in [a for a in ARMS if a in p["summary"][key]]:
            s = p["summary"][key][arm]
            sp = s["central_split"]
            ng = s["nogo_range_pct"]
            out.append(f"  {arm:8s} central {s['central_pct']:+6.2f} %  within {s['within_range_pct'][0]:+6.2f} to "
                       f"{s['within_range_pct'][1]:+6.2f} %  NO-GO {ng[0]:+6.2f} to {ng[1]:+6.2f} %   split "
                       f"{sp['site_pct']:5.1f} / {sp['forced_pct']:5.1f} / {sp['sync_pct']:5.1f} %  (site share "
                       f"{s['site_pct_range'][0]:.1f}-{s['site_pct_range'][1]:.1f} % within); cap copies "
                       f"{s['central_cap_copies_a_frame']:.1f}, copies {s['central_copies_a_frame']:.0f}, "
                       f"{s['central_bytes_a_frame'] / 1024:.0f} KB a frame")
        out.append("")
    return "\n".join(out) + "\n"


def verify_traces():
    _init_light = load_module("shadowsim2_v", SIM2_PY)
    folder = _init_light.TRACE_DIR
    sums = {}
    for ln in (folder / "MD5SUMS").read_text().splitlines():
        h, _, n = ln.partition("  ")
        sums[n.strip()] = h
    for key in TITLES:
        n = _init_light.TRACES[key]
        if sums.get(n) != md5(folder / n):
            raise SystemExit(f"predict_p2: {folder / n} does not match its MD5SUMS - not run")
    return {n: sums[n] for n in sums}


def main(argv):
    tr = verify_traces()
    p = compute()
    p["traces_md5"] = tr
    j = json.dumps(p, indent=1, sort_keys=True) + "\n"
    t = text_of(p)
    out = HERE / "results"
    if argv[1:] == ["--check"]:
        bad = [f for f, v in (("predictions.json", j), ("predictions.txt", t))
               if not (out / f).is_file() or (out / f).read_text() != v]
        print("predictions: " + ("current" if not bad else "DIFFERENT: " + ", ".join(bad)))
        return 1 if bad else 0
    out.mkdir(exist_ok=True)
    (out / "predictions.json").write_text(j)
    (out / "predictions.txt").write_text(t)
    print(t, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
