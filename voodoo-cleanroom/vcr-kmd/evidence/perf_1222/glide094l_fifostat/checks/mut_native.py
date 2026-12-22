"""Mutation check of tests/native/test_h5_fifostat.c (clean-room lane, perf_1222/glide094l_fifostat):
plant a wrong version of the pinned header (tests/native/h5fifostat_pin.h = the fork's h5fifostat.h)
in a temporary directory, build the test against it, expect a failure. Host only.

    python3 checks/mut_native.py     (output: checks/mut_native.txt)
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]   # checks/ -> glide094l_fifostat -> perf_1222 -> evidence -> vcr-kmd -> voodoo-cleanroom -> repo
PIN = ROOT / "tests/native/h5fifostat_pin.h"
TEST = ROOT / "tests/native/test_h5_fifostat.c"
TMP = Path(tempfile.mkdtemp(prefix="h5fs_mut_"))
W = TMP / "w"

MUTS = [
    ("NOEND gets a duration", "  dur = noend ? 0 : ((t1 > s->s_t0) ? h5fs_sat32(t1 - s->s_t0) : 0);",
     "  dur = ((t1 > s->s_t0) ? h5fs_sat32(t1 - s->s_t0) : 0);"),
    ("record time absolute", "  r->t = (t0 > s->frame_t0) ? h5fs_sat32(t0 - s->frame_t0) : 0;",
     "  r->t = h5fs_sat32(t0);"),
    ("nested events recorded", "  if (s->depth)\n    return;\n  type &= H5FS_NTYPES - 1;",
     "  type &= H5FS_NTYPES - 1;"),
    ("window end off by one", "(s->frame - s->first == s->count - 1)", "(s->frame - s->first == s->count)"),
    ("wrap forgets the lap", "  s->lap += off;\n  s->cur.wraps++;", "  s->lap = off;\n  s->cur.wraps++;"),
    ("partial row not counted", "  h5fs_put_u32(h + 52, s->frm_n + (partial ? 1u : 0u));", "  h5fs_put_u32(h + 52, s->frm_n);"),
    ("frames-seen and lost swapped", "  h5fs_put_u32(h + 60, s->frames_lost);", "  h5fs_put_u32(h + 60, s->frm_n);"),
    ("third window field accepted", "      if (second)\n        return -1;\n", ""),
    ("quotes kept", "  if (e - b >= 2 && *b == '\"' && e[-1] == '\"') {", "  if (0) {"),
    ("event cap off by one", "  if (s->ev_seen[type]++ >= s->ev_cap) {", "  if (s->ev_seen[type]++ > s->ev_cap) {"),
    ("full record buffer overwritten", "  if (s->rec_n >= s->rec_cap) {\n    s->rec_dropped++;\n    s->cur.rec_dropped++;\n    return;\n  }",
     "  if (s->rec_n >= s->rec_cap)\n    s->rec_n = 0;"),
    ("fences not counted", "  if (flags & H5FS_F_FENCE)\n    s->cur.fences++;\n", ""),
    ("rebase adds", "  s->lap = pos - off;", "  s->lap = pos + off;"),
    ("empty session recorded", "  if (bytes == 0) {\n    s->cur.empty++;\n    return;\n  }", "  if (bytes == 0)\n    s->cur.empty++;"),
    ("idle end not counted", "  if (!s->open) {\n    s->cur.idle_ends++;\n    return;\n  }", "  if (!s->open)\n    return;"),
    ("frame row lost overwrites", "  if (s->frm_n < s->frm_cap)\n    s->frm[s->frm_n++] = s->cur;\n  else\n    s->frames_lost++;",
     "  s->frm[s->frm_n % s->frm_cap] = s->cur;\n  s->frm_n += (s->frm_n < s->frm_cap);"),
    ("file table full reuses an index", "  if (s->nfiles >= H5FS_MAXFILES)\n    return 0;", "  if (s->nfiles >= H5FS_MAXFILES)\n    return 1;"),
    ("site line not masked", "  s->s_site = ((file_idx & 0xFFu) << 16) | (line & 0xFFFFu);", "  s->s_site = (file_idx << 16) | line;"),
    ("window has one frame too many", "  return (frame >= s->first) && (frame - s->first < s->count);",
     "  return (frame >= s->first) && (frame - s->first <= s->count);"),
    ("file entry keeps the directory", "      if (*p == '/' || *p == '\\\\')", "      if (0)"),
    ("tsc high word dropped", "  h5fs_put_u32(h + 76, (h5fs_u32) (m->tsc_hz >> 32));", ""),
    ("put_str no NUL room", "  for (; str[i] && i + 1 < n; i++)", "  for (; str[i] && i < n; i++)"),
    ("clamp ignores hi", "  if (x > hi)\n    return hi;", ""),
    ("serialize ignores put failure", "  if (!put(ctx, h, H5FS_HEADER_BYTES))\n    return 0;", "  put(ctx, h, H5FS_HEADER_BYTES);"),
    ("ev nest not reset", "  if (s->depth == 0)\n    s->nest = 0;\n  else {", "  if (s->depth == 0)\n    ;\n  else {"),
    ("makeroom not nested", "s->depth ? H5FS_F_NESTED : 0", "0"),
]

src = PIN.read_text(encoding="latin-1")
ok = True
for name, old, new in MUTS:
    if src.count(old) != 1:
        print(f"SETUP {name}: pattern found {src.count(old)} times"); ok = False; continue
    if W.exists():
        shutil.rmtree(W)
    W.mkdir(parents=True)
    (W / "h5fifostat_pin.h").write_text(src.replace(old, new), encoding="latin-1")
    shutil.copy(TEST, W / "test_h5_fifostat.c")
    exe = W / "t"
    b = subprocess.run(["gcc", "-std=c11", "-O0", "-w", "-I", str(ROOT / "tests/native"), "-I",
                        str(ROOT / "tests/native/stubs"), str(W / "test_h5_fifostat.c"), "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    if b.returncode != 0:
        print(f"KILLED (build) {name}"); continue
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    failed = [l.split()[-1] for l in r.stdout.splitlines() if "[FAIL]" in l]
    if r.returncode != 0 and failed:
        print(f"KILLED {name}: {', '.join(failed)}")
    else:
        print(f"SURVIVED {name}"); ok = False
shutil.rmtree(TMP, ignore_errors=True)
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED")
