"""The README's generated figures: current, safe to publish, and true to STYLE.md.

docs/readme/src/ builds every SVG the README shows from short Python modules
(diagrams/*.py) through one kit (svgkit.py). These tests keep three promises:

* what is committed is what the source builds - `build.py --check` - so a
  figure cannot drift from the data or the code that drew it;
* every SVG is a plain picture: role="img" with a <title> and <desc>, and
  nothing that runs, embeds or fetches (no <script>, <foreignObject>, <image>,
  external href, @import or url(http...)); GitHub renders README images from
  a public repository, so this is a publishing rule, not a style;
* the kit refuses what would look wrong instead of drawing it: a label that
  does not fit, two boxes on top of each other, a series addressed by position
  rather than by stack, a mark drawn outside its axis, a number rounded until
  two ticks read alike, brand red used as a data or line colour - and its
  colours are the ones STYLE.md specifies;
* every chart has its table twin in the README: build.py registers
  "<figure>-table-<n>" for each chart and fails when README.md has no markers
  for it, and scratch figures ("_demo") never reach docs/readme/ or the README.

Fast and offline: no Chrome (render.py is a look-before-you-commit tool).
"""

import importlib.util
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO = Path(__file__).resolve().parents[2]
README = REPO / "README.md"
FIG_DIR = REPO / "docs" / "readme"
SRC = FIG_DIR / "src"
STYLE = SRC / "STYLE.md"
BUILD = SRC / "build.py"
SVG_NS = "{http://www.w3.org/2000/svg}"

if str(SRC) not in sys.path:     # appended: build.py / render.py must never shadow another module
    sys.path.append(str(SRC))

import svgkit  # noqa: E402


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _svg_problems(text, name):
    """Every way an SVG breaks the publishing rules, as readable strings."""
    problems = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        return ["does not parse: %s" % e]
    if root.tag != SVG_NS + "svg":
        problems.append("root is <%s>, not an SVG <svg>" % _local(root.tag))
    if root.get("role") != "img":
        problems.append('root has no role="img"')
    kids = [_local(c.tag) for c in root]
    for need in ("title", "desc"):
        el = root.find(SVG_NS + need)
        if el is None or not (el.text or "").strip():
            problems.append("no non-empty <%s> under the root" % need)
    if kids[:2] != ["title", "desc"]:
        problems.append("<title> and <desc> are not the root's first children: %s" % kids[:3])
    ids = set()
    for el in root.iter():
        tag = _local(el.tag)
        if tag in ("script", "foreignObject", "image", "iframe", "object", "embed", "a"):
            problems.append("contains <%s>" % tag)
        for k, v in el.attrib.items():
            attr = _local(k)
            if attr.lower().startswith("on"):
                problems.append("event handler %s on <%s>" % (attr, tag))
            if attr == "href" and not v.startswith("#"):
                problems.append("external href %r on <%s>" % (v, tag))
            if re.search(r"\d\.\d{3,}", v):
                problems.append("a number with more than two decimals in %s=%r" % (attr, v[:60]))
            if attr == "id":
                ids.add(v)
                if not v.startswith(name + "-"):
                    problems.append("id %r is not prefixed with the figure name %r" % (v, name))
    for attr in ("aria-labelledby", "aria-describedby"):
        refs = (root.get(attr) or "").split()
        if not refs:
            problems.append("root has no %s" % attr)
        for ref in refs:
            if ref not in ids:
                problems.append("%s names a missing id %r" % (attr, ref))
    low = text.lower()
    for needle in ("@import", "url(http", "javascript:", "<!entity", "<!doctype"):
        if needle in low:
            problems.append("contains %r" % needle)
    for i, line in enumerate(text.split("\n"), 1):
        if line != line.rstrip():
            problems.append("trailing whitespace on line %d" % i)
            break
    if not text.endswith("\n") or text.endswith("\n\n"):
        problems.append("does not end with exactly one newline")
    return problems


def _style_table(header_cells):
    """Rows of the STYLE.md table whose header row starts with `header_cells`."""
    lines = STYLE.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if [c.lower() for c in cells[:len(header_cells)]] == header_cells:
            rows = []
            for row in lines[i + 2:]:
                row = row.strip()
                if not row.startswith("|"):
                    break
                rows.append([c.strip() for c in row.strip("|").split("|")])
            return rows
    pytest.fail("STYLE.md has no table headed %s" % header_cells)


def _hex(cell):
    m = re.search(r"#[0-9a-fA-F]{6}", cell)
    assert m, "no colour in STYLE.md cell %r" % cell
    return m.group(0).lower()


def _load_module(path, name, monkeypatch=None):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    if monkeypatch is not None:           # registered (and removed again) like a real import
        monkeypatch.setitem(sys.modules, name, mod)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def build_mod(monkeypatch):
    """build.py imported in-process. It registers itself as `build` for the
    diagram modules; the setitem makes sure that alias is undone afterwards."""
    monkeypatch.setitem(sys.modules, "build", None)
    return _load_module(BUILD, "readme_build_under_test", monkeypatch)


