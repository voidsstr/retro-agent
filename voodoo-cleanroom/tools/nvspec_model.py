#!/usr/bin/env python3
"""nvspec_model.py - the host model of DOOM 3's NV10 specular term (P4).

Clean-room lane (voodoo-cleanroom), DOOM 3 NV10 design
voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, step S0c
(2026-12-22): Appendix C's scratch model rebuilt as a committed, seeded tool.
Python 3 + numpy. Host only; nothing here touches a box or the share.

What it computes (sections 3.3-3.6 and Appendix C of the design):
  * f, the specular term NV10's P4 program computes from x = N.H
    (p = clamp(2x - 1), q = max(0, p)^2, F = max(0, clamp(2q - 1)));
  * the lobe tables T_c(u, v) = f_c(1 / sqrt(1 + u^2 + v^2)) over
    [-R_c, R_c]^2, 8-bit, zero outer ring, bilinear, and their error against
    f_c at random directions (max; where F > 0.1; inside the lobe's served band);
  * the coherent-draw table: per (theta0, spread) cell, the mean of the exact
    F, of the GeForce2 model, of "ratio x 31.4-degree lobe only" and of
    "ratio x lobe set", their mean errors, and the energy kept;
  * the wide-angle table (theta0 from 50 to 70 degrees): the 75-degree lobe
    with G clipped at 2, with G <= 4 and a x4 shift, a 90-degree lobe, and the
    effective lobe;
  * the incoherent table: exact, flat lobe (G = 1), effective lobe, GeForce2.

Choices the design does not state, made here and printed with the results
(a reader comparing with the design's numbers should know them):
  * normal texel = round(127.5 (n + 1)), expanded 2 t / 255 - 1, no renormalise;
  * a texel's value is taken at its centre, (i + 1/2) 2R / n - R;
  * the table error compares the unrounded bilinear value with 255 f_c;
  * in the pipeline the bilinear value is kept fractional and only the
    product with the ratio is truncated to 8 bits;
  * the effective lobe is a 64x64 table over [-tan 80, tan 80]^2 of the
    azimuth-averaged mean of f over the 256 normals;
  * random numbers: numpy's default_rng with the seeds in SEEDS.

Usage:
  nvspec_model.py                 print every table
  nvspec_model.py --pooled N      also pool the coherent and wide cells over N
                                  normal sets (the figures the test pins)
  nvspec_model.py --json PATH     also write the numbers as JSON
  nvspec_model.py --seed-sweep N  re-run the sampled tables with N seeds
"""

import argparse
import json
import math
import sys

import numpy as np

F_CUT = 31.4                    # degrees: where f reaches 0 (31.3997)
LOBES = (31.4, 45.0, 60.0, 75.0)
CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 128}
SINGLE_R = 0.64                 # the first draft's single 31.4-degree table
EFFECTIVE_R = math.tan(math.radians(80.0))
MEDIAN_TILT = 19.6              # degrees, r12's figure for demo1's normal maps
TILT_CAP = 70.0
SEEDS = {'normals': 1, 'coherent': 2, 'wide': 3, 'incoherent': 4, 'tables': 5}

COHERENT_CELLS = [(t, s) for t in (0, 10, 20, 25, 30, 35, 40, 50) for s in (2, 8)]
WIDE_CELLS = [(t, s) for t in (50, 55, 60, 65, 70) for s in (2, 8)]
INCOHERENT_RANGES = [(0, 20), (20, 40), (40, 60), (0, 60)]


# --- the term --------------------------------------------------------------------

def f(x):
    """NV10's P4: x = N.H -> F, as the combiner stages compute it (design 3.3)."""
    x = np.asarray(x, dtype=float)
    p = np.clip(2.0 * x - 1.0, -1.0, 1.0)
    q = np.maximum(0.0, p) ** 2
    return np.maximum(0.0, np.clip(2.0 * q - 1.0, -1.0, 1.0))


def f_deg(theta):
    return f(np.cos(np.radians(theta)))


def f_c(theta, c):
    """The lobe with cut-off c: f's curve stretched so that it ends at c."""
    theta = np.asarray(theta, dtype=float)
    return np.where(theta < c, f_deg(theta * F_CUT / c), 0.0)


def R_c(c):
    return math.tan(math.radians(min(c + 3.0, 80.0)))


