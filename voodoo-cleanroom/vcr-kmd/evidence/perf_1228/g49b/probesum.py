#!/usr/bin/env python3
"""probesum.py <d3dprobe_run output> - checks / ok, the failures, ilist_ab's y-tie CRCs"""
import json, sys
for f in sys.argv[1:]:
    t = open(f).read()
    j = json.loads(t[t.rindex('{"mode"'):t.rindex('}') + 1])
    c = j['checks']
    ytie = [x for x in c if x.get('at') == 'y-tie grid: exact']
    print(f, f"{sum(1 for x in c if x.get('ok'))}/{len(c)}", [x['test'] + ':' + str(x.get('at')) for x in c if not x.get('ok')],
          ytie and (ytie[0]['crc_a'], ytie[0]['crc_b']))
