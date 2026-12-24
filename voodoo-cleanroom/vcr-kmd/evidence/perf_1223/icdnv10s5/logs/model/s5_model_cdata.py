#!/usr/bin/env python3
"""s5_model_cdata.py <s5_model_export.txt> - the C data block of
tests/native/test_icd_nv10_ratio.c from s5_model_export.py's output (pure Python)."""
import sys

def fnv(b):
    h = 0x811c9dc5
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h

lines = open(sys.argv[1]).read().splitlines()
picks, ep, em, eff, normals = [], {}, {}, {}, None
for ln in lines:
    w = ln.split()
    if not w or w[0].startswith('#'):
        continue
    if w[0] == 'NORMALS':
        normals = [tuple(int(v) for v in t.split(',')) for t in w[1:]]
    elif w[0] == 'PICK':
        picks.append((float(w[1]), None if w[2] == 'none' else (int(w[2]), int(w[3]))))
    elif w[0] == 'EP':
        ep[float(w[1])] = [int(v) for v in w[2:]]
    elif w[0] == 'EM':
        em[float(w[1])] = [int(v) for v in w[2:]]
    elif w[0] == 'EFF':
        eff[int(w[1])] = [float(v) for v in w[2:]]
assert normals and len(normals) == 256
out = []
out.append('/* ---- the oracle\'s numbers: voodoo-cleanroom/tools/nvspec_model.py through')
out.append(' * vcr-kmd/evidence/perf_1223/icdnv10s5/logs/model/s5_model_export.py (numpy, run once;')
out.append(' * s5_model_cdata.py wrote this block from its output, s5_model_export.txt) ---- */')
out.append('')
out.append('/* make_normals(seed 1): the model\'s 256 normals as their 8-bit texels (r, g, b) */')
out.append('static const unsigned char M_NORMALS[256][3] = {')
for i in range(0, 256, 8):
    out.append('    ' + ' '.join('{%d,%d,%d},' % t for t in normals[i:i + 8]))
out.append('};')
out.append('')
out.append('/* per theta0: pick_lobe (lobe index, shift; -1 beyond 75 degrees), and the read-back')
out.append(' * entries of encode_ratio(ratio_G(...), shift, rule): section 3.5\'s \'proposed\' rule in')
out.append(' * full, Appendix C\'s \'model\' rule (G / s rounded to 8 bits, truncated to 6) as its sum and')
out.append(' * FNV-1a */')
out.append('struct m_pick { double th; int lobe, shift; unsigned char ep[256]; unsigned long em_sum;')
out.append('                unsigned em_fnv; };')
out.append('static const struct m_pick M_PICKS[] = {')
for th, pk in picks:
    if pk is None:
        out.append('    { %.1f, -1, 0, { 0 }, 0ul, 0u },' % th)
        continue
    e = ep[th]
    m = em[th]
    rows = []
    for i in range(0, 256, 32):
        rows.append('          ' + ','.join(str(v) for v in e[i:i + 32]) + ',')
    out.append('    { %.1f, %d, %d, {' % (th, pk[0], pk[1]))
    out.extend(rows)
    out.append('      }, %dul, 0x%08xu },' % (sum(m), fnv(bytes(m))))
out.append('};')
out.append('#define M_NPICKS ((int) (sizeof(M_PICKS) / sizeof(M_PICKS[0])))')
out.append('')
out.append('/* the model\'s effective curve (Model.effective_curve\'s algorithm) at 0, 2.5, ... 90')
out.append(' * degrees, over 20,000 normals from each class\'s law (make_normals(21 + c, 20000, median')
out.append(' * 10 (c + 1)), 8-bit texels expanded), 360 azimuths */')
out.append('#define M_EFF_N 37')
out.append('static const double M_EFF[4][M_EFF_N] = {')
for c in range(4):
    v = eff[c]
    out.append('    { ' + ', '.join('%.6f' % x for x in v[:12]) + ',')
    out.append('      ' + ', '.join('%.6f' % x for x in v[12:24]) + ',')
    out.append('      ' + ', '.join('%.6f' % x for x in v[24:]) + ' },')
out.append('};')
print('\n'.join(out))
