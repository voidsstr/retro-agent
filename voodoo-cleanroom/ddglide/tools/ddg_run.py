"""ddg_run.py - stage, drive and read the ddglide translator on .124 (System Shock 2).

  ddg_run.py stage [dll]        copy out/ddraw.dll beside SHOCK2.ICD (C:\\Games\\SystemShock2),
                                clear the old log and snapshots
  ddg_run.py unstage            DELETE it again (never leave it in the staged library's copy)
  ddg_run.py log [N]            the last N lines of C:\\RETRO_AGENT\\ddglide.log
  ddg_run.py shot <name>        ask the translator for the next frame (trigger file), fetch the BMP
                                -> <evidence>/<name>.png
  ddg_run.py state              foreground window and game processes
  ddg_run.py launch             start the staged launcher, as a desktop double-click would
  ddg_run.py gdi <name>         SCREENSHOT 0 -> <evidence>/<name>.png (the GDI view: under a Glide
                                session that is the desktop's memory, NOT what the monitor shows)
  ddg_run.py click <x> <y> <name> [settle_s]   UICLICK into SS2 only (foreground checked), then gdi
  ddg_run.py key <KEY> <name> [settle_s]       UIKEY into SS2 only (foreground checked), then gdi
The evidence directory is $DDG_EVID (default: ./evidence beside this tool's parent).
"""
import asyncio, io, json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402
from PIL import Image  # noqa: E402

IP = os.environ.get('DDG_IP', '192.168.1.124')
SECRET = 'retro-agent-secret'
GAME = r'C:\Games\SystemShock2'
LOG = r'C:\RETRO_AGENT\ddglide.log'
EVID = Path(os.environ.get('DDG_EVID', HERE.parent / 'evidence'))


async def conn():
    c = RetroConnection(IP, 9898)
    await c.connect(SECRET, timeout=20)
    return c


async def text(c, cmd, timeout=60):
    st, d = await c.send_command(cmd, timeout=timeout)
    return st, d.decode('ascii', 'replace')


async def gdi(c, name):
    d = await c.command_binary('SCREENSHOT 0')
    EVID.mkdir(parents=True, exist_ok=True)
    img = Image.open(io.BytesIO(d))
    out = EVID / f'{name}.png'
    img.save(out, optimize=True)
    lo, hi = img.convert('L').getextrema()
    print(f'[{time.strftime("%H:%M:%S")}] gdi {out.name} {img.size} luma {lo}..{hi}')


