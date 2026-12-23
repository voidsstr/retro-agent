"""mglprobe: the MiniGL probe of the clean-room Voodoo 2 lane (WP2 of
voodoo-cleanroom/docs/v2-minigl-plan.md, voodoo-cleanroom/minigl/probe/, 2026-12-22).

mglprobe is our own Win32 GL 1.1 program. It loads a MiniGL by name as Quake II does, runs a
fixed list of numbered cases and writes what it reads back to a plain-text results file plus raw
RGB dumps. It is the instrument for both of WP2's jobs: mglx's self-consistency runs, and (under
DN1, by WP11's observer) the runs against 3dfx's four builds. Every reading reaches the host
through one line grammar (results format 1, minigl/probe/README.md). So a writer bug, a reader
bug or a case that drifts from the plan turns into a wrong table with nothing to say so.

What must hold:
- the build: mingw, no C runtime, imports KERNEL32 and USER32 only (never OPENGL32: the probe
  must load the MiniGL by name). It is a Windows 4.0 GUI program, has no instruction a P54C
  lacks, builds byte-identically twice and writes nothing into the source tree. These are read
  from the PE itself, not from build.sh's own audit;
- the coverage: every question and every list item of the plan's WP2 row has a case (the items
  word for word in the README). The README's case table is probe_cases.h, as the compiler sees it;
- the format: probefmt.py round-trips a synthetic results file holding every scalar form, and
  refuses what the grammar forbids. The C writer (probe_fmt.h, compiled here) and probefmt.py
  write the same bytes for the same values, and the C MD5 equals hashlib for 0..300 bytes. Every
  rec()/mark() format in the sources yields grammatical lines and is passed the arguments its
  conversions take. Every tag and key the sources write is documented in the README;
- the tables: probe_gl.h's GL_ constants equal mingw's GL/gl.h and GL/glext.h. Its function
  rows agree with minigl/exports.txt on stack bytes and on what mglx implements in milestone 1,
  and the probe calls every milestone-1 name;
- opt-in (MGLPROBE_WINE=1): the probe runs under Wine against Wine's opengl32 (llvmpipe) in the
  retro-wine-gl:bookworm image, and its output is checked end to end. MGLPROBE_DLL=<path> runs
  it against another DLL instead (an mglx build), and then checks only the form of the output.

Everything that needs a tool (mingw, a host C compiler, mingw's GL headers, docker) SKIPS LOUDLY
without it. The format and coverage checks need nothing but Python.
"""
import hashlib
import math
import os
import re
import shutil
import struct
import subprocess
import types
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MGL = ROOT / "voodoo-cleanroom" / "minigl"
PROBE = MGL / "probe"
PLAN = ROOT / "voodoo-cleanroom" / "docs" / "v2-minigl-plan.md"
SOURCES = ("mglprobe.c", "case_info.c", "case_fb.c", "case_tex.c", "case_px.c")
MINGW_GCC = "i686-w64-mingw32-gcc"
MINGW_OBJDUMP = "i686-w64-mingw32-objdump"
MINGW_GL = Path("/usr/share/mingw-w64/include/GL")
WINE_IMAGE = "retro-wine-gl:bookworm"


def _load_probefmt():
    """probefmt.py, executed without writing a __pycache__ into the source tree"""
    path = PROBE / "probefmt.py"
    mod = types.ModuleType("probefmt")
    mod.__file__ = str(path)
    exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
    return mod


pf = _load_probefmt()


def host_cc():
    return shutil.which("gcc") or shutil.which("cc")


def compile_and_run(tmp_path, name, source):
    cc = host_cc()
    if not cc:
        pytest.skip("no host C compiler (gcc/cc) - %s NOT compiled, NOT checked" % name)
    src = tmp_path / (name + ".c")
    exe = tmp_path / name
    src.write_text(source.replace("@PROBE@", str(PROBE)))
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Werror", str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, "%s does not compile:\n%s" % (name, r.stderr)
    r = subprocess.run([str(exe)], capture_output=True)
    assert r.returncode == 0, "%s failed: %r" % (name, r.stderr)
    return r.stdout


# ---------------------------------------------------------------------------------------------
# the case table, the plan and the README

CASE_RE = re.compile(r'^\s*C\((\w+), "([^"]*)", "([^"]*)", ([01]), "((?:[^"\\]|\\.)*)"\)\s*\\?\s*$')


def case_rows():
    text = (PROBE / "probe_cases.h").read_text()
    body = text.split("#define PROBE_CASES(C) \\\n", 1)[1].split("#endif", 1)[0]
    rows = []
    for line in body.splitlines():
        if not line.strip():
            continue
        m = CASE_RE.match(line)
        assert m, "probe_cases.h: a row this test cannot read (keep each row on one line): %r" % line
        cid, q, topics, risky, title = m.groups()
        rows.append({"id": cid, "qtext": q, "q": [] if q == "none" else q.split(","),
                     "topics": topics.split(","), "risky": int(risky), "title": title})
    return rows


def plan_wp2():
    """(the question numbers, the list items) of the plan's WP2 row"""
    rows = [l for l in PLAN.read_text().splitlines() if l.startswith("| **WP2**")]
    assert len(rows) == 1, "the plan has %d WP2 rows" % len(rows)
    cases = rows[0].split("Cases: ", 1)[1].split(". Run against all four 3dfx builds", 1)[0]
    qpart, sep, rest = cases.partition(", and this list")
    assert sep, "the WP2 row no longer reads 'Cases: <questions>, and this list (...): <items>'"
    items = rest.split("): ", 1)[1].split("; ")
    qs = set()
    for tok in qpart.split(","):
        m = re.fullmatch(r"Q(\d+)(?:-Q(\d+))?", tok.strip())
        assert m, "a question range this test cannot read: %r" % tok
        a = int(m.group(1))
        qs.update(range(a, int(m.group(2) or a) + 1))
    return qs, items


def plan_questions():
    """every Qn of the plan's open-question table (section 8.2)"""
    return {int(m.group(1)) for m in re.finditer(r"^\| Q(\d+) \|", PLAN.read_text(), re.M)}


def readme():
    return (PROBE / "README.md").read_text()


def md_rows(block):
    rows = [[c.strip() for c in l.strip()[1:-1].split("|")]
            for l in block.strip().splitlines() if l.startswith("|")]
    assert len(rows) >= 2 and set("".join(rows[1])) <= set("-: "), "not a markdown table"
    return rows[0], rows[2:]


def readme_table(marker):
    text = readme()
    assert "<!-- %s -->" % marker in text and "<!-- /%s -->" % marker in text, marker
    return md_rows(text.split("<!-- %s -->" % marker, 1)[1].split("<!-- /%s -->" % marker, 1)[0])


def readme_records():
    """{tag: keys cell} from the README's record table"""
    text = readme()
    start = text.index("| tag | keys | what |")
    block = []
    for line in text[start:].splitlines():
        if not line.startswith("|"):
            break
        block.append(line)
    head, rows = md_rows("\n".join(block))
    out = {}
    for r in rows:
        m = re.fullmatch(r"`([A-Za-z][A-Za-z0-9_-]*)`", r[0])
        assert m, "a record-table row whose tag this test cannot read: %r" % r[0]
        out[m.group(1)] = r[1]
    return out


