"""glide3rec_gen.py - write a RECORDING fake retail glide3x.dll's source for an
ICD: every `_grFoo@N` / `_guFoo@N` entry point the ICD imports (read from its
own import table), so the ICD loads and RENDERS with no hardware behind it.

It reports one Voodoo3 - one chip, 16 MB, 2 TMUs, no Glide extension, so the
ICD takes its classic path (a 16-bit board opened with grSstWinOpen, no
grGetProcAddress function ever called). With GLIDE3REC_BOARD=napalm in the
environment it reports a Voodoo5 instead, with the PIXEXT, COMBINE,
PALETTE6666, TEXFMT and TEXMIRROR extensions, and hands grGetProcAddress the
Napalm entry points the ICD calls (no-ops of the right stdcall size;
grSstWinOpenExt opens): the ICD then takes its 32-bit path with hardware
stencil and the combine extension - DOOM 3's (two-sided stencil, DOT3). Either
way it records what reaches the card:
every vertex of every grDrawTriangle / grDrawLine / grDrawPoint /
grAADrawTriangle / grDrawVertexArray / grDrawVertexArrayContiguous, as the
bytes of the parameters the current grVertexLayout enables (what Glide would
send), folded into a running 64-bit FNV-1a hash with each call's kind, mode and
count. `stubrec_report(&hash, &vertices, &calls)` (cdecl) hands the totals to
the program driving the ICD. For tools/tnlreuse_wine.sh (ICD 0.1.94
RETROGL_TNL_REUSE: the stream must not change when the switch is on).

It also records the EFFECTIVE GLIDE STATE each draw sees, in a SECOND hash (the
vertex hash above is unchanged, so older STEP lines stay comparable; review of
the reuse track, 2026-12-16 - the vertex hash alone could not see a stale state
left by a dropped draw): the last arguments of every state call the ICD makes
(per TMU where the call takes a TMU: grTexCombine, the clamp/filter/mipmap modes,
the LOD bias, the Napalm texture combines and constant colours), grEnable /
grDisable per mode, every texture source by its format and LODs (not its
placement address - a build that downloads one texture fewer places the next
ones elsewhere), each palette (GR_TEXTABLE_PALETTE and the 6666 one) and the fog
table by CONTENT - folded in, sorted by function and key, before every draw.
`stubrec_state(&state_hash, &draws)` (cdecl) hands it over. With GLIDE3REC_DUMP
naming a file, every draw's state is also written there as one line,
`draw <n>: [<function id>/<key> <args in hex>] ...`; `glide3rec_ids.txt` (next to
the source) maps the ids to names, and ids 902/903 are the two palettes.
Not recorded: texture CONTENT (texels downloaded), the LFB, gamma, and state a
grGlideSetState restores (the recorder sees only the call).

GLIDE3REC_FLAT=1 in the environment (read once; unset = the hashes above, byte
for byte) records a stream that does not see where a GR_TRIANGLES list is cut
into calls, for ICD 0.1.108-defer's RETROGL_DEFER, which splits a long list so
that only its tail is held: the call header of a GR_TRIANGLES
grDrawVertexArray is left out of the vertex hash (its vertices stay in it, in
order), and the state is folded in only at the first draw after a state call,
together with the vertex count that draw starts at - so a draw that moved
across a state call, or vertices that changed, still show. grDrawTriangle,
strips, fans, lines and points keep their headers; draws= then counts the
state folds.
Clean-room: the public Glide 3 names and constants from glide.h.

usage: python3 -I glide3rec_gen.py <icd.dll> <outdir>
writes <outdir>/glide3rec.c and <outdir>/glide3x.def"""
import re
import subprocess
import sys
from pathlib import Path

icd, out = sys.argv[1], Path(sys.argv[2])
dump = subprocess.run(["i686-w64-mingw32-objdump", "-p", icd], capture_output=True, text=True,
                      check=True).stdout
names, dll = [], None
for line in dump.splitlines():
    m = re.match(r"\s*DLL Name:\s*(\S+)", line)
    if m:
        dll = m.group(1).lower()
        continue
    m = re.match(r"\s*[0-9a-f]+\s+<none>\s+[0-9a-f]+\s+(_g[ru]\w+@\d+)\s*$", line)
    if m and dll == "glide3x.dll":
        names.append(m.group(1))
