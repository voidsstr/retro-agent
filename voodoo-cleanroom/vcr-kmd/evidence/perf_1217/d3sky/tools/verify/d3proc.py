"""Independent .proc (mapProcFile003) reader: area/inline model triangles + area BSP nodes."""
import sys as _s; _s.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import re
import numpy as np

def parse_proc(path):
    txt = open(path, 'r', encoding='latin-1').read()
    txt = re.sub(r'/\*.*?\*/', ' ', txt, flags=re.S)
    txt = re.sub(r'//[^\n]*', ' ', txt)
    # keep quoted strings intact (no spaces inside material names in practice)
    for c in '(){}':
        txt = txt.replace(c, ' ' + c + ' ')
    toks = txt.split()
    i = 0; n = len(toks)
    assert toks[0].startswith('mapProcFile'), toks[0]
    i = 1
    models = {}
    nodes = None
    iaps = []
    numAreas = None
    while i < n:
        t = toks[i]
        if t == 'model':
            assert toks[i+1] == '{'
            name = toks[i+2].strip('"'); ns = int(toks[i+3]); i += 4
            surfs = []
            for s in range(ns):
                assert toks[i] == '{', (name, toks[i:i+5])
                mat = toks[i+1].strip('"'); nv = int(toks[i+2]); ni = int(toks[i+3]); i += 4
                # vertices: nv * ( x y z s t nx ny nz )
                vt = toks[i:i + nv * 10]
                arr = np.array([vt[k*10 + 1: k*10 + 4] + vt[k*10 + 6: k*10 + 9] for k in range(nv)], dtype=np.float64) if nv else np.zeros((0, 6))
                i += nv * 10
                idx = np.array(toks[i:i+ni], dtype=np.int64); i += ni
                assert toks[i] == '}', (name, toks[i])
                i += 1
                surfs.append((mat, arr, idx.reshape(-1, 3)))
            assert toks[i] == '}'
            i += 1
            models[name] = surfs
        elif t == 'interAreaPortals':
            assert toks[i+1] == '{'
            numAreas = int(toks[i+2]); nI = int(toks[i+3]); i += 4
            for k in range(nI):
                npnt = int(toks[i]); pa = int(toks[i+1]); na = int(toks[i+2]); i += 3
                pts = []
                for q in range(npnt):
                    assert toks[i] == '('
                    pts.append([float(x) for x in toks[i+1:i+4]]); i += 5
                iaps.append((pa, na, np.array(pts)))
            assert toks[i] == '}'
            i += 1
        elif t == 'nodes':
            assert toks[i+1] == '{'
            nn = int(toks[i+2]); i += 3
            arr = np.zeros((nn, 6))
            for k in range(nn):
                assert toks[i] == '(', toks[i:i+8]
                arr[k, :4] = [float(x) for x in toks[i+1:i+5]]
                assert toks[i+5] == ')'
                arr[k, 4] = int(toks[i+6]); arr[k, 5] = int(toks[i+7]); i += 8
            assert toks[i] == '}'
            i += 1
            nodes = arr
        elif t == 'shadowModel':
            # skip block
            depth = 0
            while True:
                if toks[i] == '{': depth += 1
                elif toks[i] == '}':
                    depth -= 1
                    if depth == 0: break
                i += 1
            i += 1
        else:
            i += 1
    return models, nodes, iaps, numAreas

def point_in_area(nodes, p):
    """idRenderWorldLocal::PointInArea: d = n.p + plane[3]; d > 0 -> children[0]. 0 = solid, <0 = area -1-child."""
    k = 0
    while True:
        a, b, c, d, pos, neg = nodes[k]
        dist = a * p[0] + b * p[1] + c * p[2] + d
        child = int(pos) if dist > 0 else int(neg)
        if child == 0:
            return -1
        if child < 0:
            return -1 - child
        k = child
