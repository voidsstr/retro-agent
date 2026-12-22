"""clip2_band_probe.py - DOOM 3 NV10 design, S0c review round (2026-12-22,
clean-room lane). Evidence for finding F8, not a suite test.

The review asked for test_wide_angle_rows' G-clipped-at-2 bound at 70 degrees
to stop below the design's 0.66 (it ended at 0.66). The new bound is
0.45..0.65. A code mutant shows the tightening only if it puts clip2 at 70
degrees in the band (0.65, 0.66], which the old bound accepts and the new one
refuses. This applies each variant to a COPY of nvspec_model.py (in WORKDIR,
never the worktree), runs the test's own pool (64 sets, POOL_SEED, effective
lobe on) and prints clip2 at 70/2 and 70/8, and whether the same test's x4
bounds would refuse the variant anyway. The tilt-law median is a continuous
parameter, so it is swept finely around the values where clip2 crosses 0.65.

    python3 clip2_band_probe.py WORKDIR
"""
import importlib.util
import os
import sys

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    '../../../../../tools/nvspec_model.py')
SRC = open(TOOL).read()

VARIANTS = [
    ('as written', None, None),
    ('R_c without the 3-degree margin (S4)',
     '    return math.tan(math.radians(min(c + 3.0, 80.0)))',
     '    return math.tan(math.radians(min(c, 80.0)))'),
    ('R_c with a 5-degree margin',
     '    return math.tan(math.radians(min(c + 3.0, 80.0)))',
     '    return math.tan(math.radians(min(c + 5.0, 80.0)))'),
    ('bilinear without the half-texel offset (S5)',
     '    x = (np.asarray(u) + R) / (2.0 * R) * n - 0.5\n    y = (np.asarray(v) + R) / (2.0 * R) * n - 0.5',
     '    x = (np.asarray(u) + R) / (2.0 * R) * n\n    y = (np.asarray(v) + R) / (2.0 * R) * n'),
    ('ratio expanded without repeating its top bits (S6)',
     '    return (v6 << 2) | (v6 >> 4)', '    return v6 << 2'),
    ('ratio truncated to 5 bits (S7)', ').astype(np.int64) >> 2', ').astype(np.int64) >> 3 << 1'),
    ('ratio kept at 8 bits',
     '        v6 = np.clip(np.round(255.0 * G / shift), 0, 255).astype(np.int64) >> 2\n',
     '        return np.clip(np.round(255.0 * G / shift), 0, 255).astype(np.int64)\n'),
    ('ratio floored, not rounded, before the 6-bit cut',
     'np.clip(np.round(255.0 * G / shift), 0, 255)', 'np.clip(np.floor(255.0 * G / shift), 0, 255)'),
    ('G = 1 fallback below 1/8, not 1/16', 'if denom >= 1.0 / 16.0 else', 'if denom >= 1.0 / 8.0 else'),
    ('G = 1 fallback below 1/64', 'if denom >= 1.0 / 16.0 else', 'if denom >= 1.0 / 64.0 else'),
    ('table truncated, not rounded',
     '    tab = np.round(255.0 * fn(theta_of(uu, vv))).astype(np.int64)',
     '    tab = np.floor(255.0 * fn(theta_of(uu, vv))).astype(np.int64)'),
    ('ratio_output without the shift',
     '    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)',
     '    out = np.floor(table_val * e8 / 255.0 + 1e-9)'),
    ('ratio_output over 256',
     '    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)',
     '    out = np.floor(table_val * e8 * shift / 256.0 + 1e-9)'),
    ('ratio_output rounded (Z1)',
     '    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)',
     '    out = np.round(table_val * e8 * shift / 255.0)'),
    ('ratio_output ceiling',
     '    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)',
     '    out = np.ceil(table_val * e8 * shift / 255.0 - 1e-9)'),
    ('ratio at theta0 from f, not f_c',
     '        G = ratio_G(self.N, h0, float(f_c(theta0, c)), clip)',
     '        G = ratio_G(self.N, h0, float(f_deg(theta0)), clip)'),
    ('normals not stored as 8-bit texels (S10)', '    return expand(texel(n))', '    return n'),
] + [('tilt law median %s degrees' % m, 'MEDIAN_TILT = 19.6', 'MEDIAN_TILT = %s' % m)
     for m in ('15.0', '18.0', '18.3', '18.35', '18.4', '18.45', '18.5', '18.6', '18.8', '19.0', '21.0', '23.0', '25.0', '30.0')] \
  + [('tilt cap %s degrees' % c, 'TILT_CAP = 70.0', 'TILT_CAP = %s' % c) for c in ('60.0', '80.0', '90.0')] \
  + [('pool seed 8', 'POOL_SEED = 7 ', 'POOL_SEED = 8 ')]

# test_wide_angle_rows' x4 bounds (a variant outside them is refused there anyway)
X4 = {(55, 2): (0.94, 0.99), (60, 2): (0.94, 0.99), (65, 2): (0.94, 0.99),
      (55, 8): (0.86, 0.93), (60, 8): (0.86, 0.93), (65, 8): (0.83, 0.90),
      (70, 2): (0.78, 0.90), (70, 8): (0.70, 0.80)}


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    print('nvspec_model.py read from %s' % os.path.normpath(TOOL))
    print('%-52s %-15s %-15s %s' % ('variant', 'clip2 70/2', 'clip2 70/8', 'verdict'))
    in_band = []
    x4_ok = set()
    for k, (tag, old, new) in enumerate(VARIANTS):
        src = SRC
        if old is not None:
            if SRC.count(old) != 1:
                print('%-52s TARGET FOUND %d TIMES' % (tag, SRC.count(old)))
                continue
            src = SRC.replace(old, new)
        path = os.path.join(work, 'probe_%02d.py' % k)
        with open(path, 'w') as fh:
            fh.write(src)
        spec = importlib.util.spec_from_file_location('probe_%02d' % k, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        w = {(r['theta0'], r['spread']): r for r in
             m.pooled('wide', m.WIDE_CELLS, 64, effective=True)}
        c2 = [w[(70, s)]['energy_clip2'] for s in (2, 8)]
        band = [0.65 < v <= 0.66 for v in c2]
        x4_out = [c for c, (lo, hi) in X4.items() if not lo <= w[c]['energy_x4'] <= hi]
        if any(band):
            in_band.append(tag)
        if not x4_out:
            x4_ok.add(tag)
        verdict = ('IN THE BAND' if any(band) else 'not in (0.65, 0.66]') + \
                  ('; x4 outside its bound at %s' % ', '.join('%d/%d' % c for c in x4_out)
                   if x4_out else '')
        print('%-52s %-15.4f %-15.4f %s' % (tag, c2[0], c2[1], verdict), flush=True)
    print('variants with clip2 at 70 degrees in (0.65, 0.66]: %s' % (', '.join(in_band) or 'none'))
    print('of those, variants the x4 bounds of the same test accept: %s'
          % (', '.join(t for t in in_band if t in x4_ok) or 'none'))


if __name__ == '__main__':
    main()
