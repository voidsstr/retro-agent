"""The chat daemon turns retro_chat 0.17.0+'s start-up model pick into the inbox
file's "backend" field - the same field the web bridge writes for a site chat.

retro_chat starts every prompt with "[[backend:<choice>]] " (choice "@spark",
"@rtx5090", "@claude" - a group of backends.json - or one backend id). The
daemon cuts the tag off the prompt (inbox AND history) and writes the choice
as "backend". A prompt without the tag - every older client - is saved exactly
as before, with no "backend" key at all.

Run: NSC_ASSISTANT_DIR=<nsc worktree> pytest tests/python/test_chat_daemon_backend_tag.py
"""
import asyncio
import json

import pytest

from chat_fake_agent import DAEMON, FakeAgent, load_daemon, point_at, wait_until

pytestmark = pytest.mark.skipif(not DAEMON.is_file(),
                                reason=f"chat daemon not checked out at {DAEMON}")

A = "192.168.1.211"


def run(coro, timeout=30):
    return asyncio.run(asyncio.wait_for(coro, timeout))


@pytest.mark.parametrize("raw,prompt,backend", [
    ("[[backend:@rtx5090]] is the fleet up?", "is the fleet up?", "@rtx5090"),
    ("[[backend:@spark]] hi", "hi", "@spark"),
    ("[[backend:@claude]]hi", "hi", "@claude"),
    ("[[backend:rtx5090:qwen3:14b]] hi", "hi", "rtx5090:qwen3:14b"),
    # a model with upper case in its name (qwen3:4b-instruct-2507-q4_K_M) has a lower-case
    # id since 2026-12-15 - the brain maps it back to the name as listed
    ("[[backend:rtx5090:qwen3:4b-instruct-2507-q4_k_m]] hi", "hi",
     "rtx5090:qwen3:4b-instruct-2507-q4_k_m"),
    ("[[backend:spark-deepseek]] two  spaces kept", "two  spaces kept", "spark-deepseek"),
    # not a tag: left alone, no backend
    ("install quake", "install quake", None),
    ("[[backend:@claude]]", "[[backend:@claude]]", None),          # tag only: no prompt
    ("[[backend:@claude]]   ", "[[backend:@claude]]   ", None),
    ("[[backend:Upper]] hi", "[[backend:Upper]] hi", None),        # not a valid id
    ("[[backend:a b]] hi", "[[backend:a b]] hi", None),
    ("tell me about [[backend:@claude]] tags", "tell me about [[backend:@claude]] tags", None),
    ("[[backend:" + "x" * 81 + "]] hi", "[[backend:" + "x" * 81 + "]] hi", None),
])
def test_split_backend_tag(tmp_path, raw, prompt, backend):
    mod = load_daemon(tmp_path)
    assert mod.split_backend_tag(raw) == (prompt, backend)


def test_a_tagged_prompt_lands_with_backend_and_an_untagged_one_without(tmp_path):
    async def go():
        mod = load_daemon(tmp_path)
        agent = await FakeAgent(poll_ms=100).start()
        point_at(mod, {A: agent})
        mod.add_host(A)
        assert await wait_until(lambda: len(agent.open_conns()) == 2, 3)
        agent.push_prompt("[[backend:@rtx5090]] is the fleet up?")
        assert await wait_until(lambda: len(list(mod.INBOX.glob("*.json"))) == 1, 3)
        agent.push_prompt("install quake")
        assert await wait_until(lambda: len(list(mod.INBOX.glob("*.json"))) == 2, 3)
        files = sorted(mod.INBOX.glob("*.json"))
        first, second = (json.loads(f.read_text()) for f in files)
        hist = sorted((mod.HISTORY / A).glob("prompt-*.txt"))
        await mod.shutdown()
        await agent.stop()
        return first, second, [h.read_text() for h in hist]

    first, second, hist = run(go())
    assert first["prompt"] == "is the fleet up?" and first["backend"] == "@rtx5090"
    assert set(second) == {"host", "seq", "prompt", "timestamp"}, "an untagged prompt is unchanged"
    assert second["prompt"] == "install quake"
    assert hist == ["is the fleet up?", "install quake"]
