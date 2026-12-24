"""vcr-kmd D3D HAL (clean-room lane): G49's census, with the strip and fan
planner run in SHADOW - always on, log only, no register change (2026-12-23).

Design voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G49.md
sections 4.1 and 4.6. What is pinned here:

- the planner header (include/vcr_3dstrip.h) is integer only and Win32-free;
- the census is counted in the context, always on, in every drawing family
  (L, S, F, IL, IL2, IS, IF, IMM), and logged in ctx_free right after the
  513 what 2 line - only when the context drew;
- the new 513 'what' codes 45-50 are used once each, documented in
  vcr_events.h and registered in vcr_ioctl.h, and vcrlog decodes the lines;
- NOTHING on the drawing path changed: walk()'s tri()/imm_tri() lines are
  the old ones, the census writes no register and never calls prepare().
  Diag\\D3DFastSetup bit 2 is G49 PART A since 2026-12-24 (default off):
  with it set, strip_a() drives the chip from the same planner state; with
  it clear - as here - strip_a() returns 0 before anything and the drawing
  path is today's, proven against the build before it by
  tests/python/test_vcr_kmd_strip_a.py. Bit 3 is G49 PART B since the same
  day (default off, independent of bit 2): with it set, strip_b() drives the
  chip for the indexed lists; with it clear - as here - strip_b() returns 0
  before anything, proven against part A's tree by
  tests/python/test_vcr_kmd_strip_b.py. Proven by running
  the TRUE walk cases - today's and the FROZEN ones of origin/master 870ff1bd
  (2026-12-23, before the census) - side by side over random DP2 streams on
  the true tri()/imm_tri()/prepare(): the same triangles, in the same order,
  from the same vertices, with the same state sends. A stream that ends
  inside an IMM's alignment pad is held to the frozen walk on the stream
  WITHOUT that command: the frozen walk stepped past the end there and drew
  from beyond it (fixed 2026-12-23, tests/python/test_vcr_kmd_dp2walk.py);
- the census's counts, and its log lines, from their true source.

The planner itself is checked against an independent model of the setup
unit by tests/native/test_vcr_kmd_strip.c. NOT modelled by the census, and
said so in its log line: the continuation guard of section 4.2 (S/W or T/W
past 256), so its vertex counts are an upper bound on that axis - except for
the primitives part A sent (bit 2) and the lists part B sent (bit 3), whose
guard restarts reach the planner.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
D3D = (KMD / "display" / "vcrdd_d3d.c").read_text(encoding="latin-1")
D3H = (KMD / "display" / "vcrdd_3d.h").read_text(encoding="latin-1")
STRIP = (KMD / "include" / "vcr_3dstrip.h").read_text(encoding="latin-1")
EVH = (KMD / "include" / "vcr_events.h").read_text(encoding="latin-1")
IOH = (KMD / "include" / "vcr_ioctl.h").read_text(encoding="latin-1")
WHATS = (45, 46, 47, 48, 49, 50)


def _code(src):
    """the C without comments"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    """the function DEFINED by sig (a line starting with it) through its closing brace"""
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


def _struct(src, name):
    m = re.search(rf"^typedef struct {name} \{{.*?^\}} {name};\n", src, re.S | re.M)
    assert m, f"no struct {name}"
    return m.group(0)


def _define(src, name):
    m = re.search(rf"^#define {name}(?:\([^)]*\))?\s+[^\n]+\n", src, re.M)
    assert m, f"no #define {name}"
    return m.group(0)


WALK = _fn(D3D, "static HRESULT walk(")


def _cases(walk):
    """the walk's drawing cases: TRIANGLELIST through TRIANGLEFAN_IMM"""
    return walk[walk.index("        case D3DNTDP2OP_TRIANGLELIST: {"):
                walk.index("        case D3DNTDP2OP_LINELIST_IMM:")]


# The drawing cases of display/vcrdd_d3d.c walk() at origin/master 870ff1bd
# (2026-12-23), the last build before the census, byte for byte (md5 of the
# slice 14cde5dd31e0e52d44b902103cfd56c3). The OLD path: what the walk drew
# before G49's census, and must still draw.
FROZEN_OLD_CASES = r'''        case D3DNTDP2OP_TRIANGLELIST: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            for (i = 0; i < n; i++)
                tri(w, s + 3 * i, s + 3 * i + 1, s + 3 * i + 2);
            break;
        }
        case D3DNTDP2OP_TRIANGLESTRIP: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            for (i = 0; i < n; i++) {
                if (i & 1)
                    tri(w, s + i + 1, s + i, s + i + 2);    /* keep the winding */
                else
                    tri(w, s + i, s + i + 1, s + i + 2);
            }
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            for (i = 0; i < n; i++)
                tri(w, s, s + i + 1, s + i + 2);
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLELIST:          /* absolute v1 v2 v3 wFlags */
            NEED(n * 8);
            for (i = 0; i < n; i++)
                tri(w, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4));
            p += n * 8;
            break;
        case D3DNTDP2OP_INDEXEDTRIANGLELIST2: {       /* start, then v1 v2 v3 relative */
            ULONG s;
            NEED(2 + n * 6);
            s = rw(p);
            p += 2;
            for (i = 0; i < n; i++)
                tri(w, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4));
            p += n * 6;
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLESTRIP:
        case D3DNTDP2OP_INDEXEDTRIANGLEFAN: {         /* start, then n + 2 relative indices */
            ULONG s;
            NEED(2 + (n + 2) * 2);
            s = rw(p);
            p += 2;
            for (i = 0; i < n; i++) {
                ULONG a = s + rw(p + i * 2), b = s + rw(p + (i + 1) * 2),
                      cc = s + rw(p + (i + 2) * 2);
                if (op == D3DNTDP2OP_INDEXEDTRIANGLEFAN)
                    tri(w, s + rw(p), b, cc);
                else if (i & 1)
                    tri(w, b, a, cc);
                else
                    tri(w, a, b, cc);
            }
            p += (n + 2) * 2;
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN_IMM: {            /* edge flags, then n + 2 inline vertices */
            const UCHAR *v;
            NEED(4);
            p += 4;
            p = cmds + ((p - cmds + 3) & ~3);       /* vertex data is DWORD aligned */
            NEED((n + 2) * w->stride);
            v = p;
            for (i = 0; i < n && w->stride; i++)
                imm_tri(w, v, v + (i + 1) * w->stride, v + (i + 2) * w->stride);
            p += (n + 2) * w->stride;
            break;
        }
'''

# the walk's draw calls, as they were - each exactly once, unchanged
OLD_DRAW_LINES = (
    "                tri(w, s + 3 * i, s + 3 * i + 1, s + 3 * i + 2);",
    "                    tri(w, s + i + 1, s + i, s + i + 2);    /* keep the winding */",
    "                    tri(w, s + i, s + i + 1, s + i + 2);",
    "                tri(w, s, s + i + 1, s + i + 2);",
    "                tri(w, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4));",
    "                tri(w, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4));",
    "                    tri(w, s + rw(p), b, cc);",
    "                    tri(w, b, a, cc);",
    "                    tri(w, a, b, cc);",
    "                imm_tri(w, v, v + (i + 1) * w->stride, v + (i + 2) * w->stride);",
)

CENSUS_FUNCS = ("static ULONG cs_sat(", "static ULONG cs_x3(", "static void census_log(",
                "static int strip_ok(", "static int cs_idx_ok(", "static void cs_begin(",
                "static ULONG cs_family(", "static void cs_a_begin(", "static void cs_a_tri(",
                "static void cs_a_end(", "static void cs_b_begin(", "static void cs_b_count(",
                "static void cs_b_tri(", "static void cs_b_end(")


# ---- the planner header -----------------------------------------------------------------

def test_the_planner_header_is_pure_integer_and_win32_free():
    code = _code(STRIP)
    assert "#include" not in code                  # nothing: not even its own register header
    for bad in ("windows.h", "ntddk", "winddi", "ULONG", "DWORD", "float", "double", "EngSave",
                "w3(", "volatile"):
        assert bad not in code, bad
    # section 4.1, complete: the three constants, the two structs, the five calls
    assert re.search(r"#define VCR_ST_NONE\s+0xffffffffu", code)
    assert re.search(r"#define VCR_ST_START\s+1u", code)
    assert re.search(r"#define VCR_ST_CONT\s+2u", code)
    s = _struct(STRIP, "vcr_strip")
    assert re.search(r"unsigned a, b, c;", s) and all(f in s for f in ("odd;", "fan;", "single;"))
    st = _struct(STRIP, "vcr_strip_step")
    assert all(f in st for f in ("kind;", "set_mode;", "fan;", "v[3];"))
    for sig in ("static __inline void vcr_strip_open(vcr_strip *s)",
                "static __inline void vcr_strip_seq(vcr_strip *s, unsigned fan, unsigned k,",
                "static __inline void vcr_strip_tri(vcr_strip *s, unsigned a, unsigned b,",
                "static __inline void vcr_strip_break(vcr_strip *s)",
                "static __inline unsigned vcr_strip_close(vcr_strip *s)"):
        assert sig in STRIP, sig
    # every function is a static inline: no state, no symbol, nothing to link
    for m in re.finditer(r"^(\w[^\n(]*)\(", code, re.M):
        head = m.group(1)
        if "#" not in head and "typedef" not in head and "(" not in head and head.strip():
            assert head.startswith("static __inline "), head
    assert not re.search(r"^static\s+(?!__inline)", code, re.M)


# ---- the census: counted, always on -----------------------------------------------------

