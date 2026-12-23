"""h5 Glide SHADOWFIFO P1: the Win32-free policy (h5shadow.h), TRUE code, each rule broken in turn.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow, the
clean-room lane (NOT the vintage retro-3dfx Glide). Design: voodoo-cleanroom/docs/research/
v5-1222/shadow-fifo.md, 9.1 (the switch) and 9.3 (the host tests).

tests/native/test_h5_shadow_policy.c checks h5shadow.h's rules: the switch (unset, empty and 0 in
any spelling are off; 2 and 3 arm; 1 and the rest are refused), the knobs, the refusals and their
order, the cap's copy end, the alias window, the views and the log line the bench judges. Here it
is compiled against the header read from the PINNED commit (git show; no fork source is copied
into this repo), must pass, and must FAIL against every mutation below. run_all.sh compiles the
same file against a clone's working tree instead, and skips loudly without one - which is checked
here too.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import NATIVE, SRC, SHADOW, need  # noqa: E402

TEST_C = NATIVE / "test_h5_shadow_policy.c"
N_TESTS = 12


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the shadow FIFO's policy was NOT checked")
    return cc


def build_and_run(tmp, header_text, extra=()):
    tmp.mkdir(parents=True, exist_ok=True)
    defines = list(extra)
    if header_text is not None:
        h = tmp / "h5shadow.h"
        h.write_text(header_text, encoding="latin-1")
        defines.append(f'-DH5SHADOW_HEADER="{h}"')
    exe = tmp / "policy"
    r = subprocess.run([_cc(), "-std=c11", "-O0", "-g", "-Wall", f"-I{NATIVE}", f"-I{NATIVE / 'stubs'}",
                        *defines, str(TEST_C), "-lm", "-o", str(exe)], capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr
    p = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


@pytest.fixture(scope="module")
def header():
    return need(SHADOW, f"{SRC}/h5shadow.h")


def test_true_policy_passes(header, tmp_path):
    rc, out = build_and_run(tmp_path, header)
    assert rc == 0, out
    m = re.search(r"-- h5 Glide shadow FIFO policy \(h5shadow.h\): (\d+)/(\d+) tests passed --", out)
    assert m and m.group(1) == m.group(2) == str(N_TESTS), out
    assert "[SKIP]" not in out


def test_no_header_skips_loudly(tmp_path):
    rc, out = build_and_run(tmp_path, None, ["-DH5SHADOW_TEST_NO_HEADER"])
    assert rc == 0, out
    assert "[SKIP]" in out and "were NOT checked" in out, out


# (name, old, new): each breaks one rule the C test states
MUTATIONS = [
    ("parse_no_overflow_check",
     "    if (v > (0xFFFFFFFFul - (unsigned long) d) / (unsigned long) base) return 0;\n", ""),
    ("parse_no_hex",
     "  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) { base = 16; s += 2; }", ""),
    ("parse_accepts_no_digits", "  if (!digits) return 0;\n", ""),
    ("zero_spellings_not_off",
     "    } else if (v != 0) {                /* 0 in any spelling (0, 00, 0x0) is off */",
     "    } else if (v != 0 || mode[1]) {"),
    ("bad_mode_value_accepted", "      c->mode = (v <= 3) ? (int) v : -1;", "      c->mode = (int) v;"),
    ("unparsable_mode_off",
     "      c->requested = 1;                 /* not a number: asked for, refused (badvalue) */\n", ""),
    ("cap_not_whole_lines", "  c->cap &= ~(H5SF_LINE - 1);\n", ""),
    ("slice_not_whole_lines", "  c->slice &= ~(H5SF_LINE - 1);\n", ""),
    ("bad_cap_silent",
     "  if (cap && *cap) { if (h5sfParseU(cap, &v)) c->cap = v; else c->badKnob = 1; }",
     "  if (cap && *cap) { if (h5sfParseU(cap, &v)) c->cap = v; }"),
    ("alias_any_number",
     "if (h5sfParseU(alias, &v) && v <= 1) c->alias = (int) v;",
     "if (h5sfParseU(alias, &v)) c->alias = (int) v;"),
    ("cap_max_no_window_clamp", "  if (window && window / 2 < m) m = window / 2;\n", ""),
    ("cap_max_whole_ring",
     "  unsigned long m = (fifoSize / 2) & ~(H5SF_LINE - 1);", "  unsigned long m = fifoSize & ~(H5SF_LINE - 1);"),
    ("views_no_guard", "  return (fifoSize + window - 1) / window + H5SF_GUARD_VIEWS;",
     "  return (fifoSize + window - 1) / window;"),
    ("trickle_armed", "  if (c->mode == H5SF_MODE_TRICKLE) return H5SF_R_TRICKLE;\n", ""),
    ("mode0_armed",
     "  if (c->mode != H5SF_MODE_SHADOW && c->mode != H5SF_MODE_BISECT) return H5SF_R_BADVALUE;\n", ""),
    ("asm_build_armed", "  if (!e->cTriSetup) return H5SF_R_ASM;\n", ""),
    ("windowed_armed", "  if (e->windowed) return H5SF_R_WINDOWED;\n", ""),
    ("bump_armed", "  if (!e->autoBump) return H5SF_R_BUMP;\n", ""),
    ("aa_armed", "  if (e->pixelSample != 1) return H5SF_R_AA;", "  if (e->pixelSample > 4) return H5SF_R_AA;"),
    ("aaf_armed", "  if (e->aaf) return H5SF_R_AAF;\n", ""),
    ("nohw_armed", "  if (e->noHW) return H5SF_R_NOHW;\n", ""),
    ("fence_taken_armed", "  if (e->fenceLimit <= 0) return H5SF_R_FENCE;\n", ""),
    ("refusal_order_swapped",
     "  if (e->windowed) return H5SF_R_WINDOWED;\n  if (!e->autoBump) return H5SF_R_BUMP;\n",
     "  if (!e->autoBump) return H5SF_R_BUMP;\n  if (e->windowed) return H5SF_R_WINDOWED;\n"),
    ("fifo_alignment_unchecked", "      (e->cardStart & (H5SF_LINE - 1)))", "      0)"),
    ("cap_end_off_by_one", "  if (fp - copy <= cap) return copy;", "  if (fp - copy < cap) return copy;"),
    ("cap_end_not_a_line", "  end = (fp - keep) & ~(H5SF_LINE - 1);", "  end = (fp - keep);"),
    ("cap_end_moves_back", "  return (end > copy) ? end : copy;", "  return end;"),
    ("cap_end_keep0_copies_nothing", "  if (!keep) return fp;", "  if (!keep) return copy;"),
    ("alias_drain_off_by_one", "  return window && backlog + writeSize > window;",
     "  return window && backlog + writeSize >= window;"),
    ("alias_too_big_plain", "  return window && writeSize > window;", "  return writeSize > window;"),
    ("log_forced_misses_alias", "    if (i == H5SF_D_CAP || i == H5SF_D_ALIAS) forced += s->bytes[i];",
     "    if (i == H5SF_D_CAP) forced += s->bytes[i];"),
    ("log_hides_fence_only_drains", "    if (!s->drains[i] && !s->bytes[i]) continue;",
     "    if (!s->bytes[i]) continue;"),
    ("log_no_crlf", '  h5sfPutS(&o, "\\r\\n");', '  h5sfPutS(&o, "\\n");'),
    ("log_overruns", "static void h5sfPutS(h5sf_out *o, const char *s) { while (*s && o->left > 1)",
     "static void h5sfPutS(h5sf_out *o, const char *s) { while (*s && o->left > 0)"),
    ("drain_names_shifted", '"busy", "flush", "lock", "unlock"', '"busy", "flush", "unlock", "lock"'),
]


@pytest.mark.parametrize("mut", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_is_caught(header, tmp_path, mut):
    name, old, new = mut
    assert header.count(old) == 1, f"{name}: {old!r} occurs {header.count(old)} times in h5shadow.h"
    rc, out = build_and_run(tmp_path, header.replace(old, new))
    assert rc is not None, f"{name} did not compile: {out[-1500:]}"
    assert rc != 0, f"{name} was NOT caught:\n{out[-2500:]}"
