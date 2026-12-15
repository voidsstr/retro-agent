#!/usr/bin/env python3
r"""cpuacct.py <outdir> - where does the CPU go during a Quake III timedemo on .124?
typeperf (interrupt / DPC / privileged / user time, interrupts and context switches per s)
runs on the box across the run, and per-process CPU times are snapshotted before and after.
"""
import asyncio, json, re, subprocess, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection

CNT = ['\\Processor(_Total)\\% Interrupt Time', '\\Processor(_Total)\\% DPC Time',
       '\\Processor(_Total)\\% Privileged Time', '\\Processor(_Total)\\% User Time',
       '\\Processor(_Total)\\% Processor Time', '\\Processor(_Total)\\Interrupts/sec',
       '\\System\\Context Switches/sec', '\\System\\System Calls/sec']

async def text(c, s, t=60):
    st, d = await c.send_command(s, timeout=t)
    return d.decode('ascii', 'replace')

async def proctimes(c):
    t = await text(c, 'EXEC wmic path Win32_Process get Name,ProcessId,KernelModeTime,UserModeTime /format:csv', 90)
    out = {}
    for ln in t.splitlines():
        p = [x.strip() for x in ln.split(',')]
        if len(p) >= 5 and p[1].isdigit():
            node, kern, name, pid, user = p[0], int(p[1]), p[2], p[3], int(p[4])
            out[f'{name}:{pid}'] = (kern + user) / 1e7       # 100 ns units -> s
    return out

async def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=20)
    try:
        await text(c, r'EXEC cmd /c del /f /q C:\vcr\perf.csv 2>nul')
        args = ' '.join(f'"{x}"' for x in CNT)
        await text(c, rf'EXEC cmd /c start "" /min typeperf {args} -si 1 -sc 75 -o C:\vcr\perf.csv -y')
        before = await proctimes(c)
        t0 = time.time()
    finally:
        await c.close()
    r = subprocess.run([sys.executable, str(REPO / 'scripts/benchmarks/v56k_bench.py'), '--host', '192.168.1.124',
                        '--titles', 'quake3:retrogl', '--resolutions', '1024x768', '--depths', '32', '--configs', '5',
                        '--env', 'FX_GLIDE_SWAPINTERVAL=0', '--no-resume', '--outdir', str(out / 'q3')],
                       capture_output=True, text=True, cwd=REPO)
    (out / 'q3.log').write_text(r.stdout + r.stderr)
    fps = re.findall(r'-> ([\d.]+) fps', r.stdout)
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=20)
    try:
        after = await proctimes(c)
        el = time.time() - t0
        await asyncio.sleep(max(0, 80 - el))
        st, d = await c.send_command(r'DOWNLOAD C:\vcr\perf.csv', timeout=60)
        (out / 'perf.csv').write_bytes(d)
    finally:
        await c.close()
    deltas = sorted(((after[k] - before.get(k, 0.0), k) for k in after), reverse=True)
    rep = {'fps': fps, 'elapsed_s': round(el, 1), 'top_cpu_s': [(round(d, 2), k) for d, k in deltas[:12]]}
    (out / 'report.json').write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))

asyncio.run(main(sys.argv[1]))
