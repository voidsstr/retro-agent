"""glidelab tris (2026-12-20): what one triangle costs to SEND, by how it is sent.

The profile of RtCW on the V5 6000 put 25 % of a frame in Glide's per-triangle
path, at a rate close to what the board's bus can take - so the next question
is the bus, and tris measures it: the same tiny triangles sent as
grDrawTriangle calls, as GR_TRIANGLES lists (what the ICD does) and as strips
of N, timed to grFinish.

Pinned here, without a board:
- the helpers compiled from glidelab.c and run: the kinds parse and refuse as
  documented (a strip length must divide the 1536-triangle batch); the words a
  vertex and the bytes a triangle are 3dfx's packets; every triangle of every
  geometry has a NEGATIVE area by _grTriCull's own arithmetic, so --tris-cull's
  GR_CULL_POSITIVE drops none of them (a kind that culled its triangles would
  time an empty FIFO); every vertex is on the 640x480 screen; tri/list draw the
  strip16 triangles, triangle for triangle;
- glidelab.c: the tris options are refused in any other mode and out of range,
  before the DLL loads; --tris-rounds cannot pass the 32 rounds `us` holds;
- glidelab_run.py: the same refusals before anything connects, the argv, and
  the RESULT echo check (a glidelab.exe that ignored --tris-tex is an error).
"""
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TOOLS = REPO / "voodoo-cleanroom" / "vcr-kmd" / "tools"
sys.path.insert(0, str(TOOLS))

import glidelab_run  # noqa: E402

GLIDELAB = (TOOLS / "glidelab.c").read_text()


def _blank(text):
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _func(text, header):
    s = text.index(header)
    b = _blank(text)
    o = b.index("{", s)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[s:i + 1]
    raise AssertionError(header)


def _define(name):
    m = re.search(r"#define %s[ \t]+([^\n/]+)" % name, GLIDELAB)
    assert m, name
    return "#define %s %s" % (name, m.group(1).strip())


