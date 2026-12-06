"""fillrun.py - run d3dprobe perf --fill cases on .124, append every RESULT to the evidence JSONL.

  fillrun.py [--lab <hex>] <res> <bpp> "<case args>" ["<case args>" ...]
  e.g. fillrun.py 1280x1024 16 "--tex 0 --zt" "--tex 0 --blend"
       fillrun.py --lab 3 1024x768 16 "--tex 1 --zt"     # the tiled buffer lab, Z + colour

Refuses when a game (or the screensaver) holds the foreground; reads the master core clock
BEFORE the runs (vcrctl clock get - never while a lab runs); 6 s between runs (the .124 >=5 s
pacing rule, on top of d3dprobe's own --pace 5000).

--lab <hex> arms the tiled buffer lab (vcrctl lab set: 1 = Z tiled, 2 = colour, 3 = both, the
one Glide programs) BEFORE the first run, reads `vcrctl lab` after every run (targets tiled /
refused and why, tiled register writes - a run that tiled nothing measured the linear layout),
and sets it back to 0 at the end whatever happened, reading the 0 back. Lab rows go to their own
file (tiledlab_fill.jsonl): MEASUREMENT ONLY - a tiled colour buffer scans out scrambled, and
these are never product rows. Every row names the d3dprobe.exe it uploaded (md5), so a lab row
and the linear rows in fill_1204.jsonl can be checked to come from the same probe."""
import asyncio, hashlib, json, subprocess, sys, time
from pathlib import Path
REPO = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
KMD = REPO / 'voodoo-cleanroom/vcr-kmd'
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / 'scripts/benchmarks'))
sys.path.insert(0, str(KMD / 'tools'))
import v56k_stability as S  # noqa: E402
IP = '192.168.1.124'
OUT = KMD / 'evidence/perf_1205/tiledlab/fill_linear.jsonl'
OUT_LAB = KMD / 'evidence/perf_1205/tiledlab/fill_tiled.jsonl'
BAD_PROCS = ('shock2.exe', 'clokspl.exe', 'quake2.exe', 'glidelab.exe', 'd3dprobe.exe', 'ddlab.exe')


async def preflight():
    pr = await S.procs(IP)
    busy = sorted({n for n in pr.values() if n.lower() in BAD_PROCS})
    st, t = await S.text(IP, 'WINLIST', timeout=30)
    fg = (json.loads(t).get('foreground') or {})
    clk = await S.vcrctl_json(IP, 'clock get', timeout=60)
    return busy, fg, clk


def lab(args):
    """vcrctl lab [set <hex>] - only ever with no title running (the driver refuses BUSY anyway)."""
    return asyncio.run(S.vcrctl_json(IP, 'lab' + (f' set {args}' if args is not None else ''),
                                     timeout=60))


def probe_idle(wait_s=30):
    """True once no d3dprobe.exe is left on the box - vcrctl must not run beside a lab."""
    for _ in range(max(1, wait_s // 3)):
        pr = asyncio.run(S.procs(IP))
        if not any(n.lower() == 'd3dprobe.exe' for n in pr.values()):
            return True
        time.sleep(3)
    return False


def main():
    argv = sys.argv[1:]
    lab_bits = None
    if argv[:1] == ['--lab']:
        lab_bits = argv[1].lower().removeprefix('0x')
        if lab_bits not in ('1', '2', '3'):
            print('usage: --lab 1|2|3 (0 is what the run ends at, not a lab run)'); return 2
        argv = argv[2:]
    res, bpp, cases = argv[0], argv[1], argv[2:]
    probe_md5 = hashlib.md5((KMD / 'out/d3dprobe.exe').read_bytes()).hexdigest()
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
    out = OUT
    if lab_bits is not None:
        out = OUT_LAB
        armed = lab(lab_bits)
        print(f'lab set {lab_bits}: {json.dumps(armed)[:400]}', flush=True)
        if not armed.get('ok') or armed.get('bits') != lab_bits:
            print('REFUSED: the lab did not arm (read the answer above)')
            lab('0')
            return 2
    try:
        return run_cases(res, bpp, cases, khz, mhz, out, lab_bits, probe_md5)
    finally:
        if lab_bits is not None:
            if not probe_idle(60):
                print('LAB LEFT ARMED: d3dprobe.exe is still on the box - run `vcrctl lab set 0` by hand '
                      'once it has gone (a reboot also clears it: RAM only)')
            else:
                off = lab('0')
                ok = off.get('ok') and off.get('bits') == '0'
                print(f"lab set 0: {'OK' if ok else 'FAILED - LAB MAY STILL BE ARMED'} {json.dumps(off)[:300]}",
                      flush=True)


def run_cases(res, bpp, cases, khz, mhz, out, lab_bits, probe_md5):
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
        stack = 'vcr-kmd' if lab_bits is None else \
            f'vcr-kmd TILED BUFFER LAB set {lab_bits} (measurement only - never a product row)'
        rec = {'taken': t0, 'host': IP, 'stack': stack, 'clock_khz': khz, 'case': case,
               'cmd': ' '.join(cmd[2:]), 'rc': p.returncode, 'd3dprobe_md5': probe_md5, 'result': r}
        if r.get('mpix_s'):
            rec['px_per_clk'] = round(r['mpix_s'] / mhz, 3)
        if lab_bits is not None:
            # cumulative since the set: a run's own share is the difference from the row before
            rec['lab'] = lab(None) if probe_idle() else {'error': 'not read: d3dprobe.exe still running'}
        with open(out, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        labtxt = ''
        if lab_bits is not None:
            lb = rec['lab']
            labtxt = (f" lab: rt {lb.get('rt_tiled')}/{lb.get('rt_refused')} z {lb.get('z_tiled')}/"
                      f"{lb.get('z_refused')} writes_tiled {lb.get('writes_tiled')} "
                      f"why {(lb.get('last_refusal') or {}).get('reason')}")
        print(f"{case:30s} rc={p.returncode} fps={r.get('fps')} mpix_s={r.get('mpix_s')} "
              f"px/clk={rec.get('px_per_clk')} err={r.get('error')}{labtxt}", flush=True)
        if p.returncode not in (0, 1) or r.get('error') or r.get('focus_lost'):
            print('STOP: the last run did not end civilly'); return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
