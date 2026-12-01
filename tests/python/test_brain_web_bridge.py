"""The web bridge: LAN party site admin chats <-> the retro chat brain's files.

scripts/retro_brain_web_bridge.py long-polls the site (outbound only), writes
each job as inbox/web-<chatId>-<msgId>.json, and posts the answer back as the
brain writes outbox/ chunks and status_outbox/ lines (2026-11-30 build spec,
section 3). What is pinned here, each a way it could silently go wrong:

  * the round trip - the inbox entry's exact shape, the answer streamed as
    "full content so far" + the live status line, a final DONE, and every
    consumed file deleted (the LAN daemon re-reads them all and moves an
    unclaimed key's files to failed/ after an hour);
  * chunk ORDER (by file name: -000000 note first, -interrupted/-timeout last)
    and the 2 s quiet period before DONE;
  * a dead brain fails the job with "The fleet brain service is not running on
    the host." and takes the prompt back, so a returning brain never runs
    something the admin was told failed;
  * a 409/404 from the site stops forwarding, and the brain's later files for
    that job are deleted, not posted;
  * the token is never logged or printed (in-process AND a real subprocess),
    never sent without being set, never sent over plain http to a non-loopback
    host, and a refused token backs off for minutes (20 wrong tokens in 15
    minutes shut the address out);
  * restart safety: a restarted bridge carries on without losing or doubling
    text, and a job from before a host reboot is reported failed at once;
  * the poll payload fits what the site's validator accepts;
  * the contract with the REAL brain (scripts/retro_chat_brain.py on a stub
    Agent SDK), the systemd unit, and an installer that never starts the
    service unless asked.

Nothing here touches the network beyond 127.0.0.1, the live /tmp/retro-chat,
or the real ~/.config / ~/.retro-fleet: every path is under tmp_path.

Run: pytest tests/python/test_brain_web_bridge.py
"""

import asyncio
import gzip
import importlib.util
import json
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import answer, load_brain, run, until  # noqa: E402
from fake_ollama import FakeOllama, refused_url  # noqa: E402

REPO = _HERE.parent.parent
SCRIPT = REPO / "scripts" / "retro_brain_web_bridge.py"
UNIT = REPO / "scripts" / "retro-brain-web-bridge.service"
INSTALLER = REPO / "scripts" / "install-brain-web-bridge.sh"
TOKEN = "tok-" + "Zq9" * 12                   # 40 chars, as the site requires >= 32
ADMIN = {"id": 3, "name": "Perry", "email": "perry@example.com"}


def _load():
    spec = importlib.util.spec_from_file_location("retro_brain_web_bridge_t", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


wb = _load()


# --- a fake site (the real one: lanparty src/brain.ts) ----------------------

class FakeSite:
    """POST /api/brain-bridge/poll hands out queued jobs (long-polling up to the
    request's waitSeconds); POST /api/brain-bridge/replies/<id> records each
    update. A wrong token gets 404, like the real route. A reply that already
    got its done/failed answers 409, as the real one does, and a reply the site
    no longer has (a deleted chat) answers the SAME 404 body as a wrong token.

    `before(path)` runs as each request arrives, before the token check (a test
    rotates `token` there); `refused` lists the paths answered 404 for it."""

    def __init__(self, token=TOKEN):
        self.token = token
        self.jobs, self.polls, self.posts, self.auth = [], [], [], []
        self.refused = []
        self.before = None
        self.final = {}
        self.rule = {}                 # reply id -> fn(n, body) -> HTTP status
        self.cv = threading.Condition()
        self.closing = False
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                data = json.dumps(obj).encode()
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass                    # the bridge hung up (a cancelled poll)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                auth = self.headers.get("Authorization")
                if site.before is not None:
                    site.before(self.path)
                with site.cv:
                    site.auth.append(auth)
                    refused = auth != f"Bearer {site.token}"
                    if refused:
                        site.refused.append(self.path)
                if refused:
                    return self._send(404, {"error": "not_found", "message": "Not found."})
                body = json.loads(raw.decode("utf-8"))
                if self.path == "/api/brain-bridge/poll":
                    return self._poll(body)
                m = re.fullmatch(r"/api/brain-bridge/replies/(\d+)", self.path)
                if m:
                    return self._reply(int(m.group(1)), body)
                self._send(404, {"error": "not_found"})

            def _poll(self, body):
                with site.cv:
                    site.polls.append(body)
                    job = None
                    if body.get("capacity", 0) > 0:
                        end = time.monotonic() + body.get("waitSeconds", 25)
                        while not site.jobs and not site.closing and time.monotonic() < end:
                            site.cv.wait(max(0.0, end - time.monotonic()))
                        job = site.jobs.pop(0) if site.jobs else None
                self._send(200, {"job": job})

            def _reply(self, rid, body):
                with site.cv:
                    n = sum(1 for r, _ in site.posts if r == rid)
                    site.posts.append((rid, body))
                    if rid in site.final:
                        code = 409
                    else:
                        code = site.rule[rid](n, body) if rid in site.rule else 200
                    if code == 200 and body.get("state") in ("done", "failed"):
                        site.final[rid] = body
                    site.cv.notify_all()
                if code == 200:
                    self._send(200, {"ok": True})
                elif code == 409:
                    self._send(409, {"error": "not_working",
                                     "message": "That reply is no longer being written."})
                elif code == 404:              # the real notFound() - same as a wrong token
                    self._send(404, {"error": "not_found", "message": "Not found."})
                else:
                    self._send(code, {"error": "nope", "message": "refused"})

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def add(self, **job):
        full = {"userMessageId": 1001, "replyId": 7, "chatId": 42, "prompt": "Is .124 up?",
                "backend": "", "admin": dict(ADMIN), "newChat": True}
        full.update(job)
        with self.cv:
            self.jobs.append(full)
            self.cv.notify_all()
        return full

    def replies(self, rid):
        with self.cv:
            return [b for r, b in self.posts if r == rid]

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        with self.cv:
            self.closing = True
            self.cv.notify_all()
        self.server.shutdown()
        self.server.server_close()


# --- a fake brain (the real one: scripts/retro_chat_brain.py) ----------------

def declare_web(root, pid=None, starttime="auto"):
    """processor.features.json as retro_chat_brain.write_features() writes it,
    naming THIS process (alive, with its real start time) unless told otherwise."""
    pid = os.getpid() if pid is None else pid
    body = {"web": 1, "pid": pid, "version": 1}
    if starttime == "auto":
        body["starttime"] = wb.proc_starttime(pid)
    elif starttime is not None:
        body["starttime"] = starttime
    path = Path(root) / "processor.features.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body))
    return path


class FakeBrain:
    """Takes each inbox file like the brain (inbox -> processing), plays a script
    of steps, then deletes the processing file - the bridge's DONE signal.

    steps: ("status", text) ("chunk", text) ("tag", tag, text) ("sleep", s)
           ("by", backend, text) a numbered chunk naming the backend answering
                                 (the brain's fallback note)
           ("interrupt",) moves the file to interrupted/ and stops
           ("vanish",)    deletes the inbox file unread (a rejected prompt)
           ("hang",)      never finishes

    web=True declares web chats the way the real brain does at start-up
    (processor.features.json naming this live process); web=False is a brain
    from before web chats, which the bridge must never hand a prompt."""

    def __init__(self, root, plan, beat=True, web=True):
        self.root = Path(root)
        self.inbox, self.processing = self.root / "inbox", self.root / "inbox" / "processing"
        self.queued, self.interrupted = self.inbox / "queued", self.root / "interrupted"
        self.outbox, self.status_outbox = self.root / "outbox", self.root / "status_outbox"
        self.heartbeat = self.root / "processor.heartbeat"
        self.plan, self.beat = plan, beat
        self.entries, self.files_seen = [], []
        self.last_ms = 0
        for d in (self.inbox, self.processing, self.queued, self.interrupted, self.outbox,
                  self.status_outbox):
            d.mkdir(parents=True, exist_ok=True)
        if web:
            declare_web(self.root)

    def touch(self):
        self.heartbeat.touch()

    def write(self, path, obj):
        tmp = path.with_name(path.name + ".tmp1")
        tmp.write_text(json.dumps(obj))
        os.replace(tmp, path)

    def chunk(self, host, seq, tag, text, backend=None):
        body = {"host": host, "seq": seq, "chunks": [text], "stream": True}
        if backend is not None:
            body["backend"] = backend
        self.write(self.outbox / f"{host}-{seq}-{tag}.json", body)

    def status(self, host, text):
        self.last_ms = max(int(time.time() * 1000), self.last_ms + 1)
        self.write(self.status_outbox / f"{host}-{self.last_ms}.json", {"host": host, "text": text})

    async def run(self):
        while True:
            if self.beat:
                self.touch()
            for f in sorted(self.inbox.glob("*.json")):
                entry = json.loads(f.read_text())
                self.entries.append(entry)
                self.files_seen.append(f.name)
                steps = list(self.plan(entry))
                if steps and steps[0] == ("vanish",):
                    f.unlink()
                    continue
                proc = self.processing / f.name
                os.replace(f, proc)
                asyncio.create_task(self._play(entry, proc, steps))
            await asyncio.sleep(0.01)

    async def _play(self, entry, proc, steps):
        host, seq, n = entry["host"], entry["seq"], 0
        for step in steps:
            if step[0] == "sleep":
                await asyncio.sleep(step[1])
            elif step[0] == "status":
                self.status(host, step[1])
            elif step[0] == "chunk":
                n += 1
                self.chunk(host, seq, f"{n:06d}", step[1])
            elif step[0] == "by":
                n += 1
                self.chunk(host, seq, f"{n:06d}", step[2], backend=step[1])
            elif step[0] == "tag":
                self.chunk(host, seq, step[1], step[2])
            elif step[0] == "interrupt":
                os.replace(proc, self.interrupted / proc.name)
                return
            elif step[0] == "hang":
                await asyncio.sleep(3600)
        proc.unlink(missing_ok=True)


# --- helpers -------------------------------------------------------------------

FAST = dict(poll_wait_s=1, poll_slack_s=5, request_timeout_s=5, first_post_timeout_s=5,
            scan_interval_s=0.02, post_min_interval_s=0.05, keepalive_s=0.6,
            done_quiet_s=0.25, heartbeat_stale_s=2.0, job_hard_cap_s=60,
            discard_horizon_s=60, idle_poll_s=0.3, backends_refresh_s=60,
            status_write_s=0.1, final_post_deadline_s=5, persist_interval_s=0.05,
            backoff_min_s=0.05, backoff_max_s=0.2, auth_backoff_min_s=0.3,
            auth_backoff_max_s=1.0, token_recheck_s=0.1, min_poll_gap_s=0.05,
            probe_backends=False)


def make_bridge(tmp_path, site_url, token=TOKEN, backends_json=None, root=None, **over):
    settings = wb.Settings(site_url=site_url, root=root or (tmp_path / "chat"),
                           state_dir=tmp_path / "state", **{**FAST, **over})
    env = {wb.TOKEN_ENV: token} if token else {}
    tokens = wb.TokenSource(env=env, secrets_file=tmp_path / "no-secrets.env",
                            recheck_s=settings.token_recheck_s)
    registry = wb.backends.Registry(path=backends_json or (tmp_path / "no-backends.json"))
    view = wb.BackendsView(registry=registry, probe=settings.probe_backends)
    return wb.Bridge(settings, tokens, view)


async def drive(bridge, brain, done, timeout=15.0):
    """Run the bridge (and a fake brain) until done() or the timeout."""
    tasks = [asyncio.create_task(bridge.run())]
    if brain is not None:
        tasks.append(asyncio.create_task(brain.run()))
    try:
        return await until(done, timeout)
    finally:
        bridge.stop()
        await asyncio.wait_for(tasks[0], 10)
        for t in tasks[1:]:
            t.cancel()
        await asyncio.gather(*tasks[1:], return_exceptions=True)


def web_files(root):
    root = Path(root)
    out = []
    for d in ("inbox", "inbox/queued", "inbox/processing", "outbox", "status_outbox"):
        p = root / d
        if p.is_dir():
            out += [f"{d}/{f.name}" for f in p.iterdir() if f.name.startswith("web-")]
    return sorted(out)


def plain(steps):
    return lambda entry: steps


# --- the round trip -------------------------------------------------------------

def test_a_job_goes_to_the_brain_and_its_answer_streams_back_then_finishes_done(tmp_path):
    with FakeSite() as site:
        job = site.add()
        brain = FakeBrain(tmp_path / "chat", plain([
            ("status", "thinking..."), ("chunk", "Hello "), ("sleep", 0.3),
            ("status", "retro: SYSINFO"), ("chunk", "**admin** \u2014 \u2713 caf\u00e9\n"),
            ("sleep", 0.3), ("chunk", "done."), ("status", "")]))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))

        # the brain got exactly the documented inbox entry
        [entry] = brain.entries
        assert brain.files_seen == ["web-42-1001.json"]
        ts = entry.pop("timestamp")
        assert isinstance(ts, float) and abs(ts - time.time()) < 60
        assert entry == {"host": "web-42", "seq": 1001, "prompt": job["prompt"], "source": "web",
                         "admin": ADMIN, "backend": ""}

        posts = site.replies(7)
        final = "Hello **admin** \u2014 \u2713 caf\u00e9\ndone."
        assert posts[0] == {"state": "working", "backend": "claude", "content": "",
                            "statusLine": wb.HANDED}
        assert posts[-1] == {"state": "done", "backend": "claude", "content": final,
                             "statusLine": ""}
        working = [p for p in posts[:-1] if p["state"] == "working"]
        contents = [p["content"] for p in working if "content" in p]
        assert any(c and c != final for c in contents), "the answer must stream, not arrive whole"
        assert all(final.startswith(c) for c in contents), contents
        assert "retro: SYSINFO" in [p.get("statusLine") for p in working]

        # every consumed file is gone, and so is the job record
        assert web_files(tmp_path / "chat") == []
        assert not (tmp_path / "state" / "jobs.json").exists()
        # every request carried the token, exactly
        assert site.auth and set(site.auth) == {f"Bearer {TOKEN}"}