def _figures():
    return sorted(FIG_DIR.glob("*.svg"))


def _regular_modules():
    d = SRC / "diagrams"
    return sorted(p for p in d.glob("*.py") if not p.name.startswith("_")) if d.is_dir() else []


# --------------------------------------------------------------------------
# The kit matches STYLE.md
# --------------------------------------------------------------------------

def test_stack_colour_order_matches_style():
    rows = _style_table(["slot", "stack", "hex"])
    assert [int(r[0]) for r in rows] == list(range(1, len(rows) + 1))
    assert [_hex(r[2]) for r in rows] == [c for _, c, _ in svgkit.STACKS], \
        "svgkit.STACKS must list STYLE.md's stack colours in slot order"
    for (key, _, _), row in zip(svgkit.STACKS, rows):
        assert key.replace("-", " ") in row[1].lower(), (key, row[1])
    assert svgkit.STACK_ORDER == tuple(k for k, _, _ in svgkit.STACKS)


def test_identity_colours_match_style():
    rows = _style_table(["role", "hex", "used for"])
    assert [_hex(r[1]) for r in rows] == list(svgkit.IDENTITY.values())


_TYPE_ROWS = {"title": "title", "subtitle": "subtitle", "node title": "node_title",
              "node detail": "node_detail", "edge label": "edge_label",
              "group label": "group_label", "footnote / source": "footnote", "body text": "body",
              "legend": "legend", "badge": "badge", "stat value": "stat_value",
              "stat unit": "stat_unit", "stat label": "stat_label",
              "category label": "category", "tick label": "tick", "axis title": "axis_title",
              "value label": "value", "reference label": "reference", "chart note": "note"}


def test_type_table_matches_style():
    rows = _style_table(["use", "family", "size / weight", "ink"])
    seen = {}
    for use, _, size_weight, _ in rows:
        size, weight = (float(x) for x in size_weight.split("/"))
        seen[_TYPE_ROWS[use]] = (size, int(weight))
    assert seen == {k: (float(v[0]), v[1]) for k, v in svgkit.TYPE.items()}, \
        "svgkit.TYPE and STYLE.md's type table must list the same sizes and weights"
    assert {w for _, w in svgkit.TYPE.values()} <= {400, 600, 700}


def test_text_never_wears_a_series_colour():
    f = svgkit.Figure("t-ink", title="Ink", subtitle="Text inks only.", source="Source: a test.")
    with pytest.raises(svgkit.LayoutError):
        f.text(32, 140, "coloured label", ink=svgkit.STACK_COLOR["all-ours"])


# --------------------------------------------------------------------------
# The kit refuses what would look wrong
# --------------------------------------------------------------------------

def test_estimator_raises_on_an_overlong_label_and_passes_a_short_one():
    svgkit.require_fit("t-fit", "node title", "Glide", 200, 16, weight=600)
    with pytest.raises(svgkit.LayoutError) as e:
        svgkit.require_fit("t-fit", "node title", "A label far too long for its box", 120, 16,
                           weight=600)
    assert "t-fit" in str(e.value) and "A label far too long" in str(e.value)


def test_estimator_counts_wide_glyphs_heavier():
    assert svgkit.text_width("WWWW", 14) > svgkit.text_width("iiii", 14) * 2
    assert svgkit.text_width("ABC", 14, family="mono") == pytest.approx(3 * 14 * 0.62)


def test_a_node_whose_title_does_not_fit_fails_the_figure():
    f = svgkit.Figure("t-node", title="Nodes", subtitle="Fit.", source="Source: a test.")
    with pytest.raises(svgkit.LayoutError) as e:
        f.node(32, 112, 120, 56, "OpenGL installable client driver", role="icd")
    assert "t-node" in str(e.value)


def test_wrap_returns_lines_that_fit():
    text = "The kernel driver drives all four VSA-100 chips in SLI and reads the monitor's EDID."
    lines = svgkit.wrap(text, 220, 13.5)
    assert len(lines) > 1
    assert all(svgkit.fits(line, 220, 13.5) for line in lines)
    assert " ".join(lines).replace("\0", "") == text


def test_overlapping_nodes_are_refused():
    f = svgkit.Figure("t-overlap", title="Overlap", subtitle="Two boxes, one place.",
                      source="Source: a test.")
    f.node(32, 112, 240, 64, "Glide", role="glide")
    f.node(200, 140, 240, 64, "Kernel driver", role="kernel")
    with pytest.raises(svgkit.LayoutError) as e:
        f.svg()
    assert "Glide" in str(e.value) and "Kernel driver" in str(e.value)


def test_an_edge_through_a_node_is_refused():
    f = svgkit.Figure("t-cross", title="Crossing", subtitle="An edge through a box.",
                      source="Source: a test.")
    a = f.node(32, 112, 200, 64, "Game", role="neutral")
    f.node(392, 112, 200, 64, "In the way", role="neutral")
    c = f.node(752, 112, 200, 64, "Glide", role="glide")
    f.edge([a.right, c.left])
    with pytest.raises(svgkit.LayoutError):
        f.svg()


