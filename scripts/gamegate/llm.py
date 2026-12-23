"""LLM escalation for the borderline band ONLY - ollama, or SPARK when ollama is off.

MODEL CHOICE: qwen3:14b. Measured on this host's RTX 5090 against five real
fleet/title pairs with ollama's JSON-schema `format` enforcement:

    model                      strict JSON   agreed   median latency
    qwen3:14b                       5/5        4/5        0.4 s   <- chosen
    gemma3:12b                      5/5        4/5        0.7 s
    gemma4:26b                      5/5        4/5       45.6 s
    qwen3.6:27b                     0/5        0/5        1.0 s
    qwen2.5-coder:7b-instruct       5/5        1/5        0.2 s

qwen3.6:27b returned an EMPTY response every time under `format` - unusable, and
worth recording so nobody re-tries it. gemma4:26b matched qwen3:14b's accuracy
at a hundred times the latency and emitted nonsense confidences (0.0, and once
-1.0) plus one word-salad reason. qwen2.5-coder is fast and confidently wrong -
it called 511 MB "insufficient RAM" against a 128 MB minimum. qwen3:14b was
right on four of five, and its one miss (UT2004 on a Pentium III 845 MHz, "no"
where a human said "marginal") is a defensible reading rather than a
misunderstanding of the inputs.

WHEN OLLAMA IS OFF: SPARK (user rule, 2026-12-23: "when ollama is off you
should use the spark computer for any other calls you need to make locally").
The operator often keeps this host's ollama service stopped. SPARK
(192.168.1.217) is a model-only box running llama.cpp's llama-server, which
speaks the OpenAI API behind a bearer key. select_judge() asks ollama first,
then SPARK, and otherwise returns None - and says which, in one line. A SPARK
judge labels itself "spark:<alias>" (the alias is read from /v1/models, because
it changes whenever SPARK swaps models), so its verdicts are cached and
published under that label and never pass for qwen3:14b's. A call is made only
when one is NEEDED: a SPARK run serves qwen3:14b's cached adjudications before
asking anything (adjudication_order), so the published verdict does not flip
with whichever judge happens to be up.

THE KEY lives in a file (RETRO_LLM_KEY_FILE, else
~/.config/retro-chat-brain/spark-llm.key, else ~/.config/llama-server/api-keys
- the same order as scripts/models/llm_chat.py). It is read at each use and
goes only into the Authorization header, on a request that follows no redirect
and uses no proxy (_SPARK_OPENER): never a command line, a log line, an
exception message or a Decision reason. A reply, or a /v1/models id, that
carries the key is refused rather than stored. This repo is PUBLIC.

THE MALFORMED-REPLY RULE. A reply that will not parse, or carries a verdict
outside the enum, is retried; if it still will not parse, the DETERMINISTIC
verdict stands. A malformed reply must never become "run" - that would make a
broken model the most permissive possible gate, and it would be invisible. Both
judges send the SAME prompt and use the SAME validator, and nothing a reply
says can reach the published file except as data in its own title's row: the
limiting factor must be one of LIMITING_FACTORS and every line-breaking
character in a reason becomes a space (2026-12-23 review: a crafted
limiting_factor wrote "run" rows for two titles the rules had refused).
"""

from __future__ import annotations

import http.client
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request

from . import rules

DEFAULT_MODEL = "qwen3:14b"
DEFAULT_HOST = "http://localhost:11434"

#: SPARK's llama-server (the same default as scripts/models/llm_chat.py).
DEFAULT_SPARK_URL = "http://192.168.1.217:9931"
#: Where the SPARK bearer key may live, after $RETRO_LLM_KEY_FILE. Kept equal
#: to llm_chat.py's KEY_FILES by tests/python/test_gamegate_spark.py.
SPARK_KEY_FILES = ("~/.config/retro-chat-brain/spark-llm.key",
                   "~/.config/llama-server/api-keys")
