# instrument.py <tree>: the S4 review's R2 counters (scratch only, never committed) - who writes
# TMU0's scale 0 (fxtris.c's _NEW_TEXTURE block), which render starts carry TMU0 coordinates with
# a scale not above 0 (fxvb.c fxCheckTexSizes, at its end), and the state of the last scale write
# before each P4 render start that found none (fxnvsetup.h); printed at every context destroy
import sys
from pathlib import Path
g = Path(sys.argv[1]) / "src/mesa/drivers/glide"
def sub(f, old, new):
    p = g / f
    t = p.read_text(encoding="latin-1")
    assert t.count(old) == 1, (f, old[:60], t.count(old))
    p.write_text(t.replace(old, new), encoding="latin-1")
sub("fxvb.c", "void fxCheckTexSizes( GLcontext *ctx )\n{",
    "unsigned long r2_upd[16], r2_upd0[16], r2_keep[16], r2_rs[16], r2_rs0[16], r2_rs0tex[16],\n"
    "              r2_p4ns[40];\nint r2_lastw = 39;\n\n"
    "void fxCheckTexSizes( GLcontext *ctx )\n{")
sub("fxvb.c", "   if (fxMesa->lsCandidate)\n      fxlsTryRender(ctx);\n}",
    "   if (fxMesa->lsCandidate)\n      fxlsTryRender(ctx);\n"
    "   {\n      const int st = (int) fxMesa->d3state & 15;\n      r2_rs[st]++;\n"
    "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) {\n"
    "         r2_rs0[st]++;\n         if (fxMesa->SetupIndex & SETUP_TMU0)\n"
    "            r2_rs0tex[st]++;\n      }\n   }\n}")
sub("fxtris.c", "      if (t0->_Current && FX_TEXTURE_DATA(t0)) {\n         fxMesa->s0scale = FX_TEXTURE_DATA(t0)->sScale;",
    "      {\n         extern unsigned long r2_upd[16], r2_upd0[16], r2_keep[16];\n"
    "         extern int r2_lastw;\n         const int st = (int) fxMesa->d3state & 15;\n"
    "         if (t0->_Current && FX_TEXTURE_DATA(t0)) {\n            r2_upd[st]++;\n"
    "            if (!(FX_TEXTURE_DATA(t0)->sScale > 0.0f) || !(FX_TEXTURE_DATA(t0)->tScale > 0.0f)) {\n"
    "               r2_upd0[st]++;\n               r2_lastw = st;\n            }\n"
    "            else\n               r2_lastw = 20 + st;\n         }\n         else\n"
    "            r2_keep[st]++;\n      }\n"
    "      if (t0->_Current && FX_TEXTURE_DATA(t0)) {\n         fxMesa->s0scale = FX_TEXTURE_DATA(t0)->sScale;")
sub("fxnvsetup.h", "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f))\n         fxnv_p4_noscale++;",
    "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) {\n"
    "         extern unsigned long r2_p4ns[40];\n         extern int r2_lastw;\n"
    "         fxnv_p4_noscale++;\n         r2_p4ns[r2_lastw]++;\n      }")
sub("fxapi.c", "   if (fxnv10_installs(fxnv10_mode_cur))\n      fxnvDestroy(fxMesa);",
    "   {\n      extern unsigned long r2_upd[16], r2_upd0[16], r2_keep[16], r2_rs[16], r2_rs0[16],\n"
    "                           r2_rs0tex[16], r2_p4ns[40];\n      int i;\n"
    "      for (i = 0; i < 16; i++)\n         if (r2_upd[i] || r2_keep[i] || r2_rs[i])\n"
    "            rgl_log(\"r2 state %d: _NEW_TEXTURE TMU0 scale writes %lu (of them 0: %lu), not \"\n"
    "                    \"written (no driver data) %lu; render starts %lu, with TMU0 scale not > 0 \"\n"
    "                    \"%lu, of those carrying TMU0 coordinates %lu\", i, r2_upd[i], r2_upd0[i],\n"
    "                    r2_keep[i], r2_rs[i], r2_rs0[i], r2_rs0tex[i]);\n"
    "      for (i = 0; i < 40; i++)\n         if (r2_p4ns[i])\n"
    "            rgl_log(\"r2 p4 render starts with no TMU0 scale, the last scale write by state %d \"\n"
    "                    \"(%s): %lu\", i % 20, i == 39 ? \"none yet\" : i >= 20 ? \"not 0\" : \"0\",\n"
    "                    r2_p4ns[i]);\n   }\n"
    "   if (fxnv10_installs(fxnv10_mode_cur))\n      fxnvDestroy(fxMesa);")
print("instrumented")
