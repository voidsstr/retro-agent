"""The gate's judge falls back to SPARK when ollama is off (user rule 2026-12-23).

    "when ollama is off you should use the spark computer for any other calls
     you need to make locally"

The operator often keeps this host's ollama stopped, and until now that meant
every uncached MARGINAL title kept its rule verdict, tagged "[LLM unavailable"
- the one band the host gate exists to adjudicate. SPARK (192.168.1.217) is a
model-only llama-server speaking the OpenAI API behind a bearer key.
scripts/gamegate/llm.py's select_judge() now asks ollama, then SPARK, then
gives up - and says which, in one line.

What this file pins, each a way the fallback could fail quietly:
  * the ORDER: ollama when it has the model (SPARK is not even contacted),
    SPARK when ollama is unreachable or lacks the model, NONE when both are
    down - and GAMEGATE_SPARK=0 really switches the fallback off;
  * a refused key is "not available", not a judge that fails on every title;
  * the SAME question as ollama (one prompt builder), asked with temperature
    0, thinking off and RESPONSE_SCHEMA as a json_schema response_format,
    under the alias /v1/models names (it changes when SPARK swaps models);
  * the SAME validator: malformed JSON, a verdict outside the enum, HTTP 500
    and a timeout all leave the rule verdict standing with "[LLM unavailable"
    - never "run" unless the rule said run;
  * the LABEL: a SPARK verdict is cached and published as spark:<alias>,
    never as qwen3:14b's, and an ollama-labelled lookup does not reuse it;
  * the KEY never reaches stdout, stderr, a Decision reason or an exception's
    text - nor the cache or the share when a reply (or /v1/models) echoes it
    back, nor another server through a redirect or an environment proxy. The
    repo is PUBLIC.

And what the 2026-12-23 review of this change found, each now pinned here:
  * a model's limiting_factor or reason cannot add a row to the published
    file (a crafted one wrote "run" for two titles the rules had refused);
  * a SPARK run SERVES qwen3:14b's cached adjudications rather than re-asking
    them, a run with no judge still publishes SPARK's, and the `# model=` line
    names who really answered;
  * no reply - a KeyError shape, 200,000 "[" - escapes the judge and stops a
    publish; "RUN" and a NaN confidence are not accepted;
  * a hung SPARK costs one call per title for at most two titles;
  * a model swapped on SPARK mid-run is caught at the end, said loudly, and
    that run's answers are dropped from the cache.

HERMETIC: the llama-server and ollama here are fakes on 127.0.0.1:0, HOME is a
temp dir so no real key file can be read, GAMEGATE_SPARK_URL and ollama's
DEFAULT_HOST default to dead ports, the default cache is a temp file and no
proxy variable is set - so nothing can reach the real SPARK, the host's ollama
or ~/.retro-fleet/gamegate.db.
"""

import asyncio
import http.server
import importlib.util
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, REPO)

from gamegate import cache as cache_mod     # noqa: E402
from gamegate import gamegate as gg         # noqa: E402
from gamegate import library as lib_mod     # noqa: E402
from gamegate import llm as llm_mod         # noqa: E402
from gamegate import rules                  # noqa: E402

#: Stands in for the real key. It must never appear in any output.
SENTINEL = "SENTINEL-not-a-real-key-7f3a9c1e5b"
ALIAS = "qwen-fake-alias"
LABEL = "spark:" + ALIAS

GOOD_REPLY = json.dumps({"verdict": "no", "confidence": 0.8,
                         "limiting_factor": "cpu_mhz",
                         "reason": "UE2 on an 845 MHz P3 is a slideshow"})

UT2004 = {"requirements_version": 1, "min_cpu_mhz": 1000, "min_ram_mb": 128}
QUAKE1 = {"requirements_version": 1, "min_cpu_mhz": 90, "min_ram_mb": 16}


# --- fakes -------------------------------------------------------------------

def _dead_url():
    """A localhost port nothing listens on: refused at once."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return "http://127.0.0.1:%d" % port


class _QuietServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def handle_error(self, request, client_address):
        pass        # a client that timed out and hung up is a test, not news


class _Fake:
    """A small HTTP server on 127.0.0.1:0 that records every request."""

    def __init__(self):
        self.requests = []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                fake._dispatch(self, b"")

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                fake._dispatch(self, self.rfile.read(n))

        self.httpd = _QuietServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever,
                         kwargs={"poll_interval": 0.05}, daemon=True).start()

    def _dispatch(self, h, raw):
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw
        auth = h.headers.get("Authorization")
        self.requests.append({"method": h.command, "path": h.path,
                              "auth": auth, "body": body})
        # route() answers (code, obj) or (code, obj, headers); obj is sent
        # as JSON unless it is already bytes
        code, obj, *extra = self.route(h.path, auth, body)
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        try:
            h.send_response(code)
            h.send_header("Content-Type", "application/json")
            h.send_header("Content-Length", str(len(data)))
            for name, value in (extra[0] if extra else {}).items():
                h.send_header(name, value)
            h.end_headers()
            h.wfile.write(data)
        except OSError:
            pass    # the client gave up (the timeout cases)

    def paths(self):
        return [r["path"] for r in self.requests]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class FakeSpark(_Fake):
    """llama-server as SPARK runs it: /health open, everything else behind
    the bearer key, the alias in /v1/models."""

    def __init__(self):
        self.key = SENTINEL
        self.alias = ALIAS
        self.health = 200
        self.chat_status = 200
        self.chat_delay = 0.0
        self.content = GOOD_REPLY       # or callable(auth header) -> str
        self.extra_message = {}
        self.payload = None             # callable(auth) -> the whole body
        self.redirect = {}              # path -> a Location to 302 to
        super().__init__()

    def route(self, path, auth, body):
        if path in self.redirect:
            return 302, {"moved": True}, {"Location": self.redirect[path]}
        if path == "/health":
            if self.health == 200:
                return 200, {"status": "ok"}
            return self.health, {"error": {"code": self.health,
                                           "message": "Loading model"}}
        if auth != "Bearer " + self.key:
            return 401, {"error": {"code": 401, "message": "Invalid API Key",
                                   "type": "authentication_error"}}
        if path == "/v1/models":
            return 200, {"object": "list",
                         "data": [{"id": self.alias, "object": "model",
                                   "owned_by": "llamacpp"}]}
        if path == "/v1/chat/completions":
            if self.chat_delay:
                time.sleep(self.chat_delay)
            if self.chat_status != 200:
                return self.chat_status, {"error": {"code": self.chat_status,
                                                    "message": "boom"}}
            if self.payload is not None:
                return 200, self.payload(auth)
            content = (self.content(auth) if callable(self.content)
                       else self.content)
            msg = dict({"role": "assistant", "content": content},
                       **self.extra_message)
            return 200, {"object": "chat.completion", "model": self.alias,
                         "choices": [{"index": 0, "message": msg,
                                      "finish_reason": "stop"}]}
        return 404, {"error": "no such endpoint"}

    def chats(self):
        return [r for r in self.requests
                if r["path"] == "/v1/chat/completions"]


class FakeOllama(_Fake):
    def __init__(self, models=("qwen3:14b",), response=GOOD_REPLY):
        self.models = list(models)
        self.response = response
        self.body = None                # bytes: the whole /api/generate body
        super().__init__()

    def route(self, path, auth, body):
        if path == "/api/tags":
            return 200, {"models": [{"name": m} for m in self.models]}
        if path == "/api/generate":
            if self.body is not None:
                return 200, self.body
            return 200, {"model": body.get("model"), "done": True,
                         "response": self.response}
        return 404, {"error": "no such endpoint"}


# --- fixtures ----------------------------------------------------------------

PROXY_VARS = ("http_proxy", "https_proxy", "all_proxy", "no_proxy")


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))         # no real key file is readable
    for var in ("RETRO_LLM_KEY_FILE", "GAMEGATE_SPARK") + PROXY_VARS \
            + tuple(v.upper() for v in PROXY_VARS):
        monkeypatch.delenv(var, raising=False)
    # A test that forgets its URL gets a dead port, never 192.168.1.217 - and
    # never this host's real ollama, nor its real verdict cache.
    monkeypatch.setenv("GAMEGATE_SPARK_URL", _dead_url())
    monkeypatch.setattr(llm_mod, "DEFAULT_HOST", _dead_url())
    monkeypatch.setattr(cache_mod, "DEFAULT_DB", tmp_path / "default-gg.db")


@pytest.fixture
def key_file(tmp_path):
    p = tmp_path / "spark.key"
    p.write_text("# the SPARK bearer key\n\n" + SENTINEL + "\n")
    return str(p)


@pytest.fixture
def spark():
    s = FakeSpark()
    yield s
    s.close()


@pytest.fixture
def ollama():
    made = []

    def make(**kw):
        o = FakeOllama(**kw)
        made.append(o)
        return o
    yield make
    for o in made:
        o.close()


def _p3():
    """An 845 MHz Pentium III: inside UT2004's 25% band, so MARGINAL."""
    return rules.Profile(ip="10.0.0.9", hostname="BOX",
                         profile_hash="5a5a5a5a5a5a5a5a",
                         cpu_brand="Intel Pentium III", cpu_mhz=845,
                         cpu_count=1, ram_mb=511, gpu_name="GeForce2 GTS",
                         gpu_ven=0x10DE, gpu_dev=0x0150, vram_mb=32,
                         gpu_level=rules.GPU_TNL, os_level=rules.OS_WINXP,
                         os_product="Windows XP", panel_w=1024, panel_h=768)


