#!/usr/bin/env python3
r"""pagereads.py - XP's cumulative hard page-read counter on .124, read around one gate cell
(ICD 0.1.106 gate, clean-room lane, 2026-12-23). REPORTED ONLY: nothing here decides the gate.

Why. .124 has 255 MB of RAM and DOOM 3 asks for 384 MB. retro-3dfx FINDINGS 2026-12-22 23:40
suspects that DOOM 3's heap lives largely in the page file and that its ~10 s exit is that heap
being freed. The test it names is this counter, read before and after a DOOM 3 cell, against a
Quake III cell. Win32_PerfRawData_PerfOS_Memory.PageReadsPersec is the RAW counter: the number of
hard page-read operations since boot, not a rate.

    pagereads.py --out <csv> --step <round>/<piece> --when before|after [--host 192.168.1.124]
    pagereads.py --out <csv> --calib <label> [--host ...]
    pagereads.py --selftest          (no network: the parser and the row writer)

One read = ONE short EXEC of exactly
    wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec
through v56k_bench.Box (one connection per command, closed gracefully). The value goes to <csv>
(utc, step, when, value, note); a read that fails writes its row with no value and a note. The
exit is 0 either way (a failed read must never stop the gate); 1 only for a usage error or a
selftest failure.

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
READ = "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec"
KILL_WMI = 'cmd /c taskkill /f /im "wmiprvse.exe"'      # v56k_bench.quiesce, word for word
FIELDS = ("utc", "step", "when", "value", "note")


def parse(out):
    """The counter from wmic's answer: the first whole number after the PageReadsPersec header,
    alone on its line. None when there is none (an error, an empty answer)."""
    if not out:
        return None
    text = out.replace("\x00", "")
    m = re.search(r"PageReadsPersec\s*[\r\n]+\s*(\d+)\s*(?:[\r\n]|$)", text)
    return int(m.group(1)) if m else None


def write_row(path, step, when, value, note=""):
    path = Path(path)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        w.writerow({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step,
                    "when": when, "value": "" if value is None else value, "note": note[:160]})


class AgentBox:
    """The box through v56k_bench.Box (as games_gone.py): one short connection per command."""

    def __init__(self, host):
        sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts" / "benchmarks"))
        from v56k_bench import Box
        self.b = Box(host)

    async def exec_(self, cmdline):
        return await self.b.exec_(cmdline, timeout=60)


async def read_one(box, out, step, when):
    try:
        ans = await box.exec_(READ)
    except Exception as e:                              # noqa: BLE001 - reported, never fatal
        write_row(out, step, when, None, f"no answer: {type(e).__name__}: {str(e)[:100]}")
        print(f"pagereads {step} {when}: NO ANSWER ({type(e).__name__})")
        return None
    v = parse(ans)
    write_row(out, step, when, v, "" if v is not None else "no number in: " + " ".join((ans or "").split())[:120])
    print(f"pagereads {step} {when}: {v if v is not None else 'NO NUMBER'}")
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
    cases = [("PageReadsPersec  \r\r\n123456           \r\r\n\r\r\n", 123456),
             ("PageReadsPersec\n42\n", 42),
             ("P\x00a\x00g\x00e\x00R\x00e\x00a\x00d\x00s\x00P\x00e\x00r\x00s\x00e\x00c\x00\r\x00\n\x007\x00\r\x00\n\x00", 7),
             ("ERROR:\r\nDescription = Invalid class\r\n", None), ("", None), (None, None),
             ("PageReadsPersec\r\n\r\n", None), ("PageReadsPersec\r\n12ab\r\n", None),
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
        fb = FakeBox(["PageReadsPersec\r\n100\r\n", TimeoutError("late"), "PageReadsPersec\r\n130\r\n",
                      "PageReadsPersec\r\n131\r\n", "PageReadsPersec\r\n140\r\n", "junk"])
        asyncio.run(calib(fb, out, "t"))
        asyncio.run(read_one(fb, out, "d3_b/d3_b1", "before"))
        asyncio.run(read_one(fb, out, "d3_b/d3_b1", "after"))
        rows = list(csv.DictReader(out.open()))
        got = [(r["step"], r["when"], r["value"]) for r in rows]
        want = [("calib/t", "calib_1", "100"), ("calib/t", "calib_2", "130"), ("calib/t", "calib_3", "131"),
                ("d3_b/d3_b1", "before", "140"), ("d3_b/d3_b1", "after", "")]
        if got != want:
            bad.append(f"rows {got}, want {want}")
        if fb.sent != [READ, KILL_WMI, READ, READ, READ, READ]:
            bad.append(f"commands {fb.sent}")
        if not rows[-1]["note"].startswith("no number in: junk"):
            bad.append(f"a failed read's note: {rows[-1]['note']!r}")
        if rows[1]["note"]:
            bad.append("a timed-out kill must not write a row of its own")
    if READ != "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec" or "/f" not in KILL_WMI:
        bad.append("the read or the kill is not the one the README names")
    for b in bad:
        print(f"SELFTEST FAIL: {b}")
    print("SELFTEST ok: the parser, the rows, the calibration order" if not bad else "SELFTEST FAILED")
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
