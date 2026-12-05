"""Close the DOS boxes a Win9x fleet box has open, so a restart is not held up.

WHY. On 2026-12-05 `.243` (Win98 SE) was restarted through safe-reboot.py and
never came back: the agent kept answering, Windows never went down, and the
screen showed a command window that was still open. Win98 will not shut down
while a DOS VM is running a program (a batch at `start /w`, an idle
COMMAND.COM prompt). It raises "Windows cannot shut down this program
automatically" whose DEFAULT button is No - so an unattended shutdown waits
forever. The agent's REBOOT cannot help: killing the app does not close its
DOS VM cleanly (handlers.c, WIN9x POWER), so it deliberately kills nothing.

So before a Win9x reboot we close every DOS box that is not the agent's own,
answer the dialog each one raises, and refuse to reboot if any is still open.
The window-closing logic is the Win98 build VM's (scripts/vm/win98/sweep.py
close_all, proven there on 2026-09-30); this is the same logic for any host.

    python3 scripts/fleet/win9xclose.py <ip>      # close them now, report
"""
import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = 'retro-agent-secret'
HELPER_DIR = Path(os.path.expanduser('~/.retro-fleet/w98vm'))
WINKEY = 'WINKEY9X.EXE'
# Windows' own windows that are never ours to close
SHELL_TITLES = {'Program Manager', 'retro_chat', 'Welcome to Windows 98'}


def is_win9x(greeting_os):
    """The agent greets with 'Win<major>.<minor>.<build>'; 9x is major 4."""
    return bool(re.match(r'Win4\.', greeting_os or ''))


def agent_pids(proclist_json):
    """WINLIST reports a SIGNED pid, PROCLIST the same pid unsigned; compare
    modulo 2**32. The agent's console is retitled with its last command, so it
    can only be excluded by pid - closing it would kill the agent."""
    j = json.loads(proclist_json)
    lst = j if isinstance(j, list) else j.get('processes', [])
    return {int(p['pid']) & 0xFFFFFFFF for p in lst
            if re.search(r'retro_(agent|chat)', p.get('name') or '', re.I)}


def foreign(windows, mine):
    """DOS boxes (class tty) and dialogs (#32770) that are not the agent's."""
    out = []
    for w in windows:
        if w.get('pid') is not None and (int(w['pid']) & 0xFFFFFFFF) in mine:
            continue
        t = w.get('title', '')
        if t in SHELL_TITLES or t.startswith('Retro Remote'):
            continue
        if w.get('class') in ('tty', '#32770'):
            out.append({'title': t, 'class': w.get('class')})
    return out


def answer_for(dialog_title, tty_titles):
    """Which key a dialog gets. A dialog titled like a DOS box is "terminate
    it now?" with DEFAULT No - it gets Y. "Program Requires MS-DOS Mode" Yes
    REWRITES the shortcut - N. Anything else: its default button."""
    if dialog_title in tty_titles:
        return 'Y'
    if 'MS-DOS Mode' in dialog_title:
        return 'N'
    return 'RETURN'


async def _cmd(c, text, timeout=60):
    return await asyncio.wait_for(c.command_text(text), timeout)


async def ensure_winkey(c):
    """UIKEY types into the FOCUSED window, which a background DOS box rarely
    is; WINKEY9X finds a window by title and posts WM_CLOSE / one key."""
    have = {e['name'].upper() for e in json.loads(await _cmd(c, 'DIRLIST C:\\RETRO_AGENT'))}
    if WINKEY in have:
        return
    HELPER_DIR.mkdir(parents=True, exist_ok=True)
    exe = HELPER_DIR / WINKEY
    if not exe.is_file():
        subprocess.run(['i686-w64-mingw32-gcc', '-O1', '-march=i586', '-mwindows', '-nostdlib',
                        '-fno-builtin', '-e', '_start@0', '-o', str(exe),
                        str(REPO / 'scripts/fleet/win9x/winkey9x.c'), '-lkernel32', '-luser32', '-s'],
                       check=True)
    data = exe.read_bytes()
    await c.send_command('UPLOAD C:\\RETRO_AGENT\\' + WINKEY, binary_payload=data)
    if await asyncio.wait_for(c.command_binary('DOWNLOAD C:\\RETRO_AGENT\\' + WINKEY), 60) != data:
        raise RuntimeError(WINKEY + ' did not upload intact')


async def close_dos_boxes(c, rounds=10, log=print):
    """Close every foreign DOS box and answer its dialogs. Returns what is
    STILL open (titles) - empty means safe to shut down."""
    mine = agent_pids(await _cmd(c, 'PROCLIST'))
    if not mine:
        raise RuntimeError('could not find the agent process - refusing to close windows blind')
    await ensure_winkey(c)
    for _ in range(rounds):
        j = json.loads(await _cmd(c, 'WINLIST'))
        live = foreign(j.get('windows', []), mine)
        if not live:
            return []
        fg = j.get('foreground', {})
        dlg = [w for w in live if w['class'] == '#32770']
        if dlg:
            d = dlg[0]
            key = answer_for(d['title'], {w['title'] for w in live if w['class'] == 'tty'})
            log(f'  dialog "{d["title"]}": pressing {key}')
            if fg.get('title') == d['title'] and fg.get('class') == '#32770':
                await _cmd(c, 'UIKEY ' + key)
            else:
                await _cmd(c, 'LAUNCH C:\\RETRO_AGENT\\%s "%s" %s' % (WINKEY, d['title'][:40], key))
        else:
            log(f'  closing DOS box "{live[0]["title"]}"')
            await _cmd(c, 'LAUNCH C:\\RETRO_AGENT\\%s "%s" CLOSE' % (WINKEY, live[0]['title'][:40]))
        await asyncio.sleep(4)
    j = json.loads(await _cmd(c, 'WINLIST'))
    return [w['title'] for w in foreign(j.get('windows', []), mine)]


async def main(ip):
    c = RetroConnection(ip, 9898)
    await asyncio.wait_for(c.connect(SECRET), timeout=30)
    try:
        left = await close_dos_boxes(c)
    finally:
        await c.close()
    print('still open:', left or 'nothing')
    return 1 if left else 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1])))