if not names:
    sys.exit("no _grFoo@N import from glide3x.dll in " + icd)

# written out below; every other import is a no-op returning 0
SPECIAL = {"grGet", "grGetString", "grGlideInit", "grErrorSetCallback", "grSstSelect",
           "grGetProcAddress", "grSstWinOpen", "grQueryResolutions", "grTexMinAddress",
           "grTexMaxAddress", "grTexTextureMemRequired", "grVertexLayout", "grDrawTriangle",
           "grDrawLine", "grDrawPoint", "grAADrawTriangle", "grDrawVertexArray",
           "grDrawVertexArrayContiguous"}

# the effective Glide state (stubrec_state): calls whose FIRST argument is a TMU,
# and plain state calls - each recorded as its last arguments. Ids are stable:
# the order of these tuples, so dumps of two builds name the same function alike.
PER_TMU = ("grTexCombine", "grTexClampMode", "grTexFilterMode", "grTexMipMapMode",
           "grTexLodBiasValue", "grTexColorCombineExt", "grTexAlphaCombineExt",
           "grConstantColorValueExt")
PLAIN = ("grAlphaBlendFunction", "grAlphaCombine", "grAlphaTestFunction",
         "grAlphaTestReferenceValue", "grClipWindow", "grColorCombine", "grColorMask",
         "grConstantColorValue", "grCoordinateSpace", "grCullMode", "grDepthBiasLevel",
         "grDepthBufferFunction", "grDepthBufferMode", "grDepthMask", "grDitherMode",
         "grFogColorValue", "grFogMode", "grRenderBuffer", "grLfbWriteColorFormat",
         "grTexNCCTable", "grStencilFuncExt", "grStencilMaskExt", "grStencilOpExt",
         "grLfbConstantStencilExt", "grColorMaskExt", "grAlphaBlendFunctionExt",
         "grTBufferWriteMaskExt", "grColorCombineExt", "grAlphaCombineExt")
FNID = {n: i + 1 for i, n in enumerate(PER_TMU + PLAIN + ("grTexSource", "grFogTable"))}
ID_ENABLE, ID_PAL, ID_PAL6666 = 800, 902, 903        # grEnable/grDisable; the palettes