SPARK_LABEL_PREFIX = "spark:"
#: Room for the JSON object (a reason is capped at 200 characters). Thinking is
#: switched off, so none of this goes to reasoning.
SPARK_MAX_TOKENS = 400
#: Per call. A thinking-off verdict took 2.4-7.5 s on 2026-12-23, so a call
#: that has not answered in a minute is not going to. With the breaker (2
#: titles in a row with no answer) and no retry of an unanswered call, a
#: sleeping or hung SPARK costs a run at most 2 x 60 s - it was 2 x 3 x 180 s.
SPARK_TIMEOUT = 60

#: The limiting factors the rules themselves name (rules.decide) - the only
#: values a model's limiting_factor may put in a published row. SYSTEM lists
#: the same words (a test keeps them together); "none" means "".
LIMITING_FACTORS = ("cpu_mhz", "ram_mb", "vram_mb", "gpu_feature_level",
                    "cpu_features", "os", "disk")

#: ollama enforces this server-side, which is why every model tested returned
#: parseable JSON; llama-server turns the same schema into a grammar. It is not
#: a substitute for validating the reply - a schema-valid object can still
#: carry a verdict we do not accept, and a server need not enforce it at all.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["run", "marginal", "no"]},
        "confidence": {"type": "number"},
        "limiting_factor": {"type": "string",
                            "enum": [*LIMITING_FACTORS, "none"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "confidence", "limiting_factor", "reason"],
}

SYSTEM = (
    "You are a retro-PC compatibility judge for a fleet of period machines "
    "running Windows 98 to Windows 7. You are given ONE machine's hardware and "
    "ONE game's requirements.\n"
    "Deterministic rules have ALREADY decided every clear-cut case - you are "
    "only ever asked about borderline ones, so do not simply restate that a "
    "number is below a minimum. Judge whether the game is worth installing on "
    "this machine and playable at low settings.\n"
    "Reply with ONE JSON object and nothing else. Keys: verdict (\"run\", "
    "\"marginal\" or \"no\"), confidence (0.0-1.0), limiting_factor (one of: "
    "cpu_mhz, ram_mb, vram_mb, gpu_feature_level, cpu_features, os, disk, "
    "none), reason (at most 200 characters, plain ASCII).\n"
    "\"run\" = playable. \"marginal\" = runs but poorly; still install it. "
    "\"no\" = do not install it on this machine.\n"
    "Period minimum specs were often conservative, and a title with a software "
    "or lower-detail renderer is usually still worth installing.\n"
    "The machine's target_resolution is the mode the game will actually be "
    "configured to run at, so judge the GPU against THAT, not against 640x480."
)

GPU_GLOSS = {
    rules.GPU_FIXED: "fixed-function rasteriser, NO hardware T&L",
    rules.GPU_TNL: "DX7 hardware T&L, no programmable shaders",
    rules.GPU_SM1: "DX8, shader model 1.x",
    rules.GPU_SM2: "DX9, shader model 2.0",
    rules.GPU_SM3: "shader model 3.0 or better",
}


class LLMError(Exception):
    pass


# --------------------------------------------------------------------------
# What both judges share: ONE prompt, ONE validator, ONE fallback
# --------------------------------------------------------------------------

def machine_block(p: rules.Profile) -> dict:
    return {
        "cpu": (f"{p.cpu_brand or p.cpu_vendor} {p.cpu_mhz} MHz, "
                f"{p.cpu_count} core(s), instructions: "
                + " ".join(p.feature_names())),
        "ram_mb": p.ram_mb,
        "gpu": (f"{p.gpu_name} ({p.gpu_ven:04X}:{p.gpu_dev:04X}), "
                f"{p.vram_mb} MB video RAM, feature level "
                f"{rules.GPU_LEVEL_NAME.get(p.gpu_level, 'unknown')} "
                f"({GPU_GLOSS.get(p.gpu_level, 'unclassified')})"),
        "os": p.os_product,
        "directx": p.dx_major,
        # THE TARGET RESOLUTION IS PART OF THE QUESTION. The staged titles
        # are configured to the panel's native mode, and 1920x1080 is ~2.4x
        # the pixels of 1024x768 - enough to be the difference between a
        # 2004 title being comfortable on a Radeon 9800 XT and not. Asking
        # "can this GPU run this game" without saying at what resolution is
        # asking an underdetermined question.
        "target_resolution": (f"{p.panel_w}x{p.panel_h}"
                              if p.panel_w and p.panel_h else "unknown"),
    }


