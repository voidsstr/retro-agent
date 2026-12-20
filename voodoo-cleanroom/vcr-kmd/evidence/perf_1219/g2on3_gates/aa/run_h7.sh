#!/bin/bash
# Queue H7 (clean-room lane): g2on3 (system32 glide2x.dll 2902ff25) under plain multi-chip AA on .124.
# Three rounds of v56k_aa_round.py, ONE AA setting per clean safe-reboot boot (2x = cfg 6, 4x = 7,
# 8x = 8). SliAA is armed and disarmed with cfg 5 by the round itself. Cells: a warm-up, then UT 436
# GlideDrv 1024x768x16 twice (UTbench.dem; F9 timedemo, F10 Exit, console exit as the fallback), then
# a fourth cell that takes the engine's own screenshot (--engine-shot: F11=Shot 25 s in, through
# Glide's LFB read, which our h5 Glide allows under AA only with RETRO_GLIDE_AA_LFB_READ=1).
# No --aaf, and no v56k_shots/fbshot: v56k_shots has no UT route, and no fbshot may read under live
# AA. Stops at the first round that does not end cleanly, which leaves the box at cfg 5.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/g2on3_gates/aa
echo "start $(date +%H:%M:%S)"
python3 - <<'PY' || { echo "!!! system32 glide2x is not g2on3 2902ff25 - not running"; exit 1; }
import asyncio, hashlib, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\glide2x.dll')).hexdigest()
    await c.close(); print('system32 glide2x', h); sys.exit(0 if h.startswith('2902ff25') else 1)
asyncio.run(m())
PY
for cfg in 6 7 8; do
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $cfg --no-shots \
    --cells-file $E/cells_h7.json --outdir $E/round_cfg$cfg > $E/round_cfg$cfg.log 2>&1
  rc=$?
  grep -hE "\] +\[|STOP|REFUSED|WEDGE|Traceback|wrong-" $E/round_cfg$cfg.log | head -12
  if [ $rc -ne 0 ]; then echo "!!! cfg $cfg round rc=$rc - stopping here"; break; fi
done
for f in $(find $E -name 'ut99-glide*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$E/}" "$(grep -a -o 'Found Glide: [^\r]*' "$f" | tail -1)" \
    "$(grep -a -o '[0-9]* frames rendered in [0-9.]* seconds[^\r]*' "$f" | sort -t' ' -k1,1n | tail -1)"
done
echo "done $(date +%H:%M:%S)"