def test_the_poll_payload_is_one_the_sites_validator_accepts(tmp_path):
    with FakeSite() as site:
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, None, lambda: len(site.polls) >= 2, timeout=10))
        for p in site.polls:
            assert set(p) == {"bridgeId", "version", "backends", "defaultBackend", "capacity",
                              "waitSeconds"}
            assert isinstance(p["bridgeId"], str) and 0 < len(p["bridgeId"]) <= 80
            assert "\n" not in p["bridgeId"]
            assert p["version"] == wb.VERSION and len(p["version"]) <= 40
            assert p["backends"] == [{"id": "claude", "label": "Claude", "kind": "claude"}]
            assert p["defaultBackend"] == "claude"
            assert p["capacity"] == 2 and p["waitSeconds"] == 1


def test_chunks_join_in_file_name_order_with_the_backend_note_first(tmp_path):
    def plan(entry):
        h, s = entry["host"], entry["seq"]
        return [("tag", "000003", "three."), ("tag", "000001", "one, "),
                ("tag", "000000", "[note] "), ("tag", "000002", "two, ")]

    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plan)
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
        assert site.final[7]["content"] == "[note] one, two, three."
        assert site.final[7]["state"] == "done"


def test_the_answer_is_not_done_until_two_quiet_seconds_pass(tmp_path):
    """A chunk landing just after the brain's file disappears still belongs in."""
    async def go():
        root = tmp_path / "chat"
        brain = FakeBrain(root, plain([]))
        bridge = make_bridge(tmp_path, "http://127.0.0.1:9", done_quiet_s=0.5)
        bridge._stop = asyncio.Event()
        brain.touch()
        job = wb.Job(reply_id=1, chat_id=5, seq=9, key="web-5", claimed_at=time.time(),
                     phase="active", inbox_written=True)
        bridge.jobs[1] = job

        async def late():
            await asyncio.sleep(0.25)
            brain.chunk("web-5", 9, "000001", "late but mine")
        posted = []

        async def fake_post(j, state, content=None, status=None, timeout=None):
            posted.append((state, content))
            return "ok"
        bridge.post_reply = fake_post
        await asyncio.gather(bridge._watch(job), late())
        return job

    job = run(go())
    assert job.phase == "finishing" and job.final_state == "done"
    assert job.final_content == "late but mine"


def test_the_newest_status_line_wins_and_a_same_millisecond_rewrite_is_seen(tmp_path):
    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    so = tmp_path / "chat" / "status_outbox"
    so.mkdir(parents=True)
    now_ms = int(time.time() * 1000)
    job = wb.Job(reply_id=1, chat_id=5, seq=9, key="web-5", claimed_at=time.time())

    def put(ms, text, key="web-5"):
        (so / f"{key}-{ms}.json").write_text(json.dumps({"host": key, "text": text}))

    put(now_ms - 60_000, "from the chat's previous message")
    put(now_ms + 1, "thinking...")
    put(now_ms + 5, "retro: SYSINFO")
    put(now_ms + 9, "another chat", key="web-55")
    assert bridge.scan(job) is True and job.status == "retro: SYSINFO"
    assert sorted(f.name for f in so.iterdir()) == [f"web-5-{now_ms + 5}.json",
                                                    f"web-55-{now_ms + 9}.json"]
    put(now_ms + 5, "bash: ls\nC:\\")          # the brain re-used the millisecond
    assert bridge.scan(job) is True and job.status == "bash: ls C:\\"
    assert bridge.scan(job) is False

    # a status file from before the job is the previous message's, never this one's
    job2 = wb.Job(reply_id=2, chat_id=6, seq=1, key="web-6", claimed_at=time.time())
    put(now_ms - 60_000, "stale", key="web-6")
    assert bridge.scan(job2) is False and job2.status == ""