def build_prompt(profile: rules.Profile, req: rules.Requirements,
                 fallback: rules.Decision) -> str:
    """The user prompt. Both judges send exactly this text with SYSTEM, so a
    SPARK verdict answers the same question an ollama one does."""
    return ("MACHINE:\n" + json.dumps(machine_block(profile), indent=1)
            + "\n\nGAME:\n" + json.dumps(req.describe(), indent=1)
            + "\n\nThe deterministic rules called this borderline: "
            + (fallback.reason or "no specific reason")
            + "\n\nAnswer with the JSON object only.")


def _no_constant(name):
    """json's parse_constant: NaN and Infinity are not JSON, and a NaN
    confidence would sail past min()/max()."""
    raise ValueError(f"{name} is not a number JSON allows")


def parse_reply(raw, fallback):
    """The model's JSON object as a Decision, or None. NEVER defaults to run.

    Strict where it decides: the verdict must be EXACTLY one of the three
    words (the agent's own parser is strcmp, and both servers were told the
    enum, so "RUN" means the reply was not held to it). The other fields are
    cleaned rather than trusted: a non-finite confidence is 0.0, a
    limiting_factor that is not one of LIMITING_FACTORS is dropped, and every
    line-breaking character in the reason becomes a space - those two are
    written into ONE tab-separated row of the published file.
    """
    if not isinstance(raw, (str, bytes, bytearray)):
        return None
    try:
        obj = json.loads(raw, parse_constant=_no_constant)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(obj, dict):
        return None
    word = obj.get("verdict")
    verdict = rules.VERDICT_VALUE.get(word) if isinstance(word, str) else None
    if verdict is None:
        return None                     # NEVER default to run
    try:
        conf = float(obj.get("confidence", 0.0))
    except (TypeError, ValueError, OverflowError):
        conf = 0.0
    if not math.isfinite(conf):
        conf = 0.0                      # a NaN is neither < 0 nor > 1
    conf = min(max(conf, 0.0), 1.0)
    reason = rules.one_line(obj.get("reason", ""))[:200]
    limiting = obj.get("limiting_factor", "")
    limiting = limiting.strip() if isinstance(limiting, str) else ""
    if limiting not in LIMITING_FACTORS:
        limiting = ""                   # "none" included
    return rules.Decision(verdict=verdict, limiting=limiting,
                          reason=reason or "(model gave no reason)",
                          missing_caps=fallback.missing_caps,
                          decided_by="llm", confidence=conf)


def keep_rule_verdict(fallback, why):
    """Every attempt failed: the rule verdict stands, and SAYS so. A silent
    downgrade to "run" would make a broken model the most permissive gate on
    the fleet, and nothing would show it. `why` is transport text (a status
    line can carry CR LF), so it is made one line before it joins a reason."""
    return rules.Decision(verdict=fallback.verdict,
                          limiting=fallback.limiting,
                          reason=(fallback.reason
                                  + f" [LLM unavailable: "
                                    f"{rules.one_line(why)}]"),
                          missing_caps=fallback.missing_caps,
                          decided_by="rule",
                          confidence=fallback.confidence)


#: What a reply can do to a judge that a test can name. HTTPError is a URLError
#: and is handled before these; a timeout is an OSError. A body of 200,000
#: "[" is a RecursionError, and {"choices": {"0": ...}} a KeyError: either one
#: used to escape the judge and stop a whole fleet publish part-way.
_BAD_REPLY = (ValueError, LookupError, AttributeError, TypeError,
              RecursionError, http.client.HTTPException)
