"""Among standable spots NOT reachable on foot, find ones with a high (but not total)
pitch-0 sky share that sit close (horizontally and vertically) to reachable ground,
i.e. a ledge / rooftop / crate top beside the play area that noclip can put the eye on."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
out, m = sys.argv[1], sys.argv[2]
lo, hi = float(sys.argv[3]), float(sys.argv[4])
near = float(sys.argv[5]) if len(sys.argv) > 5 else 384.0
S = np.load(os.path.join(out, '%s_spots.npy' % m))
N = np.load(os.path.join(out, '%s_noclip_scores.npy' % m))
assert len(S) == len(N) and np.allclose(S[:, :3], N[:, :3])
reach = S[:, 3] > 0.5
R = S[reach, :3]
cand = np.where((~reach) & (N[:, 3] >= lo) & (N[:, 3] <= hi))[0]
rows = []
for i in cand:
    p = N[i, :3]
    dxy = np.hypot(R[:, 0] - p[0], R[:, 1] - p[1])
    j = np.argmin(dxy + 4 * np.abs(R[:, 2] - p[2]))
    if dxy[j] <= near:
        rows.append((N[i, 3], i, dxy[j], p[2] - R[j, 2]))
rows.sort(key=lambda r: -r[0])
taken = []
for sc, i, d, dz in rows:
    p = N[i, :3]
    if any(np.linalg.norm(p - q) < 400 for q in taken):
        continue
    taken.append(p)
    print('floor %s yaw %3.0f coarse sky %.3f | nearest reachable ground %.0f away horizontally, %+.0f in z' % (
        np.round(p, 2).tolist(), N[i, 4], sc, d, dz))
    if len(taken) >= 12:
        break