def test_the_census_is_counted_in_the_context_in_every_drawing_family():
    ctx = _code(_struct(D3D, "vcr_d3dctx"))
    assert re.search(r"ULONG\s+cs_cmds\[8\], cs_tris\[8\];", ctx)
    assert re.search(r"ULONG\s+st_prims, st_tris, st_verts, st_modes, st_ref_state, st_ref_range;",
                     ctx)
    assert re.search(r"ULONG\s+au_tris, au_start, au_cont, au_modes, au_cull, au_refused;", ctx)
    assert re.search(r"ULONG\s+cs_first, cs_mid;", ctx)
    assert re.search(r"#define VCR_CS_FAMILIES 8\b", D3D)
    for f in CENSUS_FUNCS:
        _fn(D3D, f)
    cases = _cases(WALK)
    blocks = re.split(r"\n        case ", "\n" + cases)[1:]
    want = {"D3DNTDP2OP_TRIANGLELIST:": ("cs_begin(c, &cp, VCR_CS_NONE);", "cs_family(c, &cp, VCR_CS_L);"),
            "D3DNTDP2OP_TRIANGLESTRIP:": ("cs_a_begin(c, &cp, s + n + 1 < w->nverts, 0);",
                                         "cs_a_end(c, &cp, VCR_CS_S);"),
            "D3DNTDP2OP_TRIANGLEFAN:": ("cs_a_begin(c, &cp, s + n + 1 < w->nverts, 1);",
                                       "cs_a_end(c, &cp, VCR_CS_F);"),
            "D3DNTDP2OP_INDEXEDTRIANGLELIST:": ("cs_b_begin(c, &cp);", "cs_b_end(c, &cp, VCR_CS_IL);"),
            "D3DNTDP2OP_INDEXEDTRIANGLELIST2:": ("cs_b_begin(c, &cp);", "cs_b_end(c, &cp, VCR_CS_IL2);"),
            "D3DNTDP2OP_INDEXEDTRIANGLEFAN:": ("cs_a_begin(c, &cp, cs_idx_ok(p, n + 2, s, w->nverts), fan);",
                                              "cs_a_end(c, &cp, fan ? VCR_CS_IF : VCR_CS_IS);"),
            "D3DNTDP2OP_TRIANGLEFAN_IMM:": ("cs_a_begin(c, &cp, 1, 1);",
                                           "cs_a_end(c, &cp, VCR_CS_IMM);")}
    seen = set()
    for b in blocks:
        label = b.split()[0]
        if label == "D3DNTDP2OP_INDEXEDTRIANGLESTRIP:":
            continue                                    # shares the next case's block
        assert label in want, label
        begin, end = want[label]
        assert begin in b and end in b, label
        # the shadow steps AFTER the draw it shadows, on the same loop pass
        assert b.index(begin) < b.index("tri(w") < b.index(end), label
        seen.add(label)
    assert seen == set(want)
    # always on: nothing the census runs reads a switch, a PDEV or the chip
    for f in CENSUS_FUNCS:
        body = _code(_fn(D3D, f))
        for bad in ("d3d_fast", "d3d_feat", "VCR_FS_", "Diag", "->pd", "pd->"):
            assert bad not in body, (f, bad)


def test_the_walkers_draw_calls_are_unchanged():
    cases = _cases(WALK)
    for line in OLD_DRAW_LINES:
        assert cases.count(line + "\n") == 1, line
        assert FROZEN_OLD_CASES.count(line + "\n") == 1, line
    code, old = _code(WALK), _code(FROZEN_OLD_CASES)
    calls = r"(?<![\w>.])tri\("                  # tri( - not imm_tri(, cs_a_tri(, vcr_strip_tri(
    assert len(re.findall(calls, code)) == len(re.findall(calls, old)) == 9
    assert len(re.findall(r"(?<![\w>.])imm_tri\(", code)) == 1
    # the loops still run every triangle, in the order they did - part A's
    # four (G49 part A, D3DFastSetup bit 2) start at strip_a(), which with bit
    # 2 clear returns 0 before anything (test_vcr_kmd_strip_a.py)
    part_a = ("for (i = strip_a(w, &cp, n, s, NULL, NULL); i < n; i++) {",    # S, F
              "for (i = strip_a(w, &cp, n, s, p, NULL); i < n; i++) {",       # IS, IF
              "for (i = strip_a(w, &cp, n, 0, NULL, v); i < n && w->stride; i++) {")    # IMM
    assert [cases.count(l) for l in part_a] == [2, 1, 1]
    assert cases.count("strip_a(") == 4 and cases.count("            strip_a_end(w, &cp);\n") == 4
    # part B's two (G49 part B, bit 3: IL and IL2) at strip_b(), which with bit
    # 3 clear returns 0 before anything (test_vcr_kmd_strip_b.py)
    part_b = ("for (i = strip_b(w, &cp, n, p, 8, 0); i < n; i++) {",          # IL
              "for (i = strip_b(w, &cp, n, p, 6, s); i < n; i++) {")          # IL2
    assert [cases.count(l) for l in part_b] == [1, 1]
    assert cases.count("strip_b(") == 2 and cases.count("            strip_b_end(w, &cp);\n") == 2

    def as_old(text):
        return re.sub(r"for \(i = strip_[ab]\(w, &cp, n, [^;]*\); ", "for (i = 0; ", text)

    for loop in ("for (i = 0; i < n; i++)", "for (i = 0; i < n && w->stride; i++)"):
        assert as_old(cases).count(loop) == FROZEN_OLD_CASES.count(loop), loop
    # what the census added beside a draw is the census and nothing else
    olds = set(l.strip() for l in _code(FROZEN_OLD_CASES).splitlines() if l.strip())
    in_call = False
    for l in (as_old(l.strip()) for l in _code(cases).splitlines()):
        if not l:
            continue
        census = "cs_" in l or in_call           # a census call, or the rest of one
        in_call = census and not l.endswith(";")
        if l in olds or l == "}" or l.endswith("{") and l[:-1].strip() in olds:
            continue                              # the old code, a brace for a loop body
        if l in ("strip_a_end(w, &cp);", "strip_b_end(w, &cp);"):
            continue                              # parts A and B: nothing unless they sent
        assert census or l in ("ULONG t0 = c->tris;",
                               "ULONG s, fan = op == D3DNTDP2OP_INDEXEDTRIANGLEFAN;",
                               # the IMM pad NEEDed before p steps over it
                               # (2026-12-23, test_vcr_kmd_dp2walk.py)
                               "NEED_PAD4();"), l
    # vertex(), VcrDd3dTriangle and tri()/imm_tri() themselves are not the census's:
    # the FPU file (vertex(), VcrDd3dTriangle) has no reference to it at all
    for f in ("static void tri(", "static const UCHAR *imm_tri("):
        assert "cs_" not in _fn(D3D, f)
    e3d = _code((KMD / "display" / "vcrdd_3d.c").read_text(encoding="latin-1"))
    for bad in ("cs_", "census", "SM_FAN", "VCR_ST_"):
        assert bad not in e3d, bad
    # part A's guard is the one thing the FPU file takes from the planner header
    assert re.findall(r"\bvcr_strip_\w+", e3d) == ["vcr_strip_big"]
    assert "vcr_strip_big" in _fn(e3d, "static ULONG st_big(")
    assert "vcr_strip" not in _code(_fn(e3d, "BOOL VcrDd3dTriangle("))
    assert "BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d" in e3d


def test_the_census_writes_no_register_and_calls_no_prepare():
    bodies = {f: _code(_fn(D3D, f)) for f in CENSUS_FUNCS}
    for f, body in bodies.items():
        for bad in ("w3(", "r3(", "VcrDd3d", "VcrDdRoom", "VcrDd3dRoom", "prepare(", "V3D_",
                    "EngSave", "EngRestore", "EngAlloc", "ExAllocate", "float", "double",
                    "SM_FAN", "SM_CULL", "setupMode", "regs."):
            assert bad not in body, (f, bad)
        if f != "static void census_log(":
            assert "VcrDd(" not in body, f            # only the logger logs
    # the census's lines in walk() call the census and nothing else
    for l in _code(_cases(WALK)).splitlines():
        if "cs_" in l:
            for call in re.findall(r"(?<![\w>.])(\w+)\(", l):
                assert call.startswith("cs_") or call in ("rw",), (l, call)
    # G53's counters in prepare(): after the sends succeeded, counts only
    pr = _code(_fn(D3D, "static BOOL prepare("))
    g53 = pr[pr.index("w->prepared = 1;"):]
    assert pr.index("VcrDd3dState(c->pd, &c->regs)") < pr.index("w->prepared = 1;")
    assert "c->cs_first++;" in g53 and "c->cs_mid++;" in g53 and "w->state_sent = 1;" in g53
    for bad in ("VcrDd", "w3(", "regs", "target"):
        assert bad not in g53, bad
    # no sSetupMode write was added but G49's: the state's one write, as
    # before, and the two G49 sends (the mode before a strip/fan vertex, and
    # putting it back) - reached only from strip_a()/strip_a_end() (bit 2) and
    # strip_b()/strip_b_end() (bit 3)
    disp = {f.name: _code(f.read_text(encoding="latin-1")) for f in (KMD / "display").glob("*.c")}
    writes = [(n, m.group(0)) for n, s in disp.items() for m in re.finditer(r"w3\([^;]*SSETUPMODE[^;]*;", s)]
    assert writes == [("vcrdd_3d.c", "w3(pd, V3D_SSETUPMODE, r->setupMode);")], writes
    stores = [(n, m.group(0)) for n, s in disp.items()
              for m in re.finditer(r"\.off = V3D_SSETUPMODE;", s)]
    assert stores == [("vcrdd_3d.c", ".off = V3D_SSETUPMODE;")] * 2, stores
    e3d = disp["vcrdd_3d.c"]
    assert ".off = V3D_SSETUPMODE;" in _fn(e3d, "static ULONG st_vertex(")
    assert ".off = V3D_SSETUPMODE;" in _fn(e3d, "BOOL VcrDd3dSetupMode(")
    # the fan bit is set on the chip by parts A and B alone, once each
    fans = [(n, len(re.findall(r"\bSM_FAN\b", s))) for n, s in disp.items() if "SM_FAN" in s]
    assert fans == [("vcrdd_d3d.c", 2)], fans
    assert "cp->mode | SM_FAN" in _code(_fn(D3D, "static ULONG strip_a("))
    assert "cp->mode | (o.fan ? SM_FAN : 0)" in _code(_fn(D3D, "static ULONG strip_b("))
    for f in ("static void strip_a_end(", "static void strip_b_end("):
        assert "SM_FAN" not in _code(_fn(D3D, f)), f        # put back: the state's own mode