def test_the_plan_row_reads_as_its_questions_and_its_list():
    qs, items = plan_wp2()
    # Q1-Q3, Q8-Q13, Q17, Q19, Q21-Q24: a range is every number in it (a reader that took only
    # the endpoints would give {8, 13} for Q8-Q13 and drop Q9-Q12)
    assert qs == {1, 2, 3, 8, 9, 10, 11, 12, 13, 17, 19, 21, 22, 23, 24}, (
        "the plan's WP2 questions changed: update probe_cases.h and the README, then this pin")
    assert {9, 10, 11, 12} <= qs
    # the quality reading's E2c list: 22 items split on "; " (a split on ", " breaks
    # "the clip planes (near, far, the four sides) and the guard band" into three)
    assert len(items) == 22, "the plan's WP2 list changed: update the README's item table"
    assert "the clip planes (near, far, the four sides) and the guard band" in items
    assert items[0] == "format-conversion ramps and every 16-bit code"
    assert items[-1] == "a texture overwritten between two draws"


def test_every_question_of_the_wp2_row_has_a_case():
    qs, _ = plan_wp2()
    have = {int(q[1:]) for r in case_rows() for q in r["q"]}
    assert not qs - have, "questions of the WP2 row with no case: %s" % sorted(qs - have)


def test_every_question_a_case_names_is_one_of_the_plans():
    known = plan_questions()
    # the table ends at Q25 (the header-last store order, added by the WP8 review): a number
    # past it means the parser read something that is not the table
    assert {1, 17, 24, 25} <= known and 26 not in known
    for r in case_rows():
        for q in r["q"]:
            assert re.fullmatch(r"Q\d+", q) and int(q[1:]) in known, (
                "case %s names %r, which is not in the plan's question table" % (r["id"], q))


def test_every_item_of_the_wp2_list_is_in_the_readme_word_for_word():
    _, items = plan_wp2()
    head, rows = readme_table("wp2-items")
    assert head == ["plan item (verbatim)", "topics", "cases"]
    assert [r[0] for r in rows] == items


def test_each_item_maps_to_the_cases_that_carry_its_topics():
    by_topic = {}
    for r in case_rows():
        for t in r["topics"]:
            by_topic.setdefault(t, set()).add(r["id"])
    _, rows = readme_table("wp2-items")
    for item, topics, cases in rows:
        named = set(re.findall(r"[a-z_0-9]+", cases.split("(", 1)[0]))
        want = set()
        for t in topics.split(","):
            assert t in by_topic, "item %r: topic %r is in no case of probe_cases.h" % (item, t)
            want |= by_topic[t]
        assert named == want, "item %r: the README names %s, the topics are in %s" % (
            item, sorted(named), sorted(want))


def test_the_readme_case_table_is_probe_cases_h():
    head, rows = readme_table("cases")
    assert head == ["n", "id", "questions", "topics", "risky", "what"]
    want = [[str(i + 1), "`%s`" % r["id"], r["qtext"], ",".join(r["topics"]), str(r["risky"]),
             r["title"]] for i, r in enumerate(case_rows())]
    assert rows == want


def test_case_rows_are_unique_and_each_has_its_function():
    rows = case_rows()
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)) == 32
    src = "".join((PROBE / f).read_text() for f in SOURCES)
    for cid in ids:
        n = len(re.findall(r"^static void case_%s\(void\)$" % cid, src, re.M))
        assert n == 1, "case_%s is defined %d times" % (cid, n)
    # readbuf decides the read mode: it runs before every case that reads pixels
    assert ids.index("readbuf") < min(ids.index(c) for c in ("readconv", "readknown", "origin"))
    assert [r["id"] for r in rows if r["risky"]] == ["tex_big"]


def test_the_case_table_is_what_the_compiler_sees(tmp_path):
    out = compile_and_run(tmp_path, "cases", r"""
#include <stdio.h>
#include "@PROBE@/probe_cases.h"
#define C(id, q, t, r, title) printf("%s\t%s\t%s\t%d\t%s\n", #id, q, t, r, title);
int main(void) { PROBE_CASES(C) return 0; }
""").decode()
    got = [l.split("\t") for l in out.splitlines()]
    want = [[r["id"], r["qtext"], ",".join(r["topics"]), str(r["risky"]), r["title"]]
            for r in case_rows()]
    assert got == want


# ---------------------------------------------------------------------------------------------
# the format strings in the sources

def _c_literals(s, i):
    """adjacent C string literals at s[i:] after white space: (their text, the index after)"""
    out, n, got = [], len(s), False
    while True:
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i < n and s[i] == '"':
            j, buf = i + 1, []
            while s[j] != '"':
                if s[j] == "\\":
                    e = s[j + 1]
                    buf.append({"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"',
                                "0": "\0"}.get(e, "?" + e))
                    j += 2
                else:
                    buf.append(s[j])
                    j += 1
            out.append("".join(buf))
            i, got = j + 1, True
        else:
            break
    return ("".join(out), i) if got else (None, i)


def _call_args(s, i):
    """the arguments after the format: s[i] is ',' or ')'. Returns the list of argument texts."""
    args, cur, depth, j, n = [], [], 0, i, len(s)
    if s[j] == ")":
        return []
    assert s[j] == ",", "unexpected %r after a format" % s[j:j + 20]
    j += 1
    while j < n:
        c = s[j]
        if s.startswith("/*", j):
            j = s.index("*/", j) + 2
            continue
        if s.startswith("//", j):
            j = s.index("\n", j)
            continue
        if c in "\"'":
            k = j + 1
            while s[k] != c:
                k += 2 if s[k] == "\\" else 1
            cur.append(s[j:k + 1])
            j = k + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                args.append("".join(cur).strip())
                return args
            depth -= 1
        elif c == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
            j += 1
            continue
        cur.append(c)
        j += 1
    raise AssertionError("unterminated call")


def format_calls():
    """every rec()/mark() call: (file, line, function, tag or None, format or None, args)"""
    calls = []
    for f in SOURCES:
        s = (PROBE / f).read_text()
        for m in re.finditer(r"\b(rec|mark)\s*\(", s):
            if re.search(r"\bvoid\s+$", s[max(0, m.start() - 12):m.start()]):
                continue  # the definition
            line = s.count("\n", 0, m.start()) + 1
            i = m.end()
            tag, i2 = _c_literals(s, i)
            if tag is None:  # a tag passed in a variable: the format is the next literal
                depth, j = 0, i
                while s[j] != "," or depth:
                    depth += s[j] in "([" and 1 or (s[j] in ")]" and -1 or 0)
                    j += 1
                tag, i2 = "vartag", j + 1
                fmt, i3 = _c_literals(s, i2)
            else:
                while s[i2] in " \t\r\n":
                    i2 += 1
                fmt, i3 = (None, i2) if s[i2] != "," else _c_literals(s, i2 + 1)
            if fmt is None:
                calls.append((f, line, m.group(1), tag, None, None))
                continue
            while s[i3] in " \t\r\n":
                i3 += 1
            calls.append((f, line, m.group(1), tag, fmt, _call_args(s, i3)))
    return calls