_ANY_FAILURE = (urllib.error.URLError, OSError) + _BAD_REPLY


# --------------------------------------------------------------------------
# ollama
# --------------------------------------------------------------------------

class Judge:
    """qwen3:14b on this host's ollama - the measured, preferred judge."""
    kind = "ollama"

    def __init__(self, model=DEFAULT_MODEL, host=None, timeout=180,
                 retries=2):
        self.model = model
        # Resolved HERE, not in the signature, so DEFAULT_HOST can be
        # redirected (the hermetic tests send it to a dead port).
        self.host = (host or DEFAULT_HOST).rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.calls = 0
        self.failures = 0
        self.why = ""                   # why available() said no

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(self.host + "/api/tags", timeout=5) as r:
                tags = json.load(r)
            names = {m.get("name", "") for m in tags.get("models", [])}
        except Exception as exc:
            self.why = f"ollama unreachable at {self.host} ({_exc_text(exc)})"
            return False
        if self.model not in names:
            self.why = f"ollama at {self.host} has no model {self.model}"
            return False
        self.why = ""
        return True

    def judge(self, profile: rules.Profile, req: rules.Requirements,
              fallback: rules.Decision) -> rules.Decision:
        """Ask the model. On ANY failure the deterministic verdict stands.

        The fallback is passed in rather than reconstructed so the caller's
        exact rule result survives - a model that times out must leave the
        answer unchanged, not merely similar.
        """
        body = {
            "model": self.model,
            "prompt": build_prompt(profile, req, fallback),
            "system": SYSTEM,
            "stream": False,
            "format": RESPONSE_SCHEMA,
            "options": {"temperature": 0.0, "num_predict": 300},
        }
        last = None
        for attempt in range(self.retries + 1):
            try:
                req_http = urllib.request.Request(
                    self.host + "/api/generate",
                    data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json"})
                self.calls += 1
                with urllib.request.urlopen(req_http,
                                            timeout=self.timeout) as r:
                    payload = json.load(r)
                raw = payload.get("response", "")
                raw = raw if isinstance(raw, str) else ""
                d = parse_reply(raw, fallback)
                if d is not None:
                    return d
                last = f"unparsable reply: {raw[:160]!r}"
            except _ANY_FAILURE as exc:
                last = repr(exc)
        self.failures += 1
        return keep_rule_verdict(fallback, last)

    _parse = staticmethod(parse_reply)


# --------------------------------------------------------------------------
# SPARK (llama-server, OpenAI API, bearer key) - when ollama is off
# --------------------------------------------------------------------------

#: Exactly what this module puts in a header ("Bearer " + key) - case and
#: all, so ordinary words in a message are left alone.
_BEARER = re.compile(r"Bearer\s+\S+")


def _scrub(text, key=""):
    """Text that may reach a reason or a log line, with the key taken out -
    and any "Bearer <token>" too, whatever produced it."""
    text = str(text)
    if key:
        text = text.replace(key, "<key>")
    return _BEARER.sub("Bearer <key>", text)


def _carries_key(raw, key):
    """Does this reply hold the key - as written, or once JSON's escapes are
    decoded (a \\u0041 is an A)? A reply that echoes the Authorization header
    can be perfectly well formed, and its reason would then be cached and
    published onto the share."""
    if not key or not raw:
        return False
    if key in raw:
        return True
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return False
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, str):
            if key in o:
                return True
        elif isinstance(o, dict):
            stack.extend(o.keys())
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return False


