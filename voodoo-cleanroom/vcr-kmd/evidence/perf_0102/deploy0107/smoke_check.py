#!/usr/bin/env python3
"""smoke_check.py - keep or roll back the deploy of ICD 0.1.107-pgo124h db0685a6 on .124
(perf_0102/deploy0107, clean-room lane, 2027-01-02). Written BEFORE the run; the rules below are the
decision, and the run does not change them.

The baseline is the 0.1.107 gate's A arm (0.1.106-pgo124h 5599d4d2, the ICD this deploy replaces; same
cells, same box, same clock, 2027-01-02 02:32-04:24; ../icd0107trilin/gatesum.txt): A1 and A2, one cell each.

FLOOR for a title is chosen by the texture mode its cell REALLY runs with:
  * *_MIPMAP_LINEAR (the dither applies): A mean x 0.90 - the gate's S2 band for the dither's cost
    (the cost measured before the decision was 1.5-8.6 %, perf_1219/trilin).
  * anything else (the default does not apply): A min x 0.99 - the gate's S1 rule.
  The mode is the row's own `texture_mode` column (what the engine logged it ran with: the bench pins
  Quake III and RtCW to GL_LINEAR_MIPMAP_NEAREST by +set). A row that logs none takes the archived value
  read off the box before the run (texmodes_before.txt: Quake II baseq2\\config.cfg
  gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"). No recorded mode at all: the trilinear floor is NOT
  assumed - the stricter non-trilinear floor applies.
  * TSE: A mean x 0.90 (the gate judged it under S2). UT99 Glide loads no ICD: A min x 0.97 (the gate's
    P6 drift band). Counter-Strike 1.6: no floor (its cells climb run after run).

KEEP (exit 0) only when ALL hold; any failing = ROLL BACK (exit 1):
  1. every cell of cells_smoke.json printed an fps line in the round log;
  2. every "_a1" cell of a title with a floor reads at least its floor;
  3. no row names an ICD other than db0685a6 or a Glide other than 1a9c053b (UT99: Glide only), and at
     least one row records each;
  4. every row's cpu_mhz (where recorded) >= 1950;
  5. the ICD log fetched after the round has at least one `trilinear: RETROGL_TRILINEAR=dither` line
     and no `trilinear: RETROGL_TRILINEAR=0` line and no `[unknown value` note.

  python3 smoke_check.py <round.log> <cells_smoke.json> <round outdir> <icdlog>
  python3 smoke_check.py --selftest
"""
import csv
import json
import re
import sys
from pathlib import Path

WANT_ICD = "db0685a67f7ca526e6b4404667665b00"      # 0.1.107-pgo124h
WANT_GLIDE = "1a9c053b882edd6bbd012b5e774d1a4d"    # h5 Glide 094k C
NO_ICD = ("ut",)
A = {"q2": (175.3, 175.2), "q3_16": (164.4, 164.6), "q3_32": (121.3, 123.1),
     "rt16": (102.8, 104.5), "tse": (54.3, 54.3), "ut": (65.5, 65.2)}
ARCHIVED = {"q2": "GL_LINEAR_MIPMAP_LINEAR"}        # texmodes_before.txt (rows log none for Quake II)
FIXED = {"tse": ("mean", 0.90), "ut": ("min", 0.97)}
MIN_MHZ = 1950
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
HEX = re.compile(r"^[0-9a-f]{32}$")


def floor_for(t, row_mode):
    """(floor, why) or (None, why) for a title, given its row's logged texture mode."""
    if t not in A:
        return None, "no floor"
    a = A[t]
    if t in FIXED:
        k, f = FIXED[t]
        base = sum(a) / len(a) if k == "mean" else min(a)
        return round(base * f, 1), f"A {k} x {f}"
    mode = (row_mode or "").strip() or ARCHIVED.get(t, "")
    src = "row" if (row_mode or "").strip() else ("archived cfg" if mode else "none recorded")
    if mode.upper().endswith("_MIPMAP_LINEAR"):
        return round(sum(a) / len(a) * 0.90, 1), f"{mode} ({src}): A mean x 0.90"
    return round(min(a) * 0.99, 1), f"{mode or 'no mode'} ({src}): A min x 0.99"