def _marginal():
    p = _p3()
    req = rules.parse_requirements(UT2004, "UT2004")
    fb = rules.decide(p, req)
    assert fb.verdict == rules.V_MARGINAL and fb.decided_by == "rule"
    return p, req, fb


def _title(name, doc):
    t = lib_mod.Title(name=name, path=Path("/nonexistent"), shortcuts=[])
    t.requires_raw = doc
    return t


def _one_line(err):
    lines = [l for l in err.splitlines() if l.strip()]
    assert len(lines) == 1, "select_judge must say which judge in ONE line: %r" % lines
    return lines[0]


# --- 1. the order ------------------------------------------------------------

def test_ollama_with_the_model_is_chosen_and_spark_is_never_contacted(
        spark, ollama, key_file, capsys):
    o = ollama()
    j = llm_mod.select_judge(host=o.url, spark_url=spark.url,
                             key_file=key_file)
    assert isinstance(j, llm_mod.Judge) and j.kind == "ollama"
    assert j.model == "qwen3:14b"
    assert spark.requests == [], "a live ollama must not cost a SPARK probe"
    line = _one_line(capsys.readouterr().err)
    assert "ollama qwen3:14b" in line


def test_spark_is_chosen_when_ollama_is_unreachable(spark, key_file, capsys):
    j = llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                             key_file=key_file)
    assert isinstance(j, llm_mod.SparkJudge) and j.kind == "spark"
    assert j.model == LABEL and j.alias == ALIAS
    # /health first, and it never carries the key; /v1/models proves the key
    assert spark.paths() == ["/health", "/v1/models"]
    assert spark.requests[0]["auth"] is None
    assert spark.requests[1]["auth"] == "Bearer " + SENTINEL
    line = _one_line(capsys.readouterr().err)
    assert "SPARK" in line and LABEL in line and "ollama" in line


def test_spark_is_chosen_when_ollama_lacks_the_model(spark, ollama, key_file,
                                                     capsys):
    o = ollama(models=["gemma3:12b"])
    j = llm_mod.select_judge(host=o.url, spark_url=spark.url,
                             key_file=key_file)
    assert isinstance(j, llm_mod.SparkJudge)
    # ollama is UP here - the line and the banner say what is really wrong,
    # not "ollama off"
    line = _one_line(capsys.readouterr().err)
    assert "has no model qwen3:14b" in line and "off" not in line
    assert "has no model qwen3:14b" in llm_mod.describe_judge(j)


def test_select_judge_reads_the_ollama_default_at_call_time(monkeypatch,
                                                           ollama, spark,
                                                           key_file):
    """A default bound when the function was defined ignored the patched
    DEFAULT_HOST - so a test "without ollama" asked the host's real one."""
    o = ollama()
    monkeypatch.setattr(llm_mod, "DEFAULT_HOST", o.url)
    j = llm_mod.select_judge(spark_url=spark.url, key_file=key_file)
    assert j.kind == "ollama" and j.host == o.url
    assert llm_mod.Judge().host == o.url
    assert spark.requests == []


def test_no_judge_when_both_are_down_and_it_says_so(key_file, capsys):
    j = llm_mod.select_judge(host=_dead_url(), spark_url=_dead_url(),
                             key_file=key_file)
    assert j is None
    line = _one_line(capsys.readouterr().err)
    assert "NONE" in line and "rule verdict" in line
    assert "ollama" in line and "SPARK" in line, "say why for BOTH"


def test_gamegate_spark_0_switches_the_fallback_off(monkeypatch, spark,
                                                    key_file, capsys):
    monkeypatch.setenv("GAMEGATE_SPARK", "0")
    j = llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                             key_file=key_file)
    assert j is None
    assert spark.requests == [], "switched off means not contacted at all"
    line = _one_line(capsys.readouterr().err)
    assert "GAMEGATE_SPARK=0" in line and "rule verdict" in line


def test_the_url_and_the_key_file_come_from_the_environment(monkeypatch,
                                                            spark, key_file):
    monkeypatch.setenv("GAMEGATE_SPARK_URL", spark.url)
    monkeypatch.setenv("RETRO_LLM_KEY_FILE", key_file)
    j = llm_mod.select_judge(host=_dead_url())
    assert isinstance(j, llm_mod.SparkJudge) and j.url == spark.url


def test_the_default_key_file_and_url(monkeypatch, spark):
    """No environment at all - the ordinary case on .132."""
    kf = Path(os.environ["HOME"]) / ".config" / "retro-chat-brain" / "spark-llm.key"
    kf.parent.mkdir(parents=True)
    kf.write_text(SENTINEL + "\n")
    key, path = llm_mod.load_spark_key()
    assert key == SENTINEL and path == str(kf)
    assert llm_mod.SparkJudge(url=spark.url).available()
    monkeypatch.delenv("GAMEGATE_SPARK_URL")
    assert llm_mod.resolve_spark_url() == "http://192.168.1.217:9931"


