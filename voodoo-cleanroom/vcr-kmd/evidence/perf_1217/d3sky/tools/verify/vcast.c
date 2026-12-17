/* Independent ray caster: BVH over triangles (Moller-Trumbore, two-sided, back-face flag recorded),
 * optional DOOM 3 area-BSP "solid" clipping (.proc nodes), material classes:
 *   0 opaque (stops), 1 translucent/overlay (recorded as first hit, ray continues),
 *   2 pass (ignored), 3 seal (stops, counted as void).
 * Input  (argv[1]): binary scene.  Views from argv[2] (text: ex ey ez yaw W H tanx tany per line).
 * Output (argv[3]): per pixel int32 first_mat, int32 first_opaque_mat, float t_first, float t_opaque,
 *                   uint8 first_back, uint8 opaque_back, int16 pad  (mat -1 = no hit / void, -2 = BSP solid before any surface)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>

typedef struct { float v0[3], e1[3], e2[3], n[3]; int mat; } Tri;
typedef struct { float bmin[3], bmax[3]; int left, count; } Node; /* leaf if count>0: first=left */

static Tri *tris; static int ntri; static int *cls; static int nmat; static int g_cull = 0;
static double *bsp; static int nbsp; /* a b c d pos neg */
static Node *nodes; static int nnodes; static int *tidx;

static void tri_bounds(int i, float *mn, float *mx) {
    Tri *t = &tris[i];
    for (int k = 0; k < 3; k++) {
        float a = t->v0[k], b = a + t->e1[k], c = a + t->e2[k];
        mn[k] = fminf(a, fminf(b, c)); mx[k] = fmaxf(a, fmaxf(b, c));
    }
}
static float *cent;
static int build(int first, int count) {
    int me = nnodes++;
    Node *nd = &nodes[me];
    float mn[3] = {1e30f,1e30f,1e30f}, mx[3] = {-1e30f,-1e30f,-1e30f};
    float cmn[3] = {1e30f,1e30f,1e30f}, cmx[3] = {-1e30f,-1e30f,-1e30f};
    for (int i = first; i < first + count; i++) {
        float a[3], b[3]; tri_bounds(tidx[i], a, b);
        for (int k = 0; k < 3; k++) { mn[k] = fminf(mn[k], a[k]); mx[k] = fmaxf(mx[k], b[k]);
            float c = cent[tidx[i]*3+k]; cmn[k] = fminf(cmn[k], c); cmx[k] = fmaxf(cmx[k], c); }
    }
    memcpy(nd->bmin, mn, sizeof mn); memcpy(nd->bmax, mx, sizeof mx);
    if (count <= 4) { nd->left = first; nd->count = count; return me; }
    int ax = 0; float ext = cmx[0]-cmn[0];
    for (int k = 1; k < 3; k++) if (cmx[k]-cmn[k] > ext) { ext = cmx[k]-cmn[k]; ax = k; }
    if (ext <= 0) { nd->left = first; nd->count = count; return me; }
    /* binned SAH, 16 bins */
    enum { NB = 16 };
    int bc[NB] = {0}; float bmn[NB][3], bmx[NB][3];
    for (int b = 0; b < NB; b++) for (int k = 0; k < 3; k++) { bmn[b][k] = 1e30f; bmx[b][k] = -1e30f; }
    for (int i = first; i < first + count; i++) {
        int b = (int)((cent[tidx[i]*3+ax] - cmn[ax]) / ext * NB); if (b >= NB) b = NB-1; if (b < 0) b = 0;
        float a[3], c[3]; tri_bounds(tidx[i], a, c); bc[b]++;
        for (int k = 0; k < 3; k++) { bmn[b][k] = fminf(bmn[b][k], a[k]); bmx[b][k] = fmaxf(bmx[b][k], c[k]); }
    }
    float best = 1e30f; int bsplit = -1;
    for (int s = 1; s < NB; s++) {
        float l0[3]={1e30f,1e30f,1e30f}, l1[3]={-1e30f,-1e30f,-1e30f}, r0[3]={1e30f,1e30f,1e30f}, r1[3]={-1e30f,-1e30f,-1e30f};
        int lc = 0, rc = 0;
        for (int b = 0; b < s; b++) if (bc[b]) { lc += bc[b]; for (int k=0;k<3;k++){ l0[k]=fminf(l0[k],bmn[b][k]); l1[k]=fmaxf(l1[k],bmx[b][k]);} }
        for (int b = s; b < NB; b++) if (bc[b]) { rc += bc[b]; for (int k=0;k<3;k++){ r0[k]=fminf(r0[k],bmn[b][k]); r1[k]=fmaxf(r1[k],bmx[b][k]);} }
        if (!lc || !rc) continue;
        float la = (l1[0]-l0[0])*(l1[1]-l0[1]) + (l1[1]-l0[1])*(l1[2]-l0[2]) + (l1[0]-l0[0])*(l1[2]-l0[2]);
        float ra = (r1[0]-r0[0])*(r1[1]-r0[1]) + (r1[1]-r0[1])*(r1[2]-r0[2]) + (r1[0]-r0[0])*(r1[2]-r0[2]);
        float c = la * lc + ra * rc;
        if (c < best) { best = c; bsplit = s; }
    }
    int mid;
    if (bsplit < 0) { mid = first + count/2; }
    else {
        int i = first, j = first + count - 1;
        while (i <= j) {
            int b = (int)((cent[tidx[i]*3+ax] - cmn[ax]) / ext * NB); if (b >= NB) b = NB-1; if (b < 0) b = 0;
            if (b < bsplit) i++; else { int t = tidx[i]; tidx[i] = tidx[j]; tidx[j] = t; j--; }
        }
        mid = i;
        if (mid == first || mid == first + count) mid = first + count/2;
    }
    nd->count = 0;
    int l = build(first, mid - first);
    int r = build(mid, first + count - mid);
    nodes[me].left = l; (void)r; /* right child is always l's subtree end: store explicitly */
    nodes[me].count = -r; /* negative = internal, -count = right index */
    return me;
}