def _exc_text(exc):
    """A short, header-free description of a transport failure."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return str(exc.reason)
    if isinstance(exc, TimeoutError):
        return "timed out"
    return f"{type(exc).__name__}: {exc}"


def _clean_label(text):
    """The alias goes into the cache key and into the published file's
    `# model=` header line, so nothing in it may break a line or a column."""
    return re.sub(r"[^\x21-\x7e]", "_", str(text).strip())[:80]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib's default opener follows a redirect WITH every header but the
    content ones - the bearer key included, to whatever host the Location
    names. Refusing makes a redirect an HTTPError, i.e. "SPARK unavailable"."""

    def redirect_request(self, *args, **kwargs):
        return None


def _spark_opener():
    """No redirect is followed, and no proxy from the environment is used (an
    empty ProxyHandler also keeps build_opener from adding the default one,
    which reads http_proxy), so the key reaches GAMEGATE_SPARK_URL and
    nothing else."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                       _NoRedirect())


#: Every SPARK request goes through this.
_SPARK_OPENER = _spark_opener()


def spark_enabled() -> bool:
    """GAMEGATE_SPARK=0 (or off/no/false) switches the fallback off."""
    return os.environ.get("GAMEGATE_SPARK", "1").strip().lower() not in (
        "0", "off", "no", "false")


def resolve_spark_url(url=None) -> str:
    return (url or os.environ.get("GAMEGATE_SPARK_URL")
            or DEFAULT_SPARK_URL).rstrip("/")


def _read_key_file(path):
    """First line that is not blank or a # comment, or ""."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except (OSError, UnicodeDecodeError):
        pass
    return ""


def load_spark_key(key_file=None):
    """(key, path) from the first key file that exists, or ("", None).

    The order is llm_chat.py's: an explicit file (the argument, else
    $RETRO_LLM_KEY_FILE), then SPARK_KEY_FILES. The key is that file's first
    line that is not blank or a # comment.
    """
    explicit = key_file or os.environ.get("RETRO_LLM_KEY_FILE")
    for p in ([explicit] if explicit else []) + list(SPARK_KEY_FILES):
        path = os.path.expanduser(p)
        if os.path.isfile(path):
            return _read_key_file(path), path
    return "", None


def _usable_key(key) -> bool:
    """A bearer token is printable ASCII with no spaces. Anything else would
    be refused by http.client - which puts the header VALUE in its error."""
    return bool(key) and all(0x21 <= ord(c) <= 0x7e for c in key)


NO_USABLE_KEY = ("no usable SPARK key (missing, or its first line is not a "
                 "single printable token)")


