/* Ray caster over convex brushes (plane sets) and triangles, with a BVH.
 * Built as a shared library and driven from Python through ctypes.
 *
 * Plane convention: (a,b,c,d), a point p is inside a brush when
 * a*px+b*py+c*pz+d <= 0 for every plane of the brush (normals point out).
 *
 * Material classes (per material id, supplied by the caller):
 *   0 = pass      invisible and not blocking the view (nodraw, clip, trigger, visportal ...)
 *   1 = seal      invisible but opaque (caulk, nodrawsolid) -> the view sees "void"
 *   2 = opaque    drawn opaque surface (incl. forceOpaque skies)
 *   3 = translucent drawn surface (glass ...)
 *
 * Render rule for a brush hit by a ray: the face through which the ray ENTERS the brush
 * decides: pass -> the brush is ignored by this ray; otherwise it is a hit of that class.
 * A ray that starts inside a brush ignores that brush (its faces are back-facing).
 * Triangles are treated as two-sided.
 *
 * Collision mode (mode 1): only primitives flagged player-solid count, any face.
 */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <float.h>

typedef struct {
    float bmin[3], bmax[3];
    int left, right;      /* children, or -1 */
    int start, count;     /* leaf range into prim refs */
} Node;

static int nb, np_, nt, nmat;
static const int *b_pstart, *b_pcount, *b_flags;
static const double *planes;  /* np*4 */
static const int *p_mat;
static const double *b_aabb;  /* nb*6 */
static const double *tri;     /* nt*9 */
static const int *t_mat, *t_flags;
static const int *mat_class;

static Node *nodes = NULL;
static int nnodes = 0;
static int *refs = NULL;      /* prim refs: >=0 brush idx, <0 -> -(tri+1) */
static int nrefs = 0;
static float *ref_bmin = NULL, *ref_bmax = NULL, *ref_c = NULL;

static void prim_aabb(int r, float *mn, float *mx) {
    if (r >= 0) {
        for (int k = 0; k < 3; k++) { mn[k] = (float)b_aabb[r*6+k]; mx[k] = (float)b_aabb[r*6+3+k]; }
    } else {
        int t = -r - 1;
        for (int k = 0; k < 3; k++) {
            double a = tri[t*9+k], b = tri[t*9+3+k], c = tri[t*9+6+k];
            double lo = a < b ? a : b; lo = lo < c ? lo : c;
            double hi = a > b ? a : b; hi = hi > c ? hi : c;
            mn[k] = (float)lo; mx[k] = (float)hi;
        }
    }
}

static int build_rec(int start, int count, int depth) {
    int ni = nnodes++;
    Node *n = &nodes[ni];
    float mn[3] = {FLT_MAX, FLT_MAX, FLT_MAX}, mx[3] = {-FLT_MAX, -FLT_MAX, -FLT_MAX};
    float cmn[3] = {FLT_MAX, FLT_MAX, FLT_MAX}, cmx[3] = {-FLT_MAX, -FLT_MAX, -FLT_MAX};
    for (int i = start; i < start + count; i++) {
        for (int k = 0; k < 3; k++) {
            if (ref_bmin[i*3+k] < mn[k]) mn[k] = ref_bmin[i*3+k];
            if (ref_bmax[i*3+k] > mx[k]) mx[k] = ref_bmax[i*3+k];
            if (ref_c[i*3+k] < cmn[k]) cmn[k] = ref_c[i*3+k];
            if (ref_c[i*3+k] > cmx[k]) cmx[k] = ref_c[i*3+k];
        }
    }
    for (int k = 0; k < 3; k++) { nodes[ni].bmin[k] = mn[k] - 0.01f; nodes[ni].bmax[k] = mx[k] + 0.01f; }
    nodes[ni].left = nodes[ni].right = -1;
    nodes[ni].start = start; nodes[ni].count = count;
    (void)n;
    if (count <= 4 || depth > 60) return ni;
    int axis = 0;
    float ext = cmx[0] - cmn[0];
    for (int k = 1; k < 3; k++) if (cmx[k] - cmn[k] > ext) { ext = cmx[k] - cmn[k]; axis = k; }
    if (ext <= 0) return ni;
    float mid = 0.5f * (cmn[axis] + cmx[axis]);
    int i = start, j = start + count - 1;
    while (i <= j) {
        if (ref_c[i*3+axis] < mid) i++;
        else {
            /* swap i, j */
            int tr = refs[i]; refs[i] = refs[j]; refs[j] = tr;
            for (int k = 0; k < 3; k++) {
                float t;
                t = ref_bmin[i*3+k]; ref_bmin[i*3+k] = ref_bmin[j*3+k]; ref_bmin[j*3+k] = t;
                t = ref_bmax[i*3+k]; ref_bmax[i*3+k] = ref_bmax[j*3+k]; ref_bmax[j*3+k] = t;
                t = ref_c[i*3+k]; ref_c[i*3+k] = ref_c[j*3+k]; ref_c[j*3+k] = t;
            }
            j--;
        }
    }
    int nl = i - start;
    if (nl == 0 || nl == count) nl = count / 2;
    int l = build_rec(start, nl, depth + 1);
    int r = build_rec(start + nl, count - nl, depth + 1);
    nodes[ni].left = l; nodes[ni].right = r;
    nodes[ni].count = 0;
    return ni;
}

