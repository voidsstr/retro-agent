#!/usr/bin/env python3
"""Put .124 back after the S6a step once the person using it has finished (2026-12-23).

The S6a step ended at 20:35 without putting the system ICD back. A person at .124 closed the
agent's console at 20:23:54 (the agent logged CTRL_CLOSE_EVENT; DOOM 3 had not closed 39 s after
the bench's WM_CLOSE) and started Quake 2 from its launcher at 20:24:11, while no agent ran. Their
game is not touched. games_gone.py would have sent it a WM_CLOSE after its wait, so that try was
stopped. restore_icd.py refuses while a game runs anyway. So system32\\retroicd.dll is still S4's
26623b36, and the step kept its hold ("NOT PUT BACK", until 08:35).

This waits, with ONE PROCLIST every --every seconds (default 180; the chat daemon keeps a standing
connection to the box anyway). A look is idle only when EVERY process on the box is an ordinary
background one: the set the box ran beside Quake 2 at 20:30, and the short-lived helpers the agent
starts. Anything else (any game, any window someone opened) is "in use". A look the agent does not
answer is not idle. After --idle-looks idle looks IN A ROW (default 2) it runs the README's
restore, in this order. Each tool checks what it needs again before it writes:
  1. restore_icd.py --icd perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
     (refuses while a game that loads the ICD runs; reads the file back);
  2. d3cfg.py key (DOOM 3's base\\doomkey; it was intact at 20:41, checked again);
  3. box_state.py, compared with box_state_before.txt (the step's own reading);
  4. local_glides.py.
It never releases or changes a hold: the S6a step's hold stays until a person (or this session)
releases it, and every automated job keeps off .124 until then. It gives up at --until.
  python3 putback_after_user.py [--every 180] [--idle-looks 2] [--until 08:30]
"""
import argparse, asyncio, json, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.124"
EV = "voodoo-cleanroom/vcr-kmd/evidence"
D100 = REPO / EV / "perf_1219/icd0100/opengl32_retail_v0.1.100.dll"
RESTORE = [sys.executable, f"{EV}/perf_1219/lsplit/restore_icd.py", "--icd", str(D100), "--want", "aa5b20e2", "--local"]
KEY = [sys.executable, f"{EV}/perf_1223/icdnv10s6a/d3cfg.py", "key"]
BOX_STATE = [sys.executable, f"{EV}/perf_1220/trilist/gate/box_state.py"]
LOCAL_GLIDES = [sys.executable, f"{EV}/perf_1221/glide094i/local_glides.py"]

# what .124 ran beside Quake 2 at 20:30 (PROCLIST), plus the helpers the agent and Windows start for
# a moment: a look whose every process is in here is idle
BACKGROUND = {
    "[system process]", "system", "smss.exe", "csrss.exe", "winlogon.exe", "services.exe", "lsass.exe",
    "svchost.exe", "spoolsv.exe", "explorer.exe", "alg.exe", "ctfmon.exe", "wscntfy.exe",
    "nvmixertray.exe", "agentwd.exe", "retro_agent.exe",
    "cmd.exe", "conime.exe", "tasklist.exe", "taskkill.exe", "reg.exe", "wmiprvse.exe", "wuauclt.exe",
    "dllhost.exe", "rundll32.exe", "msiexec.exe", "ping.exe", "attrib.exe", "logonui.exe", "imapi.exe",
    "vcrctl.exe",
}


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


async def look():
    """the box's process names, or None when the agent does not answer"""
    c = RetroConnection(HOST, 9898)
    try:
        await c.connect("retro-agent-secret", timeout=15.0)
        st, d = await c.send_command("PROCLIST")
        procs = json.loads(d.decode("ascii", "replace"))
        procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
        return sorted({(p.get("name") or "").lower() for p in procs})
    except Exception as e:  # noqa: BLE001
        log(f"  no answer: {type(e).__name__}: {e}")
        return None
    finally:
        try:
            await c.close()
        except Exception:  # noqa: BLE001
            pass


def run(name, cmd, out=None):
    log(f"== {name}: {' '.join(Path(x).name if '/' in x else x for x in cmd[1:])}")
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=900)
    text = (p.stdout or "") + (p.stderr or "")
    for ln in text.rstrip().splitlines():
        print("   " + ln, flush=True)
    if out:
        (HERE / out).write_text(text)
    log(f"   rc={p.returncode}")
    return p.returncode, text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=int, default=180)
    ap.add_argument("--idle-looks", type=int, default=2)
    ap.add_argument("--until", default="08:30", help="give up at this local time (the hold ends at 08:35)")
    a = ap.parse_args()
    hh, mm = (int(x) for x in a.until.split(":"))
    now = datetime.now()
    deadline = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if deadline <= now:
        deadline = datetime.fromtimestamp(deadline.timestamp() + 24 * 3600)
    log(f"waiting for .124 to be idle ({a.idle_looks} looks in a row, every {a.every} s), until {deadline:%m-%d %H:%M}")
    idle = 0
    last = None
    while datetime.now() < deadline:
        names = asyncio.run(look())
        if names is None:
            idle = 0
        else:
            other = [n for n in names if n not in BACKGROUND]
            if other:
                idle = 0
                if other != last:
                    log(f"  in use: {', '.join(other)}")
                last = other
            else:
                idle += 1
                log(f"  idle look {idle} of {a.idle_looks}")
                last = []
                if idle >= a.idle_looks:
                    break
        time.sleep(a.every)
    else:
        log("!!! gave up: .124 was not idle before the deadline - the system ICD is still S4's (26623b36); "
            "nothing was changed, and the S6a hold stays")
        return 2
    bad = 0
    rc, _ = run("restore the 0.1.100 ICD", RESTORE, "restore_icd_by_hand.txt")
    bad |= rc != 0
    rc, _ = run("DOOM 3's CD key", KEY, "d3cfg_key_by_hand2.txt")
    bad |= rc != 0
    rc, text = run("box state", BOX_STATE, "box_state_by_hand.txt")
    before = (HERE / "box_state_before.txt").read_text() if (HERE / "box_state_before.txt").exists() else None
    same = before is not None and before == text
    log(f"   box_state {'EQUALS' if same else '!!! DIFFERS FROM'} box_state_before.txt")
    bad |= rc != 0 or not same
    rc, _ = run("game-local Glides", LOCAL_GLIDES, "local_glides_by_hand.txt")
    bad |= rc != 0
    if bad:
        log("!!! .124 is NOT fully put back - see above; the S6a hold stays")
        return 1
    log("PUT BACK: the 0.1.100 ICD is the system ICD again and the box reads as the S6a step found it. "
        "The S6a hold is left in place (release: python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/"
        "gatebox.py release --by \"icdnv10s6a/run_step.sh pid 32814\")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