# --- the brain is down ------------------------------------------------------------

def test_a_dead_brain_fails_the_job_at_once_and_never_gets_the_prompt(tmp_path):
    with FakeSite() as site:
        site.add()
        bridge = make_bridge(tmp_path, site.url)       # no heartbeat file at all
        assert run(drive(bridge, None, lambda: 7 in site.final))
        assert site.replies(7) == [{"state": "failed", "backend": "claude",
                                    "content": wb.BRAIN_DOWN, "statusLine": wb.BRAIN_DOWN}]
        assert wb.BRAIN_DOWN == "The fleet brain service is not running on the host."
        assert not (tmp_path / "chat" / "inbox").exists() or web_files(tmp_path / "chat") == []


@pytest.mark.parametrize("where", ["inbox", "inbox/queued"])
def test_a_brain_that_dies_before_the_job_starts_fails_it_and_takes_the_prompt_back(
        tmp_path, where):
    async def go():
        with FakeSite() as site:
            site.add()
            root = tmp_path / "chat"
            brain = FakeBrain(root, plain([]), beat=False)
            brain.touch()                            # alive when the job arrives
            bridge = make_bridge(tmp_path, site.url)
            task = asyncio.create_task(bridge.run())
            inbox = root / "inbox" / "web-42-1001.json"
            assert await until(inbox.exists, 10)
            if where != "inbox":                     # dispatched, then the brain died
                os.replace(inbox, root / where / inbox.name)
            old = time.time() - 600
            os.utime(brain.heartbeat, (old, old))
            ok = await until(lambda: 7 in site.final, 10)
            bridge.stop()
            await task
            return ok, site.replies(7), web_files(root)

    ok, posts, left = run(go())
    assert ok
    assert posts[-1]["state"] == "failed" and posts[-1]["content"] == wb.BRAIN_DOWN
    assert left == [], "a returning brain must not run what the admin was told failed"


def test_a_job_the_brain_vanishes_without_an_answer_is_failed_not_an_empty_success(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("vanish",)]))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
        final = site.final[7]
        assert final["state"] == "failed" and final["content"] == wb.NO_ANSWER


@pytest.mark.parametrize("ending,line", [("interrupted", "INTERRUPTED_LINE"),
                                         ("timeout", "TIMEOUT_LINE")])
def test_an_interrupted_or_timed_out_answer_ends_failed_with_the_brains_own_words(
        tmp_path, ending, line):
    notice = f"\n[{ending}: the brain's own notice]\n"
    steps = [("chunk", "partial answer"), ("sleep", 0.1), ("tag", ending, notice)]
    if ending == "interrupted":
        steps.append(("interrupt",))
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain(steps))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
        final = site.final[7]
        assert final["state"] == "failed"
        assert final["content"] == "partial answer" + notice
        assert final["statusLine"] == getattr(wb, line)


# --- the site stops wanting the answer ------------------------------------------

def test_a_409_stops_forwarding_and_the_brains_later_files_are_deleted(tmp_path):
    with FakeSite() as site:
        site.add()
        site.rule[7] = lambda n, body: 200 if n == 0 else 409   # cancelled after the first
        brain = FakeBrain(tmp_path / "chat", plain(
            [("chunk", "first"), ("sleep", 0.4), ("chunk", "second"), ("sleep", 0.4),
             ("chunk", "third"), ("status", "")]))
        bridge = make_bridge(tmp_path, site.url)
        root = tmp_path / "chat"

        def finished():
            return bridge.counts["dropped"] == 1

        assert run(drive(bridge, brain, finished))
        posts = site.replies(7)
        assert [p["state"] for p in posts] == ["working", "working"], posts
        assert web_files(root) == [], "a discarded job's files must not be left behind"
        assert brain.entries and not bridge.jobs


def test_a_job_cancelled_before_it_starts_never_reaches_the_brain(tmp_path):
    with FakeSite() as site:
        site.add()
        site.rule[7] = lambda n, body: 409
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "should never run")]))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: bridge.counts["dropped"] == 1))
        assert brain.entries == []
        assert len(site.replies(7)) == 1


# --- a 404 is a refused token OR a deleted reply (2026-11-30 review) ---------------
# The site's 404 body is the same for a missing/wrong token, a switched-off
# feature, an address shut out after 20 wrong tokens, and a reply it no longer
# has. A token rotated in secrets.env before the site's new revision is live
# made every in-flight job drop its answer.

OTHER_TOKEN = "rotated-" + "Q" * 40


def _refuse_for(site, seconds, when):
    """Change the site's token for `seconds` at the first request `when(path)`
    picks; returns a dict that gets the restore time."""
    state = {"armed": True}

    def before(path):
        if state["armed"] and when(path):
            state["armed"] = False
            site.token = OTHER_TOKEN

            def restore():
                time.sleep(seconds)
                site.token = TOKEN
                state["restored_at"] = time.time()
            threading.Thread(target=restore, daemon=True).start()
    site.before = before
    return state


def test_a_refused_token_mid_answer_holds_the_reply_and_loses_nothing(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "one "), ("sleep", 2.5),
                                                    ("chunk", "two")]))
        bridge = make_bridge(tmp_path, site.url, final_post_deadline_s=5)
        seen = {"n": 0}

        def second_reply_post(path):          # the token changes after the first update
            if path == "/api/brain-bridge/replies/7":
                seen["n"] += 1
                return seen["n"] == 3
            return False
        _refuse_for(site, 1.5, second_reply_post)
        assert run(drive(bridge, brain, lambda: 7 in site.final, timeout=15), timeout=40)
        assert site.final[7] == {"state": "done", "backend": "claude", "content": "one two",
                                 "statusLine": ""}
        assert bridge.counts == {"done": 1, "failed": 0, "dropped": 0, "lost": 0}
        refused_posts = [p for p in site.refused if "/replies/" in p]
        assert len(refused_posts) == 1, "a held reply posts nothing more until the token works"
        assert brain.entries and web_files(tmp_path / "chat") == []


def test_a_404_again_after_the_token_is_proven_means_the_reply_is_gone(tmp_path):
    with FakeSite() as site:
        site.add()
        site.rule[7] = lambda n, body: 200 if n == 0 else 404     # the chat was deleted
        brain = FakeBrain(tmp_path / "chat", plain(
            [("chunk", "first"), ("sleep", 0.4), ("chunk", "second"), ("sleep", 2.5),
             ("chunk", "third")]))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: bridge.counts["dropped"] == 1, timeout=15))
        posts = site.replies(7)
        assert len(posts) == 3, posts                # HANDED, the 404, ONE retry after a proof
        assert 7 not in site.final and not bridge.jobs
        assert web_files(tmp_path / "chat") == [], "a gone reply's files are deleted"


def test_a_404_on_the_first_update_keeps_the_prompt_until_the_token_works(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "answered")]))
        bridge = make_bridge(tmp_path, site.url)
        state = _refuse_for(site, 1.2, lambda path: path == "/api/brain-bridge/replies/7")
        assert run(drive(bridge, brain, lambda: 7 in site.final, timeout=15), timeout=40)
        assert site.final[7]["state"] == "done" and site.final[7]["content"] == "answered"
        [entry] = brain.entries
        assert entry["timestamp"] >= state["restored_at"], \
            "the brain got the prompt only once the site took the token again"
        assert site.replies(7)[0]["statusLine"] == wb.HANDED


def test_the_brain_is_checked_again_after_a_held_first_update(tmp_path):
    """A hold can last minutes; an older brain may have taken over meanwhile."""
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "never")]))
        bridge = make_bridge(tmp_path, site.url)
        features = tmp_path / "chat" / "processor.features.json"
        state = _refuse_for(site, 1.0, lambda path: path == "/api/brain-bridge/replies/7")
        rotate = site.before

        def before(path):
            rotate(path)
            if not state["armed"] and features.exists():
                features.unlink()                  # replaced by a brain from before web chats
        site.before = before
        assert run(drive(bridge, brain, lambda: 7 in site.final, timeout=15), timeout=40)
    assert site.final[7]["state"] == "failed" and site.final[7]["content"] == wb.BRAIN_TOO_OLD
    assert brain.entries == []