class SparkJudge:
    """The same contract as Judge, answered by SPARK's llama-server.

    .model is "spark:<alias>" once available() has read the alias, so the
    cache and the published `# model=` header say who actually answered.
    """
    kind = "spark"

    def __init__(self, url=None, key_file=None, timeout=SPARK_TIMEOUT,
                 retries=2, probe_timeout=4.0, max_tokens=SPARK_MAX_TOKENS,
                 breaker=2):
        self.url = resolve_spark_url(url)
        self.key_file = key_file
        self.timeout = timeout
        # Retries are for a reply that ANSWERED badly (unparsable, HTTP 500).
        # A call that got no answer at all is not retried - see judge().
        self.retries = retries
        self.probe_timeout = probe_timeout
        self.max_tokens = max_tokens
        # SPARK sleeps. After `breaker` titles IN A ROW got no answer at all
        # (refused, unreachable, timed out), it is not asked again this run:
        # a hung server would otherwise cost the timeout on every title.
        self.breaker = breaker
        self.alias = ""
        self.model = SPARK_LABEL_PREFIX + "?"     # until available()
        self.calls = 0
        self.failures = 0
        self.answered = 0               # replies taken as a verdict
        self.why = ""                   # why available() said no
        self.chosen_because = ""        # why ollama was not (select_judge)
        self._down = ""
        self._silent_titles = 0

    def _key(self):
        return load_spark_key(self.key_file)[0]     # read at use

    def _open(self, path, key="", body=None, timeout=None):
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if key:
            headers["Authorization"] = "Bearer " + key
        data = json.dumps(body).encode() if body is not None else None
        return _SPARK_OPENER.open(
            urllib.request.Request(self.url + path, data=data,
                                   headers=headers),
            timeout=timeout or self.timeout)

    def _read_alias(self, key):
        """(alias, "") from /v1/models, else ("", why). An id that carries
        the key is refused: the alias becomes the cache label and the
        published `# model=` line."""
        try:
            with self._open("/v1/models", key=key,
                            timeout=self.probe_timeout) as r:
                models = json.load(r)
        except urllib.error.HTTPError as exc:
            return "", (f"SPARK at {self.url} answered /v1/models with "
                        f"HTTP {exc.code}"
                        + (" - the key was refused" if exc.code in (401, 403)
                           else ""))
        except Exception as exc:
            return "", (f"SPARK /v1/models failed at {self.url} "
                        f"({_exc_text(exc)})")
        try:
            ident = str(models["data"][0]["id"])
        except (KeyError, IndexError, TypeError):
            ident = ""
        alias = _clean_label(ident)
        if key and (key in ident or key in alias):
            return "", (f"SPARK at {self.url} named a model whose id carries "
                        f"the bearer key - refused")
        if not alias:
            return "", f"SPARK at {self.url} named no model in /v1/models"
        return alias, ""

    def available(self) -> bool:
        """/health (no key, short timeout), then /v1/models WITH the key - so
        a refused key reads as unavailable, not as a judge that fails on
        every title. The served alias becomes the label."""
        key, key_path = load_spark_key(self.key_file)

        def no(why):
            self.why = _scrub(why, key)
            return False

        try:
            with self._open("/health", timeout=self.probe_timeout):
                pass
        except urllib.error.HTTPError as exc:
            return no(f"SPARK at {self.url} is not ready "
                      f"(/health HTTP {exc.code})")
        except Exception as exc:
            return no(f"SPARK unreachable at {self.url} ({_exc_text(exc)})")
        if not key and key_path:
            return no(f"the SPARK key file {key_path} holds no key line")
        if not key:
            return no("no SPARK key file (RETRO_LLM_KEY_FILE, "
                      + ", ".join(SPARK_KEY_FILES) + ")")
        if not _usable_key(key):
            return no(NO_USABLE_KEY)
        alias, why = self._read_alias(key)
        if not alias:
            return no(why)
        self.alias = alias
        self.model = SPARK_LABEL_PREFIX + alias
        self.why = ""
        return True

    def alias_now(self):
        """The alias SPARK serves NOW, or "" (with .why) when it cannot say.
        For recheck_label(): the label is read once, at the start of a run."""
        key = self._key()
        if not _usable_key(key):
            self.why = NO_USABLE_KEY
            return ""
        alias, why = self._read_alias(key)
        self.why = _scrub(why, key)
        return alias

    def request_body(self, prompt):
        return {
            "model": self.alias,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "gate_verdict", "strict": True,
                                "schema": RESPONSE_SCHEMA},
            },
        }

    def judge(self, profile: rules.Profile, req: rules.Requirements,
              fallback: rules.Decision) -> rules.Decision:
        """Ask SPARK. On ANY failure the deterministic verdict stands."""
        if self._down:
            self.failures += 1
            return keep_rule_verdict(fallback, self._down)
        if not self.alias and not self.available():
            # select_judge() probes first; this is only a judge used directly.
            # Probe once, not once per title.
            self._down = f"{self.why}; SPARK not asked again this run"
            self.failures += 1
            return keep_rule_verdict(fallback, self.why)
        key = self._key()
        if not _usable_key(key):
            self.failures += 1
            return keep_rule_verdict(fallback, NO_USABLE_KEY)
        body = self.request_body(build_prompt(profile, req, fallback))
        last = None
        silent = True                   # no attempt got any answer at all
        refused = False
        for attempt in range(self.retries + 1):
            try:
                self.calls += 1
                with self._open("/v1/chat/completions", key=key,
                                body=body) as r:
                    payload = json.load(r)
                silent = False
                msg = (((payload.get("choices") or [{}])[0] or {})
                       .get("message") or {})
                raw = msg.get("content")
                raw = raw if isinstance(raw, str) else ""
                if _carries_key(raw, key):
                    # However well formed: its reason would be cached and
                    # published onto the share.
                    last = "the reply carried the SPARK key - not used"
                    continue
                d = parse_reply(raw, fallback)
                if d is not None:
                    self._silent_titles = 0
                    self.answered += 1
                    return d
                # scrubbed BEFORE the cut, so no part of a key survives it
                last = f"unparsable reply: {_scrub(raw, key)[:160]!r}"
                if not raw and msg.get("reasoning_content"):
                    last += " (it answered in reasoning_content)"
            except urllib.error.HTTPError as exc:
                silent = False
                last = f"HTTP {exc.code} from SPARK"
                if exc.code in (401, 403):
                    last += " - the key was refused"
                    refused = True
                    break               # a refused key is not a flake
            except (urllib.error.URLError, OSError) as exc:
                # NO ANSWER AT ALL (refused, unreachable, timed out). Not
                # retried: against a hung SPARK every retry costs another full
                # timeout, on every title, before the breaker can trip.
                last = f"SPARK unreachable ({_exc_text(exc)})"
                break
            except _BAD_REPLY as exc:
                silent = False
                last = f"bad reply from SPARK ({_exc_text(exc)})"
        self.failures += 1
        last = _scrub(last, key)
        if refused:
            self._down = f"{last}; SPARK not asked again this run"
        elif silent:
            self._silent_titles += 1
            if self.breaker and self._silent_titles >= self.breaker:
                self._down = (f"{last}; SPARK not asked again this run after "
                              f"{self._silent_titles} titles in a row "
                              f"got no answer")
        else:
            self._silent_titles = 0
        return keep_rule_verdict(fallback, last)


