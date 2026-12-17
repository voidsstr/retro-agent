import sys as _s; _s.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np

BIG = 262144.0

def base_quad(n, d):
    """Large square on plane n.x + d = 0."""
    n = np.asarray(n, float)
    a = np.argmax(np.abs(n))
    up = np.array([0, 0, 1.0]) if a != 2 else np.array([1.0, 0, 0])
    u = np.cross(up, n); u /= np.linalg.norm(u)
    v = np.cross(n, u); v /= np.linalg.norm(v)
    c = -d * n / np.dot(n, n)
    return [c + BIG * (-u - v), c + BIG * (u - v), c + BIG * (u + v), c + BIG * (-u + v)]

def clip_keep_le(poly, n, d, eps=1e-6):
    """Keep the part of poly with n.x + d <= 0."""
    out = []
    m = len(poly)
    if m == 0:
        return out
    dist = [np.dot(n, p) + d for p in poly]
    for i in range(m):
        p, q = poly[i], poly[(i + 1) % m]
        dp, dq = dist[i], dist[(i + 1) % m]
        if dp <= eps:
            out.append(p)
        if (dp < -eps and dq > eps) or (dp > eps and dq < -eps):
            t = dp / (dp - dq)
            out.append(p + t * (q - p))
    return out

def brush_faces(planes, sign=1.0):
    """planes: (k,4) array (a b c d). sign=+1: inside is a.x+d <= 0; sign=-1: inside is a.x+d >= 0.
    Returns list of polygons (one per plane, possibly empty)."""
    P = np.asarray(planes, float) * sign
    faces = []
    for i in range(len(P)):
        n, d = P[i, :3], P[i, 3]
        nn = np.linalg.norm(n)
        if nn < 1e-9:
            faces.append([]); continue
        poly = base_quad(n / nn, d / nn)
        for j in range(len(P)):
            if j == i:
                continue
            nj = P[j, :3]; dj = P[j, 3]; l = np.linalg.norm(nj)
            if l < 1e-9:
                continue
            poly = clip_keep_le(poly, nj / l, dj / l, eps=1e-4)
            if not poly:
                break
        faces.append(poly)
    return faces

def poly_area_vec(poly):
    if len(poly) < 3:
        return np.zeros(3)
    a = np.zeros(3)
    p0 = poly[0]
    for i in range(1, len(poly) - 1):
        a += np.cross(poly[i] - p0, poly[i + 1] - p0)
    return 0.5 * a

def transform_planes(planes, R, o):
    P = np.asarray(planes, float)
    n = P[:, :3] @ R.T          # n' = R n
    d = P[:, 3] - n @ o         # d' = d - n'.o
    return np.hstack([n, d[:, None]])