# what each conversion of probe_fmt.h's pf_vrec writes (SAMPLE, and EMPTY with every list
# empty) and how many arguments it takes
SAMPLE = {"i": "-12", "u": "12", "x": "x:0000000c", "e": "e:0de1", "f": "f:3f800000",
          "d": "d:3ff0000000000000", "p": "p:00400000", "s": "word", "q": '"q s"', "Q": '"q s"',
          "L": "a,b", "m": "m:" + "0" * 32, "r": "1,2,3,4", "I": "1,-2", "U": "1,2",
          "X": "x:00000001,x:00000002", "E": "e:0de1,e:0de2", "F": "f:00000000,f:3f800000",
          "D": "d:3ff0000000000000,d:0000000000000000", "H": "h:00ff", "M": "m:" + "1" * 32,
          "%": "%"}
EMPTY = dict(SAMPLE, L="", I="", U="", X="", E="", F="", D="", H="h:")
NARGS = {c: 1 for c in "iuxefdpsqLm"}
NARGS.update({c: 2 for c in "QIUXEFDHM"}, r=4)
NARGS["%"] = 0


def expand(fmt, table):
    return re.sub(r"%(.)", lambda m: table.get(m.group(1), "BADFMT<%s>" % m.group(1)), fmt)


def test_the_check_knows_every_conversion_the_writer_has():
    src = (PROBE / "probe_fmt.h").read_text()
    body = src.split("static void pf_vrec(", 1)[1].split("default:", 1)[0]
    assert set(re.findall(r"case '(.)':", body)) == set(SAMPLE) == set(NARGS)


def test_every_format_in_the_sources_writes_grammatical_lines():
    calls = format_calls()
    assert len(calls) >= 150, "found only %d rec()/mark() calls: the scan is broken" % len(calls)
    unread = [c[:4] for c in calls if c[4] is None]
    assert not unread, "rec()/mark() calls with no literal format: %s" % unread
    bad = []
    for f, line, fn, tag, fmt, args in calls:
        for table in (SAMPLE, EMPTY):
            text = tag + ((" " + expand(fmt, table)) if fmt else "")
            try:
                pf.parse_line(text)
            except pf.ProbeFormatError as e:
                bad.append("%s:%d %s(%r, %r): %s" % (f, line, fn, tag, fmt, e))
                break
    assert not bad, "\n".join(bad)
    # the wrong value: a decimal float written with a literal is refused
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_line("res over=0.5")


def test_every_format_is_passed_the_arguments_its_conversions_take():
    wrong = []
    for f, line, fn, tag, fmt, args in format_calls():
        want = sum(NARGS[c] for c in re.findall(r"%(.)", fmt))
        if len(args) != want:
            wrong.append("%s:%d %s(%r): %d conversions take %d arguments, %d given"
                         % (f, line, fn, fmt, len(re.findall(r"%(.)", fmt)), want, len(args)))
    assert not wrong, "\n".join(wrong)


def test_every_tag_and_key_the_sources_write_is_in_the_readme():
    documented = readme_records()
    keys_of = {t: set(re.findall(r"[a-z_][a-z0-9_]*", cell)) for t, cell in documented.items()}
    tags = set()
    for f, line, fn, tag, fmt, args in format_calls():
        targets = ["dll", "module"] if tag == "vartag" else [tag]
        for t in targets:
            tags.add(t)
            assert t in documented, "%s:%d writes tag %r, which the README does not list" % (
                f, line, t)
            if t in ("in", "res"):
                continue  # case-specific keys, described per case
            for k in re.findall(r"(?:^| )([a-z_][a-z0-9_]*)=", fmt):
                assert k in keys_of[t], "%s:%d writes %s %s=, which the README does not list" % (
                    f, line, t, k)
    # hang is written raw by the watchdog, so no rec() shows it
    src = (PROBE / "mglprobe.c").read_text()
    assert 'pf_s(&b, "hang case=");' in src
    tags.add("hang")
    assert set(documented) == tags, "README rows with no writer: %s" % sorted(set(documented) - tags)


# ---------------------------------------------------------------------------------------------
# the reader and writer of results format 1

SYNTH = [
    r'MGLPROBE 1',
    r'probe version="0.1" exe="Z:\\w\\mglprobe.exe" size=157184 md5=m:d46efaff91de622f334ad1cbb9118086 cmdline="\"Z:\\w\\mglprobe.exe\" -o Z:\\w\\a \x09tab \xff"',
    r'opt dll=opengl32.dll out="Z:\\w\\a" w=640 h=480 only= skip=a,b from=""',
    r'warn what=unknown-option v="-bogus,-x"',
    r'casedef n=1 id=ident q=none topics=strings,defaults risky=0 title="identity strings, limits and the default state"',
    r'casedef n=2 id=fancull q=Q21,Q13 topics=fan-cull,provoking risky=0 title="cull sign"',
    r'fpu start=x:0000027f',
    r'dll role=gl path="C:\\WINDOWS\\SYSTEM\\3dfxgl.dll" base=p:10000000 size=-1 md5=m:00000000000000000000000000000000 pe_time=x:ffffffff image=x:00010000',
    r'load found=85 missing= decorated=glBegin,wglMakeCurrent',
    r'case n=1 id=ident',
    r'str name=GL_VENDOR e=e:1f00 p=p:6c801234 same=1 err=x:00000000 len=4 v="3Dfx"',
    r'get fn=f e=e:0b70 n=2 over=0 err=x:00000000 v=f:00000000,f:3f800000',
    r'res sub=k form=f4 ch=r v=h:00ff steps= want_steps=0,8,16 in=f:7fc00001,-1,word,"q s",e:10000,e:ffffffff,d:3fb999999999999a,h:,m:900150983cd24fb0d6963f7d28e17f72',
    r'res src=alpha8 refname=q2_0.666 code_u=r5+b5_bits3-4 a=-2147483648 b=4294967295 x=1 x=2',
    r'px label=row frame=3 rect=0,0,4,1 fmt=e:1907 type=e:1401 align=4 bytes=12 need=12 over=0 err=x:00000000 v=h:000000ffffff000000ffffff wm=h:ff0f',
    r'end id=ident status=ok frames=1,3 ms=12 fpucw=x:0000007f,x:0000007f errs= missing= refused= outside=0',
    r'endcase id=ident',
    r'case n=2 id=fancull',
    r'skip why=missing needs=glFrontFace',
    r'end id=fancull status=skip frames=0,0 ms=0 fpucw=x:0000007f,x:0000007f errs=x:00000502 missing=glFrontFace refused= outside=0',
    r'endcase id=fancull',
    r'skipped id=tex_big why=risky',
    r'close makecurrent_null=1 deletecontext=1 releasedc=1 destroywindow=1',
    r'free ok=1',
    r'done rc=0 cases=2 frames=3 swaps=3 calls=1234 ms=6000 abort=0',
]


