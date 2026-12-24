#!/usr/bin/env python3
r"""pagereads.py - XP's cumulative paging counters on .124, read around one gate cell (ICD 0.1.106
gate, clean-room lane, 2026-12-23; copied unchanged but for this note into perf_1223/icd0106pgo for the
PGO step's gate, which reads them around the same cells). REPORTED ONLY: nothing here decides the gate.

Why. .124 has 255 MB of RAM and DOOM 3 asks for 384 MB. retro-3dfx FINDINGS 2026-12-22 23:40
suspects that DOOM 3's heap lives largely in the page file and that its ~10 s exit is that heap
being freed. The test it names is a page counter read before and after a DOOM 3 cell, against a
Quake III cell. Win32_PerfRawData_PerfOS_Memory holds the RAW counters - totals since boot, not
rates:
  PageReadsPersec    hard-fault READ operations: the page file, but also the file cache, mapped files
                     and images (an exe, its DLLs, a game's data files) and WMI's own start. So a
                     game that loads its data reads pages with no memory pressure at all.
  PagesInputPersec   the pages those reads brought in.
  PageWritesPersec   WRITE operations of changed pages to disk to free memory: to the page file, or
                     to a mapped file that was changed.
  PagesOutputPersec  the pages those writes took out.
The writes and pages out are the pressure signal: near zero while there is memory to spare.

    pagereads.py --out <csv> --step <round>/<piece> --when before|after [--host 192.168.1.124]
    pagereads.py --out <csv> --calib <label> [--host ...]
    pagereads.py --selftest          (no network: the parser and the row writer)

One read = ONE short EXEC of exactly
    wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec,PageWritesPersec,PagesInputPersec,PagesOutputPersec /value
through v56k_bench.Box (one connection per command, closed gracefully). If its answer holds no
PageReadsPersec, the single-counter read (`... get PageReadsPersec`) is tried once, and the row says
so. The values go to <csv> (utc, step, when, value = page reads, writes, pages_in, pages_out, note); a
read that fails writes its row with no value and a note. The exit is 0 either way (a failed read must
never stop the gate); 1 only for a usage error or a selftest failure.

Two things to keep in mind when reading the numbers:
  * The bench's quiesce kills wmiprvse.exe (`taskkill /f /im "wmiprvse.exe"`) before every cell.
    So an "after" read always starts WMI again, and its own page reads are counted in the cell's
    delta. A "before" read may find WMI running (an "after" read just started it) or not.
  * --calib measures what a read costs: a read, then the quiesce's own wmiprvse kill and a read
    (a read that has to start WMI, like every "after" read), then a read with WMI running.
    calib_2 - calib_1 is the cost of a read that starts WMI; calib_3 - calib_2 of one that does not.
    g106sum.py subtracts nothing: it prints the deltas and the calibration side by side.
"""
import argparse
import asyncio
import csv
import re
import sys
import time
from pathlib import Path

HOST = "192.168.1.124"
COUNTERS = (("value", "PageReadsPersec"), ("writes", "PageWritesPersec"), ("pages_in", "PagesInputPersec"),
            ("pages_out", "PagesOutputPersec"))
READ = ("wmic path Win32_PerfRawData_PerfOS_Memory get "
        + ",".join(name for _, name in COUNTERS) + " /value")
READ_ONE = "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec"     # the fallback
KILL_WMI = 'cmd /c taskkill /f /im "wmiprvse.exe"'      # v56k_bench.quiesce, word for word
FIELDS = ("utc", "step", "when") + tuple(k for k, _ in COUNTERS) + ("note",)


def parse(out):
    """The counters from wmic's /value answer ("Name=123" lines) or from the single-counter table
    answer (the PageReadsPersec header, then the number alone on its line): {field: int or None}, or
    None when there is no page-read count (an error, an empty answer)."""
    if not out:
        return None
    text = out.replace("\x00", "")
    vals = {}
    for k, name in COUNTERS:
        m = re.search(rf"(?m)^\s*{name}=(\d+)\s*$", text)
        vals[k] = int(m.group(1)) if m else None
    if vals["value"] is None:
        m = re.search(r"PageReadsPersec\s*[\r\n]+\s*(\d+)\s*(?:[\r\n]|$)", text)
        vals["value"] = int(m.group(1)) if m else None
    return vals if vals["value"] is not None else None


def write_row(path, step, when, vals, note=""):
    path = Path(path)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        row = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "when": when,
               "note": note[:160]}
        row.update({k: "" if (vals or {}).get(k) is None else vals[k] for k, _ in COUNTERS})
        w.writerow(row)


class AgentBox:
    """The box through v56k_bench.Box (as games_gone.py): one short connection per command."""

    def __init__(self, host):
        sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts" / "benchmarks"))
        from v56k_bench import Box
        self.b = Box(host)

    async def exec_(self, cmdline):
        return await self.b.exec_(cmdline, timeout=60)


async def read_one(box, out, step, when):
    note = ""
    try:
        ans = await box.exec_(READ)
        v = parse(ans)
        if v is None:                                   # the four-counter read gave no page reads
            note = "fallback (the four-counter read gave: " + " ".join((ans or "").split())[:60] + "); "
            ans = await box.exec_(READ_ONE)
            v = parse(ans)
    except Exception as e:                              # noqa: BLE001 - reported, never fatal
        write_row(out, step, when, None, f"{note}no answer: {type(e).__name__}: {str(e)[:100]}")
        print(f"pagereads {step} {when}: NO ANSWER ({type(e).__name__})")
        return None
    write_row(out, step, when, v, note + ("" if v is not None else "no number in: " + " ".join((ans or "").split())[:120]))
    print(f"pagereads {step} {when}: " + (", ".join(f"{k} {v[k]}" for k, _ in COUNTERS) if v else "NO NUMBER")
          + (" (fallback)" if note else ""))
    return v


