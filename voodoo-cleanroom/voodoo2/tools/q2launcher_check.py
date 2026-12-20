#!/usr/bin/env python3
"""q2launcher_check.py - which renderer a STAGED Quake II launcher on the Win98 build VM really draws
with, after another run left its own driver in config.cfg (Voodoo 2 lane, 2026-12-20).

Quake II 3.20 loads its renderer in VID_Init from config.cfg and the early +sets, BEFORE autoexec.cfg -
and the fleetres.cfg it execs - runs, and a gl_driver change on its own never restarts the renderer.
That is the bench's late-driver bug (tests/python/test_v2run_proves_its_driver.py, measured in this
VM). A launcher that names its renderer only in fleetres.cfg has the same bug: after a run of 3dfx's
Voodoo 2 ICD (3dfxvgl, the bench's other driver) saved config.cfg, the player's Voodoo shortcut draws
with 3dfxvgl, not the MiniGL it asks for.

This plants a config.cfg holding --saved, logfile 2 (the log starts with config.cfg, so the renderer's
load is in it) and `alias d1 "quit"` (a launcher with only +sets runs the d1 attract demo, so the game
quits as soon as its renderer is up), starts the desktop shortcut the way a player does - START.EXE on
its .pif - and reads GL_RENDERER and the ref_*.dll loads from qconsole.log. --frames instead leaves the
demo running, photographs 86Box's own display, and quits through the console with 86Box-level keys.
The VM's config.cfg is put back afterwards.

    python3 voodoo-cleanroom/voodoo2/tools/q2launcher_check.py --label old --saved 3dfxvgl --out DIR
        [--shortcut 'Quake II - 3dfx Voodoo.pif'] [--tree 'C:\\Games\\Quake2Win9x'] [--game baseq2]
        [--expect minigl|vgl|soft] [--frames 20,35]
Writes DIR/<label>.json, DIR/qconsole_<label>.log, DIR/config_<label>_before.cfg and _after.cfg,
and DIR/<label>_<s>s.png with --frames. Exit 1 when --expect is given and another renderer drew.
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
W98 = os.path.join(HERE, '..', '..', '..', 'scripts', 'vm', 'win98')
sys.path.insert(0, W98)
sys.path.insert(0, os.path.join(HERE, '..', '..', '..'))
import sweep  # noqa: E402  (connect, cmd, procs, close_all, shot, DESK)

RENDERERS = {   # GL_RENDERER as each Voodoo 2 driver reports it in this VM (results/20261220-0936*)
    'minigl': '3Dfx Interactive Voodoo(tm)',
    'vgl': '3Dfx/Voodoo2/2 TMUs/4 MB/stand-alone (Jan 17 2000)',
}


def planted(saved, quit_after_load):
    ref = 'soft' if saved == 'soft' else 'gl'
    lines = ['// planted by q2launcher_check.py: the state another run left behind',
             'set vid_ref "%s"' % ref, 'set gl_mode "3"', 'set sw_mode "3"', 'set vid_fullscreen "1"',
             'set logfile "2"']
    if saved != 'soft':
        lines.insert(2, 'set gl_driver "%s"' % saved)
    if quit_after_load:
        lines.append('alias d1 "quit"')
    return ('\r\n'.join(lines) + '\r\n').encode('ascii')


def read_log(text):
    """(GL_RENDERER values in order, ref_*.dll loads in order, 'could not load' lines)"""
    return (re.findall(r'^GL_RENDERER: (.*?)\s*$', text, re.M),
            re.findall(r'^------- Loading (ref_\w+\.dll) -------', text, re.M),
            [l for l in text.splitlines() if 'could not load' in l.lower() or 'failed' in l.lower()])


def key(*keys):
    subprocess.run([sys.executable, os.path.join(W98, 'vmkey.py'), *keys, '--display', sweep.DISPLAY],
                   check=True, capture_output=True, timeout=60)


async def wait_game(c, image, appear_s, gone_s):
    """(seconds until it appeared or None, seconds until it was gone or None)"""
    t0, seen, gone = time.time(), None, None
    while time.time() - t0 < appear_s + gone_s:
        live = image in await sweep.procs(c)
        if live and seen is None:
            seen = round(time.time() - t0, 1)
        if seen is not None and not live:
            gone = round(time.time() - t0, 1)
            break
        if seen is None and time.time() - t0 > appear_s:
            break
        await asyncio.sleep(2)
    return seen, gone


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--label', required=True)
    ap.add_argument('--saved', default='3dfxvgl', help='the gl_driver another run left (or "soft")')
    ap.add_argument('--out', required=True)
    ap.add_argument('--shortcut', default='Quake II - 3dfx Voodoo.pif')
    ap.add_argument('--tree', default='C:\\Games\\Quake2Win9x')
    ap.add_argument('--game', default='baseq2')
    ap.add_argument('--expect', choices=('minigl', 'vgl', 'soft'))
    ap.add_argument('--frames', default='', help='seconds after the launch to photograph; leaves the demo running')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    frames = [int(s) for s in a.frames.split(',') if s.strip()]
    gdir = '%s\\%s' % (a.tree, a.game)
    c = await sweep.connect()
    res = {'label': a.label, 'shortcut': a.shortcut, 'tree': a.tree, 'saved': a.saved, 'frames': frames}
    try:
        if 'quake2.exe' in await sweep.procs(c):
            raise SystemExit('quake2.exe is already running in the VM - not started')
        await sweep.agent_pids(c)
        try:
            before = await sweep.cmd(c, 'DOWNLOAD %s\\config.cfg' % gdir, binary=True)
        except Exception:
            before = None
        if before is not None:
            open(os.path.join(a.out, 'config_%s_before.cfg' % a.label), 'wb').write(before)
        await c.send_command('UPLOAD %s\\config.cfg' % gdir, binary_payload=planted(a.saved, not frames))
        try:
            await sweep.cmd(c, 'DELETE %s\\qconsole.log' % gdir)
        except Exception:
            pass
        res['launched'] = time.strftime('%H:%M:%S')
        await sweep.cmd(c, 'LAUNCH C:\\WINDOWS\\COMMAND\\START.EXE "%s\\%s"' % (sweep.DESK, a.shortcut))
        if frames:
            t0, shots = time.time(), []
            for s in frames:
                await asyncio.sleep(max(0, t0 + s - time.time()))
                p = os.path.join(a.out, '%s_%ds.png' % (a.label, s))
                img = sweep.shot(p)
                shots.append({'s': s, 'png': os.path.basename(p), 'judge': sweep.judge(img, None),
                              'size': list(sweep.emulated(img).size)})
            res['shots'] = shots
            key('grave')
            await asyncio.sleep(1.5)
            key('text:quit')
            key('Return')
            res['appeared_s'], res['gone_s'] = await wait_game(c, 'quake2.exe', 5, 60)
        else:
            res['appeared_s'], res['gone_s'] = await wait_game(c, 'quake2.exe', 60, 90)
        await asyncio.sleep(3)
        log = (await sweep.cmd(c, 'DOWNLOAD %s\\qconsole.log' % gdir, binary=True)).decode('latin-1')
        open(os.path.join(a.out, 'qconsole_%s.log' % a.label), 'w').write(log)
        after = await sweep.cmd(c, 'DOWNLOAD %s\\config.cfg' % gdir, binary=True)
        open(os.path.join(a.out, 'config_%s_after.cfg' % a.label), 'wb').write(after)
        rend, refs, bad = read_log(log)
        res.update(renderers=rend, refs=refs, load_failures=bad,
                   saved_after=(re.findall(rb'set gl_driver "([^"]*)"', after) or [b''])[-1].decode())
        first = rend[0] if rend else ('ref_soft' if refs[:1] == ['ref_soft.dll'] else None)
        res['first_renderer'] = first
        if a.expect:
            want = 'ref_soft' if a.expect == 'soft' else RENDERERS[a.expect]
            res['expect'] = want
            res['ok'] = first == want and all(r == want for r in rend)
        await sweep.close_all(c)
        if before is not None:
            await c.send_command('UPLOAD %s\\config.cfg' % gdir, binary_payload=before)
    finally:
        json.dump(res, open(os.path.join(a.out, '%s.json' % a.label), 'w'), indent=1)
        await c.close()
    print(json.dumps(res, indent=1))
    return 0 if res.get('ok', True) else 1


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