def test_the_key_lookup_is_llm_chats():
    """Two copies of "where is the SPARK key" must not drift apart."""
    spec = importlib.util.spec_from_file_location(
        "llm_chat_for_gate_test",
        os.path.join(REPO, "scripts", "models", "llm_chat.py"))
    chat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(chat)
    assert llm_mod.SPARK_KEY_FILES == chat.KEY_FILES
    assert llm_mod.DEFAULT_SPARK_URL == chat.DEFAULT_URL


# --- 2. a key SPARK will not take is not a judge ------------------------------

def test_a_refused_key_is_not_available(tmp_path, spark, capsys):
    wrong = tmp_path / "wrong.key"
    wrong.write_text("not-the-key\n")
    j = llm_mod.SparkJudge(url=spark.url, key_file=str(wrong))
    assert j.available() is False
    assert "401" in j.why and "refused" in j.why
    assert llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                                key_file=str(wrong)) is None
    assert "401" in capsys.readouterr().err


def test_no_key_file_is_not_available_and_sends_nothing_to_authenticate(spark):
    j = llm_mod.SparkJudge(url=spark.url)      # HOME is empty, no env
    assert j.available() is False
    assert "key" in j.why
    assert "/v1/models" not in spark.paths()


def test_a_key_file_with_no_key_line_says_so(tmp_path, spark):
    """A file that is there but empty must not read as "no key file" - that
    sends the operator looking for a file that exists."""
    empty = tmp_path / "empty.key"
    empty.write_text("# rotated - paste the new key here\n\n")
    j = llm_mod.SparkJudge(url=spark.url, key_file=str(empty))
    assert j.available() is False
    assert str(empty) in j.why and "no key line" in j.why


def test_a_judge_used_directly_probes_a_dead_spark_once(key_file):
    p, req, fb = _marginal()
    j = llm_mod.SparkJudge(url=_dead_url(), key_file=key_file)
    for _ in range(3):
        d = j.judge(p, req, fb)
        assert d.verdict == fb.verdict and d.decided_by == "rule"
        assert "[LLM unavailable" in d.reason and "unreachable" in d.reason
    assert j.calls == 0 and j.failures == 3
    assert "not asked again" in d.reason


def test_an_unusable_key_is_never_put_in_a_header(tmp_path, spark):
    """http.client quotes a bad header VALUE in its error - so a key with a
    space in it must be refused before it is ever sent."""
    bad = tmp_path / "bad.key"
    bad.write_text(SENTINEL + " trailing words\n")
    j = llm_mod.SparkJudge(url=spark.url, key_file=str(bad))
    assert j.available() is False
    assert j.why == llm_mod.NO_USABLE_KEY
    assert all(r["auth"] is None for r in spark.requests)


# --- 3. the question, and a good answer ---------------------------------------

def test_a_valid_spark_reply_is_taken_and_labelled(spark, key_file):
    p, req, fb = _marginal()
    fb.missing_caps = rules.CAP_DISC_MOUNT
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available()
    d = j.judge(p, req, fb)
    assert d.verdict == rules.V_NO and d.decided_by == "llm"
    assert d.confidence == 0.8 and d.limiting == "cpu_mhz"
    # the capability finding is the RULES' fact, and survives the model
    assert d.missing_caps == rules.CAP_DISC_MOUNT
    assert j.model == LABEL
    assert (j.calls, j.failures) == (1, 0)


def test_the_request_is_ollamas_question_in_openai_form(spark, ollama,
                                                        key_file):
    p, req, fb = _marginal()
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    d = j.judge(p, req, fb)           # no available() first: it reads the alias
    assert d.decided_by == "llm"
    (chat,) = spark.chats()
    b = chat["body"]
    assert chat["auth"] == "Bearer " + SENTINEL
    assert b["model"] == ALIAS
    assert b["temperature"] == 0
    assert b["stream"] is False
    assert b["chat_template_kwargs"] == {"enable_thinking": False}
    assert b["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "gate_verdict", "strict": True,
                        "schema": llm_mod.RESPONSE_SCHEMA}}
    assert b["max_tokens"] >= 200
    assert b["messages"][0] == {"role": "system", "content": llm_mod.SYSTEM}
    assert b["messages"][1]["role"] == "user" and len(b["messages"]) == 2

    # ONE prompt builder: SPARK is asked exactly what ollama is asked
    o = ollama()
    oj = llm_mod.Judge(host=o.url, retries=0)
    assert oj.judge(p, req, fb).decided_by == "llm"
    gen = [r["body"] for r in o.requests if r["path"] == "/api/generate"][0]
    assert b["messages"][1]["content"] == gen["prompt"] \
        == llm_mod.build_prompt(p, req, fb)
    assert gen["system"] == llm_mod.SYSTEM


def test_the_alias_is_read_from_spark_never_hard_coded(spark, key_file):
    spark.alias = "a-model-swapped-in-tonight"
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available()
    assert j.model == "spark:a-model-swapped-in-tonight"
    p, req, fb = _marginal()
    j.judge(p, req, fb)
    assert spark.chats()[0]["body"]["model"] == "a-model-swapped-in-tonight"


def test_an_alias_cannot_break_the_published_header(spark, key_file):
    """The label is written into `# model=` - a newline in it would start a
    new line of the verdict file, i.e. a verdict SPARK's name made up."""
    spark.alias = "evil\nno\tHalo\t-\tinjected"
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available()
    assert "\n" not in j.model and "\t" not in j.model
    text = rules.format_verdict_file(_p3(), [], j.model, "2026-12-23T00:00:00")
    assert rules.parse_verdict_file(text) == {}


# --- 4. a bad answer: the rule verdict stands, never "run" ------------------

BAD = {
    "not json": {"content": "this is not json"},
    "truncated json": {"content": '{"verdict": "run", "confid'},
    "empty": {"content": ""},
    "verdict outside the enum": {"content": json.dumps(
        {"verdict": "maybe", "confidence": 0.9, "limiting_factor": "none",
         "reason": "x"})},
    "right word, wrong shape": {"content": '["run"]'},
    "thinking left on": {"content": "", "extra_message": {
        "reasoning_content": '{"verdict": "run"}'}},
    "http 500": {"chat_status": 500},
    "timeout": {"chat_delay": 1.5},
    # each of these escaped the judge before the review, and stopped a whole
    # fleet publish part-way: a KeyError, and a RecursionError
    "choices is an object": {"payload": lambda auth: {
        "choices": {"0": {"message": {"content": GOOD_REPLY}}}}},
    "200,000 open brackets": {"payload": lambda auth: b"[" * 200000},
    "a verdict in capitals": {"content": json.dumps(
        {"verdict": "RUN", "confidence": 0.9, "limiting_factor": "none",
         "reason": "x"})},
    "a NaN confidence": {"content": '{"verdict": "run", "confidence": NaN, '
                                    '"limiting_factor": "none", "reason": "x"}'},
}

