"""No product key, CD key or serial may be committed to this repo.

WHY THIS EXISTS.  Every secret the fleet depends on lives in Azure Key Vault
`nsc-secrets-kv`; the repo is supposed to carry only the NAME of a secret and
the command that fetches it.  That convention holds today -- `git log -p --all`
was swept on 2026-08-30 and no key-shaped literal has ever been committed -- but
it holds only as long as nothing quietly breaks it.  A key pasted into a script
"just to test it" is permanent: rewriting published history is a whole
negotiation, so the cheap moment to catch it is before the commit.

CRYING WOLF IS THE FAILURE MODE HERE.  A guard that fires on hashes, GUIDs and
version strings gets muted within a week and then protects nothing.  So every
pattern below is anchored to a SHAPE THAT ONLY KEYS HAVE, placeholders are
excluded explicitly, and binaries are skipped rather than guessed at.

The strongest check is the last one: it fetches each `fleet-gamekey-*` secret
from the vault and greps the tree for that literal value, which catches any
shape at all.  It SKIPS LOUDLY when `az` is unavailable -- a silent skip would
let the guard rot into decoration.
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# This file necessarily contains the patterns it hunts for, and SECRETS.md
# documents the rotation command with an all-X placeholder in it.
SELF = os.path.relpath(os.path.abspath(__file__), REPO)
ALLOWED_FILES = {
    SELF,
    "tests/python/test_no_committed_secrets.py",
    "scripts/pxe/SECRETS.md",
}

# A literal is a placeholder, not a leak, when it looks like one.
PLACEHOLDER = re.compile(
    r"^(?:[X]+|[x]+|[A-Z])(?:[-][X]+|[-][x]+|[-][A-Z])*$"
    r"|^(?:AAAAA|11111|00000|12345)",
)


# Microsoft's base-24 product-key alphabet, in order. It omits the characters
# that look like one another (A/4, E/3, I/1, L, N, O/0, S/5, U/V, Z/2).
_B24 = "BCDFGHJKMPQRTVWXY2346789"


def _is_alphabet_walk(lit):
    """True for a fixture key written by walking the key alphabet in order.

    `BCDFG-HJKMP-QRTVW-XY234-6789B` is not a leak - it is what someone writes
    when they need a key-SHAPED string the real encoder will accept. The
    encoder rejects any character outside _B24, so such a fixture cannot be
    built from "XXXXX" or "AAAAA"; it has to come out of this alphabet, which
    is why the plain PLACEHOLDER rule above cannot cover it.

    A consecutive run of the alphabet (wrapping allowed, since 25 characters do
    not divide 24) is not a key anyone was issued. A real key has one chance in
    roughly 24**24 of walking the alphabet in order, so this cannot launder a
    genuine key by accident - and it stays narrow, unlike adding the file to
    ALLOWED_FILES, which would blind the scanner to a real key pasted into that
    same file later.
    """
    body = lit.replace("-", "").upper()
    if len(body) < 20 or any(c not in _B24 for c in body):
        return False
    n = len(_B24)
    return all(
        (_B24.index(b) - _B24.index(a)) % n == 1
        for a, b in zip(body, body[1:])
    )


def _tracked_text_files():
    out = subprocess.run(
        ["git", "-C", REPO, "ls-files", "-z"],
        capture_output=True, text=True, check=True).stdout
    for rel in out.split("\0"):
        if not rel:
            continue
        path = os.path.join(REPO, rel)
        if not os.path.isfile(path) or os.path.islink(path):
            continue
        if os.path.getsize(path) > 4 * 1024 * 1024:
            continue
        try:
            with open(path, "rb") as fh:
                head = fh.read(8192)
            if b"\0" in head:            # binary -- skip rather than guess
                continue
            with open(path, "r", errors="replace") as fh:
                yield rel, fh.read()
        except OSError:
            continue


def _tracked_binary_files():
    """Every tracked file `_tracked_text_files` skips as binary, as bytes.

    ADDED 2026-12-23. The text scan skips any file with a NUL in its first
    8 KB, and the Half-Life CD key went straight through that gap: four Dr
    Watson crash dumps of hl.exe (`user.dmp`, collected by
    scripts/benchmarks/v56k_diag.py into vcr-kmd evidence folders, committed
    2026-09-30 and 2026-10-02) carry the game's process memory, and with it
    the key it had read from the registry. A crash dump, a ring dump, a
    screenshot of a key dialog: binary is exactly where process memory lands.
    """
    out = subprocess.run(
        ["git", "-C", REPO, "ls-files", "-z"],
        capture_output=True, text=True, check=True).stdout
    for rel in out.split("\0"):
        if not rel:
            continue
        path = os.path.join(REPO, rel)
        if not os.path.isfile(path) or os.path.islink(path):
            continue
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            yield rel, data


def _byte_forms(value):
    """The ways a secret's value sits in a binary: ANSI and UTF-16LE, each with
    and without its dashes (Windows keeps registry strings in UTF-16)."""
    forms = set()
    for v in (value, value.replace("-", "")):
        if len(v) >= 8:
            forms.add(v.encode("latin-1", "ignore"))
            forms.add(v.encode("utf-16-le"))
    return forms


# Shapes that essentially only CD/product keys have. ONE definition, shared
# with the shared-memory redactor (scripts/knowledge/redact.py applies the same
# shapes case-insensitively): moving a pattern moves both guards.
sys.path.insert(0, os.path.join(REPO, "scripts"))
from knowledge.keyshapes import KEY_SHAPES  # noqa: E402


# Values that are fleet-wide CONVENTIONS on an isolated LAN, documented as
# deliberately not secret in CLAUDE.md ("Deliberately NOT secret - documented,
# not hidden"). They are vaulted so the record exists, but they appear in the
# tree by design and must never be reported as leaks.
CONVENTIONAL_NOT_SECRET = {
    "password",              # the console account on every box; XP auto-login
                             # requires it in cleartext, and ~20 scripts assume it
    "retro-agent-secret",    # the agent's shared secret, compiled in as the default
    "retroadmin",            # the game servers' rcon password
    "retro-vanilla",
    "retro-noblood",
    "admin",
}


def test_no_key_shaped_literal_is_committed():
    hits = []
    for rel, text in _tracked_text_files():
        if rel in ALLOWED_FILES:
            continue
        for label, rx in KEY_SHAPES:
            for m in rx.finditer(text):
                lit = m.group(0)
                if PLACEHOLDER.match(lit) or _is_alphabet_walk(lit):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                # Report the SHAPE and the location, never the value itself --
                # a failing test's output is itself a place a key must not land.
                hits.append("%s:%d  %s  (%d chars, masked)"
                            % (rel, line, label, len(lit)))
    assert not hits, (
        "key-shaped literals are committed to this repo. Put the value in "
        "nsc-secrets-kv (see .claude/skills/fleet-keyvault/SKILL.md) and reference "
        "it by NAME here. Do NOT rewrite published git history without asking the "
        "user first.\n  " + "\n  ".join(hits))


def test_no_engine_key_file_is_tracked():
    """q3key / sof2key / cdkey are plain-text CD-key files.  They belong in the
    staged library on the share and in the vault, never in git."""
    out = subprocess.run(["git", "-C", REPO, "ls-files"],
                         capture_output=True, text=True, check=True).stdout
    bad = [p for p in out.split("\n")
           if os.path.basename(p).lower() in
           {"q3key", "sof2key", "cdkey", "jakey", "jokey", "rtcwkey", "efkey"}]
    assert not bad, "engine CD-key files are tracked in git: %s" % bad


def test_no_private_key_or_azure_connection_string_is_committed():
    markers = [
        ("openssh/pem private key", re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC|DSA|PGP) PRIVATE KEY-----")),
        ("azure storage connection string", re.compile(r"AccountKey=[A-Za-z0-9+/]{40,}")),
        ("anthropic api key", re.compile(r"sk-ant-[A-Za-z0-9]{20,}")),
        ("aws access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ]
    hits = []
    for rel, text in _tracked_text_files():
        if rel in ALLOWED_FILES:
            continue
        for label, rx in markers:
            if rx.search(text):
                hits.append("%s  %s" % (rel, label))
    assert not hits, "credential material is committed: %s" % hits


def test_the_vaulted_secrets_do_not_appear_in_the_tree():
    """The catch-all: compare against the REAL values.  Shape-matching can only
    catch shapes we thought of; this catches anything at all.

    WIDENED 2026-08-31 from `fleet-gamekey-*` to **every `fleet-*` secret**.
    The vault stopped being only game keys: `fleet-cloudflare-api-token` and the
    R2 key pair are live credentials to an internet-facing service, so a leak
    of one reaches past this isolated LAN in a way a 1999 CD key never could --
    and they are exactly the kind of value that gets pasted into a config while
    debugging. A guard scoped to the *old* contents of the vault protects least
    where it now matters most.

    Two consequences worth stating, because both are deliberate:
      * `fleet-cloudflare-r2-s3-endpoint` is NOT secret and is checked anyway.
        Committing it is harmless, so if this ever fires on that one, just
        exclude it -- do not weaken the prefix.
      * A short or highly generic secret value would drown this in false
        positives; the length floor below is what keeps that from happening.

    Skips loudly (never silently) when the vault cannot be reached -- offline,
    or `az` not logged in -- because a guard that quietly passes is worse than
    no guard.
    """
    if not shutil.which("az"):
        pytest.skip("SKIPPED (az not installed) - the strongest secret guard did NOT run")
    probe = subprocess.run(["az", "account", "show", "-o", "none"],
                           capture_output=True, text=True)
    if probe.returncode != 0:
        pytest.skip("SKIPPED (az not logged in) - the strongest secret guard did NOT run; "
                    "run `az login` to arm it")

    listing = subprocess.run(
        ["az", "keyvault", "secret", "list", "--vault-name", "nsc-secrets-kv",
         "--query", "[?starts_with(name,'fleet-')].name", "-o", "tsv"],
        capture_output=True, text=True, timeout=180)
    if listing.returncode != 0:
        pytest.skip("SKIPPED (vault unreachable) - the strongest secret guard did NOT run")

    names = [n.strip() for n in listing.stdout.split("\n") if n.strip()]
    assert names, "no fleet-* secrets in nsc-secrets-kv - has the vault been emptied?"
    # The widening is the point of this test; assert it actually happened
    # rather than trusting the query string to stay correct.
    assert any(n.startswith("fleet-gamekey") for n in names), (
        "no fleet-gamekey-* secrets returned - the listing query has regressed")

    values = {}
    for name in names:
        r = subprocess.run(
            ["az", "keyvault", "secret", "show", "--vault-name", "nsc-secrets-kv",
             "--name", name, "--query", "value", "-o", "tsv"],
            capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            continue
        v = r.stdout.strip()
        # Too short to grep for without drowning in coincidences.
        if len(v) < 8:
            continue
        # A secret whose VALUE is a deliberately-public fleet convention must
        # not be grepped for: `password` and `retro-agent-secret` appear in
        # almost every source file as ordinary words, struct fields and
        # documented defaults. Widening the prefix immediately lit up 20+ files
        # on `fleet-nas-...-password`, whose value is the literal word
        # "password" -- CLAUDE.md's "Deliberately NOT secret" section says so
        # explicitly. Reporting those would be a permanent red light, and a
        # guard that cries wolf gets ignored, which is how the real one gets
        # missed. Excluded BY VALUE, not by name, so a genuine secret can never
        # be skipped just because someone named it badly.
        if v.lower() in CONVENTIONAL_NOT_SECRET:
            continue
        values[name] = v

    hits = []
    for rel, text in _tracked_text_files():
        for name, v in values.items():
            if v in text or v.replace("-", "") in text:
                hits.append("%s contains the literal value of %s" % (rel, name))

    # The binary half (2026-12-23): one combined pattern, then a per-secret
    # check only for the rare file that matches, so 1.6 GB costs ~10 s.
    # A value with fewer than 4 distinct characters is left to the text half:
    # in binary data it cannot be told from noise (the Team Arena q3key is one
    # digit sixteen times, which is also a JPEG quantisation table - seven
    # thumbnails matched it at byte 108).
    forms = {name: _byte_forms(v) for name, v in values.items() if len(set(v.replace("-", ""))) >= 4}
    every = sorted({f for fs in forms.values() for f in fs}, key=len, reverse=True)
    binaries = 0
    if every:
        rx = re.compile(b"|".join(re.escape(f) for f in every))
        for rel, data in _tracked_binary_files():
            binaries += 1
            if rx.search(data):
                for name, fs in forms.items():
                    if any(f in data for f in fs):
                        hits.append("%s (binary) contains the value of %s" % (rel, name))
    # The widening is the point; assert it ran rather than trusting it did.
    assert binaries > 0, "no tracked binary file was scanned - the binary half has regressed"
    assert not hits, (
        "a vaulted secret's literal value is committed to this repo:\n  "
        + "\n  ".join(hits)
        + "\nReference it by vault NAME. Tell the user before rewriting history.")


def test_the_binary_scan_sees_what_the_text_scan_skips():
    """The 2026-12-23 gap, pinned without the vault: a value inside a file with
    a NUL in its first 8 KB is invisible to `_tracked_text_files` and must be
    visible to `_tracked_binary_files`, in both encodings."""
    probe = "ZZQX-TEST-0000-NOTAKEY"
    blob = b"\0" * 16 + probe.encode() + b"\0" + probe.replace("-", "").encode("utf-16-le")
    forms = _byte_forms(probe)
    assert probe.encode() in forms and probe.replace("-", "").encode("utf-16-le") in forms
    assert all(any(f in blob for f in forms) for _ in (0,))
    assert any(f in blob for f in forms if f.startswith(b"Z\0"))       # the UTF-16 form
    text_rels = {rel for rel, _ in _tracked_text_files()}
    bin_rels = {rel for rel, _ in _tracked_binary_files()}
    assert bin_rels, "no tracked binary files found"
    assert not (text_rels & bin_rels), "a file was read as both text and binary"


def test_the_alphabet_walk_exemption_cannot_launder_a_real_key():
    """The narrow exemption must stay narrow.

    `_is_alphabet_walk` exists so a test fixture built from the key alphabet
    (the encoder rejects anything else, so a fixture cannot say "XXXXX") is not
    reported as a leak. If it ever accepted an ordinary key-shaped string it
    would silently switch the scanner off, which is worse than not having it.
    """
    # what a fixture looks like: the alphabet, in order, wrapping
    assert _is_alphabet_walk("BCDFG-HJKMP-QRTVW-XY234-6789B")
    assert _is_alphabet_walk("CDFGH-JKMPQ-RTVWX-Y2346-789BC")
    assert _is_alphabet_walk("BCDFGHJKMPQRTVWXY2346789")      # no dashes

    # what a real key looks like: same alphabet, not in order. These two
    # are INVENTED scrambles, not anyone's key - the sibling test
    # test_the_vaulted_secrets_do_not_appear_in_the_tree fails the suite if a
    # vaulted value is ever pasted here, and it caught exactly that mistake
    # while this test was being written.
    assert not _is_alphabet_walk("QW2XB-4KMTG-9CJ6R-HD3PF-7VY8B")
    assert not _is_alphabet_walk("T7BMC-3XQ9K-J4WGD-2FYHR-V68PB")
    # one character out of place is enough to make it a key again
    assert not _is_alphabet_walk("BCDFG-HJKMP-QRTVW-XY234-6789C")
    # a descending run is not a walk
    assert not _is_alphabet_walk("9876432-YXWVT-RQPMK-JHGFD-CB")
    # too short to be a key at all
    assert not _is_alphabet_walk("BCDFG-HJKMP")
    # right length, wrong alphabet (contains A, E, I, L, N, O, S, U, Z or 0/1/5)
    assert not _is_alphabet_walk("ABCDE-FGHIJ-KLMNO-PQRST-UVWXY")


def test_the_scanner_still_catches_a_key_that_is_not_a_walk():
    """End to end: a plausible key literal in a tracked file is still a hit."""
    for _label, rx in KEY_SHAPES:
        for m in rx.finditer("key = QW2XB-4KMTG-9CJ6R-HD3PF-7VY8B"):
            lit = m.group(0)
            if PLACEHOLDER.match(lit) or _is_alphabet_walk(lit):
                raise AssertionError(
                    "the scanner would let a real Microsoft-shaped key through")
            return
    raise AssertionError("no KEY_SHAPES pattern matched a 5x5 product key")