c = [r'''/* glide3rec.c - generated by tools/glide3rec_gen.py: a RECORDING fake retail
 * glide3x.dll (a Voodoo3 with no hardware behind it) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef void (__cdecl *errcb)(const char *, int);
static errcb cb;
void __stdcall grErrorSetCallback(errcb f) { cb = f; }
void __stdcall grGlideInit(void) { }
void __stdcall grSstSelect(int i) { (void)i; }

/* GLIDE3REC_BOARD=napalm: a Voodoo5 (read once) */
static int napalm(void)
{
   static int v = -1;
   if (v < 0) {
      const char *e = getenv("GLIDE3REC_BOARD");
      v = e && strcmp(e, "napalm") == 0;
   }
   return v;
}
/* GLIDE3REC_FLAT=1: a GR_TRIANGLES list's calls as one stream, the state at
 * its changes (read once; see the generator's text) */
static int flat(void)
{
   static int v = -1;
   if (v < 0) {
      const char *e = getenv("GLIDE3REC_FLAT");
      v = e && strcmp(e, "1") == 0;
   }
   return v;
}
/* the Napalm extension entry points the ICD calls (fxg.c tdfx_hook_glide):
 * no-ops whose stdcall size is the prototype's (fxg.h), so the stack stays
 * whole; grSstWinOpenExt opens the board */
static int __stdcall x_open(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7)
{ (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; (void)a6; (void)a7; return 1; }
static void __attribute__((unused)) __stdcall x4(int a0) { (void)a0; }
static void __attribute__((unused)) __stdcall x8(int a0, int a1) { (void)a0; (void)a1; }
static void __attribute__((unused)) __stdcall x12(int a0, int a1, int a2) { (void)a0; (void)a1; (void)a2; }
static void __attribute__((unused)) __stdcall x16(int a0, int a1, int a2, int a3) { (void)a0; (void)a1; (void)a2; (void)a3; }
static void __attribute__((unused)) __stdcall x24(int a0, int a1, int a2, int a3, int a4, int a5)
{ (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; }
static void __attribute__((unused)) __stdcall x40(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7,
                          int a8, int a9)
{ (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; (void)a6; (void)a7; (void)a8;
  (void)a9; }
static void __attribute__((unused)) __stdcall x44(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7,
                          int a8, int a9, int a10)
{ (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; (void)a6; (void)a7; (void)a8;
  (void)a9; (void)a10; }
/* the state recorder (below) - the Napalm procs record into it */
static void st_set(int fn, int key, int n, const int *a);
@@XSTUBS@@
static const struct { const char *name; void *fn; } xproc[] = {
   { "grSstWinOpenExt", (void *) x_open },             /* 8 args */
@@XPROC@@
   { 0, 0 } };
void *__stdcall grGetProcAddress(char *n)
{
   int i;
   if (!napalm() || !n)
      return 0;
   for (i = 0; xproc[i].name; i++)
      if (strcmp(n, xproc[i].name) == 0)
         return xproc[i].fn;
   return 0;
}
int __stdcall grSstWinOpen(int a0, int a1, int a2, int a3, int a4, int a5, int a6)
{
   (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5; (void)a6;
   return 1;
}
int __stdcall grQueryResolutions(const int *tmpl, int *out)
{
   (void)tmpl;
   if (out) {            /* GrResolution: 640x480, 60 Hz, 2 colour, 1 aux */
      out[0] = 0x7; out[1] = 0x0; out[2] = 2; out[3] = 1;
   }
   return 16;
}
unsigned __stdcall grTexMinAddress(int tmu) { (void)tmu; return 0; }
unsigned __stdcall grTexMaxAddress(int tmu) { (void)tmu; return 8u << 20; }
unsigned __stdcall grTexTextureMemRequired(unsigned even_odd, void *info)
{
   (void)even_odd; (void)info;
   return 65536;
}
unsigned __stdcall grGet(unsigned pname, unsigned plength, int *params)
{
   int v = 0;
   switch (pname) {
   case 0x0f: v = 1; break;                  /* GR_NUM_BOARDS */
   case 0x0c: v = 16 * 1024 * 1024; break;   /* GR_MEMORY_FB */
   case 0x0d: v = 8 * 1024 * 1024; break;    /* GR_MEMORY_TMU */
   case 0x11: v = 1; break;                  /* GR_NUM_FB (chips) */
   case 0x13: v = 2; break;                  /* GR_NUM_TMU */
   case 0x05: v = 256; break;                /* GR_GAMMA_TABLE_ENTRIES */
   case 0x04: v = 64; break;                 /* GR_FOG_TABLE_ENTRIES */
   case 0x06: v = 4096; break;               /* GR_GLIDE_STATE_SIZE */
   case 0x07: v = 4096; break;               /* GR_GLIDE_VERTEXLAYOUT_SIZE */
   case 0x0a: v = 256; break;                /* GR_MAX_TEXTURE_SIZE */
   case 0x0b: v = 3; break;                  /* GR_MAX_TEXTURE_ASPECT_RATIO */
   case 0x24: v = 16; break;                 /* GR_TEXTURE_ALIGN */
   case 0x01: v = 16; break;                 /* GR_BITS_DEPTH */
   default: v = 0;
   }
   /* the queries that answer more than one int fill all of them, as h5 Glide's
    * diget.c does: a GR_VIEWPORT query once left three ints of stack garbage. The
    * screen is grQueryResolutions' 640x480 16 bpp (GR_BITS_DEPTH above) */
   {
      int n = 0, m[4] = { 0, 0, 0, 0 }, i;
      switch (pname) {
      case 0x02: n = 4; m[0] = 5; m[1] = 6; m[2] = 5; break;     /* GR_BITS_RGBA */
      case 0x03: n = 2; m[0] = 0x1f; m[1] = 0x1f; break;         /* GR_FIFO_FULLNESS: idle */
      case 0x25: n = 2; break;                                   /* GR_VIDEO_POSITION */
      case 0x26: n = 4; m[2] = 640; m[3] = 480; break;           /* GR_VIEWPORT */
      case 0x27: n = 2; m[1] = 0xffff; break;                    /* GR_WDEPTH_MIN_MAX */
      case 0x28: n = 2; m[0] = 0xffff; break;                    /* GR_ZDEPTH_MIN_MAX */
      }
      if (n) {
         if (!params || plength < (unsigned) (4 * n))
            return 0;
         for (i = 0; i < n; i++)
            params[i] = m[i];
         return (unsigned) (4 * n);
      }
   }
   if (params && plength >= 4) *params = v;
   return 4;
}
const char *__stdcall grGetString(unsigned pname)
{
   switch (pname) {
   case 0xa0:                                /* GR_EXTENSION */
      return napalm() ? " PIXEXT COMBINE PALETTE6666 TEXFMT TEXMIRROR " : " ";
   case 0xa1: return napalm() ? "Voodoo5 (tm)" : "Voodoo3 (tm)";   /* GR_HARDWARE */
   case 0xa2: return "Glide";                /* GR_RENDERER */
   case 0xa3: return "3Dfx Interactive";     /* GR_VENDOR */
   case 0xa4: return "3.10";                 /* GR_VERSION */
   }
   return "";
}

/* ---- the recorder ---- */
static struct { int on, off, size; } lay[0x60];   /* by GR_PARAM_* */
static unsigned long long h = 1469598103934665603ULL;
static unsigned long nverts, ncalls;
static void mix(const void *p, int n)
{
   const unsigned char *b = (const unsigned char *) p;
   while (n--) { h ^= *b++; h *= 1099511628211ULL; }
}

/* ---- the effective Glide state, a second hash folded at every draw ---- */
#define NST 512
static struct { int fn, key, n; int a[12]; } st[NST];   /* sorted by (fn, key) */
static int nst, st_full;
static int st_dirty = 1;          /* GLIDE3REC_FLAT: a state call since the last fold */
static unsigned long long sh = 1469598103934665603ULL;
static unsigned long ndraws;
static void st_set(int fn, int key, int n, const int *a)
{
   int i, j;
   st_dirty = 1;
   for (i = 0; i < nst; i++) {
      if (st[i].fn == fn && st[i].key == key) {
         st[i].n = n;
         memcpy(st[i].a, a, n * sizeof(int));
         return;
      }
      if (st[i].fn > fn || (st[i].fn == fn && st[i].key > key))
         break;
   }
   if (nst == NST) {             /* never silently: the hash then says so */
      st_full = 1;
      return;
   }
   for (j = nst; j > i; j--)
      st[j] = st[j - 1];
   nst++;
   st[i].fn = fn; st[i].key = key; st[i].n = n;
   memcpy(st[i].a, a, n * sizeof(int));
}
static unsigned long long fnv(const void *p, int n)
{
   const unsigned char *b = (const unsigned char *) p;
   unsigned long long x = 1469598103934665603ULL;
   while (n--) { x ^= *b++; x *= 1099511628211ULL; }
   return x;
}
static unsigned pal[2][256];      /* GR_TEXTABLE_PALETTE (2), _6666_EXT (3) */
static void pal_note(int type, int first, int last, const unsigned *d)
{
   int t = type == 3, i, a[2];
   unsigned long long x;
   if ((type != 2 && type != 3) || !d)
      return;
   for (i = first; i <= last && i < 256; i++)
      if (i >= 0)
         pal[t][i] = d[i - first];
   x = fnv(pal[t], sizeof(pal[t]));
   a[0] = (int) x; a[1] = (int) (x >> 32);
   st_set(type == 3 ? ''' + str(ID_PAL6666) + r''' : ''' + str(ID_PAL) + r''', 0, 2, a);
}
static void smix(const void *p, int n)
{
   const unsigned char *b = (const unsigned char *) p;
   while (n--) { sh ^= *b++; sh *= 1099511628211ULL; }
}
static void snap(void)
{
   static FILE *dumpf;
   static int init;
   int i, k;
   if (!init) {
      const char *e = getenv("GLIDE3REC_DUMP");
      init = 1;
      if (e && *e)
         dumpf = fopen(e, "w");
   }
   if (flat()) {         /* GLIDE3REC_FLAT=1: after a state call only, at its vertex count */
      if (!st_dirty)
         return;
      st_dirty = 0;
      smix(&nverts, sizeof(nverts));
   }
   ndraws++;
   smix(&st_full, sizeof(st_full));
   for (i = 0; i < nst; i++) {
      smix(&st[i].fn, sizeof(int));
      smix(&st[i].key, sizeof(int));
      smix(st[i].a, st[i].n * (int) sizeof(int));
   }
   if (dumpf) {
      fprintf(dumpf, "draw %lu:", ndraws);
      for (i = 0; i < nst; i++) {
         fprintf(dumpf, " [%d/%d", st[i].fn, st[i].key);
         for (k = 0; k < st[i].n; k++)
            fprintf(dumpf, " %x", (unsigned) st[i].a[k]);
         fprintf(dumpf, "]");
      }
      fprintf(dumpf, st_full ? " FULL\n" : "\n");
   }
}
void __cdecl stubrec_state(unsigned long long *hh, unsigned long *nd)
{
   *hh = sh; *nd = ndraws;
}
static void vtx(const void *v)
{
   static const int order[] = { 0x01, 0x02, 0x03, 0x04, 0x05, 0x10, 0x20, 0x30,
                                0x40, 0x41, 0x42, 0x50, 0x51, 0x52 };
   int i;
   for (i = 0; i < (int) (sizeof(order) / sizeof(order[0])); i++) {
      int p = order[i];
      if (lay[p].on)
         mix((const char *) v + lay[p].off, lay[p].size);
   }
   nverts++;
}
static void call(int kind, int mode, int count)
{
   int w[3];
   snap();
   w[0] = kind; w[1] = mode; w[2] = count;
   if (!flat() || kind != 5 || mode != 6)   /* GLIDE3REC_FLAT: no GR_TRIANGLES list header */
      mix(w, sizeof(w));
   ncalls++;
}
void __stdcall grVertexLayout(unsigned param, int offset, unsigned mode)
{
   int size = param == 0x01 ? 8 : param == 0x20 ? 12
            : (param >= 0x40 && param <= 0x42) ? 8 : 4;
   if (param < 0x60) {
      lay[param].on = mode != 0;
      lay[param].off = offset;
      lay[param].size = size;
   }
}
void __stdcall grDrawTriangle(const void *a, const void *b, const void *c)
{ call(1, 0, 3); vtx(a); vtx(b); vtx(c); }
void __stdcall grDrawLine(const void *a, const void *b)
{ call(2, 0, 2); vtx(a); vtx(b); }
void __stdcall grDrawPoint(const void *a)
{ call(3, 0, 1); vtx(a); }
void __stdcall grAADrawTriangle(const void *a, const void *b, const void *c,
                                int ab, int bc, int ca)
{ call(4, ab | (bc << 1) | (ca << 2), 3); vtx(a); vtx(b); vtx(c); }
void __stdcall grDrawVertexArray(unsigned mode, unsigned count, void *ptrs)
{
   unsigned i;
   call(5, (int) mode, (int) count);
   for (i = 0; i < count; i++)
      vtx(((void **) ptrs)[i]);
}
void __stdcall grDrawVertexArrayContiguous(unsigned mode, unsigned count, void *v,
                                           unsigned stride)
{
   unsigned i;
   call(6, (int) mode, (int) count);
   for (i = 0; i < count; i++)
      vtx((const char *) v + i * stride);
}
void __cdecl stubrec_report(unsigned long long *hh, unsigned long *nv, unsigned long *nc)
{
   *hh = h; *nv = nverts; *nc = ncalls;
}''']