def test_a_held_final_update_is_not_timed_out_by_the_refusal(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "all of it")]))
        bridge = make_bridge(tmp_path, site.url, final_post_deadline_s=0.5)

        def first_final(path):
            return path == "/api/brain-bridge/replies/7" and bool(
                [p for p in site.replies(7) if p.get("content") == "all of it"])
        _refuse_for(site, 1.5, first_final)
        flaky = {"done": 0}

        def one_503_after_the_hold(n, body):          # a retryable failure right after it
            if body.get("state") == "done":
                flaky["done"] += 1
                return 503 if flaky["done"] == 1 else 200
            return 200
        site.rule[7] = one_503_after_the_hold
        assert run(drive(bridge, brain, lambda: 7 in site.final, timeout=15), timeout=40)
        assert site.final[7]["state"] == "done" and site.final[7]["content"] == "all of it"
        assert bridge.counts["lost"] == 0 and bridge.counts["dropped"] == 0
        assert flaky["done"] == 2, "the 503 was retried: held time is not deadline time"


def test_capacity_follows_the_jobs_in_flight(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "x"), ("sleep", 1.0)]))
        bridge = make_bridge(tmp_path, site.url, max_jobs=1)

        def after_the_job():
            return (7 in site.final and any(p["capacity"] == 0 for p in site.polls)
                    and site.polls[-1]["capacity"] == 1)

        assert run(drive(bridge, brain, after_the_job))
        caps = [(p["capacity"], p["waitSeconds"]) for p in site.polls]
        assert caps[0] == (1, 1)
        assert (0, 0) in caps, "a full bridge must still poll (liveness) with capacity 0"
        assert caps[-1] == (1, 1), "the slot must come back when the job ends"


# --- the token ---------------------------------------------------------------------

def test_the_token_never_reaches_a_log_line_in_process(tmp_path, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "ok")]))
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
    with FakeSite(token="the-site-expects-" + "x" * 30) as site:
        bridge = make_bridge(tmp_path / "b", site.url)
        assert run(drive(bridge, None, lambda: bridge.site_state == "refused", timeout=10))
    out, err = capfd.readouterr()
    for text in [caplog.text, out, err] + [r.getMessage() for r in caplog.records]:
        assert TOKEN not in text
    assert "site answered 404" in caplog.text
    status = (tmp_path / "b" / "chat" / "web-bridge.status.json").read_text()
    assert TOKEN not in status


def test_the_real_service_never_logs_or_prints_the_token(tmp_path):
    """The journal sees what the process writes: run the actual script (python3
    -I, as the unit does) through a job and a SIGTERM, at DEBUG."""
    async def go(site):
        root = tmp_path / "chat"
        brain = FakeBrain(root, plain([("chunk", "from the brain")]))
        btask = asyncio.create_task(brain.run())
        env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"),
               "LANPARTY_URL": site.url, wb.TOKEN_ENV: TOKEN, "RETRO_CHAT_ROOT": str(root),
               "BRAIN_BRIDGE_STATE_DIR": str(tmp_path / "state"),
               "RETRO_BRAIN_BACKENDS": str(tmp_path / "none.json"),
               "BRAIN_BRIDGE_LOG_LEVEL": "DEBUG"}
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(SCRIPT), env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            ok = await until(lambda: 7 in site.final, 20)
            proc.send_signal(signal.SIGTERM)
            out, err = await asyncio.wait_for(proc.communicate(), 20)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            btask.cancel()
        return ok, proc.returncode, out.decode(), err.decode()

    with FakeSite() as site:
        site.add()
        ok, rc, out, err = run(go(site), timeout=60)
        assert ok and site.final[7]["content"] == "from the brain"
    assert rc == 0, err[-2000:]
    assert TOKEN not in out and TOKEN not in err
    assert "job reply=7 chat=42 msg=1001" in err and "done after" in err
    assert "Is .124 up?" not in err, "prompt text must never reach the journal"
    status = json.loads((tmp_path / "chat" / "web-bridge.status.json").read_text())
    assert status["state"] == "stopped"


def test_no_token_means_no_request_is_ever_sent(tmp_path):
    with FakeSite() as site:
        bridge = make_bridge(tmp_path, site.url, token=None)
        assert run(drive(bridge, None, lambda: bridge.site_state == "no_token", timeout=5))
        time.sleep(0.3)
        assert site.auth == [], "a request without the token counts against this address"
    status = json.loads((tmp_path / "chat" / "web-bridge.status.json").read_text())
    assert status["state"] == "stopped"
    assert wb.TOKEN_ENV in bridge.last_error


def test_the_token_is_read_from_the_secrets_file_the_way_the_deploy_kit_reads_it(tmp_path):
    f = tmp_path / "secrets.env"
    f.write_text("# comment\n"
                 "OTHER='x y'\n"
                 f"{wb.TOKEN_ENV}=old-value-that-is-long-enough-1234567890\n"
                 "BROKEN=$(rm -rf /)\n"
                 f"export {wb.TOKEN_ENV}='{TOKEN}'  # rotated 2026-11-30\n")
    src = wb.TokenSource(env={}, secrets_file=f)
    assert src.get() == (TOKEN, None)
    assert src.where == str(f)
    # the environment wins over the file
    assert wb.TokenSource(env={wb.TOKEN_ENV: "e" * 40}, secrets_file=f).get()[0] == "e" * 40
    # shell quoting, as bash (and the kit's parser) read it
    assert wb.parse_env_value("'a b\"c'") == 'a b"c'
    assert wb.parse_env_value('"a\\"b\\\\c"') == 'a"b\\c'
    assert wb.parse_env_value("abc # trailing comment") == "abc"
    assert wb.parse_env_value("a\\ b") == "a b"
    for bad in ("$(cmd)", "a b", "'open", "x;y"):
        with pytest.raises(ValueError):
            wb.parse_env_value(bad)


def test_an_unusable_token_is_refused_without_quoting_it(tmp_path):
    f = tmp_path / "secrets.env"
    for value, word in (("short-one", "shorter than 32"), ("has a space " * 4, "spaces")):
        f.write_text(f"{wb.TOKEN_ENV}='{value}'\n")
        token, problem = wb.TokenSource(env={}, secrets_file=f).get()
        assert token is None and word in problem and value.strip() not in problem
    f.write_text(f"{wb.TOKEN_ENV}=$(oops)\n")
    token, problem = wb.TokenSource(env={}, secrets_file=f).get()
    assert token is None and "oops" not in problem
    token, problem = wb.TokenSource(env={}, secrets_file=tmp_path / "missing").get()
    assert token is None and wb.TOKEN_ENV in problem


def test_plain_http_carries_the_token_only_to_loopback():
    with pytest.raises(wb.ConfigError):
        wb.parse_site_url("http://retrogamecrew.com")
    with pytest.raises(wb.ConfigError):
        wb.parse_site_url("https://user:pw@retrogamecrew.com")
    with pytest.raises(wb.ConfigError):
        wb.parse_site_url("https://retrogamecrew.com/?x=1")
    assert wb.parse_site_url("https://retrogamecrew.com/")[4] == "https://retrogamecrew.com"
    assert wb.parse_site_url("http://127.0.0.1:8080")[1:3] == ("127.0.0.1", 8080)
    assert wb.parse_site_url("http://lan-site:8080", allow_http=True)[1] == "lan-site"
    s = wb.settings_from_env({})
    assert s.site_url == wb.DEFAULT_SITE == "https://retrogamecrew.com"
    assert s.root == Path("/tmp/retro-chat") and s.max_jobs == 2
    with pytest.raises(wb.ConfigError):
        wb.settings_from_env({"LANPARTY_URL": "http://retrogamecrew.com"})
    with pytest.raises(wb.ConfigError):
        wb.settings_from_env({"MAX_JOBS": "lots"})


# --- backing off ---------------------------------------------------------------------

def _sleeps(bridge, n):
    """Record the poll loop's sleeps instead of sleeping; stop after n."""
    seen = []

    async def fake_sleep(seconds):
        seen.append(seconds)
        if len(seen) >= n:
            bridge.stop()
    bridge._sleep = fake_sleep
    return seen


def test_network_errors_back_off_from_one_second_to_thirty(tmp_path):
    defaults = wb.Settings()
    bridge = make_bridge(tmp_path, refused_url(), backoff_min_s=defaults.backoff_min_s,
                         backoff_max_s=defaults.backoff_max_s)
    seen = _sleeps(bridge, 8)

    async def go():
        bridge._stop, bridge._slot = asyncio.Event(), asyncio.Event()
        await bridge._poll_loop()
    run(go())
    assert seen == [1, 2, 4, 8, 16, 30, 30, 30]


