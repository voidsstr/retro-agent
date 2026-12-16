"""knowledge/sources/transcripts.py: the Claude transcript backfill
(scripts/knowledge/DESIGN.md §6.1.5.1). The brain's Claude sessions share a
directory with the OPERATOR's Claude Code sessions, so the tests that matter
most are the negative ones: an operator session is rejected after reading at
most 64 KB (invariant 8), an operator `--resume` of a brain session stops the
read, and the archive never keeps the account's e-mail or the request
records.
"""
from __future__ import annotations

import builtins
import json
import os
import sys
import time
from datetime import datetime, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.sources import chat, transcripts  # noqa: E402

SID = "0eb7ef0f-f7b9-40b9-a7ba-c69f2bc166bd"
RETRO_MARKER = "with you from a retro PC"


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))
    # The journal is the host's: never read it from a test.
    monkeypatch.setattr(transcripts.Journal, "load", lambda self, since: self.rows or [])


def mkctx(tmp_path):
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    c = cfg["sources"]["chat"]
    c["transcript_globs"] = [str(tmp_path / "projects" / "*.jsonl"),
                             str(tmp_path / "claude-pool" / "profile-*" / "projects" / "*.jsonl")]
    c["sessions_file"] = str(tmp_path / "brain-sessions.json")
    c["history_dir"] = str(tmp_path / "chat" / "history")
    c["local_store_dirs"] = []
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg)


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def user(prompt, ts, uuid="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", ep="sdk-py", **kw):
    r = {"type": "user", "entrypoint": ep, "sessionId": SID, "uuid": uuid, "timestamp": iso(ts),
         "message": {"role": "user", "content": prompt}}
    r.update(kw)
    return r


def assistant(blocks, ts, ep="sdk-py"):
    return {"type": "assistant", "entrypoint": ep, "sessionId": SID, "timestamp": iso(ts),
            "message": {"role": "assistant", "content": blocks}}


def result(tool_id, content, ts):
    return {"type": "user", "entrypoint": "sdk-py", "sessionId": SID, "timestamp": iso(ts),
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_id,
                                                     "content": content}]}}


def blob(marker=RETRO_MARKER):
    return {"type": "api-request-blob", "sessionId": SID,
            "message": {"content": [{"type": "text", "text": f"You are ... {marker} ..."}]}}


def write(tmp_path, records, name=SID, where="projects"):
    d = tmp_path / where
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.jsonl"
    with open(p, "a", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    return p


def a_session(t0, prompt="remove the bots on the cs server"):
    return [
        {"type": "queue-operation", "operation": "enqueue", "sessionId": SID},
        user(prompt, t0),
        blob(),
        assistant([{"type": "text", "text": "Checking the servers."},
                   {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "rcon status"}}], t0 + 2),
        result("t1", "27018: 0 bots\norigin (this chat): 192.168.1.110", t0 + 3),
        assistant([{"type": "text", "text": "Bots are gone from both servers."}], t0 + 5),
    ]