def synth_bytes():
    return "".join(l + "\r\n" for l in SYNTH).encode("ascii")


def reformat(res):
    return b"".join(pf.format_line(r).encode("ascii") + b"\r\n" for r in res.records) + res.tail


def test_a_synthetic_results_file_round_trips():
    data = synth_bytes()
    res = pf.parse_results(data)
    assert reformat(res) == data and res.tail == b""
    assert res.header.bare() == [[1]]
    assert list(res.casedefs) == ["ident", "fancull"]
    assert res.casedefs["fancull"]["q"] == ["Q21", "Q13"]
    assert res.order == ["ident", "fancull"]
    ident, fan = res.cases["ident"], res.cases["fancull"]
    assert ident.status == "ok" and fan.status == "skip"
    assert ident.records[0].tag == "case" and ident.records[-1].tag == "endcase"
    assert [r.tag for r in fan.records] == ["case", "skip", "end", "endcase"]
    probe = res.by_tag("probe")[0]
    assert probe.val("cmdline") == '"Z:\\w\\mglprobe.exe" -o Z:\\w\\a \ttab \xff'
    assert isinstance(probe.one("cmdline"), pf.Quoted)
    assert res.by_tag("warn")[0].val("v") == "-bogus,-x"
    opt = res.by_tag("opt")[0]
    assert opt["only"] == [] and opt.val("from") == "" and opt["skip"] == ["a", "b"]
    assert [t.value for t in res.by_tag("get")[0]["v"]] == [0.0, 1.0]
    k = ident.res(sub="k")[0]
    vin = k["in"]
    assert [type(v).__name__ for v in vin] == ["Typed", "int", "Word", "Quoted", "Typed", "Typed",
                                               "Typed", "Typed", "Typed"]
    assert vin[0].bits == 0x7FC00001 and math.isnan(vin[0].value)  # the NaN payload kept
    assert vin[4].value == 0x10000 and vin[6].value == 0.1 and vin[7].value == b""
    assert k["steps"] == [] and k["want_steps"] == [0, 8, 16]
    a8 = ident.res(src="alpha8")[0]
    assert a8.val("a") == -2147483648 and a8.val("b") == 4294967295
    assert a8["x"] == [1] and a8.keys().count("x") == 2  # a repeated key keeps both, in order
    px = res.by_tag("px")[0]
    assert px["rect"] == [0, 0, 4, 1]
    assert px.val("v") == bytes.fromhex("000000ffffff000000ffffff")
    assert res.done.val("rc") == 0
    # a run that died mid-line: the tail holds the unfinished line, the records are unchanged
    cut = pf.parse_results(data + b"crash case=ident code=x:c0000005")
    assert cut.tail == b"crash case=ident code=x:c0000005" and cut.records == res.records
    assert reformat(cut) == data + b"crash case=ident code=x:c0000005"


@pytest.mark.parametrize("line,why", [
    ("t a=-0", "minus zero"),
    ("t a=0012", "leading zeros"),
    ("t a=1.5", "a float in decimal"),
    ("t v=-bogus,-x", "a dash-led option bare: the probe quotes a list that holds one"),
    ("t a=256x32", "a number running into a letter"),
    ("t a=x:ABCDEF01", "upper-case hex"),
    ("t a=x:0000007", "7 hex digits for x:"),
    ("t a=f:3f80000", "7 hex digits for f:"),
    ("t a=e:de1", "3 hex digits for e:"),
    ("t a=e:00de1", "an extra leading zero in e:"),
    ("t a=e:123456789", "9 hex digits for e:"),
    ("t a=h:0", "half a byte"),
    ("t a=m:00", "a short md5"),
    ("t a=q:00", "an unknown typed scalar"),
    ("t a=1,", "a list ending in a comma"),
    ("t a=1,,2", "an empty list item"),
    ('t a="open', "an unterminated quote"),
    ('t a="\\x41"', "an escaped printable byte"),
    ('t a="\\X41"', "an upper-case escape"),
    ('t a="\\n"', "a C escape the grammar lacks"),
    ('t a="tab\there"', "a raw control byte in a quote"),
    ("t a=1\x7f", "DEL"),
    ("t A=1", "an upper-case key"),
    ("tag=1", "no space after the tag"),
    ("1t a=1", "a tag starting with a digit"),
])
def test_the_reader_refuses_what_the_grammar_forbids(line, why):
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_line(line)


def test_a_file_is_refused_whole_when_it_is_not_format_1():
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_line(b"t a=\xff")  # not ASCII
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_results(b"probe x=1\r\n")  # no header
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_results(b"MGLPROBE 2\r\n")
    # a file that went through a text-mode conversion: LF line ends
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_results(b"MGLPROBE 1\nprobe x=1\n")
    with pytest.raises(pf.ProbeFormatError):
        pf.parse_results(b"MGLPROBE 1\r\nprobe\rx=1\r\n")


def test_the_python_writer_spells_values_as_the_probe_does():
    assert pf.Typed.f(1.0).digits == "3f800000"
    assert pf.Typed.f(-0.0).digits == "80000000"  # not 00000000: the sign survives
    assert pf.Typed.f(0.666).digits == "3f2a7efa"  # Quake II's alpha reference, as a float
    assert pf.Typed.d(1.0).digits == "3ff0000000000000"
    assert pf.Typed.e(0x0DE1).digits == "0de1" and pf.Typed.e(0x10000).digits == "10000"
    assert pf.Typed.x(-1).digits == "ffffffff"
    assert pf.format_value([pf.Word("a"), 1, pf.Typed.h(b"")]) == "a,1,h:"
    assert pf.format_value("a b") == '"a b"' and pf.format_value("w" * 201) == "w" * 201
    assert pf.format_value("w" * 202) == '"' + "w" * 202 + '"'
    for bad in (1.5, True, None):
        with pytest.raises(pf.ProbeFormatError):
            pf.format_value(bad)


def test_a_synthetic_raw_dump_round_trips_and_a_short_one_is_refused():
    data = bytes(range(21))  # 3x2 pixels, RGB, rows 9 bytes padded to 12 by the alignment
    hdr = pf.Record.make("MGLPROBE-RAW", 1, case=pf.Word("readknown"), label=pf.Word("frame"),
                         frame=7, rect=[10, 20, 3, 2], fmt=pf.Typed.e(0x1907),
                         type=pf.Typed.e(0x1401), align=4, stride=12, rowbytes=9, need=21)
    blob = (pf.format_line(hdr) + "\r\n").encode("ascii") + data
    assert blob.startswith(b"MGLPROBE-RAW 1 case=readknown label=frame frame=7 rect=10,20,3,2 "
                           b"fmt=e:1907 type=e:1401 align=4 stride=12 rowbytes=9 need=21\r\n")
    raw = pf.read_raw(blob)
    assert raw.md5 == hashlib.md5(data).hexdigest() and raw.case == "readknown"
    assert raw.pixel(10, 20) == data[0:3] and raw.pixel(12, 21) == data[18:21]
    assert raw.pixel(10, 21) == data[12:15] != data[9:12]  # the stride, not the packed width
    assert raw.pixel(13, 20) is None and raw.row(1) == data[12:21]
    with pytest.raises(pf.ProbeFormatError):
        pf.read_raw(blob[:-1])
    hdr20 = pf.Record.make("MGLPROBE-RAW", 1, case=pf.Word("readknown"), label=pf.Word("frame"),
                           frame=7, rect=[10, 20, 3, 2], fmt=pf.Typed.e(0x1907),
                           type=pf.Typed.e(0x1401), align=4, stride=12, rowbytes=9, need=20)
    with pytest.raises(pf.ProbeFormatError):
        pf.read_raw((pf.format_line(hdr20) + "\r\n").encode("ascii") + data[:20])