def test_a_refused_token_backs_off_far_below_the_sites_lockout(tmp_path):
    """20 wrong tokens in 15 minutes shut this address out - for the RIGHT token too."""
    defaults = wb.Settings()
    with FakeSite(token="something-else-entirely-" + "y" * 20) as site:
        bridge = make_bridge(tmp_path, site.url, auth_backoff_min_s=defaults.auth_backoff_min_s,
                             auth_backoff_max_s=defaults.auth_backoff_max_s)
        seen = _sleeps(bridge, 6)

        async def go():
            bridge._stop, bridge._slot = asyncio.Event(), asyncio.Event()
            await bridge._poll_loop()
        run(go())
    assert seen == [60, 120, 240, 300, 300, 300]
    tries, t = 0, 0.0
    for s in seen + [300] * 10:
        if t > 900:
            break
        tries, t = tries + 1, t + s
    assert tries < 20


# --- what the site is told about backends ------------------------------------------

def test_the_backend_list_fits_the_sites_rules_and_marks_unreachable_models():
    rows = [{"id": "claude", "label": "Claude", "kind": "claude", "reachable": True},
            {"id": "spark-qwen3-14b", "label": "qwen3:14b on SPARK", "kind": "ollama",
             "reachable": False},
            {"id": "Bad Id", "label": "x", "kind": "ollama"},
            {"id": "long", "label": "\U0001F680" * 50, "kind": "ollama", "reachable": None},
            {"id": "claude", "label": "dup", "kind": "claude"}]
    rows += [{"id": f"m{i}", "label": f"m{i}", "kind": "ollama"} for i in range(30)]
    out, default = wb.site_backends(rows, "spark-qwen3-14b")
    assert len(out) == 20 and default == "spark-qwen3-14b"
    assert out[1]["label"] == "qwen3:14b on SPARK (unreachable)"
    assert "Bad Id" not in [b["id"] for b in out]
    assert len(out[2]["label"].encode("utf-16-le")) // 2 <= 80          # an emoji counts 2
    assert [b["id"] for b in out].count("claude") == 1
    for b in out:
        assert wb.SITE_ID_RE.fullmatch(b["id"]) and wb.SITE_KIND_RE.fullmatch(b["kind"])
    assert wb.site_backends([], "x") == ([wb.CLAUDE_ROW], "claude")


def test_the_backend_view_reads_the_shared_registry_and_probes_local_models(tmp_path):
    with FakeOllama([], models=["qwen3:14b"]) as up:
        cfg = {"default": "claude", "backends": [
            {"id": "claude", "kind": "claude", "label": "Claude"},
            {"id": "up-qwen", "kind": "ollama", "label": "qwen3:14b up", "url": up.url,
             "model": "qwen3:14b"},
            {"id": "down-qwen", "kind": "ollama", "label": "qwen3:14b down",
             "url": refused_url(), "model": "qwen3:14b"}]}
        path = tmp_path / "backends.json"
        path.write_text(json.dumps(cfg))
        wb.backends.clear_probe_cache()
        view = wb.BackendsView(registry=wb.backends.Registry(path=path), probe=True)
        run(view.refresh())
    assert [r["label"] for r in view.rows] == ["Claude", "qwen3:14b up",
                                               "qwen3:14b down (unreachable)"]
    assert view.default_id == "claude"
    assert view.effective("") == "claude"
    assert view.effective("down-qwen") == "down-qwen"
    assert view.effective("no-such-model") == "claude"
    # no registry at all -> Claude only, never a crash
    bare = wb.BackendsView(registry=None, probe=False)
    run(bare.refresh())
    assert bare.rows == [wb.CLAUDE_ROW] and bare.effective("x") == "claude"


def test_a_reply_names_the_backend_that_answers(tmp_path):
    path = tmp_path / "backends.json"
    path.write_text(json.dumps({"default": "claude", "backends": [
        {"id": "claude", "kind": "claude"},
        {"id": "local-q", "kind": "ollama", "url": "http://127.0.0.1:9", "model": "qwen3:14b"}]}))
    with FakeSite() as site:
        site.add(backend="local-q")
        site.add(replyId=8, userMessageId=1002, chatId=43, backend="gone-model")
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "ok")]))
        bridge = make_bridge(tmp_path, site.url, backends_json=path)
        assert run(drive(bridge, brain, lambda: 7 in site.final and 8 in site.final))
    assert {e["host"]: e["backend"] for e in brain.entries} == {"web-42": "local-q",
                                                                "web-43": "gone-model"}
    assert site.final[7]["backend"] == "local-q"
    assert site.final[8]["backend"] == "claude"


def test_a_reply_answered_by_the_brains_fallback_is_labelled_with_it(tmp_path):
    """The chat asked for (or defaulted to) a local model that was not available;
    the brain's note chunk names the backend that answered instead, and the site
    must label the reply with THAT one - not the model the chat asked for."""
    path = tmp_path / "backends.json"
    path.write_text(json.dumps({"default": "spark-ds", "fallback": "claude", "backends": [
        {"id": "spark-ds", "kind": "openai", "url": "http://127.0.0.1:9", "model": "m"},
        {"id": "claude", "kind": "claude"}]}))
    with FakeSite() as site:
        site.add()                                            # the default
        site.add(replyId=8, userMessageId=1002, chatId=43, backend="spark-ds")
        site.add(replyId=9, userMessageId=1003, chatId=44, backend="spark-ds")
        note = "[DeepSeek is not answering right now (connection refused) - answering with Claude.]\n"

        def plan(entry):
            if entry["host"] == "web-44":
                return [("chunk", "DeepSeek answered")]       # no note: no change
            return [("by", "claude", note), ("chunk", "Claude answered"),
                    ("by", "Not An Id!", "x")]                # an unusable id is ignored
        brain = FakeBrain(tmp_path / "chat", plan)
        bridge = make_bridge(tmp_path, site.url, backends_json=path)
        assert run(drive(bridge, brain, lambda: {7, 8, 9} <= set(site.final)))
    assert site.final[7]["backend"] == "claude" and site.final[8]["backend"] == "claude"
    assert site.final[9]["backend"] == "spark-ds"
    assert site.final[7]["content"].startswith(note.strip())


# --- one brain conversation per site chat -----------------------------------------

def test_one_chat_is_one_key_and_a_recycled_chat_id_starts_fresh(tmp_path, caplog):
    keys = wb.ChatKeys(tmp_path / "chats.json")
    assert keys.key_for(5, 10, True) == "web-5"
    assert keys.key_for(5, 11, False) == "web-5"          # a follow-up resumes it
    assert keys.key_for(5, 50, True) == "web-5_1"         # the site's ids started again
    assert "seen that id before" in caplog.text
    assert wb.ChatKeys(tmp_path / "chats.json").key_for(5, 51, False) == "web-5_1"
    assert wb.ChatKeys(tmp_path / "chats.json").key_for(6, 60, False) == "web-6"


def test_a_reset_that_repeats_the_first_message_id_too_still_starts_fresh(tmp_path):
    """2026-11-30 review: recreated tables restart BOTH identity sequences, so the
    first chat after a reset is chat 1 / message 1 - exactly the old database's
    first chat. The guard skipped equal first-message ids and handed the new
    chat the old one's brain conversation (another admin's, possibly)."""
    before = wb.ChatKeys(tmp_path / "chats.json")
    assert before.key_for(1, 1, True) == "web-1"
    assert before.key_for(1, 2, False) == "web-1"
    after = wb.ChatKeys(tmp_path / "chats.json")            # the site was rebuilt meanwhile
    assert after.key_for(1, 1, True) == "web-1_1"
    assert after.key_for(1, 2, False) == "web-1_1", "the new chat's follow-ups stay on its key"
    assert wb.ChatKeys(tmp_path / "chats.json").key_for(1, 1, True) == "web-1_2"
    brain_key = re.compile(r"web-[A-Za-z0-9][A-Za-z0-9_-]{0,63}")   # retro_chat_brain._WEB_KEY_RE
    for k in ("web-5", "web-5_1", f"web-{2**62}_99"):
        assert brain_key.fullmatch(k)


# --- restarts ----------------------------------------------------------------------------

def test_a_restarted_bridge_carries_on_without_losing_or_doubling_text(tmp_path):
    root = tmp_path / "chat"

    async def go(site):
        brain = FakeBrain(root, plain([("chunk", "one "), ("sleep", 0.6), ("chunk", "two "),
                                       ("sleep", 0.6), ("chunk", "three")]))
        btask = asyncio.create_task(brain.run())
        first = make_bridge(tmp_path, site.url)
        t1 = asyncio.create_task(first.run())
        await until(lambda: any(p.get("content") == "one " for p in site.replies(7)), 10)
        first.stop()
        await t1                                   # SIGTERM: saved for the next run
        saved = json.loads((tmp_path / "state" / "jobs.json").read_text())
        await asyncio.sleep(0.8)                   # the brain carries on meanwhile
        second = make_bridge(tmp_path, site.url)
        t2 = asyncio.create_task(second.run())
        ok = await until(lambda: 7 in site.final, 10)
        second.stop()
        await t2
        btask.cancel()
        return ok, saved

    with FakeSite() as site:
        site.add()
        ok, saved = run(go(site), timeout=60)
        assert ok
        assert site.final[7] == {"state": "done", "backend": "claude",
                                 "content": "one two three", "statusLine": ""}
    [job] = saved["jobs"]
    assert job["reply_id"] == 7 and job["phase"] == "active" and job["key"] == "web-42"
    assert "prompt" not in job and "admin" not in job, "the prompt is never saved"
    assert web_files(root) == []


