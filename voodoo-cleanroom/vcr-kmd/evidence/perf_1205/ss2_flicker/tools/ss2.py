"""ss2.py - drive System Shock 2 on .124 one step at a time, evidence into the repo.

  ss2.py state                 foreground window, live mode, game processes
  ss2.py ring <after> <name>   ring dump since <after> -> EVID/<name>.tsv + summary (NO title running!)
  ss2.py fifo                  FIFO registers (stale bit)
  ss2.py reset                 vcrctl reset-engine (NO title running!)
  ss2.py launch                start the staged launcher (as a desktop double-click would)
  ss2.py shot <name>           SCREENSHOT 0 -> EVID/<name>.png
  ss2.py key <KEY> <name> [settle_s]   UIKEY into SS2 only (foreground checked), then a shot
  ss2.py wait <secs> <name>    sleep, then a shot
"""
import asyncio, io, json, sys, time
from pathlib import Path
REPO = Path('/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / 'scripts/benchmarks'))
sys.path.insert(0, str(REPO / 'voodoo-cleanroom/vcr-kmd/tools'))
import v56k_stability as S  # noqa: E402
from PIL import Image  # noqa: E402

IP = '192.168.1.124'
EVID = REPO / 'voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ss2_flicker'
EVID.mkdir(parents=True, exist_ok=True)
GAME_TITLES = ('System Shock 2',)


def stamp():
    return time.strftime('%H:%M:%S')


async def winlist():
    st, t = await S.text(IP, 'WINLIST', timeout=30)
    return json.loads(t)


async def state():
    wl = await winlist()
    fg = wl.get('foreground') or {}
    st, t = await S.text(IP, 'DISPLAYCFG get', timeout=30)
    try:
        d = json.loads(t)
        mode = S.mode_of(d.get('current', d))
    except ValueError:
        mode = t.strip()[:200]
    pr = await S.procs(IP)
    games = sorted({n for n in pr.values() if n.lower() in
                    ('shock2.exe', 'clokspl.exe', 'daemon.exe', 'ssstars.scr', 'cmd.exe')})
    return {'t': stamp(), 'fg': (fg.get('pid'), fg.get('class'), fg.get('title')), 'mode': mode,
            'procs': games}


async def shot(name):
    c = S.RetroConnection(IP, 9898)
    await c.connect(S.SECRET, timeout=20)
    try:
        d = await c.command_binary('SCREENSHOT 0')
    finally:
        await c.close()
    out = EVID / f'{name}.png'
    img = Image.open(io.BytesIO(d))
    img.save(out, optimize=True)
    lo, hi = img.convert('L').getextrema()
    print(f'[{stamp()}] shot {out.name} {img.size} luma {lo}..{hi}')
    return out


async def main(argv):
    cmd = argv[0]
    if cmd == 'state':
        print(json.dumps(await state()))
    elif cmd == 'ring':
        after, name = int(argv[1]), argv[2]
        r = await S.ring_since(IP, after, save_to=EVID / f'{name}.tsv')
        print(json.dumps({k: r[k] for k in ('after', 'next_seq', 'entries_read', 'wrapped_past_last_read',
                                            'err_wrn_count')}))
        for line in r['err_wrn'][-40:]:
            print('  ', line[:220])
    elif cmd == 'fifo':
        print(json.dumps(await S.fifo(IP)))
    elif cmd == 'reset':
        print(json.dumps(await S.vcrctl_json(IP, 'reset-engine', timeout=60)))
    elif cmd == 'launch':
        st, t = await S.text(IP, r'EXEC cmd /c start "" /D "C:\Games\SystemShock2" '
                                 r'"C:\Games\SystemShock2\Play System Shock 2.bat"', timeout=60)
        print(f'[{stamp()}] launch [{st}] {t.strip()[:300]}')
    elif cmd == 'shot':
        await shot(argv[1])
    elif cmd == 'key':
        key, name = argv[1], argv[2]
        settle = float(argv[3]) if len(argv) > 3 else 2.0
        wl = await winlist()
        fg = wl.get('foreground') or {}
        if not any(str(fg.get('title') or '').startswith(g) for g in GAME_TITLES):
            print(f'[{stamp()}] REFUSED: foreground is {fg} - not sending {key}')
            return 2
        st, t = await S.text(IP, f'UIKEY {key}', timeout=30)
        print(f'[{stamp()}] UIKEY {key} [{st}] {t.strip()[:120]}')
        await asyncio.sleep(settle)
        await shot(name)
    elif cmd == 'click':
        x, y, name = argv[1], argv[2], argv[3]
        settle = float(argv[4]) if len(argv) > 4 else 2.0
        wl = await winlist()
        fg = wl.get('foreground') or {}
        if not any(str(fg.get('title') or '').startswith(g) for g in GAME_TITLES):
            print(f'[{stamp()}] REFUSED: foreground is {fg} - not clicking')
            return 2
        st, t = await S.text(IP, f'UICLICK {x} {y}', timeout=30)
        print(f'[{stamp()}] UICLICK {x} {y} [{st}] {t.strip()[:120]}')
        await asyncio.sleep(settle)
        await shot(name)
    elif cmd == 'wait':
        await asyncio.sleep(float(argv[1]))
        await shot(argv[2])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1:])) or 0)
