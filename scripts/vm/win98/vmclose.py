#!/usr/bin/env python3
"""vmclose.py - close every game window on the Win98 build VM the way sweep.py
does (WM_CLOSE + the right answer to each dialog), then hand the screen back
from the Voodoo 2. For after a trial.py --keep-open.

GLRESET runs ONLY when no program is left running outside Windows and the
agent. close_all() closes DOS boxes and dialogs; a Win32 game started from a
.pif through 'start /w' outlives the DOS box that was waiting for it. On
2026-12-15 Thief Gold was still drawing on the Voodoo 2 through Direct3D when
GLRESET opened Glide on the same board, and 86Box stopped the whole VM with a
'Fatal error: intrCtrl write 3f959a8b' (a stray write to the Voodoo's
interrupt-control register, which 86Box does not emulate). Quit the game from
its own menu first; this script then finishes the job."""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep  # noqa: E402

# PROCLIST paths are lower-cased by sweep.procs(); nothing under these is a game
SYSTEM_DIRS = ('c:\\windows\\', 'c:\\retro_agent\\')


def still_running(names):
    """The programs in a PROCLIST {path: pid} map that are not Windows, not the
    agent and not one of sweep's known helpers - i.e. a game that is still up."""
    return sorted(p for p in names
                  if p and not p.startswith(SYSTEM_DIRS)
                  and re.split(r'[\\/]', p)[-1] not in sweep.SKIP_PROCS)


async def main():
    c = await sweep.connect()
    await sweep.ensure_helpers(c)
    await sweep.agent_pids(c)
    if not sweep.AGENT_PIDS:
        raise SystemExit('could not find the agent process - refusing to close windows blind')
    left = await sweep.close_all(c)
    busy = still_running(await sweep.procs(c))
    if busy:
        print('GLRESET NOT RUN - still running: %s. Opening Glide under a game that '
              'still owns the Voodoo stopped 86Box (intrCtrl write). Quit the game '
              'from its own menu, then run this again.' % ', '.join(busy))
        print('still open:', left)
        await c.close()
        return 1
    print('GLRESET:', await sweep.glreset(c))
    left = await sweep.close_all(c)
    print('still open:', left)
    await c.close()
    return 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