async def main(argv):
    cmd = argv[0] if argv else ''
    c = await conn()
    try:
        if cmd == 'stage':
            dll = Path(argv[1]) if len(argv) > 1 else HERE.parent / 'out' / 'ddraw.dll'
            data = dll.read_bytes()
            await text(c, f'DELETE {LOG}')
            for i in range(20):
                await text(c, rf'DELETE C:\RETRO_AGENT\ddglide_{i:03d}.bmp')
            await text(c, r'DELETE C:\RETRO_AGENT\ddglide.shot')
            st, d = await c.send_command(rf'UPLOAD {GAME}\ddraw.dll', binary_payload=data, timeout=60)
            st, t = await text(c, rf'DIRLIST {GAME}')
            size = {e['name'].lower(): e['size'] for e in json.loads(t)}.get('ddraw.dll')
            print(f'staged {dll} ({len(data)} B) -> {GAME}\\ddraw.dll: on the box {size} B',
                  'OK' if size == len(data) else 'MISMATCH')
        elif cmd == 'unstage':
            st, t = await text(c, rf'DELETE {GAME}\ddraw.dll')
            st, t2 = await text(c, rf'DIRLIST {GAME}')
            left = [e['name'] for e in json.loads(t2) if e['name'].lower() == 'ddraw.dll']
            print('unstaged:', 'GONE' if not left else f'STILL THERE {left}')
        elif cmd == 'log':
            n = int(argv[1]) if len(argv) > 1 else 60
            d = await c.command_binary(f'DOWNLOAD {LOG}')
            lines = d.decode('ascii', 'replace').splitlines()
            EVID.mkdir(parents=True, exist_ok=True)
            (EVID / 'ddglide.log').write_text('\n'.join(lines) + '\n')
            print('\n'.join(lines[-n:]))
            print(f'-- {len(lines)} lines (saved to {EVID / "ddglide.log"})')
        elif cmd == 'shot':
            name = argv[1]
            st, t = await text(c, rf'DIRLIST C:\RETRO_AGENT')
            # the translator numbers its grabs from 000 in every process: an old
            # ddglide_000.bmp would hide the new one, so the old ones go first
            for e in json.loads(t):
                if e['name'].lower().startswith('ddglide_') and e['name'].lower().endswith('.bmp'):
                    await text(c, rf"DELETE C:\RETRO_AGENT\{e['name']}")
            # verify the post-condition, not the DELETE replies: a grab that
            # survived would be fetched below as if it were the new frame
            st, t = await text(c, rf'DIRLIST C:\RETRO_AGENT')
            left = [e['name'] for e in json.loads(t)
                    if e['name'].lower().startswith('ddglide_') and e['name'].lower().endswith('.bmp')]
            if left:
                print(f'REFUSED: old grabs could not be deleted {left} - a fetched frame could be one of them')
                return 1
            before = set()
            await c.send_command(r'UPLOAD C:\RETRO_AGENT\ddglide.shot', binary_payload=b'1', timeout=30)
            for _ in range(20):
                await asyncio.sleep(0.5)
                st, t = await text(c, rf'DIRLIST C:\RETRO_AGENT')
                new = [e['name'] for e in json.loads(t)
                       if e['name'].lower().startswith('ddglide_') and e['name'].lower() not in before]
                if new:
                    await asyncio.sleep(0.5)
                    d = await c.command_binary(rf'DOWNLOAD C:\RETRO_AGENT\{sorted(new)[-1]}')
                    EVID.mkdir(parents=True, exist_ok=True)
                    img = Image.open(io.BytesIO(d))
                    out = EVID / f'{name}.png'
                    img.save(out, optimize=True)
                    lo, hi = img.convert('L').getextrema()
                    print(f'shot {out} {img.size} luma {lo}..{hi}')
                    return 0
            print('no snapshot came (is the translator drawing? the trigger is checked every 32 swaps)')
            await text(c, r'DELETE C:\RETRO_AGENT\ddglide.shot')
            return 1
        elif cmd == 'launch':
            st, t = await text(c, r'EXEC cmd /c start "" /D "C:\Games\SystemShock2" '
                                  r'"C:\Games\SystemShock2\Play System Shock 2.bat"')
            print(f'[{time.strftime("%H:%M:%S")}] launch [{st}] {t.strip()[:300]}')
        elif cmd == 'gdi':
            await gdi(c, argv[1])
        elif cmd in ('click', 'key'):
            st, t = await text(c, 'WINLIST')
            fg = json.loads(t).get('foreground') or {}
            if not str(fg.get('title') or '').startswith('System Shock 2'):
                print(f'[{time.strftime("%H:%M:%S")}] REFUSED: foreground is {fg} - not sending {argv[1:]}')
                return 2
            if cmd == 'click':
                x, y, name = argv[1], argv[2], argv[3]
                settle = float(argv[4]) if len(argv) > 4 else 2.0
                st, t = await text(c, f'UICLICK {x} {y}')
            else:
                key, name = argv[1], argv[2]
                settle = float(argv[3]) if len(argv) > 3 else 2.0
                st, t = await text(c, f'UIKEY {key}')
            print(f'[{time.strftime("%H:%M:%S")}] {cmd} {argv[1:-1]} [{st}] {t.strip()[:120]}')
            await asyncio.sleep(settle)
            await gdi(c, name)
        elif cmd == 'state':
            st, t = await text(c, 'WINLIST')
            fg = json.loads(t).get('foreground') or {}
            st, t = await text(c, 'PROCLIST')
            pl = json.loads(t)
            pl = pl if isinstance(pl, list) else pl.get('processes', [])
            games = [(p['pid'], p['name']) for p in pl if p.get('name', '').lower() in
                     ('shock2.exe', 'shock2.icd', 'clokspl.exe', 'daemon.exe')]
            print(json.dumps({'fg': (fg.get('pid'), fg.get('class'), fg.get('title')), 'games': games}))
        else:
            print(__doc__)
            return 1
    finally:
        await c.close()
    return 0

if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1:])) or 0)