def test_series_are_addressed_by_stack_never_by_position():
    f = svgkit.Figure("t-series", title="Series", subtitle="Keys.", source="Source: a test.")
    with pytest.raises(TypeError):
        f.hbar(["Quake II"], [[146.8]], unit="fps")
    with pytest.raises(ValueError):
        f.hbar(["Quake II"], {"ours": [146.8]}, unit="fps")


def test_stack_colour_does_not_depend_on_which_stacks_are_present():
    def colours(series):
        f = svgkit.Figure("t-slot", title="Slots", subtitle="Fixed.", source="Source: a test.")
        f.hbar(["Quake II"], series, unit="fps")
        return f.svg()
    only_hybrid = colours({"hybrid": [140.0]})
    assert svgkit.STACK_COLOR["hybrid"] in only_hybrid
    assert svgkit.STACK_COLOR["all-ours"] not in only_hybrid, \
        "a lone hybrid series took slot 1's colour - colour must follow the stack"


def _fig(name="t-kit"):
    return svgkit.Figure(name, title="Kit", subtitle="A test figure.", source="Source: a test.")


def _numbers_in(svg, tag="text"):
    return re.findall(r"<%s\b[^>]*>([^<]*)</%s>" % (tag, tag), svg)


# ---- numbers: every printed number is exact, and no two ticks read alike --

def test_tick_labels_carry_the_decimals_their_step_needs():
    assert svgkit.tick_labels([0, 0.025, 0.05, 0.075], 0.025, 0.075) == \
        ["0", "0.025", "0.050", "0.075"]
    assert svgkit.tick_label(0.25, 0.25, 1) == "0.25"
    assert svgkit.tick_label(15000, 5000, 20000) == "15K"
    assert svgkit.tick_label(2500, 2500, 10000) == "2.5K"
    assert svgkit.tick_label(2500000, 500000, 3000000) == "2.5M"
    assert svgkit.tick_label(-5, 5, 10) == "\u22125", "a negative tick takes a true minus"
    assert svgkit.tick_label(1200, 200, 1400) == "1,200"


def test_value_labels_are_exact_or_refused():
    fmt = svgkit.value_formatter(None, [0.125, 1])
    assert (fmt(0.125), fmt(1)) == ("0.125", "1.000")
    fmt = svgkit.value_formatter(None, [146.8, 99])
    assert (fmt(146.8), fmt(99)) == ("146.8", "99.0")
    assert svgkit.value_formatter(None, [2500000])(2500000) == "2,500,000"
    with pytest.raises(svgkit.LayoutError):
        svgkit.value_formatter(None, [1 / 3])           # would print a rounded value as exact
    assert svgkit.value_formatter("{:.1f}", [1 / 3])(1 / 3) == "0.3"


def test_a_small_range_axis_is_drawn_with_distinct_ticks():
    f = _fig()
    f.hbar(["a", "b"], {"all-ours": [0.012, 0.031]}, value_format="{:.3f}")
    ticks = [t for t in _numbers_in(f.svg()) if re.fullmatch(r"[\d.,]+", t)]
    axis = [t for t in ticks if t not in ("0.012", "0.031")]
    assert len(axis) == len(set(axis)) >= 3, axis


# ---- charts never draw outside their axis --------------------------------

def test_lines_axis_holds_every_value():
    f = _fig()
    f.lines(["a", "b", "c"], {"all-ours": [-12, 5, 30]}, unit="fps")
    svg = f.svg()
    assert "\u221210" in svg or "\u221220" in svg, "a negative value got no axis below zero"
    with pytest.raises(svgkit.LayoutError):
        _fig().lines(["a", "b"], {"all-ours": [50, 120]}, domain=(0, 100))
    f = _fig()
    f.lines(["a", "b"], {"all-ours": [50, 60]}, zero=False)
    assert ">0<" not in f.svg(), "zero=False still pinned the axis to 0"
    f = _fig()
    f.lines(["a", "b"], {"all-ours": [50, 60]}, domain=(0, 120))
    labels = _numbers_in(f.svg())
    assert "120" in labels and "150" not in labels, "a fixed domain was rounded outward"


def test_domain_must_hold_the_values_and_their_labels():
    with pytest.raises(svgkit.LayoutError):
        _fig().hbar(["a"], {"all-ours": [120]}, domain_max=100)
    with pytest.raises(svgkit.LayoutError) as e:       # 99 fits the axis, its label does not
        _fig().hbar(["a"], {"all-ours": [99]}, unit="fps", domain_max=100)
    assert "label" in str(e.value)
    _fig().hbar(["a"], {"all-ours": [60]}, unit="fps", domain_max=100)