def test_a_chunk_file_is_deleted_only_after_the_saved_state_holds_its_text(tmp_path):
    """The crash-safety ordering: save, THEN delete. A bridge killed between the
    two must neither lose a chunk nor take it twice after the restart."""
    out = tmp_path / "chat" / "outbox"
    out.mkdir(parents=True)

    def put(tag, text):
        (out / f"web-5-9-{tag}.json").write_text(
            json.dumps({"host": "web-5", "seq": 9, "chunks": [text], "stream": True}))

    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    job = wb.Job(reply_id=1, chat_id=5, seq=9, key="web-5", claimed_at=time.time(),
                 phase="active", inbox_written=True)
    bridge.jobs[1] = job
    put("000001", "hello")
    assert bridge.scan(job) and job.content == "hello"
    assert (out / "web-5-9-000001.json").exists(), "deleted before its text was saved"
    bridge.persist(force=True)
    [saved] = json.loads((tmp_path / "state" / "jobs.json").read_text())["jobs"]
    assert saved["content"] == "hello" and saved["max_tag"] == 1
    assert not (out / "web-5-9-000001.json").exists()

    # killed after the save but before the delete: the file is back on disk
    put("000001", "hello")
    put("000002", " world")
    again = make_bridge(tmp_path, "http://127.0.0.1:9")
    [job2] = again.recover()
    again.scan(job2)
    assert job2.content == "hello world"
    again.persist(force=True)
    assert sorted(p.name for p in out.iterdir()) == []


def _failing_saves(monkeypatch):
    real = wb.write_json_atomic

    def boom(path, obj, mode=0o600):
        if str(path).endswith("jobs.json"):
            raise OSError(28, "No space left on device")
        return real(path, obj, mode)
    monkeypatch.setattr(wb, "write_json_atomic", boom)
    return lambda: monkeypatch.setattr(wb, "write_json_atomic", real)


def test_a_failed_save_keeps_the_chunk_files_it_was_meant_to_cover(tmp_path, monkeypatch, caplog):
    """2026-11-30 review: persist() logged a failed save and deleted the chunks
    anyway; a restart then carried on from the older save and posted an answer
    with its middle missing - over the fuller one the site already had."""
    out = tmp_path / "chat" / "outbox"
    out.mkdir(parents=True)

    def put(tag, text):
        (out / f"web-5-9-{tag}.json").write_text(
            json.dumps({"host": "web-5", "seq": 9, "chunks": [text], "stream": True}))

    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    job = wb.Job(reply_id=1, chat_id=5, seq=9, key="web-5", claimed_at=time.time(),
                 phase="active", inbox_written=True)
    bridge.jobs[1] = job
    put("000001", "hello ")
    bridge.scan(job)
    assert bridge.persist(force=True) is True
    put("000002", "brave ")
    bridge.scan(job)
    restore = _failing_saves(monkeypatch)
    assert bridge.persist(force=True) is False
    assert bridge.persist(force=True) is False         # the next try fails too: logged once
    assert (out / "web-5-9-000002.json").exists(), "deleted although no save holds its text"
    assert caplog.text.count("cannot save the bridge's jobs") == 1
    restore()
    put("000003", "world")
    again = make_bridge(tmp_path, "http://127.0.0.1:9")    # the bridge restarts here
    [job2] = again.recover()
    again.scan(job2)
    assert job2.content == "hello brave world"
    assert again.persist(force=True) is True and not list(out.iterdir())


def test_finish_never_deletes_text_a_failed_save_does_not_hold(tmp_path, monkeypatch):
    out = tmp_path / "chat" / "outbox"
    out.mkdir(parents=True)
    (out / "web-5-9-000001.json").write_text(
        json.dumps({"host": "web-5", "seq": 9, "chunks": ["x"], "stream": True}))
    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    job = wb.Job(reply_id=1, chat_id=5, seq=9, key="web-5", claimed_at=time.time(),
                 phase="active", inbox_written=True)
    bridge.jobs[1] = job
    bridge.scan(job)
    _failing_saves(monkeypatch)

    async def ok(j, state, content=None, status=None, timeout=None):
        return "ok"
    bridge.post_reply = ok
    bridge._set_final(job, "done", None, "", discard=False)

    async def go():
        bridge._stop = asyncio.Event()
        await bridge._finish(job)
    run(go())
    assert job.phase == "done" and job.outcome == "done"
    assert (out / "web-5-9-000001.json").exists()


@pytest.mark.parametrize("body", ["[]", '"x"', "5", "null", '{"jobs": 5}', '{"jobs": "x"}'])
def test_a_jobs_file_of_the_wrong_shape_is_set_aside_not_a_crash_loop(tmp_path, caplog, body):
    """recover() runs before the supervised loops: an exception there ended the
    process, and Restart=always made that a crash loop every 5 s."""
    state = tmp_path / "state"
    state.mkdir()
    (state / "jobs.json").write_text(body)
    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    assert bridge.recover() == []
    assert not (state / "jobs.json").exists() and (state / "jobs.json.broken").exists()
    assert "is unreadable" in caplog.text


def test_a_brain_from_before_web_chats_never_gets_a_web_prompt(tmp_path):
    """The heartbeat cannot tell an old brain from a web-aware one, and an old
    brain answers web-<chatId> like a retro PC - and logs the prompt's start."""
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "never")]), web=False)
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
        status = json.loads((tmp_path / "chat" / "web-bridge.status.json").read_text())
    assert site.final[7] == {"state": "failed", "backend": "claude",
                             "content": wb.BRAIN_TOO_OLD, "statusLine": wb.BRAIN_TOO_OLD}
    assert "restart retro-chat-brain" in wb.BRAIN_TOO_OLD
    assert brain.entries == [] and web_files(tmp_path / "chat") == []
    assert "predates web chats" in status["brainWebProblem"]


def test_a_web_declaration_counts_only_while_its_process_runs(tmp_path):
    root = tmp_path / "chat"
    bridge = make_bridge(tmp_path, "http://127.0.0.1:9", root=root)
    assert "predates web chats" in bridge.brain_web_problem()
    declare_web(root)
    assert bridge.brain_web_problem() is None
    gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                          capture_output=True, text=True).stdout.strip()
    declare_web(root, pid=int(gone), starttime=12345)
    assert "no longer running" in bridge.brain_web_problem()
    declare_web(root, starttime=wb.proc_starttime(os.getpid()) + 1)    # a recycled pid
    assert "no longer running" in bridge.brain_web_problem()
    declare_web(root, starttime=None)                  # no start time: the cmdline decides
    assert "not a running retro_chat_brain.py" in bridge.brain_web_problem()
    stand_in = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                 "retro_chat_brain.py"])
    try:
        for _ in range(100):
            if wb.proc_runs_brain(stand_in.pid):
                break
            time.sleep(0.02)
        declare_web(root, pid=stand_in.pid, starttime=None)
        assert bridge.brain_web_problem() is None
    finally:
        stand_in.kill()
        stand_in.wait()
    (root / "processor.features.json").write_text('{"web": 0, "pid": 1}')
    assert "does not declare" in bridge.brain_web_problem()
    (root / "processor.features.json").write_text("{not json")
    assert "unreadable" in bridge.brain_web_problem()


def test_a_long_silent_brain_run_still_sends_keepalives(tmp_path):
    """The site fails a reply nobody updated for 20 minutes; a brain run may be
    quiet for most of its 900 s. With nothing new, the bridge still POSTs."""
    assert wb.Settings().keepalive_s <= 45
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "x"), ("sleep", 2.2),
                                                    ("chunk", "y")]))
        bridge = make_bridge(tmp_path, site.url, keepalive_s=0.5)
        assert run(drive(bridge, brain, lambda: 7 in site.final))
    bare = [p for p in site.replies(7) if p == {"state": "working", "backend": "claude"}]
    assert len(bare) >= 2, site.replies(7)
    assert site.final[7]["content"] == "xy"


def test_the_defaults_are_the_specs():
    d = wb.Settings()
    assert (d.post_min_interval_s, d.done_quiet_s, d.heartbeat_stale_s) == (1.5, 2.0, 120.0)
    assert (d.poll_wait_s, d.backoff_min_s, d.backoff_max_s) == (25, 1.0, 30.0)
    assert d.keepalive_s <= 45 and d.max_jobs == 2
    assert d.root == Path("/tmp/retro-chat")
    assert d.status_file == Path("/tmp/retro-chat/web-bridge.status.json")
    assert d.job_hard_cap_s > 900, "the brain's own cap is 900 s - never cut it off first"
    assert d.state_dir == Path.home() / ".retro-fleet" / "brain-web-bridge"