def last_row(path):
    try:
        rows = list(csv.DictReader(Path(path).open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def check_icdlog(text):
    bad = []
    if "trilinear: RETROGL_TRILINEAR=dither" not in text:
        bad.append("ICD log: no `trilinear: RETROGL_TRILINEAR=dither` line")
    if "trilinear: RETROGL_TRILINEAR=0" in text:
        bad.append("ICD log: a context ran with RETROGL_TRILINEAR=0")
    if "[unknown value" in text:
        bad.append("ICD log: an [unknown value note")
    return bad


def check(log_text, cells, rows, icdlog_text):
    want = [c[0] for c in cells]
    got = {}
    for ln in log_text.splitlines():
        m = LINE.search(ln)
        if m:
            got[m.group(3)] = float(m.group(7))
    bad, notes, floors = [], [], {}
    for lab in want:
        if lab not in got:
            bad.append(f"{lab}: no fps (the cell did not finish)")
    for lab in want:
        t, _, arm = lab.rpartition("_")
        row = rows.get(lab) or {}
        fl, why = floor_for(t, row.get("texture_mode"))
        floors[lab] = (fl, why)
        if arm == "a1" and fl is not None and lab in got and got[lab] < fl:
            bad.append(f"{lab}: {got[lab]} fps < floor {fl} ({why})")
    seen_icd = seen_glide = False
    for lab in want:
        row = rows.get(lab)
        t = lab.rpartition("_")[0]
        if row is None:
            notes.append(f"{lab}: no results.csv row")
            continue
        icd = (row.get("icd_md5") or "").strip().lower()
        gl = (row.get("glide3x_md5") or "").strip().lower()
        if t not in NO_ICD:
            if HEX.match(icd):
                if icd != WANT_ICD:
                    bad.append(f"{lab}: the row's ICD is {icd[:8]}, not the deployed {WANT_ICD[:8]}")
                else:
                    seen_icd = True
            else:
                notes.append(f"{lab}: the row records no ICD md5 ({icd or 'empty'})")
        if HEX.match(gl):
            if gl != WANT_GLIDE:
                bad.append(f"{lab}: the row's Glide is {gl[:8]}, not {WANT_GLIDE[:8]}")
            else:
                seen_glide = True
        else:
            notes.append(f"{lab}: the row records no glide3x md5 ({gl or 'empty'})")
        mhz = (row.get("cpu_mhz") or "").strip()
        if mhz:
            try:
                if float(mhz) < MIN_MHZ:
                    bad.append(f"{lab}: cpu_mhz {mhz} < {MIN_MHZ}")
            except ValueError:
                notes.append(f"{lab}: cpu_mhz unreadable ({mhz})")
    if not seen_icd:
        bad.append(f"no row of the round records the deployed ICD {WANT_ICD[:8]}")
    if not seen_glide:
        bad.append(f"no row of the round records the Glide {WANT_GLIDE[:8]}")
    bad += check_icdlog(icdlog_text)
    return got, bad, notes, floors


def selftest():
    cells = [["q2_warm"], ["q2_a1"], ["q3_16_a1"], ["cs_a1"], ["ut_a1"]]
    good = {"icd_md5": WANT_ICD, "glide3x_md5": WANT_GLIDE, "cpu_mhz": "2004", "texture_mode": ""}
    q3 = dict(good, texture_mode="GL_LINEAR_MIPMAP_NEAREST")
    rows = {"q2_warm": good, "q2_a1": good, "q3_16_a1": q3, "cs_a1": good, "ut_a1": dict(good, icd_md5="")}
    log = "\n".join(f"x] [1/5] {l} lane 1024x768x32 {f} fps" for l, f in
                    (("q2_warm", 160), ("q2_a1", 161.0), ("q3_16_a1", 163.0), ("cs_a1", 90), ("ut_a1", 65.4)))
    il = "trilinear: RETROGL_TRILINEAR=dither (fxtrilin.h) - ..."
    _, bad, _, fl = check(log, cells, rows, il)
    assert not bad, bad
    assert fl["q2_a1"][0] == 157.7 and fl["q3_16_a1"][0] == 162.8, fl
    # Quake II at the old S1 floor would fail; the trilinear floor keeps it
    assert floor_for("q2", "")[0] == 157.7 and floor_for("q2", "GL_LINEAR_MIPMAP_NEAREST")[0] == 173.4
    # a Quake III row that logged trilinear gets the trilinear floor
    assert floor_for("q3_16", "GL_LINEAR_MIPMAP_LINEAR")[0] == round(164.5 * 0.9, 1)
    # no mode recorded and none archived: the strict floor
    assert floor_for("rt16", "")[0] == 101.8
    # failures
    _, b, _, _ = check(log.replace("161.0 fps", "150.0 fps"), cells, rows, il); assert any("q2_a1" in x for x in b)
    _, b, _, _ = check(log, cells, dict(rows, q2_a1=dict(good, icd_md5="5599d4d24d7e7fbc561f6a105bb03372")), il)
    assert any("not the deployed" in x for x in b)
    _, b, _, _ = check(log, cells, rows, "trilinear: RETROGL_TRILINEAR=0 (fxtrilin.h)"); assert len(b) == 2
    _, b, _, _ = check(log, cells, dict(rows, q2_a1=dict(good, cpu_mhz="1503")), il); assert any("cpu_mhz" in x for x in b)
    _, b, _, _ = check(log.replace("q2_a1", "q2_zz"), cells, rows, il); assert any("no fps" in x for x in b)
    print("smoke_check.py selftest OK")
    return 0


def main(argv):
    if argv[1:] == ["--selftest"]:
        return selftest()
    log_text = open(argv[1], errors="replace").read()
    cells = json.load(open(argv[2]))
    outdir = Path(argv[3])
    icdlog = Path(argv[4]).read_text(errors="replace") if Path(argv[4]).exists() else ""
    rows = {c[0]: last_row(outdir / c[0] / "results.csv") for c in cells}
    got, bad, notes, floors = check(log_text, cells, rows, icdlog)
    print(f"  {'cell':12s} {'fps':>7s}  {'floor':>6s}  {'texture_mode (row)':26s} icd      glide3x  why")
    for lab in [c[0] for c in cells]:
        r = rows.get(lab) or {}
        fl, why = floors[lab]
        fls = f"{fl:6.1f}" if lab.endswith("_a1") and fl is not None else "     -"
        print(f"  {lab:12s} {str(got.get(lab, 'MISSING')):>7s}  {fls}  {(r.get('texture_mode') or '-')[:26]:26s} "
              f"{(r.get('icd_md5') or '-')[:8]:8s} {(r.get('glide3x_md5') or '-')[:8]:8s} {why if lab.endswith('_a1') else ''}")
    for n in notes:
        print("  note: " + n)
    if bad:
        print("SMOKE FAILED:")
        for b in bad:
            print("  " + b)
        return 1
    print(f"SMOKE OK: {sum(1 for c in cells if c[0] in got)} of {len(cells)} cells, every floor met, every row "
          f"the deployed ICD db0685a6 over Glide 1a9c053b, the ICD log shows the dither default")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