def test_part_b_culls_exactly_where_compute_regs_sets_sm_cull():
    """Part B's shadow takes culling from the state compute_regs reads, on the
    same CULLMODE values. The harness below fakes compute_regs, so the two
    sources are pinned against each other here; set_rs stores CULLMODE
    unchecked, so a value outside NONE/CW/CCW must read as off on both
    sides (the harness runs 0 and 4)"""
    cr = _code(_fn(D3D, "static void compute_regs("))
    assert "DWORD cull = c->rs[D3DRENDERSTATE_CULLMODE];" in cr
    on = re.findall(r"if \(cull == (D3DCULL_\w+)\)\s*r->setupMode \|= SM_CULL\b", cr)
    assert sorted(on) == ["D3DCULL_CCW", "D3DCULL_CW"], on
    assert len(re.findall(r"\bSM_CULL\b", cr)) == 2, "SM_CULL set somewhere else in compute_regs"
    assert len(re.findall(r"\bcull\b", cr)) == 3, "compute_regs reads cull somewhere else"
    b = _code(_fn(D3D, "static void cs_b_begin("))
    assert "DWORD cull = c->rs[D3DRENDERSTATE_CULLMODE];" in b
    m = re.search(r"cp->cull = ([^;]*);", b)
    assert m, "cs_b_begin sets no cp->cull"
    assert sorted(re.findall(r"cull == (D3DCULL_\w+)", m.group(1))) == sorted(on), m.group(1)
    assert re.fullmatch(r"cull == D3DCULL_\w+ \|\| cull == D3DCULL_\w+", m.group(1)), m.group(1)


def test_d3dfastsetup_bits_2_and_3_are_read_where_parts_a_and_b_are():
    """Bit 2 (part A, 2026-12-24, default off) and bit 3 (part B, autostrip,
    the same day, default off) are each read in exactly two places - fast_arm,
    which arms them (and their test-only guard switch, bit 8, which needs one
    of them), and strip_a() / strip_b(), which act on them; the guard switch
    is read where the guard is. Nothing is reserved but PRUNE (bit 7)."""
    assert re.search(r"#define VCR_FS_STRIP\s+0x04u", IOH)
    assert re.search(r"#define VCR_FS_AUTOSTRIP\s+0x08u", IOH)
    assert re.search(r"#define VCR_FS_NOGUARD\s+0x100u", IOH)
    assert re.search(r"#define VCR_FS_RESERVED\s+\(VCR_FS_PRUNE\)", IOH)
    reads = {}
    for part in ("display", "miniport", "common"):
        for f in (KMD / part).glob("*.[ch]"):
            code = _code(f.read_text(encoding="latin-1"))
            for bit in ("VCR_FS_STRIP", "VCR_FS_AUTOSTRIP", "VCR_FS_NOGUARD"):
                if bit in code:
                    reads[(f.name, bit)] = len(re.findall(rf"\b{bit}\b", code))
    assert reads == {("vcrdd_2d.c", "VCR_FS_STRIP"): 2, ("vcrdd_2d.c", "VCR_FS_AUTOSTRIP"): 2,
                     ("vcrdd_2d.c", "VCR_FS_NOGUARD"): 5, ("vcrdd_d3d.c", "VCR_FS_STRIP"): 1,
                     ("vcrdd_d3d.c", "VCR_FS_AUTOSTRIP"): 1, ("vcrdd_3d.c", "VCR_FS_NOGUARD"): 1}, reads
    d2 = _code((KMD / "display" / "vcrdd_2d.c").read_text(encoding="latin-1"))
    for bit in ("VCR_FS_STRIP", "VCR_FS_AUTOSTRIP", "VCR_FS_NOGUARD"):
        assert d2.count(bit) == _code(_fn(d2, "static void fast_arm(")).count(bit), bit
    assert "VCR_FS_STRIP" in _code(_fn(D3D, "static ULONG strip_a("))
    assert "VCR_FS_AUTOSTRIP" in _code(_fn(D3D, "static ULONG strip_b("))
    e3d = _code((KMD / "display" / "vcrdd_3d.c").read_text(encoding="latin-1"))
    assert "VCR_FS_NOGUARD" in _fn(e3d, "static ULONG st_big(")


# ---- the log ----------------------------------------------------------------------------

def test_the_census_is_logged_in_ctx_free_only_when_the_context_drew():
    gone = _code(_fn(D3D, "static void ctx_free(vcr_d3dctx *c)"))
    assert gone.count("census_log(c);") == 1
    assert gone.index("context %u gone") < gone.index("census_log(c);") < \
        gone.index("VCR_EV_DD_D3D, 43,") < gone.index("fast_log(c);")
    # the 513/2 line is the one a host script parses, unchanged
    assert '"context %u gone: %u DrawPrimitives2, %u triangles%s, %u clears, %u unparsed, "' in gone
    cl = _code(_fn(D3D, "static void census_log("))
    # "drew" is the census's own triangle total - every tri()/imm_tri() call
    # sits in one of its families; saturating, so it never reads 0 again
    assert "t = cs_sat(t, c->cs_tris[f]);" in cl
    assert cl.index("if (!t)\n        return;") < cl.index("VcrDd(")
    assert re.findall(r"VCR_LV_(\w+)", cl) == ["INFO"] * len(WHATS)


def test_the_new_what_codes_are_unique_documented_and_registered():
    disp = [_code(f.read_text(encoding="latin-1")) for f in (KMD / "display").glob("*.c")]
    cl = _code(_fn(D3D, "static void census_log("))
    for what in WHATS:
        n = sum(len(re.findall(rf"VCR_EV_DD_D3D, {what},", s)) for s in disp)
        assert n == 1, what
        assert f"VCR_EV_DD_D3D, {what}," in cl, what
    used = sorted({int(w) for s in disp for w in re.findall(r"VCR_EV_DD_D3D, (\d+),", s)})
    assert max(used) == 54, used        # 51-52 G49 part A's, 53-54 part B's (test_vcr_kmd_strip_b.py)
    desc = re.search(r'VCR_EVENT\(VCR_EV_DD_D3D,\s*513,\s*"([^"]*)"\)', EVH).group(1)
    for text in ("45 G49 census", "46 G49 part A in shadow", "47 G49 part B in shadow",
                 "48 G49 shadow refusals", "49 G49 vertices", "50 G53 state sends"):
        assert text in desc, text
    # the allocation register names the range and moves its pointer on
    assert "45-50: G49's census" in IOH and "next free 513 what 55" in IOH
    assert "next free 513 what 45" not in IOH and "next free 513 what 51" not in IOH


def _census_formats():
    cl = _fn(D3D, "static void census_log(")
    return re.findall(r'"(context %u [^"]*)"', cl)


def test_the_census_lines_fit_the_ring():
    fmts = _census_formats()
    assert len(fmts) == len(WHATS)
    # the context id (MAX_CTX 32: two digits), every count at 8 digits - a
    # 37 M-triangle context is 8; the longest family name
    for f in fmts:
        text = f.replace("%u", "12345678", ).replace("context 12345678", "context 32", 1)
        text = text.replace("%s", "IMM")
        assert len(text) <= 95, (f, len(text))
    # the S/W guard is not modelled, and the summary line says so
    assert any("upper bound: no S/W guard" in f for f in fmts)


def test_vcrlog_decodes_the_census_lines():
    sys.path.insert(0, str(KMD / "tools"))
    import vcrlog  # noqa: E402
    ev = vcrlog.load_events()
    name, desc = ev[513]
    assert name == "DD_D3D" and "45 G49 census" in desc and "50 G53 state sends" in desc
    text = ("#vcrlog boot_count=4 version=1 entries=1024 next_seq=2 created=0\n"
            "1\t1000\t2\t2\t513\t4\t0000002d\t00000001\t00000003\t0000000a\t"
            "context 1 census S: 3 commands, 10 triangles\n"
            "2\t1001\t2\t2\t513\t4\t00000031\t00000001\t0000001e\t0000000c\t"
            "context 1 vertices 30 -> 12 by parts A+B, an upper bound: no S/W guard\n")
    hdr, ents = vcrlog.parse_tsv(text)
    assert [e["a"] for e in ents] == [45, 49]
    line = vcrlog.format_entry(ents[0], ev)
    assert "DD_D3D" in line and "0000002d 00000001 00000003 0000000a" in line
    assert line.endswith("context 1 census S: 3 commands, 10 triangles")
    assert vcrlog.format_entry(ents[1], ev).endswith("an upper bound: no S/W guard")


# ---- the true source, on the host ------------------------------------------------------