WRITER_C = r"""
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "@PROBE@/probe_fmt.h"

static char mem[65536];

static void line(const char *tag, const char *fmt, ...)
{
    pf_buf b;
    va_list ap;
    va_start(ap, fmt);
    pf_init(&b, mem, sizeof mem);
    pf_line(&b, tag, fmt, ap);
    va_end(ap);
    if (b.overflow)
        fputs("OVERFLOW\r\n", stdout);
    else
        fwrite(b.p, 1, b.len, stdout);
}

int main(void)
{
    static const unsigned fb[4] = { 0x3f800000u, 0x80000000u, 0x7fc00001u, 0xff800000u };
    static const unsigned ev[3] = { 0u, 0x8370u, 0x10000u };
    static const unsigned iv[3] = { 0u, 1u, 0xffffffffu };
    static const unsigned dv[2] = { 0x9999999au, 0x3fb99999u };
    static unsigned char all[256], buf[301];
    static char q[256], w201[202], w202[203];
    unsigned i, n;
    for (i = 0; i < 256; i++) all[i] = (unsigned char)i;
    for (i = 1; i < 256; i++) q[i - 1] = (char)i;
    memset(w201, 'w', 201);
    memset(w202, 'w', 202);
    line("casedef", "n=%i id=%s q=%L topics=%L risky=%i title=%q", 9, "fancull", "Q21,Q13",
         "fan-cull,provoking", 0, "cull sign and flat colour of fans, strips");
    line("get", "fn=f e=%e n=%i v=%F", 0x0b70u, 4, fb, 4u);
    line("t", "a=%f b=%f c=%f", 0.5, 0.001, 0.666);
    line("t", "d=%d", 0.1);
    line("t", "h=%H m=%M", all, 256u, all, 256u);
    line("t", "q=%q", q);
    line("t", "w=%s x=%s y=%s z=%s", "r5+b5_bits3-4", "q2_0.666", "256x32", "");
    line("t", "l=%L e=%L f=%L", "a,b c", "", "w1,w2");
    line("t", "e=%E one=%e", ev, 3u, 0xffffffffu);
    line("t", "a=%i b=%u c=%x r=%r", INT_MIN, 0xffffffffu, 0xdeadbeefu, 8, -8, 640, 0);
    line("t", "i=%I u=%U x=%X", iv, 3u, iv, 3u, iv, 3u);
    line("t", "d=%D", dv, 1u);
    line("t", "p=%p", (const void *)(unsigned long)0x00400000u);
    line("t", "w=%s v=%s", w201, w202);
    line("t", "q=%Q", "ab\0cd", 5u);
    line("MGLPROBE", "1");
    line("done", "");
    for (n = 0; n <= 300; n++) {
        unsigned x = n, c = 1 + n % 67;
        unsigned char one[16], chunked[16];
        pf_md5 m;
        for (i = 0; i < n; i++) {
            x = x * 1103515245u + 12345u;
            buf[i] = (unsigned char)(x >> 24);
        }
        pf_md5_init(&m);
        pf_md5_update(&m, buf, n);
        pf_md5_final(&m, one);
        pf_md5_init(&m);
        for (i = 0; i < n; i += c)
            pf_md5_update(&m, buf + i, n - i < c ? n - i : c);
        pf_md5_final(&m, chunked);
        line("md5", "n=%i one=%m chunked=%m", (int)n, one, chunked);
    }
    return 0;
}
"""


def lcg_bytes(n):
    x, out = n, bytearray()
    for _ in range(n):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        out.append(x >> 24)
    return bytes(out)


def test_the_c_writer_and_probefmt_write_the_same_bytes(tmp_path):
    out = compile_and_run(tmp_path, "writer", WRITER_C)
    W, Q, T = pf.Word, pf.Quoted, pf.Typed
    want = [
        pf.Record.make("casedef", n=9, id=W("fancull"), q=[W("Q21"), W("Q13")],
                       topics=[W("fan-cull"), W("provoking")], risky=0,
                       title=Q("cull sign and flat colour of fans, strips")),
        pf.Record.make("get", fn=W("f"), e=T.e(0x0B70), n=4,
                       v=[T.f(bits=b) for b in (0x3F800000, 0x80000000, 0x7FC00001, 0xFF800000)]),
        pf.Record.make("t", a=T.f(0.5), b=T.f(0.001), c=T.f(0.666)),
        pf.Record.make("t", d=T.d(0.1)),
        pf.Record.make("t", h=T.h(bytes(range(256))), m=T.m(of=bytes(range(256)))),
        pf.Record.make("t", q=Q("".join(chr(c) for c in range(1, 256)))),
        pf.Record.make("t", w=W("r5+b5_bits3-4"), x=W("q2_0.666"), y=Q("256x32"), z=Q("")),
        pf.Record.make("t", l=Q("a,b c"), e=[], f=[W("w1"), W("w2")]),
        pf.Record.make("t", e=[T.e(0), T.e(0x8370), T.e(0x10000)], one=T.e(0xFFFFFFFF)),
        pf.Record.make("t", a=-2147483648, b=4294967295, c=T.x(0xDEADBEEF), r=[8, -8, 640, 0]),
        pf.Record.make("t", i=[0, 1, -1], u=[0, 1, 4294967295],
                       x=[T.x(0), T.x(1), T.x(0xFFFFFFFF)]),
        pf.Record.make("t", d=[T.d(bits=0x3FB999999999999A)]),
        pf.Record.make("t", p=T.p(0x00400000)),
        pf.Record.make("t", w=W("w" * 201), v=Q("w" * 202)),
        pf.Record.make("t", q=Q("ab")),
        pf.Record("MGLPROBE", [(None, [1])]),
        pf.Record("done", []),
    ]
    for n in range(301):
        d = hashlib.md5(lcg_bytes(n)).digest()
        want.append(pf.Record.make("md5", n=n, one=T.m(d), chunked=T.m(d)))
    lines = out.split(b"\r\n")
    assert lines.pop() == b""
    assert len(lines) == len(want)
    for got, rec in zip(lines, want):
        assert got.decode("ascii") == pf.format_line(rec)
        assert pf.parse_line(got) == rec
    # 0.1 is not exactly a float: f: is the float nearest it, d: the double
    assert T.f(0.1).digits == "3dcccccd" and T.d(0.1).digits == "3fb999999999999a"


