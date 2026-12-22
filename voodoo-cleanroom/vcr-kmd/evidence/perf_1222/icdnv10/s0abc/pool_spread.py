"""How far the pooled energies move between independent pools: the basis of
the tolerances in tests/python/test_nvspec_model.py (design S0c, 2026-12-22).
Run from anywhere: python3 pool_spread.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', '..',
                                                 'tools')))
import nvspec_model as m   # noqa: E402


def spread(nsets, bases):
    runs = {b: (m.pooled('coherent', m.COHERENT_CELLS, nsets, base=b),
                m.pooled('wide', m.WIDE_CELLS, nsets, base=b, effective=True)) for b in bases}
    print('%d sets per pool, pool bases %s' % (nsets, list(bases)))
    for i, cell in enumerate(m.COHERENT_CELLS):
        vals = [runs[b][0][i] for b in bases]
        print('  coherent %2d/%d ' % cell + '  '.join(
            '%s %.4f..%.4f' % (k, min(v[k] for v in vals), max(v[k] for v in vals))
            for k in ('energy_single', 'energy_set', 'err_set', 'err_gf2')))
    for i, cell in enumerate(m.WIDE_CELLS):
        vals = [runs[b][1][i] for b in bases]
        print('  wide     %2d/%d ' % cell + '  '.join(
            '%s %.3f..%.3f' % (k, min(v[k] for v in vals), max(v[k] for v in vals))
            for k in ('energy_clip2', 'energy_x4', 'energy_lobe90', 'energy_effective')))


if __name__ == '__main__':
    spread(64, range(7, 13))
    spread(200, (7, 1000, 20000))