def half_threshold(c):
    """The largest theta0 with f_c(theta0) >= 1/2."""
    x = (2.0 + math.sqrt(3.0)) / 4.0          # 8x^2 - 8x + 1 = 1/2
    return math.degrees(math.acos(x)) * c / F_CUT


def pick_lobe(theta0):
    """(c, shift) of section 3.5's rule, or None beyond 75 degrees."""
    for c in LOBES:
        if theta0 <= half_threshold(c):
            return c, 2
    if theta0 <= 75.0:
        return 75.0, 4
    return None


# --- tables ------------------------------------------------------------------------

def theta_of(u, v):
    return np.degrees(np.arctan(np.sqrt(np.asarray(u) ** 2 + np.asarray(v) ** 2)))


def make_table(fn, n, R):
    """An n x n 8-bit table of fn(theta) over [-R, R]^2, zero outer ring."""
    centres = (np.arange(n) + 0.5) * (2.0 * R / n) - R
    uu, vv = np.meshgrid(centres, centres)            # [row = v][col = u]
    tab = np.round(255.0 * fn(theta_of(uu, vv))).astype(np.int64)
    tab[0, :] = tab[-1, :] = tab[:, 0] = tab[:, -1] = 0
    return np.clip(tab, 0, 255)


def lobe_table(c, n, R=None):
    R = R_c(c) if R is None else R
    return make_table(lambda th: f_c(th, c), n, R), R


def bilinear(tab, R, u, v):
    """Clamped bilinear sample, in table units (0..255, fractional)."""
    n = tab.shape[0]
    x = (np.asarray(u) + R) / (2.0 * R) * n - 0.5
    y = (np.asarray(v) + R) / (2.0 * R) * n - 0.5
    x0f, y0f = np.floor(x), np.floor(y)
    fx, fy = x - x0f, y - y0f
    x0, y0 = x0f.astype(np.int64), y0f.astype(np.int64)
    x1, y1 = np.clip(x0 + 1, 0, n - 1), np.clip(y0 + 1, 0, n - 1)
    x0, y0 = np.clip(x0, 0, n - 1), np.clip(y0, 0, n - 1)
    t = tab.astype(float)
    return (t[y0, x0] * (1 - fx) * (1 - fy) + t[y0, x1] * fx * (1 - fy) +
            t[y1, x0] * (1 - fx) * fy + t[y1, x1] * fx * fy)


def sample_dir(tab, R, H):
    """The table at the projective position of each direction H (rows); 0 where
    Hz <= 0 (W clamp and the zero ring)."""
    H = np.asarray(H, dtype=float)
    hz = H[:, 2]
    safe = np.where(hz > 1e-9, hz, 1.0)
    val = bilinear(tab, R, H[:, 0] / safe, H[:, 1] / safe)
    return np.where(hz > 1e-9, val, 0.0)


def served_band(c):
    """theta0 range that picks lobe c, widened by the 10-degree spread limit."""
    lo = 0.0
    for prev in LOBES:
        if prev == c:
            break
        lo = half_threshold(prev)
    hi = half_threshold(c) if c != LOBES[-1] else 75.0
    return (max(0.0, lo - 10.0) if lo else 0.0), (hi + 10.0 if c != LOBES[-1] else hi)


def table_error(c, n, R=None, samples=150_000, seed=SEEDS['tables']):
    """Max |bilinear - 255 f_c| (LSB) over random (u, v) in the square: overall,
    where f_c > 0.1, and where f_c > 0.1 inside the served band."""
    tab, R = lobe_table(c, n, R)
    rng = np.random.default_rng(seed)
    u = rng.uniform(-R, R, samples)
    v = rng.uniform(-R, R, samples)
    th = theta_of(u, v)
    want = 255.0 * f_c(th, c)
    err = np.abs(bilinear(tab, R, u, v) - want)
    lit = want > 25.5
    lo, hi = served_band(c)
    band = lit & (th >= lo) & (th <= hi)
    return {'lobe': c, 'size': n, 'R': R, 'max': float(err.max()),
            'f_gt_0.1': float(err[lit].max()), 'band': [lo, hi],
            'band_f_gt_0.1': float(err[band].max())}


