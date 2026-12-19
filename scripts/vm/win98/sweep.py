#!/usr/bin/env python3
"""sweep.py - launch every game shortcut on the Win98 build VM's desktop and photograph it.

    python3 scripts/vm/win98/sweep.py [--only SUBSTR ...] [--out DIR] [--settle 12,30,50]

WHY THE VM. On a real Win98 box a full-screen DOS game reads back through GDI
as noise and ALT+RETURN can crash WINOLDAP (CLAUDE.md), so a sweep there can
only say "a window exists". Here the frames come from 86Box's own display on
the host (vmshot.py), so a DOS title in mode 13h or SVGA is photographed
exactly as it renders, and a title that hangs the machine costs one VM reset,
not a walk to .243.

For each .pif/.lnk on C:\\WINDOWS\\Desktop - or one folder down, where every DOS-*
title's shortcut goes ('DOS Games') - whose target is under C:\\GAMES:
  1. close anything left over; capture the idle desktop as the baseline
  2. START the shortcut (what a double-click does - it honours the PIF)
  3. frames at each settle time; WINLIST + PROCLIST each time
  4. close it: WM_CLOSE + the "Windows cannot shut down this program" Yes
     for DOS boxes, PROCKILL for any NEW Win32 process, then confirm the
     desktop is back. An agent that stops answering -> VM reset, noted.
A frame is judged against the baseline: 'desktop' (nothing appeared - the
title failed to start or exited), 'black', 'error-dialog', or 'renders'.
Results: DIR/results.json + DIR/<n>-<title>-<t>s.png + DIR/sheet-*.png.
"""
import argparse
import asyncio
import io
import json
import os
import re
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageDraw, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, REPO)
from client.retro_protocol import RetroConnection  # noqa: E402

# W98_PORT / W98_DISPLAY / W98_UNIT / W98_VMDIR select a second build VM (vm98b:
# 19931, :23, w98box2) - the defaults are the first one.
HOST, PORT, SECRET = '127.0.0.1', int(os.environ.get('W98_PORT', '19930')), 'retro-agent-secret'
DISPLAY = os.environ.get('W98_DISPLAY', ':22')
UNIT = os.environ.get('W98_UNIT', 'w98box')
DESK = 'C:\\WINDOWS\\Desktop'
SKIP_PROCS = {'retro_agent.exe', 'retro_chat.exe', 'winkey9x.exe', 'start.exe', 'command.com',
              'kernel32.dll', 'msgsrv32.exe', 'mprexe.exe', 'explorer.exe', 'systray.exe',
              'taskmon.exe', 'rundll32.exe', 'mmtask.tsk', 'ddhelp.exe', 'spool32.exe',
              'scanregw.exe', 'welcome.exe', 'winoa386.mod', 'conagent.exe'}


def shot(path):
    subprocess.run([sys.executable, os.path.join(HERE, 'vmshot.py'), path, '--display', DISPLAY],
                   check=True, capture_output=True, timeout=30)
    return Image.open(path).convert('RGB')


def emulated(img):
    """The emulated screen only: drop 86Box's menu/toolbar (top) and status bar (bottom)."""
    w, h = img.size
    return img.crop((0, 56, w, h - 26)) if h > 120 else img


def judge(img, base):
    e = emulated(img)
    lum = ImageStat.Stat(e.convert('L'))
    if lum.mean[0] < 3 and lum.extrema[0][1] < 40:
        return 'black'
    if base is not None and base.size == e.size:
        diff = ImageStat.Stat(ImageChops.difference(e, base).convert('L')).mean[0]
        if diff < 2.0:
            return 'desktop'
    return 'renders'


async def connect(timeout=150):
    c = RetroConnection(HOST, PORT)
    await c.connect(SECRET, timeout=timeout)
    return c


async def cmd(c, text, binary=False, timeout=120):
    if binary:
        return await asyncio.wait_for(c.command_binary(text), timeout)
    return await asyncio.wait_for(c.command_text(text), timeout)


