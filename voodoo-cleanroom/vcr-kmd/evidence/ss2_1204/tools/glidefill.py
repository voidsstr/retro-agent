"""glidefill.py - run glidelab fill cases on .124 (OUR h5 Glide on OUR vcr-kmd), append each RESULT
to the evidence JSONL beside d3dprobe's rows (fill_1204.jsonl), so the two fill tables compare.

  glidefill.py <res> <refresh> <cfg> "<case args>" ["<case args>" ...]
  e.g. glidefill.py 1280x1024 85 0 "" "--tex 1" "--tex 1 --zt --no2ppc"

Glide renders into TILED colour and aux buffers (gsst.c: strideInTiles | SST_BUFFER_MEMORY_TILED)
while our D3D HAL renders into LINEAR ones (vcr_3dseq.h BS_LINEAR_STRIDE), so the same case on both
bounds what tiling could buy the HAL. The glidelab build is the glidefill worktree's (--tex/--zt/
--no2ppc, commit 870dc406; swap interval pinned, 8abb6bd3). Refuses when a game or lab runs; reads the master core clock BEFORE the
runs (vcrctl clock get - never while a lab runs); wakes a screensaver first (ScreenSaverIsSecure=0
on .124, so a key does not lock the session) because a screensaver taking the focus mid-session
ends glidelab_run's run as focus_lost; stops at the first session that did not end civilly.
After a batch, reset the engine (ss2.py reset) before any D3D runs - Glide leaves the 3D state
that G03 is about."""
import asyncio, json, subprocess, sys, tempfile, time
from pathlib import Path
REPO = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
GLIDEFILL = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/glidefill/voodoo-cleanroom/vcr-kmd')
KMD = REPO / 'voodoo-cleanroom/vcr-kmd'
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / 'scripts/benchmarks'))
sys.path.insert(0, str(KMD / 'tools'))
import v56k_stability as S  # noqa: E402
IP = '192.168.1.124'
OUT = KMD / 'evidence/ss2_1204/glidefill_1204.jsonl'
# OUR h5 glide3x (07c96fd9) lives in system32 on .124; glidelab_run's default (game-local beside
# Quake II) was moved aside to glide3x_38a891e8.bak, and a missing DLL only fails at LoadLibrary.
GLIDE = r'C:\WINDOWS\system32\glide3x.dll'
BAD_PROCS = ('shock2.exe', 'clokspl.exe', 'quake2.exe', 'glidelab.exe', 'd3dprobe.exe', 'ddlab.exe')


async def fg():
    st, t = await S.text(IP, 'WINLIST', timeout=30)
    return json.loads(t).get('foreground') or {}


async def preflight():
    pr = await S.procs(IP)
    busy = sorted({n for n in pr.values() if n.lower() in BAD_PROCS})
    f = await fg()
    if busy:
        return busy, f, None
    if f.get('class') == 'WindowsScreenSaverClass':
        # SHIFT ends the screensaver; nothing else receives it.
        await S.text(IP, 'UIKEY SHIFT', timeout=30)
        await asyncio.sleep(4)
        f = await fg()
    clk = await S.vcrctl_json(IP, 'clock get', timeout=60)
    return busy, f, clk


def main():
    res, hz, cfg, cases = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    busy, f, clk = asyncio.run(preflight())
    print(f'preflight: busy={busy} fg={f.get("class")}/{f.get("title")} clock={clk and clk.get("cur_khz")}',
          flush=True)
    if busy:
        print('REFUSED: a lab or game is running'); return 2
    if f.get('class') == 'WindowsScreenSaverClass':
        print('REFUSED: the screensaver still holds the foreground'); return 2
    if not clk or not clk.get('ok') or not clk.get('cur_khz'):
        print('REFUSED: no clock reading'); return 2
    khz = clk['cur_khz']
    mhz = khz / 1000.0
    for i, case in enumerate(cases):
        if i:
            time.sleep(6)
        with tempfile.NamedTemporaryFile('r', suffix='.jsonl', delete=False) as tf:
            jout = tf.name
        cmd = (['python3', '-u', str(GLIDEFILL / 'tools/glidelab_run.py'), IP, 'fill', '--res', res,
                '--refresh', hz, '--cfg', cfg, '--layers', '8', '--frames', '120', '--json-out', jout,
                '--glide', GLIDE]
               + case.split())
        t0 = time.strftime('%Y-%m-%dT%H:%M:%S')
        p = subprocess.run(cmd, cwd=str(GLIDEFILL), capture_output=True, text=True, timeout=600)
        rows = [json.loads(l) for l in open(jout) if l.strip()]
        r = rows[-1] if rows else {'error': 'no RESULT in --json-out', 'tail': p.stdout[-800:],
                                   'stderr': p.stderr[-800:]}
        rec = {'taken': t0, 'host': IP, 'stack': 'vcr-kmd + our h5 glide3x 07c96fd9 (glidelab 8abb6bd3: FX_GLIDE_SWAPINTERVAL pinned -1)',
               'clock_khz': khz, 'case': case or '(flat)', 'cmd': ' '.join(cmd[2:]),
               'rc': p.returncode, 'result': r}
        if r.get('mpix_s') and r.get('chips') == 1:
            rec['px_per_clk'] = round(r['mpix_s'] / mhz, 3)
        with open(OUT, 'a') as fo:
            fo.write(json.dumps(rec) + '\n')
        print(f"{case or '(flat)':30s} rc={p.returncode} fps={r.get('fps')} mpix_s={r.get('mpix_s')} "
              f"px/clk={rec.get('px_per_clk')} hz={r.get('opened_hz')} 2ppc_off={r.get('no2ppc')} "
              f"err={r.get('error')}", flush=True)
        if p.returncode != 0 or r.get('error') or r.get('focus_lost'):
            print('STOP: the last session did not end civilly')
            print(p.stdout[-1500:]); print(p.stderr[-800:])
            return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
