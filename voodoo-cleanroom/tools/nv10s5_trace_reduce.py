#!/usr/bin/env python3
"""nv10s5_trace_reduce.py - DOOM 3 NV10 plan, stage S5 (clean-room lane, ICD 0.1.107-nv10s5).

tools/nv10_trace_reduce.py (S0e's reducer, md5 af51d10650fb04d880554b71f6f1ccc7: imported from
beside this file, never changed) for a trace written in the ratio mode:

    python3 -I nv10s5_trace_reduce.py TRACE --totals RETROGL_LOG --out FIXTURE [--budget BYTES]
                                            [--allow-missing F,..] [--min-cull N]

The same windows, scrubbing and comment lines as nv10_trace_reduce.py, with three changes:
  * the fixture is verified by nv10s5_trace_check.py (S4's checker fails a ratio trace: act=cull
    and act=p4 in the ratio mode), and the reducer's other uses of the checker module (its
    parsers and constants) see S5's acts;
  * the run's "nv10 ratio" line is kept as a fourth comment, after the p4 line, so the fixture
    checks itself (nv10s5_trace_check.py FIXTURE --totals FIXTURE);
  * the fixture must hold at least --min-cull (default 1) culled P4s (act=cull, kind spec) each
    followed, in the same window, by the culled P5 of its call (act=cull, kind color, the same
    count), or this exits 1: S0e's features do not name the cull, so this asks for it.

Our own code (MIT, as the ICD).
"""

import argparse
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


s5 = _load('nv10s5_trace_check', 'nv10s5_trace_check.py')
# the reducer imports nv10_trace_check by name: it gets the module S5's checker patched
_saved = sys.modules.get('nv10_trace_check')
sys.modules['nv10_trace_check'] = s5.base
try:
    red = _load('nv10_trace_reduce', 'nv10_trace_reduce.py')
finally:
    if _saved is None:
        del sys.modules['nv10_trace_check']
    else:
        sys.modules['nv10_trace_check'] = _saved
chk = types.SimpleNamespace(**vars(s5.base))
chk.check = s5.check
chk.report = s5.report
red.chk = chk

RATIO_COMMENT = ("# run ratio (the line after the p4 line in the run's retrogl.log): %s")
_write = red.write
_ratio = {'line': None}


def write(path, out, head, wins, last_line, md5, size, totals_line, covered, programs_line=None,
          p4_line=None):
    n = _write(path, out, head, wins, last_line, md5, size, totals_line, covered, programs_line,
               p4_line)
    if _ratio['line'] is None:
        return n
    with open(out) as f:
        lines = f.read().split('\n')
    at = [i for i, x in enumerate(lines) if x.startswith('# run p4 ')]
    if len(at) != 1:
        raise SystemExit('nv10s5_trace_reduce: %d "# run p4" lines in the fixture' % len(at))
    lines.insert(at[0] + 1, RATIO_COMMENT % _ratio['line'])
    lines[1] = lines[1] + '; the ratio line kept by nv10s5_trace_reduce.py (S5)'
    text = '\n'.join(lines)
    with open(out, 'w', newline='\n') as f:
        f.write(text)
    return len(text)


red.write = write


def cull_pairs(path):
    """culled P4s (spec, act=cull) followed in the same window by a culled P5 (color, act=cull)
    of the same count"""
    n, armed = 0, None
    with open(path) as f:
        for ln in f:
            if ln.startswith('# window'):
                armed = None
                continue
            if not ln.startswith('D '):
                continue
            t = dict(x.split('=', 1) for x in ln.split()[2:] if '=' in x)
            if t.get('act') == 'cull' and t.get('kind') == 'spec':
                armed = t.get('count')
            elif t.get('act') == 'cull' and t.get('kind') == 'color':
                if armed is not None and t.get('count') == armed:
                    n += 1
                    armed = None
            elif t.get('act') != 'rm' and t.get('mask', '')[3:4] == 'a':
                armed = None
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('trace')
    ap.add_argument('--totals', required=True, help="the run's retrogl.log")
    ap.add_argument('--out', required=True)
    ap.add_argument('--budget', type=int, default=320000)
    ap.add_argument('--allow-missing', default='')
    ap.add_argument('--min-cull', type=int, default=1)
    a = ap.parse_args(argv)
    _ratio['line'] = s5.ratio_line(a.totals)
    if _ratio['line'] is None:
        sys.stderr.write('no "nv10 ratio" line after the last totals line in %s\n' % a.totals)
        return 1
    args = [a.trace, '--totals', a.totals, '--out', a.out, '--budget', str(a.budget)]
    if a.allow_missing:
        args += ['--allow-missing', a.allow_missing]
    rc = red.main(args)
    if rc:
        return rc
    n = cull_pairs(a.out)
    if n < a.min_cull:
        sys.stderr.write('REDUCED FIXTURE REJECTED: %d culled P4 / P5 pair(s) in it, fewer than '
                         '--min-cull %d\n' % (n, a.min_cull))
        os.unlink(a.out)
        return 1
    print('the fixture holds %d culled P4 / P5 pair(s) and the run\'s ratio line' % n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