def table_error_dense(c, n, R=None, sub=16):
    """The same three maxima on a regular grid of sub x sub points per texel
    (texel centres and edges included): deterministic, no seed. The sampled
    maxima above are lower bounds of these."""
    tab, R = lobe_table(c, n, R)
    g = np.linspace(-R, R, n * sub + 1)
    lo, hi = served_band(c)
    worst = [0.0, 0.0, 0.0]
    for rows in np.array_split(np.arange(len(g)), 32):
        uu, vv = np.meshgrid(g, g[rows])
        u, v = uu.ravel(), vv.ravel()
        th = theta_of(u, v)
        want = 255.0 * f_c(th, c)
        err = np.abs(bilinear(tab, R, u, v) - want)
        lit = want > 25.5
        band = lit & (th >= lo) & (th <= hi)
        worst[0] = max(worst[0], float(err.max()))
        if lit.any():
            worst[1] = max(worst[1], float(err[lit].max()))
        if band.any():
            worst[2] = max(worst[2], float(err[band].max()))
    return {'lobe': c, 'size': n, 'R': R, 'max': worst[0], 'f_gt_0.1': worst[1],
            'band': [lo, hi], 'band_f_gt_0.1': worst[2]}


# --- normals, directions, the GeForce2 -----------------------------------------------

def texel(v):
    return np.clip(np.round(127.5 * (np.asarray(v, dtype=float) + 1.0)), 0, 255)


def expand(t):
    return 2.0 * np.asarray(t, dtype=float) / 255.0 - 1.0


def make_normals(seed=SEEDS['normals'], count=256, median=MEDIAN_TILT, cap=TILT_CAP):
    """256 normals: Rayleigh tilt with the given median, capped; uniform
    azimuth; stored as 8-bit texels and expanded (what the combiner sees)."""
    rng = np.random.default_rng(seed)
    sigma = median / math.sqrt(2.0 * math.log(2.0))
    tilt = np.minimum(rng.rayleigh(sigma, count), cap)
    az = rng.uniform(0.0, 2.0 * math.pi, count)
    t, a = np.radians(tilt), az
    n = np.stack([np.sin(t) * np.cos(a), np.sin(t) * np.sin(a), np.cos(t)], axis=1)
    return expand(texel(n))


def h0_of(theta0):
    t = math.radians(theta0)
    return np.array([math.sin(t), 0.0, math.cos(t)])


def turn(h0, delta_deg, phi):
    """h0 turned by delta (degrees) towards azimuth phi about h0."""
    h0 = np.asarray(h0, dtype=float)
    a = np.array([0.0, 1.0, 0.0]) if abs(h0[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(h0, a)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(h0, e1)
    d = np.radians(np.asarray(delta_deg, dtype=float))[:, None]
    p = np.asarray(phi, dtype=float)[:, None]
    return np.cos(d) * h0 + np.sin(d) * (np.cos(p) * e1 + np.sin(p) * e2)


def dirs_at(theta_deg, phi):
    t = np.radians(np.asarray(theta_deg, dtype=float))
    p = np.asarray(phi, dtype=float)
    return np.stack([np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)], axis=1)


def geforce2(N, H):
    """N (8-bit expanded) against H as an 8-bit expanded cube texel; x, p, q
    rounded to steps of 1/255; F truncated to 8 bits."""
    hq = expand(texel(H))
    x = np.clip(np.round(np.sum(N * hq, axis=1) * 255.0) / 255.0, -1.0, 1.0)
    p = np.round(np.clip(2.0 * x - 1.0, -1.0, 1.0) * 255.0) / 255.0
    q = np.round(np.maximum(0.0, p) ** 2 * 255.0) / 255.0
    F = np.maximum(0.0, np.clip(2.0 * q - 1.0, -1.0, 1.0))
    return np.floor(F * 255.0 + 1e-9) / 255.0


# --- our P4 --------------------------------------------------------------------------

def encode_ratio(G, shift, rule='model'):
    """The palette entry as the board keeps it (8 bits back from 6).
    'model': G/shift rounded to 8 bits, truncated to 6 (Appendix C).
    'proposed': the top six bits = round(63 G/shift) (section 3.5)."""
    G = np.asarray(G, dtype=float)
    if rule == 'model':
        v6 = np.clip(np.round(255.0 * G / shift), 0, 255).astype(np.int64) >> 2
    else:
        v6 = np.clip(np.round(63.0 * G / shift), 0, 63).astype(np.int64)
    return (v6 << 2) | (v6 >> 4)


def ratio_output(table_val, e8, shift):
    """8-bit table value x palette alpha, shifted, truncated to 8 bits."""
    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)
    return np.minimum(out, 255.0) / 255.0