async def winlist(c):
    j = json.loads(await cmd(c, 'WINLIST'))
    return j.get('windows', []), j.get('foreground', {})


async def procs(c):
    j = json.loads(await cmd(c, 'PROCLIST'))
    lst = j if isinstance(j, list) else j.get('processes', [])
    return {(p.get('name') or '').lower(): p.get('pid') for p in lst}


AGENT_PIDS = set()      # the agent's own console, whatever its title (see agent_pids)


async def agent_pids(c):
    """On Win9x the agent's console is retitled with the last command it ran
    (after an EXEC it read 'C:\\WINDOWS\\REGEDIT.EXE /s ...'), so excluding it by
    title is not enough - closing it would kill the agent. WINLIST reports a
    signed pid, PROCLIST the same pid unsigned; compare modulo 2**32."""
    j = json.loads(await cmd(c, 'PROCLIST'))
    lst = j if isinstance(j, list) else j.get('processes', [])
    AGENT_PIDS.clear()
    AGENT_PIDS.update(int(p['pid']) & 0xFFFFFFFF for p in lst
                      if re.search(r'retro_(agent|chat)', p.get('name') or '', re.I))


def game_windows(ws):
    out = []
    for w in ws:
        if w.get('pid') is not None and (int(w['pid']) & 0xFFFFFFFF) in AGENT_PIDS:
            continue
        t = w.get('title', '')
        if t in ('Program Manager', 'retro_chat', 'Welcome to Windows 98') or t.startswith('Retro Remote'):
            continue
        out.append({'title': t, 'class': w.get('class'), 'rect': w.get('rect')})
    return out


async def close_all(c, rounds=10):
    """Close DOS boxes and answer the dialogs they raise - by WHICH dialog it is.

    WM_CLOSE on a running DOS box raises "Windows cannot shut down this program
    automatically ... terminate it now?" titled like the box, and its DEFAULT
    button is No: RETURN there leaves the game running (measured 2026-09-30,
    Doom survived the first trial). So a dialog titled like a DOS box gets Y.
    "Program Requires MS-DOS Mode" is ALSO Yes/No, and Yes there REWRITES the
    staged shortcut to always boot into MS-DOS mode - it gets N. Any other
    dialog gets its default button.
    """
    for _ in range(rounds):
        ws, fg = await winlist(c)
        live = [w for w in game_windows(ws) if w['class'] in ('tty', '#32770')]
        if not live:
            return []
        dlg = [w for w in live if w['class'] == '#32770']
        if dlg:
            ttys = {w['title'] for w in live if w['class'] == 'tty'}
            d = dlg[0]
            if d['title'] in ttys:
                key = 'Y'
            elif 'MS-DOS Mode' in d['title']:
                key = 'N'
            else:
                key = 'RETURN'
            if fg.get('title') == d['title'] and fg.get('class') == '#32770':
                await cmd(c, 'UIKEY ' + key)
            else:
                await cmd(c, 'LAUNCH C:\\RETRO_AGENT\\WINKEY9X.EXE "%s" %s' % (d['title'][:40], key))
            await asyncio.sleep(4)
            continue
        await cmd(c, 'LAUNCH C:\\RETRO_AGENT\\WINKEY9X.EXE "%s" CLOSE' % live[0]['title'][:40])
        await asyncio.sleep(4)
    ws, _fg = await winlist(c)
    return [w['title'] for w in game_windows(ws) if w['class'] in ('tty', '#32770')]


VMDIR = os.environ.get('W98_VMDIR') or os.path.join(os.path.expanduser('~'), 'retro-vm', '86box', 'vm98')