int rc_build(int nb_, const int *pstart, const int *pcount, const int *bflags,
             int np__, const double *planes_, const int *pmat, const double *baabb,
             int nt_, const double *tri_, const int *tmat, const int *tflags,
             int nmat_, const int *matclass) {
    nb = nb_; b_pstart = pstart; b_pcount = pcount; b_flags = bflags;
    np_ = np__; planes = planes_; p_mat = pmat; b_aabb = baabb;
    nt = nt_; tri = tri_; t_mat = tmat; t_flags = tflags;
    nmat = nmat_; mat_class = matclass;
    free(nodes); free(refs); free(ref_bmin); free(ref_bmax); free(ref_c);
    nrefs = 0;
    refs = (int*)malloc(sizeof(int) * (nb + nt + 1));
    for (int i = 0; i < nb; i++) if (b_flags[i] & 3) refs[nrefs++] = i;
    for (int i = 0; i < nt; i++) if (t_flags[i] & 3) refs[nrefs++] = -(i + 1);
    ref_bmin = (float*)malloc(sizeof(float) * 3 * (nrefs + 1));
    ref_bmax = (float*)malloc(sizeof(float) * 3 * (nrefs + 1));
    ref_c = (float*)malloc(sizeof(float) * 3 * (nrefs + 1));
    for (int i = 0; i < nrefs; i++) {
        prim_aabb(refs[i], &ref_bmin[i*3], &ref_bmax[i*3]);
        for (int k = 0; k < 3; k++) ref_c[i*3+k] = 0.5f * (ref_bmin[i*3+k] + ref_bmax[i*3+k]);
    }
    nodes = (Node*)malloc(sizeof(Node) * (2 * nrefs + 2));
    nnodes = 0;
    if (nrefs > 0) build_rec(0, nrefs, 0);
    return nnodes;
}

static inline int ray_box(const float *bmin, const float *bmax, const double *o, const double *inv, double tmax, double *tnear) {
    double t0 = 0.0, t1 = tmax;
    for (int k = 0; k < 3; k++) {
        double a = (bmin[k] - o[k]) * inv[k];
        double b = (bmax[k] - o[k]) * inv[k];
        if (a > b) { double t = a; a = b; b = t; }
        if (a > t0) t0 = a;
        if (b < t1) t1 = b;
        if (t0 > t1) return 0;
    }
    *tnear = t0;
    return 1;
}

/* brush entry: returns 1 if the ray enters the brush at t_enter>=0 (with entry plane),
 * 2 if the origin is inside the brush, 0 if no hit */
static inline int ray_brush(int b, const double *o, const double *d, double *tenter, int *eplane, double *texit) {
    double t0 = -DBL_MAX, t1 = DBL_MAX;
    int ep = -1;
    int s = b_pstart[b], c = b_pcount[b];
    for (int i = s; i < s + c; i++) {
        const double *p = &planes[i*4];
        double denom = p[0]*d[0] + p[1]*d[1] + p[2]*d[2];
        double dist = p[0]*o[0] + p[1]*o[1] + p[2]*o[2] + p[3];
        if (fabs(denom) < 1e-12) {
            if (dist > 0) return 0;
            continue;
        }
        double t = -dist / denom;
        if (denom < 0) { if (t > t0) { t0 = t; ep = i; } }
        else { if (t < t1) t1 = t; }
        if (t0 > t1) return 0;
    }
    if (t1 < 0) return 0;
    *texit = t1;
    if (t0 < 0 || ep < 0) { *tenter = 0; *eplane = ep; return 2; }
    *tenter = t0; *eplane = ep;
    return 1;
}