def test_a_job_from_before_a_host_reboot_is_reported_failed_at_once(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    saved = wb.Job(reply_id=7, chat_id=42, seq=1001, key="web-42", claimed_at=time.time(),
                   phase="active", inbox_written=True, content="half an answer")
    (state / "jobs.json").write_text(json.dumps(
        {"version": 1, "bootId": "a-boot-that-is-over", "root": str(tmp_path / "chat"),
         "jobs": [saved.state()]}))
    with FakeSite() as site:
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, None, lambda: 7 in site.final))
    final = site.final[7]
    assert final["state"] == "failed"
    assert final["content"] == f"half an answer\n\n[{wb.HOST_RESTARTED}]"
    assert not (state / "jobs.json").exists()


# --- a bug must never leave a live process that no longer polls -------------------------

def test_an_error_inside_the_poll_loop_is_logged_and_polling_carries_on(tmp_path, caplog):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "fine")]))
        bridge = make_bridge(tmp_path, site.url)
        real, calls = bridge.poll_body, []

        def flaky(cap):
            calls.append(cap)
            if len(calls) == 1:
                raise RuntimeError("boom")
            return real(cap)
        bridge.poll_body = flaky
        bridge.keys.key_for = lambda *a: (_ for _ in ()).throw(KeyError("map broke"))
        assert run(drive(bridge, brain, lambda: 7 in site.final))
    assert site.final[7]["content"] == "fine"
    assert brain.entries[0]["host"] == "web-42", "a broken key map falls back to web-<chatId>"
    assert "poll loop error" in caplog.text and "chat key map failed" in caplog.text


def test_a_background_loop_that_dies_is_restarted(tmp_path, caplog):
    with FakeSite() as site:
        bridge = make_bridge(tmp_path, site.url)
        status = tmp_path / "chat" / "web-bridge.status.json"
        real, starts = bridge._status_loop, []

        async def dies_once():
            starts.append(1)
            if len(starts) == 1:
                raise RuntimeError("status loop bug")
            await real()
        bridge._status_loop = dies_once

        def restarted():
            return len(starts) >= 2 and status.exists()
        assert run(drive(bridge, None, restarted, timeout=10))
    assert "status loop ended unexpectedly" in caplog.text


def test_a_damaged_saved_job_or_key_map_is_skipped_not_fatal(tmp_path, caplog):
    state = tmp_path / "state"
    state.mkdir()
    good = wb.Job(reply_id=7, chat_id=42, seq=1001, key="web-42", claimed_at=time.time(),
                  phase="finishing", final_state="done", final_content="ok").state()
    bad_type = dict(good, reply_id=8, content=5)
    bad_key = dict(good, reply_id=9, key="../../etc/passwd")
    bad_id = dict(good, reply_id=-1)
    (state / "jobs.json").write_text(json.dumps(
        {"version": 1, "bootId": wb.boot_id(), "root": str(tmp_path / "chat"),
         "jobs": [good, bad_type, bad_key, bad_id, "junk"]}))
    (state / "chats.json").write_text(json.dumps({"chats": {"42": {"gen": "x"}}}))
    bridge = make_bridge(tmp_path, "http://127.0.0.1:9")
    assert [j.reply_id for j in bridge.recover()] == [7]
    assert caplog.text.count("dropping an unreadable saved job") == 4
    assert bridge.keys.key_for(42, 1, False) == "web-42"
    assert "damaged" in caplog.text


# --- limits --------------------------------------------------------------------------------

def test_an_answer_past_the_sites_limit_is_cut_with_a_note():
    job = wb.Job(reply_id=1, chat_id=1, seq=1, key="web-1")
    job.add_text("a" * 99_990)
    job.add_text("b" * 50)
    job.add_text("c" * 10)
    assert len(job.content) == wb.MAX_REPLY and job.truncated
    assert job.content.endswith(wb.CUT_NOTE)
    assert job.content[:-len(wb.CUT_NOTE)] == \
        ("a" * 99_990 + "b" * 50)[:wb.MAX_REPLY - len(wb.CUT_NOTE)]
    assert wb.clean_text("a\x00b\ud800c") == "ab\ufffdc"
    assert wb.status_line("one\ntwo\tthree" + "x" * 500) == ("one two three" + "x" * 500)[:400]


def test_a_job_the_site_sent_garbled_is_failed_visibly_not_dropped(tmp_path):
    with FakeSite() as site:
        site.add(chatId="not-a-number")
        bridge = make_bridge(tmp_path, site.url)
        assert run(drive(bridge, None, lambda: 7 in site.final))
    assert site.final[7]["state"] == "failed" and site.final[7]["content"] == wb.BAD_JOB


# --- the HTTP client -----------------------------------------------------------------------

