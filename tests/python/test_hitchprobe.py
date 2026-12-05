"""scripts/benchmarks/hitchprobe.py - the stutter measurement (2026-12-05).

hitchprobe found why Unreal Tournament stuttered "once in a while" on .124:
the agent watchdog's batch loop started six processes every 90 s. These pin
the numbers the docs quote to the evidence they were read from, and make sure
a truncated or missing result can never read as "no hitches".
"""
import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EVID = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1205" / "ut99" / "hitch"


@pytest.fixture(scope="module")
def hp():
    path = REPO / "scripts" / "benchmarks" / "hitchprobe.py"
    spec = importlib.util.spec_from_file_location("hitchprobe", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hitchprobe"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_the_batch_watchdog_evidence_says_what_the_docs_say(hp):
    """47 gaps over 4 ms, max 22.8 ms, 415.9 ms lost in 200 s with the loop
    running; one 4.8 ms gap with it stopped."""
    on = hp.parse((EVID / "hitch_batchwd_on.txt").read_text())
    off = hp.parse((EVID / "hitch_batchwd_off.txt").read_text())
    assert (on["gaps"], on["gt10"], on["max_ms"], on["lost_ms"]) == (47, 17, 22.8, 415.9)
    assert (off["gaps"], off["max_ms"]) == (1, 4.8)
    assert on["secs"] == off["secs"] == 200 and on["threshold"] == off["threshold"] == 4


def test_the_hitches_come_in_bursts_one_loop_period_apart(hp):
    """The interval is what named the culprit: two bursts of 18 and 27 gaps,
    ~95 s apart = the loop's 90 s sleep plus the time its look takes."""
    on = hp.parse((EVID / "hitch_batchwd_on.txt").read_text())
    big = [b for b in hp.bursts(on["events"]) if b[2] >= 10]
    assert len(big) == 2
    assert 90 <= big[1][0] - big[0][0] <= 100
    assert all(b[1] - b[0] <= 6 for b in big), "each burst lasts a few seconds"


def test_a_truncated_or_missing_result_is_refused(hp):
    """A short download must not read as a quiet box."""
    good = (EVID / "hitch_batchwd_on.txt").read_text()
    with pytest.raises(ValueError):
        hp.parse("\n".join(good.splitlines()[:20]))     # summary says 47, lists 18
    with pytest.raises(ValueError):
        hp.parse("")
    with pytest.raises(ValueError):
        hp.parse("# hitchprobe 200 s, threshold 4.0 ms\n")


def test_the_probe_leaves_nothing_on_the_box(hp):
    """The exe and its result are deleted in a finally, whatever happened."""
    src = inspect.getsource(hp.run)
    fin = src[src.index("finally:"):]
    assert "for f in (remote_out, REMOTE_EXE):" in fin and "DELETE {f}" in fin
    assert src.index("finally:") < src.index("r = parse(text)"), "parse after cleanup, so a bad result still cleans up"


def test_the_probe_spins_at_normal_priority(hp):
    """It stands in for a game's main loop: no priority change, no sleep."""
    c = (REPO / "scripts" / "benchmarks" / "hitchprobe.c").read_text()
    assert "SetPriorityClass" not in c and "SetThreadPriority" not in c and "Sleep(" not in c
