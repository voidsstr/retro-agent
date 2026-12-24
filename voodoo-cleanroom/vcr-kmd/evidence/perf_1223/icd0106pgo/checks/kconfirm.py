#!/usr/bin/env python3
"""kconfirm.py - why pgosum.py calls B FASTER only beyond K_CONFIRM x A's spread (ICD 0.1.106 PGO step,
clean-room lane, the review of 2026-12-23). Host only, pure Python, seeded: the same numbers every run.

    python3 -B checks/kconfirm.py [--n 200000] [--seed 1] [--json <file>]

The question: when B IS A (no gain at all), how often does a rule still call B faster? The step has two
layouts (checks/mkcells.py):
  4-run titles (Quake II/III, RtCW, Counter-Strike): A a1 a2 | B b1 b2 b3 b4 | A a3 a4   (three rounds)
  2-run titles (DOOM 3, TSE):                       A a1    | B b1 b2       | A a2
Noise: every run = its round's effect (normal, sd sr) + its own noise (normal, sd se). A's spread =
max(A) - min(A) (pgosum's floor, the title's resolution, only makes the spread wider: it is left out).
The rules, gap = mean(B) - mean(A):
  1x         gap > spread                        the step's FASTER before the review
  K          gap > K_CONFIRM x spread
  confirm    gap > K_CONFIRM x spread and min(B) > max(A)    the step's FASTER now ("CONFIRMED")
Closed forms (normal noise), printed beside the simulation:
  2-run layout, no round effect: gap / range = Cauchy / sqrt(2)          P(1x) = 1/2 - atan(sqrt 2)/pi
  worst case (one run a round, or every run of a round equal, e.g. sr >> se): gap / range =
  sqrt(1.5) / sqrt(2) x Cauchy (gap and range are independent normals of variance 1.5 and 2 run-variances),
  so P(gap > K range) = 1/2 - atan(K sqrt(2) / sqrt(1.5)) / pi, and K_CONFIRM = sqrt(1.5) / (sqrt(2)
  tan(0.05 pi)) = 5.468 makes it exactly 5 %. In the 4-run layout the run-level range is never smaller
  than the range of the two A rounds' means, so the same K is at least as strict there.
The power (a REAL gain of g run-sd): how often the confirm rule then says FASTER.
Exit 0 when every simulated false-confirm rate is at most 5 % plus 3 Monte Carlo sd.
"""
import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GATE))
from pgosum import K_CONFIRM  # noqa: E402  (the step's own constant, not a copy)

LAYOUTS = {"4-run": (2, 4, 2), "2-run": (1, 2, 1)}          # (A runs in round 1, B runs, A runs in round 3)
NOISE = ((0.0, 1.0), (0.5, 1.0), (1.0, 1.0), (2.0, 1.0), (1.0, 0.001))   # (sr, se)
GAINS = (1.0, 2.0, 4.0, 8.0)                                  # in run sd (se = 1, sr = 0)


def closed_k():
    return math.sqrt(1.5) / (math.sqrt(2) * math.tan(0.05 * math.pi))


def p_cauchy_above(x, scale):
    """P(scale x Cauchy > x)"""
    return 0.5 - math.atan(x / scale) / math.pi


def trial(rnd, layout, sr, se, gain=0.0):
    n1, nb, n3 = layout
    r1, rb, r3 = rnd.gauss(0, sr), rnd.gauss(0, sr), rnd.gauss(0, sr)
    a = [r1 + rnd.gauss(0, se) for _ in range(n1)] + [r3 + rnd.gauss(0, se) for _ in range(n3)]
    b = [rb + gain + rnd.gauss(0, se) for _ in range(nb)]
    return a, b


def rates(rnd, layout, sr, se, n, gain=0.0, k=K_CONFIRM):
    c1 = ck = cc = 0
    for _ in range(n):
        a, b = trial(rnd, layout, sr, se, gain)
        spread = max(a) - min(a)
        gap = statistics.fmean(b) - statistics.fmean(a)
        c1 += gap > spread
        if gap > k * spread:
            ck += 1
            cc += min(b) > max(a)
    return c1 / n, ck / n, cc / n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=200_000, help="trials per row (default 200000)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    rnd = random.Random(a.seed)
    out = {"k_confirm": K_CONFIRM, "k_closed": closed_k(), "n": a.n, "seed": a.seed, "false": [], "power": []}
    print(f"K_CONFIRM (pgosum.py) {K_CONFIRM:.4f}; closed form sqrt(1.5)/(sqrt(2) tan(0.05 pi)) {closed_k():.4f}")
    worst = math.sqrt(1.5) / math.sqrt(2)
    print(f"closed forms: 2-run, no round effect: P(1x) {p_cauchy_above(1, 1 / math.sqrt(2)):.4f}, P(K)"
          f" {p_cauchy_above(K_CONFIRM, 1 / math.sqrt(2)):.4f}; worst case: P(1x) {p_cauchy_above(1, worst):.4f},"
          f" P(K) {p_cauchy_above(K_CONFIRM, worst):.4f}")
    print(f"\nB IS A - how often each rule says FASTER ({a.n} trials a row, seed {a.seed}):")
    print("  layout  round sd  run sd     1x       K   confirm")
    sd = math.sqrt(0.05 * 0.95 / a.n)
    ok = True
    for name, layout in LAYOUTS.items():
        for sr, se in NOISE:
            p1, pk, pc = rates(rnd, layout, sr, se, a.n)
            out["false"].append({"layout": name, "sr": sr, "se": se, "p_1x": p1, "p_k": pk, "p_confirm": pc})
            flag = "" if pc <= 0.05 + 3 * sd else "   !!! above 5 %"
            ok = ok and not flag
            print(f"  {name:6s}  {sr:8.3f}  {se:6.3f}  {p1:6.3f}  {pk:6.3f}  {pc:8.3f}{flag}")
    print(f"\nA REAL gain (round sd 0, run sd 1) - how often the confirm rule says FASTER ({a.n // 4} trials a row):")
    print("  layout  " + "  ".join(f"gain {g:3.1f} sd" for g in GAINS))
    for name, layout in LAYOUTS.items():
        row = [rates(rnd, layout, 0.0, 1.0, a.n // 4, gain=g)[2] for g in GAINS]
        out["power"].append({"layout": name, "gains": list(GAINS), "p_confirm": row})
        print(f"  {name:6s}  " + "  ".join(f"{p:11.3f}" for p in row))
    print("\nKCONFIRM " + ("OK: every false-confirm rate is at most 5 % (+3 Monte Carlo sd)" if ok else
                           "FAILED: a false-confirm rate is above 5 %"))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
