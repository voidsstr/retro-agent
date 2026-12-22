#!/usr/bin/env python3
r"""ovstep.py - the .124 chores run_overlap.sh does around its glidelab rows (2026-12-22).

    ovstep.py aa               print SSTH3_SLI_AA_CONFIGURATION in the display-class key
                               glidelab_run.py --cfg writes (exit 1 when it cannot be read)
    ovstep.py aa-ensure N      write N there only when it reads otherwise, then read it back
                               (exit 1 unless it reads N)
    ovstep.py stage SRC        upload SRC to C:\vcr\glidelab\g094i\glide3x.dll and read it
                               back (exit 1 unless the md5 matches)
    ovstep.py unstage          delete that file and list its folder to prove it is gone
                               (exit 1 if it is still there or the folder cannot be listed)
    ovstep.py rmlog            delete C:\vcr\glidelab\overlap.log before a row, and list the
                               folder to prove it is gone
    ovstep.py table LOG        the overlap RESULT in a glidelab_run.py log, as a table

Why rmlog: every overlap session logs to the same C:\vcr\glidelab\overlap.log, which
glidelab truncates only once it runs - so a session that never started would leave the
previous row's RESULT there for glidelab_run.py to read as its own. With the log gone first,
that session reads "no RESULT line", a failure.

Why aa-ensure: glidelab_run.py --cfg N writes the value for the session and puts it back only
after an AA configuration, so a cfg 0 row leaves 0 behind. The step's last row is cfg 5 (the
box's benchmark state), and this puts 5 back when a row failed before that one ran.

Every write is read back. Nothing here launches a program or switches a display mode.
"""
import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO / "voodoo-cleanroom" / "vcr-kmd" / "tools"))

import glidelab_run as gr  # noqa: E402  (its AA helpers, and v56k_bench's Box)

HOST = "192.168.1.124"
STAGE_DIR = r"C:\vcr\glidelab\g094i"
STAGED = STAGE_DIR + r"\glide3x.dll"
LAB_DIR = r"C:\vcr\glidelab"
LAB_LOG = LAB_DIR + r"\overlap.log"


async def aa_where(box):
    """(key, value | None, error | None): the value glidelab_run --cfg writes"""
    inst, _ = await gr.vb.find_display_instance(box)
    key = gr.vb.GLIDE_KEY_TMPL.format(inst=inst)
    val, err = await gr.read_aa_value(box, "HKLM", key)
    return key, val, err


async def aa(box):
    key, val, err = await aa_where(box)
    if err or val is None:
        print(f"!!! HKLM\\{key} {gr.AA_VALUE}: {err or 'absent'}", file=sys.stderr)
        return 1
    print(val)
    return 0


async def aa_ensure(box, want):
    key, val, err = await aa_where(box)
    if err:
        print(f"!!! HKLM\\{key} {gr.AA_VALUE} not read: {err}")
        return 1
    if val == str(want):
        print(f"AA: HKLM\\{key} {gr.AA_VALUE} = {val} - as wanted, nothing written")
        return 0
    ok, back = await gr.vb.apply_aa_config(box, key, want)
    print(f"AA: HKLM\\{key} {gr.AA_VALUE} was {val}, wrote {want}, reads back {back}"
          + ("" if ok else " - !!! NOT what was written"))
    return 0 if ok else 1


async def stage(box, src):
    data = Path(src).read_bytes()
    want = hashlib.md5(data).hexdigest()
    await box.text(f"MKDIR {STAGE_DIR}")
    await box.upload(STAGED, data)
    back = await box.download(STAGED)
    got = hashlib.md5(back).hexdigest() if back is not None else None
    print(f"staged {STAGED}: {got[:8] if got else 'unreadable'} "
          + ("ok" if got == want else f"!!! want {want[:8]}"))
    return 0 if got == want else 1


async def listing(box, folder):
    """{lower-case names} in folder, or None when the agent will not list it"""
    try:
        return {str(e.get("name", "")).lower()
                for e in json.loads(await box.text(f"DIRLIST {folder}"))}
    except (gr.vb.RetroProtocolError, ValueError, AttributeError):
        return None


async def remove(box, folder, name, note=""):
    """DELETE folder\\name, then prove it absent by listing the folder (or, when the folder
    cannot be listed, its parent without it): 0, or 1 when it is still there or nothing
    could be listed. An absent file's DELETE error is no failure."""
    path = folder + "\\" + name
    try:
        await box.text(f"DELETE {path}")
    except gr.vb.RetroProtocolError as e:      # absent already, or refused: the listing says
        print(f"DELETE {path}: {e}")
    names = await listing(box, folder)
    if names is None:
        parent, _, leaf = folder.rpartition("\\")
        up = await listing(box, parent)
        if up is not None and leaf.lower() not in up:
            print(f"{path}: absent ({folder} does not exist)")
            return 0
        print(f"!!! {folder} could not be listed")
        return 1
    if name.lower() in names:
        print(f"!!! {path} is STILL THERE")
        return 1
    print(f"{path}: gone{note}")
    return 0


async def unstage(box):
    return await remove(box, STAGE_DIR, "glide3x.dll", " (the folder is left, empty)")


async def rmlog(box):
    return await remove(box, LAB_DIR, "overlap.log")


def table(log):
    """The last overlap RESULT glidelab_run printed in LOG, one line a cell"""
    res = None
    for ln in Path(log).read_text(errors="replace").splitlines():
        if ln.startswith("{"):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("mode") == "overlap":
                res = r
    if res is None:
        print(f"!!! {log}: no overlap RESULT")
        return 1
    if res.get("error"):
        print(f"!!! {log}: {res['error']}")
        return 1
    print(f"cfg {res.get('cfg')} chips {res.get('chips')} tex {res.get('tex')} z {res.get('z')} "
          f"{res.get('bytes_per_tri')} B a triangle, rounds {res.get('rounds_run')}/"
          f"{res.get('rounds')} x {res.get('batches')} batches, TSC {res.get('tsc_mhz')} -> "
          f"{res.get('tsc_mhz_end')} MHz")
    print("     K  spin_us  comb_us   tri_us  spin_al  hidden    frac  hid_B")
    for c in res.get("cells", []):
        frac, hb = c.get("hidden_frac"), c.get("hidden_bytes")
        print(f"  {c['k']:4d} {c['spin_us']:8.3f} {c['comb_us']:8.4f} {c['tri_us']:8.4f} "
              f"{c['spin_alone_us']:8.4f} {c['hidden_us']:7.4f} "
              f"{'   -' if frac is None else f'{frac:6.3f}':>6} "
              f"{'    -' if hb is None else f'{hb:5.0f}':>6}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("aa", "aa-ensure", "stage", "unstage", "rmlog", "table"))
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--host", default=HOST)
    a = ap.parse_args(argv)
    if a.what == "table":
        if not a.arg:
            ap.error("table needs the log")
        return table(a.arg)
    box = gr.vb.Box(a.host)
    if a.what == "aa":
        return asyncio.run(aa(box))
    if a.what == "aa-ensure":
        if not (a.arg or "").isdigit():
            ap.error("aa-ensure needs the value, e.g. 5")
        return asyncio.run(aa_ensure(box, int(a.arg)))
    if a.what == "stage":
        if not a.arg or not Path(a.arg).is_file():
            ap.error("stage needs the DLL to upload")
        return asyncio.run(stage(box, a.arg))
    if a.what == "rmlog":
        return asyncio.run(rmlog(box))
    return asyncio.run(unstage(box))


if __name__ == "__main__":
    sys.exit(main())