static inline int ray_tri(int t, const double *o, const double *d, double *th, double *nrm) {
    const double *v0 = &tri[t*9], *v1 = &tri[t*9+3], *v2 = &tri[t*9+6];
    double e1[3] = {v1[0]-v0[0], v1[1]-v0[1], v1[2]-v0[2]};
    double e2[3] = {v2[0]-v0[0], v2[1]-v0[1], v2[2]-v0[2]};
    double pv[3] = {d[1]*e2[2]-d[2]*e2[1], d[2]*e2[0]-d[0]*e2[2], d[0]*e2[1]-d[1]*e2[0]};
    double det = e1[0]*pv[0] + e1[1]*pv[1] + e1[2]*pv[2];
    if (fabs(det) < 1e-12) return 0;
    double inv = 1.0 / det;
    double tv[3] = {o[0]-v0[0], o[1]-v0[1], o[2]-v0[2]};
    double u = (tv[0]*pv[0] + tv[1]*pv[1] + tv[2]*pv[2]) * inv;
    if (u < 0 || u > 1) return 0;
    double qv[3] = {tv[1]*e1[2]-tv[2]*e1[1], tv[2]*e1[0]-tv[0]*e1[2], tv[0]*e1[1]-tv[1]*e1[0]};
    double v = (d[0]*qv[0] + d[1]*qv[1] + d[2]*qv[2]) * inv;
    if (v < 0 || u + v > 1) return 0;
    double tt = (e2[0]*qv[0] + e2[1]*qv[1] + e2[2]*qv[2]) * inv;
    if (tt <= 1e-6) return 0;
    *th = tt;
    double n[3] = {e1[1]*e2[2]-e1[2]*e2[1], e1[2]*e2[0]-e1[0]*e2[2], e1[0]*e2[1]-e1[1]*e2[0]};
    double ln = sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
    if (ln > 0) { n[0] /= ln; n[1] /= ln; n[2] /= ln; }
    /* orient against the ray */
    if (n[0]*d[0] + n[1]*d[1] + n[2]*d[2] > 0) { n[0] = -n[0]; n[1] = -n[1]; n[2] = -n[2]; }
    nrm[0] = n[0]; nrm[1] = n[1]; nrm[2] = n[2];
    return 1;
}

/* One ray.  mode 0 = render, 1 = collision (player-solid prims).
 * out: first hit t, mat, class, prim ref, normal z; first opaque hit t, mat, ref. */
static void cast_one(const double *o, const double *d, int mode, double tmax,
                     double *out_t, int *out_mat, int *out_cls, int *out_ref, double *out_n,
                     double *out_ot, int *out_omat, int *out_oref) {
    double inv[3];
    for (int k = 0; k < 3; k++) inv[k] = (fabs(d[k]) > 1e-15) ? 1.0 / d[k] : (d[k] >= 0 ? 1e30 : -1e30);
    double best_t = tmax, best_ot = tmax;
    int best_mat = -1, best_cls = -1, best_ref = 0, best_omat = -1, best_oref = 0;
    double best_n[3] = {0, 0, 0};
    int stack[256];
    int sp = 0;
    if (nnodes == 0) goto done;
    stack[sp++] = 0;
    while (sp > 0) {
        int ni = stack[--sp];
        const Node *n = &nodes[ni];
        double tn;
        if (!ray_box(n->bmin, n->bmax, o, inv, best_ot, &tn)) continue;
        if (n->left >= 0) {
            if (sp < 254) { stack[sp++] = n->left; stack[sp++] = n->right; }
            continue;
        }
        for (int i = n->start; i < n->start + n->count; i++) {
            int r = refs[i];
            if (r >= 0) {
                int fl = b_flags[r];
                if (mode == 0 && !(fl & 1)) continue;
                if (mode == 1 && !(fl & 2)) continue;
                double te, tx; int ep;
                int h = ray_brush(r, o, d, &te, &ep, &tx);
                if (h != 1) continue;
                if (te >= best_ot) continue;
                int m = p_mat[ep];
                int cls = (mode == 0) ? mat_class[m] : 2;
                if (cls == 0) continue;
                const double *pl = &planes[ep*4];
                if (te < best_t) {
                    best_t = te; best_mat = m; best_cls = cls; best_ref = r;
                    best_n[0] = pl[0]; best_n[1] = pl[1]; best_n[2] = pl[2];
                }
                if (cls != 3 && te < best_ot) { best_ot = te; best_omat = m; best_oref = r; }
            } else {
                int t = -r - 1;
                int fl = t_flags[t];
                if (mode == 0 && !(fl & 1)) continue;
                if (mode == 1 && !(fl & 2)) continue;
                double th, nn[3];
                if (!ray_tri(t, o, d, &th, nn)) continue;
                if (th >= best_ot) continue;
                int m = t_mat[t];
                int cls = (mode == 0) ? mat_class[m] : 2;
                if (cls == 0) continue;
                if (th < best_t) {
                    best_t = th; best_mat = m; best_cls = cls; best_ref = r;
                    best_n[0] = nn[0]; best_n[1] = nn[1]; best_n[2] = nn[2];
                }
                if (cls != 3 && th < best_ot) { best_ot = th; best_omat = m; best_oref = r; }
            }
        }
    }
done:
    *out_t = best_t; *out_mat = best_mat; *out_cls = best_cls; *out_ref = best_ref;
    out_n[0] = best_n[0]; out_n[1] = best_n[1]; out_n[2] = best_n[2];
    *out_ot = best_ot; *out_omat = best_omat; *out_oref = best_oref;
}

