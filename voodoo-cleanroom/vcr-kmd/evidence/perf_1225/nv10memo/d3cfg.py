#!/usr/bin/env python3
r"""d3cfg.py - DOOM 3's archived r_renderer and r_skipSpecular on .124, read before the NV10 memo step and
put back after it, and DOOM 3's CD key checked as the step puts the box back (clean-room lane, ICD
0.1.111-nv10memo, 2026-12-25; perf_1225/icd0108s6/d3cfg.py unchanged but for these names: every cell of this
step states r_renderer nv10 and r_skipSpecular 0, both archived at a clean quit).

    python3 d3cfg.py get  [--cvar C] [--host 192.168.1.124]  prints "<C>: <value>", "<C>: absent"
                                                              (no seta line) or "<C>: nofile"
    python3 d3cfg.py put <value|absent|nofile> [--cvar C] [--host ...]
                                                              makes the seta <C> line say that again
    python3 d3cfg.py key  [--host ...]                        base\doomkey checked against the library's
                                                              copy and put back from it when not intact
    python3 d3cfg.py --selftest                               the line edit, the get verdict and the key's
                                                              exit status, on samples; no box
    C is r_renderer (the default) or r_skipSpecular; no other cvar is touched.

Why. id Tech 4 writes every CVAR_ARCHIVE cvar to base\DoomConfig.cfg at a clean quit, and r_renderer is
one: arm C's `+set r_renderer nv10` (and A's and B's `arb`) would stay in the box's config after the
step. r_skipSpecular is taken to be one too (id's GPL source flags it CVAR_ARCHIVE; retail 1.3's flags
are not read here [I]): arm E's `+set r_skipSpecular 1` would otherwise black DOOM 3's specular for
every later run on the box, so the step reads and puts back both. A stale "nv10" is harmless on an ICD without the extension (DOOM 3 falls back to "best"), but the
step puts the box back as it found it. Only the one line is touched: `seta r_renderer "<value>"`. Every
other byte of the file is kept, line endings included, and nothing of the file is printed or saved
here - it holds com_guid, which the engine derives from the CD key.

`get` prints "nofile" only when the file is really not there: v56k_bench's Box.download answers None
for ANY refusal of the DOWNLOAD (a sharing violation, access denied), not only for a missing file, so
a None is "nofile" only when a DIRLIST of base\ answers with DOOM 3's .pk4 files and no DoomConfig.cfg
(compared case-insensitively). A file that is listed but could not be read, or a folder that could not
be listed, is exit 1 - and run_step.sh stops before any piece, because a value it cannot read is one
it cannot put back.

`put` refuses while DOOM3.exe runs (the engine rewrites the file as it quits), uploads only when the
line differs, and reads the file back: exit 0 only when the box's file is exactly the bytes meant.
"nofile" (the file was absent when the step started) changes nothing: it is said, and exit 0.

`key` is v56k_bench's own Doom3.ensure_key - the check the bench makes before every DOOM 3 launch,
after the close and after the cell: the library's copy is put back (FILECOPY on the box, read back)
when base\doomkey is missing, empty or another key. It never prints or keeps the key: what it says is
sizes, key-line lengths and match / no match. run_step.sh's put-back runs it once no DOOM 3 runs,
because a CANCELLED bench (SIGINT) neither closes its game nor checks the key afterwards. Exit 0 when
the key is intact or was put back, 1 when it could not be put back.
Exit 1 on a refusal or a failed read or read-back, 2 when the agent did not answer.
"""
import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))

BASE = r"C:\Games\Doom3\base"
CFG_NAME = "DoomConfig.cfg"
CFG = BASE + "\\" + CFG_NAME
IMAGE = "doom3.exe"
CVARS = ("r_renderer", "r_skipSpecular")
VALUE_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")


def line_re(name):
    """the seta line of one cvar (the engine ignores case in a cvar name)"""
    assert name in CVARS, name
    return re.compile(rb'(?im)^[ \t]*seta[ \t]+' + re.escape(name.encode()) + rb'[ \t]+"([^"\r\n]*)"[ \t]*(\r?\n|$)')


LINE_RE = line_re("r_renderer")


def read_value(data, name="r_renderer"):
    """'nofile' (None), 'absent' (no seta line for the cvar), or the line's value"""
    if data is None:
        return "nofile"
    m = None
    for m in line_re(name).finditer(data):
        pass
    return m.group(1).decode("ascii", "replace") if m else "absent"


def line_ending(data):
    crlf, lf = data.count(b"\r\n"), data.count(b"\n")
    return b"\r\n" if crlf and crlf * 2 >= lf else b"\n"


