#!/usr/bin/env python3
"""s5_model_export.py - the oracle's numbers for S5's host test
(tests/native/test_icd_nv10_ratio.c), from voodoo-cleanroom/tools/nvspec_model.py
(the design's Appendix C model; numpy). Run once:

    python3 s5_model_export.py <retro-agent>/voodoo-cleanroom/tools > s5_model_export.txt

Prints, for the C test to embed:
 1. the model's 256 normals (make_normals, seed 1) as their 8-bit texels;
 2. per theta0: the model's lobe pick (pick_lobe) and its palette entries as the
    board reads them back, for section 3.5's rule ('proposed': top six bits
    round(63 G / s)) and Appendix C's own ('model': G / s rounded to 8 bits,
    truncated to 6) - G = ratio_G(N, h0_of(theta0), f_c(theta0, c), clip = s);
 3. per effective-lobe class (median tilt 10, 20, 30, 40 degrees, capped at 70):
    the model's effective curve (Model.effective_curve's algorithm: the
    azimuth mean of f over the normals) at 0, 2.5, ... 90 degrees, over 20,000
    normals drawn from the class's law (make_normals(seed 21 + c, 20000,
    median)) - stored as 8-bit texels and expanded, as make_normals does.
"""
import math
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])
import nvspec_model as m   # noqa: E402

N = m.make_normals(m.SEEDS['normals'])
tex = np.round((N + 1.0) * 255.0 / 2.0).astype(int)
assert np.allclose(m.expand(tex), N)
print('# 1. normals (make_normals seed 1) as texels r g b')
print('NORMALS', ' '.join('%d,%d,%d' % tuple(t) for t in tex))

print('# 2. theta0 lobe shift then 256 read-back entries: proposed, model')
for th in (0.0, 10.0, 20.0, 25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 50.4, 55.0, 60.0, 65.0,
           70.0, 75.0, 76.0):
    pk = m.pick_lobe(th)
    if pk is None:
        print('PICK %.1f none' % th)
        continue
    c, s = pk
    h0 = m.h0_of(th)
    G = m.ratio_G(N, h0, float(m.f_c(th, c)), s)
    ep = m.encode_ratio(G, s, 'proposed')
    em = m.encode_ratio(G, s, 'model')
    print('PICK %.1f %d %d' % (th, m.LOBES.index(c), s))
    print('EP %.1f %s' % (th, ' '.join(str(int(v)) for v in ep)))
    print('EM %.1f %s' % (th, ' '.join(str(int(v)) for v in em)))
print('# half thresholds', ' '.join('%.6f' % m.half_threshold(c) for c in m.LOBES))

print('# 3. effective curves, 20000 normals per class law, azimuths 360')
phi = np.linspace(0.0, 2.0 * math.pi, 360, endpoint=False)
ths = np.arange(0.0, 90.0 + 1e-9, 2.5)
for c in range(4):
    med = 10.0 * (c + 1)
    Nc = m.make_normals(21 + c, 20000, med, m.TILT_CAP)
    vals = []
    for t in ths:
        H = m.dirs_at(np.full(len(phi), t), phi)
        acc = 0.0
        for k in range(0, len(Nc), 2000):
            acc += m.f(H @ Nc[k:k + 2000].T).sum()
        vals.append(acc / (len(phi) * len(Nc)))
    print('EFF %d %s' % (c, ' '.join('%.6f' % v for v in vals)))