def ratio_G(N, h0, denom, clip):
    G = f(N @ h0) / denom if denom >= 1.0 / 16.0 else np.ones(len(N))
    return np.minimum(G, clip)


class Model:
    def __init__(self, normals_seed=SEEDS['normals'], sizes=None, rule='model',
                 eff_step=0.25, eff_azimuths=360):
        self.N = make_normals(normals_seed)
        self.sizes = dict(CHOSEN_SIZE if sizes is None else sizes)
        self.rule = rule
        self.eff_step, self.eff_azimuths = eff_step, eff_azimuths
        self._tabs = {}
        self._eff = None

    def table(self, c, n=None, R=None):
        n = self.sizes.get(c, 128) if n is None else n
        key = (c, n, R)
        if key not in self._tabs:
            self._tabs[key] = lobe_table(c, n, R)
        return self._tabs[key]

    # the effective lobe: azimuth-averaged mean of f over the normals
    def effective_curve(self):
        step, azimuths = self.eff_step, self.eff_azimuths
        if self._eff is None:
            th = np.arange(0.0, 90.0 + step / 2, step)
            phi = np.linspace(0.0, 2.0 * math.pi, azimuths, endpoint=False)
            vals = np.empty(len(th))
            for i, t in enumerate(th):
                H = dirs_at(np.full(azimuths, t), phi)
                vals[i] = f(H @ self.N.T).mean()
            self._eff = (th, vals)
        return self._eff

    def effective(self, theta):
        th, vals = self.effective_curve()
        return np.interp(theta, th, vals)

    def effective_table(self):
        key = ('eff', 64, EFFECTIVE_R)
        if key not in self._tabs:
            self._tabs[key] = (make_table(self.effective, 64, EFFECTIVE_R), EFFECTIVE_R)
        return self._tabs[key]

    # one coherent cell
    def ours(self, k, H, h0, c, shift, clip, R=None, n=None):
        tab, R = self.table(c, n, R)
        theta0 = math.degrees(math.acos(max(-1.0, min(1.0, h0[2]))))
        G = ratio_G(self.N, h0, float(f_c(theta0, c)), clip)
        e8 = encode_ratio(G, shift, self.rule)[k]
        return ratio_output(sample_dir(tab, R, H), e8, shift)

    def draw(self, theta0, spread, samples, rng):
        k = rng.integers(0, len(self.N), samples)
        delta = rng.uniform(0.0, spread, samples)
        phi = rng.uniform(0.0, 2.0 * math.pi, samples)
        h0 = h0_of(theta0)
        return k, turn(h0, delta, phi), h0

    def coherent_cell(self, theta0, spread, samples, rng):
        k, H, h0 = self.draw(theta0, spread, samples, rng)
        exact = f(np.sum(self.N[k] * H, axis=1))
        gf = geforce2(self.N[k], H)
        single = self.ours(k, H, h0, F_CUT, 2, 2.0, R=SINGLE_R, n=64)
        c, shift = pick_lobe(theta0)
        lobe = self.ours(k, H, h0, c, shift, float(shift))
        em = exact.mean()
        return {
            'theta0': theta0, 'spread': spread, 'lobe': c, 'shift': shift,
            'exact': em, 'lobe_set': lobe.mean(),
            'err_gf2': np.abs(gf - exact).mean(),
            'err_single': np.abs(single - exact).mean(),
            'err_set': np.abs(lobe - exact).mean(),
            'energy_single': single.mean() / em, 'energy_set': lobe.mean() / em,
        }

    def wide_cell(self, theta0, spread, samples, rng):
        k, H, h0 = self.draw(theta0, spread, samples, rng)
        exact = f(np.sum(self.N[k] * H, axis=1))
        em = exact.mean()
        gf = geforce2(self.N[k], H)
        etab, eR = self.effective_table()
        ways = {
            'clip2': self.ours(k, H, h0, 75.0, 2, 2.0),
            'x4': self.ours(k, H, h0, 75.0, 4, 4.0),
            'lobe90': self.ours(k, H, h0, 90.0, 2, 2.0),
            'effective': np.floor(sample_dir(etab, eR, H) + 1e-9) / 255.0,
        }
        out = {'theta0': theta0, 'spread': spread, 'exact': em,
               'err_gf2': np.abs(gf - exact).mean()}
        for name, v in ways.items():
            out['err_' + name] = np.abs(v - exact).mean()
            out['energy_' + name] = v.mean() / em if em > 0 else float('nan')
        return out

    def incoherent_row(self, lo, hi, samples, rng):
        k = rng.integers(0, len(self.N), samples)
        th = rng.uniform(lo, hi, samples)
        phi = rng.uniform(0.0, 2.0 * math.pi, samples)
        H = dirs_at(th, phi)
        exact = f(np.sum(self.N[k] * H, axis=1))
        tab, R = self.table(F_CUT, 64)
        flat = sample_dir(tab, R, H) / 255.0
        etab, eR = self.effective_table()
        eff = np.floor(sample_dir(etab, eR, H) + 1e-9) / 255.0
        gf = geforce2(self.N[k], H)
        return {'range': [lo, hi], 'exact': exact.mean(), 'flat': flat.mean(),
                'effective': eff.mean(), 'err_flat': np.abs(flat - exact).mean(),
                'err_effective': np.abs(eff - exact).mean(),
                'err_gf2': np.abs(gf - exact).mean()}


