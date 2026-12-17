#!/usr/bin/env python3
"""evlog.py - read .124's System and Application event logs (read-only) into the evidence.

XP has no command-line event reader but eventquery.vbs (under cscript), which the agent's EXECW can
run. The N most recent records of each log are saved as <out>_system.csv / <out>_application.csv,
and the ones that could explain a game ending by itself are printed: application popups (XP's
"virtual memory minimum too low" is one), Application Error / Dr. Watson / Application Hang records,
and anything naming DOOM 3. It never fails the caller's run: a log that cannot be read is said.

    python3 evlog.py --out evlog_<tag> [--records 250]
"""
import argparse
import asyncio
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.124"
WATCH = re.compile(r"popup|virtual memory|application error|drwtsn|dr\. watson|hang|doom3|doom 3|"
                   r"out of memory|resource|paging file", re.I)


async def main(a):
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    for log in ("system", "application"):
        cmd = (f"EXECW 600 cmd /c cscript //nologo C:\\WINDOWS\\system32\\eventquery.vbs "
               f"/l {log} /r {a.records} /fo csv /v")
        try:
            st, d = await c.send_command(cmd, timeout=660)
        except Exception as e:
            print(f"!!! {log} log not read: {type(e).__name__}: {e}")
            continue
        text = d.decode("latin-1", "replace")
        Path(f"{a.out}_{log}.csv").write_text(text)
        hits = [ln for ln in text.splitlines() if WATCH.search(ln)]
        print(f"{log}: {len(text.splitlines())} line(s) saved, {len(hits)} of interest")
        for ln in hits[:40]:
            print("   " + ln[:300])
    await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--records", type=int, default=250)
    asyncio.run(main(ap.parse_args()))