# --------------------------------------------------------------------------
# Choosing the judge, and whose verdicts a run serves
# --------------------------------------------------------------------------

def _say(msg):
    print(msg, file=sys.stderr, flush=True)


def select_judge(model=DEFAULT_MODEL, host=None, spark_url=None,
                 key_file=None, log=None):
    """The judge for this run: ollama if it answers and has `model`; else SPARK
    (unless GAMEGATE_SPARK=0) if /health is ok and /v1/models answers with the
    key; else None, and marginal titles keep their rule verdict.

    `host` None means DEFAULT_HOST as it is NOW, not when this was defined.
    Says which in ONE line (stderr by default): a run whose marginal band was
    never adjudicated must not look like one that was.
    """
    say = log or _say
    ollama = Judge(model=model, host=host)
    if ollama.available():
        say(f"gamegate judge: ollama {model} at {ollama.host}")
        return ollama
    if not spark_enabled():
        say(f"gamegate judge: NONE - {ollama.why}, and the SPARK fallback is "
            f"switched off (GAMEGATE_SPARK=0); marginal titles keep their "
            f"rule verdict")
        return None
    spark = SparkJudge(url=spark_url, key_file=key_file)
    if spark.available():
        spark.chosen_because = ollama.why
        say(f"gamegate judge: SPARK {spark.model} at {spark.url} "
            f"(instead of ollama: {ollama.why})")
        return spark
    say(f"gamegate judge: NONE - {ollama.why}; {spark.why}; marginal titles "
        f"keep their rule verdict")
    return None


def judge_label(judge, default=DEFAULT_MODEL):
    """The model label a run caches and publishes under: the judge actually
    answering, so a SPARK verdict is never filed as qwen3:14b's. With NO judge
    it stays `default` - and adjudication_order() then serves every cached
    adjudication, so none silently drops out of a published file.

    A SPARK judge has no label until available() has read its alias; filing
    its verdicts as "spark:?" would hide who answered, so that raises."""
    if judge is None:
        return default
    if getattr(judge, "kind", "") == "spark" and not getattr(judge, "alias",
                                                             ""):
        raise ValueError("this SPARK judge has no label yet - available() "
                         "reads the alias from /v1/models (select_judge() "
                         "does that first)")
    return judge.model