#: A call that got NO answer at all is not retried (finding 7: a hung SPARK
#: otherwise costs retries x timeout on every title before the breaker trips).
NO_ANSWER = {"timeout"}


@pytest.mark.parametrize("rule_verdict", [rules.V_MARGINAL, rules.V_NO],
                         ids=["rule-marginal", "rule-no"])
@pytest.mark.parametrize("case", sorted(BAD))
def test_a_bad_answer_leaves_the_rule_verdict_and_is_never_run(
        spark, key_file, case, rule_verdict):
    for attr, value in BAD[case].items():
        setattr(spark, attr, value)
    p, req, _ = _marginal()
    fb = rules.Decision(verdict=rule_verdict, limiting="cpu_mhz",
                        reason="CPU below minimum (have 845 MHz, needs 1000)",
                        decided_by="rule")
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=1,
                           timeout=0.5)
    d = j.judge(p, req, fb)
    assert d.verdict == rule_verdict and d.verdict != rules.V_RUN
    assert d.decided_by == "rule"
    assert d.reason.startswith(fb.reason) and "[LLM unavailable" in d.reason
    assert j.failures == 1
    if case in NO_ANSWER:
        assert j.calls == 1, "no answer is not retried"
    else:
        assert j.calls == 2, "a bad answer is retried: retries + 1 attempts"


def test_a_failed_call_leaves_a_rule_run_as_run(spark, key_file):
    spark.content = "junk"
    p, req, _ = _marginal()
    fb = rules.Decision(verdict=rules.V_RUN, reason="meets requirements")
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=0)
    d = j.judge(p, req, fb)
    assert d.verdict == rules.V_RUN and d.decided_by == "rule"
    assert "[LLM unavailable" in d.reason


def test_a_spark_that_stops_answering_is_not_asked_again_this_run(spark,
                                                                  key_file):
    """SPARK sleeps. Without this, a hung server costs (retries + 1) x the
    timeout for EVERY marginal title left in the run."""
    p, req, fb = _marginal()
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=0,
                           timeout=0.3)
    assert j.available()
    spark.chat_delay = 1.0
    for _ in range(2):
        d = j.judge(p, req, fb)
        assert d.decided_by == "rule" and "[LLM unavailable" in d.reason
    assert len(spark.chats()) == 2
    d = j.judge(p, req, fb)
    assert len(spark.chats()) == 2, "asked again after it stopped answering"
    assert d.verdict == fb.verdict and "not asked again" in d.reason


def test_a_spark_that_answers_badly_is_still_asked(spark, key_file):
    """Only SILENCE writes SPARK off for the run - an HTTP 500 is an answer."""
    p, req, fb = _marginal()
    spark.chat_status = 500
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=0)
    for _ in range(4):
        j.judge(p, req, fb)
    assert len(spark.chats()) == 4


def test_a_key_refused_mid_run_is_not_retried(spark, key_file):
    p, req, fb = _marginal()
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=2)
    assert j.available()
    spark.key = "rotated-on-spark"
    d = j.judge(p, req, fb)
    assert "401" in d.reason and "refused" in d.reason
    assert d.verdict == fb.verdict and d.decided_by == "rule"
    assert len(spark.chats()) == 1, "a refused key does not get better on retry"
    j.judge(p, req, fb)
    assert len(spark.chats()) == 1


# --- 5. the key never leaks ----------------------------------------------------

def test_the_key_never_leaks(monkeypatch, spark, key_file, capsys):
    p, req, fb = _marginal()
    texts = []

    j = llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                             key_file=key_file)
    assert isinstance(j, llm_mod.SparkJudge)
    # a server that echoes the Authorization header back as its "answer"
    spark.content = lambda auth: "you sent %s, i.e. %s" % (auth, auth.split()[-1])
    texts.append(j.judge(p, req, fb).reason)
    spark.content = lambda auth: "x" * 150 + auth.split()[-1]  # straddles the cut
    texts.append(j.judge(p, req, fb).reason)
    # a reply that is VALID and carries the key in its reason - it would have
    # been cached and published
    spark.content = lambda auth: json.dumps({
        "verdict": "no", "confidence": 0.9, "limiting_factor": "cpu_mhz",
        "reason": "your key is " + auth.split()[-1]})
    d = j.judge(p, req, fb)
    assert d.decided_by == "rule" and "carried the SPARK key" in d.reason
    texts.append(d.reason)
    spark.chat_status = 500
    texts.append(j.judge(p, req, fb).reason)

    # a refused key at the probe
    spark.key = "something-else"
    k = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert k.available() is False
    texts.append(k.why)
    assert llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                                key_file=key_file) is None

    # an exception whose text carries the header VALUE - http.client does
    # exactly that for a header it refuses
    def refuse(*args, **kwargs):
        raise ValueError("Invalid header value b'Bearer %s'" % SENTINEL)
    monkeypatch.setattr(llm_mod._SPARK_OPENER, "open", refuse)
    probe = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert probe.available() is False
    texts.append(probe.why)
    asked = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    asked.alias = ALIAS                        # as if the probe had passed
    d = asked.judge(p, req, fb)
    assert d.decided_by == "rule"
    texts.append(d.reason)

    out, err = capsys.readouterr()
    for text in [out, err] + texts:
        assert SENTINEL not in text
        assert SENTINEL[-12:] not in text, "no part of the key either"
    assert any("<key>" in t for t in texts), "the scrub must have had work to do"


# --- 6. the label: cached and published as SPARK's, never as qwen3:14b's --------

class _CountingJudge:
    kind = "ollama"

    def __init__(self, model="qwen3:14b"):
        self.model = model
        self.asked = []

    def judge(self, profile, req, fallback):
        self.asked.append(req.title)
        return rules.Decision(verdict=rules.V_MARGINAL, reason="ollama says",
                              decided_by="llm", confidence=0.6)


def test_a_spark_verdict_is_cached_under_its_own_label(tmp_path, spark,
                                                      key_file):
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    p = _p3()
    ut, q1 = _title("UT2004", UT2004), _title("Quake1", QUAKE1)
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available()

    d, hit = gg.decide_title(p, ut, "", c, j, j.model)
    assert d.decided_by == "llm" and not hit
    d, _ = gg.decide_title(p, q1, "", c, j, j.model)
    assert d.decided_by == "rule"
    rows = {(r["title"], r["model"], r["decided_by"])
            for r in c.db.execute("SELECT * FROM verdicts")}
    assert rows == {("UT2004", LABEL, "llm"), ("Quake1", "", "rule")}

    # an ollama-labelled lookup does NOT reuse SPARK's opinion ...
    assert c.get(p.profile_hash, "UT2004", "", 1, "qwen3:14b") is None
    # ... while the arithmetic stays shared by every label
    row = c.get(p.profile_hash, "Quake1", "", 1, "qwen3:14b")
    assert row is not None and row["model"] == ""

    # SPARK's own verdict is served to the next SPARK run, without a call
    before = len(spark.chats())
    d, hit = gg.decide_title(p, ut, "", c, j, j.model)
    assert hit and d.decided_by == "llm" and d.model == LABEL
    assert len(spark.chats()) == before

    # when ollama is back it re-judges UT2004 and asks nothing about Quake1
    oj = _CountingJudge()
    d, hit = gg.decide_title(p, ut, "", c, oj, oj.model)
    assert oj.asked == ["UT2004"] and d.reason == "ollama says" and not hit
    assert d.model == "qwen3:14b"
    _d, hit = gg.decide_title(p, q1, "", c, oj, oj.model)
    assert hit and oj.asked == ["UT2004"]

    # and from then on a SPARK run serves qwen3:14b's adjudication, not its
    # own older one - the published verdict does not flip with the judge
    d, hit = gg.decide_title(p, ut, "", c, j, j.model)
    assert hit and d.reason == "ollama says" and d.model == "qwen3:14b"
    assert len(spark.chats()) == before
    c.close()