static inline int box_hit(const Node *nd, const double *o, const double *inv, double tmin, double tmax) {
    for (int k = 0; k < 3; k++) {
        double t0 = (nd->bmin[k] - o[k]) * inv[k], t1 = (nd->bmax[k] - o[k]) * inv[k];
        if (t0 > t1) { double t = t0; t0 = t1; t1 = t; }
        if (t0 > tmin) tmin = t0;
        if (t1 < tmax) tmax = t1;
        if (tmax < tmin) return 0;
    }
    return 1;
}
/* closest hit with t in (tmin, tmax), skipping class-2 (pass) materials */
static int closest(const double *o, const double *d, double tmin, double tmax, double *thit, int *back) {
    double inv[3] = {1.0/d[0], 1.0/d[1], 1.0/d[2]};
    int stack[512]; int sp = 0; stack[sp++] = 0; int best = -1; double bt = tmax;
    while (sp) {
        const Node *nd = &nodes[stack[--sp]];
        if (!box_hit(nd, o, inv, tmin, bt)) continue;
        if (nd->count > 0) {
            for (int i = nd->left; i < nd->left + nd->count; i++) {
                const Tri *t = &tris[tidx[i]];
                if ((cls[t->mat] & 3) == 2) continue;
                double p[3] = { d[1]*t->e2[2] - d[2]*t->e2[1], d[2]*t->e2[0] - d[0]*t->e2[2], d[0]*t->e2[1] - d[1]*t->e2[0] };
                double det = t->e1[0]*p[0] + t->e1[1]*p[1] + t->e1[2]*p[2];
                if (fabs(det) < 1e-12) continue;
                double id = 1.0/det;
                double s[3] = { o[0]-t->v0[0], o[1]-t->v0[1], o[2]-t->v0[2] };
                double u = (s[0]*p[0] + s[1]*p[1] + s[2]*p[2]) * id;
                if (u < 0 || u > 1) continue;
                double q[3] = { s[1]*t->e1[2] - s[2]*t->e1[1], s[2]*t->e1[0] - s[0]*t->e1[2], s[0]*t->e1[1] - s[1]*t->e1[0] };
                double v = (d[0]*q[0] + d[1]*q[1] + d[2]*q[2]) * id;
                if (v < 0 || u + v > 1) continue;
                double tt = (t->e2[0]*q[0] + t->e2[1]*q[1] + t->e2[2]*q[2]) * id;
                if (g_cull && !(cls[t->mat] & 16) && (d[0]*t->n[0] + d[1]*t->n[1] + d[2]*t->n[2]) > 0) continue;
                if (tt > tmin && tt < bt) { bt = tt; best = tidx[i]; }
            }
        } else {
            stack[sp++] = nd->left; stack[sp++] = -nd->count;
        }
    }
    if (best >= 0) {
        *thit = bt;
        const Tri *t = &tris[best];
        *back = (d[0]*t->n[0] + d[1]*t->n[1] + d[2]*t->n[2]) > 0; /* n = front normal */
    }
    return best;
}
/* first t in [t0,t1] where the ray is inside a solid BSP leaf; child encoding as in .proc */
static double bsp_solid(int child, const double *o, const double *d, double t0, double t1) {
    for (;;) {
        if (child == 0) return t0;
        if (child < 0) return INFINITY;
        const double *pl = &bsp[child * 6];
        double d0 = pl[0]*(o[0]+t0*d[0]) + pl[1]*(o[1]+t0*d[1]) + pl[2]*(o[2]+t0*d[2]) + pl[3];
        double d1 = pl[0]*(o[0]+t1*d[0]) + pl[1]*(o[1]+t1*d[1]) + pl[2]*(o[2]+t1*d[2]) + pl[3];
        int pos = (int)pl[4], neg = (int)pl[5];
        if (d0 > 0 && d1 > 0) { child = pos; continue; }
        if (d0 <= 0 && d1 <= 0) { child = neg; continue; }
        double tm = t0 + (t1 - t0) * (d0 / (d0 - d1));
        int nearc = d0 > 0 ? pos : neg, farc = d0 > 0 ? neg : pos;
        double r = bsp_solid(nearc, o, d, t0, tm);
        if (r < INFINITY) return r;
        t0 = tm; child = farc;
    }
}
static double bsp_root(const double *o, const double *d, double t0, double t1) {
    /* root is node index 0, which can never be a child (0 means solid), so handle it explicitly */
    const double *pl = &bsp[0];
    double d0 = pl[0]*(o[0]+t0*d[0]) + pl[1]*(o[1]+t0*d[1]) + pl[2]*(o[2]+t0*d[2]) + pl[3];
    double d1 = pl[0]*(o[0]+t1*d[0]) + pl[1]*(o[1]+t1*d[1]) + pl[2]*(o[2]+t1*d[2]) + pl[3];
    int pos = (int)pl[4], neg = (int)pl[5];
    if (d0 > 0 && d1 > 0) return bsp_solid(pos, o, d, t0, t1);
    if (d0 <= 0 && d1 <= 0) return bsp_solid(neg, o, d, t0, t1);
    double tm = t0 + (t1 - t0) * (d0 / (d0 - d1));
    int nearc = d0 > 0 ? pos : neg, farc = d0 > 0 ? neg : pos;
    double r = bsp_solid(nearc, o, d, t0, tm);
    if (r < INFINITY) return r;
    return bsp_solid(farc, o, d, tm, t1);
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: vcast scene.bin views.txt out.bin [bsp_tol]\n"); return 2; }
    double bsp_tol = argc > 4 ? atof(argv[4]) : 1.0; g_cull = argc > 5 ? atoi(argv[5]) : 0;
    FILE *f = fopen(argv[1], "rb"); if (!f) { perror("scene"); return 1; }
    if (fread(&ntri, 4, 1, f) != 1 || fread(&nmat, 4, 1, f) != 1) return 1;
    float *raw = malloc(sizeof(float) * 9 * (size_t)ntri); int *mid = malloc(4 * (size_t)ntri);
    if (fread(raw, sizeof(float) * 9, ntri, f) != (size_t)ntri) return 1;
    if (fread(mid, 4, ntri, f) != (size_t)ntri) return 1;
    cls = malloc(4 * (size_t)nmat); if (fread(cls, 4, nmat, f) != (size_t)nmat) return 1;
    if (fread(&nbsp, 4, 1, f) != 1) return 1;
    bsp = malloc(sizeof(double) * 6 * (size_t)(nbsp > 0 ? nbsp : 1));
    if (nbsp > 0 && fread(bsp, sizeof(double) * 6, nbsp, f) != (size_t)nbsp) return 1;
    fclose(f);
    tris = malloc(sizeof(Tri) * (size_t)ntri); cent = malloc(sizeof(float) * 3 * (size_t)ntri); tidx = malloc(4 * (size_t)ntri);
    for (int i = 0; i < ntri; i++) {
        float *r = &raw[i * 9]; Tri *t = &tris[i];
        for (int k = 0; k < 3; k++) { t->v0[k] = r[k]; t->e1[k] = r[3+k] - r[k]; t->e2[k] = r[6+k] - r[k]; cent[i*3+k] = (r[k] + r[3+k] + r[6+k]) / 3.0f; }
        /* front normal as supplied by the scene writer: vertex order is pre-arranged so that (v2-v0)x(v1-v0) is front */
        t->n[0] = t->e2[1]*t->e1[2] - t->e2[2]*t->e1[1];
        t->n[1] = t->e2[2]*t->e1[0] - t->e2[0]*t->e1[2];
        t->n[2] = t->e2[0]*t->e1[1] - t->e2[1]*t->e1[0];
        t->mat = mid[i]; tidx[i] = i;
    }
    nodes = malloc(sizeof(Node) * (size_t)(2 * ntri + 2));
    build(0, ntri);
    FILE *vf = fopen(argv[2], "r"); FILE *of = fopen(argv[3], "wb");
    double ex, ey, ez, yaw, tx, ty; int W, H;
    while (fscanf(vf, "%lf %lf %lf %lf %d %d %lf %lf", &ex, &ey, &ez, &yaw, &W, &H, &tx, &ty) == 8) {
        double cy = cos(yaw * M_PI / 180.0), sy = sin(yaw * M_PI / 180.0);
        double fw[3] = {cy, sy, 0}, lf[3] = {-sy, cy, 0}, up[3] = {0, 0, 1};
        size_t np = (size_t)W * H;
        int32_t *fm = malloc(4*np), *om = malloc(4*np); float *ft = malloc(4*np), *ot = malloc(4*np);
        uint8_t *fb = malloc(np), *ob = malloc(np);
        double o[3] = {ex, ey, ez};
        #pragma omp parallel for schedule(dynamic, 8)
        for (int py = 0; py < H; py++) {
            for (int px = 0; px < W; px++) {
                double sx = ((px + 0.5) / W * 2.0 - 1.0) * tx;   /* +right */
                double syy = (1.0 - (py + 0.5) / H * 2.0) * ty;  /* +up */
                double d[3];
                for (int k = 0; k < 3; k++) d[k] = fw[k] - sx * lf[k] + syy * up[k];
                double l = sqrt(d[0]*d[0] + d[1]*d[1] + d[2]*d[2]); for (int k = 0; k < 3; k++) d[k] /= l;
                double tsol = nbsp > 0 ? bsp_root(o, d, 0.0, 1e6) : INFINITY;
                size_t pi = (size_t)py * W + px;
                int first = -1, opaque = -1; double tf = -1, to = -1; int bf = 0, bo = 0;
                double tmin = 0.0;
                for (int it = 0; it < 64; it++) {
                    double th; int back;
                    int h = closest(o, d, tmin, 1e6, &th, &back);
                    if (h < 0 || th > tsol + bsp_tol) {
                        int code = (tsol < INFINITY) ? -2 : -1;
                        if (first == -1 && first != -3) { first = code; tf = tsol < INFINITY ? tsol : -1; }
                        opaque = code; to = tsol < INFINITY ? tsol : -1;
                        break;
                    }
                    int m = tris[h].mat, c = cls[m] & 3;
                    if (c == 1) {
                        if (first == -1) { first = m; tf = th; bf = back; first = m; }
                        tmin = th + 0.01; continue;
                    }
                    if (c == 3) { if (first == -1) { first = -3; tf = th; } opaque = -3; to = th; break; }
                    if (first == -1) { first = m; tf = th; bf = back; }
                    opaque = m; to = th; bo = back; break;
                }
                fm[pi] = first; om[pi] = opaque; ft[pi] = (float)tf; ot[pi] = (float)to; fb[pi] = (uint8_t)bf; ob[pi] = (uint8_t)bo;
            }
        }
        fwrite(fm, 4, np, of); fwrite(om, 4, np, of); fwrite(ft, 4, np, of); fwrite(ot, 4, np, of); fwrite(fb, 1, np, of); fwrite(ob, 1, np, of);
        free(fm); free(om); free(ft); free(ot); free(fb); free(ob);
    }
    fclose(vf); fclose(of);
    return 0;
}