# ---------------------------------------------------------------------------------------------
# probe_gl.h against mingw's headers and exports.txt

def gl_defines(path):
    out = {}
    for m in re.finditer(r"^\s*#\s*define\s+(GL_\w+)\s+(0x[0-9A-Fa-f]+|\d+)\b",
                         Path(path).read_text(errors="replace"), re.M):
        out.setdefault(m.group(1), int(m.group(2), 0))
    return out


def test_gl_constants_match_mingws_headers():
    if not (MINGW_GL / "gl.h").exists() or not (MINGW_GL / "glext.h").exists():
        pytest.skip("%s/gl.h or glext.h absent - probe_gl.h's constants NOT checked" % MINGW_GL)
    probe = gl_defines(PROBE / "probe_gl.h")
    ref = gl_defines(MINGW_GL / "gl.h")
    for k, v in gl_defines(MINGW_GL / "glext.h").items():
        ref.setdefault(k, v)
    assert len(probe) >= 150
    # SGIS_multitexture is older than glext.h: its two enums are pinned here
    sgis = {"GL_TEXTURE0_SGIS": 0x835E, "GL_TEXTURE1_SGIS": 0x835F}
    for k, v in probe.items():
        if k in sgis:
            assert v == sgis[k], k
        else:
            assert k in ref, "%s is in neither GL/gl.h nor GL/glext.h" % k
            assert v == ref[k], "%s = 0x%x, mingw says 0x%x" % (k, v, ref[k])
    # the ARB enums are a different extension: an SGIS MiniGL would refuse them
    assert probe["GL_TEXTURE0_SGIS"] != probe["GL_TEXTURE0_ARB"] == 0x84C0
    # the invalid-enum probes must use a value that is no GL enum at all
    bogus = int(re.search(r"#define PGL_BOGUS_ENUM\s+(0x[0-9A-Fa-f]+)",
                          (PROBE / "probe_gl.h").read_text()).group(1), 16)
    assert bogus not in set(ref.values()) | set(probe.values())


GLROWS_C = r"""
#include <stdio.h>
#include "@PROBE@/probe_gl.h"
#define XV(name, params, args, logfmt, pop, flags) \
    printf("%s\t%d\t%d\t%s\n", #name, pop, (int)(flags), logfmt);
#define XV0(name, flags) printf("%s\t0\t%d\t\n", #name, (int)(flags));
#define XR(ret, name, params, args, logfmt, rfmt, pop, flags) \
    printf("%s\t%d\t%d\t%s\n", #name, pop, (int)(flags), logfmt);
#define XR0(ret, name, rfmt, flags) printf("%s\t0\t%d\t\n", #name, (int)(flags));
int main(void)
{
    printf("flags\t%d\t%d\t%d\n", PGLF_M1, PGLF_EXT, PGLF_WGL);
    PGL_V(XV) PGL_V0(XV0) PGL_R(XR) PGL_R0(XR0)
    return 0;
}
"""


def exports_rows():
    rows = {}
    for line in (MGL / "exports.txt").read_text().splitlines():
        line = line.split("#", 1)[0].split()
        if not line:
            continue
        ordinal, namepop, owner = line
        name, pop = namepop.rsplit("@", 1)
        rows[name] = (ordinal, int(pop), owner)
    return rows


def exports_aliases():
    """exports.txt's "#alias <name> <function>" lines (a comment to exports_rows)"""
    out = {}
    for line in (MGL / "exports.txt").read_text().splitlines():
        if re.match(r"#alias\s", line):
            name, func = line.split()[1:]
            out[name] = func
    return out


def test_the_function_table_agrees_with_exports_txt(tmp_path):
    out = compile_and_run(tmp_path, "glrows", GLROWS_C).decode().splitlines()
    m1, ext, wgl = (int(v) for v in out[0].split("\t")[1:])
    rows = [l.split("\t") for l in out[1:]]
    ex = exports_rows()
    assert sum(1 for v in ex.values() if v[0] != "-") == 368
    assert sorted(n for n, v in ex.items() if v[0] == "-") == sorted(
        ["glColorTableEXT", "glSelectTextureSGIS", "glMTexCoord2fSGIS", "glMTexCoord2fvSGIS",
         "gl3DfxSetPaletteEXT", "wglSwapIntervalEXT"])
    # wglGetProcAddress answers the advertised extension's own name with gl3DfxSetPaletteEXT's
    # function (3dfx's builds answer only that name; Hexen II asks for it): the probe asks for
    # it when the function's name gives NULL, and procaddr (Q22) asks for both, and for
    # gl3DfxNullExt, which 3dfx's table has and mglx does not advertise
    aliases = exports_aliases()
    assert aliases == {"3DFX_set_global_palette": "gl3DfxSetPaletteEXT"}, aliases
    assert all(ex[f][0] == "-" and a not in ex for a, f in aliases.items())
    probe_src = (PROBE / "mglprobe.c").read_text()
    info = (PROBE / "case_info.c").read_text()
    assert ("if (!p && i == I_gl3DfxSetPaletteEXT) {\n"
            "            p = P_wglGetProcAddress(\"3DFX_set_global_palette\");") in probe_src
    pnames = re.search(r"g_pnames\[\] = \{(.*?)\n\};", info, re.S).group(1)
    pnames = re.findall(r'"([^"]*)"', re.sub(r"/\*.*?\*/", "", pnames, flags=re.S))
    n_mglx = int(re.search(r"#define PROC_MGLX (\d+)", info).group(1))
    assert sorted(pnames[:n_mglx]) == sorted([n for n, v in ex.items() if v[0] == "-"] +
                                             list(aliases))
    assert "gl3DfxNullExt" in pnames[n_mglx:] and "3dfx_set_global_palette" in pnames
    assert "for (i = 0; i < PROC_MGLX; i++)" in info
    names = set()
    for name, pop, flags, logfmt in rows:
        pop, flags = int(pop), int(flags)
        names.add(name)
        assert name in ex, "%s is not in exports.txt" % name
        ordinal, xpop, owner = ex[name]
        assert pop == xpop, "%s: the probe pops %d bytes, exports.txt %d" % (name, pop, xpop)
        # the stack bytes follow from the arguments: a double is 8, everything else 4
        assert pop == sum(8 if c == "d" else 4 for c in re.findall(r"[A-Za-z]", logfmt)), name
        assert bool(flags & ext) == (ordinal == "-"), name
        assert bool(flags & wgl) == (name.startswith("wgl") and ordinal != "-"), name
        if ordinal == "-":
            # the six extension names: implemented in milestone 1, so -m1 lets them through
            assert owner != "stub" and not flags & m1, name
        else:
            assert bool(flags & m1) == (owner != "stub"), (
                "%s: the probe's M1 flag disagrees with exports.txt's owner %r" % (name, owner))
    assert len(rows) == len(names) == 91
    # the probe calls every name mglx implements in milestone 1 (DllInitialize is the loader's)
    m1_names = {n for n, v in ex.items() if v[2] != "stub"}
    assert m1_names - names == {"DllInitialize"}
    # the wrong values: a double counted as 4 bytes, three bytes counted as 3
    pops = {r[0]: int(r[1]) for r in rows}
    assert pops["glClearDepth"] == 8 and pops["glColor3ub"] == 12
    src = (PROBE / "mglprobe.c").read_text()
    assert src.count("o_m1 && !(g_fn[i].flags & (PGLF_M1 | PGLF_EXT))") == 3


