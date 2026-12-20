#!/usr/bin/env python3
r"""icdlog.py - our ICD's C:\retrogl.log on .124, for the UBCOLOR gate (clean-room lane, 2026-12-20).

  icdlog.py clear                 delete it, then check it is gone
  icdlog.py fetch <file> [--want-ubcolor] [--host H]
                                  DOWNLOAD it and print, for every process that loaded the ICD (one
                                  "### DllMain PROCESS_ATTACH" block each): the exe, the glide3x.dll
                                  the ICD resolved, its ubcolor:/strips: settings and its
                                  "ubcolor totals:"/"strip totals:" lines. With --want-ubcolor the
                                  exit code is 1 unless at least one block printed a ubcolor: line.

Why this exists: the clean-room bench classes (Quake II, Quake III, RtCW, DOOM 3) delete this log
at every run (v56k_bench stage_icd), so after a round only its last cell's block is left. The
Counter-Strike 1.6 and Serious Sam classes stage no ICD and never delete it, so a round of either
leaves one block per run, appended in cell order. The ICD prints no build tag here; its
"ubcolor: RETROGL_UBCOLOR=" line exists only in 0.1.103 builds, so that line is the proof that the
candidate, not the deployed 0.1.100, drew a run. The settings lines are printed at every context
creation, switch on or off; the totals lines only while the switch is on.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

LOG = r"C:\retrogl.log"
KEEP = ("  host process", "  glide3x.dll", "ubcolor:", "strips:", "ubcolor totals:", "strip totals:")


def blocks(text):
    """The log split at each PROCESS_ATTACH line: one list of lines a process that loaded the ICD."""
    out, cur = [], None
    for line in text.splitlines():
        if "DllMain PROCESS_ATTACH" in line:
            cur = [line]
            out.append(cur)
        elif cur is not None:
            cur.append(line)
    return out


def summary(text):
    """(printed lines, how many blocks carry a ubcolor: setting line)."""
    lines, n_ub = [], 0
    for i, b in enumerate(blocks(text), 1):
        kept = [l.strip() for l in b if l.startswith(KEEP)]
        n_ub += any(l.startswith("ubcolor:") for l in kept)
        lines.append(f"block {i}: {b[0].strip()[:110]}")
        lines += [f"    {l[:230]}" for l in kept]
    return lines, n_ub


async def run(a):
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        if a.what == "clear":
            await c.send_command(f'EXEC cmd /c del /f /q "{LOG}"', timeout=60)
            st, out = await c.send_command(f'EXEC cmd /c if exist "{LOG}" echo STILL_THERE', timeout=60)
            if b"STILL_THERE" in out:
                print(f"!!! {LOG} could not be deleted")
                return 1
            print(f"{LOG}: cleared")
            return 0
        try:
            data = await c.command_binary(f"DOWNLOAD {LOG}", timeout=120)
        except RetroProtocolError as e:
            print(f"!!! {LOG}: {e}")
            return 1
        Path(a.file).write_bytes(data)
        text = data.decode("latin-1", "replace")
        lines, n_ub = summary(text)
        print(f"{a.file}: {len(data)} B, {len(blocks(text))} block(s)")
        print("\n".join(lines))
        if a.want_ubcolor and not n_ub:
            print("!!! no block printed a ubcolor: line - the 0.1.103 candidate did not draw these runs")
            return 1
        return 0
    finally:
        await c.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("clear", "fetch"))
    ap.add_argument("file", nargs="?")
    ap.add_argument("--want-ubcolor", action="store_true")
    ap.add_argument("--host", default="192.168.1.124")
    a = ap.parse_args()
    if a.what == "fetch" and not a.file:
        ap.error("fetch needs a local file")
    sys.exit(asyncio.run(run(a)))


if __name__ == "__main__":
    main()
