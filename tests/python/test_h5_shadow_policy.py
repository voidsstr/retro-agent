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

P2 (094n, SHADOW_P2): the same C file judges the P2 header - mode 1 arms there, and its knobs (L,
BW), the model of the posted-write buffer (constants, bytes outstanding, the budget, the copy's
effect and the feedback, the ready time), the packet-end ring and the v2 log line are checked too
(the C file's (f)-(i), compiled where the header defines H5SF_D_TRICKLE). Every P1 mutation whose
rule P2 keeps is run against P2 as well, and MUTATIONS_P2 breaks each P2 rule in turn.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import NATIVE, SRC, SHADOW, SHADOW_P2, need  # noqa: E402

TEST_C = NATIVE / "test_h5_shadow_policy.c"
N_TESTS = 12
N_TESTS_P2 = 20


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


@pytest.fixture(scope="module")
def header_p2():
    return need(SHADOW_P2, f"{SRC}/h5shadow.h")


@pytest.mark.parametrize("which", ("p1", "p2"))
def test_true_policy_passes(header, header_p2, tmp_path, which):
    rc, out = build_and_run(tmp_path, header if which == "p1" else header_p2)
    assert rc == 0, out
    m = re.search(r"-- h5 Glide shadow FIFO policy \(h5shadow.h\): (\d+)/(\d+) tests passed --", out)
    want = N_TESTS if which == "p1" else N_TESTS_P2
    assert m and m.group(1) == m.group(2) == str(want), out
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


# the P1 rules P2 changed on purpose (mode 1 arms in P2): not run against P2
P1_ONLY = {"trickle_armed", "mode0_armed"}
MUTATIONS_P2 = [
    ("mode1_refused",
     "  if (c->mode != H5SF_MODE_TRICKLE && c->mode != H5SF_MODE_SHADOW && c->mode != H5SF_MODE_BISECT)",
     "  if (c->mode == H5SF_MODE_TRICKLE) return H5SF_R_TRICKLE;\n  if (c->mode != H5SF_MODE_SHADOW && c->mode != H5SF_MODE_BISECT)"),
    ("mode0_armed_p2", "  if (c->mode != H5SF_MODE_TRICKLE && c->mode != H5SF_MODE_SHADOW && c->mode != H5SF_MODE_BISECT)\n"
     "    return H5SF_R_BADVALUE;\n", ""),
    ("lead_default", "  c->lead = H5SF_DEF_LEAD; c->bw = H5SF_DEF_BW;", "  c->lead = 896; c->bw = H5SF_DEF_BW;"),
    ("lead_no_range", "v >= H5SF_MIN_LEAD && v <= H5SF_MAX_LEAD) c->lead = v;", "1) c->lead = v;"),
    ("bw_no_range", "v >= 1 && v <= H5SF_MAX_BW) c->bw = v;", "1) c->bw = v;"),
    ("bad_lead_silent", "c->lead = v; else c->badKnob = 1;", "c->lead = v;"),
    ("params_no_tsc_floor", "  if (tscHz < 1000000ull || tscHz > 100000000000ull) return 0;\n", ""),
    ("params_cpb_swapped", "  c = (tscHz << 16) / bus;", "  c = (bus << 16) / tscHz;"),
    ("params_zero_accepted", "  if (!c || !b || !l || !n ||", "  if ("),
    ("out_rounds_down", "  return (unsigned long) ((ahead * bpc16 + 0xFFFFull) >> 16);",
     "  return (unsigned long) ((ahead * bpc16) >> 16);"),
    ("out_not_capped", "  if (ahead > leadCyc) ahead = leadCyc;\n", ""),
    ("budget_ignores_out", "  if (out >= lead) return 0;\n  n = lead - out;", "  n = lead;"),
    ("budget_ignores_slice", "  if (n > slice) n = slice;\n", ""),
    ("budget_ignores_backlog", "  if (n > backlog) n = backlog;\n", ""),
    ("budget_not_lines", "  return n & ~(H5SF_LINE - 1);", "  return n;"),
    ("no_feedback", "  if (*slow) return full;\n", ""),
    ("feedback_off_by_one", "  *slow = (t1 - t0) > (busy >> 2) + H5SF_SLOW_CYC;", "  *slow = (t1 - t0) >= (busy >> 2) + H5SF_SLOW_CYC;"),
    ("not_queued_behind", "  t = ((tDrain > t0) ? tDrain : t0) + busy;", "  t = t0 + busy;"),
    ("not_capped_at_l", "  return (t < full) ? t : full;", "  return t;"),
    ("clock_back_unguarded", "  if (t1 < t0) t1 = t0;", "  if (0) t1 = t0;"),
    ("ready_a_line_late", "  const h5sf_u64 d = (leadCyc > lineCyc) ? (h5sf_u64) (leadCyc - lineCyc) : 0;",
     "  const h5sf_u64 d = (leadCyc > 2 * lineCyc) ? (h5sf_u64) (leadCyc - 2 * lineCyc) : 0;"),
    ("ring_no_spacing", "  if (n && (fpOff < s->ringLast + H5SF_LINE || n >= H5SF_RING)) return;",
     "  if (n && n >= H5SF_RING) return;"),
    ("ring_overflows", "  if (n && (fpOff < s->ringLast + H5SF_LINE || n >= H5SF_RING)) return;",
     "  if (n && fpOff < s->ringLast + H5SF_LINE) return;"),
    ("ring_drop_keeps_copied", "s->ring[s->ringHead & (H5SF_RING - 1)] <= off)", "s->ring[s->ringHead & (H5SF_RING - 1)] < off)"),
    ("ring_take_past_budget", "    if (e > limit) break;", "    if (e > limit + 64) break;"),
    ("ring_take_ignores_fp", "  if (fpOff <= limit) return fpOff;\n", ""),
    ("log_sync_counts_trickle", '  h5sfPutKV(&o, "bytes_sync", sites - s->bytes[H5SF_D_TRICKLE]);',
     '  h5sfPutKV(&o, "bytes_sync", sites);'),
    ("log_v1", "#define H5SF_VERSION      2", "#define H5SF_VERSION      1"),
    ("log_lead_from_state_only", '  h5sfPutKV(&o, "lead", s->lead ? s->lead : c->lead);', '  h5sfPutKV(&o, "lead", s->lead);'),
    ("refuse_names_shifted", '"no-tsc", "ring-alloc"', '"ring-alloc", "no-tsc"'),
    # the reviews' log fields (6d23793): the timed cycles, each under its own name
    ("log_cyc_other_as_trickle", '  h5sfPutKV(&o, "cyc_other", s->cycOther);', '  h5sfPutKV(&o, "cyc_other", s->cycTrickle);'),
    ("log_no_timed_copies", '  h5sfPutKV(&o, "timed_copies", s->timedCopies);\n', ''),
]


@pytest.mark.parametrize("mut", [m for m in MUTATIONS if m[0] not in P1_ONLY] + MUTATIONS_P2,
                         ids=[m[0] for m in MUTATIONS if m[0] not in P1_ONLY] + [m[0] for m in MUTATIONS_P2])
def test_p2_mutation_is_caught(header_p2, tmp_path, mut):
    name, old, new = mut
    assert header_p2.count(old) == 1, f"{name}: {old!r} occurs {header_p2.count(old)} times in P2's h5shadow.h"
    rc, out = build_and_run(tmp_path, header_p2.replace(old, new))
    assert rc is not None, f"{name} did not compile: {out[-1500:]}"
    assert rc != 0, f"{name} was NOT caught:\n{out[-2500:]}"