HARNESS = r'''
/* G49's census and the DP2 walk's drawing cases from their TRUE source:
 * vcrdd_d3d.c's tri(), imm_tri(), prepare(), payload(), set_rs(), rw(),
 * rd(), the census helpers, census_log() and ctx_free(), part A's strip_a(),
 * strip_a_end() and strip_a_log() and part B's strip_b(), strip_b_end() and
 * strip_b_log() (D3DFastSetup bits 2 and 3: CLEAR here, every other bit set -
 * so parts A and B send nothing, and their chip calls are faked to count that
 * they never ran), its structs and
 * limits, the walk's RENDERSTATE case and drawing cases - TODAY's and the
 * frozen ones of origin/master 870ff1bd - pasted in by the test. Faked:
 * prepare()'s callees (nothing armed), the chip (VcrDd3dTarget/State count
 * the sends, VcrDd3dTriangle records each triangle's three vertex pointers
 * and fails where a test plans it) and the log, which formats with the
 * driver's own vcr_vsnprintf into a ring-sized buffer. The planner is the
 * header's own, seen through a spy that records what the census hands it. */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include "vcr_fmt.c"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_3dregs.h"
#include "vcr_legacyrs.h"
#include "vcr_3dstrip.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned short WORD;
typedef unsigned char UCHAR;
typedef unsigned char BYTE;
typedef int BOOL;
typedef int HRESULT;
typedef DWORD *LPDWORD;
typedef void *PVOID;
typedef void *PDD_SURFACE_LOCAL;
typedef void *PDD_DIRECTDRAW_LOCAL;
#define TRUE 1
#define FALSE 0
/* the DX7 DDK's values (d3dtypes.h, d3dnthal.h) */
#define D3DRENDERSTATE_TEXTUREHANDLE 1
#define D3DRENDERSTATE_ZENABLE 7
#define D3DRENDERSTATE_FILLMODE 8
#define D3DRENDERSTATE_SHADEMODE 9
#define D3DRENDERSTATE_CULLMODE 22
#define D3DSHADE_FLAT 1
#define D3DSHADE_GOURAUD 2
#define D3DSHADE_PHONG 3
#define D3DFILL_POINT 1
#define D3DFILL_WIREFRAME 2
#define D3DFILL_SOLID 3
#define D3DCULL_NONE 1
#define D3DCULL_CW 2
#define D3DCULL_CCW 3
#define D3DTSS_TEXCOORDINDEX 11
#define D3DNTDP2OP_INDEXEDTRIANGLELIST 3
#define D3DNTDP2OP_RENDERSTATE 8
#define D3DNTDP2OP_TRIANGLELIST 18
#define D3DNTDP2OP_TRIANGLESTRIP 19
#define D3DNTDP2OP_INDEXEDTRIANGLESTRIP 20
#define D3DNTDP2OP_TRIANGLEFAN 21
#define D3DNTDP2OP_INDEXEDTRIANGLEFAN 22
#define D3DNTDP2OP_TRIANGLEFAN_IMM 23
#define D3DNTDP2OP_INDEXEDTRIANGLELIST2 26
/*@CONSTS@*/

typedef struct VCR_PDEV {
    ULONG g2d_ok, vtx_sent, prof_on, d3d_base, trt, d3d_fast;
    struct { unsigned long tris; } prof;
    struct { int on, armed; } cf;
} VCR_PDEV;
/*@TYPES@*/

ULONG g_vcr_eng_resets;
static ULONG g_tex_writes;
static vcr_d3dctx g_ctx[MAX_CTX];

/* prepare()'s callees, nothing armed */
static void trt_check(dp2walk *w) { (void)w; }
static void flip_check(dp2walk *w) { (void)w; }
static BOOL baseline(dp2walk *w) { (void)w; return TRUE; }
static void compute_regs(vcr_d3dctx *c) { c->dirty = 0; }
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s) { (void)c; (void)s; }
static void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void vtx_plan(dp2walk *w) { (void)w; }
/* the chip: the sends counted, every triangle recorded, a planned failure */
static int n_target, n_state;
static BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t)
{
    (void)t;
    if (!pd->g2d_ok)
        return FALSE;
    n_target++;
    return TRUE;
}
static BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r)
{
    (void)r;
    if (!pd->g2d_ok)
        return FALSE;
    n_state++;
    return TRUE;
}
#define REC_MAX 4096
static uintptr_t rec[REC_MAX][3];
static int nrec, fail_mod, fail_at;
static BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                            const UCHAR *v2)
{
    (void)pd;
    (void)d;
    if (nrec < REC_MAX) {
        rec[nrec][0] = (uintptr_t)a;
        rec[nrec][1] = (uintptr_t)b;
        rec[nrec][2] = (uintptr_t)v2;
    }
    nrec++;
    return !(fail_mod && nrec % fail_mod == fail_at);   /* the planned failure */
}
/* G49 parts A's and B's chip calls (vcrdd_3d.c): D3DFastSetup bits 2 and 3
 * are clear in this program, so strip_a() and strip_b() must never reach
 * them - counted, never reset */
static int n_part_a;
static ULONG VcrDd3dStripStart(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *a,
                               const UCHAR *b, const UCHAR *v2)
{
    (void)pd; (void)d; (void)smode; (void)a; (void)b; (void)v2;
    n_part_a++;
    return VCR3D_ST_FAIL;
}
static ULONG VcrDd3dStripNext(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *v)
{
    (void)pd; (void)d; (void)smode; (void)v;
    n_part_a++;
    return VCR3D_ST_FAIL;
}
static ULONG VcrDd3dStripY(const vcr3d_draw *d, const UCHAR *v)   /* part B's y keys */
{
    (void)d; (void)v;
    n_part_a++;
    return 0;
}
static BOOL VcrDd3dSetupMode(VCR_PDEV *pd, ULONG smode)
{
    (void)pd; (void)smode;
    n_part_a++;
    return FALSE;
}
/* the planner's inputs: every triangle the census hands it, with the chip
 * call it follows - then the header's own planner */
#define SPY_MAX 8192
static struct { unsigned v[3]; int rec; } spy[SPY_MAX];
static int nspy;
static void spy_rec(unsigned v0, unsigned v1, unsigned v2)
{
    if (nspy < SPY_MAX) {
        spy[nspy].v[0] = v0;
        spy[nspy].v[1] = v1;
        spy[nspy].v[2] = v2;
        spy[nspy].rec = nrec;
    }
    nspy++;
}
static void spy_seq(vcr_strip *s, unsigned fan, unsigned k, unsigned v0, unsigned v1,
                    unsigned v2, vcr_strip_step *o)
{
    spy_rec(v0, v1, v2);
    vcr_strip_seq(s, fan, k, v0, v1, v2, o);
}
static void spy_tri(vcr_strip *s, unsigned a, unsigned b, unsigned c, unsigned cull,
                    const unsigned *y, vcr_strip_step *o)
{
    spy_rec(a, b, c);
    if (y)                              /* the shadow passes none (strip_b alone has keys) */
        n_part_a++;
    vcr_strip_tri(s, a, b, c, cull, y, o);
}
#define vcr_strip_seq spy_seq
#define vcr_strip_tri spy_tri
/* ctx_free's other callees */
static void fast_log(vcr_d3dctx *c) { (void)c; }
static void VcrDd2dSync(VCR_PDEV *pd) { (void)pd; }
static void VcrDdTrtCtxGone(VCR_PDEV *pd, ULONG ctx) { (void)pd; (void)ctx; }
static void VcrDdProfLog(VCR_PDEV *pd, const char *at) { (void)pd; (void)at; }
static void EngFreeMem(PVOID p) { (void)p; }

/* the log: every entry kept - as the ring keeps it (msg), and whole (full) */
typedef struct { ULONG lv, code, a, b, c, d; char msg[VCR_LOG_MSG_LEN]; char full[512]; } log_ent;
static log_ent lg[64];
static int nlogs;
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{
    va_list ap;
    log_ent *e = &lg[nlogs < 64 ? nlogs : 63];
    e->lv = lv;
    e->code = code;
    e->a = a;
    e->b = b;
    e->c = c;
    e->d = d;
    va_start(ap, fmt);
    vcr_vsnprintf(e->msg, sizeof e->msg, fmt, ap);
    va_end(ap);
    va_start(ap, fmt);
    vcr_vsnprintf(e->full, sizeof e->full, fmt, ap);
    va_end(ap);
    nlogs++;
}

/*@FUNCS@*/

/* the walk around its true cases: the header as walk() reads it (op, then
 * a 16-bit count, 4 bytes in all); a stream that ends inside a command is -1 */
static int walk_new(dp2walk *w, const UCHAR *cmds, ULONG len)
{
    const UCHAR *p = cmds, *end = cmds + len;
    vcr_d3dctx *c = w->c;
    cs_prim cp;
    LPDWORD rstates = NULL;
    while (p < end) {
        BYTE op;
        ULONG n, i;
        NEED(4);
        op = p[0];
        n = rw(p + 2);
        p += 4;
        switch (op) {
/*@RS@*/
/*@NEW@*/
        default:
            return -2;
        }
    }
    return 0;
bad:
    return -1;
}

static int walk_old(dp2walk *w, const UCHAR *cmds, ULONG len)
{
    const UCHAR *p = cmds, *end = cmds + len;
    vcr_d3dctx *c = w->c;
    LPDWORD rstates = NULL;
    (void)c;
    while (p < end) {
        BYTE op;
        ULONG n, i;
        NEED(4);
        op = p[0];
        n = rw(p + 2);
        p += 4;
        switch (op) {
/*@RS@*/
/*@OLD@*/
        default:
            return -2;
        }
    }
    return 0;
bad:
    return -1;
}

static int fails;
#define CHECK(x) do { if (!(x)) { printf("  FAIL line %d: %s\n", __LINE__, #x); fails++; } } while (0)
#define CHECK_EQ(x, want) do { unsigned long long _g = (x), _w = (want); if (_g != _w) { \
    printf("  FAIL line %d: %s = %llu, want %llu\n", __LINE__, #x, _g, _w); fails++; } } while (0)

static ULONG rng = 0x2545f491u;
static ULONG rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }

/* ---- streams ---- */
static UCHAR buf[1 << 16];
static ULONG blen;
static UCHAR vb[256 * 32];
static void put8(ULONG v) { buf[blen++] = (UCHAR)v; }
static void put16(ULONG v) { put8(v & 0xff); put8((v >> 8) & 0xff); }
static void put32(ULONG v) { put16(v & 0xffff); put16(v >> 16); }
static void hdr(ULONG op, ULONG n) { put8(op); put8(0); put16(n); }
static void rs1(ULONG st, ULONG v) { hdr(D3DNTDP2OP_RENDERSTATE, 1); put32(st); put32(v); }

static VCR_PDEV P;
static vcr_d3dctx *C;
static dp2walk W;

static void world(ULONG nverts, ULONG stride, int drawable)
{
    memset(&P, 0, sizeof P);
    P.g2d_ok = 1;
    P.d3d_fast = ~(VCR_FS_STRIP | VCR_FS_AUTOSTRIP);    /* every D3DFastSetup bit but G49's */
    memset(g_ctx, 0, sizeof g_ctx);
    C = &g_ctx[0];
    C->in_use = 1;
    C->pd = &P;
    C->dirty = 1;
    C->rs[D3DRENDERSTATE_CULLMODE] = D3DCULL_CCW;       /* ctx_defaults; SHADE/FILLMODE 0 */
    g_vcr_eng_resets = 0;
    g_tex_writes = 0;
    memset(&W, 0, sizeof W);
    W.c = C;
    W.vb = vb;
    W.nverts = nverts;
    W.stride = stride;
    W.drawable = drawable;
    n_target = n_state = nrec = nspy = 0;
    fail_mod = fail_at = 0;
    nlogs = 0;
    blen = 0;
}

static void new_call(void)                  /* what DrawPrimitives2 does at entry */
{
    vcr_d3dctx *c = W.c;
    ULONG nv = W.nverts, st = W.stride;
    int dr = W.drawable;
    c->dp2s++;
    memset(&W, 0, sizeof W);
    W.c = c; W.vb = vb; W.nverts = nv; W.stride = st; W.drawable = dr;
}

static ULONG census_tris(void)
{
    ULONG f, t = 0;
    for (f = 0; f < VCR_CS_FAMILIES; f++)
        t += C->cs_tris[f];
    return t;
}

/* ---- 1. the drawing path is the old one ---- */
static ULONG fam_end[512], pad_lo[512], pad_hi[512];    /* an IMM's pad: [pad_lo, pad_hi) */
static int fam_of[512], ncmd;

static void gen_tri_idx(ULONG *t, ULONG range, ULONG *prev, int have_prev)
{
    if (have_prev && rnd() % 4) {                       /* share an edge with the last one */
        ULONG e = rnd() % 3, x = prev[e], y = prev[(e + 1) % 3];
        if (rnd() % 8) { t[0] = y; t[1] = x; } else { t[0] = x; t[1] = y; }
        t[2] = rnd() % range;
        if (rnd() % 2) { ULONG k = t[0]; t[0] = t[1]; t[1] = t[2]; t[2] = k; }
    } else {
        t[0] = rnd() % range; t[1] = rnd() % range; t[2] = rnd() % range;
    }
}

static void gen_stream(ULONG nverts, ULONG stride)
{
    int k, ncmds = 1 + (int)(rnd() % 12);
    ncmd = 0;
    for (k = 0; k < ncmds && blen < sizeof buf - 4096; k++) {
        ULONG op = rnd() % 9, n = rnd() % 4 == 0 ? 0 : 1 + rnd() % 24, i, s, range;
        ULONG prev[3] = { 0, 0, 0 }, t[3];
        int fam = -1;
        range = nverts + 3;                             /* some out of range */
        pad_lo[ncmd] = pad_hi[ncmd] = 0;
        switch (op) {
        case 0: {
            static const ULONG sts[4] = { D3DRENDERSTATE_SHADEMODE, D3DRENDERSTATE_FILLMODE,
                                          D3DRENDERSTATE_CULLMODE, D3DRENDERSTATE_ZENABLE };
            ULONG m = 1 + rnd() % 3;
            hdr(D3DNTDP2OP_RENDERSTATE, m);
            for (i = 0; i < m; i++) { put32(sts[rnd() % 4]); put32(rnd() % 4); }
            break; }
        case 1: hdr(D3DNTDP2OP_TRIANGLELIST, n); put16(rnd() % range); fam = VCR_CS_L; break;
        case 2: hdr(D3DNTDP2OP_TRIANGLESTRIP, n); put16(rnd() % range); fam = VCR_CS_S; break;
        case 3: hdr(D3DNTDP2OP_TRIANGLEFAN, n); put16(rnd() % range); fam = VCR_CS_F; break;
        case 4:
            hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST, n);
            for (i = 0; i < n; i++) {
                gen_tri_idx(t, range, prev, i != 0);
                put16(t[0]); put16(t[1]); put16(t[2]); put16(0);
                memcpy(prev, t, sizeof prev);
            }
            fam = VCR_CS_IL;
            break;
        case 5:
            s = rnd() % 4;
            hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST2, n);
            put16(s);
            for (i = 0; i < n; i++) {
                gen_tri_idx(t, range, prev, i != 0);
                put16(t[0]); put16(t[1]); put16(t[2]);
                memcpy(prev, t, sizeof prev);
            }
            fam = VCR_CS_IL2;
            break;
        case 6: case 7:
            s = rnd() % 4;
            hdr(op == 6 ? D3DNTDP2OP_INDEXEDTRIANGLESTRIP : D3DNTDP2OP_INDEXEDTRIANGLEFAN, n);
            put16(s);
            for (i = 0; i < n + 2; i++)
                put16(rnd() % 16 == 0 ? rnd() % range : rnd() % 8 == 0 ? i : (i + rnd() % 3) % range);
            fam = op == 6 ? VCR_CS_IS : VCR_CS_IF;
            break;
        default:
            n = rnd() % 10;
            hdr(D3DNTDP2OP_TRIANGLEFAN_IMM, n);
            put32(rnd());                               /* edge flags */
            pad_lo[ncmd] = blen;
            while (blen & 3)
                put8(0);
            pad_hi[ncmd] = blen;
            for (i = 0; i < (n + 2) * stride; i++)
                put8(rnd());
            fam = VCR_CS_IMM;
            break;
        }
        fam_of[ncmd] = fam;
        fam_end[ncmd++] = blen;
    }
}

static void check_census(int rc)
{
    ULONG f, cmds[VCR_CS_FAMILIES] = { 0 };
    int k;
    /* every command parsed whole counted in its family; triangles all accounted */
    for (k = 0; k < ncmd; k++)
        if (fam_of[k] >= 0 && fam_end[k] <= blen)
            cmds[fam_of[k]]++;
    for (f = 0; f < VCR_CS_FAMILIES; f++)
        CHECK_EQ(C->cs_cmds[f], cmds[f]);
    CHECK_EQ(census_tris(), C->tris);
    CHECK_EQ(C->au_start + C->au_cont, C->au_tris);
    CHECK_EQ(C->au_tris + C->au_refused, C->cs_tris[VCR_CS_IL] + C->cs_tris[VCR_CS_IL2]);
    CHECK(C->st_tris <= C->cs_tris[VCR_CS_S] + C->cs_tris[VCR_CS_F] + C->cs_tris[VCR_CS_IS] +
          C->cs_tris[VCR_CS_IF] + C->cs_tris[VCR_CS_IMM]);
    CHECK(C->st_verts <= 3 * C->st_tris && C->st_verts >= C->st_tris + 2 * C->st_prims);
    CHECK(C->au_cull <= C->au_start);
    CHECK_EQ(C->cs_first + C->cs_mid, (ULONG)n_state);   /* G53: the sends prepare() made */
    CHECK(C->cs_first <= 1);                              /* one DP2 call per round */
    /* the planner saw exactly the triangles the parts took, each right after
     * it reached the chip, with ITS vertices in tri()'s order: ids into the
     * vertex buffer, or an IMM's inline positions */
    CHECK_EQ(nspy, C->st_tris + C->au_tris);
    for (k = 0; k < nspy && k < SPY_MAX; k++) {
        int r = spy[k].rec - 1, j;
        if (r < 0 || r >= REC_MAX || (k && spy[k].rec <= spy[k - 1].rec)) {
            CHECK(!"a planner call follows its own chip call");
            continue;
        }
        if (rec[r][0] >= (uintptr_t)vb && rec[r][0] < (uintptr_t)(vb + sizeof vb)) {
            for (j = 0; j < 3; j++)
                CHECK(rec[r][j] == (uintptr_t)(vb + spy[k].v[j] * W.stride));
        } else {
            CHECK(rec[r][1] - rec[r][0] == (uintptr_t)(spy[k].v[1] - spy[k].v[0]) * W.stride);
            CHECK(rec[r][2] - rec[r][0] == (uintptr_t)(spy[k].v[2] - spy[k].v[0]) * W.stride);
            CHECK(spy[k].v[0] == 0 && spy[k].v[2] == spy[k].v[1] + 1);
        }
    }
    (void)rc;
}

static void t_the_drawing_path_is_the_old_one(void)
{
    static uintptr_t old_rec[REC_MAX][3];
    int trial, same = 1, drawn = 0, padcuts = 0, past = 0;
    for (trial = 0; trial < 3000; trial++) {
        ULONG nverts = rnd() % 48, stride = rnd() % 16 == 0 ? 0 : (rnd() & 1) ? 16 : 32;
        int drawable = rnd() % 10 != 0, fm = rnd() % 3 == 0 ? 3 + rnd() % 5 : 0;
        int fa = fm ? (int)(rnd() % fm) : 0, rc_old, rc_new, nrec_old, ns_old, nt_old, k, pk = -1;
        ULONG tris_old, shade = rnd() % 4, fill = rnd() % 4, cull = 1 + rnd() % 3, cut, olen;
        /* the same stream, the same world, twice */
        world(nverts, stride, drawable);
        gen_stream(nverts, stride);
        if (rnd() % 8 == 0 && blen) {                   /* a stream that ends inside a command */
            int npad = 0;
            cut = rnd() % blen;
            for (k = 0; k < ncmd; k++)
                npad += pad_hi[k] > pad_lo[k];
            if (npad && rnd() % 4) {                    /* most inside an IMM's pad */
                int j = (int)(rnd() % (ULONG)npad);
                for (k = 0; k < ncmd; k++)
                    if (pad_hi[k] > pad_lo[k] && j-- == 0)
                        cut = pad_lo[k] + rnd() % (pad_hi[k] - pad_lo[k]);
            }
            blen = cut;
        }
        cut = blen;
        /* A stream that ends inside an IMM's alignment pad: the frozen walk
         * stepped past the end there and drew from beyond it (fixed
         * 2026-12-23, test_vcr_kmd_dp2walk.py). The fixed walk must say the
         * stream is short (-1) having drawn exactly what the frozen walk
         * draws on the stream WITHOUT that command - so that is the stream
         * the frozen walk is given */
        for (k = 0; k < ncmd; k++)
            if (cut >= pad_lo[k] && cut < pad_hi[k])
                pk = k;
        olen = pk < 0 ? cut : pk ? fam_end[pk - 1] : 0;
        if (pk >= 0) {                                  /* what the frozen walk did there */
            int r;
            C->rs[D3DRENDERSTATE_SHADEMODE] = shade; C->rs[D3DRENDERSTATE_FILLMODE] = fill;
            C->rs[D3DRENDERSTATE_CULLMODE] = cull;
            fail_mod = fm; fail_at = fa;
            r = walk_old(&W, buf, cut);
            padcuts++;
            for (k = 0; k < nrec && k < REC_MAX; k++)
                past += rec[k][2] >= (uintptr_t)(buf + cut) && rec[k][2] < (uintptr_t)(buf + sizeof buf);
            CHECK_EQ(r, 0);                             /* it said all was well */
            world(nverts, stride, drawable);
            blen = cut;
        }
        C->rs[D3DRENDERSTATE_SHADEMODE] = shade; C->rs[D3DRENDERSTATE_FILLMODE] = fill;
        C->rs[D3DRENDERSTATE_CULLMODE] = cull;
        fail_mod = fm; fail_at = fa;
        rc_old = walk_old(&W, buf, olen);
        if (pk >= 0) {
            CHECK_EQ(rc_old, 0);
            rc_old = -1;                                /* the fixed walk: short */
        }
        nrec_old = nrec; ns_old = n_state; nt_old = n_target; tris_old = C->tris;
        memcpy(old_rec, rec, sizeof rec);
        world(nverts, stride, drawable);
        blen = cut;
        C->rs[D3DRENDERSTATE_SHADEMODE] = shade; C->rs[D3DRENDERSTATE_FILLMODE] = fill;
        C->rs[D3DRENDERSTATE_CULLMODE] = cull;
        fail_mod = fm; fail_at = fa;
        rc_new = walk_new(&W, buf, blen);
        if (rc_new != rc_old || nrec != nrec_old || n_state != ns_old || n_target != nt_old ||
            C->tris != tris_old ||
            memcmp(old_rec, rec, sizeof rec[0] * (size_t)(nrec < REC_MAX ? nrec : REC_MAX))) {
            if (same)
                printf("  FAIL stream %d: rc %d/%d, triangles %d/%d, state sends %d/%d\n", trial,
                       rc_old, rc_new, nrec_old, nrec, ns_old, n_state);
            same = 0;
        }
        drawn += nrec;
        check_census(rc_new);
    }
    CHECK(same);
    CHECK(drawn > 20000);                               /* the streams did draw */
    CHECK(padcuts > 30 && past > 0);                    /* and ended in pads, often */
    printf("  drawing path: 3000 random streams, %d triangles, the same as the frozen walk;\n"
           "  %d ending inside an IMM's pad: -1, drawing what the frozen walk drew without that\n"
           "  command (the frozen walk itself: 0, and %d triangles from past the end)\n",
           drawn, padcuts, past);
}

/* ---- 2. the census's counts ---- */
static void run(void) { new_call(); walk_new(&W, buf, blen); blen = 0; }

static void strip_cmd(ULONG op, ULONG n, ULONG s) { hdr(op, n); put16(s); }

static void idx_cmd(ULONG op, ULONG n, ULONG s, const ULONG *idx)  /* IS / IF: n + 2 indices */
{
    ULONG i;
    hdr(op, n); put16(s);
    for (i = 0; i < n + 2; i++) put16(idx[i]);
}

static void list2_cmd(ULONG n, ULONG s, const ULONG (*t)[3])
{
    ULONG i;
    hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST2, n); put16(s);
    for (i = 0; i < n; i++) { put16(t[i][0]); put16(t[i][1]); put16(t[i][2]); }
}

static void list_cmd(ULONG n, const ULONG (*t)[3])
{
    ULONG i;
    hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST, n);
    for (i = 0; i < n; i++) { put16(t[i][0]); put16(t[i][1]); put16(t[i][2]); put16(0); }
}

static ULONG seq[64];
static ULONG strip_tris[64][3], fan_tris[64][3];

static void t_part_a_counts(void)
{
    ULONG i;
    for (i = 0; i < 64; i++) seq[i] = i;
    for (i = 0; i < 62; i++) {                          /* a strip, a fan, in D3D order */
        strip_tris[i][0] = (i & 1) ? i + 1 : i; strip_tris[i][1] = (i & 1) ? i : i + 1;
        strip_tris[i][2] = i + 2;
        fan_tris[i][0] = 0; fan_tris[i][1] = i + 1; fan_tris[i][2] = i + 2;
    }
    /* S: n + 2 vertices for n triangles, where the walk sends 3n; no mode write */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_S], 1); CHECK_EQ(C->cs_tris[VCR_CS_S], 10); CHECK_EQ(C->tris, 10);
    CHECK_EQ(C->st_prims, 1); CHECK_EQ(C->st_tris, 10); CHECK_EQ(C->st_verts, 12);
    CHECK_EQ(C->st_modes, 0);
    CHECK_EQ(C->st_ref_state + C->st_ref_range + C->au_refused, 0);
    CHECK_EQ(nrec, 10);                                 /* the chip still got 10 triangles */
    /* F: the same, with the fan bit set once and put back */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLEFAN, 10, 0);
    run();
    CHECK_EQ(C->st_tris, 10); CHECK_EQ(C->st_verts, 12); CHECK_EQ(C->st_modes, 2);
    /* IS and IF: the same over n + 2 indices */
    world(64, 32, 1);
    idx_cmd(D3DNTDP2OP_INDEXEDTRIANGLESTRIP, 10, 1, seq);
    idx_cmd(D3DNTDP2OP_INDEXEDTRIANGLEFAN, 10, 1, seq);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_IS], 1); CHECK_EQ(C->cs_cmds[VCR_CS_IF], 1);
    CHECK_EQ(C->st_prims, 2); CHECK_EQ(C->st_tris, 20); CHECK_EQ(C->st_verts, 24);
    CHECK_EQ(C->st_modes, 2);
    /* IMM: inline, so always in range */
    world(64, 32, 1);
    hdr(D3DNTDP2OP_TRIANGLEFAN_IMM, 5); put32(0);
    while (blen & 3) put8(0);
    for (i = 0; i < 7 * 32; i++) put8(0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_IMM], 1); CHECK_EQ(C->cs_tris[VCR_CS_IMM], 5);
    CHECK_EQ(C->st_verts, 7); CHECK_EQ(C->st_modes, 2);
    /* IMM with no stride draws nothing: neither taken nor refused */
    world(64, 0, 1);
    hdr(D3DNTDP2OP_TRIANGLEFAN_IMM, 5); put32(0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_IMM], 1); CHECK_EQ(C->tris, 0);
    CHECK_EQ(C->st_prims + C->st_ref_state + C->st_ref_range, 0);
    /* strip_ok: flat shading, a point or wireframe fill refuse; 0, Gouraud,
     * Phong and solid do not. Refused, the primitive draws as it always did */
    {
        static const ULONG shade[] = { 0, D3DSHADE_FLAT, D3DSHADE_GOURAUD, D3DSHADE_PHONG, 0, 0, 0 };
        static const ULONG fill[] = { 0, 0, 0, 0, D3DFILL_POINT, D3DFILL_WIREFRAME, D3DFILL_SOLID };
        static const int ok[] = { 1, 0, 1, 1, 0, 0, 1 };
        int k;
        for (k = 0; k < 7; k++) {
            world(64, 32, 1);
            rs1(D3DRENDERSTATE_SHADEMODE, shade[k]);
            rs1(D3DRENDERSTATE_FILLMODE, fill[k]);
            strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
            list2_cmd(10, 0, (const ULONG (*)[3])strip_tris);
            run();
            CHECK_EQ(C->tris, 20); CHECK_EQ(nrec, 20);
            CHECK_EQ(C->st_prims, (ULONG)ok[k]); CHECK_EQ(C->st_ref_state, (ULONG)!ok[k]);
            CHECK_EQ(C->au_tris, ok[k] ? 10u : 0u); CHECK_EQ(C->au_refused, ok[k] ? 0u : 10u);
        }
    }
    /* out of range: S needs s + n + 2 <= nverts; IS each index. Refused,
     * tri() still skips just the bad triangles */
    world(11, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);         /* vertex 11 missing: the last one */
    run();
    CHECK_EQ(C->st_ref_range, 1); CHECK_EQ(C->st_prims, 0); CHECK_EQ(C->cs_tris[VCR_CS_S], 9);
    world(12, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);         /* exactly in range */
    run();
    CHECK_EQ(C->st_ref_range, 0); CHECK_EQ(C->st_prims, 1);
    world(64, 32, 1);
    {
        ULONG bad[12];
        memcpy(bad, seq, sizeof bad);
        bad[7] = 900;
        idx_cmd(D3DNTDP2OP_INDEXEDTRIANGLESTRIP, 10, 0, bad);
    }
    run();
    CHECK_EQ(C->st_ref_range, 1); CHECK_EQ(C->cs_tris[VCR_CS_IS], 7);   /* 5, 6, 7 skipped */
    /* n = 0: a command, no triangle, neither column */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 0, 0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_S], 1); CHECK_EQ(C->cs_tris[VCR_CS_S], 0);
    CHECK_EQ(C->st_prims + C->st_ref_state + C->st_ref_range, 0);
    /* a triangle that did not reach the chip breaks the strip: a START, and
     * START from then on (the slots hold a D3D-ordered triangle) */
    world(64, 32, 1);
    fail_mod = 1000; fail_at = 4;                       /* the 4th VcrDd3dTriangle fails */
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
    run();
    CHECK_EQ(C->tris, 9); CHECK_EQ(nrec, 10);
    CHECK_EQ(C->st_tris, 9); CHECK_EQ(C->st_verts, 3 + 1 + 1 + 6 * 3);
    /* not drawable: the commands count, nothing else */
    world(64, 32, 0);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_S], 1); CHECK_EQ(C->tris, 0); CHECK_EQ(C->st_prims, 0);
    CHECK_EQ(n_state, 0); CHECK_EQ(C->cs_first, 0);
}

static void t_part_b_counts(void)
{
    static ULONG t[16][3];
    ULONG i;
    /* IL2 in strip order: one START, then CONTs; culling (CCW) agrees */
    world(64, 32, 1);
    list2_cmd(10, 0, (const ULONG (*)[3])strip_tris);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_IL2], 1); CHECK_EQ(C->cs_tris[VCR_CS_IL2], 10);
    CHECK_EQ(C->au_tris, 10); CHECK_EQ(C->au_start, 1); CHECK_EQ(C->au_cont, 9);
    CHECK_EQ(C->au_modes, 0); CHECK_EQ(C->au_cull, 0);
    /* in fan order: the fan bit once, and its restore */
    world(64, 32, 1);
    list2_cmd(10, 0, (const ULONG (*)[3])fan_tris);
    run();
    CHECK_EQ(C->au_start, 1); CHECK_EQ(C->au_cont, 9); CHECK_EQ(C->au_modes, 2);
    /* IL, absolute indices: the same */
    world(64, 32, 1);
    list_cmd(10, (const ULONG (*)[3])strip_tris);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_IL], 1); CHECK_EQ(C->au_cont, 9);
    /* an inconsistently wound pair: (0,1,2) then (1,2,3). Culling on (CCW,
     * and CW): a START; culling off: a CONT. Off is every value compute_regs
     * sets no SM_CULL for - NONE, and what set_rs stores unchecked: 0, 4 */
    {
        static const ULONG pair[2][3] = { { 0, 1, 2 }, { 1, 2, 3 } };
        static const ULONG cm[5] = { D3DCULL_NONE, D3DCULL_CW, D3DCULL_CCW, 0, 4 };
        static const int on[5] = { 0, 1, 1, 0, 0 };
        int k;
        for (k = 0; k < 5; k++) {
            world(64, 32, 1);
            rs1(D3DRENDERSTATE_CULLMODE, cm[k]);
            list_cmd(2, pair);
            run();
            CHECK_EQ(C->rs[D3DRENDERSTATE_CULLMODE], cm[k]);     /* stored as given */
            CHECK_EQ(C->au_start, on[k] ? 2u : 1u); CHECK_EQ(C->au_cull, on[k] ? 1u : 0u);
            CHECK_EQ(C->au_cont, on[k] ? 0u : 1u);
        }
    }
    /* a fan, a jump, the fan again: the START at the jump keeps the fan bit
     * (a START draws the same either way), so the context's mode writes are
     * the one set and its restore */
    {
        static const ULONG fj[6][3] = { { 0, 1, 2 }, { 0, 2, 3 }, { 0, 3, 4 },
                                        { 10, 11, 12 }, { 10, 12, 13 }, { 10, 13, 14 } };
        world(64, 32, 1);
        list2_cmd(6, 0, fj);
        run();
        CHECK_EQ(C->au_tris, 6); CHECK_EQ(C->au_start, 2); CHECK_EQ(C->au_cont, 4);
        CHECK_EQ(C->au_modes, 2);
    }
    /* an out-of-range triangle: skipped as today, then a fresh START */
    for (i = 0; i < 6; i++) memcpy(t[i], strip_tris[i], sizeof t[i]);
    t[3][2] = 900;
    world(64, 32, 1);
    list2_cmd(6, 0, (const ULONG (*)[3])t);
    run();
    CHECK_EQ(C->cs_tris[VCR_CS_IL2], 5);
    CHECK_EQ(C->au_tris, 5); CHECK_EQ(C->au_start, 2); CHECK_EQ(C->au_cont, 3);
    /* ... even where the next one would continue the slots the chip still
     * holds: (4,3,5) after (2,3,4), a skipped one between - a START */
    memcpy(t[0], strip_tris[0], sizeof t[0]);
    memcpy(t[1], strip_tris[1], sizeof t[1]);
    memcpy(t[2], strip_tris[2], sizeof t[2]);
    t[3][0] = 900; t[3][1] = 3; t[3][2] = 4;
    memcpy(t[4], strip_tris[3], sizeof t[4]);
    world(64, 32, 1);
    list2_cmd(5, 0, (const ULONG (*)[3])t);
    run();
    CHECK_EQ(C->au_tris, 4); CHECK_EQ(C->au_start, 2); CHECK_EQ(C->au_cont, 2);
    /* the same four with nothing skipped between: they continue */
    memcpy(t[3], strip_tris[3], sizeof t[3]);
    world(64, 32, 1);
    list2_cmd(4, 0, (const ULONG (*)[3])t);
    run();
    CHECK_EQ(C->au_tris, 4); CHECK_EQ(C->au_start, 1); CHECK_EQ(C->au_cont, 3);
    /* a TRIANGLELIST is counted, never stripped */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLELIST, 4, 0);
    run();
    CHECK_EQ(C->cs_cmds[VCR_CS_L], 1); CHECK_EQ(C->cs_tris[VCR_CS_L], 4);
    CHECK_EQ(C->st_prims + C->st_tris + C->au_tris + C->au_refused, 0);
}

static void t_g53_counts(void)
{
    /* the first send of a call, and again mid-call after a state change */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);
    rs1(D3DRENDERSTATE_ZENABLE, 1);                     /* dirty: sent again */
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);          /* clean: not sent */
    run();
    CHECK_EQ(n_state, 2); CHECK_EQ(C->cs_first, 1); CHECK_EQ(C->cs_mid, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);          /* the next call: sent first again */
    run();
    CHECK_EQ(n_state, 3); CHECK_EQ(C->cs_first, 2); CHECK_EQ(C->cs_mid, 1);
    /* mid-call, a setting that changes nothing is not a send */
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);
    rs1(D3DRENDERSTATE_ZENABLE, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 3, 0);
    run();
    CHECK_EQ(n_state, 4); CHECK_EQ(C->cs_first, 3); CHECK_EQ(C->cs_mid, 1);
    /* a call that draws nothing sends nothing */
    rs1(D3DRENDERSTATE_ZENABLE, 0);
    run();
    CHECK_EQ(n_state, 4); CHECK_EQ(C->cs_first, 3);
    /* saturating */
    C->cs_mid = 0xffffffffu;
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 1, 0);
    rs1(D3DRENDERSTATE_ZENABLE, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 1, 0);
    run();
    CHECK_EQ(n_state, 6); CHECK_EQ(C->cs_first, 4); CHECK_EQ(C->cs_mid, 0xffffffffu);
}

static int find_log(ULONG what)
{
    int i;
    for (i = 0; i < nlogs && i < 64; i++)
        if (lg[i].code == VCR_EV_DD_D3D && lg[i].a == what)
            return i;
    return -1;
}

static void t_the_log(void)
{
    int i, k;
    /* a context that drew: S + F (part A), an IL2 strip (part B), a flat strip (refused) */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
    strip_cmd(D3DNTDP2OP_TRIANGLEFAN, 10, 0);
    list2_cmd(10, 0, (const ULONG (*)[3])strip_tris);
    rs1(D3DRENDERSTATE_SHADEMODE, D3DSHADE_FLAT);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 2, 0);
    run();
    nlogs = 0;
    census_log(C);
    {
        static const char *const want[] = {
            "context 1 census S: 2 commands, 12 triangles",
            "context 1 census F: 1 commands, 10 triangles",
            "context 1 census IL2: 1 commands, 10 triangles",
            "context 1 part A: 20 tris -> 24 vertices, 2 prims, 2 mode writes",
            "context 1 part B: 1 START + 9 CONT, 0 mode writes, 0 cull starts",
            "context 1 refused: part A 1 by state + 0 by range prims, part B 0 tris",
            /* 32 triangles: 96 today; 2 refused at 3, 24 for part A, 3 + 9 for part B */
            "context 1 vertices 96 -> 42 by parts A+B, an upper bound: no S/W guard",
            "context 1 state sent 1 times first in a call, 1 again mid-call" };
        static const ULONG what[] = { 45, 45, 45, 46, 47, 48, 49, 50 };
        CHECK_EQ(nlogs, 8);
        for (i = 0; i < 8 && i < nlogs; i++) {
            CHECK_EQ(lg[i].code, VCR_EV_DD_D3D); CHECK_EQ(lg[i].lv, VCR_LV_INFO);
            CHECK_EQ(lg[i].a, what[i]); CHECK_EQ(lg[i].b, 1);
            if (strcmp(lg[i].msg, want[i])) {
                printf("  FAIL line %d: [%s] want [%s]\n", __LINE__, lg[i].msg, want[i]);
                fails++;
            }
        }
        CHECK_EQ(lg[0].c, 2); CHECK_EQ(lg[0].d, 12);    /* 45: commands, triangles */
        CHECK_EQ(lg[3].c, 20); CHECK_EQ(lg[3].d, 24);   /* 46: triangles, vertices */
        CHECK_EQ(lg[4].c, 1); CHECK_EQ(lg[4].d, 9);     /* 47: STARTs, CONTs */
        CHECK_EQ(lg[5].c, 1); CHECK_EQ(lg[5].d, 0);     /* 48: part A prims, part B tris */
        CHECK_EQ(lg[6].c, 96); CHECK_EQ(lg[6].d, 42);   /* 49: today, with A + B */
        CHECK_EQ(lg[7].c, 1); CHECK_EQ(lg[7].d, 1);     /* 50: first, mid-call */
    }
    /* ctx_free: the census right after the 513/2 line, when it drew ... */
    nlogs = 0;
    ctx_free(C);
    CHECK_EQ(nlogs, 9);
    CHECK_EQ(lg[0].a, 2); CHECK_EQ(lg[1].a, 45); CHECK_EQ(lg[8].a, 50);
    CHECK_EQ(C->in_use, 0);                             /* and the context cleared */
    /* ... and nothing more when it drew nothing (a call, no triangle) */
    world(64, 32, 0);
    strip_cmd(D3DNTDP2OP_TRIANGLESTRIP, 10, 0);
    run();
    nlogs = 0;
    ctx_free(C);
    CHECK_EQ(nlogs, 1); CHECK_EQ(lg[0].a, 2);
    /* no refusal: no 48; no list: no 47; lists only: no 46 */
    world(64, 32, 1);
    list2_cmd(10, 0, (const ULONG (*)[3])fan_tris);
    run();
    nlogs = 0;
    census_log(C);
    CHECK(find_log(46) < 0 && find_log(48) < 0 && find_log(47) >= 0 && find_log(49) >= 0);
    k = find_log(47);
    if (k >= 0)
        CHECK(!strcmp(lg[k].msg, "context 1 part B: 1 START + 9 CONT, 2 mode writes, 0 cull starts"));
    /* TRIANGLEFAN_IMM only - the runtime's clipped fans: part A's line from
     * that family alone (n triangles in n + 2 vertices); no 47, no 48 */
    world(64, 32, 1);
    hdr(D3DNTDP2OP_TRIANGLEFAN_IMM, 5); put32(0);
    while (blen & 3) put8(0);
    for (i = 0; i < 7 * 32; i++) put8(0);
    run();
    nlogs = 0;
    census_log(C);
    CHECK_EQ(nlogs, 4);
    CHECK(find_log(45) >= 0 && find_log(46) >= 0 && find_log(47) < 0 && find_log(48) < 0);
    k = find_log(45);
    if (k >= 0)
        CHECK(!strcmp(lg[k].msg, "context 1 census IMM: 1 commands, 5 triangles"));
    k = find_log(46);
    if (k >= 0) {
        CHECK_EQ(lg[k].c, 5); CHECK_EQ(lg[k].d, 7);
        CHECK(!strcmp(lg[k].msg, "context 1 part A: 5 tris -> 7 vertices, 1 prims, 2 mode writes"));
    }
    k = find_log(49);
    if (k >= 0)
        CHECK(!strcmp(lg[k].msg, "context 1 vertices 15 -> 7 by parts A+B, an upper bound: no S/W guard"));
    /* an IL only, flat shaded: part B refuses all of it, and only the 48
     * line says why line 49 keeps 3 vertices a triangle; no 46 */
    world(64, 32, 1);
    rs1(D3DRENDERSTATE_SHADEMODE, D3DSHADE_FLAT);
    list_cmd(10, (const ULONG (*)[3])strip_tris);
    run();
    nlogs = 0;
    census_log(C);
    CHECK_EQ(nlogs, 5);
    CHECK(find_log(46) < 0 && find_log(47) >= 0 && find_log(48) >= 0);
    k = find_log(47);
    if (k >= 0)
        CHECK(!strcmp(lg[k].msg, "context 1 part B: 0 START + 0 CONT, 0 mode writes, 0 cull starts"));
    k = find_log(48);
    if (k >= 0) {
        CHECK_EQ(lg[k].c, 0); CHECK_EQ(lg[k].d, 10);
        CHECK(!strcmp(lg[k].msg, "context 1 refused: part A 0 by state + 0 by range prims, part B 10 tris"));
    }
    k = find_log(49);
    if (k >= 0)
        CHECK(!strcmp(lg[k].msg, "context 1 vertices 30 -> 30 by parts A+B, an upper bound: no S/W guard"));
    /* a TRIANGLELIST only: its family, the vertices (no part takes it) and G53 */
    world(64, 32, 1);
    strip_cmd(D3DNTDP2OP_TRIANGLELIST, 4, 0);
    run();
    nlogs = 0;
    census_log(C);
    CHECK_EQ(nlogs, 3);
    CHECK(!strcmp(lg[0].msg, "context 1 census L: 1 commands, 4 triangles"));
    CHECK(!strcmp(lg[1].msg, "context 1 vertices 12 -> 12 by parts A+B, an upper bound: no S/W guard"));
    CHECK(!strcmp(lg[2].msg, "context 1 state sent 1 times first in a call, 0 again mid-call"));
    /* the widest lines: context 32, every count 8 digits - each line whole
     * inside the ring's 95 characters */
    for (k = 0; k < 2; k++) {
        ULONG v = k ? 0xffffffffu : 99999999u;
        world(64, 32, 1);
        C = &g_ctx[31];
        C->pd = &P;
        for (i = 0; i < VCR_CS_FAMILIES; i++) {
            C->cs_cmds[i] = v;
            C->cs_tris[i] = v;
        }
        C->st_prims = C->st_tris = C->st_verts = C->st_modes = C->st_ref_state = C->st_ref_range = v;
        C->au_tris = C->au_start = C->au_cont = C->au_modes = C->au_cull = C->au_refused = v;
        C->cs_first = C->cs_mid = v;
        nlogs = 0;
        census_log(C);
        CHECK_EQ(nlogs, 13);
        for (i = 0; i < nlogs && i < 64; i++) {
            CHECK_EQ(lg[i].b, 32);
            CHECK(strlen(lg[i].msg) <= 95);
            if (!k && strlen(lg[i].full) > 95) {
                printf("  FAIL line %d: %u chars: %s\n", __LINE__, (unsigned)strlen(lg[i].full), lg[i].full);
                fails++;
            }
        }
        /* hours of play: saturated, never wrapped - the sums included */
        i = find_log(49);
        if (k && i >= 0) {
            CHECK_EQ(lg[i].c, 0xffffffffu);
            CHECK_EQ(lg[i].d, 0xffffffffu);
        }
        if (!k && i >= 0) {               /* 8 x 99999999 drawn; A and B took 99999999 each */
            CHECK_EQ(lg[i].c, 3ull * 8 * 99999999u);
            CHECK_EQ(lg[i].d, 3ull * 6 * 99999999u + 99999999u + 3ull * 99999999u + 99999999u);
        }
    }
    /* the saturating adds themselves */
    CHECK_EQ(cs_sat(0xfffffff0u, 0x20u), 0xffffffffu); CHECK_EQ(cs_sat(1, 2), 3);
    CHECK_EQ(cs_x3(0x55555555u), 0xffffffffu); CHECK_EQ(cs_x3(0x55555556u), 0xffffffffu);
    CHECK_EQ(cs_x3(7), 21);
}

int main(void)
{
    t_the_drawing_path_is_the_old_one();
    t_part_a_counts();
    t_part_b_counts();
    t_g53_counts();
    t_the_log();
    CHECK_EQ(n_part_a, 0);                              /* parts A and B sent nothing, anywhere */
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

PART_A_FUNCS = ("static void cs_a_count(", "static void strip_a_log(",
                "static const UCHAR *st_vtx(", "static ULONG strip_a(", "static void strip_a_end(",
                # part B's (bit 3, 2026-12-24)
                "static void strip_b_log(", "static ULONG strip_b(", "static void strip_b_end(")
HARNESS_FUNCS = ("static WORD rw(", "static DWORD rd(", "static void payload(",
                 "static BOOL prepare(", "static void tri(", "static const UCHAR *imm_tri(",
                 "static void set_rs(") + CENSUS_FUNCS + ("static void ctx_free(",) + PART_A_FUNCS
HARNESS_CONSTS = ("MAX_CTX", "RS_MAX", "TSS_MAX", "TEXREFUSE_LOGGED", "VCR_CS_L", "VCR_CS_S",
                  "VCR_CS_F", "VCR_CS_IL", "VCR_CS_IL2", "VCR_CS_IS", "VCR_CS_IF", "VCR_CS_IMM",
                  "VCR_CS_FAMILIES", "VCR_CS_NONE", "VCR_CS_A", "VCR_CS_A_STATE", "VCR_CS_A_RANGE",
                  "VCR_CS_B", "VCR_CS_B_STATE", "NEED", "NEED_PAD4")


def _rs_case(walk):
    return walk[walk.index("        case D3DNTDP2OP_RENDERSTATE:"):
                walk.index("        case D3DNTDP2OP_TEXTURESTAGESTATE:")]


def _program():
    consts = [_define(D3D, n) for n in HARNESS_CONSTS]
    consts.append(_define(IOH, "VCR_DDE_FG_CTX_GONE"))
    consts += [_define(IOH, "VCR_FS_STRIP"), _define(IOH, "VCR_FS_AUTOSTRIP")]
    consts += [_define(D3H, n) for n in ("VCR3D_NO_MODE", "VCR3D_ST_FAIL", "VCR3D_ST_OK",
                                         "VCR3D_ST_BIG", "VCR3D_ST_RESTART")]
    types = [_struct(D3H, n) for n in ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")]
    types += [_struct(D3D, n) for n in ("vcr_d3dctx", "dp2walk", "cs_prim")]
    order = ("static WORD rw(", "static DWORD rd(", "static ULONG cs_sat(", "static ULONG cs_x3(",
             "static void census_log(", "static void strip_a_log(", "static void strip_b_log(",
             "static void ctx_free(", "static void payload(",
             "static BOOL prepare(", "static void tri(", "static const UCHAR *imm_tri(",
             "static void set_rs(", "static int strip_ok(", "static int cs_idx_ok(",
             "static void cs_begin(", "static ULONG cs_family(", "static void cs_a_begin(",
             "static void cs_a_count(", "static void cs_a_tri(", "static void cs_a_end(",
             "static void cs_b_begin(", "static void cs_b_count(", "static void cs_b_tri(",
             "static void cs_b_end(", "static const UCHAR *st_vtx(", "static ULONG strip_a(",
             "static void strip_a_end(", "static ULONG strip_b(", "static void strip_b_end(")
    assert set(order) == set(HARNESS_FUNCS)
    funcs = [f"/* ---- vcrdd_d3d.c: {sig.strip('(')} */\n" + _fn(D3D, sig) for sig in order]
    return (HARNESS.replace("/*@CONSTS@*/", "".join(consts)).replace("/*@TYPES@*/", "\n".join(types))
            .replace("/*@FUNCS@*/", "\n".join(funcs)).replace("/*@RS@*/", _rs_case(WALK))
            .replace("/*@NEW@*/", _cases(WALK)).replace("/*@OLD@*/", FROZEN_OLD_CASES))


def test_the_census_and_the_old_drawing_path_from_their_true_source(tmp_path):
    """The TRUE walk cases, today's against origin/master's, on the true
    tri()/imm_tri()/prepare(): 3,000 random DP2 streams (every drawing
    family, render-state changes, out-of-range vertices, failed triangles, an
    undrawable call, truncated streams - most of those inside an IMM's
    alignment pad, held to the frozen walk on the stream without that
    command) give the same triangles, in the same order, from the same
    vertices, with the same state sends. Then the census's counts and lines,
    scenario by scenario."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the census's true source was NOT run")
    src = tmp_path / "census.c"
    src.write_text(_program())
    exe = tmp_path / "census"
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-I", str(KMD / "include"),
                        "-I", str(KMD / "common"), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the census harness did not build:\n{r.stderr}"
    assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in out, out


def test_the_frozen_cases_are_pinned():
    import hashlib
    assert hashlib.md5(FROZEN_OLD_CASES.encode("latin-1")).hexdigest() == "14cde5dd31e0e52d44b902103cfd56c3"


def test_the_frozen_cases_are_origin_masters_when_git_has_it():
    """the frozen slice really is 870ff1bd's - skips loudly in a clone that
    does not carry that commit"""
    r = subprocess.run(["git", "-C", str(REPO), "show",
                        "870ff1bd:voodoo-cleanroom/vcr-kmd/display/vcrdd_d3d.c"],
                       capture_output=True)
    if r.returncode != 0:
        pytest.skip("commit 870ff1bd is not in this clone - the frozen cases were NOT compared")
    assert _cases(r.stdout.decode("latin-1")) == FROZEN_OLD_CASES
