#!/usr/bin/env python3
r"""xshot.py - trishot.py with a longer close, for the xstrips gate (clean-room lane, 2026-12-21).

    xshot.py <trishot.py> <trishot.py's own arguments...>

trishot.py (perf_1219/trilin) closes the game with v56k_bench.graceful_kill: WM_CLOSE, then a
FORCED kill when the game is still running 10 s later. A forced kill loses every line the ICD
writes as the process exits - "strip totals:" and, since xstrips3, "strip last frame:", the count
of fans behind the frame the shot captured. The gate needs those lines from every shot.

So this runs trishot.py unchanged, in this process (runpy), with v56k_bench.graceful_kill's wait
raised to v56k_bench.EXIT_FILE_WAIT_S (60 s: the bench's own wait for a game whose DLLs write a
file at exit). trishot.py imports the same v56k_bench module object, so its two graceful_kill
calls (before the start, and in its finally) both wait up to 60 s. A game that is gone sooner is
not waited for. Whether the close was graceful is still recorded in the shot's run.json
("close": true / false), and xssum.py reads it. The exit status is trishot.py's.

Nothing here talks to the box; trishot.py does, exactly as it does when run directly.
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402


def longer_close(module, wait):
    """module.graceful_kill, waiting at least `wait` seconds before a forced kill"""
    plain = module.graceful_kill

    async def graceful_kill(box, image, wait_s=10):
        return await plain(box, image, wait_s=max(wait_s, wait))

    graceful_kill.plain = plain
    module.graceful_kill = graceful_kill
    return graceful_kill


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    script = Path(argv[1]).resolve()
    if not script.is_file():
        raise SystemExit(f"xshot: {script} is not there")
    longer_close(b, b.EXIT_FILE_WAIT_S)
    print(f"xshot: {script.name} with graceful_kill waiting up to {b.EXIT_FILE_WAIT_S} s before "
          "a forced close", flush=True)
    sys.argv = [str(script)] + list(argv[2:])
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")   # trishot.py ends in sys.exit(...)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
