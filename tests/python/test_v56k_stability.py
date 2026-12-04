"""v56k_stability.py - the Voodoo 5 6000 stability campaign runner.

Pins the three things the 2026-12-04 campaign on .124 had to learn:

* a RESUME keeps the first start's process baseline (7cac4697) - a baseline
  re-taken after a STOPPED absorbs the leftover that stopped it, and every
  later step is judged against a still-running game;
* the START's own health read is evidence. After a STOPPED, the step that
  stopped never had its post-read, so what it put in the flight recorder is
  in that read and nowhere else - Halo's 262 ERR/WRN entries were logged as
  a count and lost. It is kept (start_<time>.json + the whole ring dump);
* the only clean stop is BETWEEN steps. A killed runner leaves its step's
  tool running unsupervised (it had to be done by hand that day); a PAUSE
  file is honoured after a health read and before the next launch.
"""
import asyncio
import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "scripts" / "benchmarks" / "v56k_stability.py"


@pytest.fixture(scope="module")
def stab():
    if not PATH.exists():
        pytest.skip(f"{PATH} not present")
    spec = importlib.util.spec_from_file_location("v56k_stability", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["v56k_stability"] = mod
    spec.loader.exec_module(mod)
    return mod


TSV = ("#vcrlog next_seq=105 count=3\n"
       "102\t1000\t1\t1\t512\t4\t00000009\t0\t0\t0\tgave up\n"
       "103\t1001\t1\t2\t1\t4\t0\t0\t0\t0\tinfo\n"
       "104\t1002\t1\t0\t7\t4\t0\t0\t0\t0\terror\n")


def test_ring_since_keeps_the_whole_dump_and_still_summarises(stab, tmp_path, monkeypatch):
    sent = []

    async def fake_text(ip, cmd, timeout=60):
        sent.append(cmd)
        return 0, ""

    async def fake_call(ip, cmd, timeout=60):
        sent.append(cmd)
        return 1, TSV.encode("ascii")

    monkeypatch.setattr(stab, "text", fake_text)
    monkeypatch.setattr(stab, "call", fake_call)
    dump = tmp_path / "ring.tsv"
    r = asyncio.run(stab.ring_since("h", 101, save_to=dump))
    assert dump.read_bytes() == TSV.encode("ascii"), "the dump must be the whole download"
    assert r["next_seq"] == 105 and r["entries_read"] == 3 and r["err_wrn_count"] == 2
    assert len(r["gave_up_2d"]) == 1
    assert sent[0].endswith(f"log 101 > {stab.RINGFILE}") and sent[1] == f"DOWNLOAD {stab.RINGFILE}"
    # without save_to nothing is written
    r2 = asyncio.run(stab.ring_since("h", 101))
    assert r2["err_wrn_count"] == 2 and list(tmp_path.iterdir()) == [dump]


def test_the_start_read_is_kept_before_any_step_runs(stab):
    src = inspect.getsource(stab.amain)
    loop = src.index("    for step in steps:")
    for needle in ('ring_file=out / f"start_{stamp}_ring.tsv"',
                   '(out / f"start_{stamp}.json").write_text(',
                   'summary.setdefault("starts", []).append('):
        assert needle in src and src.index(needle) < loop, needle
    # and each step's post read keeps its dump too
    assert 'health(a.host, seq, baseline, ring_file=sdir / "ring.tsv")' in src


def test_a_pause_file_stops_between_steps_and_is_consumed(stab):
    src = inspect.getsource(stab.amain)
    p = src.index('if (out / "PAUSE").exists():')
    assert src.index('if (sdir / "done.json").exists() and not a.redo:') < p, \
        "finished steps are skipped first, so a pause lands before the next REAL step"
    assert p < src.index("sdir.mkdir(parents=True, exist_ok=True)") < src.index("log(f\"--- {step['id']}")
    block = src[p:src.index("return 0", p) + len("return 0")]
    assert '(out / "PAUSE").unlink(missing_ok=True)' in block, "consumed, so a re-run continues"
    assert "PAUSED before" in block


def test_a_resume_keeps_the_first_starts_baseline(stab):
    src = inspect.getsource(stab.amain)
    assert 'baseline = set(summary.setdefault("baseline_processes", sorted(fresh)))' in src
    assert src.index("baseline = set(summary.setdefault(") < src.index("last = await health(")


def test_a_recorded_skip_is_final_on_resume(stab):
    """A skipped conditional step was judged against its own moment; a resume
    must not re-judge it against today's box (12-04: a recover step skipped at
    11:11 ran at 12:20 and pinned Quake III's stale FIFO on Hidden & Dangerous)."""
    src = inspect.getsource(stab.amain)
    guard = 'if not a.redo and any(s.get("id") == step["id"] and s.get("skipped") for s in summary["steps"]):'
    assert guard in src
    assert src.index('if (sdir / "done.json").exists() and not a.redo:') < src.index(guard) < \
        src.index('if step.get("require_stale") is not None')