def test_negative_bars_grow_left_of_a_zero_line():
    f = _fig()
    chart = f.hbar(["up", "down"], {"all-ours": [3.1, -2.5]}, unit="%", legend="always")
    svg = f.svg()
    assert "\u22122.5%" in svg and "3.1%" in svg
    bars = re.findall(r'<path d="M([\d.]+),[\d.]+H([\d.]+)A[^"]*" fill="%s"'
                      % svgkit.STACK_COLOR["all-ours"], svg)
    assert len(bars) == 2
    (z1, e1), (z2, e2) = [(float(a), float(b)) for a, b in bars]
    assert z1 == z2, "both bars must start at the same zero line"
    assert e1 > z1 and e2 < z2, "the negative bar did not grow left"
    assert "\u22122.5" in chart.markdown()


def test_lines_mark_every_point_only_up_to_twenty():
    def circles(n):
        f = _fig()
        f.lines([str(i) for i in range(n)], {"all-ours": list(range(10, 10 + n))})
        return f.svg().count("<circle")
    assert circles(10) == 2 * 10, "ten points, each a marker with its ring"
    assert circles(25) == 2, "past twenty points only the last point is marked"


def test_lines_end_labels_replace_the_legend():
    f = _fig()
    f.lines(["a", "b"], {"all-ours": [1, 2], "hybrid": [1, 3]})
    svg = f.svg()
    assert svg.count(">All ours<") == 1, "the line is named by its end label only"
    f = _fig()
    f.lines(["a", "b"], {"all-ours": [1, 2], "hybrid": [1, 3]}, end_labels=False)
    assert ">All ours<" in f.svg(), "without end labels the legend must name the lines"


def test_non_finite_values_are_refused():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            _fig().hbar(["a"], {"all-ours": [bad]})


def test_dotplot_lanes_follow_stack_order():
    p = svgkit.DOT_LANE
    assert svgkit._dodge([100, 100, 100], 15, p) == [-p, 0, p]
    # the same three stacks, met in the opposite x order: still slot 1 on top
    assert svgkit._dodge([104, 102, 100], 15, p) == [-p, 0, p]
    assert svgkit._dodge([100, 300], 15, p) == [0, 0]


def test_a_dotplot_may_zoom_its_axis():
    f = _fig()
    f.dotplot(["a", "b"], {"all-ours": [90, 95], "amigamerlin": [92, 97]}, zero=False)
    assert ">0<" not in f.svg()


# ---- overflows the old kit let through ------------------------------------

def test_overflows_are_refused():
    with pytest.raises(svgkit.LayoutError):
        svgkit.Figure("t-w", width=1001)
    with pytest.raises(svgkit.LayoutError):
        svgkit.Figure("t-h", height=402)
    with pytest.raises(svgkit.LayoutError):
        _fig().hbar(["a"], {"all-ours": [1]},
                    axis_title="an axis title far too long to fit under any chart at all " * 3)
    with pytest.raises(svgkit.LayoutError):
        _fig().group(32, 112, 200, -40, "upside down")
    with pytest.raises(svgkit.LayoutError):
        _fig().hbar(["a"], {"all-ours": [100]}, reference=(50, "a reference label so long "
                                                           "that it cannot sit anywhere " * 4))
    f = _fig()
    f.text(900, 140, "runs off the card", collide=False)
    with pytest.raises(svgkit.LayoutError):
        f.svg()
    f = _fig()
    f.divider(32, 140, 990)
    with pytest.raises(svgkit.LayoutError):
        f.svg()
    f = _fig()
    a = f.node(32, 112, 200, 64, "A", role="neutral")
    f.edge([a.top, (a.cx, 60)], arrow=None)
    with pytest.raises(svgkit.LayoutError) as e:
        f.svg()
    assert "content area" in str(e.value)


def test_auto_height_always_holds_the_header():
    svg = svgkit.Figure("t-empty", title="Empty", subtitle="Nothing below.").svg()
    h = int(re.search(r'height="(\d+)"', svg).group(1))
    assert h >= svgkit.CONTENT_TOP + svgkit.BOTTOM_PAD


def test_a_short_edge_puts_its_label_beside_the_line():
    f = _fig()
    a = f.node(32, 112, 200, 64, "A", role="neutral")
    b = f.node(32, 216, 200, 64, "B", role="neutral")           # a 40-unit gap
    e = f.connect(a, b, label="LAUNCH")
    assert e.label_box.x > a.cx, "the pill would hide the arrowhead on a 40-unit edge"
    f.svg()
    f = _fig()
    a = f.node(32, 112, 200, 64, "A", role="neutral")
    b = f.node(32, 312, 200, 64, "B", role="neutral")           # room on the line itself
    e = f.connect(a, b, label="LAUNCH")
    assert e.label_box.x < a.cx < e.label_box.x2


# ---- colour and text safety ------------------------------------------------

def test_brand_red_and_its_neighbours_are_refused_as_line_colours():
    for colour in ("#e3262e", "#e2272f", "#d92a30"):
        assert svgkit.near_brand_red(colour)
        f = _fig()
        a = f.node(32, 112, 200, 64, "A", role="neutral")
        b = f.node(32, 312, 200, 64, "B", role="neutral")
        with pytest.raises(svgkit.LayoutError):
            f.connect(a, b, color=colour)
        with pytest.raises(svgkit.LayoutError):
            _fig().divider(32, 140, 968, colour=colour)
        with pytest.raises(svgkit.LayoutError):
            _fig().text(32, 140, "red text", ink=colour)


