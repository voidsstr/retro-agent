"""DOOM 3 NV10 design, step S0c (clean-room lane, 2026-12-22): the host model
of NV10's specular term, voodoo-cleanroom/tools/nvspec_model.py (Python +
numpy), against the design's Appendix C
(voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md).

What is pinned, each with an old or buggy value:
  * f at 0, 10, 20 and 31.4 degrees (and the rest of section 3.3's row);
    old: the bias-after-scale reading, which saturates at 1;
  * the lobe rule and f_75 (old: G clipped at 2 past 50.4 degrees);
  * each lobe's table size (CHOSEN_SIZE: 64x64 for 31.4 and 45 degrees,
    128x128 for 60 and 75), that the pipeline's tables have it, and each
    lobe's table error at that size, on a dense grid, so no seed decides it;
    old: the first draft's one 64x64 size and its single 31.4-degree figure,
    which does not bound the 60- and 75-degree lobes at 64x64;
  * the ratio product truncated to 8 bits and clamped at 255 (old: rounded);
  * the energy tables, pooled over 64 independent 256-normal sets, including
    the 50.4-75 degree rows; old: G clipped at 2 at 70 degrees.
The CHOSEN_SIZE pin, the truncation test and the tighter G-clipped-at-2
bound answer the adversarial review of 2026-12-22 (its mutants Z1, Z17-Z19).

Where the model does not reproduce a design number, the test pins the
model's own number and says which design figure it replaces. Not changed to
fit the design. The figures below are this test's pool (64 sets, POOL_SEED 7);
"nine pools" is pool_spread.log in
voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10/s0abc/ (six pools of 64
sets on bases 7-12, three of 200 on bases 7, 1000 and 20000; the 200-set pool
on base 7 contains this test's pool):
  * the 60-degree 128x128 table's worst error: 0.84 LSB, not 0.96;
  * the wide-angle energies: x4 keeps 0.78-0.97 from 55 to 70 degrees (nine
    pools: 0.72-0.98), not 0.91-0.98; G clipped at 2 keeps 0.63 / 0.55 at 70
    degrees with a 2 / 8 degree spread (nine pools: 0.47-0.63), not 0.66-0.69;
  * the effective lobe at a fixed direction from 50 to 60 degrees is 3-16 %
    too DIM (nine pools: 1-23 %), not 15-67 % too bright (a single 256-normal
    set swings either way, which the test also shows);
  * the GeForce2 model's mean error at 0-10 degrees: 0.006-0.011, not
    0.012-0.014.
The README in that folder lists them.
"""

import importlib.util
import math
import os

import pytest

np = pytest.importorskip(
    'numpy', reason='SKIPPED LOUDLY: numpy is not importable - the NV10 specular '
                    'model (design S0c) was NOT checked')

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
TOOL = os.path.join(REPO, 'voodoo-cleanroom', 'tools', 'nvspec_model.py')


