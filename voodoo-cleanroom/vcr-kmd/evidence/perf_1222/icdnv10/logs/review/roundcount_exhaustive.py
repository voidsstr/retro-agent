"""fxnv_round_count (NUM_GENERAL_COMBINERS_NV given as a float) over ALL 2^32 float bit patterns:
the function at the review-fix commit and at the reviewed build tag, each against an exact
reference computed in double (the nearest integer, a half away from zero; -1 for NaN, infinity
and |v| >= 1000, the caller's 'reject'). Usage: python3 roundcount_exhaustive.py <scratch dir>"""
import os, subprocess, sys
FORK = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl"
H = "src/mesa/drivers/glide/fxnv10.h"
OLD, NEW = "bfda3c6", "cff1231"
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
def show(ref):
    return subprocess.run(["git", "-C", FORK, "show", f"{ref}:{H}"], capture_output=True, text=True, check=True).stdout
def fn(t, head):
    i = t.index(head); return t[i:t.index("\n}\n", i) + 3]
new, old = show(NEW), show(OLD)
src = "#include <stdio.h>\n#include <string.h>\n#include <math.h>\n#include <stdint.h>\n#define __inline inline\n"
src += fn(new, "static __inline unsigned int\nfxnv_fbits(float v)")
src += fn(new, "static __inline int\nfxnv_round_count(float v)").replace("fxnv_round_count", "rc_new")
src += fn(old, "static __inline int\nfxnv_round_count(float v)").replace("fxnv_round_count", "rc_old")
src += r'''
static int ref(float v)
{
   uint32_t u; memcpy(&u, &v, 4);
   if ((u & 0x7F800000u) == 0x7F800000u) return -1;
   if (v <= -1000.0f || v >= 1000.0f) return -1;
   { double d = (double) v, a = floor(fabs(d) + 0.5); return d >= 0 ? (int) a : -(int) a; }
}
int main(void)
{
   uint64_t b; long long n = 0, nbad = 0, obad = 0;
   for (b = 0; b <= 0xFFFFFFFFull; b++) {
      uint32_t u = (uint32_t) b; float v; int r, x, y;
      memcpy(&v, &u, 4);
      r = ref(v); x = rc_new(v); y = rc_old(v); n++;
      if (x != r) { if (nbad < 8) printf("new differs at %a: new %d exact %d\n", v, x, r); nbad++; }
      if (y != r) { if (obad < 8) printf("old differs at %a: old %d exact %d\n", v, y, r); obad++; }
   }
   printf("all %lld float bit patterns: new (" "%s" ") != exact %lld; old (" "%s" ") != exact %lld\n",
          n, NEWREF, nbad, OLDREF, obad);
   return nbad != 0 || obad != 2;
}
'''
c = os.path.join(out, "rc.c"); open(c, "w").write(src)
exe = os.path.join(out, "rc")
subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", f'-DNEWREF="{NEW}"', f'-DOLDREF="{OLD}"', c, "-lm", "-o", exe], check=True)
r = subprocess.run([exe], capture_output=True, text=True)
print(r.stdout, end="")
print("RESULT:", "PASS (new exact everywhere; old wrong at exactly 2 patterns)" if r.returncode == 0 else f"FAIL rc {r.returncode}")
