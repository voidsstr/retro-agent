"""scripts/chat_status.sh reports the shared knowledge service (DESIGN.md §11.4).

Every Claude Code session in this repo runs chat_status.sh first, so it is the
first place a dead or paused shared memory gets noticed: the knowledge line
must say NOT RUNNING, STALE or PAUSED in so many words, never read as fine.
"""
import json
import os
import subprocess
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(REPO, "scripts", "chat_status.sh")


def _run(status_path):
    env = dict(os.environ, RETRO_KNOWLEDGE_STATUS=str(status_path))
    p = subprocess.run(["bash", SCRIPT], capture_output=True, text=True, timeout=60, env=env)
    return [ln for ln in p.stdout.splitlines() if "knowledge" in ln or ln.strip().startswith("fix:")]


def _write(tmp_path, **st):
    p = tmp_path / "status.json"
    p.write_text(json.dumps(dict({"ts": time.time(), "phase": "ready", "chunks": 41000,
                                  "embedded_pct": 99.1, "embedder": {"state": "ready"}}, **st)))
    return p


def test_a_healthy_service_shows_its_counts(tmp_path):
    lines = _run(_write(tmp_path))
    assert any("knowledge: READY" in ln and "41000 chunks" in ln and "99.1% embedded" in ln
               for ln in lines), lines


def test_a_missing_stale_or_paused_service_says_so(tmp_path):
    assert any("knowledge: NOT RUNNING" in ln for ln in _run(tmp_path / "absent.json"))
    assert any("STALE" in ln for ln in _run(_write(tmp_path, ts=time.time() - 900)))
    lines = _run(_write(tmp_path, phase="paused"))
    assert any("knowledge: PAUSED" in ln for ln in lines)
    assert any("redaction paused chat memory" in ln for ln in lines)
    bad = tmp_path / "bad.json"
    bad.write_text("{torn")
    assert any("status unreadable" in ln for ln in _run(bad))
