"""retro_chat 0.17.0: the start-up pick (SPARK / RTX 5090 / Claude) reaches the
brain the way a LAN party site chat's pick does - as the inbox file's
"backend" field.

The client's TRUE source (the choice table, backend_id_ok, set_backend,
push_prompt and the frame I/O under it) is compiled natively against the fake
Winsock in tests/native/stubs/netfake_env.h and run. The exact bytes it sends
as PROMPT_PUSH are then handed to the REAL chat daemon's split_backend_tag(),
so the client's tag and the daemon's parser are tested against each other,
not each against a copy. The menu loop itself needs a real console: source
invariants only.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from chat_fake_agent import DAEMON, load_daemon
from test_retro_chat_resilience import _fn, _strip_comments

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "agent" / "tools" / "retro_chat.c"
NATIVE = REPO / "tests" / "native"


def _text():
    return SRC.read_text(errors="replace")


def _choice_block(text):
    """The '#define BACKEND_MAX' .. 'g_backend_name' globals, verbatim."""
    m = re.search(r"#define BACKEND_MAX.*?static char g_backend_name\[[^\n]*\n", text, re.S)
    assert m, "the backend choice globals are missing from retro_chat.c"
    return m.group(0)


HARNESS = r'''
#include <stdio.h>
#include "munit.h"
#include "stubs/netfake_env.h"
#define INPUT_MAX 1024
#define CMD_TIMEOUT_MS 15000
#define PUSH_RETRY_MS 30000
static volatile int g_running = 1;
static char last_notice[256];
static void print_notice(const char *t, int stop) { (void)stop; snprintf(last_notice, sizeof last_notice, "%%s", t); }
static void show_push_reply(const char *r) { (void)r; }
static SOCKET agent_connect_within(DWORD ms) { (void)ms; return INVALID_SOCKET; }
static int closesocket(SOCKET s) { (void)s; return 0; }
%(block)s
%(fns)s

enum { S = 3 };

static void sent_prompt(char *out, int cap)
{
    /* the one frame sent: 4-byte length + "PROMPT_PUSH <text>" */
    int n = fake_socks[S].out_len - 4;
    if (n >= cap) n = cap - 1;
    memcpy(out, fake_socks[S].out + 4, n);
    out[n] = 0;
}

static void push_ok(const char *prompt)
{
    fake_sock_reset();
    fake_sock_feed(S, "\x03\x00\x00\x00\x00OK", 7);
    { SOCKET s = S; push_prompt(&s, prompt); }
}

int main(void)
{
    char buf[2048];
    int i;
    /* the default before any pick is SPARK */
    push_ok("is the fleet up?");
    sent_prompt(buf, sizeof buf);
    printf("SENT default\t%%s\n", buf);
    for (i = 0; i < N_BACKENDS; i++) {
        set_backend(BACKENDS[i].tag, BACKENDS[i].name);
        push_ok("hello there");
        sent_prompt(buf, sizeof buf);
        printf("SENT %%s\t%%s\n", BACKENDS[i].key, buf);
    }
    set_backend("rtx5090:qwen3:14b", "rtx5090:qwen3:14b");
    push_ok("one model");
    sent_prompt(buf, sizeof buf);
    printf("SENT id\t%%s\n", buf);
    /* a model with upper case in its name: its id lower-cases it (2026-12-15) */
    set_backend("rtx5090:qwen3:4b-instruct-2507-q4_k_m", "rtx5090:qwen3:4b-instruct-2507-q4_k_m");
    push_ok("upper model");
    sent_prompt(buf, sizeof buf);
    printf("SENT lowered\t%%s\n", buf);
    printf("LOWERED %%d\n", backend_id_ok("rtx5090:qwen3:4b-instruct-2507-q4_k_m"));
    printf("OK %%d %%d %%d %%d %%d\n", backend_id_ok("rtx5090:qwen3:14b"), backend_id_ok("Upper"),
           backend_id_ok("a b"), backend_id_ok(""),
           backend_id_ok("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"));
    printf("NOTICE %%s\n", last_notice);
    return 0;
}
'''


@pytest.fixture(scope="module")
def client_output(tmp_path_factory):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - retro_chat's backend pick NOT exercised")
    text = _text()
    fns = "\n".join(_fn(text, n) for n in ("frame_send", "recv_by", "frame_recv", "agent_command",
                                           "backend_id_ok", "set_backend", "push_prompt"))
    d = tmp_path_factory.mktemp("rcpick")
    src, exe = d / "t.c", d / "t"
    src.write_text(HARNESS % {"block": _choice_block(text), "fns": fns})
    r = subprocess.run([cc, "-std=c11", "-Wall", "-I", str(NATIVE), "-I", str(NATIVE / "stubs"),
                        str(src), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    sent, other = {}, {}
    for line in r.stdout.splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "SENT":
            k, _, v = rest.partition("\t")
            sent[k] = v
        else:
            other[kind] = rest
    return sent, other


def test_every_prompt_carries_the_pick_and_spark_is_the_start_value(client_output):
    sent, _ = client_output
    assert sent["default"] == "PROMPT_PUSH [[backend:@spark]] is the fleet up?"
    assert sent["1"] == "PROMPT_PUSH [[backend:@spark]] hello there"
    assert sent["2"] == "PROMPT_PUSH [[backend:@rtx5090]] hello there"
    assert sent["3"] == "PROMPT_PUSH [[backend:@claude]] hello there"
    assert sent["id"] == "PROMPT_PUSH [[backend:rtx5090:qwen3:14b]] one model"
    assert sent["lowered"] == ("PROMPT_PUSH [[backend:rtx5090:qwen3:4b-instruct-2507-q4_k_m]] "
                               "upper model")


def test_backend_id_ok_matches_the_brains_id_rule(client_output):
    _, other = client_output
    assert other["OK"] == "1 0 0 0 0"
    assert other["LOWERED"] == "1", "the id of a model with upper case in its name"
    assert other.get("NOTICE", "") == "", "a delivered prompt raises no notice"


@pytest.mark.skipif(not DAEMON.is_file(), reason=f"chat daemon not checked out at {DAEMON}")
def test_the_daemon_turns_what_the_client_sends_into_the_backend_field(client_output, tmp_path):
    sent, _ = client_output
    mod = load_daemon(tmp_path)
    want = {"default": ("is the fleet up?", "@spark"), "1": ("hello there", "@spark"),
            "2": ("hello there", "@rtx5090"), "3": ("hello there", "@claude"),
            "id": ("one model", "rtx5090:qwen3:14b"),
            "lowered": ("upper model", "rtx5090:qwen3:4b-instruct-2507-q4_k_m")}
    for k, (prompt, backend) in want.items():
        text = sent[k][len("PROMPT_PUSH "):]          # what PROMPT_WAIT hands the daemon
        assert mod.split_backend_tag(text) == (prompt, backend), k


def test_the_groups_match_the_live_config():
    """The client's three tags name groups the example (= live) config has."""
    import json
    cfg = json.loads((REPO / "config" / "retro-chat-brain" / "backends.example.json").read_text())
    groups = {b.get("group") for b in cfg["backends"]}
    tags = set(re.findall(r'"@([a-z0-9_-]+)"', _choice_block(_text())))
    assert tags == {"spark", "rtx5090", "claude"} and tags <= groups


def test_the_menu_runs_before_any_thread_and_model_redraws_under_the_lock():
    code = _strip_comments(_text())
    main = _fn(code, "main")
    assert main.index("choose_backend()") < main.index("CreateThread"), (
        "the start-up menu owns the console only while no thread can paint")
    mc = _fn(code, "model_command")
    assert mc.index("EnterCriticalSection(&g_console_cs)") < mc.index("choose_backend()") \
        < mc.index("LeaveCriticalSection(&g_console_cs)")
    assert '":model"' in main and '":model "' in main
    assert "[[backend:%s]] %s" in _fn(code, "push_prompt")
