"""a stand-in for trishot.py: graceful_kill against a fake box and a fake clock, nothing on the network"""
import asyncio, os, sys
from pathlib import Path
REPO = Path(os.environ["FAKE_REPO"])
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402

clock = [1000.0]
b.time.time = lambda: clock[0]
async def fake_sleep(s):
    clock[0] += s
b.asyncio.sleep = fake_sleep

class Box:
    def __init__(self, gone_after):
        self.polls, self.forced, self.gone_after = 0, False, gone_after
    async def exec_(self, cmd, timeout=60):
        if "tasklist" in cmd:
            self.polls += 1
            return "INFO: No tasks" if self.polls > self.gone_after else "quake3.exe   123 Console 0 9,000 K"
        if "/f" in cmd:
            self.forced = True
        return ""

async def main():
    box = Box(int(os.environ.get("FAKE_GONE_AFTER", "1000000")))
    t0 = clock[0]
    r = await b.graceful_kill(box, "quake3.exe")
    print(f"fake: polls {box.polls} forced {box.forced} result {r} waited {clock[0] - t0:.0f} s argv {sys.argv[1:]}")
    return int(os.environ.get("FAKE_RC", "0"))

sys.exit(asyncio.run(main()))
