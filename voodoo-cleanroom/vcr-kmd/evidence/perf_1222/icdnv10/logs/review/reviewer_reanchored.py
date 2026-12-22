#!/usr/bin/env python3
"""The reviewer's two mutants whose anchors the fixes removed (R1: the clamp's initial value; R12:
the rounding of a float NUM_GENERAL_COMBINERS_NV), re-anchored on the fixed pin with the same
intent, built and run exactly as the reviewer's run_mutants.py does."""
import os, shutil, subprocess, sys
ROOT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
NAT = ROOT + "/tests/native"
OUT = sys.argv[1]
PIN = open(NAT + "/fxnv10_pin.h").read()
TEST = open(NAT + "/test_icd_nv10_state.c").read()
ROUND_BODY = """   n = (int) v;                 /* towards zero */
   if (v >= 0.0f) {
      if (v - (float) n >= 0.5f)
         n++;
   }
   else if ((float) n - v >= 0.5f)
      n--;
   return n;
"""
MUTANTS = [
 ("R1' init: colour-sum clamp FALSE (R1 inverted: the reviewed value, now the bug)",
  "   s->colorSumClamp = 1u;\n", "   s->colorSumClamp = 0u;\n"),
 ("R12' NUM_GENERAL: float form truncates (2.5 -> 2 accepted)",
  ROUND_BODY, "   n = (int) v;                 /* towards zero */\n   return n;\n"),
]
def build_run(tag, pin):
    d = os.path.join(OUT, tag)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "fxnv10_pin.h"), "w").write(pin)
    open(os.path.join(d, "test_icd_nv10_state.c"), "w").write(TEST)
    exe = os.path.join(d, "t")
    b = subprocess.run([shutil.which("gcc"), "-std=c11", "-O0", "-g", "-Wall", "-I", NAT, "-I", NAT + "/stubs",
                        os.path.join(d, "test_icd_nv10_state.c"), "-lm", "-o", exe], capture_output=True, text=True)
    if b.returncode != 0:
        return "BUILD-FAIL", b.stderr[-400:]
    warn = b.stderr.count("warning:")
    r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
    fails = [ln.strip() for ln in (r.stdout + r.stderr).splitlines() if "FAIL" in ln or "fail" in ln.lower()][:6]
    return ("KILLED" if r.returncode != 0 else "SURVIVED") + (f" (warnings {warn})" if warn else ""), "\n      ".join(fails)
st, why = build_run("base", PIN)
print(f"base: {st}")
for i, (name, a, b) in enumerate(MUTANTS, 1):
    n = PIN.count(a)
    if n != 1:
        print(f"{name}: ANCHOR COUNT {n} - not applied")
        continue
    st, why = build_run(f"r{i:02d}", PIN.replace(a, b))
    print(f"{name}: {st}")
    if why:
        print("      " + why)
