"""Characterise the candidate's remaining differences from 3dfx in matched frame pairs (565 steps)."""
import json, sys, glob
import numpy as np
from PIL import Image
X, Y, A, off = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
def load(d, n):
    return np.asarray(Image.open('%s/shot_%04d.png' % (d, n)).convert('RGB')).astype(int)
def to565(a):
    return np.stack([a[..., 0] >> 3, a[..., 1] >> 2, a[..., 2] >> 3], -1)
def dilate(mask, r):
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out
frames = sorted(int(p.split('_')[-1][:4]) for p in glob.glob(X + '/shot_*.png'))
tot = dict(px_diff=0, steps=np.zeros((3, 5), int), on_mask_B=np.zeros(3), on_mask_A=np.zeros(3), n_mask=0,
           off_mask_A=np.zeros(3), off_mask_B=np.zeros(3), n_off=0)
rows = []
for n in frames:
    b, s, a = load(X, n), load(Y, n + off), load(A, n)
    b5, s5, a5 = to565(b), to565(s), to565(a)
    d = b5 - s5
    diff = (d != 0).any(-1)
    tot['px_diff'] += int(diff.sum())
    for c in range(3):
        for k, v in enumerate((-2, -1, 0, 1, 2)):
            if v in (-2, 2):
                tot['steps'][c, k] += int(((d[..., c] <= -2) if v == -2 else (d[..., c] >= 2))[diff].sum())
            else:
                tot['steps'][c, k] += int((d[..., c] == v)[diff].sum())
    # neighbourhood of the residual: where the candidate differs, dilated 4 px
    m = dilate(diff, 4)
    tot['on_mask_B'] += (b5 - s5)[m].sum(0); tot['on_mask_A'] += (a5 - s5)[m].sum(0); tot['n_mask'] += int(m.sum())
    tot['off_mask_B'] += (b5 - s5)[~m].sum(0); tot['off_mask_A'] += (a5 - s5)[~m].sum(0); tot['n_off'] += int((~m).sum())
    rows.append((n, int(diff.sum()), [int(x) for x in (d[diff] < 0).sum(0)], [int(x) for x in (d[diff] > 0).sum(0)]))
out = {
    'frames': len(frames),
    'pixels_differing_565': tot['px_diff'],
    'per_channel_step_histogram_over_differing_pixels': {
        ch: dict(zip(('<=-2', '-1', '0', '+1', '>=+2'), [int(x) for x in tot['steps'][i]])) for i, ch in enumerate('RGB')},
    'mean_565_step_vs_3dfx_near_residual_candidate': [round(float(x), 4) for x in tot['on_mask_B'] / tot['n_mask']],
    'mean_565_step_vs_3dfx_near_residual_old_default': [round(float(x), 4) for x in tot['on_mask_A'] / tot['n_mask']],
    'mean_565_step_vs_3dfx_elsewhere_candidate': [round(float(x), 6) for x in tot['off_mask_B'] / tot['n_off']],
    'mean_565_step_vs_3dfx_elsewhere_old_default': [round(float(x), 6) for x in tot['off_mask_A'] / tot['n_off']],
    'near_residual_px': tot['n_mask'], 'elsewhere_px': tot['n_off'],
    'per_frame': [dict(frame=r[0], px=r[1], lower_RGB=r[2], higher_RGB=r[3]) for r in rows],
}
print(json.dumps(out, indent=1))
