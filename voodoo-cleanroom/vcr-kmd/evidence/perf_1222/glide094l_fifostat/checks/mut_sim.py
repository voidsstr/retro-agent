"""Mutation check of tests/python/test_fifosim.py (clean-room lane, perf_1222/glide094l_fifostat):
plant a fault in a temporary copy of fifosim.py, run the tests against it (FIFOSIM_PATH), expect a
failure. Host only.

    python3 checks/mut_sim.py     (output: checks/mut_sim.txt)
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]   # checks/ -> glide094l_fifostat -> perf_1222 -> evidence -> vcr-kmd -> voodoo-cleanroom -> repo
SIM = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/fifosim.py"
TEST = ROOT / "tests/python/test_fifosim.py"

MUTS = [
    ("today: no lead term", "        e = max(s + I, Tp - P.L / P.R)", "        e = max(s + I, Tp)"),
    ("today: bus never advanced", "                T = Tp      #", "                T = T      #"),
    ("today: reads never clamp", "                if T > it[1]:", "                if False:"),
    ("today: noend bytes ignored", "                    T = max(T, s) + B / P.R\n                    noend_bytes += B",
     "                    noend_bytes += B"),
    ("push: lead ignored", "    excess = Q + n - P.L", "    excess = Q + n"),
    ("push: copy not charged", "    t_copy = n / P.C", "    t_copy = 0.0"),
    ("b: backlog never drains", "                st[\"Q\"] = max(0.0, st[\"Q\"] - P.R * (tb - st[\"tq\"]))", "                pass"),
    ("b: stall not removed", "                    st[\"off\"] -= gone", "                    pass"),
    ("b: slice ignored", "                n = min(P.slice, st[\"pending\"], max(0.0, P.L - st[\"Q\"]))",
     "                n = min(st[\"pending\"], max(0.0, P.L - st[\"Q\"]))"),
    ("b: trickle ignores the backlog", "                n = min(P.slice, st[\"pending\"], max(0.0, P.L - st[\"Q\"]))",
     "                n = min(P.slice, st[\"pending\"])"),
    ("b: noend bytes dropped", "                st[\"pending\"] += B\n            elif", "                st[\"pending\"] += 0 if noend else B\n            elif"),
    ("b: bookkeeping free", "                acc[\"book\"] += P.trickle", "                acc[\"book\"] += 0"),
    ("b: no drain at event end", "            elif it[0] in (\"es\", \"ee\"):", "            elif it[0] == \"es\":"),
    ("b: offset reset each frame", "        off0 = st[\"off\"]", "        st[\"off\"] = 0.0\n        st[\"tq\"] = float(row[\"t0\"])\n        off0 = st[\"off\"]"),
    ("items: swap read at start", "            out.append((ts + a, 0, (\"r\", ts + a)))", "            out.append((ts, 0, (\"r\", ts)))"),
    ("items: noidle lock is a read", "            if not (a & GR_LFB_NOIDLE):", "            if True:"),
    ("fit: no gap criterion", "                    and s - prev_end >= drain):", "                    ):"),
    ("fit: no size criterion", "if (not noend and prev_end is not None and not prev_noend and a <= P.L",
     "if (not noend and prev_end is not None and not prev_noend"),
    ("selfcheck: always pass", "    res[\"verdict\"] = \"FAIL\" if res[\"failed_on\"] else \"PASS\"", "    res[\"verdict\"] = \"PASS\""),
    ("selfcheck: no nothing-to-check", "    if meas < 0.01 * cyc:", "    if False:"),
    ("usable: WRITE frames kept", "    if m & M_WRITE:", "    if False:"),
    ("usable: dropped records kept", "    if row[\"rec_dropped\"]:", "    if False:"),
    ("usable: event cap ignored", "    if row[\"ev_dropped\"]:", "    if False:"),
    ("parse: no length check", "        if len(data) != want:", "        if len(data) < want:"),
    ("parse: file table skipped", "        o += h[\"nfiles\"] * FILE_BYTES\n", ""),
    ("parse: row fields shifted", "            r = dict(zip(ROW_FIELDS, v[:22]))", "            r = dict(zip(ROW_FIELDS, v[1:23]))"),
    ("parse: tsc as u32", "(\"tsc_hz\", 72, \"<Q\")", "(\"tsc_hz\", 72, \"<I\")"),
    ("parse: no magic check", "        if data[:8] != MAGIC:", "        if False:"),
    ("main: FAIL exits 0", "    return 1 if summ[\"selfcheck\"][\"verdict\"] == \"FAIL\" else 0", "    return 0"),
    ("analyse: b verified always", "            \"verified\": chk[\"verdict\"] in (\"PASS\",)}", "            \"verified\": True}"),
    # the review's findings (094l): the jitter bias, the per-frame check, the numbering, the build
    ("today: the positive half only (the reviewed reading)", "sm, sx = e - (s + I), d - I - delta",
     "sm, sx = e - (s + I), max(0.0, d - I)"),
    ("today: the clean offset ignored", "sm, sx = e - (s + I), d - I - delta", "sm, sx = e - (s + I), d - I"),
    ("fit: no clean offset", "    delta = sum(d - (a + c * b) for b, d in pts) / len(pts)", "    delta = 0.0"),
    ("b: the removed stall clamped (the reviewed reading)", "                    gone = d - (a + c * B) - delta",
     "                    gone = max(0.0, d - (a + c * B))"),
    ("b: the clean offset ignored", "                    gone = d - (a + c * B) - delta",
     "                    gone = d - (a + c * B)"),
    ("analyse: (b) without the clean offset", "        bres[sl] = model_b(trace, rows, Pb, (a, c, delta))",
     "        bres[sl] = model_b(trace, rows, Pb, (a, c))"),
    ("analyse: today without the clean offset", "    today = model_today(trace, rows, P, (a, c, delta))",
     "    today = model_today(trace, rows, P, (a, c))"),
    ("selfcheck: the frames not judged", "    if res[\"frame_err\"] > frame_tol:\n        res[\"failed_on\"].append(\"frames\")\n", ""),
    ("selfcheck: the total not judged", "    if res[\"rel_err\"] > tol:\n        res[\"failed_on\"].append(\"total\")\n", ""),
    ("selfcheck: frame_tol defaults to tol", "    frame_tol = 2.0 * tol if frame_tol is None else frame_tol",
     "    frame_tol = tol if frame_tol is None else frame_tol"),
    ("selfcheck: r judged (frames that are alike fail)", "    res[\"verdict\"] = \"FAIL\" if res[\"failed_on\"] else \"PASS\"",
     "    res[\"verdict\"] = \"FAIL\" if res[\"failed_on\"] or (res[\"r\"] is not None and res[\"r\"] < 0.5) else \"PASS\""),
    ("main: --frame-tol not passed", "        summ, today, bres = analyse(tr, P, slices, a.tol, a.fit, a.frame_tol)",
     "        summ, today, bres = analyse(tr, P, slices, a.tol, a.fit)"),
    ("parse: frames seen not checked", "        if h[\"frames_seen\"] != h[\"rows\"] + h[\"frames_lost\"]:", "        if False:"),
    ("parse: the partial row numbered by its index", "            self.rows[-1][\"frame\"] = h[\"frames_seen\"] - 1",
     "            pass"),
    ("analyse: any 094l build accepted", "\"build_ok\": h[\"build\"] == BUILD_C,",
     "\"build_ok\": h[\"build\"].startswith(BUILD_PREFIX),"),
    ("report: the hooks said to leave the stalls", "taken out of the frame times; the stalls are still the traced timeline",
     "taken out of the frame times"),
    ("analyse: hooks not subtracted", "    meas_frame = sum(r[\"cycles\"] for r in rows) - hook * hooks", "    meas_frame = sum(r[\"cycles\"] for r in rows)"),
]

src = SIM.read_text()
ok = True
for name, old, new in MUTS:
    if src.count(old) != 1:
        print(f"SETUP {name}: pattern found {src.count(old)} times"); ok = False; continue
    d = Path(tempfile.mkdtemp(prefix="fifosim_mut_"))
    m = d / "fifosim.py"
    m.write_text(src.replace(old, new))
    env = dict(os.environ, FIFOSIM_PATH=str(m))
    r = subprocess.run([sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "-q", "-x"],
                       capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=600)
    shutil.rmtree(d, ignore_errors=True)
    failed = [l for l in r.stdout.splitlines() if l.startswith("FAILED")]
    if r.returncode != 0 and failed:
        print(f"KILLED {name}: {failed[0].split('::')[-1][:90]}")
    elif r.returncode != 0:
        print(f"KILLED? {name}: rc {r.returncode} {r.stdout[-300:]}")
    else:
        print(f"SURVIVED {name}"); ok = False
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED")