def test_no_data_colour_reads_as_brand_red():
    for colour in list(svgkit.IDENTITY.values()) + list(svgkit.STACK_COLOR.values()):
        assert not svgkit.near_brand_red(colour), colour


def test_text_xml_cannot_carry_is_refused():
    with pytest.raises(svgkit.LayoutError):
        _fig().text(32, 140, "bell\x07")
    with pytest.raises(svgkit.LayoutError):
        svgkit.Figure("t-nul", title="nul\x00")
    with pytest.raises(svgkit.LayoutError):
        _fig().hbar(["tab\x0bstop"], {"all-ours": [1]})


def test_width_estimates_cover_real_glyphs():
    for s in ("Agent and fleet", "WWW", "\u00c9cole \u00e9t\u00e9", "\u00c5NGSTR\u00d6M",
              "x \u2192 y \u2212 1"):
        assert svgkit.text_width(s, 14) >= svgkit.advance(s, 14), s
    assert svgkit.text_width("\u00c9", 14) > svgkit.text_width("e", 14)


@pytest.mark.parametrize("bad", ['<text x="0" y="9">3dfx</text>',
                                 '<rect width="5" height="5"><set attributeName="x" to="9"/></rect>',
                                 '<rect width="5" height="5"><animate attributeName="x"/></rect>',
                                 '<rect width="5" height="5" onload="alert(1)"/>',
                                 '<foreignObject width="5" height="5"/>',
                                 '<rect width="5" height="5" fill="url(#t-bad-bg)"/>',
                                 '<use href="#t-bad-title"/>'])
def test_a_logo_with_lettering_or_active_content_is_refused(tmp_path, bad):
    logo = tmp_path / "logo.svg"
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">%s</svg>' % bad,
                    encoding="utf-8")
    with pytest.raises(svgkit.LayoutError):
        svgkit.Figure("t-bad", title="Logo", subtitle="Refused.", source="Source: a test.",
                      logo=str(logo)).svg()


def test_paint_on_the_logo_root_is_kept(tmp_path):
    logo = tmp_path / "logo.svg"
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" fill="#ffffff">'
                    '<rect width="5" height="5"/></svg>', encoding="utf-8")
    out = svgkit.Figure("t-root", title="Logo", subtitle="Root paint.", source="Source: a test.",
                        logo=str(logo)).svg()
    assert '<g fill="#ffffff"><rect width="5" height="5"/></g>' in out


def test_the_shipped_logo_is_outlines_with_its_provenance():
    text = (SRC / "assets" / "voodoo-badge.svg").read_text(encoding="utf-8")
    assert "PLACEHOLDER" not in text
    assert "trademark" in text and "Liberation Sans" in text and "NOT 3dfx's logo" in text, \
        "the badge file must say what it is: an original drawing, not vendor artwork"
    tags = {_local(el.tag) for el in ET.fromstring(text).iter()}
    assert not tags & {"text", "tspan", "textPath"}, "lettering must be outlines"
    svgkit.load_logo()                                 # passes the allowlist


def test_readme_carries_the_trademark_notice_once_it_shows_a_figure():
    text = README.read_text(encoding="utf-8")
    if "docs/readme/" not in text:
        pytest.skip("README.md shows no generated figure yet")
    assert re.search(r"3dfx[^.]*trademark", text, flags=re.I | re.S), \
        "STYLE.md: the README carries the 3dfx trademark notice wherever the logo appears"


# --------------------------------------------------------------------------
# The demo exercises the whole kit (built in memory - nothing is written)
# --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def demo_mod():
    return _load_module(SRC / "diagrams" / "_demo.py", "readme_demo_under_test")


def test_demo_builds_safe_and_deterministic(demo_mod):
    a = demo_mod.demo().svg()
    b = demo_mod.demo().svg()
    assert a == b, "two builds of the same figure differ"
    assert _svg_problems(a, "_demo") == []
    assert "made-up" in a.lower(), "the demo must say its numbers are made up"
    assert len(a.encode()) < 60 * 1024


def test_demo_charts_have_automatic_table_twins(demo_mod):
    fig = demo_mod.demo()
    twins = fig.tables()
    assert sorted(twins) == ["_demo-table-%d" % (i + 1) for i in range(len(fig.charts))]
    assert not hasattr(demo_mod, "MARKDOWN") or "_demo-table-1" not in demo_mod.MARKDOWN
    md = twins["_demo-table-1"]
    lines = md.strip().split("\n")
    assert lines[0].startswith("| Game | Resolution |")
    assert "All ours" in lines[0] and "AmigaMerlin" in lines[0]
    assert re.fullmatch(r"\|(\s*:?-+:?\s*\|)+", lines[1].replace(" ", ""))
    assert any("173.4" in line for line in lines[2:])