void rc_cast(int n, const double *orig, const double *dir, int mode, double tmax,
             double *out_t, int *out_mat, int *out_cls, int *out_ref, double *out_n,
             double *out_ot, int *out_omat, int *out_oref) {
    #pragma omp parallel for schedule(dynamic, 64)
    for (int i = 0; i < n; i++) {
        cast_one(&orig[i*3], &dir[i*3], mode, tmax, &out_t[i], &out_mat[i], &out_cls[i],
                 &out_ref[i], &out_n[i*3], &out_ot[i], &out_omat[i], &out_oref[i]);
    }
}

/* point containment: for each point, the first brush (flag mask) that contains it, or -1 */
static int point_in(const double *p, int mask, double eps) {
    int stack[256]; int sp = 0;
    if (nnodes == 0) return -1;
    stack[sp++] = 0;
    while (sp > 0) {
        const Node *n = &nodes[stack[--sp]];
        if (p[0] < n->bmin[0] || p[0] > n->bmax[0] || p[1] < n->bmin[1] || p[1] > n->bmax[1] ||
            p[2] < n->bmin[2] || p[2] > n->bmax[2]) continue;
        if (n->left >= 0) { if (sp < 254) { stack[sp++] = n->left; stack[sp++] = n->right; } continue; }
        for (int i = n->start; i < n->start + n->count; i++) {
            int r = refs[i];
            if (r < 0) continue;
            if (!(b_flags[r] & mask)) continue;
            int s = b_pstart[r], c = b_pcount[r], inside = 1;
            for (int j = s; j < s + c; j++) {
                const double *pl = &planes[j*4];
                if (pl[0]*p[0] + pl[1]*p[1] + pl[2]*p[2] + pl[3] > -eps) { inside = 0; break; }
            }
            if (inside) return r;
        }
    }
    return -1;
}

void rc_points(int n, const double *pts, int mask, double eps, int *out) {
    #pragma omp parallel for schedule(dynamic, 256)
    for (int i = 0; i < n; i++) out[i] = point_in(&pts[i*3], mask, eps);
}

/* all hits along one ray in collision mode (player-solid brush entries and triangle hits),
 * sorted by t; returns count (<= maxh).  Used to find every floor under an x,y. */
int rc_allhits(const double *o, const double *d, double tmax, int maxh, double *ht, double *hn, int *href) {
    double inv[3];
    for (int k = 0; k < 3; k++) inv[k] = (fabs(d[k]) > 1e-15) ? 1.0 / d[k] : (d[k] >= 0 ? 1e30 : -1e30);
    int cnt = 0;
    int stack[256]; int sp = 0;
    if (nnodes == 0) return 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const Node *n = &nodes[stack[--sp]];
        double tn;
        if (!ray_box(n->bmin, n->bmax, o, inv, tmax, &tn)) continue;
        if (n->left >= 0) { if (sp < 254) { stack[sp++] = n->left; stack[sp++] = n->right; } continue; }
        for (int i = n->start; i < n->start + n->count; i++) {
            int r = refs[i];
            double t, nz[3];
            if (r >= 0) {
                if (!(b_flags[r] & 2)) continue;
                double te, tx; int ep;
                if (ray_brush(r, o, d, &te, &ep, &tx) != 1) continue;
                if (te > tmax) continue;
                t = te; nz[0] = planes[ep*4]; nz[1] = planes[ep*4+1]; nz[2] = planes[ep*4+2];
            } else {
                int tt = -r - 1;
                if (!(t_flags[tt] & 2)) continue;
                if (!ray_tri(tt, o, d, &t, nz)) continue;
                if (t > tmax) continue;
            }
            if (cnt < maxh) {
                ht[cnt] = t; hn[cnt*3] = nz[0]; hn[cnt*3+1] = nz[1]; hn[cnt*3+2] = nz[2]; href[cnt] = r; cnt++;
            }
        }
    }
    /* insertion sort by t */
    for (int i = 1; i < cnt; i++) {
        double t = ht[i], a = hn[i*3], b = hn[i*3+1], c = hn[i*3+2]; int rr = href[i];
        int j = i - 1;
        while (j >= 0 && ht[j] > t) {
            ht[j+1] = ht[j]; hn[(j+1)*3] = hn[j*3]; hn[(j+1)*3+1] = hn[j*3+1]; hn[(j+1)*3+2] = hn[j*3+2]; href[j+1] = href[j];
            j--;
        }
        ht[j+1] = t; hn[(j+1)*3] = a; hn[(j+1)*3+1] = b; hn[(j+1)*3+2] = c; href[j+1] = rr;
    }
    return cnt;
}