def test_a_brain_session_is_archived_parsed_and_attributed_by_its_origin_line(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    write(tmp_path, a_session(t0))
    out = transcripts.run(ctx)
    assert out["accepted"] == 1 and out["upserted"] == 1 and out["errors"] == []
    refs = list(ctx.memory.refs("chat:192.168.1.110:u"))
    assert refs == ["chat:192.168.1.110:uaaaaaaaabbbb"]
    d = ctx.memory.doc(refs[0], unfiltered=True)
    body = "\n".join(c["text"] for c in d["chunks"] if c["part"] == "body")
    assert body == ("Q: remove the bots on the cs server\nA: Checking the servers.\n\n"
                    "Bots are gone from both servers.")
    assert d["meta"]["claude_session"] == SID and d["meta"]["sources"] == ["transcript"]
    assert d["ts"] == pytest.approx(t0, abs=1)
    tools = [c["text"] for c in d["chunks"] if c["part"] == "tool"]
    assert tools and tools[0].startswith("Bash(command=rcon status) -> 27018: 0 bots")
    arch = tmp_path / "home" / "transcripts-archive" / "main" / f"{SID}.jsonl"
    kinds = [json.loads(x)["type"] for x in arch.read_text().splitlines()]
    assert set(kinds) == {"user", "assistant"}                   # no queue/api records
    assert oct(arch.stat().st_mode & 0o777) == "0o600"
    again = transcripts.run(ctx)
    assert again["upserted"] == 0 and again["archived"] == 0


def test_an_operator_cli_session_is_rejected_after_reading_at_most_64_kb(tmp_path, monkeypatch):
    ctx = mkctx(tmp_path)
    p = write(tmp_path, [user("operator work, " + RETRO_MARKER, time.time(), ep="cli"), blob()],
              name="dcb2b22d-469b-4351-ba8b-e191bd3007a8")
    with open(p, "r+b") as fh:                                   # a 50 MB tail, sparse
        fh.truncate(50 << 20)
    read = {"bytes": 0}
    real_open = builtins.open

    class Counting:
        def __init__(self, fh):
            self.fh = fh

        def read(self, n=-1):
            data = self.fh.read(n)
            read["bytes"] += len(data)
            return data

        def __getattr__(self, name):
            return getattr(self.fh, name)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.fh.close()

    def counting_open(path, mode="r", *a, **k):
        fh = real_open(path, mode, *a, **k)
        return Counting(fh) if str(path) == str(p) else fh

    monkeypatch.setattr(transcripts, "open", counting_open, raising=False)
    out = transcripts.run(ctx)
    assert out["rejected"] == 1 and out["accepted"] == 0
    assert 0 < read["bytes"] <= 64 * 1024
    read["bytes"] = 0
    transcripts.run(ctx)                                         # rejected for good: not re-read
    assert read["bytes"] == 0
    assert not (tmp_path / "home" / "transcripts-archive").exists()


def test_an_sdk_session_without_a_brain_marker_is_not_ingested(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 100
    write(tmp_path, [user("summarize this repo", t0),
                     assistant([{"type": "text", "text": "Sure."}], t0 + 1)])
    out = transcripts.run(ctx)
    assert out["rejected"] == 1 and ctx.memory.refs("chat:") == {}


def test_an_operator_resume_stops_the_read_of_a_brain_session(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    p = write(tmp_path, a_session(t0))
    transcripts.run(ctx)
    write(tmp_path, [user("OPERATOR-RESUME-CANARY private follow-up", t0 + 100, ep="cli",
                          uuid="99999999-0000-0000-0000-000000000000"),
                     assistant([{"type": "text", "text": "ok"}], t0 + 101, ep="cli")])
    out = transcripts.run(ctx)
    assert out["archived"] == 0
    arch = tmp_path / "home" / "transcripts-archive" / "main" / f"{SID}.jsonl"
    assert "OPERATOR-RESUME-CANARY" not in arch.read_text()
    assert all("OPERATOR-RESUME-CANARY" not in ctx.memory.doc(r, unfiltered=True)["text"]
               for r in ctx.memory.refs("chat:"))
    assert p.exists()                                            # Claude's own file is never touched


def test_meta_records_compact_summaries_and_interrupt_markers_are_not_prompts(tmp_path):
    """A skill body (isMeta, list text), a compaction summary and Claude
    Code's "[Request interrupted" marker are user records but not prompts:
    none may start a turn or take the answer away from the real prompt."""
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    recs = a_session(t0)
    recs[4:4] = [
        {"type": "user", "isMeta": True, "entrypoint": "sdk-py", "sessionId": SID, "timestamp": iso(t0 + 3),
         "message": {"role": "user", "content": [{"type": "text", "text": "SKILL BODY: how to restart"}]}},
        {"type": "user", "isCompactSummary": True, "entrypoint": "sdk-py", "sessionId": SID,
         "timestamp": iso(t0 + 3), "message": {"role": "user", "content": "This session is being continued"}},
        user("[Request interrupted by user for tool use]", t0 + 3, uuid="cccccccc-0000-0000-0000-000000000000"),
    ]
    write(tmp_path, recs)
    transcripts.run(ctx)
    refs = list(ctx.memory.refs("chat:"))
    assert refs == ["chat:192.168.1.110:uaaaaaaaabbbb"]
    body = "\n".join(c["text"] for c in ctx.memory.doc(refs[0], unfiltered=True)["chunks"] if c["part"] == "body")
    assert body.endswith("Bots are gone from both servers.") and "SKILL BODY" not in body


def test_the_archive_drops_any_record_carrying_the_accounts_email(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    recs = a_session(t0)
    # where the real files carry it: an attachment record keyed "userEmail" ...
    recs.insert(2, {"type": "attachment", "sessionId": SID,
                    "attachment": {"type": "context", "userEmail": "someone at example"}})
    # ... and, defensively, the same word escaped inside a user record's text
    recs.insert(3, {"type": "user", "isMeta": True, "sessionId": SID, "entrypoint": "sdk-py",
                    "message": {"role": "user", "content": [{"type": "text",
                                "text": '# userEmail\n"userEmail": someone at example'}]}})
    write(tmp_path, recs)
    transcripts.run(ctx)
    arch = (tmp_path / "home" / "transcripts-archive" / "main" / f"{SID}.jsonl").read_text()
    assert "userEmail" not in arch and "someone at example" not in arch
    assert ctx.memory.refs("chat:192.168.1.110:u")              # the turn itself is still there


def test_a_transcript_turn_merges_into_the_spooled_turn_once(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    sd = kconfig.ensure_private_dir(tmp_path / "home" / "spool")
    (sd / "1-aaaaaa.json").write_text(json.dumps({
        "v": 1, "kind": "turn", "key": "192.168.1.110", "source": "retro", "seq": 77, "ts": t0 + 0.5,
        "prompt": "remove the bots on the cs server", "answer": "Checking the servers.Bots are gone from both servers.",
        "outcome": "ok", "answered_by": "Claude", "backend": "claude", "claude_session": SID, "tools": []}))
    chat.run_spool(ctx)
    write(tmp_path, a_session(t0))
    out = transcripts.run(ctx)
    assert out["merged"] == 1 and out["upserted"] == 0
    d = ctx.memory.doc("chat:192.168.1.110:77", unfiltered=True)
    assert d["meta"]["sources"] == ["spool", "transcript"] and d["meta"]["uuid"] == "aaaaaaaabbbb"
    assert "other copy" not in d["text"] and "\n\nBots are gone" in d["text"]
    assert any(c["part"] == "tool" for c in d["chunks"])
    arch = tmp_path / "home" / "transcripts-archive" / "main" / f"{SID}.jsonl"
    lines = arch.read_text().splitlines()
    st = ctx.state.setdefault("files", {})
    for e in st.values():
        e["off"] = 0
        e["turn_off"] = 0
        e.pop("arch_ino", None)
    transcripts.run(ctx)                                         # re-read from scratch: still one turn
    assert list(ctx.memory.refs("chat:")) == ["chat:192.168.1.110:77"]
    assert arch.read_text().splitlines() == lines                # and the archive is not doubled


def test_attribution_by_brain_sessions_and_the_unattributed_fallbacks(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    (tmp_path / "brain-sessions.json").write_text(json.dumps({"web-17": SID}))
    recs = [r for r in a_session(t0, prompt="hello there brain") if "origin" not in json.dumps(r)]
    recs[2] = blob("answering an ADMIN")
    write(tmp_path, recs)
    transcripts.run(ctx)
    assert list(ctx.memory.refs("chat:web-17:u"))
    ctx2 = mkctx(tmp_path / "second")
    sid2 = "11111111-2222-3333-4444-555555555555"
    recs2 = [dict(r, sessionId=sid2) for r in recs]
    write(tmp_path / "second", recs2, name=sid2)
    transcripts.run(ctx2)
    assert list(ctx2.memory.refs("chat:web-unknown:u"))          # no evidence: an unattributed web chat


def test_attribution_by_the_journal(tmp_path):
    ctx = mkctx(tmp_path)
    t0 = time.time() - 3600
    recs = [r for r in a_session(t0, prompt="change the map to dust2 please")
            if "origin" not in json.dumps(r)]
    write(tmp_path, recs)
    j = transcripts.Journal(ctx)
    j.rows = [(t0 - 1, "192.168.1.186", "change the map to dust2 please")]
    assert j.key_for("change the map to dust2 please", t0, 600) == "192.168.1.186"
    assert j.key_for("change the map to dust2 please", t0 + 3600, 600) is None
    j.rows = [(t0, "web-21", "web prompt (5 chars) -> claude")]
    assert j.key_for("hello", t0 + 2, 600) == "web-21"
    assert j.key_for("hello there", t0 + 2, 600) is None


def test_a_spilled_result_is_read_only_from_the_sessions_own_tool_results(tmp_path):
    tdir = tmp_path / "projects"
    tr = tdir / SID / "tool-results"
    tr.mkdir(parents=True)
    (tr / "abc.txt").write_text("FULL OUTPUT FIRST LINE\n" + "x" * 10000)
    outside = tmp_path / "elsewhere.txt"
    outside.write_text("OUTSIDE")
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    ok = f"Error: result exceeds maximum allowed tokens. Output has been saved to {tr / 'abc.txt'}.\nFormat"
    assert transcripts._spill(ok, tdir, SID, cfg).startswith("FULL OUTPUT FIRST LINE")
    bad = f"Output has been saved to {outside}.\n"
    assert transcripts._spill(bad, tdir, SID, cfg) == bad
    prev = "<persisted-output>\nOutput too large (385.9KB). Full output saved to: /x/y.txt\n\nPreview (first 2KB):\nPREVIEW"
    assert transcripts._spill(prev, tdir, SID, cfg) == "PREVIEW"


def test_pool_profiles_are_archived_under_their_own_label(tmp_path):
    ctx = mkctx(tmp_path)
    write(tmp_path, a_session(time.time() - 3600), where="claude-pool/profile-2/projects")
    transcripts.run(ctx)
    assert (tmp_path / "home" / "transcripts-archive" / "profile-2" / f"{SID}.jsonl").exists()


def test_archive_retention(tmp_path):
    ctx = mkctx(tmp_path)
    write(tmp_path, a_session(time.time() - 3600))
    transcripts.run(ctx)
    arch = tmp_path / "home" / "transcripts-archive" / "main" / f"{SID}.jsonl"
    old = time.time() - 200 * 86400
    os.utime(arch, (old, old))
    assert transcripts.retention(ctx) == {"archive": 1} and not arch.exists()
    assert ctx.memory.refs("chat:")                              # the turns stay
