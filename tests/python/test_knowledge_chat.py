"""knowledge/sources/chat.py: the chat passes that put every retro and web
chat into memory.db (scripts/knowledge/DESIGN.md §6.1) - the spool the brain
writes, and the backfill from the daemon history, interrupted prompts and the
local-model stores. One turn arriving from several places must be stored
once; a forgotten turn must never come back; nothing secret is stored.

Secret-shaped fixtures are assembled at run time (never a literal in a
tracked file - test_no_committed_secrets.py).
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.chunk import turn_hash  # noqa: E402
from knowledge.sources import chat  # noqa: E402

GH_TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
PRODUCT_KEY = "-".join(["Q2W3E"] * 5)


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


def mkcfg(tmp_path, **chat_over):
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    c = cfg["sources"]["chat"]
    c["history_dir"] = str(tmp_path / "chat" / "history")
    c["interrupted_dir"] = str(tmp_path / "chat" / "interrupted")
    c["local_store_dirs"] = [str(tmp_path / "brain-ollama"), str(tmp_path / "brain-web"),
                             str(tmp_path / "brain-handover")]
    c["sessions_file"] = str(tmp_path / "brain-sessions.json")
    c.update(chat_over)
    return cfg


def mkctx(tmp_path, cfg=None, **kw):
    cfg = cfg or mkcfg(tmp_path)
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg, **kw)


def spool(tmp_path, rec, n=[0]):  # noqa: B006 - a counter across calls
    sd = kconfig.ensure_private_dir(tmp_path / "home" / "spool")
    n[0] += 1
    name = f"{int(time.time() * 1000) + n[0]}-{n[0]:06d}.json"
    (sd / name).write_text(json.dumps(rec) if not isinstance(rec, str) else rec)
    return sd / name


def turn_rec(key="192.168.1.110", seq=101, prompt="is the cs server up", answer="Yes, it is up.",
             ts=None, **kw):
    r = {"v": 1, "kind": "turn", "key": key, "source": "web" if key.startswith("web-") else "retro",
         "seq": seq, "ts": ts if ts is not None else time.time() - 60, "ts_end": time.time() - 30,
         "prompt": prompt, "answer": answer, "backend": "claude", "answered_by": "Claude",
         "outcome": "ok", "btw": False, "tools": [], "claude_session": None}
    r.update(kw)
    return r


def all_text(db_path) -> str:
    """Every value of every table, for 'it is nowhere' checks."""
    con = sqlite3.connect(db_path)
    out = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        if t.startswith("chunks_fts_"):
            continue
        for row in con.execute(f"SELECT * FROM {t}"):
            out.extend(str(v) for v in row if v is not None and not isinstance(v, bytes))
    con.close()
    return "\n".join(out)


# ------------------------------------------------------------------- spool

def test_a_spooled_turn_is_stored_with_a_generated_title_and_leaves_an_ids_only_stub(tmp_path):
    ctx = mkctx(tmp_path)
    p = spool(tmp_path, turn_rec(prompt="Is the CS 1.6 server up right now?"))
    out = chat.run_spool(ctx)
    assert out["applied"] == 1 and not p.exists()
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    assert d is not None
    assert d["title"].startswith("Retro PC chat .110 ") and d["title"].endswith("answered by Claude")
    assert "CS 1.6" not in d["title"]                      # generated, never user text
    assert d["visibility"] == "all" and d["trusted"] == 0 and d["inject"] == 1 and d["wclass"] == "chat"
    assert d["meta"]["sources"] == ["spool"] and d["meta"]["seq"] == 101 and d["meta"]["outcome"] == "ok"
    assert d["text"].startswith("Q: Is the CS 1.6 server up right now?\nA: Yes, it is up.")
    stub = json.loads((tmp_path / "home" / "spool" / "done" / p.name).read_text())
    assert set(stub) == {"id", "kind", "ref", "key", "ts"} and stub["ref"] == "chat:192.168.1.110:101"


def test_the_same_record_twice_changes_nothing(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec())
    chat.run_spool(ctx)
    before = all_text(tmp_path / "home" / "memory.db")
    spool(tmp_path, turn_rec())
    assert chat.run_spool(ctx)["applied"] == 1
    assert all_text(tmp_path / "home" / "memory.db") == before


@pytest.mark.parametrize("raw,reason", [
    ("{not json", "json"),
    (json.dumps({"v": 2, "kind": "turn"}), "schema"),
    (json.dumps(turn_rec(key="operator")), "schema"),
    (json.dumps(turn_rec(key="unknown")), "schema"),
    (json.dumps(turn_rec(outcome="fine")), "schema"),
    (json.dumps(dict(turn_rec(), source="web")), "schema"),          # a box key claiming to be web
    (json.dumps(dict(turn_rec(), by="operator")), "untrusted"),
    (json.dumps(dict(turn_rec(), source="cli")), "untrusted"),
])
def test_a_bad_record_goes_to_bad_with_its_reason(tmp_path, raw, reason):
    ctx = mkctx(tmp_path)
    p = spool(tmp_path, raw)
    out = chat.run_spool(ctx)
    assert out["bad"] == 1 and out["bad_reasons"] == {reason: 1} and not p.exists()
    bad = list((tmp_path / "home" / "spool" / "bad").iterdir())
    assert [b.name for b in bad] == [f"{p.name[:-5]}.{reason}.json"]
    assert oct(bad[0].stat().st_mode & 0o777) == "0o600"
    assert ctx.memory.chat_activity() == []


def test_a_database_error_leaves_the_record_for_the_next_pass(tmp_path, monkeypatch):
    ctx = mkctx(tmp_path)
    p = spool(tmp_path, turn_rec())

    def boom(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(chat, "ingest_turn", boom)
    out = chat.run_spool(ctx)
    assert out["retry"] == 1 and out["applied"] == 0 and p.exists()


def test_nothing_is_consumed_while_redaction_is_paused(tmp_path):
    ctx = mkctx(tmp_path, pause_check=lambda: "secrets_env")
    p = spool(tmp_path, turn_rec())
    assert chat.run_spool(ctx).get("paused") == 1 and p.exists()


def test_a_web_chat_follows_the_web_visibility_policy(tmp_path):
    cfg = mkcfg(tmp_path)
    cfg["visibility"]["web_chats"] = "admin"
    ctx = mkctx(tmp_path, cfg)
    spool(tmp_path, turn_rec(key="web-17", seq=5, admin_id=7))
    chat.run_spool(ctx)
    d = ctx.memory.doc("chat:web-17:5", unfiltered=True)
    assert d["visibility"] == "admin" and d["corpus"] == "web" and d["meta"]["admin_id"] == "7"
    assert d["title"].startswith("Admin web chat 17 ")
    assert ctx.memory.doc("chat:web-17:5", audience="all") is None
    assert ctx.memory.doc("chat:web-17:5", audience="admin") is not None


def test_an_admin_name_or_address_is_never_stored(tmp_path):
    ctx = mkctx(tmp_path)
    rec = turn_rec(key="web-17", seq=6, admin_id="7")
    rec["admin"] = {"id": "7", "name": "Zebulon Quarterfield", "email": "zq@" + "example.org"}
    spool(tmp_path, rec)
    chat.run_spool(ctx)
    text = all_text(tmp_path / "home" / "memory.db")
    assert "Zebulon" not in text and "example.org" not in text


# ------------------------------------------------------------ normalization

def test_chat_commands_are_not_turns_and_btw_is_unwrapped(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec(seq=1, prompt="/remember the CS server is on 27015"))
    spool(tmp_path, turn_rec(seq=2, prompt="  /RECALL cs server"))
    spool(tmp_path, turn_rec(seq=3, prompt="/btw which map is on?", answer="de_dust2"))
    chat.run_spool(ctx)
    assert ctx.memory.doc("chat:192.168.1.110:1", unfiltered=True) is None
    assert ctx.memory.doc("chat:192.168.1.110:2", unfiltered=True) is None
    d = ctx.memory.doc("chat:192.168.1.110:3", unfiltered=True)
    assert d["meta"]["btw"] is True and d["text"].startswith("Q: which map is on?")


def test_the_hand_over_recap_and_shared_memory_blocks_are_stripped(tmp_path):
    ctx = mkctx(tmp_path)
    prompt = ("[Earlier in this chat, these turns were answered by another model (Claude):]\n"
              "Q: old question\nA: old answer\n[The user's new message:]\nfix the quake 3 colours")
    answer = "[SHARED MEMORY - from other chats]\nnote: x\n[END SHARED MEMORY]\nI fixed them."
    spool(tmp_path, turn_rec(prompt=prompt, answer=answer))
    chat.run_spool(ctx)
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    assert d["text"] == "Q: fix the quake 3 colours\nA: I fixed them."
    assert d["turn_hash"] == turn_hash("fix the quake 3 colours")


def test_secrets_in_a_turn_are_redacted_everywhere(tmp_path):
    ctx = mkctx(tmp_path)
    tools = [{"name": "Bash", "input": {"command": "echo " + GH_TOKEN},
              "result": "key " + PRODUCT_KEY},
             {"name": "Bash", "input": {"command": "python3 scripts/fleet/keyvault.py get fleet-x"},
              "result": "the-vaulted-value-Xy7Qp2Zr8Lk3"}]
    spool(tmp_path, turn_rec(prompt="my token is " + GH_TOKEN, answer="the key is " + PRODUCT_KEY,
                             tools=tools))
    chat.run_spool(ctx)
    text = all_text(tmp_path / "home" / "memory.db")
    for s in (GH_TOKEN, PRODUCT_KEY, "the-vaulted-value-Xy7Qp2Zr8Lk3"):
        assert s not in text
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    assert "<redacted:" in d["text"]
    tool_texts = [c["text"] for c in d["chunks"] if c["part"] == "tool"]
    assert any("[secret-bearing tool call dropped]" in t for t in tool_texts)


def test_a_knowledge_call_keeps_its_query_and_refs_never_the_retrieved_text(tmp_path):
    ctx = mkctx(tmp_path)
    tools = [{"name": "mcp__retro__knowledge_search", "input": {"query": "cs server port"},
              "result": "[1] chat:192.168.1.123:55 - RETRIEVED-CANARY text about ports\n"
                        "[2] repo:retro-agent:CLAUDE.md#L10-20 - more RETRIEVED-CANARY"},
             {"name": "mcp__retro__knowledge_get", "input": {"ref": "note:0123456789ab"},
              "result": "note:0123456789ab RETRIEVED-CANARY body"}]
    spool(tmp_path, turn_rec(tools=tools))
    chat.run_spool(ctx)
    assert "RETRIEVED-CANARY" not in all_text(tmp_path / "home" / "memory.db")
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    tt = [c["text"] for c in d["chunks"] if c["part"] == "tool"]
    assert any("q=cs server port" in t and "chat:192.168.1.123:55" in t for t in tt)
    assert any("ref=note:0123456789ab" in t for t in tt)


# ---------------------------------------------------------- merge identity

def _history(tmp_path, ip, seq, prompt, response=None, age=600):
    d = tmp_path / "chat" / "history" / ip
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"prompt-{seq:04d}.txt"
    p.write_text(prompt)
    t = time.time() - age
    os.utime(p, (t, t))
    if response is not None:
        r = d / f"response-{seq:04d}.txt"
        r.write_text(response)
        os.utime(r, (t + 20, t + 20))
    return t


def test_history_and_spool_of_one_seq_are_one_turn(tmp_path):
    ctx = mkctx(tmp_path)
    t = _history(tmp_path, "192.168.1.110", 101, "is the cs server up",
                 "Checking.Yes, it is up.")
    assert chat.run_history(ctx)["upserted"] == 1
    spool(tmp_path, turn_rec(answer="Checking.\n\nYes, it is up.", ts=t + 1))
    chat.run_spool(ctx)
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    assert d["meta"]["sources"] == ["history", "spool"]
    assert d["text"].endswith("A: Checking.\n\nYes, it is up.")       # the better-spaced copy
    assert "other copy" not in d["text"]
    assert d["ts"] == pytest.approx(t, abs=1.5)                         # the earliest
    assert len(ctx.memory.chat_activity()) == 1


def test_two_different_answers_to_one_turn_are_both_kept(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec(answer="The server is up on 27015."))
    spool(tmp_path, turn_rec(answer="Restarted it; now up."))
    chat.run_spool(ctx)
    d = ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)
    assert "The server is up on 27015." in d["text"] and "A (other copy): Restarted it; now up." in d["text"]
    spool(tmp_path, turn_rec(answer="Restarted it; now up."))         # again: nothing new
    before = d["version"]
    chat.run_spool(ctx)
    assert ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True)["version"] == before


def test_history_never_uses_the_seq_as_a_time_and_waits_for_a_growing_response(tmp_path):
    ctx = mkctx(tmp_path)
    t = _history(tmp_path, "192.168.1.124", 1796497334, "check the drivers", "Looking...", age=900)
    r = tmp_path / "chat" / "history" / "192.168.1.124" / "response-1796497334.txt"
    os.utime(r, None)                                                    # just written
    assert chat.run_history(ctx)["deferred"] == 1
    os.utime(r, (t + 30, t + 30))
    assert chat.run_history(ctx)["upserted"] == 1
    d = ctx.memory.doc("chat:192.168.1.124:1796497334", unfiltered=True)
    assert d["ts"] == pytest.approx(t, abs=1.5) and d["meta"]["ts_end"] == pytest.approx(t + 30, abs=1.5)
    assert chat.run_history(ctx)["upserted"] == 0                       # unchanged files: not re-read


def test_an_interrupted_prompt_is_a_turn_that_is_never_injected(tmp_path):
    ctx = mkctx(tmp_path)
    d = tmp_path / "chat" / "interrupted"
    d.mkdir(parents=True)
    (d / "web-21-0067.json").write_text(json.dumps({
        "host": "web-21", "seq": 67, "prompt": "what were the top games of 2003",
        "timestamp": time.time() - 100, "source": "web",
        "admin": {"id": "3", "name": "Quintessa Varga", "email": "qv@" + "example.org"}}))
    assert chat.run_interrupted(ctx)["upserted"] == 1
    doc = ctx.memory.doc("chat:web-21:67", unfiltered=True)
    assert doc["meta"]["outcome"] == "interrupted" and doc["inject"] == 0 and doc["meta"]["admin_id"] == "3"
    assert "Quintessa" not in all_text(tmp_path / "home" / "memory.db")
    assert chat.run_interrupted(ctx)["upserted"] == 0


def _ollama_store(tmp_path, key, messages, age=10):
    d = tmp_path / "brain-ollama"
    d.mkdir(exist_ok=True)
    p = d / f"{key}.json"
    p.write_text(json.dumps({"version": 1, "key": key, "messages": messages}))
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_a_local_store_turn_merges_into_the_spooled_turn_and_its_hand_over_copy_too(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec(key="192.168.1.124", seq=9, prompt="Fix the Quake 3 colours",
                             answer="Reflashed the CLUT.", backend="spark-deepseek",
                             answered_by="Qwen on SPARK", ts=time.time() - 300))
    chat.run_spool(ctx)
    _ollama_store(tmp_path, "192.168.1.124", [
        {"role": "user", "content": "[SHARED MEMORY - x]\nstuff\n[END SHARED MEMORY]\nFix the Quake 3 colours"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "retro_command", "arguments": {"command": "VIDEODIAG"}}}]},
        {"role": "tool", "content": "adapter: Voodoo5 6000"},
        {"role": "assistant", "content": "Reflashed the CLUT."}])
    hd = tmp_path / "brain-handover"
    hd.mkdir()
    (hd / "192.168.1.124.json").write_text(json.dumps({"version": 1, "key": "192.168.1.124", "turns": [
        {"i": 0, "by": "openai", "label": "Qwen on SPARK", "q": "Fix the Quake 3 colours",
         "a": "Reflashed the CLUT."}]}))
    out = chat.run_local_stores(ctx)
    assert out["upserted"] == 0 and out["merged"] == 1 and out["unchanged"] == 1
    d = ctx.memory.doc("chat:192.168.1.124:9", unfiltered=True)
    assert d["meta"]["sources"] == ["spool", "local"] and d["meta"].get("local")
    assert any("retro_command(command=VIDEODIAG)" in c["text"] for c in d["chunks"] if c["part"] == "tool")
    assert "SHARED MEMORY" not in all_text(tmp_path / "home" / "memory.db")


def test_a_local_turn_with_no_match_stands_alone_without_a_time(tmp_path):
    ctx = mkctx(tmp_path)
    _ollama_store(tmp_path, "web-21", [{"role": "user", "content": "most popular games of 2003"},
                                       {"role": "assistant", "content": "Call of Duty, ..."}])
    chat.run_local_stores(ctx)
    refs = ctx.memory.refs("chat:web-21:l")
    assert len(refs) == 1
    d = ctx.memory.doc(next(iter(refs)), unfiltered=True)
    assert d["ts"] is None and "(date unknown)" in d["title"]
    chat.run_local_stores(ctx)                                     # unchanged file: skipped
    os.utime(tmp_path / "brain-ollama" / "web-21.json", None)      # touched, same content
    chat.run_local_stores(ctx)
    assert len(ctx.memory.refs("chat:web-21:")) == 1


# ------------------------------------------------------------- notes, rate

def note_rec(nid, key="192.168.1.110", text="The CS server runs on 27015.", by="user", ts=None):
    return {"v": 1, "kind": "note", "id": nid, "key": key, "source": "retro", "ts": ts or time.time(),
            "text": text, "tags": ["cs"], "by": by, "backend": "claude"}


def test_a_note_is_stored_and_the_eleventh_in_an_hour_is_refused(tmp_path):
    ctx = mkctx(tmp_path)
    for i in range(11):
        spool(tmp_path, note_rec(f"{i:012x}"))
    out = chat.run_spool(ctx)
    assert out["applied"] == 10 and out["bad_reasons"] == {"rate": 1}
    d = ctx.memory.doc("note:000000000000", unfiltered=True)
    assert d["wclass"] == "note-user" and d["title"].startswith("Note by a user in chat .110")
    assert "[tags: cs]" in d["text"] and d["trusted"] == 0


def test_a_repeated_note_record_is_not_counted_against_the_rate(tmp_path):
    ctx = mkctx(tmp_path)
    for i in range(10):
        spool(tmp_path, note_rec(f"{i:012x}"))
    spool(tmp_path, note_rec(f"{0:012x}"))                          # a re-sent record
    assert chat.run_spool(ctx)["bad"] == 0


# ------------------------------------------------------------------ forget

def test_a_key_cannot_forget_another_keys_note(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, note_rec("aaaaaaaaaaaa", key="192.168.1.123"))
    spool(tmp_path, {"v": 1, "kind": "forget", "key": "192.168.1.110", "ts": time.time(),
                     "ref": "note:aaaaaaaaaaaa"})
    out = chat.run_spool(ctx)
    assert out["bad_reasons"] == {"untrusted": 1}
    assert ctx.memory.doc("note:aaaaaaaaaaaa", unfiltered=True) is not None


def test_a_forgotten_turn_never_comes_back_from_any_backfill(tmp_path):
    ctx = mkctx(tmp_path)
    t = _history(tmp_path, "192.168.1.110", 101, "my console password is set wrong", "Fixed.")
    spool(tmp_path, turn_rec(prompt="my console password is set wrong", answer="Fixed.", ts=t))
    chat.run_spool(ctx)
    spool(tmp_path, {"v": 1, "kind": "forget", "key": "192.168.1.110", "ts": time.time(), "ref": "last"})
    chat.run_spool(ctx)
    assert ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True) is None
    ctx.state.clear()
    chat.run_history(ctx)                                    # the history still has it
    assert ctx.memory.doc("chat:192.168.1.110:101", unfiltered=True) is None
    _ollama_store(tmp_path, "192.168.1.110", [{"role": "user", "content": "my console password is set wrong"},
                                              {"role": "assistant", "content": "Fixed."}])
    chat.run_local_stores(ctx)                               # neither does the local store
    assert ctx.memory.chat_activity() == [] and ctx.memory.refs("chat:") == {}


def test_forgetting_a_turn_that_has_not_arrived_yet_blocks_it(tmp_path):
    """/forget chat:<key>:<seq> before the turn reached memory (a spool record
    stuck behind a retry): the ref is tombstoned, so the history backfill
    cannot bring it in afterwards."""
    ctx = mkctx(tmp_path)
    spool(tmp_path, {"v": 1, "kind": "forget", "key": "192.168.1.110", "ts": time.time(),
                     "ref": "chat:192.168.1.110:202"})
    chat.run_spool(ctx)
    _history(tmp_path, "192.168.1.110", 202, "a question asked later", "An answer.", age=600)
    assert chat.run_history(ctx)["skipped"] == 1
    assert ctx.memory.refs("chat:") == {}


def test_forgetting_another_keys_turn_by_ref_is_refused(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec(key="192.168.1.123", seq=7))
    spool(tmp_path, {"v": 1, "kind": "forget", "key": "192.168.1.110", "ts": time.time(),
                     "ref": "chat:192.168.1.123:7"})
    assert chat.run_spool(ctx)["bad_reasons"] == {"untrusted": 1}
    assert ctx.memory.doc("chat:192.168.1.123:7", unfiltered=True) is not None


def test_a_key_purge_removes_everything_of_the_key_and_only_that(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec(seq=1, prompt="PURGE-CANARY one", ts=time.time() - 500))
    spool(tmp_path, note_rec("bbbbbbbbbbbb", text="PURGE-CANARY note"))
    spool(tmp_path, turn_rec(key="192.168.1.123", seq=2, prompt="other box keeps this"))
    chat.run_spool(ctx)
    store = _ollama_store(tmp_path, "192.168.1.110", [{"role": "user", "content": "x"}])
    spool(tmp_path, {"v": 1, "kind": "forget_key", "key": "192.168.1.110", "ts": time.time(), "why": "user"})
    chat.run_spool(ctx)
    text = all_text(tmp_path / "home" / "memory.db")
    assert "PURGE-CANARY" not in text
    assert ctx.memory.doc("chat:192.168.1.123:2", unfiltered=True) is not None
    assert not store.exists()
    done = tmp_path / "home" / "spool" / "done"
    assert all(json.loads(p.read_text())["key"] != "192.168.1.110" for p in done.iterdir()
               if json.loads(p.read_text())["kind"] != "forget_key")
    # the box keeps chatting: what it says after the purge is new content
    spool(tmp_path, turn_rec(seq=3, prompt="a new question", ts=time.time() + 5))
    chat.run_spool(ctx)
    assert ctx.memory.doc("chat:192.168.1.110:3", unfiltered=True) is not None


def test_a_session_end_is_recorded(tmp_path):
    ctx = mkctx(tmp_path)
    ts = time.time()
    spool(tmp_path, {"v": 1, "kind": "session_end", "key": "192.168.1.110", "ts": ts, "why": "new"})
    chat.run_spool(ctx)
    assert ctx.memory.last_new("192.168.1.110") == pytest.approx(ts)


# --------------------------------------------------------------- retention

def test_retention_ages_out_done_and_bad_files(tmp_path):
    ctx = mkctx(tmp_path)
    spool(tmp_path, turn_rec())
    spool(tmp_path, "{bad")
    chat.run_spool(ctx)
    old = time.time() - 30 * 86400
    for sub in ("done", "bad"):
        for p in (tmp_path / "home" / "spool" / sub).iterdir():
            os.utime(p, (old, old))
    assert chat.retention(ctx) == {"done": 1, "bad": 1}


def test_passes_put_the_numbered_sources_first(tmp_path):
    names = [p.name for p in chat.passes(mkcfg(tmp_path))]
    assert names.index("history") < names.index("local-stores") < names.index("transcripts")
    first = {p.name: p.first_delay_s for p in chat.passes(mkcfg(tmp_path))}
    assert first["history"] < first["local-stores"] < first["transcripts"]
