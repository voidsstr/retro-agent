"""hudburst.py <prefix> <n> - n screenshots of .124 on one connection; classify complete frames by the HUD
(health bar pixels), diff complete frames against the first complete one; save every frame."""
import asyncio, io, sys, time
sys.path.insert(0, '/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench')
from client.retro_protocol import RetroConnection
from PIL import Image, ImageChops
EVID = '/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/vcr-kmd/evidence/ss2_1204/'
HUD = (8, 428, 120, 472)       # 640x480 health/psi panel
def hud_lit(im):
    c = im.crop(HUD).convert('L')
    return sum(c.histogram()[60:]) > 200
async def main(prefix, n):
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=20)
    ref = None; out = []
    try:
        for i in range(n):
            st, d = await c.send_command('WINLIST')
            if b'System Shock 2' not in d.split(b'"foreground"')[-1][:300]:
                print('foreground is not SS2 - stop'); break
            d = await c.command_binary('SCREENSHOT 0')
            im = Image.open(io.BytesIO(d)).convert('RGB')
            if im.size != (640, 480):
                print('size', im.size); continue
            name = f'{prefix}_{i:02d}'
            im.save(EVID + name + '.png', optimize=True)
            full = hud_lit(im)
            info = ''
            if full:
                if ref is None:
                    ref = im
                else:
                    g = ImageChops.difference(ref, im).convert('L').point(lambda v: 255 if v > 32 else 0)
                    info = f'diff>32 {sum(g.histogram()[255:])} px bbox {g.getbbox()}'
            print(f'{time.strftime("%H:%M:%S")} {name} {"FULL" if full else "partial"} {info}', flush=True)
            out.append((name, full))
    finally:
        await c.close()
asyncio.run(main(sys.argv[1], int(sys.argv[2])))