def vm_slot_busy(vmdir=None, display=None):
    """Why starting 86Box on this VM would collide, or '' if it would not.

    The UNIT name cannot say whether the DISK is free: on 2026-12-19 another
    session ran vm98 under its own unit (w98sup), dostrial saw 'w98box' not
    loaded, started a second 86Box on the same w98.img and display :22, and
    for ~70 s two guests could write one FAT disk. So look at what is really
    running: any 86Box with this --vmpath, and the X display's lock file."""
    vmdir = os.path.realpath(vmdir or VMDIR)
    display = display or DISPLAY
    r = subprocess.run(['pgrep', '-af', '86Box'], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        m = re.search(r'--vmpath\s+(\S+)', line)
        if m and os.path.realpath(m.group(1)) == vmdir:
            return '86Box is already running on %s: %s' % (vmdir, line.strip())
    n = display.lstrip(':').split('.')[0]
    lock = '/tmp/.X%s-lock' % n
    try:
        pid = int(open(lock).read().strip())
    except (OSError, ValueError):
        return ''                         # no lock (or unreadable junk Xvfb itself would replace)
    if os.path.exists('/proc/%d' % pid):
        return 'X display %s is taken (%s, pid %d alive)' % (display, lock, pid)
    return ''                             # stale lock from a killed Xvfb: Xvfb removes it itself


def start_vm():
    """Start THIS VM (UNIT, W98_VMDIR, W98_DISPLAY) - refusing if its disk or
    display is in use by anything, ours or another session's."""
    for _ in range(10):                   # our own stopped instance may take a moment to go
        busy = vm_slot_busy()
        if not busy:
            break
        time.sleep(3)
    else:
        raise SystemExit('NOT STARTING the VM: ' + busy)
    env = []
    for k in ('W98_VMDIR', 'W98_DISPLAY'):
        if os.environ.get(k):
            env += ['--setenv=%s=%s' % (k, os.environ[k])]
    subprocess.run(['systemd-run', '--user', '--unit=' + UNIT, '-p', 'CPUQuota=200%', '-p', 'MemoryMax=2G']
                   + env + [os.path.join(HERE, 'run-98.sh')], check=False, capture_output=True)


async def reset_vm():
    subprocess.run(['systemctl', '--user', 'stop', UNIT], check=False)
    time.sleep(3)
    start_vm()
    for _ in range(40):
        await asyncio.sleep(15)
        try:
            c = await connect(60)
            await cmd(c, 'PING')
            return c
        except Exception:
            continue
    raise SystemExit('the VM did not come back after a reset')


HELPERS = {   # name on the box -> source under scripts/fleet/win9x (CRT-free mingw builds)
    'WINKEY9X.EXE': ('winkey9x.c', ['-lkernel32', '-luser32']),
    'GLRESET9.EXE': ('glreset9x.c', ['-lkernel32']),
}


async def ensure_helpers(c):
    """WINKEY9X posts WM_CLOSE to a DOS box (UIKEY types into whatever has the
    focus, which a LAUNCHed DOS box rarely has). GLRESET9 hands the screen back
    from a Voodoo 2 a KILLED Glide game left switched in: without it the first
    Glide title's last frame stayed on screen and every later capture showed it
    (2026-09-30)."""
    have = {e['name'].upper() for e in json.loads(await cmd(c, 'DIRLIST C:\\RETRO_AGENT'))}
    for name, (src, libs) in HELPERS.items():
        if name in have:
            continue
        exe = os.path.join(os.path.expanduser('~/.retro-fleet/w98vm'), name)
        subprocess.run(['i686-w64-mingw32-gcc', '-O1', '-march=i586', '-mwindows', '-nostdlib', '-fno-builtin',
                        '-e', '_start@0', '-o', exe, os.path.join(REPO, 'scripts/fleet/win9x', src)] + libs + ['-s'],
                       check=True)
        data = open(exe, 'rb').read()
        await c.send_command('UPLOAD C:\\RETRO_AGENT\\' + name, binary_payload=data)
        if await cmd(c, 'DOWNLOAD C:\\RETRO_AGENT\\' + name, binary=True) != data:
            raise SystemExit(name + ' did not upload intact')


async def glreset(c):
    """Run GLRESET9 and wait for its verdict - its log is truncated when it starts."""
    await cmd(c, 'LAUNCH C:\\RETRO_AGENT\\GLRESET9.EXE')
    for _ in range(20):
        await asyncio.sleep(1.5)
        try:
            txt = (await cmd(c, 'DOWNLOAD C:\\RETRO_AGENT\\GLRESET.TXT', binary=True)).decode('latin-1')
        except Exception:
            continue
        if txt.startswith(('OK', 'FAIL')):
            return txt.strip()
    return 'no verdict in 30 s'


def pif_target(b):
    return b[0x24:0x24 + 63].split(b'\0')[0].decode('latin-1')


def lnk_target(b):
    s = re.findall(rb'[A-Za-z]:\\[\x20-\x7e]{3,200}', b)
    return s[0].decode('latin-1') if s else ''


def desk_entries(top, sub):
    """The shortcut names to test, given DIRLIST of the desktop (`top`) and of each of its
    folders (`sub`: folder name -> its DIRLIST): desktop-level .pif/.lnk, plus those one
    folder down as 'Folder\\name'. The agent makes exactly ONE folder level (launch.txt's
    4th column, agent 1.102.0+), and every DOS-* title puts its shortcut in 'DOS Games' -
    a sweep that read only the desktop itself silently tested none of them."""
    pick = lambda n: re.search(r'\.(pif|lnk)$', n, re.I)
    names = [e['name'] for e in top if not e.get('is_dir') and pick(e['name'])]
    for d in sorted(sub):
        names += ['%s\\%s' % (d, e['name']) for e in sub[d] if not e.get('is_dir') and pick(e['name'])]
    return names


async def is_real_dos(c, target):
    """A stage_win9x_dos.py real_dos title: its launcher restarts the PC into
    real DOS (RDGAME.BAT sits beside it). Unknown -> False (sweep it)."""
    d = target.rsplit('\\', 1)[0]
    try:
        ents = json.loads(await cmd(c, 'DIRLIST ' + d))
    except Exception:
        return False
    return any(e.get('name', '').upper() == 'RDGAME.BAT' for e in ents)


async def shortcuts(c):
    top = json.loads(await cmd(c, 'DIRLIST ' + DESK))
    sub = {e['name']: json.loads(await cmd(c, 'DIRLIST %s\\%s' % (DESK, e['name'])))
           for e in top if e.get('is_dir') and e['name'] not in ('.', '..')}
    out = []
    for n in desk_entries(top, sub):
        b = await cmd(c, 'DOWNLOAD %s\\%s' % (DESK, n), binary=True)
        t = pif_target(b) if n.lower().endswith('.pif') else lnk_target(b)
        if t.upper().startswith('C:\\GAMES\\'):
            out.append((n, t))
    return sorted(out)


def sheet(rows, out_dir):
    """Contact sheets: one row per title, its frames left to right, 6 titles a sheet."""
    thumbs = []
    for r in rows:
        ims = [Image.open(f['png']).convert('RGB') for f in r['frames'] if os.path.exists(f['png'])]
        ims = [emulated(i).resize((320, 240)) for i in ims]
        row = Image.new('RGB', (40 + 330 * max(1, len(ims)), 262), 'white')
        for k, im in enumerate(ims):
            row.paste(im, (40 + 330 * k, 20))
        d = ImageDraw.Draw(row)
        d.text((4, 2), '%s  [%s]' % (r['shortcut'], ' '.join(f['verdict'] for f in r['frames'])), fill='black')
        thumbs.append(row)
    names = []
    for s in range(0, len(thumbs), 6):
        part = thumbs[s:s + 6]
        w = max(t.size[0] for t in part)
        sh = Image.new('RGB', (w, 262 * len(part)), 'white')
        for k, t in enumerate(part):
            sh.paste(t, (0, 262 * k))
        p = os.path.join(out_dir, 'sheet-%02d.png' % (s // 6 + 1))
        sh.save(p)
        names.append(p)
    return names


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*', default=[])
    ap.add_argument('--out', default=os.path.expanduser('~/.retro-fleet/w98vm/sweep'))
    ap.add_argument('--settle', default='12,30,50')
    ap.add_argument('--resume', action='store_true',
                    help='skip shortcuts already in this --out folder\'s results.json')
    a = ap.parse_args()
    settle = [int(x) for x in a.settle.split(',')]
    os.makedirs(a.out, exist_ok=True)
    res_path = os.path.join(a.out, 'results.json')
    results = json.load(open(res_path)) if os.path.exists(res_path) else {}

    c = await connect()
    await ensure_helpers(c)
    await agent_pids(c)
    if not AGENT_PIDS:
        raise SystemExit('could not find the agent process - refusing to close windows blind')
    todo = await shortcuts(c)
    if a.only:
        todo = [t for t in todo if any(o.lower() in t[0].lower() for o in a.only)]
    print('%d shortcut(s) to test' % len(todo), flush=True)
    for n, (name, target) in enumerate(todo, 1):
        slug = re.sub(r'[^A-Za-z0-9]+', '_', name.rsplit('.', 1)[0])[:40]
        if a.resume and name in results:
            print('%3d/%d %-40s %s (from an earlier run)' % (n, len(todo), name[:40], results[name]['summary']), flush=True)
            continue
        r = {'shortcut': name, 'target': target, 'frames': [], 'notes': []}
        if await is_real_dos(c, target):
            # 2026-12-19: launching one restarts the PC into DOS - the agent is
            # gone, the game runs, and the sweep read that as a dead VM and
            # power-cycled it mid-game. dostrial.py --pif is the test for these.
            r['summary'] = 'real-dos-skipped'
            r['notes'].append('real-DOS title (RDGAME.BAT beside the launcher): test with dostrial.py --pif')
            results[name] = r
            json.dump(results, open(res_path, 'w'), indent=1)
            print('%3d/%d %-40s %s' % (n, len(todo), name[:40], r['summary']), flush=True)
            continue
        try:
            left = await close_all(c)
            if left:
                r['notes'].append('left over before launch: %s' % left)
            await glreset(c)
            base = emulated(shot(os.path.join(a.out, '_base.png')))
            before = await procs(c)
            await cmd(c, 'LAUNCH C:\\WINDOWS\\COMMAND\\START.EXE "%s\\%s"' % (DESK, name))
            t0 = time.time()
            for t in settle:
                await asyncio.sleep(max(0, t - (time.time() - t0)))
                png = os.path.join(a.out, '%03d-%s-%02ds.png' % (n, slug, t))
                v = judge(shot(png), base)
                ws, fg = await winlist(c)
                gw = game_windows(ws)
                if any(w['class'] == '#32770' for w in gw):
                    v = 'error-dialog'
                r['frames'].append({'t': t, 'png': png, 'verdict': v, 'windows': gw})
            now = await procs(c)
            new = [p for p in now if p not in before
                   and re.split(r'[\\/]', p)[-1] not in SKIP_PROCS]    # PROCLIST names are full paths
            r['new_processes'] = new
            left = await close_all(c)
            for p in new:
                try:
                    await cmd(c, 'PROCKILL %s' % now[p])
                except Exception as e:
                    r['notes'].append('PROCKILL %s: %s' % (p, e))
            await asyncio.sleep(4)
            g = await glreset(c)              # a killed Glide game leaves its last frame on screen
            if not g.startswith('OK'):
                r['notes'].append('GLRESET: ' + g)
            left = await close_all(c)
            if left:
                r['notes'].append('could not close: %s' % left)
        except Exception as e:
            r['notes'].append('agent lost (%s: %s) - VM reset' % (type(e).__name__, e))
            try:
                await c.close()
            except Exception:
                pass
            c = await reset_vm()
            await agent_pids(c)
        r['summary'] = 'renders' if any(f['verdict'] == 'renders' for f in r['frames']) else \
            (r['frames'][-1]['verdict'] if r['frames'] else 'not-run')
        results[name] = r
        json.dump(results, open(res_path, 'w'), indent=1)
        print('%3d/%d %-40s %s %s' % (n, len(todo), name[:40], r['summary'],
                                      '; '.join(r['notes'])[:120]), flush=True)
    await c.close()
    rows = [results[k] for k in sorted(results)]
    for p in sheet(rows, a.out):
        print('sheet', p)


if __name__ == '__main__':
    asyncio.run(main())