# --- the tables -----------------------------------------------------------------------

def table_errors(seed=SEEDS['tables']):
    rows = []
    for c in LOBES:
        for n in (32, 64, 128):
            rows.append(table_error(c, n, seed=seed))
    single = table_error(F_CUT, 64, R=SINGLE_R, seed=seed)
    single['single'] = True
    rows.append(single)
    return rows


def coherent_table(model, seed=SEEDS['coherent'], samples=5000):
    rng = np.random.default_rng(seed)
    return [model.coherent_cell(t, s, samples, rng) for t, s in COHERENT_CELLS]


def wide_table(model, seed=SEEDS['wide'], samples=5000):
    rng = np.random.default_rng(seed)
    return [model.wide_cell(t, s, samples, rng) for t, s in WIDE_CELLS]


def incoherent_table(model, seed=SEEDS['incoherent'], samples=20000):
    rng = np.random.default_rng(seed)
    return [model.incoherent_row(lo, hi, samples, rng) for lo, hi in INCOHERENT_RANGES]


POOL_SEED = 7          # pooled runs: normals (7, s, 0), samples (7, s, 1)


def pooled(kind, cells, nsets, samples=5000, base=POOL_SEED, effective=False):
    """Every cell over nsets independent 256-normal sets, summed before the
    ratio: the method's energy for the stated tilt law rather than for one
    random palette. A single set's figures at 60-70 degrees rest on the two or
    three normals tilted far enough towards H0, so they swing from 0 to over 1
    between sets (--seed-sweep shows it). kind: 'coherent' or 'wide'."""
    sums = {c: {} for c in cells}
    for s in range(nsets):
        mod = Model(normals_seed=(base, s, 0), eff_step=1.0, eff_azimuths=90)
        rng = np.random.default_rng((base, s, 1))
        for cell in cells:
            theta0, spread = cell
            k, H, h0 = mod.draw(theta0, spread, samples, rng)
            exact = f(np.sum(mod.N[k] * H, axis=1))
            ways = {'exact': exact, 'gf2': geforce2(mod.N[k], H)}
            if kind == 'coherent':
                c, shift = pick_lobe(theta0)
                ways['single'] = mod.ours(k, H, h0, F_CUT, 2, 2.0, R=SINGLE_R, n=64)
                ways['set'] = mod.ours(k, H, h0, c, shift, float(shift))
            else:
                ways['clip2'] = mod.ours(k, H, h0, 75.0, 2, 2.0)
                ways['x4'] = mod.ours(k, H, h0, 75.0, 4, 4.0)
                ways['lobe90'] = mod.ours(k, H, h0, 90.0, 2, 2.0)
                if effective:
                    etab, eR = mod.effective_table()
                    ways['effective'] = np.floor(sample_dir(etab, eR, H) + 1e-9) / 255.0
            for name, v in ways.items():
                sm = sums[cell]
                sm[name] = sm.get(name, 0.0) + float(v.sum())
                sm['abs_' + name] = sm.get('abs_' + name, 0.0) + float(np.abs(v - exact).sum())
    out = []
    count = nsets * samples
    for cell in cells:
        sm = sums[cell]
        row = {'theta0': cell[0], 'spread': cell[1], 'sets': nsets,
               'exact': sm['exact'] / count}
        for name, v in sm.items():
            if name != 'exact' and not name.startswith('abs_'):
                row['energy_' + name] = v / sm['exact']
                row['err_' + name] = sm['abs_' + name] / count
        out.append(row)
    return out