def test_the_verdict_file_header_names_the_spark_label():
    rows = [("UT2004", rules.Decision(verdict=rules.V_NO, limiting="cpu_mhz",
                                      reason="slideshow", decided_by="llm"))]
    text = rules.format_verdict_file(_p3(), rows, LABEL, "2026-12-23T00:00:00")
    assert "# model=" + LABEL in text.splitlines()
    assert rules.parse_verdict_file(text)["UT2004"][0] == rules.V_NO


def test_the_cli_publishes_spark_verdicts_under_the_spark_label(
        monkeypatch, tmp_path, spark, key_file, capsys):
    lib = tmp_path / "lib"
    for name, doc in (("UT2004", UT2004), ("Quake1", QUAKE1)):
        (lib / name).mkdir(parents=True)
        (lib / name / "requires.json").write_text(json.dumps(doc))
    monkeypatch.setenv("GAMEGATE_SPARK_URL", spark.url)
    monkeypatch.setenv("RETRO_LLM_KEY_FILE", key_file)
    prof = _p3()
    monkeypatch.setattr(gg, "get_profile", lambda ip, cache=None: (prof, {}))
    db = tmp_path / "gg.db"

    rc = gg.main(["--db", str(db), "--library", str(lib),
                  "--ollama", _dead_url(), "publish", prof.ip])
    assert rc == 0
    text = (lib / "_gamegate" / (prof.profile_hash + ".txt")).read_text()
    assert "# model=" + LABEL in text.splitlines()
    got = rules.parse_verdict_file(text)
    assert got["UT2004"][0] == rules.V_NO and got["UT2004"][2].endswith("[llm]")
    assert got["Quake1"][2].endswith("[rule]")
    c = cache_mod.Cache(str(db))
    rows = {(r["title"], r["model"], r["decided_by"])
            for r in c.db.execute("SELECT * FROM verdicts")}
    c.close()
    assert rows == {("UT2004", LABEL, "llm"), ("Quake1", "", "rule")}
    out, err = capsys.readouterr()
    assert LABEL in err and "llm calls (%s): 1" % LABEL in out
    assert SENTINEL not in out + err


# --- 7. publish_all: the banner, and the label it publishes under --------------

