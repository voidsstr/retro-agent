"""census_run.py's step 8 again, alone: its d3dprobe step found no out/d3dprobe.exe in the worktree."""
import asyncio, json, subprocess, sys, time
from pathlib import Path
W = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/census-g49')
CS = W / 'voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs'
sys.path.insert(0, str(CS))
import census_run as cr
out = CS / 'census' / 'probe_rerun'
out.mkdir(parents=True, exist_ok=True)
async def main():
    if cr.box_free() != 0:
        print('not free'); return 1
    rc, txt = cr.sh([sys.executable, 'scripts/fleet/deployhold.py', 'show'], 30)
    if cr.IP in txt:
        print('held:', txt); return 1
    cr.sh([sys.executable, 'scripts/fleet/deployhold.py', 'hold', cr.IP, '60',
           'census_run probe rerun: d3dprobe render + ring read (operator: unattended OK)'], 30)
    s = {'t_start': time.strftime('%Y-%m-%d %H:%M:%S')}
    try:
        s['vcrdd'] = (await cr.box_md5(cr.VCRDD))[0]
        s['vcrmp'] = (await cr.box_md5(cr.VCRMP))[0]
        cr.still_free('d3dprobe_run.py render')
        rc, pr = cr.sh([sys.executable, '-u', 'voodoo-cleanroom/vcr-kmd/tools/d3dprobe_run.py', cr.IP, 'render'], 1800)
        (out / 'd3dprobe_render.txt').write_text(pr)
        s['d3dprobe_rc'] = rc
        dp = await cr.fetch_ring(out, 'probe')
        (out / 'census_probe.txt').write_text('\n'.join(dp) + '\n')
        s['census_lines'] = len(dp)
    except Exception as e:
        s['error'] = f'{type(e).__name__}: {e}'
    finally:
        cr.sh([sys.executable, 'scripts/fleet/deployhold.py', 'release', cr.IP], 30)
        s['t_end'] = time.strftime('%Y-%m-%d %H:%M:%S')
        (out / 'summary.json').write_text(json.dumps(s, indent=1))
        print(json.dumps(s))
import os; os.chdir(W)
asyncio.run(main())
