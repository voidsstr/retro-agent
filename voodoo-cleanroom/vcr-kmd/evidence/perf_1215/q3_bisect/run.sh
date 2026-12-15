#!/bin/bash
# Quake III 1024x768x32 cfg 5 vsync-off: where did October's 104.2 go? (all-ours 0.1.76 + Glide
# 2df2f969 then; 0.1.86 + 104fa84 now). Game-local DLL swaps only; system32 untouched.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/q3_bisect
MAIN=/home/voidsstr/development/retro-agent/voodoo-cleanroom/out
V=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out
ICD86=$V/opengl32_retail_v0.1.86.dll; ICD76=$MAIN/opengl32_retail.dll
GL_SEP=$MAIN/glide3x_h5.dll           # 2df2f969, the Sept/Oct all-ours Glide
b() { python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --resolutions 1024x768 --depths 32 \
      --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@"; }
V56K_CLEANROOM_ICD=$ICD86 b --titles quake3:retrogl --outdir $E/X0a_icd86_gl104fa84 > $E/X0a.log 2>&1; grep -h -- "-> " $E/X0a.log | sed 's/^/X0a icd86+104fa84 /'
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$ICD76 b --titles quake3:retrogl --outdir $E/X1_icd76_gl104fa84 > $E/X1.log 2>&1; grep -h -- "-> " $E/X1.log | sed 's/^/X1  icd76+104fa84 /'
V56K_CLEANROOM_ICD=$ICD86 V56K_CLEANROOM_GLIDE=$GL_SEP b --titles quake3:allours --outdir $E/X2_icd86_gl2df2 > $E/X2.log 2>&1; grep -h -- "-> " $E/X2.log | sed 's/^/X2  icd86+2df2f969 /'
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$ICD76 V56K_CLEANROOM_GLIDE=$GL_SEP b --titles quake3:allours --outdir $E/X3_icd76_gl2df2 > $E/X3.log 2>&1; grep -h -- "-> " $E/X3.log | sed 's/^/X3  icd76+2df2f969 /'
V56K_CLEANROOM_ICD=$ICD86 b --titles quake3:retrogl --outdir $E/X0b_icd86_gl104fa84 > $E/X0b.log 2>&1; grep -h -- "-> " $E/X0b.log | sed 's/^/X0b icd86+104fa84 /'