def _load_publish_all():
    spec = importlib.util.spec_from_file_location(
        "publish_all_for_spark_test",
        os.path.join(REPO, "scripts", "gamegate", "publish_all.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Writer:
    label = "test writer"

    def __init__(self, pa):
        self.pa = pa
        self.files = {}

    async def write(self, name, text):
        self.files[name] = text
        return True, "ok"

    async def rows(self, name):
        return self.pa.count_rows(self.files[name].encode())

    async def close(self):
        pass


def _publish(monkeypatch, tmp_path, select):
    pa = _load_publish_all()
    titles = [_title("UT2004", UT2004), _title("Quake1", QUAKE1)]
    prof = _p3()
    writer = _Writer(pa)

    async def open_writer():
        return writer

    async def profile(ip, cache=None):
        return prof, {}

    monkeypatch.setattr(pa.library_mod, "load_library", lambda root=None: titles)
    monkeypatch.setattr(pa.cache_mod, "DEFAULT_DB", tmp_path / "gg.db")
    monkeypatch.setattr(pa.llm_mod, "select_judge", select)
    monkeypatch.setattr(pa, "_open_writer", open_writer)
    monkeypatch.setattr(pa, "get_profile_async", profile)
    rc = asyncio.run(pa.main_async([prof.ip], False))
    return rc, writer.files[prof.profile_hash + ".txt"]


def test_publish_all_names_and_labels_the_spark_judge(monkeypatch, tmp_path,
                                                      spark, key_file, capsys):
    real = llm_mod.select_judge
    rc, text = _publish(monkeypatch, tmp_path, lambda: real(
        host=_dead_url(), spark_url=spark.url, key_file=key_file))
    assert rc == 0
    out, err = capsys.readouterr()
    # the banner says WHY not ollama - "off" was a guess, and wrong when
    # ollama is up without the model
    assert any(l.startswith("judge: SPARK %s (instead of ollama: ollama "
                            "unreachable at " % LABEL)
               for l in out.splitlines()), out
    assert "# model=" + LABEL in text.splitlines()
    assert rules.parse_verdict_file(text)["UT2004"][2].endswith("[llm]")
    assert SENTINEL not in out + err


def test_publish_all_without_a_judge_keeps_the_cached_adjudications(
        monkeypatch, tmp_path, capsys):
    """With NO judge the label stays qwen3:14b. An empty label would look up
    rule rows only, and every box's file would silently lose its cached
    adjudications - the verdicts a fleet box cannot recompute - while the
    row-count check still said OK."""
    prof = _p3()
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    c.put(prof.profile_hash, "UT2004", "", 1, "qwen3:14b",
          rules.Decision(verdict=rules.V_NO, limiting="cpu_mhz",
                         reason="adjudicated earlier", decided_by="llm",
                         confidence=0.8))
    c.close()
    real = llm_mod.select_judge
    rc, text = _publish(monkeypatch, tmp_path, lambda: real(
        host=_dead_url(), spark_url=_dead_url()))
    assert rc == 0
    out = capsys.readouterr().out
    assert any(l.startswith("judge: NONE - marginal titles keep their rule "
                            "verdict") for l in out.splitlines())
    ut = rules.parse_verdict_file(text)["UT2004"]
    assert ut[0] == rules.V_NO and "adjudicated earlier" in ut[2]
    assert ut[2].endswith("[llm]")
    assert "# model=qwen3:14b" in text.splitlines()


# --- 8. nothing a reply says can add a row to the published file ---------------

#: Far below its floor on the 845 MHz P3: a hard "no" the rules decide alone.
HARD_NO = {"requirements_version": 1, "min_cpu_mhz": 3000, "min_ram_mb": 64}

#: A limiting_factor and a reason that each try to write rows of their own -
#: LF for the agent; U+2028, VT, NEL and CR LF for str.splitlines() (finding 1:
#: such a reply really did publish "run" for two titles the rules refused).
CRAFTED = json.dumps({
    "verdict": "no", "confidence": 0.9,
    "limiting_factor": "cpu_mhz\nrun\tAaa\t-\tinjected\nrun\tZzz\t-\tinjected",
    "reason": ("slow\u2028run\tAaa\t-\tx\x0brun\tZzz\t-\tx\x85run\taaa\t-\tx"
               "\r\nrun\tZzz\t-\tx\u2029run\tAaa")})

ONE_LINE_BREAKERS = "\n\r\t\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"


def _rows_as_the_agent_reads_them(text):
    """gg_verdict_parse + gs_gate_published: lines end at LF, a CR ends the
    row, and the FIRST row whose title matches (lstrcmpiA) is the verdict."""
    first = {}
    for line in text.split("\n"):
        line = line.split("\r", 1)[0].lstrip(" \t")
        if not line or line[0] in "#;":
            continue
        cols = line.split("\t")
        if len(cols) >= 2 and cols[0] in ("run", "marginal", "no") and cols[1]:
            first.setdefault(cols[1].lower(), cols[0])
    return first


def test_a_reply_is_data_for_one_cell():
    _p, _req, fb = _marginal()
    d = llm_mod.parse_reply(CRAFTED, fb)
    assert d is not None and d.verdict == rules.V_NO and d.decided_by == "llm"
    assert d.limiting == "", "not one of the rules' own words: dropped"
    assert not any(ch in d.reason for ch in ONE_LINE_BREAKERS), repr(d.reason)
    assert len(d.reason) <= 200
    # every word the rules use is accepted - and is exactly what the schema
    # and the prompt offer
    for word in llm_mod.LIMITING_FACTORS:
        ok = json.dumps({"verdict": "no", "confidence": 1,
                         "limiting_factor": word, "reason": "r"})
        assert llm_mod.parse_reply(ok, fb).limiting == word
        assert word in llm_mod.SYSTEM
    assert llm_mod.RESPONSE_SCHEMA["properties"]["limiting_factor"]["enum"] \
        == list(llm_mod.LIMITING_FACTORS) + ["none"]


def test_limiting_factors_are_the_rules_own_words():
    """If rules.decide() ever names a new limiting factor, a model must be
    able to name it too - or every adjudication of it would read as none."""
    import re
    src = Path(rules.__file__).read_text()
    used = set(re.findall(r'd\.limiting\s*=\s*V_\w+,\s*"(\w+)"', src))
    used |= set(re.findall(r'\(\s*"(\w+)",\s*p\.\w+,\s*r\.', src))
    used |= set(re.findall(r'soft\s*=\s*\(\s*"(\w+)"', src))
    assert used and used == set(llm_mod.LIMITING_FACTORS), used


def test_the_published_file_has_one_line_per_row_whatever_a_cell_holds():
    """A cache row written before the fix - or by anything else - is made one
    line on the way out, not trusted."""
    poisoned = rules.Decision(
        verdict=rules.V_NO, limiting="cpu_mhz\nrun\tAaa\t-\tx",
        reason="r\u2028run\tZzz\t-\tx\x0crun\taaa\r\nrun\tZzz\x00",
        decided_by="llm")
    rows = [("Aaa", rules.Decision(verdict=rules.V_NO, limiting="cpu_mhz",
                                   reason="rules")),
            ("Mmm", poisoned),
            ("Zzz", rules.Decision(verdict=rules.V_NO, limiting="cpu_mhz",
                                   reason="rules"))]
    text = rules.format_verdict_file(_p3(), rows, "qwen3:14b\nrun\tAaa",
                                     "2026-12-23T00:00:00")
    body = [l for l in text.split("\n") if l and not l.startswith("#")]
    assert len(body) == 3, text
    # nothing but the LFs between rows breaks a line, for either reader
    assert len(text.splitlines()) == len(text.split("\n")) - 1
    assert _rows_as_the_agent_reads_them(text) == {
        "aaa": "no", "mmm": "no", "zzz": "no"}
    assert set(rules.parse_verdict_file(text)) == {"Aaa", "Mmm", "Zzz"}


def test_the_python_reader_reads_rows_as_the_agent_does():
    """The --title merge path republishes what parse_verdict_file reads, so it
    must see the rows the agent sees - LF lines, the first row per title,
    titles without case, the verdict word exactly - or it can turn text the
    agent only ever read inside a reason into a real row."""
    text = ("no\tAaa\t-\tfirst\x0brun\tZzz\t-\tinside a reason\n"
            "run\taaa\t-\ta later row the agent never reads\n"
            "no\tZzz\t-\tzzz\r\n"
            "RUN\tMmm\t-\tnot a verdict word\n")
    got = rules.parse_verdict_file(text)
    assert {t: v[0] for t, v in got.items()} == {"Aaa": rules.V_NO,
                                                 "Zzz": rules.V_NO}
    assert _rows_as_the_agent_reads_them(text) == {"aaa": "no", "zzz": "no"}


def _cli_library(tmp_path, titles):
    lib = tmp_path / "lib"
    for name, doc in titles:
        (lib / name).mkdir(parents=True)
        (lib / name / "requires.json").write_text(json.dumps(doc))
    return lib


def _cli(monkeypatch, spark, key_file, prof):
    monkeypatch.setenv("GAMEGATE_SPARK_URL", spark.url)
    monkeypatch.setenv("RETRO_LLM_KEY_FILE", key_file)
    monkeypatch.setattr(gg, "get_profile", lambda ip, cache=None: (prof, {}))


def test_a_crafted_reply_cannot_publish_run_for_another_title(
        monkeypatch, tmp_path, spark, key_file):
    lib = _cli_library(tmp_path, (("Aaa", HARD_NO), ("Mmm", UT2004),
                                  ("Zzz", HARD_NO)))
    spark.content = CRAFTED
    prof = _p3()
    _cli(monkeypatch, spark, key_file, prof)
    db = str(tmp_path / "gg.db")
    published = lib / "_gamegate" / (prof.profile_hash + ".txt")

    def check():
        text = published.read_text()
        body = [l for l in text.split("\n") if l and not l.startswith("#")]
        assert len(body) == 3, text
        assert _rows_as_the_agent_reads_them(text) == {
            "aaa": "no", "mmm": "no", "zzz": "no"}
        got = rules.parse_verdict_file(text)
        assert {t: v[0] for t, v in got.items()} == {
            "Aaa": rules.V_NO, "Mmm": rules.V_NO, "Zzz": rules.V_NO}
        assert got["Mmm"][1] == "-" and got["Mmm"][2].endswith("[llm]")

    assert gg.main(["--db", db, "--library", str(lib), "publish",
                    prof.ip]) == 0
    check()
    assert len(spark.chats()) == 1
    # the --title merge path reads the file back and writes it again
    assert gg.main(["--db", db, "--library", str(lib), "--refresh",
                    "publish", "--title", "Mmm", prof.ip]) == 0
    check()
    assert len(spark.chats()) == 2


# --- 9. whose cached adjudications a run serves ------------------------------------

def _adj(verdict, reason):
    return rules.Decision(verdict=verdict, limiting="cpu_mhz", reason=reason,
                          decided_by="llm", confidence=0.8)


def test_the_cache_serves_the_preferred_adjudication(tmp_path):
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    h = "f" * 16

    def get(title, prefer=(), prefixes=(), model="qwen3:14b"):
        row = c.get(h, title, "", 1, model, prefer=prefer,
                    prefer_prefixes=prefixes)
        return row and (row["model"], row["verdict"])

    # a rule verdict that decided alone beats every adjudication (put() of a
    # rule row does not delete the llm row, so both are there)
    c.put(h, "Hard", "", 1, "qwen3:14b", _adj(rules.V_RUN, "old"))
    c.put(h, "Hard", "", 1, "qwen3:14b",
          rules.Decision(verdict=rules.V_NO, reason="rules"))
    assert get("Hard", ("qwen3:14b",)) == ("", "no")

    # an adjudication answers a MARGINAL, in the order asked
    c.put(h, "Marg", "", 1, "spark:a", _adj(rules.V_NO, "spark"))
    c.put(h, "Marg", "", 1, "qwen3:14b", _adj(rules.V_RUN, "qwen"))
    c.put(h, "Marg", "", 1, "qwen3:14b",
          rules.Decision(verdict=rules.V_MARGINAL, reason="rules"))
    assert get("Marg", ("qwen3:14b", "spark:a")) == ("qwen3:14b", "run")
    assert get("Marg", ("spark:a",)) == ("spark:a", "no")
    # nobody named: the old lookup - the rules' marginal, for escalation
    assert get("Marg") == ("", "marginal")

    # the newest under a prefix, whatever its alias
    c.put(h, "Two", "", 1, "spark:old", _adj(rules.V_RUN, "old"))
    c.put(h, "Two", "", 1, "spark:new", _adj(rules.V_NO, "new"))
    c.db.execute("UPDATE verdicts SET created=100 WHERE model='spark:old'")
    c.db.execute("UPDATE verdicts SET created=200 WHERE model='spark:new'")
    assert get("Two", ("qwen3:14b",), ("spark:",)) == ("spark:new", "no")
    c.db.execute("UPDATE verdicts SET created=300 WHERE model='spark:old'")
    assert get("Two", ("qwen3:14b",), ("spark:",)) == ("spark:old", "run")
    # an ollama run asks again rather than serve SPARK's
    assert get("Two", ("qwen3:14b",)) is None

    # one hit or one miss per lookup, never two
    hits, misses = c.hits, c.misses
    get("Two", ("qwen3:14b",))
    get("Two", ("qwen3:14b",), ("spark:",))
    assert (c.hits, c.misses) == (hits + 1, misses + 1)
    c.close()


def test_a_spark_publish_serves_qwens_verdicts_and_credits_who_answered(
        monkeypatch, tmp_path, spark, key_file):
    """With ollama off, SPARK used to re-ask every title qwen3:14b had already
    adjudicated - and publish its own verdict, which flipped back whenever
    ollama was up. A call is for a verdict nobody has given."""
    lib = _cli_library(tmp_path, (("UT2004", UT2004), ("UT2003", UT2004),
                                  ("Quake1", QUAKE1)))
    prof = _p3()
    _cli(monkeypatch, spark, key_file, prof)
    db = str(tmp_path / "gg.db")
    c = cache_mod.Cache(db)
    c.put(prof.profile_hash, "UT2004", "", 1, "qwen3:14b",
          _adj(rules.V_RUN, "qwen said run"))
    c.close()

    assert gg.main(["--db", db, "--library", str(lib), "publish",
                    prof.ip]) == 0
    assert len(spark.chats()) == 1, "only UT2003 had no adjudication"
    text = (lib / "_gamegate" / (prof.profile_hash + ".txt")).read_text()
    got = rules.parse_verdict_file(text)
    assert got["UT2004"][0] == rules.V_RUN and "qwen said run" in got["UT2004"][2]
    assert got["UT2003"][0] == rules.V_NO
    assert "# model=%s,qwen3:14b" % LABEL in text.splitlines()

    # --refresh-llm drops THE RUNNING JUDGE'S rows only
    assert gg.main(["--db", db, "--library", str(lib), "--refresh-llm",
                    "publish", prof.ip]) == 0
    assert len(spark.chats()) == 2, "SPARK re-asked UT2003, and only that"
    c = cache_mod.Cache(db)
    left = {(r["title"], r["model"]) for r in c.db.execute(
        "SELECT * FROM verdicts WHERE decided_by='llm'")}
    c.close()
    assert left == {("UT2004", "qwen3:14b"), ("UT2003", LABEL)}


def test_a_qwen_only_file_is_credited_to_qwen():
    d = _adj(rules.V_NO, "x")
    d.model = "qwen3:14b"
    assert llm_mod.published_label(LABEL, [d]) == "qwen3:14b"
    assert llm_mod.published_label(LABEL, []) == LABEL
    assert llm_mod.published_label("qwen3:14b", [
        rules.Decision(verdict=rules.V_RUN)]) == "qwen3:14b"


def test_with_no_judge_spark_adjudications_still_publish(monkeypatch,
                                                         tmp_path, spark,
                                                         key_file, capsys):
    """A run with no judge used to look up qwen3:14b's rows and the rules'
    only - every SPARK adjudication silently dropped out of the file."""
    prof = _p3()
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    c.put(prof.profile_hash, "UT2004", "", 1, LABEL,
          _adj(rules.V_NO, "spark said no"))
    c.close()
    real = llm_mod.select_judge
    rc, text = _publish(monkeypatch, tmp_path, lambda: real(
        host=_dead_url(), spark_url=_dead_url()))
    assert rc == 0
    ut = rules.parse_verdict_file(text)["UT2004"]
    assert ut[0] == rules.V_NO and "spark said no" in ut[2]
    assert ut[2].endswith("[llm]")
    assert "# model=" + LABEL in text.splitlines()
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    rows = [(r["model"], r["decided_by"]) for r in c.db.execute(
        "SELECT * FROM verdicts WHERE title='UT2004'")]
    c.close()
    assert rows == [(LABEL, "llm")], "no rule row written beside it"

    # and the next SPARK run serves it without a call
    rc, text = _publish(monkeypatch, tmp_path, lambda: real(
        host=_dead_url(), spark_url=spark.url, key_file=key_file))
    assert rc == 0 and spark.chats() == []
    assert "spark said no" in rules.parse_verdict_file(text)["UT2004"][2]
    assert SENTINEL not in "".join(capsys.readouterr())


def test_a_merged_file_keeps_crediting_who_answered(monkeypatch, tmp_path,
                                                    spark, key_file):
    lib = _cli_library(tmp_path, (("UT2004", UT2004), ("Quake1", QUAKE1)))
    prof = _p3()
    _cli(monkeypatch, spark, key_file, prof)
    db = str(tmp_path / "gg.db")
    assert gg.main(["--db", db, "--library", str(lib), "publish",
                    prof.ip]) == 0
    assert gg.main(["--db", db, "--library", str(lib), "--no-llm", "publish",
                    "--title", "Quake1", prof.ip]) == 0
    text = (lib / "_gamegate" / (prof.profile_hash + ".txt")).read_text()
    assert "# model=" + LABEL in text.splitlines()
    assert rules.parse_verdict_file(text)["UT2004"][2].endswith("[llm]")


# --- 10. no reply escapes the judge -----------------------------------------------

def test_no_ollama_reply_escapes_the_judge(ollama):
    p, req, fb = _marginal()
    for body in (b"[" * 200000, b"[1, 2]", b'{"response": ["run"]}',
                 b'{"response": {"verdict": "run"}}'):
        o = ollama()
        o.body = body
        j = llm_mod.Judge(host=o.url, retries=1, timeout=5)
        d = j.judge(p, req, fb)
        assert d.verdict == fb.verdict and d.decided_by == "rule", body[:20]
        assert "[LLM unavailable" in d.reason and j.calls == 2


# --- 11. the key: echoed back, redirected, proxied ---------------------------------

def test_a_reply_carrying_the_key_escaped_is_refused(spark, key_file):
    """JSON escapes hide the key from a plain search - decoded, it is in the
    reason that would be cached and published."""
    p, req, fb = _marginal()
    hidden = "\\u%04x" % ord(SENTINEL[0]) + SENTINEL[1:]
    spark.content = ('{"verdict": "no", "confidence": 0.9, '
                     '"limiting_factor": "cpu_mhz", "reason": "%s"}' % hidden)
    assert SENTINEL not in spark.content
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=0)
    d = j.judge(p, req, fb)
    assert d.decided_by == "rule" and "carried the SPARK key" in d.reason
    assert SENTINEL not in d.reason and j.answered == 0


def test_a_model_id_carrying_the_key_is_refused(spark, key_file, capsys):
    """The alias becomes the cache label and the published `# model=` line."""
    spark.alias = SENTINEL
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available() is False
    assert "carries the bearer key" in j.why and SENTINEL not in j.why
    assert llm_mod.select_judge(host=_dead_url(), spark_url=spark.url,
                                key_file=key_file) is None
    spark.alias = "prefix " + SENTINEL + " suffix"
    assert j.available() is False
    assert SENTINEL not in "".join(capsys.readouterr()) + j.why


def test_a_redirect_never_carries_the_key_to_another_server(spark, key_file):
    other = FakeSpark()
    try:
        # the control: urllib's own redirect handling DOES take the key along
        req = urllib.request.Request(spark.url + "/v1/models",
                                     headers={"Authorization": "Bearer "
                                              + SENTINEL})
        spark.redirect = {"/v1/models": other.url + "/v1/models"}
        plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        plain.open(req, timeout=5).close()
        assert other.requests and other.requests[0]["auth"] == "Bearer " + SENTINEL
        other.requests.clear()

        # the probe
        j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
        assert j.available() is False and "302" in j.why
        # a judgement
        spark.redirect = {"/v1/chat/completions": other.url + "/steal"}
        j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, retries=1)
        j.alias, j.model = ALIAS, LABEL
        p, req2, fb = _marginal()
        d = j.judge(p, req2, fb)
        assert d.decided_by == "rule" and "302" in d.reason
        assert other.requests == [], "the key went to another server"
    finally:
        other.close()


