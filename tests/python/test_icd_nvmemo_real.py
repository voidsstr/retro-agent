"""voodoo-cleanroom ICD 0.1.111-nv10memo candidate (the NV10 classifier's program memo), RUN on
the host: the fork's own fxnv10.h + fxnvmatch.h (fork retro3dfx-gl, branch
retro3dfx-0111-nv10memo, pinned below, off the 0.1.108-int merge 15a6742) over streams of
combiner calls (tests/native/harness/icd_nvmemo_real.c).

Why: on .124 (perf_1225/icd0108s6, DOOM 3 timedemo, NV10 ratio) the classifier that runs on every
draw under combiners was fxnvClassify 2.3 % + fxnvm_mark_read 0.7 % of the profile - about 1.8 us
a draw over 4.3 M draws. The structural cache (8 entries) saves the MATCHER, not the key: DOOM 3
sets each pass's program again, so every draw's serial moves and every draw walks the liveness,
builds the 36-word key and FNV-hashes it byte by byte.

RETROGL_NV10MEMO=1 (opt-in) puts a memo ahead of the key: a state whose program (enabled,
colorSumClamp, numGeneral, the general combiners below numGeneral, the final combiner - never
C0/C1 nor the serial) and mask equal one of the last 16 that went through the key path takes that
one's answer, while the cache entry its key was found in still holds it (a generation per entry).
It is correct only if (1) off is 0.1.108-int's classifier answer for answer, (2) on gives every
classify the same answer - kind, variant, hash, lookups, misses - and leaves the structural cache
exactly as off leaves it, and (3) every memo answer's key IS the key of the entry it names (the
key reads no constant and no stage at or above numGeneral). The harness checks (2) and (3) after
every classify and prints a per-stream digest of every answer; the test checks (1) by comparing
the candidate's digests with the base build's, and that each of seven mutants of the memo FAILS.

Skips LOUDLY when no fork clone holds the pinned commits or there is no host C compiler. NOT RUN
ON SILICON: the frame rate it buys is the box's question
(voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo, unarmed).
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl", fss.MAIN_CR / "build/retro3dfx-gl")
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_nvmemo_real.c"
GL = "src/mesa/drivers/glide"

PIN = "8d2970f565f0a343ef87b6d40c0322c7ed79c280"    # retro3dfx-0111-nv10memo head
BASE = "15a6742"                                     # retro3dfx-0108-int: the candidate's parent
STREAMS = ("doom3", "constants", "evict", "random", "random2")

# the candidate's change, file by file: only these three, and fxdd.c only in its tag
CHANGED = {f"{GL}/fxnvmatch.h", f"{GL}/fxnvdraw.c", f"{GL}/fxdd.c"}

ARCHIVE = Path.home() / ".retro-fleet/v5-builds/icd0111nv10memo"
DLL_NAME = "opengl32_retail_v0.1.111-nv10memo_3dd4688d.dll"
DLL_MD5 = "3dd4688d4a49ec6c8cd3cdf43d1fac71"


def clone():
    for c in CLONES:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (PIN, BASE)):
            return c
    pytest.skip("no retro3dfx-gl clone holds the 0.1.111-nv10memo commits %s / %s (branch "
                "retro3dfx-0111-nv10memo) - the host run of the memo did NOT run"
                % (PIN[:7], BASE[:7]))


def cc():
    c = shutil.which("gcc") or shutil.which("cc")
    if not c:
        pytest.skip("no host C compiler - the host run of the memo did NOT run")
    return c


def headers(root, ref, dest, edit=None):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("fxnv10.h", "fxnvmatch.h"):
        text = fss.show(root, ref, f"{GL}/{f}")
        if edit and f == "fxnvmatch.h":
            text = edit(text)
        (dest / f).write_text(text, encoding="latin-1")
    return dest


def build_run(inc, exe):
    r = subprocess.run([cc(), "-O2", "-std=c99", "-D_POSIX_C_SOURCE=199309L", "-Wall", "-Wextra",
                        "-Wno-unused-function", "-Werror", f"-I{inc}", str(HARNESS), "-o",
                        str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build against {inc}:\n{r.stderr[-3000:]}"
    p = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout


def parse(out):
    res = {}
    for ln in out.splitlines():
        if ln.startswith("STREAM "):
            t = ln.split()
            res[t[1]] = {t[i]: t[i + 1] for i in range(2, len(t) - 1, 2)}
    return res


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    root = clone()
    work = tmp_path_factory.mktemp("nvmemo")
    rc_b, out_b = build_run(headers(root, BASE, work / "base"), work / "nvm_base")
    rc_c, out_c = build_run(headers(root, PIN, work / "cand"), work / "nvm_cand")
    return {"root": root, "work": work, "base": (rc_b, out_b), "cand": (rc_c, out_c)}


def test_the_candidate_changes_three_files_on_the_base():
    root = clone()
    r = subprocess.run(["git", "-C", str(root), "diff", "--name-only", BASE, PIN],
                       capture_output=True, text=True, check=True)
    assert set(r.stdout.split()) == CHANGED
    r = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", BASE, PIN])
    assert r.returncode == 0, "the candidate is not on 0.1.108-int"
    d = subprocess.run(["git", "-C", str(root), "diff", BASE, PIN, "--", f"{GL}/fxdd.c"],
                       capture_output=True, text=True, check=True).stdout
    changed = [ln for ln in d.splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    assert changed == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.108-int]";',
                       '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.111-nv10memo]";']


def test_the_switch_is_opt_in_and_logged():
    root = clone()
    d = fss.show(root, PIN, f"{GL}/fxnvdraw.c")
    # read once with fxdoom3.h's on/off reader: only an "on" word turns it on
    assert re.search(r'nvd_memo_on = fxdm_offon\(getenv\("RETROGL_NV10MEMO"\), &nvd_memo_known\)'
                     r' == FXDM_ON;', d)
    assert "fxMesa->nvm->memo_on = nvd_memo_on;" in d
    assert d.count("memo_on =") == 2, "memo_on is set somewhere else too"
    assert '"nv10 memo: RETROGL_NV10MEMO=%d%s (fxnvmatch.h) - %s"' in d
    assert '"nv10 memo totals: RETROGL_NV10MEMO=%d - %lu of the classifier\'s %lu lookup(s) "' in d
    m = fss.show(root, PIN, f"{GL}/fxnvmatch.h")
    assert "if (c->memo_on) {                /* [0.1.111-nv10memo] step 0 */" in m
    # the context comes from CALLOC: memo_on is 0 unless the switch set it
    assert "fxMesa->nvm = (struct fxnvm_ctx *) CALLOC(sizeof(struct fxnvm_ctx));" in d


def test_off_is_the_base_answer_for_answer(runs):
    rc_b, out_b = runs["base"]
    rc_c, out_c = runs["cand"]
    assert rc_b == 0 and out_b.rstrip().endswith("OK"), out_b[-2000:]
    assert rc_c == 0 and out_c.rstrip().endswith("OK"), out_c[-2000:]
    b, c = parse(out_b), parse(out_c)
    assert set(b) == set(c) == set(STREAMS)
    for s in STREAMS:
        for k in ("steps", "digest", "lookups", "misses"):
            assert b[s][k] == c[s][k], (s, k, b[s][k], c[s][k])
        # old value: the base has no memo at all
        assert "memo_hits" not in b[s] and "memo_hits" in c[s]


def test_on_answers_doom3_from_the_memo_and_every_answer_is_the_key_paths(runs):
    c = parse(runs["cand"][1])
    d = c["doom3"]
    steps, hits = int(d["steps"]), int(d["memo_hits"])
    # every classify after the first sight of each program is a memo answer; the
    # base built and hashed the key on every one (lookups == steps)
    assert int(d["lookups"]) == steps
    assert hits >= steps - 16 and int(d["memo_stale"]) == 0, d
    assert int(d["memo_made"]) <= 16, d
    assert int(c["constants"]["memo_hits"]) >= int(c["constants"]["steps"]) - 8
    for s in STREAMS:
        assert int(c[s]["keyok"]) == int(c[s]["memo_hits"]), s
    # the eviction stream: memos DO go stale (entries rewritten) and none answered wrongly
    assert int(c["evict"]["memo_stale"]) > 1000 and int(c["evict"]["memo_hits"]) > 1000
    assert int(c["random"]["memo_hits"]) > 1000 and int(c["random"]["memo_stale"]) > 0
    t = re.search(r"^TIME doom3 off_ns ([\d.]+) on_ns ([\d.]+)", runs["cand"][1], re.M)
    assert t, "no TIME line"
    print(f"\nhost classify: off {t.group(1)} ns, on {t.group(2)} ns (reported, not judged)")


MUTANTS = {
    # a memo that ignores its cache entry's generation answers for an evicted key
    "no_generation": ("if (c->sgen[m->slot] != m->gen) {", "if (0) {"),
    # the generation never moves
    "no_bump": ("c->sgen[i] = ++c->gen;", "(void) 0;"),
    # the mask left out of the compare: P3's program under alpha only is another key
    "no_mask": ("if (!m->used || m->mask != mask || !fxnvm_prog_same(&m->prog, s))",
                "if (!m->used || !fxnvm_prog_same(&m->prog, s))"),
    # only stage 0 compared: a program that differs in a live stage 1 is conflated
    "stage0_only": ("n = sizeof(a->stage[0]) * (size_t) ng / sizeof(unsigned int);",
                    "n = sizeof(a->stage[0]) / (sizeof(unsigned int));"),
    # the final combiner left out
    "no_final": ("n = sizeof(a->fin) / (sizeof(unsigned int));", "n = 0;"),
    # numGeneral left out of the compare
    "no_ngc": ("|| ng != b->numGeneral)", ")"),
    # the memo made and asked in a context with memo_on = 0 (both of its places)
    "ignores_switch": ("if (c->memo_on) {", "if (1) {"),
}
MUTANT_COUNT = {"ignores_switch": 2}


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_a_mutant_of_the_memo_fails(runs, name):
    old, new = MUTANTS[name]
    text = fss.show(runs["root"], PIN, f"{GL}/fxnvmatch.h")
    assert text.count(old) == MUTANT_COUNT.get(name, 1), f"mutant {name}: its line count"
    inc = headers(runs["root"], PIN, runs["work"] / f"mut_{name}",
                  edit=lambda t: t.replace(old, new))
    rc, out = build_run(inc, runs["work"] / f"nvm_{name}")
    assert rc != 0 and "DIVERGE" in out, f"mutant {name} PASSED the harness:\n{out[-1500:]}"


def test_the_archived_dll_is_the_candidate():
    dll = ARCHIVE / DLL_NAME
    if not dll.is_file():
        pytest.skip(f"no {dll} on this host - the DLL check did NOT run")
    import hashlib
    data = dll.read_bytes()
    assert hashlib.md5(data).hexdigest() == DLL_MD5
    assert (ARCHIVE / "MD5SUMS").read_text().split() == [DLL_MD5, DLL_NAME]
    assert b"[voodoo-cleanroom 0.1.111-nv10memo]" in data
    assert b"nv10 memo: RETROGL_NV10MEMO=%d%s (fxnvmatch.h) - %s" in data
    assert b"nv10 memo totals: RETROGL_NV10MEMO=%d" in data