def edited(data, want, name="r_renderer"):
    """the file's bytes with the cvar's line saying `want` ('absent': no such line); every other byte
    as it was. More than one line (the engine writes one) - every one of them is set."""
    rx, nm = line_re(name), name.encode()
    if want == "absent":
        return rx.sub(b"", data)
    val = want.encode("ascii")
    if rx.search(data):
        return rx.sub(lambda m: b"seta " + nm + b' "' + val + b'"' + m.group(2), data)
    eol = line_ending(data)
    sep = b"" if (not data or data.endswith(b"\n")) else eol
    return data + sep + b"seta " + nm + b' "' + val + b'"' + eol


def get_verdict(data, names, name="r_renderer"):
    r"""(value, None) - what `get` prints after "r_renderer: " - or (None, why) when the value is not
    known. `data`: DOWNLOAD's bytes (None = no bytes); `names`: the listing of base\ (None = not listed).
    No bytes is "nofile" only when base\ was listed with DOOM 3's .pk4 files in it (the agent's DIRLIST
    answers an empty list, not an error, for a folder it cannot open) and no DoomConfig.cfg."""
    if data is not None:
        return read_value(data, name), None
    if names is None:
        return None, f"{CFG} gave no bytes and {BASE} could not be listed"
    low = {(n or "").lower() for n in names}
    if CFG_NAME.lower() in low:
        return None, f"{CFG} is listed in {BASE} but could not be read (DOWNLOAD refused it)"
    if not any(n.endswith(".pk4") for n in low):
        return None, (f"{CFG} gave no bytes and {BASE} listed no .pk4 file ({len(low)} name(s)) - "
                      f"not DOOM 3's base folder as listed, so an absent {CFG_NAME} is not shown")
    return "nofile", None


def key_rc(state):
    """run_step.sh's exit status for Doom3.ensure_key's state: the key intact or put back = 0"""
    return 0 if state in ("intact", "put-back") else 1


async def running(box):
    st, out = await box.cmd("PROCLIST")
    procs = json.loads(out)
    procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
    return sorted({(p.get("name") or "").lower() for p in procs} & {IMAGE})


async def names_in(box, folder):
    """the names in a box folder (DIRLIST), or None when the agent refused or gave no list"""
    st, out = await box.cmd(f"DIRLIST {folder}")
    try:
        items = json.loads(out or "[]")
    except ValueError:
        return None
    if st != 0 or not isinstance(items, list):
        return None
    return [it.get("name") or "" for it in items if isinstance(it, dict)]


async def get(a, box=None):
    if box is None:
        from v56k_bench import Box
        box = Box(a.host)
    data = await box.download(CFG)
    names = await names_in(box, BASE) if data is None else None
    cv = getattr(a, "cvar", None) or "r_renderer"
    value, why = get_verdict(data, names, cv)
    if why:
        print(f"!!! {why} - {cv} is NOT known, so it could not be put back")
        return 1
    print(f"{cv}: {value}")
    if data is not None:
        print(f"  ({CFG}: {len(data)} bytes; nothing of it is printed or kept)")
    else:
        print(f"  ({BASE} listed {len(names or ())} name(s), DOOM 3's .pk4 files among them, and no {CFG_NAME})")
    return 0


async def key(a):
    import v56k_bench as vb
    state, said, by_shape = await vb.Doom3().ensure_key(vb.Box(a.host), "AT THE NV10 MEMO STEP'S PUT-BACK (0.1.111-nv10memo)")
    print(f"CD key: {state} - {said}" + (f" (judged by its shape only: {by_shape})" if by_shape else ""))
    if key_rc(state):
        print("!!! base\\doomkey is NOT intact and the library's copy could not be put back - a DOOM 3 bench "
              "cell checks it again before its launch and refuses one it cannot fix")
    return key_rc(state)


async def put(a):
    from v56k_bench import Box
    want, cv = a.value, a.cvar
    if want == "nofile":
        print(f"{CFG} was absent when the step started: left as it is now (nothing to put back)")
        return 0
    if want != "absent" and not VALUE_RE.match(want):
        print(f"!!! {want!r} is not a value for {cv}")
        return 1
    box = Box(a.host)
    if await running(box):
        print(f"!!! DOOM3.exe is running - {CFG} is not touched (the engine rewrites it as it quits)")
        return 1
    data = await box.download(CFG)
    if data is None:
        print(f"!!! {CFG} is not on the box (or not readable) - nothing put back")
        return 1
    have = read_value(data, cv)
    if have == want:
        print(f"{cv}: {have} - already as found, not written")
        return 0
    new = edited(data, want, cv)
    await box.upload(CFG, new)
    back = await box.download(CFG)
    if back != new:
        print(f"!!! {CFG}: the read-back is not the bytes written ({cv} reads {read_value(back, cv)})")
        return 1
    print(f"{cv}: {have} -> {read_value(back, cv)} (put back; {len(data)} -> {len(back)} bytes, read back)")
    return 0