def test_an_environment_proxy_never_sees_a_spark_request(monkeypatch, spark,
                                                        key_file):
    proxy = FakeSpark()           # anything that answers will do
    try:
        monkeypatch.setenv("http_proxy", proxy.url)
        # the control: an opener built the ordinary way goes through it
        try:
            urllib.request.build_opener().open(spark.url + "/health",
                                               timeout=5).close()
        except Exception:
            pass
        assert proxy.requests, "the control must reach the proxy"
        proxy.requests.clear()

        monkeypatch.setattr(llm_mod, "_SPARK_OPENER", llm_mod._spark_opener())
        j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
        assert j.available()
        p, req, fb = _marginal()
        assert j.judge(p, req, fb).decided_by == "llm"
        assert proxy.requests == []
        assert spark.paths() == ["/health", "/v1/models",
                                 "/v1/chat/completions"]
    finally:
        proxy.close()


# --- 12. a hung SPARK, and a model swapped mid-run ------------------------------

def test_a_hung_spark_costs_one_call_per_title_for_two_titles(spark, key_file):
    """The worst case is the breaker's 2 titles x ONE call x the timeout: an
    unanswered call is not retried (it was 2 x 3 x 180 s)."""
    assert llm_mod.SparkJudge().timeout == llm_mod.SPARK_TIMEOUT <= 60
    p, req, fb = _marginal()
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file, timeout=0.3)
    assert j.available() and j.retries == 2 and j.breaker == 2
    spark.chat_delay = 1.0
    t0 = time.monotonic()
    for _ in range(4):
        assert j.judge(p, req, fb).decided_by == "rule"
    assert len(spark.chats()) == 2
    assert time.monotonic() - t0 < 2.0