# ---------------------------------------------------------------------------------------------
# the build

def pe_info(data):
    """the PE32 facts the probe's loader cares about, read from the file itself"""
    assert data[:2] == b"MZ"
    lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[lfanew:lfanew + 4] == b"PE\0\0"
    coff = lfanew + 4
    machine, nsec, stamp, _, _, optsize, chars = struct.unpack_from("<HHIIIHH", data, coff)
    opt = coff + 20
    assert struct.unpack_from("<H", data, opt)[0] == 0x10B, "not PE32"
    major_sub, minor_sub = struct.unpack_from("<HH", data, opt + 48)
    subsystem = struct.unpack_from("<H", data, opt + 68)[0]
    ndirs = struct.unpack_from("<I", data, opt + 92)[0]
    dirs = [struct.unpack_from("<II", data, opt + 96 + 8 * i) for i in range(ndirs)]
    secs = []
    for i in range(nsec):
        _, vsize, va, rawsize, rawptr = struct.unpack_from("<8sIIII", data, opt + optsize + 40 * i)
        secs.append((va, max(vsize, rawsize), rawptr))

    def off(rva):
        for va, size, rawptr in secs:
            if va <= rva < va + size:
                return rawptr + rva - va
        raise AssertionError("RVA 0x%x is in no section" % rva)

    def cstr(o):
        return data[o:data.index(b"\0", o)].decode("ascii")

    imports = {}
    if ndirs > 1 and dirs[1][0]:
        o = off(dirs[1][0])
        while True:
            oft, _, _, name, ft = struct.unpack_from("<IIIII", data, o)
            if not (oft or name or ft):
                break
            names, t = [], off(oft or ft)
            while True:
                v = struct.unpack_from("<I", data, t)[0]
                if not v:
                    break
                names.append("#%d" % (v & 0xFFFF) if v & 0x80000000 else cstr(off(v) + 2))
                t += 4
            imports[cstr(off(name))] = names
            o += 20
    return {"machine": machine, "stamp": stamp, "subsystem": subsystem,
            "subsys_version": (major_sub, minor_sub), "imports": imports}


def tree_files():
    return sorted(str(p.relative_to(PROBE)) for p in PROBE.rglob("*")
                  if "__pycache__" not in p.parts)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not shutil.which(MINGW_GCC) or not shutil.which(MINGW_OBJDUMP):
        pytest.skip("%s or %s absent - mglprobe NOT built, NOT checked" % (MINGW_GCC, MINGW_OBJDUMP))
    before = tree_files()
    runs = []
    for name in ("a", "b"):
        out = tmp_path_factory.mktemp("mglprobe_" + name)
        r = subprocess.run(["bash", str(PROBE / "build.sh"), str(out)], cwd=str(ROOT),
                           capture_output=True, text=True, timeout=600)
        assert r.returncode == 0, "build.sh failed:\n%s\n%s" % (r.stdout, r.stderr)
        runs.append((out, r))
    return {"runs": runs, "before": before, "after": tree_files(), "exe": runs[0][0] / "mglprobe.exe"}


def test_the_build_is_clean_and_reproducible(built):
    (a, ra), (b, rb) = built["runs"]
    assert "P54C audit clean" in ra.stdout
    da, db = (a / "mglprobe.exe").read_bytes(), (b / "mglprobe.exe").read_bytes()
    assert da == db, "two builds of one tree differ"
    assert pe_info(da)["stamp"] == 0  # no link time stamp, or no two builds could match
    assert re.search(r"^fail 0$", (a / "build.txt").read_text(), re.M), "build.sh's own audit"


def test_the_exe_imports_kernel32_and_user32_only(built):
    info = pe_info(built["exe"].read_bytes())
    dlls = {d.upper() for d in info["imports"]}
    assert dlls == {"KERNEL32.DLL", "USER32.DLL"}, sorted(dlls)
    # the wrong value: a static OPENGL32 import would load the system's GL instead of the
    # MiniGL named on the command line; a C runtime is not on a bare Windows 98 box
    assert "OPENGL32.DLL" not in dlls and "MSVCRT.DLL" not in dlls and "GDI32.DLL" not in dlls
    wide = [n for names in info["imports"].values() for n in names if re.search(r"[a-z]W$", n)]
    assert not wide, "Unicode imports, which Windows 98 lacks: %s" % wide
    k32 = [v for k, v in info["imports"].items() if k.upper() == "KERNEL32.DLL"][0]
    assert {"LoadLibraryA", "GetProcAddress"} <= set(k32)


def test_the_exe_is_a_windows_4_gui_program(built):
    info = pe_info(built["exe"].read_bytes())
    assert info["machine"] == 0x14C
    assert info["subsystem"] == 2, "not a GUI program"
    # Windows 98's loader takes 4.x; binutils' newer default (6.0) is Vista and later
    assert info["subsys_version"][0] == 4


