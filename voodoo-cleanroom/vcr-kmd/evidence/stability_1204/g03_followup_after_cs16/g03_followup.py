#!/usr/bin/env python3
"""G03 follow-up, run while the campaign is PAUSED right after a postgl_d3d_* probe
that failed with a CLEAN FIFO. Order: fullscreen probe (mode set, no reset) ->
[only if that fails: vcrctl reset-engine -> fullscreen probe] -> windowed probe.
vcrctl fifo before/after each. Everything is written to <out>/; nothing is
launched while a title runs (the runner is paused between steps)."""
import asyncio, json, subprocess, sys, time
from pathlib import Path
ROOT = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
sys.path.insert(0, str(ROOT))
from client.retro_protocol import RetroConnection
HOST = '192.168.1.124'
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
PROBE = ['python3', 'voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/onbox/d3dprobe_paced.py', HOST, 'render']
LOG = OUT / 'followup.log'

def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')

async def agent(cmd, t=90):
    c = RetroConnection(HOST, 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    try:
        st, d = await c.send_command(cmd, timeout=t)
        return st, d.decode(errors='replace')
    finally:
        await c.close()

def probe(name, extra):
    with open(OUT / f'{name}.log', 'w') as f:
        rc = subprocess.run(PROBE + extra + ['-v'], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, timeout=600).returncode
    res = None
    for line in open(OUT / f'{name}.log', errors='replace'):
        if line.startswith('RESULT '):
            res = json.loads(line[7:])
    fails = [f"{c['test']}@{c['at']}" for c in (res or {}).get('checks', []) if not c.get('ok')]
    summary = f"{name}: rc={rc} window={(res or {}).get('window')} pass={(res or {}).get('pass')} fail={(res or {}).get('fail')}"
    log(summary + (f" fails={fails}" if fails else ''))
    return rc, res

async def fifo(tag):
    st, d = await agent(r'EXEC C:\vcr\vcrctl.exe fifo', 60)
    (OUT / f'fifo_{tag}.txt').write_text(d)
    log(f"fifo {tag}: " + ' '.join(d.split())[:260])

async def main():
    st, d = await agent('PROCLIST')
    names = sorted({(p.get('name') or '').lower() for p in (json.loads(d) if d.strip().startswith('[') else json.loads(d).get('processes', []))})
    log('PROCLIST: ' + ', '.join(n for n in names if n.endswith('.exe'))[:600])
    await fifo('0_start')
    rc, r1 = probe('1_full_1024x768x32', ['--full', '--res', '1024x768', '--bpp', '32'])
    await fifo('1_after_full')
    if rc != 0 or (r1 and r1.get('fail')):
        log('the mode set did NOT cure it -> vcrctl reset-engine, then the same fullscreen probe')
        st, d = await agent(r'EXEC C:\vcr\vcrctl.exe reset-engine', 60)
        (OUT / '2_reset_engine.txt').write_text(d)
        log('reset-engine: ' + ' '.join(d.split())[:300])
        await fifo('2_after_reset')
        probe('3_full_after_reset', ['--full', '--res', '1024x768', '--bpp', '32'])
        await fifo('3_after_full2')
    else:
        log('the fullscreen probe (with its mode set) PASSED: a mode set cured it')
    probe('4_windowed', [])
    await fifo('4_end')
    log('done')

asyncio.run(main())