def record(base, k):
    """the body that records a state call of k int arguments, or None"""
    arr = "{" + ", ".join("a%d" % i for i in range(k)) + "}"
    if base in PER_TMU:
        return "int a[%d] = %s; st_set(%d, a0, %d, a);" % (k, arr, FNID[base], k)
    if base in PLAIN:
        return "int a[%d] = %s; st_set(%d, 0, %d, a);" % (k, arr, FNID[base], k)
    return None


# the Napalm extension procs the ICD asks grGetProcAddress for: (name, stdcall args)
XPROCS = (("grStencilFuncExt", 3), ("grStencilMaskExt", 1), ("grStencilOpExt", 3),
          ("grLfbConstantStencilExt", 1), ("grBufferClearExt", 4), ("grColorMaskExt", 4),
          ("grAlphaBlendFunctionExt", 6), ("grTBufferWriteMaskExt", 1),
          ("grColorCombineExt", 10), ("grAlphaCombineExt", 10), ("grTexColorCombineExt", 11),
          ("grTexAlphaCombineExt", 11), ("grConstantColorValueExt", 2))
xstubs, xproc = [], []
for nm, k in XPROCS:
    rec = record(nm, k)
    if rec is None:
        xproc.append('   { "%s", (void *) x%d },' % (nm, 4 * k))
        continue
    xstubs.append("static void __stdcall r_%s(%s) { %s }"
                  % (nm, ", ".join("int a%d" % i for i in range(k)), rec))
    xproc.append('   { "%s", (void *) r_%s },' % (nm, nm))