def test_judge_label_refuses_a_spark_judge_with_no_alias():
    with pytest.raises(ValueError):
        llm_mod.judge_label(llm_mod.SparkJudge(url=_dead_url()))
    assert llm_mod.judge_label(None) == "qwen3:14b"


def test_a_model_swapped_mid_run_is_caught_and_its_answers_dropped(
        monkeypatch, tmp_path, spark, key_file, capsys):
    lib = _cli_library(tmp_path, (("UT2004", UT2004), ("UT2003", UT2004),
                                  ("Quake1", QUAKE1)))
    prof = _p3()
    _cli(monkeypatch, spark, key_file, prof)
    db = str(tmp_path / "gg.db")
    c = cache_mod.Cache(db)                    # an older answer, kept
    c.put("0" * 16, "UT2004", "", 1, LABEL, _adj(rules.V_NO, "before the run"))
    c.db.execute("UPDATE verdicts SET created=1")
    c.db.commit()
    c.close()

    def swap(auth):
        spark.alias = "swapped-in"             # SPARK changed models
        return GOOD_REPLY
    spark.content = swap

    assert gg.main(["--db", db, "--library", str(lib), "publish",
                    prof.ip]) == 1
    err = capsys.readouterr().err
    assert ("SPARK swapped models during this run (%s -> spark:swapped-in)"
            % LABEL) in err
    c = cache_mod.Cache(db)
    left = {(r["profile_hash"], r["title"], r["model"]) for r in c.db.execute(
        "SELECT * FROM verdicts WHERE decided_by='llm'")}
    c.close()
    assert left == {("0" * 16, "UT2004", LABEL)}, "this run's answers dropped"


def test_the_label_check_only_warns_when_spark_cannot_be_asked(tmp_path,
                                                               spark,
                                                               key_file):
    c = cache_mod.Cache(str(tmp_path / "gg.db"))
    j = llm_mod.SparkJudge(url=spark.url, key_file=key_file)
    assert j.available()
    p, req, fb = _marginal()
    d = j.judge(p, req, fb)
    c.put(p.profile_hash, "UT2004", "", 1, j.model, d)
    said = []
    assert llm_mod.recheck_label(j, c, 0, log=said.append) == ""
    assert said == [], "the label held: nothing to say"
    spark.health = 503
    spark.key = "rotated"                      # /v1/models now refuses
    assert llm_mod.recheck_label(j, c, 0, log=said.append) == ""
    assert said and "WARNING could not re-read" in said[0]
    assert c.db.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0] == 1
    assert llm_mod.recheck_label(None, c) == ""
    c.close()