def adjudication_order(judge, label, ollama_model=DEFAULT_MODEL):
    """Whose cached ADJUDICATIONS a run serves without asking anyone, best
    first, as (labels, prefixes) for Cache.get(): each exact label in turn,
    then the newest row under each prefix. `label` is the run's own
    (judge_label); `ollama_model` the model ollama would have answered with.

      ollama judging  its own label only: the measured judge re-judges what
                      SPARK decided while it was off.
      SPARK judging   `ollama_model`'s first, then its own. The user's rule is
                      about calls that NEED making, and a cached qwen3:14b
                      verdict needs none - nor may the published verdict flip
                      with whichever judge happens to be up.
      no judge        `label` (the ollama model), then the newest SPARK row:
                      every adjudication already made still publishes.

    A rule verdict that decided alone beats all of these (Cache.get): an
    adjudication only ever answers a MARGINAL.
    """
    if judge is None:
        return (label,), (SPARK_LABEL_PREFIX,)
    if getattr(judge, "kind", "") == "spark":
        return tuple(dict.fromkeys((ollama_model, label))), ()
    return (label,), ()


def published_label(run_label, decisions):
    """The `# model=` line of a published file: every label whose
    adjudication is IN it - the run's own first, the rest sorted, comma
    separated - or the run's label when there is none. A SPARK run that
    served qwen3:14b's cached verdicts must not credit SPARK with them, nor
    a run with no judge credit qwen3:14b with SPARK's."""
    used = set()
    for d in decisions:
        if getattr(d, "decided_by", "") != "llm":
            continue
        for label in str(getattr(d, "model", "") or "").split(","):
            if label.strip():
                used.add(label.strip())
    if not used:
        return run_label
    first = [run_label] if run_label in used else []
    return ",".join(first + sorted(used - {run_label}))


def recheck_label(judge, cache=None, since=0, log=None) -> str:
    """A SPARK run files every verdict under the alias it read at the START.
    If SPARK swapped models while the run was in flight, the answers after the
    swap are another model's under the old name. So the alias is read again at
    the end; if it moved, this says so LOUDLY and drops the run's adjudications
    under the old label from the cache, so the next run asks them again under
    the new one.

    Returns that problem as one line, or "" when the label held or there was
    nothing to check (no judge, ollama, or no answer from SPARK this run). An
    alias that cannot be re-read is a WARNING only - SPARK most likely went to
    sleep, which says nothing about the answers it already gave."""
    say = log or _say
    if (judge is None or getattr(judge, "kind", "") != "spark"
            or not getattr(judge, "answered", 0)):
        return ""
    now = judge.alias_now()
    if not now:
        say(f"gamegate judge: WARNING could not re-read SPARK's model at the "
            f"end of the run ({judge.why}) - the {judge.answered} "
            f"adjudication(s) filed as {judge.model} are unconfirmed")
        return ""
    if now == judge.alias:
        return ""
    dropped = (cache.forget(model=judge.model, only_llm=True, since=since)
               if cache is not None else 0)
    problem = (f"SPARK swapped models during this run ({judge.model} -> "
               f"{SPARK_LABEL_PREFIX}{now}): its {judge.answered} answer(s) "
               f"may be the new model's filed under the old name; {dropped} "
               f"dropped from the cache - run it again to re-ask them")
    say("gamegate judge: WARNING " + problem)
    return problem


def describe_judge(judge) -> str:
    if judge is None:
        return "NONE - marginal titles keep their rule verdict"
    if getattr(judge, "kind", "") == "spark":
        why = getattr(judge, "chosen_because", "")
        return f"SPARK {judge.model}" + (f" (instead of ollama: {why})"
                                         if why else "")
    return f"ollama {judge.model}"