c[0] = c[0].replace("@@XSTUBS@@", "\n".join(xstubs)).replace("@@XPROC@@", "\n".join(xproc))

for n in names:
    base, nb = re.match(r"_(\w+)@(\d+)$", n).groups()
    if base in SPECIAL:
        continue
    k = int(nb) // 4
    args = ", ".join("int a%d" % i for i in range(k)) or "void"
    rec = record(base, k)
    if rec:
        c.append("int __stdcall %s(%s) { %s return 0; }" % (base, args, rec))
    elif base in ("grEnable", "grDisable"):
        c.append("int __stdcall %s(int a0) { int v = %d; st_set(%d, a0, 1, &v); return 0; }"
                 % (base, base == "grEnable", ID_ENABLE))
    elif base == "grTexSource" and k == 4:
        # tmu, startAddress (placement: not recorded), evenOdd, GrTexInfo *
        # {smallLodLog2, largeLodLog2, aspectRatioLog2, format, data}
        c.append("int __stdcall grTexSource(int a0, int a1, int a2, int a3) { const int *i = "
                 "(const int *) a3; int a[5]; (void) a1; a[0] = a2; a[1] = i ? i[0] : -1; "
                 "a[2] = i ? i[1] : -1; a[3] = i ? i[2] : -1; a[4] = i ? i[3] : -1; "
                 "st_set(%d, a0, 5, a); return 0; }" % FNID["grTexSource"])
    elif base == "grTexDownloadTable" and k == 2:
        c.append("int __stdcall grTexDownloadTable(int a0, int a1) { "
                 "pal_note(a0, 0, 255, (const unsigned *) a1); return 0; }")
    elif base == "grTexDownloadTablePartial" and k == 4:
        c.append("int __stdcall grTexDownloadTablePartial(int a0, int a1, int a2, int a3) { "
                 "pal_note(a0, a2, a3, (const unsigned *) a1); return 0; }")
    elif base == "grFogTable" and k == 1:
        c.append("int __stdcall grFogTable(int a0) { if (a0) { unsigned long long x = "
                 "fnv((const void *) a0, 64); int a[2]; a[0] = (int) x; a[1] = (int) (x >> 32); "
                 "st_set(%d, 0, 2, a); } return 0; }" % FNID["grFogTable"])
    else:
        c.append("int __stdcall %s(%s) { return 0; }" % (base, args))
(out / "glide3rec.c").write_text("\n".join(c) + "\n")
(out / "glide3rec_ids.txt").write_text(
    "".join("%d %s\n" % (v, k) for k, v in sorted(FNID.items(), key=lambda kv: kv[1]))
    + "%d grEnable/grDisable (key = mode)\n%d palette GR_TEXTABLE_PALETTE (content hash)\n"
      "%d palette GR_TEXTABLE_PALETTE_6666_EXT (content hash)\n" % (ID_ENABLE, ID_PAL, ID_PAL6666))
(out / "glide3x.def").write_text("LIBRARY glide3x.dll\nEXPORTS\n" +
                                 "".join("  %s = %s\n" % (n, n[1:]) for n in names) +
                                 "  stubrec_report\n  stubrec_state\n")
print("glide3rec_gen: %d glide3x entry points (recording vertices and the state)" % len(names))
