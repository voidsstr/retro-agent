#!/usr/bin/env python3
"""h9_modules.py <image> <label> - the DLLs a running game on .124 has loaded (`tasklist /m`),
saved as <label>_modules.txt, and the 3dfx / Glide / splash ones named. The AmigaMerlin removal's
rule (docs/amigamerlin-removal.md section 4): after each removal, no game loads an AmigaMerlin DLL."""
import asyncio
import sys

sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection  # noqa: E402

AM31 = ('3dfxspl2.dll', '3dfxspl3_am31.dll', 'glide3x_am31.dll', 'glide2x_am31.dll', '3dfxogl.dll',
        '3dfxspl2_am31.dll', '3dfxvs.dll')


async def m(image, label):
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    try:
        out = await c.command_text('EXEC tasklist /m /fi "IMAGENAME eq %s"' % image, timeout=60)
    finally:
        await c.close()
    open(label + '_modules.txt', 'w').write(out)
    mods = [w.strip(',') for w in out.replace(',', ' ').split() if w.lower().strip(',').endswith('.dll')]
    hit = [w for w in mods if any(k in w.lower() for k in ('3dfx', 'glide', 'spl'))]
    am = [w for w in mods if w.lower() in AM31]
    print('modules of %s (%d DLLs): 3dfx/Glide/splash = %s; AmigaMerlin = %s'
          % (image, len(mods), ', '.join(hit) or 'none', ', '.join(am) or 'NONE'))
    return 1 if am else 0


sys.exit(asyncio.run(m(sys.argv[1], sys.argv[2])))