def test_the_safety_check_catches_what_it_should():
    bad = ('<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="x-t">'
           '<title id="x-t">t</title><desc>d</desc><script>1</script>'
           '<use href="https://example.com/a.svg#b"/><rect x="1.234"/></svg>\n')
    found = " ".join(_svg_problems(bad, "x"))
    for needle in ("<script>", "external href", "two decimals"):
        assert needle in found


LOGO = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" viewBox="0 0 240.5 80">
  <title>3dfx</title>
  <style>.ink { fill: #ffffff } .red { fill: url(#grad) }</style>
  <defs><linearGradient id="grad"><stop offset="0" stop-color="#e3262e"/></linearGradient>
  <path id="swoosh" d="M10.123,40.456a30 30 0 011 1.5z"/></defs>
  <g inkscape:label="Layer 1" transform="matrix(1.3333333,0,0,1.3333333,0,0)">
    <rect class="ink" x="4.004" y="8" width="100" height="20"/>
    <use xlink:href="#swoosh" class="red"/>
  </g>
</svg>
"""


def test_a_real_world_logo_is_inlined_safely(tmp_path):
    logo = tmp_path / "logo.svg"
    logo.write_text(LOGO, encoding="utf-8")
    f = svgkit.Figure("t-logo", title="Logo", subtitle="Inlined.", source="Source: a test.",
                      logo=str(logo))
    out = f.svg()
    assert _svg_problems(out, "t-logo") == []
    assert 'id="t-logo-logo-grad"' in out and "url(#t-logo-logo-grad)" in out
    assert 'href="#t-logo-logo-swoosh"' in out
    assert "inkscape" not in out and "<style" not in out and "class=" not in out
    assert "a 30 30 0 0 1 1 1.5" in out, "arc flags written without separators must survive"


@pytest.mark.parametrize("bad", ['<script>alert(1)</script>',
                                 '<use href="https://example.com/x.svg#a"/>',
                                 '<image href="data:image/png;base64,AAAA"/>',
                                 '<rect style="fill:url(http://example.com/p)"/>'])
def test_an_unsafe_logo_is_refused(tmp_path, bad):
    logo = tmp_path / "logo.svg"
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">%s</svg>' % bad,
                    encoding="utf-8")
    with pytest.raises(svgkit.LayoutError):        # at load or at output, never drawn
        svgkit.Figure("t-bad", title="Logo", subtitle="Refused.", source="Source: a test.",
                      logo=str(logo)).svg()


# --------------------------------------------------------------------------
# build.py: --check sees stale figures and README blocks, and writes nothing
# --------------------------------------------------------------------------

def _sandbox(build_mod, tmp_path, monkeypatch, modules=None, readme=""):
    """build.py pointed at a throwaway tree: diagrams/, docs/readme/, _render/, README.md."""
    diagrams = tmp_path / "diagrams"
    diagrams.mkdir()
    for name, body in (modules or {}).items():
        (diagrams / (name + ".py")).write_text(body, encoding="utf-8", newline="")
    out = tmp_path / "readme"
    out.mkdir()
    render = tmp_path / "render"
    path = tmp_path / "README.md"
    path.write_bytes(readme.encode("utf-8"))
    for attr, value in (("DIAGRAMS", diagrams), ("OUT_DIR", out), ("RENDER_DIR", render),
                        ("README", path), ("REPO", tmp_path)):
        monkeypatch.setattr(build_mod, attr, str(value))
    return out, render, path


BENCH = """from svgkit import Figure
def bench():
    f = Figure('bench', title='Bench', subtitle='A chart.', source='Source: a test.')
    f.hbar(['Quake II', 'Quake III'], {'all-ours': [146.8, 99.0], 'amigamerlin': [147.9, 98.4]},
           unit='fps', category_title='Game')
    return f
FIGURES = [bench]
"""


def _markers(name, body="old"):
    return "<!-- readme:gen %s -->\n%s\n<!-- /readme:gen %s -->\n" % (name, body, name)


def test_build_check_reports_missing_then_current(build_mod, tmp_path, monkeypatch, capsys):
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"bench": BENCH},
                                   "intro\n" + _markers("bench-table-1"))
    assert build_mod.run(["--check"]) == 1
    said = capsys.readouterr().out
    assert "missing" in said and "bench.svg" in said and "stale README block" in said
    assert list(out.iterdir()) == [] and "old" in readme.read_text(encoding="utf-8")

    assert build_mod.run([]) == 0
    assert (out / "bench.svg").exists()
    text = readme.read_text(encoding="utf-8")
    assert "| Game | All ours (fps) | AmigaMerlin (fps) |" in text and "146.8" in text
    capsys.readouterr()

    assert build_mod.run(["--check"]) == 0
    (out / "bench.svg").write_text("<svg/>\n", encoding="utf-8")
    assert build_mod.run(["--check"]) == 1
    assert "stale" in capsys.readouterr().out


def test_a_chart_twin_without_readme_markers_fails_the_build(build_mod, tmp_path, monkeypatch,
                                                             capsys):
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"bench": BENCH}, "intro\n")
    assert build_mod.run(["--check"]) == 1
    assert "bench-table-1" in capsys.readouterr().err
    assert build_mod.run([]) == 1                     # writes the figure, still fails
    assert (out / "bench.svg").exists()
    assert "146.8" in (render / "bench-table-1.md").read_text(encoding="utf-8")
    assert build_mod.run(["--only", "bench"]) == 0    # a subset only warns
    assert "no <!-- readme:gen bench-table-1 -->" in capsys.readouterr().out


def test_markdown_replaces_an_automatic_twin(build_mod, tmp_path, monkeypatch):
    body = BENCH + "MARKDOWN = {'bench-table-1': lambda: '| custom |\\n|---|'}\n"
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"bench": body},
                                   _markers("bench-table-1"))
    assert build_mod.run([]) == 0
    assert "| custom |" in readme.read_text(encoding="utf-8")


def test_scratch_figures_build_into_render_never_into_the_readme(build_mod, tmp_path, monkeypatch):
    demo = (SRC / "diagrams" / "_demo.py").read_text(encoding="utf-8")
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"_demo": demo},
                                   "intro\n" + _markers("_demo-table-1"))
    assert build_mod.run(["--only", "_demo"]) == 0
    assert list(out.iterdir()) == []
    assert (render / "_demo.svg").exists() and (render / "_demo-table-1.md").exists()
    assert "old" in readme.read_text(encoding="utf-8"), "a scratch block reached README.md"
    readme.write_text("intro\n", encoding="utf-8")
    assert build_mod.run(["--check"]) == 0, "the full build built a scratch module"


def test_an_orphan_scratch_svg_is_named(build_mod, tmp_path, monkeypatch, capsys):
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {})
    (out / "_demo.svg").write_text("<svg/>\n", encoding="utf-8")
    assert build_mod.run(["--check"]) == 1
    said = capsys.readouterr().out
    assert "orphan" in said and "_demo.svg" in said and "delete it" in said


def test_readme_line_endings_are_kept(build_mod, tmp_path, monkeypatch):
    crlf = ("intro\n" + _markers("bench-table-1") + "end\n").replace("\n", "\r\n")
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"bench": BENCH}, crlf)
    assert build_mod.run([]) == 0
    raw = readme.read_bytes()
    assert b"146.8" in raw
    assert raw.count(b"\n") == raw.count(b"\r\n"), "the build left bare LF in a CRLF README"
    assert build_mod.run(["--check"]) == 0


def test_build_reports_a_layout_error_with_its_message(build_mod, tmp_path, monkeypatch, capsys):
    diagrams = tmp_path / "diagrams"
    diagrams.mkdir()
    (diagrams / "broken.py").write_text(
        "from svgkit import Figure\n"
        "def broken():\n"
        "    f = Figure('broken', title='Broken', subtitle='x', source='Source: a test.')\n"
        "    f.node(32, 112, 96, 48, 'A title much too long for this node')\n"
        "    return f\n"
        "FIGURES = [broken]\n", encoding="utf-8")
    monkeypatch.setattr(build_mod, "DIAGRAMS", str(diagrams))
    monkeypatch.setattr(build_mod, "OUT_DIR", str(tmp_path))
    assert build_mod.run(["--check"]) == 2
    err = capsys.readouterr().err
    assert "BUILD FAILED" in err and "broken" in err and "much too long" in err


def test_any_exception_in_a_figure_fails_the_build_with_its_line(build_mod, tmp_path,
                                                                 monkeypatch, capsys):
    body = ("from svgkit import Figure\n"
            "def oops():\n"
            "    f = Figure('oops', title='Oops', subtitle='x', source='Source: a test.')\n"
            "    f.hbar(['Quake II'], {'all-ours': ['fast']})\n"
            "    return f\n"
            "FIGURES = [oops]\n")
    _sandbox(build_mod, tmp_path, monkeypatch, {"oops": body})
    assert build_mod.run(["--check"]) == 2, "a ValueError escaped instead of failing the build"
    err = capsys.readouterr().err
    assert "BUILD FAILED" in err and "ValueError" in err and "oops.py:4" in err


def test_only_is_not_stopped_by_an_unrelated_broken_module(build_mod, tmp_path, monkeypatch,
                                                           capsys):
    broken = "raise RuntimeError('half-written module')\n"
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch,
                                   {"bench": BENCH, "wip": broken}, _markers("bench-table-1"))
    assert build_mod.run(["--only", "bench-table-1"]) == 0
    assert build_mod.run(["--only", "nothing-by-this-name"]) == 2
    err = capsys.readouterr().err
    assert "nothing is called" in err and "half-written module" in err


def test_only_builds_the_named_figure_not_its_neighbours(build_mod, tmp_path, monkeypatch,
                                                         capsys):
    body = ("from svgkit import Figure\n"
            "def stack_ok():\n"
            "    return Figure('stack-ok', title='Fine', subtitle='x', source='Source: a test.')\n"
            "def unfinished():\n"
            "    raise RuntimeError('someone is still drawing this one')\n"
            "FIGURES = [unfinished, stack_ok]\n")
    out, render, readme = _sandbox(build_mod, tmp_path, monkeypatch, {"pair": body})
    assert build_mod.run(["--only", "stack-ok"]) == 0
    assert (out / "stack-ok.svg").exists()
    assert build_mod.run(["--only", "unfinished"]) == 2
    assert "someone is still drawing" in capsys.readouterr().err
    assert build_mod.run(["--only", "pair"]) == 2      # a module named outright must build


def test_load_data_requires_provenance(build_mod, tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "bench.json").write_text(
        '{"rows": [{"fps": 146.8, "file": "a.md", "line": 3, "quote": "146.8 fps"},'
        ' {"fps": 99.9}]}', encoding="utf-8")
    monkeypatch.setattr(build_mod, "DATA_DIR", str(data))
    with pytest.raises(build_mod.DataError):
        build_mod.rows_of("bench")
    assert build_mod.rows_of("bench", fps=146.8)[0]["quote"] == "146.8 fps"


# --------------------------------------------------------------------------
# What is committed
# --------------------------------------------------------------------------

def test_committed_figures_are_current():
    if not _regular_modules() and not _figures():
        pytest.skip("docs/readme/ has no figures yet - nothing for build.py --check to compare")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(BUILD), "--check"], cwd=REPO, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, "README figures are stale or broken:\n%s%s" % (r.stdout, r.stderr)


def test_committed_svgs_are_safe():
    svgs = _figures()
    if not svgs:
        pytest.skip("docs/readme/ has no SVG figures yet")
    problems = []
    for p in svgs:
        problems += ["%s: %s" % (p.name, msg)
                     for msg in _svg_problems(p.read_text(encoding="utf-8"), p.stem)]
    assert problems == []


def test_readme_image_paths_exist():
    text = README.read_text(encoding="utf-8")
    refs = re.findall(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", text)
    refs += re.findall(r"<img\b[^>]*?\bsrc=[\"']([^\"']+)[\"']", text, flags=re.I)
    refs += re.findall(r"<source\b[^>]*?\bsrcset=[\"']([^\"'\s]+)", text, flags=re.I)
    local = [r for r in refs if not re.match(r"[a-z][a-z0-9+.-]*:", r, flags=re.I)]
    assert refs, "found no images in README.md - the pattern is broken, not the README"

    def path_of(ref):
        ref = unquote(ref.split("#")[0].split("?")[0])
        return REPO / re.sub(r"^(\./)+", "", ref).lstrip("/")
    missing = [r for r in local if not path_of(r).exists()]
    assert missing == [], "README.md shows images that are not in the repository: %s" % missing


def _build_module():
    spec = importlib.util.spec_from_file_location("readme_build_under_test", BUILD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_quote_that_moved_still_verifies_and_is_reported(tmp_path):
    """Docs the README cites (the V5 6000 plan, the host log) grow at the TOP, so a
    citation's line drifts with every edit. Until 2026-12-16 a quote more than 3 lines
    from its cited line failed the whole build - one plan update shifted 28 citations
    and would have turned master's suite red. A moved quote is now accepted, recorded
    in DRIFT and reported; a quote that is GONE still fails (the fact changed)."""
    b = _build_module()
    doc = tmp_path / "doc.md"
    doc.write_text("\n".join(["filler %d" % i for i in range(40)] +
                             ["the measured value is 11.6 fps", "tail"]) + "\n")
    row = {"file": "doc.md", "line": 2, "quote": "the measured value is 11.6 fps"}
    b.DRIFT.clear()
    assert b.verify_quote(row, roots=[str(tmp_path)])
    assert b.DRIFT == [("doc.md", 2, 41)]
    gone = {"file": "doc.md", "line": 41, "quote": "the measured value is 12.0 fps"}
    assert not b.verify_quote(gone, roots=[str(tmp_path)])
    at_line = {"file": "doc.md", "line": 41, "quote": "measured value"}
    b.DRIFT.clear()
    assert b.verify_quote(at_line, roots=[str(tmp_path)]) and b.DRIFT == []


def test_fix_lines_rewrites_only_moved_citations(tmp_path, monkeypatch):
    b = _build_module()
    (tmp_path / "doc.md").write_text("a\nb\nc\nthe quote here\n")
    data = tmp_path / "data"
    data.mkdir()
    (data / "x.json").write_text(
        '{\n  "rows": [\n    {"file": "doc.md", "line": 1, "quote": "the quote here"},\n'
        '    {"file": "doc.md", "line": 2, "quote": "b"}\n  ]\n}\n')
    monkeypatch.setattr(b, "DATA_DIR", str(data))
    assert b.fix_lines(roots=[str(tmp_path)]) == 1
    import json
    rows = json.loads((data / "x.json").read_text())["rows"]
    assert [r["line"] for r in rows] == [4, 2]
