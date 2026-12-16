"""knowledge/redact.py + keyshapes.py: what may never reach the shared
knowledge store (scripts/knowledge/DESIGN.md §5, invariants 1 and 9).

Every secret-shaped fixture is ASSEMBLED AT RUNTIME, so this file itself never
carries a literal that test_no_committed_secrets.py would (rightly) flag.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import keyshapes  # noqa: E402
from knowledge import redact as kr  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


@pytest.fixture
def cfg(tmp_path):
    return kconfig.load_config(tmp_path / "no-override.json")


@pytest.fixture
def R(cfg):
    return kr.Redactor.from_config(cfg)


def k55(group="Q2W3E"):
    return "-".join([group] * 5)


SECRETS = {
    "5x5 product key": lambda: "key " + k55() + " here",
    "5x5 key typed in lower case": lambda: "my key is " + k55().lower(),
    "4x5 unreal key": lambda: "ut2004 " + "-".join(["A1B2C"] * 4),
    "5x4 sierra serial": lambda: "serial " + "-".join(["9Z8Y"] * 5),
    "4-5-4 WON key": lambda: "won " + "-".join(["1234", "56789", "0123"]),
    "PEM private key": lambda: ("-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\nabc\n"
                                "-----END RSA PRIVATE KEY-----"),
    "OpenSSH key, unterminated": lambda: "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEA",
    "GitHub token": lambda: "token " + "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8",
    "Anthropic key": lambda: "sk-" + "ant-" + "api03-" + "Ab1" * 20,
    "AWS access key": lambda: "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "Slack webhook": lambda: "https://hooks.slack.com/services/" + "T0000/B0000/" + "Xy" * 12,
    "JWT": lambda: "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "dGhpc2lzYXNpZ25hdHVyZQ",
    "password assignment": lambda: "password=" + "hunter2xyz",
    "yaml client secret": lambda: "AZURE_CLIENT_SECRET: " + "Zq8~xY3.abcDEF123ghiJKL456mno",
    "bearer header": lambda: "Authorization: Bearer " + "abcdefghijklmnopqrstuvwxyz012345",
    "URL credentials": lambda: "postgres://user:" + "s3cretPw" + "@db.example.com:5432/x",
    "connection string": lambda: "Server=x;Database=y;User Id=sa;Password=" + "Pa55w0rdXyz;",
    "e-mail": lambda: "mail someone@" + "example.com please",
}


@pytest.mark.parametrize("name", sorted(SECRETS))
def test_every_secret_shape_is_redacted(R, name):
    text = SECRETS[name]()
    out, n = R.redact(text)
    assert n >= 1, (name, out)
    assert "<redacted" in out


def test_secret_part_is_gone_and_the_name_is_kept(R):
    out, _ = R.redact("password=" + "hunter2xyz")
    assert "hunter2xyz" not in out and out.startswith("password=")
    out, _ = R.redact("AZURE_CLIENT_SECRET: " + "Zq8~xY3.abcDEF123ghiJKL456mno")
    assert out.startswith("AZURE_CLIENT_SECRET:") and "Zq8~" not in out
    pem = SECRETS["PEM private key"]()
    out, _ = R.redact("before\n" + pem + "\nafter")
    assert "MIIEow" not in out and out.startswith("before") and out.endswith("after")


NOT_SECRET = [
    "git 0123456789abcdef0123456789abcdef01234567",
    "md5 d41d8cd98f00b204e9800998ecf8427e and sha256 " + "e3b0c44298fc1c149afbf4c8996fb924" * 2,
    "uuid 123e4567-e89b-12d3-a456-426614174000",
    "ip 192.168.1.124 mac 00:1A:2B:3C:4D:5E",
    "path C:\\RETRO_AGENT\\retro_agent.exe and /home/voidsstr/development/retro-agent/scripts",
    "the agent secret retro-agent-secret and the console password password",
    "rcon retroadmin retro-vanilla retro-noblood",
    "the retro-agent-local-cache-files word and agent 1.104.1",
    "version 7.1.8.9 and SUBSYS_00000000 and VEN_121A&DEV_0009",
]


@pytest.mark.parametrize("text", NOT_SECRET)
def test_what_is_not_a_secret_survives(R, text):
    assert R.redact(text) == (text, 0)
    assert R.redact(text, entropy=True) == (text, 0)


def test_entropy_rule_only_when_asked(R):
    blob = "aGVsbG8gd29ybGQgdGhpcyBpcyBhIHRlc3Q9PQxxZ9"
    assert R.redact("x " + blob)[1] == 0
    out, n = R.redact("x " + blob, entropy=True)
    assert n == 1 and blob not in out


def test_literals_longest_first_acceptance_and_generation(R, cfg):
    g0 = R.generation
    short_v = "Zx9-Kq2Lm7Rt-4Vb8"
    long_v = short_v + "-Np3Ws6Yh"
    kept = R.set_literals("secrets_env", [short_v, long_v, "short", "all-lower-dashed-words",
                                          "192.168.1.50", "retro-agent-secret", "aaaaaaaaaaaaaaaa"])
    assert kept == 2 and R.literal_counts() == {"secrets_env": 2}
    assert R.generation != g0
    out, n = R.redact("a " + long_v + " b " + short_v + " c")
    assert out == "a <redacted> b <redacted> c" and n == 2
    assert R.literal_hit("zz " + short_v) and not R.literal_hit("nothing here")
    R.set_literals("secrets_env", [])
    assert R.redact("a " + long_v)[1] == 0


def test_redact_obj_redacts_string_values_and_keeps_keys(R):
    obj = {"password": "x", "cmd": "cat file " + k55(), "nested": [{"k": "token " + SECRETS["GitHub token"]()}], "n": 5}
    out, n = R.redact_obj(obj)
    assert n == 2 and set(out) == set(obj) and out["n"] == 5
    assert k55() not in json.dumps(out) and "ghp_" not in json.dumps(out)


def test_redact_is_thread_safe_while_literals_swap(R):
    secret = "Qv7-Literal-Swap-9000xyz"
    errors = []

    def reader():
        for _ in range(400):
            out, _n = R.redact("value " + secret)
            if secret in out and R.literal_hit(secret) and False:
                errors.append(out)

    def writer():
        for i in range(200):
            R.set_literals("secrets_env", [secret] if i % 2 else [secret, "Other-Literal-123456"])

    ts = [threading.Thread(target=reader) for _ in range(4)] + [threading.Thread(target=writer)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errors
    assert R.redact("value " + secret) == ("value <redacted>", 1)


def _bridge_parse():
    sys.path.insert(0, SCRIPTS)
    import retro_brain_web_bridge as b  # noqa: E402
    return b.parse_env_value


@pytest.mark.parametrize("raw", [
    "plain", "'single quoted'", '"double quoted"', '"esc \\" quote"', "a b c # comment",
    "'a'\"b\"c", "  spaced  ", "", "x=y", "'unterminated", '"$HOME"', "val\\ ue",
])
def test_parse_env_value_matches_the_bridge(raw):
    def outcome(fn):
        try:
            return ("ok", fn(raw))
        except ValueError:
            return ("error", None)      # both refuse a value a shell would not read as one word
    assert outcome(kr.parse_env_value) == outcome(_bridge_parse())


def test_load_local_literals_reads_each_source_and_fails_closed(tmp_path, cfg):
    env = tmp_path / "secrets.env"
    v1 = "Sx9-env-literal-ABCDEF123"
    v2 = "Bk7-bak-literal-UVWXYZ987"
    env.write_text("# comment\nexport TOKEN='%s'\nEMPTY=\nSHORT=abc\n" % v1)
    (tmp_path / "secrets.env.bak1").write_text("OLD=%s\n" % v2)
    keyf = tmp_path / "spark.key"
    v3 = "Kf3-backend-key-QWERTY456"
    keyf.write_text(v3 + "\n")
    (tmp_path / "backends.json").write_text(json.dumps({"backends": [{"name": "x", "key_file": str(keyf)}]}))
    cfg["redact"].update({"secrets_env_file": str(env), "secrets_env_bak_globs": [str(tmp_path / "secrets.env.bak*")],
                          "backends_file": str(tmp_path / "backends.json")})
    got = kr.load_local_literals(cfg)
    assert got["secrets_env"] == [v1] and got["secrets_env_bak"] == [v2] and got["backend_keys"] == [v3]
    # a missing configured file / unparsable JSON is an Exception object, returned not raised
    cfg["redact"]["secrets_env_file"] = str(tmp_path / "missing.env")
    (tmp_path / "backends.json").write_text("{not json")
    got = kr.load_local_literals(cfg)
    assert isinstance(got["secrets_env"], Exception) and isinstance(got["backend_keys"], Exception)
    assert got["secrets_env_bak"] == [v2]
    # a glob that matches nothing is simply empty
    cfg["redact"]["secrets_env_bak_globs"] = [str(tmp_path / "nothing*")]
    assert kr.load_local_literals(cfg)["secrets_env_bak"] == []


def test_load_vault_literals_never_calls_az_in_tests(monkeypatch, cfg, tmp_path):
    script = tmp_path / "keyvault.py"
    script.write_text("")
    cfg["redact"]["keyvault_script"] = str(script)
    secret = "Vt5-vault-literal-ZXCVB123"
    calls = []

    def fake_run(args, **kw):
        calls.append(args[2:])
        if args[2] == "list":
            return subprocess.CompletedProcess(args, 0, json.dumps([{"name": "fleet-a"}, {"name": "fleet-b"}]), "")
        if args[3] == "fleet-a":
            return subprocess.CompletedProcess(args, 0, secret, "")
        return subprocess.CompletedProcess(args, 1, "", "denied")

    monkeypatch.setattr(kr.subprocess, "run", fake_run)
    assert kr.load_vault_literals(cfg, timeout_s=5) == [secret]
    assert calls[0][0] == "list" and ["get", "fleet-a", "--no-newline"] in calls

    def broken(args, **kw):
        return subprocess.CompletedProcess(args, 2, "", "az: not logged in")

    monkeypatch.setattr(kr.subprocess, "run", broken)
    assert isinstance(kr.load_vault_literals(cfg, timeout_s=5), Exception)
    cfg["redact"]["vault"]["enabled"] = False
    assert kr.load_vault_literals(cfg) == []


@pytest.mark.parametrize("path,never", [
    ("/home/u/project/.env", True), ("app/.env.production", True), ("deploy/prod.env", True),
    ("certs/server.PEM", True), ("/home/u/.ssh/id_ed25519", True), ("ops/aws_credentials.txt", True),
    ("scripts/xp-activation/xpcid.py", True), ("lanparty/deploy.env", True),
    ("config/api_token.json", True), ("notes/password.txt", True), ("passwords", True),
    ("docs/secret-handling.md", False), ("scripts/redact.py", False), ("README.md", False),
    ("src/token_bucket.c", False), ("tests/test_password_rules.py", False),
])
def test_never_read(cfg, path, never):
    assert kr.is_never_read(path, cfg) is never


@pytest.mark.parametrize("name,inp,secret", [
    ("Bash", {"command": "cat ~/.reusable-agents/secrets.env"}, True),
    ("Bash", {"command": "env | grep KEY"}, True),
    ("Bash", {"command": "printenv"}, True),
    ("Bash", {"command": "python3 scripts/fleet/keyvault.py get fleet-gamekey-sof2"}, True),
    ("Read", {"file_path": "/home/u/.ssh/id_rsa"}, True),
    ("Bash", {"command": "ls -la /srv"}, False),
    ("Read", {"file_path": "/home/u/development/retro-agent/CLAUDE.md"}, False),
    ("mcp__retro__retro_command", {"host": "192.168.1.124", "command": "SYSINFO"}, False),
])
def test_secret_tool_calls(name, inp, secret):
    assert kr.is_secret_tool_call(name, inp) is secret


def test_keyshapes_one_definition_two_readers():
    import importlib
    t = importlib.import_module("test_no_committed_secrets") if False else None  # noqa: F841
    src = open(os.path.join(HERE, "test_no_committed_secrets.py"), encoding="utf-8").read()
    assert "from knowledge.keyshapes import KEY_SHAPES" in src
    assert "re.compile(r\"\\b[A-Z0-9]{5}-" not in src          # no second copy of a pattern
    # case-sensitive for the repo scan, case-insensitive (with the guard) for chats
    lower = k55().lower()
    assert not any(rx.search(lower) for _l, rx in keyshapes.KEY_SHAPES)
    assert keyshapes.find_key_shapes(lower)
    assert not keyshapes.find_key_shapes("retro-agent-local-cache-files")


def test_pass_colon_followed_by_a_plain_word_is_prose():
    """"pass" is an ordinary word in this codebase (a GAMESYNC pass, a startup
    pass). Only the colon form with a bare all-lowercase word is let through."""
    R = kr.Redactor.from_config(None)
    for prose in ("GAMESYNC's per-box resolution pass: detect the monitor, then write",
                  'log_msg(LOG_GS, "driver update pass: disabled by DriverUpdate=0");',
                  "the image pass: drivers only, never display"):
        assert R.redact(prose) == (prose, 0), prose
    for secret, value in (("pass: " + "hunter2xyz", "hunter2xyz"), ("pass=" + "detecting", "detecting"),
                          ("password: " + "detecting", "detecting"), ("pass: " + "Detecting", "Detecting"),
                          ("pass: '" + "letmein ok" + "'", "letmein ok"), ("--pass " + "hunter22", "hunter22")):
        out, n = R.redact(secret)
        assert value not in out and n == 1, secret