async def calib(box, out, label):
    await read_one(box, out, f"calib/{label}", "calib_1")
    try:
        await box.exec_(KILL_WMI)
    except Exception as e:                              # noqa: BLE001
        print(f"pagereads calib/{label}: the wmiprvse kill got no answer ({type(e).__name__})")
    await read_one(box, out, f"calib/{label}", "calib_2")
    await read_one(box, out, f"calib/{label}", "calib_3")


def selftest():
    import tempfile
    bad = []
    four = "\r\r\n\r\r\nPageReadsPersec=123456\r\r\nPagesInputPersec=200000\r\r\nPagesOutputPersec=900\r\r\n" \
           "PageWritesPersec=31\r\r\n\r\r\n\r\r\n"
    cases = [(four, {"value": 123456, "writes": 31, "pages_in": 200000, "pages_out": 900}),
             ("\x00".join("PageReadsPersec=7\r\nPageWritesPersec=0\r\n") + "\x00",
              {"value": 7, "writes": 0, "pages_in": None, "pages_out": None}),
             ("PageReadsPersec  \r\r\n123456           \r\r\n\r\r\n",
              {"value": 123456, "writes": None, "pages_in": None, "pages_out": None}),
             ("PageReadsPersec\n42\n", {"value": 42, "writes": None, "pages_in": None, "pages_out": None}),
             ("P\x00a\x00g\x00e\x00R\x00e\x00a\x00d\x00s\x00P\x00e\x00r\x00s\x00e\x00c\x00\r\x00\n\x007\x00\r\x00\n\x00",
              {"value": 7, "writes": None, "pages_in": None, "pages_out": None}),
             ("ERROR:\r\nDescription = Invalid query\r\n", None), ("", None), (None, None),
             ("PageReadsPersec\r\n\r\n", None), ("PageReadsPersec\r\n12ab\r\n", None),
             ("PageReadsPersec=\r\nPageWritesPersec=5\r\n", None), ("PageReadsPersec=12ab\r\n", None),
             ("Node - X\r\nERROR: Code = 0x80041010\r\n", None)]
    for text, want in cases:
        got = parse(text)
        if got != want:
            bad.append(f"parse({text!r}) = {got}, want {want}")

    class FakeBox:
        def __init__(self, answers):
            self.answers, self.sent = list(answers), []

        async def exec_(self, cmdline):
            self.sent.append(cmdline)
            a = self.answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "pr.csv"
        v4 = lambda r, w, i, o: f"PageReadsPersec={r}\r\r\nPagesInputPersec={i}\r\r\nPagesOutputPersec={o}\r\r\nPageWritesPersec={w}\r\r\n"
        fb = FakeBox([v4(100, 5, 400, 10), TimeoutError("late"), v4(130, 5, 470, 10), v4(131, 5, 471, 10),
                      v4(140, 6, 500, 12),
                      "ERROR:\r\nDescription = Invalid query\r\n", "PageReadsPersec\r\n150\r\n",   # the fallback
                      "junk", "junk"])
        asyncio.run(calib(fb, out, "t"))
        asyncio.run(read_one(fb, out, "d3_b/d3_b1", "before"))
        asyncio.run(read_one(fb, out, "d3_b/d3_b1", "after"))
        asyncio.run(read_one(fb, out, "d3_b/d3_b2", "before"))
        rows = list(csv.DictReader(out.open()))
        if list(rows[0].keys()) != list(FIELDS):
            bad.append(f"columns {list(rows[0].keys())}")
        got = [(r["step"], r["when"], r["value"], r["writes"], r["pages_in"], r["pages_out"]) for r in rows]
        want = [("calib/t", "calib_1", "100", "5", "400", "10"), ("calib/t", "calib_2", "130", "5", "470", "10"),
                ("calib/t", "calib_3", "131", "5", "471", "10"), ("d3_b/d3_b1", "before", "140", "6", "500", "12"),
                ("d3_b/d3_b1", "after", "150", "", "", ""), ("d3_b/d3_b2", "before", "", "", "", "")]
        if got != want:
            bad.append(f"rows {got}, want {want}")
        if fb.sent != [READ, KILL_WMI, READ, READ, READ, READ, READ_ONE, READ, READ_ONE]:
            bad.append(f"commands {fb.sent}")
        if not rows[4]["note"].startswith("fallback (the four-counter read gave: ERROR:"):
            bad.append(f"a fallback read's note: {rows[4]['note']!r}")
        if "no number in: junk" not in rows[-1]["note"] or not rows[-1]["note"].startswith("fallback"):
            bad.append(f"a failed read's note: {rows[-1]['note']!r}")
        if rows[1]["note"]:
            bad.append("a timed-out kill must not write a row of its own")
    if (READ != "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec,PageWritesPersec,"
                "PagesInputPersec,PagesOutputPersec /value"
            or READ_ONE != "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec" or "/f" not in KILL_WMI):
        bad.append("the read or the kill is not the one the README names")
    for b in bad:
        print(f"SELFTEST FAIL: {b}")
    print("SELFTEST ok: the parser, the rows, the calibration order, the fallback" if not bad else "SELFTEST FAILED")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--step")
    ap.add_argument("--when", choices=("before", "after"))
    ap.add_argument("--calib")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.out or not (a.calib or (a.step and a.when)):
        ap.error("--out with --step and --when, or with --calib")
    box = AgentBox(a.host)
    if a.calib:
        asyncio.run(calib(box, a.out, a.calib))
    else:
        asyncio.run(read_one(box, a.out, a.step, a.when))
    return 0


if __name__ == "__main__":
    sys.exit(main())