def _run_helpers(main_body):
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        pytest.skip("no host C compiler - the tris helpers were NOT run")
    src = "\n".join((
        "#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>",
        "typedef unsigned int FxU32;",
        "static struct { int w, h; } O = { 640, 480 };",
        "static int g_tris_tex = 2, g_tris_z = 1;",
        _define("TRIS_BATCH"), _define("TRIS_LIST_CHUNK"), _define("TRIS_MAX_KINDS"),
        _define("TRIS_MAX_LEN"), _define("TRIS_MAX_VERTS"),
        re.search(r"typedef struct \{ float x, y, ooz, oow; FxU32 argb;[^\n]*", GLIDELAB).group(0),
        re.search(r"typedef struct \{ char name\[16\]; int kind, len; \} tris_kind_t;", GLIDELAB).group(0),
        "static trvtx g_trv[TRIS_MAX_VERTS];",
        "static void *g_trs[TRIS_MAX_VERTS];",
        "static void *g_trl[TRIS_BATCH * 3];",
        _func(GLIDELAB, "static int tris_parse_kinds("),
        _func(GLIDELAB, "static int tris_words(void)"),
        _func(GLIDELAB, "static double tris_bytes("),
        _func(GLIDELAB, "static void tris_geometry(int len, int *nv)"),
        _func(GLIDELAB, "static void tris_triples(void)"),
        # _grTriCull's area, a b c in the order given (gxdraw.c)
        "static float area(const trvtx *a, const trvtx *b, const trvtx *c) {",
        "  const float dxAB = a->x - b->x, dxBC = b->x - c->x,",
        "              dyAB = a->y - b->y, dyBC = b->y - c->y;",
        "  return dxAB * dyBC - dxBC * dyAB; }",
        "int main(void) {", main_body, "  return 0; }"))
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "t.c").write_text(src)
        r = subprocess.run([cc, "-Wall", "-Werror", "-Wno-unused-function", "-O1", "-o", str(Path(d) / "t"),
                            str(Path(d) / "t.c")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(Path(d) / "t")], capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stderr
        return out.stdout


def test_the_kinds_parse_and_refuse_as_documented():
    out = _run_helpers(r'''
  static tris_kind_t k[TRIS_MAX_KINDS];
  const char *in[] = { "tri,list,strip2,strip4,strip8,strip16,strip64", "strip1", "strip3",
                       "strip5", "strip65", "strip0", "strip", "stripx", "bogus", "",
                       ",", "tri,", ",tri", "tri,,list", "strip016",
                       "tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri",
                       "tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri", 0 };
  int i, j;
  for (i = 0; in[i]; i++) {
    const char *bad = 0;
    int n = tris_parse_kinds(in[i], k, TRIS_MAX_KINDS, &bad);
    printf("%s|%d", in[i], n);
    for (j = 0; j < n; j++) printf("|%s:%d:%d", k[j].name, k[j].kind, k[j].len);
    printf("\n");
  }''')
    got = {ln.split("|")[0]: ln.split("|")[1:] for ln in out.splitlines()}
    assert got["tri,list,strip2,strip4,strip8,strip16,strip64"] == [
        "7", "tri:0:1", "list:1:1", "strip2:2:2", "strip4:2:4", "strip8:2:8", "strip16:2:16",
        "strip64:2:64"]
    assert got["strip1"] == ["1", "strip1:2:1"] and got["strip3"] == ["1", "strip3:2:3"]
    # a length that does not divide the batch, or out of 1..64, or no number: refused
    for bad in ("strip5", "strip65", "strip0", "strip", "stripx", "bogus", "", ",", "tri,",
                ",tri", "tri,,list", "strip016"):
        assert got[bad] == ["-1"], bad
    assert got["tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri"][0] == "12"
    assert got["tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri,tri"] == ["-1"]   # 13 > max


def test_words_and_bytes_are_3dfxs_packets():
    out = _run_helpers(r'''
  int t, z;
  tris_kind_t tri = { "tri", 0, 1 }, list = { "list", 1, 1 };
  tris_kind_t s1 = { "s", 2, 1 }, s2 = { "s", 2, 2 }, s4 = { "s", 2, 4 }, s13 = { "s", 2, 13 },
              s16 = { "s", 2, 16 }, s64 = { "s", 2, 64 };
  for (t = 0; t <= 2; t++) for (z = 0; z <= 1; z++) {
    g_tris_tex = t; g_tris_z = z; printf("w%d%d=%d\n", t, z, tris_words()); }
  printf("b=%.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f\n", tris_bytes(&tri, 9), tris_bytes(&list, 9),
         tris_bytes(&s1, 9), tris_bytes(&s2, 9), tris_bytes(&s4, 9), tris_bytes(&s13, 9),
         tris_bytes(&s16, 9), tris_bytes(&s64, 9));''')
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    # XY + packed colour + Z + (Q when textured) + 2 a texture: RtCW's 9 at tex 2
    assert {k: int(v) for k, v in got.items() if k.startswith("w")} == {
        "w00": 3, "w01": 4, "w10": 6, "w11": 7, "w20": 8, "w21": 9}
    b = [float(x) for x in got["b"].split()]
    # an independent triangle: one header word + 3 vertices of 9 = 112 bytes
    assert b[0] == b[1] == 112.0
    # a strip of L: L+2 vertices, one header a 15-vertex packet
    assert b[2] == 112.0                                   # 3 vertices + 1 header
    assert b[3] == (4 * 9 + 1) * 4 / 2 == 74.0
    assert b[4] == (6 * 9 + 1) * 4 / 4 == 55.0
    assert b[5] == pytest.approx((15 * 9 + 1) * 4 / 13, abs=1e-3)   # exactly one packet
    assert b[6] == (18 * 9 + 2) * 4 / 16 == 41.0           # 18 vertices: two packets
    assert b[7] == pytest.approx((66 * 9 + 5) * 4 / 64, abs=1e-3)    # 66: five packets


def test_every_triangle_is_on_screen_and_negative_so_cull_positive_drops_none():
    out = _run_helpers(r'''
  const int lens[] = { 1, 2, 3, 4, 6, 8, 12, 16, 32, 48, 64, 0 };
  int li;
  for (li = 0; lens[li]; li++) {
    const int len = lens[li], strips = TRIS_BATCH / len;
    int nv, s, i, bad_area = 0, off = 0, tris = 0;
    tris_geometry(len, &nv);
    for (i = 0; i < nv; i++) {
      const trvtx *t = &g_trv[i];
      if (t->x < 0 || t->x >= O.w || t->y < 0 || t->y >= O.h) off++;
      if (g_trs[i] != t) off++;                       /* strips: the vertices in order */
    }
    for (s = 0; s < strips; s++) {
      trvtx **v = (trvtx **)&g_trs[s * (len + 2)];
      for (i = 0; i < len; i++, tris++) {
        float a = (i & 1) ? area(v[i + 1], v[i], v[i + 2]) : area(v[i], v[i + 1], v[i + 2]);
        if (!(a < 0)) bad_area++;
      }
    }
    printf("L%d=%d %d %d %d\n", len, nv, tris, bad_area, off);
  }
  {
    int i, bad_area = 0, outside = 0, same = 0;
    tris_triples();
    for (i = 0; i < TRIS_BATCH * 3; i += 3) {
      trvtx *a = g_trl[i], *b = g_trl[i + 1], *c = g_trl[i + 2];
      if (a < g_trv || a >= g_trv + TRIS_MAX_VERTS || b < g_trv || b >= g_trv + TRIS_MAX_VERTS ||
          c < g_trv || c >= g_trv + TRIS_MAX_VERTS) outside++;
      else if (!(area(a, b, c) < 0)) bad_area++;
    }
    /* triangle t of strip s is strip16's: the same three vertices */
    for (i = 0; i < TRIS_BATCH; i++) {
      const int s = i / 16, k = i % 16;
      void **v = &g_trs[s * 18];
      void *x = g_trl[3 * i], *y = g_trl[3 * i + 1], *z = g_trl[3 * i + 2];
      if (z == v[k + 2] && ((k & 1) ? (x == v[k + 1] && y == v[k]) : (x == v[k] && y == v[k + 1])))
        same++;
    }
    printf("triples=%d %d %d\n", bad_area, outside, same);
  }''')
    got = dict(ln.split("=", 1) for ln in out.splitlines())
    for len_ in (1, 2, 3, 4, 6, 8, 12, 16, 32, 48, 64):
        nv, tris, bad_area, off = map(int, got[f"L{len_}"].split())
        assert nv == 1536 // len_ * (len_ + 2), len_
        assert tris == 1536, len_
        assert bad_area == 0, len_          # every one negative: POSITIVE culls none
        assert off == 0, len_               # on the 640x480 screen
    assert got["triples"].split() == ["0", "0", "1536"]


def test_glidelab_refuses_tris_options_before_anything_loads():
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    load = main.index("LoadLibraryA(O.dll)")
    # (overlap takes four of them since 2026-12-22 - its own refusals are
    # test_glidelab_overlap.py's; every other mode still refuses them all)
    for cond in ('if (g_tris && strcmp(O.mode, "tris") && strcmp(O.mode, "overlap")) {',
                 "if (g_tris_bad) {"):
        at = main.index(cond)
        blk = _func(main, cond)
        assert at < load and "RESULT" in blk and "return 2;" in blk, cond
    # every option marks the run, so another mode refuses it
    for flag in ("--tris-tex", "--tris-z", "--tris-cull", "--tris-rounds", "--tris-kinds"):
        seg = main[main.index('"%s"' % flag):]
        assert "g_tris = 1;" in seg[:400], flag
    # the rounds fit `us`, the batches a sane bound; never clamped, refused
    assert 'tris_count(v, 32, &g_tris_rounds)' in main and 'tris_count(v, 10000, &g_tris_batches)' in main
    assert re.search(r"static double us\[TRIS_MAX_KINDS\]\[32\];", GLIDELAB)
    assert '} else if (!strcmp(O.mode, "tris")) {\n            rc = do_tris();' in main
    # tris's options live outside O, whose layout other tests pin
    assert not re.search(r"\bO\.tris", _blank(GLIDELAB))
    # the timed loop ends at grFinish: the card's time is in the number
    body = _func(GLIDELAB, "static int do_tris(void)")
    assert "full = r + 1;" in body and "r = full;" in body   # a cut-short round is not counted
    timed = body[body.index("t0 = now_s();"):body.index("t = now_s() - t0;")]
    assert "p_grFinish();" in timed and "tris_batch(&k[i]);" in timed


def _ns(**kw):
    base = dict(mode="tris", then=None, tris_tex=None, tris_z=None, tris_cull=False,
                tris_rounds=None, tris_batches=None, tris_kinds=None, no2ppc=False)
    base.update(kw)
    return types.SimpleNamespace(**base)


def test_glidelab_run_refuses_tris_options_like_glidelab_does():
    assert glidelab_run.tris_option_refusal(_ns()) is None
    assert glidelab_run.tris_option_refusal(_ns(tris_tex=1, tris_kinds="tri,list,strip8")) is None
    assert "tris options" in glidelab_run.tris_option_refusal(_ns(mode="fill", tris_tex=1))
    assert "tris options" in glidelab_run.tris_option_refusal(_ns(tris_cull=True, then="fill"))
    assert "1 to 32" in glidelab_run.tris_option_refusal(_ns(tris_rounds=33))
    assert "1 to 32" in glidelab_run.tris_option_refusal(_ns(tris_rounds=0))
    assert "1 to 10000" in glidelab_run.tris_option_refusal(_ns(tris_batches=10001))
    for bad in ("strip5", "strip65", "strip0", "strip016", "bogus", "", "tri,", ",".join(["tri"] * 13)):
        assert "REFUSED" in glidelab_run.tris_option_refusal(_ns(tris_kinds=bad)), bad
    for good in ("tri", "strip1", "strip64", "tri,list,strip2,strip4,strip8,strip16,strip64"):
        assert glidelab_run.tris_option_refusal(_ns(tris_kinds=good)) is None, good


def test_glidelab_run_passes_tris_options_and_checks_the_result_shows_them():
    a = _ns(tris_tex=1, tris_z=0, tris_cull=True, tris_rounds=3, tris_batches=50,
            tris_kinds="list,strip16")
    assert glidelab_run.tris_args(a) == ["--tris-tex", "1", "--tris-z", "0", "--tris-cull",
                                        "--tris-rounds", "3", "--tris-batches", "50",
                                        "--tris-kinds", "list,strip16"]
    assert glidelab_run.tris_args(_ns()) == []
    ok = {"mode": "tris", "tex": 1, "z": 0, "cull": 1, "no2ppc": 0}
    assert glidelab_run.option_echo_error(ok, a, "tris") is None
    # glidelab's defaults when nothing was given: tex 2, Z 1, no cull
    assert glidelab_run.option_echo_error({"tex": 2, "z": 1, "cull": 0, "no2ppc": 0}, _ns(),
                                          "tris") is None
    # an older glidelab.exe ignores --tris-tex without a word: an error, not a row
    assert "tex" in glidelab_run.option_echo_error({"tex": 2, "z": 0, "cull": 1, "no2ppc": 0},
                                                   a, "tris")
    src = (TOOLS / "glidelab_run.py").read_text()
    assert '"abandon", "residue", "tris", "overlap"))' in src
    assert "or residue_refusal(a) or tris_option_refusal(a) or overlap_option_refusal(a)" in src
    assert 'if mode == "tris":\n        args += tris_args(a)' in src