def table_errors_dense():
    rows = [table_error_dense(c, n) for c in LOBES for n in (32, 64, 128)]
    single = table_error_dense(F_CUT, 64, R=SINGLE_R)
    single['single'] = True
    return rows + [single]


def run_all(normals_seed=SEEDS['normals'], offset=0, pool_sets=0):
    """Every table. offset shifts every sampling seed (for --seed-sweep);
    pool_sets > 0 adds the pooled coherent and wide tables."""
    chosen = Model(normals_seed)
    all64 = Model(normals_seed, sizes={c: 64 for c in LOBES})
    res = {
        'choices': {
            'seeds': {k: v + (offset if k != 'tables' else 0) for k, v in SEEDS.items()},
            'normals_seed': normals_seed,
            'normal_texel': 'round(127.5 (n + 1)), expanded 2t/255 - 1',
            'texel_value': 'at the texel centre',
            'pipeline': 'bilinear value kept fractional; table x ratio x shift truncated',
            'effective_lobe': '64x64 over [-tan 80, tan 80]^2, azimuth-averaged',
            'ratio_encoding': 'G/shift rounded to 8 bits, truncated to 6, expanded',
        },
        'f': {str(a): float(f_deg(a)) for a in (0, 5, 10, 15, 20, 21.1, 25, 30, 31.4)},
        'half_thresholds': {str(c): half_threshold(c) for c in LOBES},
        'f75': {str(a): float(f_c(a, 75.0)) for a in (50, 50.4, 55, 60, 63.2, 65, 70)},
        'table_errors': table_errors(),
        'table_errors_dense': table_errors_dense() if not offset else [],
        'coherent_64': coherent_table(all64, SEEDS['coherent'] + offset),
        'coherent_chosen': coherent_table(chosen, SEEDS['coherent'] + offset),
        'wide': wide_table(chosen, SEEDS['wide'] + offset),
        'effective_curve': {str(a): float(chosen.effective(a))
                            for a in (0, 10, 20, 30, 40, 50, 60, 70)},
        'incoherent': incoherent_table(chosen, SEEDS['incoherent'] + offset),
    }
    if pool_sets:
        res['pooled_coherent'] = pooled('coherent', COHERENT_CELLS, pool_sets)
        res['pooled_wide'] = pooled('wide', WIDE_CELLS, pool_sets, effective=True)
    return res


