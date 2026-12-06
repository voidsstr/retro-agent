"""fpsring.py <ring.tsv> - in-game fps for each D3D context: triangles / tris-per-frame over
[first 'combine' entry, the next mode set] (the ESC menu switches to 640x480), plus flips."""
import re, sys
sys.path.insert(0, '/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/vcr-kmd/tools')
import vcrlog
hdr, rows = vcrlog.parse_tsv(open(sys.argv[1], encoding='utf-8', errors='replace').read())
EV = vcrlog.load_events()
lines = [vcrlog.format_entry(e, EV) for e in rows]
def t_of(s):
    return float(s.split()[1].rstrip('s'))
ctx = None
for s in lines:
    if 'ContextCreate' in s:
        ctx = {'create': t_of(s), 'line': s.strip()[:160]}
    elif ctx and 'combine' in s and 'first' not in ctx and re.search(r'combine \d+:', s):
        ctx['first'] = t_of(s)
    elif ctx and 'MODESET_BEGIN' in s and 'mode ' in s and 'first' in ctx and 'esc' not in ctx:
        ctx['esc'] = t_of(s)
    elif ctx and 'gone:' in s:
        m = re.search(r'gone: (\d+) DrawPrimitives2, (\d+) triangles', s)
        dp2, tris = int(m.group(1)), int(m.group(2))
        span = ctx.get('esc', t_of(s)) - ctx.get('first', ctx['create'])
        print(ctx['line'])
        print(f"  in-game {span:.2f} s, {tris} triangles, {dp2} DP2; at 1057 tris/frame: {tris/1057:.0f} frames = {tris/1057/span:.2f} fps")
    elif 'flips ' in s and 'retrace' in s:
        print('  ' + s.strip()[60:200])