def _raw_server(responses, seen):
    """An asyncio server answering each connection with the next raw response."""
    async def handle(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        n = int(re.search(rb"Content-Length: (\d+)", head).group(1))
        seen.append((head, await reader.readexactly(n)))
        for part in responses.pop(0):
            writer.write(part)
            await writer.drain()
            await asyncio.sleep(0.01)
        writer.close()
    return asyncio.start_server(handle, "127.0.0.1", 0)


def test_the_http_client_reads_every_framing_and_never_follows_a_redirect():
    body = json.dumps({"job": None, "x": "\u2713"}).encode()
    gz = gzip.compress(body)
    hdr = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
    responses = [
        [hdr + b"Content-Length: %d\r\n\r\n" % len(body) + body],
        [hdr + b"Transfer-Encoding: chunked\r\n\r\n",
         b"%x\r\n" % 5 + body[:5] + b"\r\n", b"%x;ext=1\r\n" % (len(body) - 5) + body[5:]
         + b"\r\n", b"0\r\nX-Trailer: 1\r\n\r\n"],
        [hdr + b"Connection: close\r\n\r\n" + body[:7], body[7:]],
        [hdr + b"Content-Encoding: gzip\r\nContent-Length: %d\r\n\r\n" % len(gz) + gz],
        [b"HTTP/1.1 302 Found\r\nLocation: http://evil.example/\r\nContent-Length: 0\r\n\r\n"],
    ]
    seen = []

    async def go():
        server = await _raw_server(responses, seen)
        port = server.sockets[0].getsockname()[1]
        site = wb.parse_site_url(f"http://127.0.0.1:{port}")
        out = []
        async with server:
            for _ in range(5):
                out.append(await wb.http_post_json(site, "/api/brain-bridge/poll",
                                                   {"capacity": 1, "t": "\u00e9"}, TOKEN, 5))
        return out

    out = run(go())
    for status, data in out[:4]:
        assert status == 200 and data == {"job": None, "x": "\u2713"}
    assert out[4] == (302, None)
    assert len(seen) == 5, "a redirect must never be followed (it would carry the token)"
    head, payload = seen[0]
    assert head.startswith(b"POST /api/brain-bridge/poll HTTP/1.1\r\n")
    assert f"Authorization: Bearer {TOKEN}".encode() in head
    assert json.loads(payload.decode("utf-8")) == {"capacity": 1, "t": "\u00e9"}


def test_the_http_client_reports_a_dead_or_silent_site_as_a_network_error():
    async def go():
        with pytest.raises(wb.NetError):
            await wb.http_post_json(wb.parse_site_url(refused_url()), "/x", {}, TOKEN, 3)

        async def silent(reader, writer):
            await reader.read()                      # never answers; ends when the client hangs up
            writer.close()
        server = await asyncio.start_server(silent, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        async with server:
            t = time.monotonic()
            with pytest.raises(wb.NetError, match="no answer within"):
                await wb.http_post_json(wb.parse_site_url(f"http://127.0.0.1:{port}"), "/x",
                                        {}, TOKEN, 0.5)
            return time.monotonic() - t
    assert run(go()) < 3


# --- the contract with the REAL brain -------------------------------------------------------

def test_the_bridge_and_the_real_brain_agree_on_the_file_contract(tmp_path, monkeypatch):
    """scripts/retro_chat_brain.py (on a stub Agent SDK) takes the bridge's inbox
    file and answers through its own outbox code: the admin gets the answer
    verbatim - Unicode and Markdown intact - and nothing is left behind."""
    reply = "**Fleet**: .124 is up \u2014 \u2713 caf\u00e9\n```\nSYSINFO ok\n```\n"
    prompts = []

    async def behave(account, prompt, client):
        prompts.append(prompt)
        return answer(mod.sdk, reply)

    mod = load_brain(tmp_path, monkeypatch, behave, tag="realbrain")
    assert mod.write_features(), "the real brain declares web chats (its main() does this)"

    async def go(site):
        brain = mod.Brain(mod.AccountManager(), mod.SessionStore(mod.SESSIONS_FILE),
                          mod.SessionPool())

        async def brain_loop():
            while True:
                mod.beat()
                brain.dispatch()
                await asyncio.sleep(0.01)
        loop_task = asyncio.create_task(brain_loop())
        bridge = make_bridge(tmp_path, site.url, root=mod.ROOT)
        try:
            return await drive(bridge, None, lambda: 7 in site.final, timeout=20)
        finally:
            loop_task.cancel()
            for t in brain.tasks.values():
                t.cancel()

    with FakeSite() as site:
        site.add(prompt="How is .124?")
        assert run(go(site), timeout=60)
        final = site.final[7]
    assert prompts == ["How is .124?"]
    assert final == {"state": "done", "backend": "claude", "content": reply, "statusLine": ""}
    assert mod.WEB_ADMINS["web-42"] == {"id": "3", "name": "Perry", "email": "perry@example.com"}
    assert web_files(mod.ROOT) == []


# --- the service files ---------------------------------------------------------------------

def test_the_unit_restarts_always_starts_after_the_brain_and_holds_no_secret():
    text = UNIT.read_text()
    lines = [ln.strip() for ln in text.splitlines()]
    assert "Restart=always" in lines
    after = next(ln for ln in lines if ln.startswith("After="))
    assert "retro-chat-brain.service" in after
    exec_start = next(ln for ln in lines if ln.startswith("ExecStart="))
    assert exec_start.endswith("/scripts/retro_brain_web_bridge.py")
    assert "/usr/bin/python3 -I " in exec_start
    assert "WantedBy=default.target" in lines         # a --user unit
    assert not any(re.match(r"Environment=.*(TOKEN|SECRET|PASSWORD)", ln) for ln in lines)
    assert UNIT.name == "retro-brain-web-bridge.service"
    # a configuration error (exit 2) or a second instance (exit 3) stays failed,
    # visibly, instead of restart-looping every 5 s
    assert "RestartPreventExitStatus=2 3" in lines


def _fake_bin(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls.log"
    for name, out in (("systemctl", ""), ("loginctl", "Linger=yes")):
        p = bin_dir / name
        p.write_text(f"#!/bin/sh\necho \"{name} $*\" >> '{calls}'\necho '{out}'\n")
        p.chmod(0o755)
    return bin_dir, calls


def _fake_repo(tmp_path, name="repo"):
    repo = tmp_path / name
    (repo / "scripts").mkdir(parents=True)
    for f in ("retro_brain_web_bridge.py", "retro_brain_backends.py",
              "retro-brain-web-bridge.service"):
        (repo / "scripts" / f).write_text((REPO / "scripts" / f).read_text())
    return repo


def _install(tmp_path, *args, repo=None):
    bin_dir, calls = _fake_bin(tmp_path) if not (tmp_path / "bin").exists() else \
        (tmp_path / "bin", tmp_path / "calls.log")
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "home" / ".config"),
           "PATH": f"{bin_dir}:/usr/bin:/bin", "BRIDGE_PYTHON": sys.executable,
           "USER": "tester", wb.TOKEN_ENV: TOKEN}
    argv = ["bash", str(INSTALLER)] + (["--repo", str(repo)] if repo else []) + list(args)
    p = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    log = calls.read_text().splitlines() if calls.exists() else []
    return p, log


def test_the_installer_enables_the_unit_but_never_starts_it_unless_asked(tmp_path):
    repo = _fake_repo(tmp_path)
    p, calls = _install(tmp_path, "--dry-run", "--start", repo=repo)
    assert p.returncode == 0, p.stderr
    assert not [c for c in calls if c.startswith("systemctl")], "a dry run changes nothing"
    assert "would run: systemctl --user restart retro-brain-web-bridge" in p.stdout
    assert not (tmp_path / "home" / ".config" / "systemd").exists()

    p, calls = _install(tmp_path, repo=repo)
    assert p.returncode == 0, p.stderr
    unit = tmp_path / "home" / ".config" / "systemd" / "user" / "retro-brain-web-bridge.service"
    exec_start = [ln for ln in unit.read_text().splitlines() if ln.startswith("ExecStart=")]
    assert exec_start == [f"ExecStart={sys.executable} -I {repo}/scripts/retro_brain_web_bridge.py"]
    assert "systemctl --user daemon-reload" in calls
    assert "systemctl --user enable retro-brain-web-bridge" in calls
    assert not any(re.search(r"\b(start|restart)\b", c) for c in calls if c.startswith("systemctl")), calls
    assert "NOT started" in p.stdout
    # the unit does not inherit the installer's environment: the check says the
    # token is missing (no secrets file in this HOME) - without ever printing it
    assert "MISSING" in p.stdout and TOKEN not in p.stdout + p.stderr

    p, calls = _install(tmp_path, "--start", repo=repo)
    assert p.returncode == 0, p.stderr
    assert "systemctl --user restart retro-brain-web-bridge" in calls

    p, calls = _install(tmp_path, "--uninstall", repo=repo)
    assert p.returncode == 0, p.stderr
    assert "systemctl --user disable --now retro-brain-web-bridge" in calls
    assert not unit.exists()


def test_the_installer_refuses_to_point_the_unit_at_a_worktree(tmp_path):
    repo = _fake_repo(tmp_path, name="x/.claude/worktrees/topic")
    p, calls = _install(tmp_path, repo=repo)
    assert p.returncode != 0 and "worktree" in p.stderr
    assert calls == [], "nothing may be installed from a checkout that will be deleted"
    p, calls = _install(tmp_path, "--allow-worktree", repo=repo)
    assert p.returncode == 0, p.stderr


def test_the_check_and_probe_commands_never_print_the_token(tmp_path):
    with FakeSite() as site:
        env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "LANPARTY_URL": site.url,
               wb.TOKEN_ENV: TOKEN, "RETRO_CHAT_ROOT": str(tmp_path / "chat"),
               "BRAIN_BRIDGE_STATE_DIR": str(tmp_path / "state"),
               "RETRO_BRAIN_BACKENDS": str(tmp_path / "none.json")}
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--probe"], env=env,
                           capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stderr
        assert "token:       present" in p.stdout and "accepted the token" in p.stdout
        assert TOKEN not in p.stdout + p.stderr
        assert [b["capacity"] for b in site.polls] == [0]
        env[wb.TOKEN_ENV] = "tiny-t0ken"
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--check"], env=env,
                           capture_output=True, text=True, timeout=60)
        assert p.returncode == 1 and "MISSING" in p.stdout and "tiny-t0ken" not in p.stdout


def test_a_second_bridge_on_the_same_state_will_not_start(tmp_path):
    """Two bridges sharing one jobs.json would overwrite each other's jobs."""
    fd = wb.single_instance(tmp_path / "state")
    assert fd is not None
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), wb.TOKEN_ENV: TOKEN,
           "LANPARTY_URL": "http://127.0.0.1:9", "RETRO_CHAT_ROOT": str(tmp_path / "chat"),
           "BRAIN_BRIDGE_STATE_DIR": str(tmp_path / "state")}
    p = subprocess.run([sys.executable, "-I", str(SCRIPT)], env=env, capture_output=True,
                       text=True, timeout=60)
    assert p.returncode == 3 and "already running" in p.stderr
    os.close(fd)
    again = wb.single_instance(tmp_path / "state")
    assert again is not None, "the lock must be free once its holder is gone"
    os.close(again)


def test_the_status_file_says_what_host_duties_needs_and_nothing_secret(tmp_path):
    with FakeSite() as site:
        site.add()
        brain = FakeBrain(tmp_path / "chat", plain([("chunk", "ok")]))
        bridge = make_bridge(tmp_path, site.url)
        holder = {}

        def done():
            if 7 in site.final:
                holder["status"] = json.loads(
                    (tmp_path / "chat" / "web-bridge.status.json").read_text())
                return holder["status"]["jobs"]["done"] == 1
            return False

        assert run(drive(bridge, brain, done))
    st = holder["status"]
    assert st["state"] == "ok" and st["site"] == site.url
    assert time.time() - st["siteOkAt"] < 30 and time.time() - st["updatedAt"] < 30
    assert st["maxJobs"] == 2 and st["defaultBackend"] == "claude"
    assert TOKEN not in json.dumps(st)

    spec = importlib.util.spec_from_file_location(
        "host_duties_t", REPO / "scripts" / "fleet" / "host-duties.py")
    hd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hd)
    path = tmp_path / "st.json"
    path.write_text(json.dumps(st))
    assert hd.check_web_bridge(str(path), now=st["updatedAt"] + 1)["state"] == "ok"
