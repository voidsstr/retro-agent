"""fillrun.py - run d3dprobe perf --fill cases on .124, append every RESULT to the evidence JSONL.

  fillrun.py <res> <bpp> "<case args>" ["<case args>" ...]
  e.g. fillrun.py 1280x1024 16 "--tex 0 --zt" "--tex 0 --blend"

Refuses when a game (or the screensaver) holds the foreground; reads the master core clock
BEFORE the runs (vcrctl clock get - never while a lab runs); 6 s between runs (the .124 >=5 s
pacing rule, on top of d3dprobe's own --pace 5000)."""
import asyncio, json, subprocess, sys, time
from pathlib import Path
REPO = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
KMD = REPO / 'voodoo-cleanroom/vcr-kmd'
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / 'scripts/benchmarks'))
sys.path.insert(0, str(KMD / 'tools'))
import v56k_stability as S  # noqa: E402
IP = '192.168.1.124'
OUT = KMD / 'evidence/ss2_1204/fill_1204.jsonl'
BAD_PROCS = ('shock2.exe', 'clokspl.exe', 'quake2.exe', 'glidelab.exe', 'd3dprobe.exe', 'ddlab.exe')


async def preflight():
    pr = await S.procs(IP)
    busy = sorted({n for n in pr.values() if n.lower() in BAD_PROCS})
    st, t = await S.text(IP, 'WINLIST', timeout=30)
    fg = (json.loads(t).get('foreground') or {})
    clk = await S.vcrctl_json(IP, 'clock get', timeout=60)
    return busy, fg, clk


def main():
    res, bpp, cases = sys.argv[1], sys.argv[2], sys.argv[3:]
    busy, fg, clk = asyncio.run(preflight())
    print(f'preflight: busy={busy} fg={fg.get("class")}/{fg.get("title")} clock={clk}', flush=True)
    if busy:
        print('REFUSED: a lab or game is running'); return 2
    if not clk or not clk.get('ok'):
        print('REFUSED: no clock reading'); return 2
    khz = clk.get('cur_khz')
    if not khz:
        print('REFUSED: clock reading has no cur_khz'); return 2
    mhz = khz / 1000.0
    for i, case in enumerate(cases):
        if i:
            time.sleep(6)
        cmd = (['python3', '-u', str(KMD / 'tools/d3dprobe_run.py'), IP, 'perf', '--full', '--novsync',
                '--res', res, '--bpp', bpp, '--frames', '120', '--pace', '5000', '--fill', '8']
               + case.split())
        t0 = time.strftime('%Y-%m-%dT%H:%M:%S')
        p = subprocess.run(cmd, cwd=str(KMD), capture_output=True, text=True, timeout=400)
        last = (p.stdout.strip().splitlines() or [''])[-1]
        try:
            r = json.loads(last)
        except ValueError:
            r = {'error': 'no RESULT json', 'tail': p.stdout[-800:], 'stderr': p.stderr[-800:]}
        rec = {'taken': t0, 'host': IP, 'stack': 'vcr-kmd', 'clock_khz': khz, 'case': case,
               'cmd': ' '.join(cmd[2:]), 'rc': p.returncode, 'result': r}
        if r.get('mpix_s'):
            rec['px_per_clk'] = round(r['mpix_s'] / mhz, 3)
        with open(OUT, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        print(f"{case:30s} rc={p.returncode} fps={r.get('fps')} mpix_s={r.get('mpix_s')} "
              f"px/clk={rec.get('px_per_clk')} err={r.get('error')}", flush=True)
        if p.returncode not in (0, 1) or r.get('error') or r.get('focus_lost'):
            print('STOP: the last run did not end civilly'); return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