def _tool():
    spec = importlib.util.spec_from_file_location('nvspec_model_under_test', TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _tool()
POOL_SETS = 64


def _bias_after_scale(theta):
    """The old reading of P4: x2 applied before the -1/2 bias, twice."""
    x = math.cos(math.radians(theta))
    p = min(max(2 * x - 0.5, -1.0), 1.0)
    q = max(0.0, p) ** 2
    return max(0.0, min(max(2 * q - 0.5, -1.0), 1.0))


def test_f_at_the_design_angles():
    row = {0: 1.0, 5: 0.970, 10: 0.880, 15: 0.737, 20: 0.547, 21.1: 0.5,
           25: 0.321, 30: 0.072, 31.4: 0.0}
    for deg, want in row.items():
        assert abs(float(M.f_deg(deg)) - want) < 6e-4, deg
    # the closed form above (1 + 1/sqrt 2)/2, zero below, from 31.4 to 180
    for deg in np.linspace(0, 31.39, 50):
        x = math.cos(math.radians(deg))
        assert abs(float(M.f(x)) - (8 * x * x - 8 * x + 1)) < 1e-12
    assert float(np.max(M.f_deg(np.linspace(31.4, 180, 500)))) == 0.0
    # old value: bias after scale saturates at 1 at 10 and 20 degrees
    assert _bias_after_scale(10) == 1.0 and _bias_after_scale(20) == 1.0
    assert abs(float(M.f_deg(10)) - _bias_after_scale(10)) > 0.1
    assert abs(float(M.f_deg(20)) - _bias_after_scale(20)) > 0.4


def test_lobe_rule_and_f75():
    th = [M.half_threshold(c) for c in M.LOBES]
    assert [round(t, 2) for t in th] == [21.09, 30.23, 40.3, 50.38]
    for c, t in zip(M.LOBES, th):
        assert abs(float(M.f_c(t, c)) - 0.5) < 1e-9
    for deg, want in ((50, 0.507), (50.4, 0.5), (55, 0.413), (60, 0.315),
                      (63.2, 0.25), (65, 0.2125), (70, 0.107)):
        assert abs(float(M.f_c(deg, 75.0)) - want) < 6e-4, deg
    assert M.R_c(31.4) == pytest.approx(math.tan(math.radians(34.4)))
    assert M.R_c(75.0) == pytest.approx(math.tan(math.radians(78.0)))
    assert M.R_c(80.0) == pytest.approx(math.tan(math.radians(80.0)))   # capped
    picks = {0: (31.4, 2), 21: (31.4, 2), 25: (45.0, 2), 30: (45.0, 2), 31: (60.0, 2),
             40: (60.0, 2), 45: (75.0, 2), 50: (75.0, 2), 50.5: (75.0, 4),
             55: (75.0, 4), 63.2: (75.0, 4), 70: (75.0, 4), 75: (75.0, 4)}
    for deg, want in picks.items():
        assert M.pick_lobe(deg) == want, deg
    assert M.pick_lobe(76) is None                       # the effective lobe
    # old value (before review finding 6): the 75-degree lobe with G clipped
    # at 2 past 50.4 degrees
    assert M.pick_lobe(70) != (75.0, 2)
    # the palette holds G/shift: G = 1 is 0x80 at x2 and 0x40 at x4 (design S5)
    assert int(M.encode_ratio(1.0, 2, 'proposed')) == 0x82
    assert int(M.encode_ratio(1.0, 4, 'proposed')) == 0x41
    assert int(M.encode_ratio(1.0, 2, 'model')) == 0x82
    assert int(M.encode_ratio(1.0, 4, 'model')) == 0x41


@pytest.fixture(scope='module')
def dense():
    want = [(c, M.CHOSEN_SIZE[c]) for c in M.LOBES]                   # chosen
    want += [k for k in ((60.0, 64), (75.0, 64), (31.4, 32), (75.0, 32)) if k not in want]
    out = {(c, n): M.table_error_dense(c, n) for c, n in want}
    out['single'] = M.table_error_dense(M.F_CUT, 64, R=M.SINGLE_R)
    return out


def test_table_error_per_lobe_at_its_chosen_size(dense):
    # the sizes (section 3.5, Appendix C), and the pipeline's tables have them
    assert M.CHOSEN_SIZE == {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 128}
    model = M.Model()
    for c, n in M.CHOSEN_SIZE.items():
        tab, R = model.table(c)
        assert tab.shape == (n, n), c
        assert R == pytest.approx(M.R_c(c)), c
    # old value: the first draft's one size for every lobe, 64x64. A model
    # asked for it does build it (run_all's coherent_64), and at 64x64 the 60-
    # and 75-degree lobes break section 3.5's 0.70 LSB where F > 0.1
    old_sizes = {c: 64 for c in M.LOBES}
    assert M.CHOSEN_SIZE != old_sizes
    assert M.Model(sizes=old_sizes).table(60.0)[0].shape == (64, 64)
    for c in (60.0, 75.0):
        assert dense[(c, 64)]['f_gt_0.1'] > 0.70, c
    # lobe: worst anywhere, worst where F > 0.1 (LSB), dense grid, at the
    # lobe's chosen size (read from CHOSEN_SIZE, so a changed size is
    # measured, not assumed)
    want = {31.4: (3.02, 0.67), 45.0: (2.19, 0.53), 60.0: (0.84, 0.52), 75.0: (0.68, 0.68)}
    pinned = {(c, M.CHOSEN_SIZE[c]): v for c, v in want.items()}
    for key, (mx, lit) in pinned.items():
        assert abs(dense[key]['max'] - mx) < 0.05, key
        assert abs(dense[key]['f_gt_0.1'] - lit) < 0.02, key
        assert dense[key]['f_gt_0.1'] <= 0.70, key          # section 3.5's claim
        assert dense[key]['max'] <= 3.1, key                # "3.0 LSB anywhere"
    assert dense[(31.4, 64)]['max'] == max(dense[k]['max'] for k in pinned)
    # served bands, 64x64 (Appendix C: 0.62 and 1.04)
    assert abs(dense[(60.0, 64)]['band_f_gt_0.1'] - 0.63) < 0.02
    assert abs(dense[(75.0, 64)]['band_f_gt_0.1'] - 1.04) < 0.02
    # the sampled maxima (150,000 seeded directions) never exceed the dense ones
    for key in pinned:
        s = M.table_error(key[0], key[1])
        assert s['max'] <= dense[key]['max'] + 0.02
        assert s['f_gt_0.1'] <= dense[key]['f_gt_0.1'] + 0.02
    # old value: the first draft's one figure (0.5 / 2.7 LSB, recomputed
    # 0.55 / 2.8) is a single 31.4-degree table over [-0.64, 0.64]^2
    single = dense['single']
    assert abs(single['f_gt_0.1'] - 0.55) < 0.02 and abs(single['max'] - 2.81) < 0.05
    # ...and it does not bound the wide lobes at 64x64, which is why they are 128
    assert dense[(60.0, 64)]['f_gt_0.1'] > single['f_gt_0.1'] + 0.3      # 1.00
    assert dense[(75.0, 64)]['f_gt_0.1'] > single['f_gt_0.1'] + 1.2      # 2.00
    assert abs(dense[(75.0, 64)]['f_gt_0.1'] - 2.0) < 0.05
    # 32x32 errs by up to 5.9 (31.4) and 7.0 (75) LSB
    assert abs(dense[(31.4, 32)]['max'] - 5.85) < 0.15
    assert abs(dense[(75.0, 32)]['max'] - 7.0) < 0.05


@pytest.fixture(scope='module')
def coherent():
    return {(r['theta0'], r['spread']): r
            for r in M.pooled('coherent', M.COHERENT_CELLS, POOL_SETS)}


def test_coherent_energy_table(coherent):
    # pooled over 64 sets x 5,000 samples; between independent 64-set pools
    # these move by 0.004 at most (evidence README)
    set_kept = {(0, 2): .997, (0, 8): .992, (10, 2): .987, (10, 8): .978,
                (20, 2): .994, (20, 8): .959, (25, 2): .993, (25, 8): .979,
                (30, 2): .992, (30, 8): .969, (35, 2): .988, (35, 8): .969,
                (40, 2): .986, (40, 8): .957, (50, 2): .984, (50, 8): .936}
    single_kept = {(25, 2): .871, (25, 8): .830, (30, 2): .281, (30, 8): .405,
                   (35, 2): 0.0, (35, 8): .083, (40, 2): 0.0, (40, 8): 0.0,
                   (50, 2): 0.0, (50, 8): 0.0}
    set_err = {(0, 2): .020, (0, 8): .073, (10, 2): .019, (10, 8): .070,
               (20, 2): .018, (20, 8): .064, (25, 2): .013, (25, 8): .046,
               (30, 2): .010, (30, 8): .037, (35, 2): .008, (35, 8): .029,
               (40, 2): .005, (40, 8): .020, (50, 2): .002, (50, 8): .009}
    # the GeForce2 model (Appendix C: x, p, q to 1/255, F truncated to 8 bits);
    # between 64-set pools these move by 0.00015 at most. The design's column
    # reads 0.012-0.014 at 0-10 degrees; this model gives 0.006-0.011.
    gf2_err = {(0, 2): .0064, (0, 8): .0104, (10, 2): .0108, (10, 8): .0112,
               (20, 2): .0094, (20, 8): .0092, (25, 2): .0073, (25, 8): .0076,
               (30, 2): .0060, (30, 8): .0061, (35, 2): .0046, (35, 8): .0045,
               (40, 2): .0034, (40, 8): .0032, (50, 2): .0014, (50, 8): .0013}
    for cell, r in coherent.items():
        assert abs(r['err_gf2'] - gf2_err[cell]) < 0.0005, cell
        assert abs(r['energy_set'] - set_kept[cell]) < 0.01, cell
        assert abs(r['err_set'] - set_err[cell]) < 0.004, cell
        assert r['energy_set'] >= 0.93, cell           # "91-100 %" (design)
        assert 0.0005 < r['err_gf2'] < 0.012, cell     # design: 0.001-0.014
        assert r['err_gf2'] < r['err_set'], cell
        if cell in single_kept:
            assert abs(r['energy_single'] - single_kept[cell]) < 0.01, cell
        else:
            assert abs(r['energy_single'] - r['energy_set']) < 0.002, cell
    # old value: the 31.4-degree lobe alone loses the glints past 25 degrees
    assert coherent[(30, 2)]['energy_single'] < 0.3 < coherent[(30, 2)]['energy_set']
    assert coherent[(40, 8)]['energy_single'] == 0.0


@pytest.fixture(scope='module')
def wide():
    return {(r['theta0'], r['spread']): r
            for r in M.pooled('wide', M.WIDE_CELLS, POOL_SETS, effective=True)}


def test_wide_angle_rows(wide):
    # the x4 rule (proposed) from 55 to 70 degrees: 0.78-0.97 in this pool (the
    # design's 0.91-0.98 was one normal set); each range below covers the six
    # 64-set pools in pool_spread.log
    for cell in ((55, 2), (60, 2), (65, 2)):
        assert 0.94 <= wide[cell]['energy_x4'] <= 0.99, cell
    for cell in ((55, 8), (60, 8)):
        assert 0.86 <= wide[cell]['energy_x4'] <= 0.93, cell
    assert 0.83 <= wide[(65, 8)]['energy_x4'] <= 0.90
    assert 0.78 <= wide[(70, 2)]['energy_x4'] <= 0.90
    assert 0.70 <= wide[(70, 8)]['energy_x4'] <= 0.80
    # old value: G clipped at 2 at 70 degrees keeps 0.63 / 0.55 in this pool and
    # 0.47-0.63 across the nine pools, a quarter or more below the x4 rule. The
    # design's 0.66-0.69 did not reproduce, so the bound stops below it (until
    # the review of 2026-12-22 it ended at 0.66 and accepted the design figure)
    for cell in ((70, 2), (70, 8)):
        clip2 = wide[cell]['energy_clip2']
        assert 0.45 <= clip2 <= 0.65, cell
        assert not 0.66 <= clip2 <= 0.69, cell
        assert wide[cell]['energy_x4'] - clip2 >= 0.18, cell
    assert wide[(65, 2)]['energy_x4'] - wide[(65, 2)]['energy_clip2'] >= 0.08
    # below 55 degrees the finer x2 palette does better: no lobe needs x4 there
    for cell in ((50, 2), (50, 8)):
        assert wide[cell]['energy_clip2'] > wide[cell]['energy_x4'], cell
    # a fifth, 90-degree lobe keeps at least as much as x4 at 65-70 degrees
    for cell in ((65, 2), (65, 8), (70, 2), (70, 8)):
        assert wide[cell]['energy_lobe90'] >= wide[cell]['energy_x4'] - 0.01, cell
    # at a fixed direction the effective lobe is NOT too bright from 50 to 60
    # degrees (design: 15-67 % too bright, from one normal set): 3-16 % too dim
    # in this pool, 1-23 % across the nine pools
    for cell in ((50, 2), (50, 8), (55, 2), (55, 8), (60, 2), (60, 8)):
        assert 0.75 <= wide[cell]['energy_effective'] < 1.0, cell
    # the energy here is small (design: mean exact F at most 0.024; pooled 0.034)
    assert max(r['exact'] for r in wide.values()) < 0.04
    assert all(r['err_gf2'] <= 0.002 for r in wide.values())


def test_ratio_output_truncates_to_8_bits():
    """Our P4's last step (Appendix C): bilinear table value x palette alpha x
    shift, TRUNCATED to 8 bits, clamped at 255. Old (the review's mutant Z1,
    which no test told apart): rounded."""
    # 100 x 130 x 2 / 255 = 101.96 -> 101; rounding gives 102
    assert float(M.ratio_output(100, 130, 2)) == 101 / 255
    assert round(100 * 130 * 2 / 255) == 102                    # the old value
    # 3 x 128 x 1 / 255 = 1.51 -> 1; rounding gives 2
    assert float(M.ratio_output(3, 128, 1)) == 1 / 255
    # 255 x 130 x 2 / 255 = 260 -> clamped to 255
    assert float(M.ratio_output(255, 130, 2)) == 1.0
    # an exact quotient stays exact: 51 x 5 / 255 = 1
    assert float(M.ratio_output(51, 5, 1)) == 1 / 255
    # vectorised, with fractional (bilinear) table values, as the pipeline
    # calls it: what truncation drops is always in [0, 1) LSB
    rng = np.random.default_rng(11)
    t = rng.uniform(0.0, 255.0, 20000)
    e8 = rng.integers(0, 256, 20000)
    sh = rng.choice([2, 4], 20000)
    want = t * e8 * sh / 255.0
    got = np.asarray(M.ratio_output(t, e8, sh)) * 255.0
    lit = want < 255.0
    drop = want[lit] - np.round(got[lit])
    assert drop.min() >= -1e-6 and drop.max() < 1.0
    assert np.all(np.round(got[~lit]) == 255.0) and (~lit).sum() > 100
    # old value: rounding moves about half of them UP by up to 1/2 LSB
    old_drop = want[lit] - np.round(want[lit])
    assert old_drop.min() < -0.49 and (old_drop < 0).mean() > 0.4


def test_one_normal_set_cannot_carry_the_wide_angle_claims():
    """Why the energies are pooled: per set, 70 degrees rests on two or three
    normals, and the effective lobe's error changes sign between sets."""
    x4, eff = [], []
    for s in range(16):
        r = M.pooled('wide', [(55, 2), (70, 8)], 1, base=99 + s, effective=True)
        eff.append(r[0]['energy_effective'])
        if r[1]['exact'] > 0:
            x4.append(r[1]['energy_x4'])
    assert max(x4) - min(x4) > 0.3
    assert min(eff) < 0.95 and max(eff) > 1.05
    # old value: one set (the tool's committed seed, as its default run prints
    # it) read as the method's figure: 0.72 at 70/8 against 0.70-0.80 pooled
    one = {(r['theta0'], r['spread']): r for r in M.wide_table(M.Model())}
    assert abs(one[(70, 8)]['energy_x4'] - 0.72) < 0.01
    assert abs(one[(70, 2)]['energy_clip2'] - 0.49) < 0.01


def test_incoherent_table():
    model = M.Model()
    rows = {tuple(r['range']): r for r in M.incoherent_table(model)}
    # the flat lobe (G = 1) is about twice too bright near the normal and dark
    # past 40 degrees; the effective lobe gets the mean in every band
    assert 0.83 <= rows[(0, 20)]['flat'] <= 0.86
    assert 0.41 <= rows[(0, 20)]['exact'] <= 0.49
    assert rows[(0, 20)]['flat'] > 1.7 * rows[(0, 20)]['exact']      # old value
    assert rows[(40, 60)]['flat'] == 0.0
    for key, r in rows.items():
        assert abs(r['effective'] - r['exact']) <= 0.02, key
        assert r['err_gf2'] < 0.015, key
    # per pixel the effective lobe beats the flat one only where the flat one is
    # far off in the mean (0-20 and 0-60); the design's table agrees
    for key in ((0, 20), (0, 60)):
        assert rows[key]['err_effective'] < rows[key]['err_flat'] - 0.02, key
    for key in ((20, 40), (40, 60)):
        assert rows[key]['err_effective'] > rows[key]['err_flat'], key
    # azimuth-averaged effective lobe (design: .503 .453 .333 .201 .093 .033 .011)
    for deg, want in ((0, .511), (10, .461), (20, .339), (30, .202), (40, .092),
                      (50, .031), (60, .008)):
        assert abs(float(model.effective(deg)) - want) < 0.003, deg