def selftest():
    bad = []

    def check(what, got, want):
        if got != want:
            bad.append(f"{what}: {got!r}, want {want!r}")

    guid = b'seta com_guid "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"'
    lf = b'unbindall\nbind "TAB" "_impulse19"\n' + guid + b'\nseta r_renderer "best"\nseta r_mode "3"\n'
    crlf = lf.replace(b"\n", b"\r\n")
    for name, src, eol in (("LF", lf, b"\n"), ("CRLF", crlf, b"\r\n")):
        check(f"{name} read", read_value(src), "best")
        for v in ("nv10", "arb", "best"):
            out = edited(src, v)
            check(f"{name} -> {v}: value", read_value(out), v)
            check(f"{name} -> {v}: the rest kept", out.replace(b'"' + v.encode() + b'"', b'"best"'), src)
        gone = edited(src, "absent")
        check(f"{name} -> absent: value", read_value(gone), "absent")
        check(f"{name} -> absent: only the line gone", gone, src.replace(b'seta r_renderer "best"' + eol, b""))
        back = edited(gone, "best")
        check(f"{name} absent -> best: value", read_value(back), "best")
        check(f"{name} absent -> best: the file's own line ending", back.endswith(b'seta r_renderer "best"' + eol), True)
        check(f"{name} absent -> best: everything else kept", back.startswith(gone), True)
        check(f"{name}: com_guid untouched", guid in edited(src, "nv10"), True)
    check("no file", read_value(None), "nofile")
    check("no final newline: appended on a line of its own", edited(b'seta r_mode "3"', "arb"),
          b'seta r_mode "3"\nseta r_renderer "arb"\n')
    check("an empty file", edited(b"", "arb"), b'seta r_renderer "arb"\n')
    check("another cvar of the same prefix is not it", read_value(b'seta r_rendererX "nv10"\n'), "absent")
    check("the last of two lines is what the engine applies", read_value(b'seta r_renderer "arb"\nseta r_renderer "nv10"\n'), "nv10")
    check("both of two lines are set", edited(b'seta r_renderer "arb"\nseta r_renderer "nv10"\n', "best"),
          b'seta r_renderer "best"\nseta r_renderer "best"\n')
    check("a value name is checked", bool(VALUE_RE.match('nv10" +set x "')), False)
    # get: a DOWNLOAD that gave no bytes is "nofile" only when base\ is listed with no DoomConfig.cfg in it
    paks = ["pak000.pk4", "pak001.pk4", "gamex86.dll", "screenshots"]
    check("get: bytes -> their value", get_verdict(lf, None), ("best", None))
    check("get: bytes with no line -> absent", get_verdict(b'seta r_mode "3"\n', None), ("absent", None))
    check("get: no bytes, listed without the file -> nofile", get_verdict(None, paks), ("nofile", None))
    check("get: no bytes, listed WITH the file -> not known (a read that failed)",
          get_verdict(None, paks + ["DoomConfig.cfg"])[0], None)
    check("get: no bytes, listed with the file in another case -> not known",
          get_verdict(None, paks + ["DOOMCONFIG.CFG"])[0], None)
    check("get: no bytes, base\\ not listed -> not known", get_verdict(None, None)[0], None)
    check("get: no bytes, an empty listing (DIRLIST's answer for a folder it cannot open) -> not known",
          get_verdict(None, [])[0], None)
    check("get: no bytes, a listing with no .pk4 -> not known", get_verdict(None, ["readme.txt"])[0], None)
    check("get: a refusal says why", bool(get_verdict(None, paks + ["DoomConfig.cfg"])[1]), True)
    # get, the whole command against a simulated agent: DOWNLOAD's None for a file that IS there (a
    # refused read) must not pass for an absent file; DIRLIST answers the agent's JSON list
    class FakeBox:
        def __init__(self, files, listing, list_status=0):
            self.files, self.listing, self.list_status, self.sent = files, listing, list_status, []

        async def download(self, path):
            self.sent.append("DOWNLOAD " + path)
            return self.files.get(path.lower())

        async def cmd(self, command, timeout=60.0):
            self.sent.append(command)
            if command == f"DIRLIST {BASE}":
                return self.list_status, json.dumps([{"name": n, "is_dir": False, "size": 1} for n in self.listing])
            return 1, "ERR unknown"

    def run_get(box, cvar=None):
        import contextlib
        import io
        import types
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = asyncio.run(get(types.SimpleNamespace(cvar=cvar), box))
        return rc, buf.getvalue()

    # run_step.sh takes the value from the line `r_renderer: <name>` (sed '^r_renderer: \([A-Za-z0-9_]*\)$')
    taken = lambda out: re.findall(r"(?m)^r_renderer: ([A-Za-z0-9_]*)$", out)  # noqa: E731
    box = FakeBox({CFG.lower(): crlf}, paks)
    rc, out = run_get(box)
    check("get cmd: a readable file -> exit 0, its value", (rc, taken(out)), (0, ["best"]))
    check("get cmd: a readable file is not listed", [s for s in box.sent if s.startswith("DIRLIST")], [])
    check("get cmd: nothing of the file printed", "com_guid" not in out and "AAAA" not in out, True)
    for what, box in (("listed but not readable", FakeBox({}, paks + ["DoomConfig.cfg"])),
                      ("an empty listing", FakeBox({}, [])),
                      ("DIRLIST refused", FakeBox({}, paks, list_status=1))):
        rc, out = run_get(box)
        check(f"get cmd: {what} -> exit 1 and no value for run_step.sh to take", (rc, taken(out)), (1, []))
    rc, out = run_get(FakeBox({}, paks))
    check("get cmd: really absent -> exit 0, nofile", (rc, taken(out)), (0, ["nofile"]))
    # r_skipSpecular, the step's second archived cvar: its own line only, r_renderer's untouched
    sk = lf.replace(b'seta r_mode "3"\n', b'seta r_skipSpecular "0"\nseta r_mode "3"\n')
    check("skip: read", read_value(sk, "r_skipSpecular"), "0")
    check("skip: r_renderer still read", read_value(sk), "best")
    check("skip -> 1: value", read_value(edited(sk, "1", "r_skipSpecular"), "r_skipSpecular"), "1")
    check("skip -> 1: only its line changed", edited(sk, "1", "r_skipSpecular"),
          sk.replace(b'seta r_skipSpecular "0"', b'seta r_skipSpecular "1"'))
    check("skip -> absent: only its line gone", edited(sk, "absent", "r_skipSpecular"), lf)
    check("skip absent -> 0 on a file without it: appended", edited(lf, "0", "r_skipSpecular"),
          lf + b'seta r_skipSpecular "0"\n')
    check("skip: the renderer edit leaves it", read_value(edited(sk, "nv10"), "r_skipSpecular"), "0")
    check("skip: the cvar name's case is the engine's (ignored)",
          read_value(b'seta R_SKIPSPECULAR "1"\n', "r_skipSpecular"), "1")
    try:
        line_re("com_guid")
        bad.append("line_re accepted com_guid: only r_renderer and r_skipSpecular may be touched")
    except AssertionError:
        pass
    rc, out = run_get(FakeBox({CFG.lower(): sk}, paks), cvar="r_skipSpecular")
    check("get cmd --cvar r_skipSpecular: exit 0, its value", (rc, re.findall(r"(?m)^r_skipSpecular: (\w*)$", out)),
          (0, ["0"]))
    # key: the step's exit status for each of Doom3.ensure_key's states
    for st, rc in (("intact", 0), ("put-back", 0), ("failed", 1), ("", 1), (None, 1)):
        check(f"key: state {st!r} -> exit {rc}", key_rc(st), rc)
    for b_ in bad:
        print(f"!!! {b_}")
    print(f"SELFTEST {'ok' if not bad else 'FAILED'} ({len(bad)} problem(s))")
    return 1 if bad else 0


def main():
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("get", "put", "key"))
    ap.add_argument("value", nargs="?")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--cvar", choices=CVARS, default="r_renderer")
    a = ap.parse_args()
    if a.what == "put" and not a.value:
        ap.error("put needs a value (a renderer name or 0/1, absent or nofile)")
    if a.what == "key" and a.cvar != "r_renderer":
        ap.error("key takes no --cvar")
    if a.what != "put" and a.value:
        ap.error(f"{a.what} takes no value")
    try:
        return asyncio.run({"get": get, "put": put, "key": key}[a.what](a))
    except (OSError, asyncio.TimeoutError, TimeoutError) as e:
        print(f"!!! the agent did not answer ({type(e).__name__}: {e})")
        return 2
    except Exception as e:                      # noqa: BLE001 - said, and a failure
        print(f"!!! {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