def test_the_exe_has_no_instruction_a_p54c_lacks(built):
    r = subprocess.run([MINGW_OBJDUMP, "-d", "--no-show-raw-insn", str(built["exe"])],
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count("\n") > 1000, "objdump read nothing"
    bad = re.findall(r"^.*\b(?:cmov\w*|fcomi\w*|fucomi\w*|sysenter|ud2)\b.*$|^.*%(?:xmm|mm)\d.*$",
                     r.stdout, re.M)
    assert not bad, "\n".join(bad[:20])


def test_the_build_writes_nothing_into_the_source_tree(built):
    assert built["after"] == built["before"]
    assert not any(f.endswith((".o", ".exe", ".full")) for f in built["after"])


# ---------------------------------------------------------------------------------------------
# opt-in: the probe under Wine

RUN_SH = r"""#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
run() { name=$1; shift; timeout 600 wine mglprobe.exe "$@"; echo "$name rc=$?"; }
run default @DLL@ -o 'Z:\w\a'
run list @DLL@ -o 'Z:\w\e' -list
run nodll nosuch.dll -o 'Z:\w\f'
tail -3 /tmp/xvfb.log
"""


# glReadPixels formats and types the probe reads with: components, and bytes per component
READ_COMPS = {0x1903: 1, 0x1904: 1, 0x1905: 1, 0x1906: 1, 0x1907: 3, 0x1908: 4, 0x1909: 1,
              0x190A: 2, 0x1902: 1, 0x80E0: 3, 0x80E1: 4}
READ_SIZE = {0x1400: 1, 0x1401: 1, 0x1402: 2, 0x1403: 2, 0x1404: 4, 0x1405: 4, 0x1406: 4}


def read_layout(r):
    """(rowbytes, stride, need) of a px or dump record, from OpenGL 1.1's pack rules"""
    x, y, w, h = r["rect"]
    fmt, typ, align = r.val("fmt"), r.val("type"), r.val("align")
    assert fmt in READ_COMPS and typ in READ_SIZE, "a read format this test does not know: %s" % (
        pf.format_line(r))
    rowbytes = w * READ_COMPS[fmt] * READ_SIZE[typ]
    stride = -(-rowbytes // align) * align
    return rowbytes, stride, (stride * (h - 1) + rowbytes if h else 0)


def check_results(path, reference):
    data = path.read_bytes()
    res = pf.parse_results(data)
    assert reformat(res) == data and res.tail == b"", "the results file does not round-trip"
    assert b"BADFMT" not in data
    assert res.done is not None and res.done.val("rc") == 0
    rows = case_rows()
    assert [str(r.one("id")) for r in res.by_tag("casedef")] == [r["id"] for r in rows]
    assert [r.val("n") for r in res.by_tag("casedef")] == list(range(1, len(rows) + 1))
    skipped = {str(r.one("id")): str(r.one("why")) for r in res.by_tag("skipped")}
    assert res.order == [r["id"] for r in rows if not r["risky"]]
    for n, row in enumerate(rows, 1):
        if row["risky"]:
            assert skipped.get(row["id"]) == "risky"
            continue
        run = res.cases[row["id"]]
        assert run.records[0].val("n") == n
        assert run.end is not None and run.records[-1].tag == "endcase", row["id"]
        assert run.status in ("ok", "partial", "skip", "skip-m1"), (row["id"], run.status)
        assert run.end.val("outside") == 0, "case %s looked up pixels outside its reads" % row["id"]
        for d in run.by_tag("dump"):
            f = str(d.one("file"))
            assert f != "none"
            raw = pf.read_raw(path.parent / f)
            assert raw.md5 == d.one("md5").digits and raw.case == row["id"]
            for k in ("rect", "fmt", "type", "align", "need", "frame", "label"):
                assert raw.header[k] == d[k], (f, k)
        for p in run.by_tag("px") + run.by_tag("dump"):
            # the probe's own arithmetic, whatever the DLL: need = stride*(h-1) + rowbytes
            assert read_layout(p)[2] == p.val("need"), pf.format_line(p)
        for p in run.by_tag("px"):
            assert len(p.val("v")) == p.val("need")
            assert len(p.val("wm")) == (p.val("need") + 7) // 8
    if not reference:
        return res
    # Wine's opengl32 over llvmpipe: an 8-bit frame buffer that does what OpenGL 1.1 says
    nonok = {cid for cid in res.order if res.cases[cid].status != "ok"}
    assert nonok <= {"texunit_off", "pal_tex"}, nonok  # no SGIS, no paletted textures
    for cid in nonok:
        assert res.cases[cid].by_tag("skip"), cid
    for r in res.by_tag("px") + res.by_tag("dump"):
        # OpenGL 1.1 writes every pixel byte and leaves the row padding alone: bytes counts the
        # pixel bytes, not need (a padded 3x2 RGB read at alignment 4 is 18 of 21)
        rowbytes, stride, need = read_layout(r)
        assert r.val("over") == 0 and r.val("err") == 0, pf.format_line(r)
        assert r.val("bytes") == r["rect"][3] * rowbytes, pf.format_line(r)
        if r.tag == "px":
            wm = r.val("wm")
            written = [(wm[i >> 3] >> (i & 7)) & 1 for i in range(need)]
            assert written == [int(i % stride < rowbytes) for i in range(need)], pf.format_line(r)
    color = res.cases["color"]
    rows_k = [r for r in color.res(sub="k") if str(r.one("ch")) in ("r", "g", "b")]
    assert len(rows_k) >= 24
    for r in rows_k:  # k reads back as k: the right row, column and channel
        assert r.val("v") == bytes(range(256)) and r.val("others") == 0, format(r)
    cells = res.cases["blend"].by_tag("res")
    cells = [r for r in cells if "want_ad1" in r]
    assert len(cells) == 144
    for r in cells:
        v, w = r.val("v"), r.val("want_ad1")
        assert len(v) == len(w) and max(abs(a - b) for a, b in zip(v, w)) <= 1, format(r)
    fog = [r for r in res.cases["fog"].by_tag("res") if "want" in r]
    assert len(fog) >= 12
    for r in fog:
        assert r.val("v") == r.val("want"), format(r)
    return res


def test_under_wine(built, tmp_path):
    if os.environ.get("MGLPROBE_WINE") != "1":
        pytest.skip("MGLPROBE_WINE=1 not set - mglprobe NOT run under Wine (opt-in: about two "
                    "minutes in docker image %s)" % WINE_IMAGE)
    docker = shutil.which("docker")
    if not docker or subprocess.run([docker, "image", "inspect", WINE_IMAGE],
                                    capture_output=True).returncode:
        pytest.skip("docker or the image %s absent - mglprobe NOT run under Wine" % WINE_IMAGE)
    work = tmp_path / "w"
    work.mkdir()
    shutil.copy(built["exe"], work / "mglprobe.exe")
    other = os.environ.get("MGLPROBE_DLL")
    if other:
        shutil.copy(other, work / Path(other).name)
        dll, reference = Path(other).name, False
    else:
        dll, reference = "opengl32.dll", True
    (work / "run.sh").write_text(RUN_SH.replace("@DLL@", dll))
    (work / "run.sh").chmod(0o755)
    name = "mglprobe-test-%d-%s" % (os.getpid(), uuid.uuid4().hex[:8])
    cmd = [docker, "run", "--rm", "--init", "--network", "none", "--name", name,
           "--user", "%d:%d" % (os.getuid(), os.getgid()), "-v", "%s:/w" % work, WINE_IMAGE,
           "/w/run.sh"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
    except subprocess.TimeoutExpired:
        subprocess.run([docker, "rm", "-f", name], capture_output=True)  # ours, by name
        pytest.fail("the Wine run did not finish in 25 minutes")
    rcs = dict(re.findall(r"^(\w+) rc=(\d+)$", r.stdout, re.M))
    assert rcs.get("default") == "0", r.stdout + r.stderr
    check_results(work / "a.txt", reference)
    calls = (work / "a_calls.txt").read_bytes()
    lines = calls.split(b"\r\n")
    assert lines.pop() == b"" and len(lines) > 1000
    for raw in lines:
        assert pf.format_line(pf.parse_line(raw)).encode("ascii") == raw
    assert b"BADFMT" not in calls
    # -list: the case table and nothing run
    assert rcs.get("list") == "0"
    lst = pf.parse_results(work / "e.txt")
    assert len(lst.by_tag("casedef")) == 32 and not lst.cases and lst.done.val("listed") == 1
    # a DLL that is not there: exit 10, said in the file
    assert rcs.get("nodll") == "10"
    f = pf.parse_results(work / "f.txt")
    err = f.by_tag("err")[0]
    assert err.val("what") == "loadlibrary" and err.val("name") == "nosuch.dll"
    assert err.val("gle") == 126 and f.done.val("rc") == 10 and not f.cases
