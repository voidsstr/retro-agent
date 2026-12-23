"""Mutation check of the S3 review's new checks in tools/nv10s3_check.py (2026-12-23), on the output
of a passing Wine run (the official run of logs/s3fix/wine, NV10S3_RUN=201, whose dumps stay in
the scratch folder it ran in): each mutant is either a copy of the checker with one expectation
changed (K1-K8) or a copy of the run's output with one recorded fact changed (K9-K11), and must
FAIL - with a FAIL line naming what was changed. Every mutant runs on a copy of the run's folder
(the checker writes results.txt, eval_in.txt and eval_out.txt into the folder it reads). K0, the checker and the output as they are, must
PASS. This shows each new check reads the data it claims to: the clamped cubes' "at least 100"
(F1), section 4.2's model of the table and the iterated alpha (F1), the paletted P3's restore (F5)
and the reuse arms (F2).
Usage: python3 check_mutants_s3fix.py <wine output dir with its dumps> <scratch dir>"""
import os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CHECK = f"{WT}/voodoo-cleanroom/tools/nv10s3_check.py"
RUN, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
# (id, what, kind, file, old, new, the FAIL line must contain)
M = [
 ("K0", "control: the checker and the run as they are", None, None, None, None, None),
 ("K1", "the clamped cubes' bound raised over what the vertex mode gives (100 -> 250)", "check",
  None, "CLAMPLIM = 100.0", "CLAMPLIM = 250.0", "s3v.p2g"),
 ("K2", "section 4.2's model with the flat term floored at 16", "check", None,
  "    zf = max(32, z)\n", "    zf = max(16, z)\n", "not section 4.2's"),
 ("K3", "section 4.2's model with the ratio clamped at 1.5", "check", None,
  "        v = min(255, ((dn * 255 + zf) * m) >> 32) if vertex else dn",
  "        v = min(191, ((dn * 255 + zf) * m) >> 32) if vertex else dn", "not section 4.2's"),
 ("K4", "the normalisation cube's iterated alpha taken for the texel's z", "check", None,
  '                zv = z if cube != "norm" else int(', "                zv = z if True else int(",
  "is not the flat term"),
 ("K5", "the reuse arms' extension token expected to be another one", "check", None,
  'VBO = "GL_ARB_vertex_buffer_object"', 'VBO = "GL_ARB_vertex_program"', "plus GL_ARB_vertex_program alone"),
 ("K6", "the reuse arms expected to transform 2 keys, not 3", "check", None,
  "(nd, nd - 3, 3, 0, 0, 0)", "(nd, nd - 2, 2, 0, 0, 0)", "reuse totals"),
 ("K7", "the paletted P3 expected to send the global palette twice", "check", None,
  "!= [(3, spal_w)]:", "!= [(3, spal_w), (3, spal_w)]:", "o8_p3pal"),
 ("K8", "O9's moved P1 expected to download a table", "check", None,
  '"o9_p1m": 0,', '"o9_p1m": 1,', "o9_p1m"),
 ("K9", "one vertex-colour line of s3vr's Glide stream changed", "data", "s3vr.dump", None, None,
  "the recorder's dumps differ"),
 ("K10", "s3dr's reuse totals: one draw fewer reused", "data", "s3dr.icdlog",
  "52 draw(s) keyed: 49 reused", "52 draw(s) keyed: 48 reused", "reuse totals"),
 ("K11", "s3v's o8_p3pal: its palette download dropped from the stream", "data", "s3v.dump", None,
  None, "o8_p3pal"),
]


def run(i):
    mid, what, kind, f, old, new, want = i
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    chk, out = CHECK, os.path.join(d, "run")
    shutil.copytree(RUN, out, symlinks=True)
    if kind == "check":
        t = open(CHECK).read()
        n = t.count(old)
        if n != 1:
            return f"{mid} {what}: SETUP ERROR - pattern found {n} times in the checker"
        chk = os.path.join(d, "nv10s3_check.py")
        open(chk, "w").write(t.replace(old, new))
    elif kind == "data":
        p = os.path.join(out, f)
        t = open(p, encoding="latin-1").read()
        if mid == "K9":                       # a vertex line of a draw in the middle of the stream
            lines = t.split("\n")
            k = next(j for j in range(len(lines) // 2, len(lines)) if lines[j].startswith("v "))
            ws = lines[k].split()
            ws[1] = ws[1][:-1] + ("0" if ws[1][-1] != "0" else "1")
            old, new = lines[k], " ".join(ws)
        elif mid == "K11":                    # o8_p3pal's palette download removed: the p1-th
            p1 = int(re.search(r"^CASE o8_p3pal .* p1=(\d+) ", open(os.path.join(out, "s3v.out")).read(),
                               re.M).group(1))   # pal line of the stream (s3v.out's CASE line)
            lines = t.split("\n")
            k = [j for j, x in enumerate(lines) if x.startswith("pal ")][p1 - 1]
            old, new = "\n".join(lines[k - 1:k + 1]), lines[k - 1]
        n = t.count(old)
        if n < 1:
            return f"{mid} {what}: SETUP ERROR - pattern not found in {f}"
        open(p, "w", encoding="latin-1").write(t.replace(old, new, 1))
    r = subprocess.run([sys.executable, "-I", chk, out], capture_output=True, text=True, timeout=1800)
    fails = [ln.strip() for ln in r.stdout.splitlines() if re.match(r"\s*FAIL\b", ln)]
    passed = r.returncode == 0 and r.stdout.rstrip().endswith("RESULT: PASS")
    shutil.rmtree(d, ignore_errors=True)
    if mid == "K0":
        return f"{mid} {what}: {'PASSED as it must' if passed else 'FAILED - the control is broken'} (rc {r.returncode})"
    hit = [x for x in fails if want in x]
    v = ("KILLED" if not passed and hit else "KILLED, but no FAIL line names it" if not passed
         else "SURVIVED")
    return (f"{mid} {what}: {v} (rc {r.returncode}; {len(fails)} FAIL line(s); the one that names "
            f"it: {hit[0][:240] if hit else '-'})")


res = [run(m) for m in M]
print("\n".join(res))
k = sum(1 for r in res if ": KILLED (" in r)
print(f"TOTAL {len(M) - 1} mutants, {k} killed by a FAIL line naming them; control "
      + ("passed" if "PASSED as it must" in res[0] else "NOT passed"))