def _fmt(res):
    out = ['f: ' + ', '.join('%s deg %.3f' % (k, v) for k, v in res['f'].items()),
           'f_c >= 1/2 up to: ' + ', '.join('%s: %.2f' % kv for kv in
                                            res['half_thresholds'].items()),
           'f_75: ' + ', '.join('%s deg %.3f' % kv for kv in res['f75'].items()),
           '', 'table error (LSB): lobe size R | max | F>0.1 | band [lo, hi] F>0.1']
    for key, title in (('table_errors', '150,000 random (u, v), seeded'),
                       ('table_errors_dense', 'dense grid, 16 x 16 per texel')):
        if not res.get(key):
            continue
        out.append(' ' + title)
        for r in res[key]:
            out.append('  %5.1f %3d %.3f | %.2f | %.2f | [%.1f, %.1f] %.2f%s' % (
                r['lobe'], r['size'], r['R'], r['max'], r['f_gt_0.1'], r['band'][0],
                r['band'][1], r['band_f_gt_0.1'],
                '  (single table)' if r.get('single') else ''))
    for key in ('coherent_64', 'coherent_chosen'):
        out += ['', key + ': theta0 spread | exact set | err gf2 single set | '
                'energy single set | lobe']
        for r in res[key]:
            out.append('  %2d %d | %.3f %.3f | %.3f %.3f %.3f | %.2f %.2f | %.1f x%d' % (
                r['theta0'], r['spread'], r['exact'], r['lobe_set'], r['err_gf2'],
                r['err_single'], r['err_set'], r['energy_single'], r['energy_set'],
                r['lobe'], r['shift']))
    out += ['', 'wide: theta0 spread | exact | gf2 | clip2 | x4 | lobe90 | effective '
            '(error / energy)']
    for r in res['wide']:
        out.append('  %2d %d | %.4f | %.3f | ' % (r['theta0'], r['spread'], r['exact'],
                                                 r['err_gf2']) +
                   ' | '.join('%.3f / %.2f' % (r['err_' + w], r['energy_' + w])
                              for w in ('clip2', 'x4', 'lobe90', 'effective')))
    out += ['', 'effective lobe: ' + ', '.join('%s deg %.3f' % kv for kv in
                                               res['effective_curve'].items())]
    out += ['', 'incoherent: range | exact flat effective | err flat effective gf2']
    for r in res['incoherent']:
        out.append('  %2d-%2d | %.3f %.3f %.3f | %.3f %.3f %.3f' % (
            r['range'][0], r['range'][1], r['exact'], r['flat'], r['effective'],
            r['err_flat'], r['err_effective'], r['err_gf2']))
    if 'pooled_coherent' in res:
        out += ['', 'pooled over %d normal sets, coherent: theta0 spread | exact | energy '
                'single set | err gf2 single set' % res['pooled_coherent'][0]['sets']]
        for r in res['pooled_coherent']:
            out.append('  %2d %d | %.4f | %.3f %.3f | %.3f %.3f %.3f' % (
                r['theta0'], r['spread'], r['exact'], r['energy_single'], r['energy_set'],
                r['err_gf2'], r['err_single'], r['err_set']))
        out += ['', 'pooled, wide: theta0 spread | exact | energy clip2 x4 lobe90 effective '
                '| err gf2 x4']
        for r in res['pooled_wide']:
            out.append('  %2d %d | %.4f | %.3f %.3f %.3f %.3f | %.4f %.4f' % (
                r['theta0'], r['spread'], r['exact'], r['energy_clip2'], r['energy_x4'],
                r['energy_lobe90'], r['energy_effective'], r['err_gf2'], r['err_x4']))
    out += ['', 'choices: ' + json.dumps(res['choices'])]
    return '\n'.join(out)


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--json', metavar='PATH')
    ap.add_argument('--pooled', type=int, metavar='N', default=0,
                    help='also pool the coherent and wide cells over N normal sets')
    ap.add_argument('--seed-sweep', type=int, metavar='N', default=0,
                    help='also run N more seed sets (normals and samples) and print '
                         'the range of every energy figure')
    a = ap.parse_args(argv)
    res = run_all(pool_sets=a.pooled)
    print(_fmt(res))
    if a.json:
        with open(a.json, 'w') as fh:
            json.dump(_jsonable(res), fh, indent=1)
            fh.write('\n')
    if a.seed_sweep:
        sweep = [res] + [run_all(normals_seed=100 + i, offset=100 * (i + 1))
                         for i in range(a.seed_sweep)]
        print('\nseed sweep (%d sets): min..max' % len(sweep))
        for key, fields in (('coherent_64', ('energy_set', 'energy_single', 'exact')),
                            ('wide', ('energy_clip2', 'energy_x4', 'energy_lobe90',
                                      'energy_effective', 'exact')),
                            ('incoherent', ('exact', 'flat', 'effective'))):
            for i in range(len(res[key])):
                cell = res[key][i]
                tag = ('%s-%s' % tuple(cell['range']) if 'range' in cell
                       else '%d/%d' % (cell['theta0'], cell['spread']))
                print('  %-11s %-6s ' % (key, tag) + '  '.join(
                    '%s %.3f..%.3f' % (fl, min(s[key][i][fl] for s in sweep),
                                       max(s[key][i][fl] for s in sweep))
                    for fl in fields))
    return 0


if __name__ == '__main__':
    sys.exit(main())
