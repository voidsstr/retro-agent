"""Mutation check for nv10_wine.sh's checker (the Python it embeds, extracted byte for byte to
nv10_check.py): each mutant is a copy of the final run's text outputs with one plausible
regression written into one file; the checker must answer FAIL (exit 1) for each. The review
round (2026-12-22) re-ran W1-W18 on the rebuilt DLL's run (3451e92b, nv10_wine_v3) and added
W19-W24 for what the review's fixes made the probe check."""
import os, re, shutil, subprocess, sys
S = "/tmp/claude-1000/s/853737761776/scratchpad"
SRC = f"{S}/nv10_wine_v3"
CHK = f"{S}/nv10_check.py"
MD5 = "3451e92b4f4d5f73b2e266a05eb8fe4d"
OUT = sys.argv[1]

def sub(name, pat, rep, count=1, flags=re.M):
    def f(d):
        p = os.path.join(d, name)
        t = open(p, encoding="latin-1").read()
        n = len(re.findall(pat, t, flags))
        assert n >= count, f"{name}: {pat!r} found {n} times"
        open(p, "w", encoding="latin-1").write(re.sub(pat, rep, t, count=count, flags=flags))
    return f

M = [
 ("W1 the extension advertised with the switch unset", sub("u.out", r"^(EXTSTR .*)$", r"\1 GL_NV_register_combiners")),
 ("W2 the unset string differs from 0.1.105's by one byte", sub("u.out", r"^(EXTSTR .*)GL_NV_blend_square", r"\1GL_NV_blend_squarE")),
 ("W3 one DOOM 3 pass raises an error", sub("f.out", r"^SEQ B P4 bump\.H err=0$", "SEQ B P4 bump.H err=502")),
 ("W4 one probe CHECK fails", sub("f.out", r"^(CHECK num\.f=2) ok ", r"\1 FAIL ")),
 ("W5 an entry point accepted while not advertised", sub("fo.out", r"^NVOFF glCombinerInputNV err=502 wrote=0$", "NVOFF glCombinerInputNV err=0 wrote=0")),
 ("W6 a getter writes while not advertised", sub("fc.out", r"^NVOFF glGetFinalCombinerInputParameterivNV err=502 wrote=0$", "NVOFF glGetFinalCombinerInputParameterivNV err=502 wrote=1")),
 ("W7 glEnable accepted with the switch unset", sub("u.out", r"^SAFE enable=500 ", "SAFE enable=0 ")),
 ("W8 an alpha pass drawn with source alpha from the vertex", sub("f.dump", r"\[37/0 0 0 0 0 0 0 0 0 0 0\]", "[37/0 8 1 0 0 0 1 0 0 0 0]")),
 ("W9 an unset draw differs from 0.1.105's", sub("u.dump", r"^(draw 5: .*)\[800/7 0\]$", r"\1[800/7 1]")),
 ("W10 0.1.105's log carries an nv10 line", sub("r.icdlog", r"\A", "nv10: mode 0, scope x\n")),
 ("W11 the unset log gains a line", sub("u.icdlog", r"\Z", "nv10 something new\nan extra line\n", flags=0)),
 ("W12 the totals count one dropped draw less", sub("f.icdlog", r"8 draw\(s\) dropped", "7 draw(s) dropped")),
 ("W13 a mode draws differently from flat", sub("nfold.dump", r"^(draw 600: .*)\[800/7 1\]", r"\1[800/7 0]")),
 ("W14 a name fails to resolve", sub("u.out", r"^PROCS 13/13$", "PROCS 12/13")),
 ("W15 out of scope says advertised", sub("fo.icdlog", r"not advertised \(out of scope\)", "ADVERTISED")),
 ("W16 a run that did not finish", sub("f.out", r"^DONE\s*$", "")),
 ("W17 the phase-A draws of an advertised mode differ from unset", sub("f.dump", r"^(draw 3: .*)\[36/0 9 1 0 0 0 1 0 0 0 0\]", r"\1[36/0 9 1 0 0 0 1 0 0 0 1]")),
 ("W18 a dropped pass draws", sub("f.out", r"^(STEP 18 B P5 specular .* draws=)601$", r"\g<1>602")),
 ("W19 (review F1) a new context reads the colour-sum clamp FALSE - bfda3c6's SAFE line", sub("f.out", r"^(SAFE .* clamp=)1/0 ", r"\g<1>0/0 ")),
 ("W20 (review F1) one mode starts the clamp FALSE", sub("nratio.out", r"^(SAFE .* clamp=)1/0 ", r"\g<1>0/0 ")),
 ("W21 (review F2) the TEXTURE_BIT-alone pop check missing (its CHECKS line still says 64)", sub("f.out", r"^CHECK pop texture only ok .*\n", "")),
 ("W22 (review F3) a G pseudo-register error check missing (its CHECKS line still says 64)", sub("f.out", r"^CHECK final G e_times_f blue ok .*\n", "")),
 ("W23 (rounding) 0.49999997 accepted - bfda3c6's answer", sub("f.out", r"^CHECK num\.f=0\.49999997 INVALID_VALUE ok err=501 want=501$", "CHECK num.f=0.49999997 INVALID_VALUE FAIL err=0 want=501")),
 ("W24 (review F5) the dots read back as given", sub("f.out", r"^CHECK out dots and mux read 1 ok 1 1 1$", "CHECK out dots and mux read 1 FAIL 7 7 7")),
]
log, killed = [], 0
base = subprocess.run([sys.executable, "-I", CHK, SRC, MD5], capture_output=True, text=True)
log.append(f"unmutated: rc {base.returncode}, {base.stdout.strip().splitlines()[-1]}")
assert base.returncode == 0
for name, f in M:
    d = os.path.join(OUT, name.split()[0])
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("*.dll", "*.exe"))
    try:
        f(d)
    except AssertionError as e:
        log.append(f"{name}: SETUP ERROR {e}")
        continue
    r = subprocess.run([sys.executable, "-I", CHK, d, MD5], capture_output=True, text=True)
    fails = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("FAIL")]
    ok = r.returncode != 0 and "RESULT: FAIL" in r.stdout
    killed += ok
    log.append(f"{name}: {'KILLED' if ok else 'SURVIVED'} (rc {r.returncode}; {fails[0][:150] if fails else '-'})")
log.append(f"TOTAL {len(M)} mutants, {killed} killed")
print("\n".join(log))
