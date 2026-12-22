"""vcrsamp (voodoo-cleanroom/tools/vcrsamp/, clean-room lane, 2026-12-21) writes files that
scripts/benchmarks/icdprof.py reads UNCHANGED.

vcrsamp.exe samples another process's thread from outside - the titles our ICD's in-process
sampler (fxprof.c) cannot see: UT99 / Unreal Gold / Deus Ex on Glide, System Shock 2 through
ddglide, the D3D titles on the vcr-kmd HAL. Its value is entirely that icdprof, the reader every
earlier profile went through, reads its output as it is. So this test builds the writers the exe
runs (vcrsamp.h, compiled here into a tiny host harness - not a port) and reads what they write
with icdprof's own functions, imported from the script:

* the header line is found and NOT shadowed: icdprof takes the LAST comment line that holds
  samples=N idle=N dropped=N, so vcrsamp's info block may never contain "samples=" - the writer
  refuses such a block rather than writing a second header;
* every row comes back as written - an address in no module (between two modules, or above them
  all) with base 0 and module "?", the EIP-0 row, a path with spaces, a full histogram's drops;
* every module comes back from the `# mod` lines, lower-cased basenames, and mod_of() places an
  address inside, at, and just past a module's end correctly;
* the .stk round trip: frames, EIP/ESP/EBP, the EBP chain the walk found over a synthetic stack
  and the raw words at ESP; a sample whose ESP is off its stack keeps its EIP and no words;
* frames are wall-clock slices: durations are bucket_ms each and the last one is the remainder,
  every --frames selector parses them, and the last partial slice is INCLUDED in 'all' (unlike
  fxprof's frame in progress, which never ended) - a record past the end is folded into it;
* zero samples still make a whole, readable profile and .stk;
* a .stk cut short, or with a bad magic, is refused by parse_stk - the reader's own guard;
* the built exe (rebuilt here into a temp dir when mingw is present) imports only KERNEL32, PSAPI
  and WINMM, no K32* entry points, no SSE2 - check_exe.sh; and the vcrsamp.exe kept beside the
  source is the one its README names by md5.
"""
import hashlib
import importlib.util
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "voodoo-cleanroom" / "tools" / "vcrsamp"
HDR = TOOL / "vcrsamp.h"
ICDPROF = ROOT / "scripts" / "benchmarks" / "icdprof.py"

_spec = importlib.util.spec_from_file_location("icdprof_for_vcrsamp", ICDPROF)
icdprof = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(icdprof)

HARNESS_C = r'''
/* host harness: run vcrsamp.h's writers over a scenario file */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vcrsamp.h"

static uint32_t eipm[1u << 16], cntm[1u << 16];
static vs_mod modm[64];
static vs_row rows[1u << 16];
static uint32_t recs[4096 * (4 + 32 + 64)];
static char text[1 << 20];
static uint8_t snapbuf[65536];
static char info[16384];

int main(int argc, char **argv)
{
   FILE *f;
   char line[16384], stkpath[512] = "C:\\vcr\\prof.txt.stk", endw[64] = "secs";
   unsigned bucket_ms = 1000, chain = 8, raw = 16, stack = 1, log2 = 16, idle = 0;
   unsigned long long wall_us = 0;
   uint32_t nrec = 0, rd, nfr, clamped, nrows, *durs;
   int refused;
   vs_hist h;
   vs_modlist ml;
   vs_buf b;
   vs_prof_info in;
   vs_stk_info st;
   if (argc != 4 || !(f = fopen(argv[1], "r")))
      return 2;
   vs_hist_init(&h, eipm, cntm, log2);
   vs_mods_init(&ml, modm, 64);
   while (fgets(line, sizeof line, f)) {
      char *nl = strchr(line, '\n');
      if (nl)
         *nl = '\0';
      if (!strncmp(line, "cfg ", 4)) {
         sscanf(line + 4, "%u %u %u %u %u", &bucket_ms, &chain, &raw, &stack, &log2);
         vs_hist_init(&h, eipm, cntm, log2);
      } else if (!strncmp(line, "mod ", 4)) {
         unsigned base, size;
         int n = 0;
         sscanf(line + 4, "%x %x %n", &base, &size, &n);
         vs_mod_add(&ml, base, size, line + 4 + n);
      } else if (!strncmp(line, "eip ", 4)) {
         unsigned e, c;
         sscanf(line + 4, "%x %u", &e, &c);
         while (c--)
            vs_hist_add(&h, e);
      } else if (!strncmp(line, "smp ", 4)) {
         unsigned long long t;
         unsigned eip, esp, ebp, lim, base, nw, i;
         uint32_t ch[32], rw[64];
         char *p = line + 4;
         int n = 0;
         sscanf(p, "%llu %x %x %x %x %x %u%n", &t, &eip, &esp, &ebp, &lim, &base, &nw, &n);
         p += n;
         for (i = 0; i < nw && i < 16384; i++) {
            unsigned w;
            sscanf(p, " %x%n", &w, &n);
            p += n;
            vs_put_le32(snapbuf + 4 * i, w);
         }
         vs_hist_add(&h, eip);
         if (stack) {
            vs_walk_out w;
            vs_snap s;
            rd = vs_rec_dwords(chain, raw);
            if (vs_stack_ok(esp, lim, base)) {
               s.base = esp;
               s.len = vs_snap_len(esp, base, nw * 4u);
               s.buf = snapbuf;
               vs_walk(esp, ebp, base, &s, NULL, NULL, ch, chain, rw, raw, &w);
            } else {
               memset(ch, 0, sizeof ch);
               memset(rw, 0, sizeof rw);
            }
            vs_stk_pack(recs + (size_t) nrec * rd, vs_bucket_of(t, bucket_ms), eip, esp, ebp,
                        ch, chain, rw, raw);
            nrec++;
         }
      } else if (!strncmp(line, "end ", 4)) {
         sscanf(line + 4, "%llu %u %63s", &wall_us, &idle, endw);
      } else if (!strncmp(line, "info ", 5)) {
         strcat(info, line + 5);
         strcat(info, "\n");
      } else if (!strncmp(line, "stk ", 4)) {
         snprintf(stkpath, sizeof stkpath, "%s", line + 4);
      }
   }
   fclose(f);
   rd = vs_rec_dwords(chain, raw);
   nfr = stack ? vs_bucket_count(wall_us, bucket_ms) : 0;
   durs = calloc(nfr + 1, 4);
   vs_bucket_durs(durs, nfr, wall_us, bucket_ms);
   clamped = vs_frames_clamp(recs, nrec, rd, nfr);
   nrows = vs_hist_rows(&h, rows, 1u << 16);
   vs_buf_init(&b, text, sizeof text);
   memset(&in, 0, sizeof in);
   in.idle = idle; in.pid = 1234; in.tid = 5678; in.exe = "Unreal Tournament.exe";
   in.pick = "busiest"; in.end = endw; in.hz = 1000; in.bucket_ms = bucket_ms;
   in.ticks = h.samples + idle; in.wall_ms = (uint32_t) (wall_us / 1000u);
   memset(&st, 0, sizeof st);
   st.on = (int) stack; st.path = stkpath; st.records = nrec; st.frames = nfr;
   st.chain = chain; st.raw = raw;
   refused = vs_write_profile(&b, &in, &h, rows, nrows, &ml, info, &st);
   f = fopen(argv[2], "wb");
   fwrite(b.p, 1, b.len, f);
   fclose(f);
   if (stack) {
      uint8_t hd[40];
      vs_stk_header(hd, nrec, nfr, chain, raw, 0);
      f = fopen(argv[3], "wb");
      fwrite(hd, 1, 40, f);
      fwrite(durs, 4, nfr, f);
      fwrite(recs, 4, (size_t) nrec * rd, f);
      fclose(f);
   }
   printf("refused=%d clamped=%u nrec=%u nfr=%u overflow=%d\n", refused, clamped, nrec, nfr,
          b.overflow);
   return 0;
}
'''


def _host_cc():
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return cand
    return None


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = _host_cc()
    if not cc:
        pytest.skip("NO HOST C COMPILER (gcc/cc/clang, $CC): vcrsamp's writers were NOT tested")
    d = tmp_path_factory.mktemp("vcrsamp_harness")
    src = d / "harness.c"
    src.write_text(HARNESS_C)
    exe = d / "harness"
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-Werror", f"-I{TOOL}", str(src),
                        "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return exe


def run(harness, tmp_path, lines):
    scen = tmp_path / "scen.txt"
    scen.write_text("\n".join(lines) + "\n")
    prof, stk = tmp_path / "prof.txt", tmp_path / "prof.txt.stk"
    r = subprocess.run([str(harness), str(scen), str(prof), str(stk)], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stderr
    st = dict(kv.split("=") for kv in r.stdout.split())
    data = stk.read_bytes() if stk.exists() else None
    return prof.read_text(), data, {k: int(v) for k, v in st.items()}


MODS = [
    "mod 00400000 00010000 C:\\Games\\UnrealTournament436\\System\\UnrealTournament.exe",
    "mod 10000000 00002000 C:\\Games\\UnrealTournament436\\System\\Glide Drv.dll",
    "mod 7c900000 000af000 C:\\WINDOWS\\system32\\ntdll.dll",
    "mod 7c800000 000f6000 C:\\WINDOWS\\system32\\KERNEL32.DLL",
]


def test_rows_and_modules_round_trip(harness, tmp_path):
    text, _, st = run(harness, tmp_path, ["cfg 1000 8 16 0 16"] + MODS + [
        "eip 00401234 50",      # in the exe
        "eip 0040ffff 7",       # its last byte
        "eip 00410000 3",       # one past its end: in no module (a gap)
        "eip 10001000 20",      # in a module whose path has a space
        "eip 7c90e514 11",      # ntdll
        "eip f0000000 2",       # above every module
        "eip 00000000 4",       # EIP 0: fxprof loses it, vcrsamp writes it as a row
        "end 5000000 9 process-exit",
    ])
    assert st["refused"] == 0 and st["overflow"] == 0
    hdr, rows = icdprof.parse_profile(text)
    assert hdr == {"samples": 97, "idle": 9, "dropped": 0}
    assert sum(c for _, c, _, _ in rows) == 97
    got = {(e, c, b, m) for e, c, b, m in rows}
    assert got == {
        (0x00401234, 50, 0x00400000, "unrealtournament.exe"),
        (0x0040FFFF, 7, 0x00400000, "unrealtournament.exe"),
        (0x00410000, 3, 0, "?"),
        (0x10001000, 20, 0x10000000, "glide drv.dll"),
        (0x7C90E514, 11, 0x7C900000, "ntdll.dll"),
        (0xF0000000, 2, 0, "?"),
        (0, 4, 0, "?"),
    }
    # most samples first, as fxprof writes them (the zero row leads)
    counts = [c for _, c, _, _ in rows[1:]]
    assert counts == sorted(counts, reverse=True)
    mods = icdprof.parse_mods(text)
    assert mods == sorted([(0x00400000, 0x10000, "unrealtournament.exe"),
                           (0x10000000, 0x2000, "glide drv.dll"),
                           (0x7C900000, 0xAF000, "ntdll.dll"),
                           (0x7C800000, 0xF6000, "kernel32.dll")])
    assert icdprof.mod_of(mods, 0x00400000) == ("unrealtournament.exe", 0x00400000)
    assert icdprof.mod_of(mods, 0x0040FFFF) == ("unrealtournament.exe", 0x00400000)
    assert icdprof.mod_of(mods, 0x00410000) == (None, None)
    assert icdprof.mod_of(mods, 0x12345678) == (None, None)
    # the header is the first line, and no other line can be read as one
    lines = text.splitlines()
    assert lines[0].startswith("# retrogl fxprof v1 samples=97 idle=9 dropped=0 src=vcrsamp")
    assert sum(1 for ln in lines if "samples=" in ln) == 1
    assert "exe=Unreal_Tournament.exe" in lines[0]      # a space never splits a header word
    assert "end=process-exit" in lines[0]
    # summarize() charges an address in no module to "?" and never crashes on base 0
    total, per_mod, per_fn = icdprof.summarize(rows, {})
    assert total == 97 and per_mod["?"] == 9 and per_fn["?!?"] == 9


def test_a_full_histogram_counts_its_drops(harness, tmp_path):
    # 16 slots (log2 4), 20 distinct addresses: 4 are dropped - and counted, as fxprof counts them
    text, _, _ = run(harness, tmp_path, ["cfg 1000 8 16 0 4"] + MODS[:1]
                     + [f"eip {0x00401000 + 0x10 * i:08x} 1" for i in range(20)]
                     + ["end 1000000 0 secs"])
    hdr, rows = icdprof.parse_profile(text)
    assert hdr["samples"] == 20 and hdr["dropped"] == 4
    assert sum(c for _, c, _, _ in rows) == 16


def test_info_block_cannot_shadow_the_header(harness, tmp_path):
    good = "# vcrsamp end=secs ticks=10 taken=10 idle=0"
    text, _, st = run(harness, tmp_path, ["cfg 1000 8 16 0 16"] + MODS[:1] + [
        f"info {good}", "eip 00401000 10", "end 1000000 0 secs"])
    assert st["refused"] == 0 and good in text
    for bad in ("# vcrsamp lost samples=3 idle=0 dropped=0", "vcrsamp a line with no #"):
        text, _, st = run(harness, tmp_path, ["cfg 1000 8 16 0 16"] + MODS[:1] + [
            f"info {good}", f"info {bad}", "eip 00401000 10", "end 1000000 0 secs"])
        assert st["refused"] == 1
        assert bad not in text and good not in text     # the whole block is left out, not half
        hdr, rows = icdprof.parse_profile(text)
        assert hdr["samples"] == 10 and rows == [(0x00401000, 10, 0x00400000, "unrealtournament.exe")]


# a synthetic stack like test_vcrsamp.c's: frames at ESP+0x40, +0x80, +0xC0, outermost EBP 0
LO, ESP, HI = 0x0012E000, 0x0012F000, 0x00130000


def stack_words():
    w = [0x00402000 + 4 * i for i in range(64)]           # recognisable raw words
    for fp, nxt, ret in ((ESP + 0x40, ESP + 0x80, 0x00401111), (ESP + 0x80, ESP + 0xC0, 0x00402222),
                         (ESP + 0xC0, 0, 0x00403333)):
        i = (fp - ESP) // 4
        w[i], w[i + 1] = nxt, ret
    return w


def smp(t_us, eip, esp=ESP, ebp=ESP + 0x40, lo=LO, hi=HI, words=None):
    words = stack_words() if words is None else words
    return f"smp {t_us} {eip:08x} {esp:08x} {ebp:08x} {lo:08x} {hi:08x} {len(words)} " + \
        " ".join(f"{x:08x}" for x in words)


def test_stack_records_round_trip(harness, tmp_path):
    w = stack_words()
    text, data, st = run(harness, tmp_path, ["cfg 1000 8 16 1 16"] + MODS[:1] + [
        smp(0, 0x00401500),
        smp(999_999, 0x00401501),
        smp(1_000_000, 0x00401502),
        smp(2_500_000, 0x00401503),
        smp(2_550_000, 0x00401504, esp=LO - 4),           # ESP below StackLimit: EIP only
        smp(2_560_000, 0x00401505, ebp=ESP + 0x300),      # the chain runs past the copy: no reader
        "end 2600000 0 process-exit",
    ])
    assert st == {"refused": 0, "clamped": 0, "nrec": 6, "nfr": 3, "overflow": 0}
    stk = icdprof.parse_stk(data)
    assert stk["chain"] == 8 and stk["raw"] == 16 and stk["dropped"] == 0
    assert stk["durs"] == [1_000_000, 1_000_000, 600_000]   # the last slice is the remainder
    recs = stk["recs"]
    assert [r[0] for r in recs] == [0, 0, 1, 2, 2, 2]
    assert [r[1] for r in recs] == list(range(0x00401500, 0x00401506))
    walked = (0x00401111, 0x00402222, 0x00403333, 0, 0, 0, 0, 0)
    for r in recs[:4]:
        assert r[2] == ESP and r[3] == ESP + 0x40
        assert r[4] == walked
        assert r[5] == tuple(w[:16])
    assert recs[4][4] == (0,) * 8 and recs[4][5] == (0,) * 16 and recs[4][2] == LO - 4
    assert recs[5][4] == (0,) * 8 and recs[5][5] == tuple(w[:16])
    # the profile's # stk line agrees with the file
    m = re.search(r"^# stk (.+) records=(\d+) frames=(\d+) dropped=(\d+) chain=(\d+) raw=(\d+)$",
                  text, re.M)
    assert m and m.group(1) == "C:\\vcr\\prof.txt.stk"
    assert [int(x) for x in m.groups()[1:]] == [6, 3, 0, 8, 16]
    # icdprof's call path takes the chain entries that land in a module (no image: structural)
    mods = icdprof.parse_mods(text)
    assert icdprof.call_path(recs[0], mods, {}) == [0x00401111, 0x00402222, 0x00403333]
    rep = icdprof.stack_report(text, stk, {}, {})
    assert rep.startswith("stack records 6 (dropped 0), frames 3; chosen by 'all': 3 frames, "
                          "2.6 s, 6 samples")


def test_frames_are_wall_clock_slices_every_selector_reads(harness, tmp_path):
    lines = ["cfg 250 4 4 1 16"] + MODS[:1]
    lines += [smp(t, 0x00401000) for t in range(0, 2_000_000, 50_000)]   # 40 samples over 2 s
    text, data, st = run(harness, tmp_path, lines + ["end 2100000 0 process-exit"])
    stk = icdprof.parse_stk(data)
    durs = stk["durs"]
    assert durs == [250_000] * 8 + [100_000] and st["nfr"] == 9
    sel = icdprof.select_frames
    assert sel(durs, "all") == set(range(9))              # the partial last slice counts
    assert sel(durs, "last:2") == {7, 8}
    assert sel(durs, "from:2,to:4") == {2, 3, 4}
    assert sel(durs, "max:200") == {8}                     # equal slices: all or nothing ...
    assert sel(durs, "min:250") == set(range(8))           # ... but the partial one
    assert sel(durs, "steady:300") == set()                # 30 slices are needed for a run
    per = [sum(1 for r in stk["recs"] if r[0] == f) for f in range(9)]
    assert per == [5] * 8 + [0]                            # 50 ms apart, 250 ms slices
    assert len(stk["recs"]) == 40


def test_a_record_past_the_end_is_folded_into_the_last_slice(harness, tmp_path):
    text, data, st = run(harness, tmp_path, ["cfg 1000 8 16 1 16"] + MODS[:1] + [
        smp(500_000, 0x00401000), smp(3_500_000, 0x00401001), "end 2600000 0 secs"])
    assert st["clamped"] == 1 and st["nfr"] == 3
    stk = icdprof.parse_stk(data)
    assert [r[0] for r in stk["recs"]] == [0, 2]           # never frame 3, which does not exist
    assert all(r[0] in icdprof.select_frames(stk["durs"], "all") for r in stk["recs"])


def test_zero_samples_still_make_a_whole_profile(harness, tmp_path):
    text, data, st = run(harness, tmp_path, ["cfg 1000 8 16 1 16"] + MODS + [
        "end 1500000 1500 thread-exit"])
    hdr, rows = icdprof.parse_profile(text)
    assert hdr == {"samples": 0, "idle": 1500, "dropped": 0} and rows == []
    assert len(icdprof.parse_mods(text)) == 4
    stk = icdprof.parse_stk(data)
    assert stk["recs"] == [] and stk["durs"] == [1_000_000, 500_000]
    assert icdprof.stack_report(text, stk, {}, {}).startswith("stack records 0 (dropped 0), frames 2")
    # no time at all: no frames, still a readable file
    text, data, st = run(harness, tmp_path, ["cfg 1000 8 16 1 16", "end 0 0 error"])
    stk = icdprof.parse_stk(data)
    assert st["nfr"] == 0 and stk["durs"] == [] and stk["recs"] == []
    assert icdprof.parse_profile(text)[0] == {"samples": 0, "idle": 0, "dropped": 0}


def test_a_stk_cut_short_or_mislabelled_is_refused(harness, tmp_path):
    _, data, _ = run(harness, tmp_path, ["cfg 1000 8 16 1 16"] + MODS[:1] + [
        smp(0, 0x00401000), smp(1000, 0x00401001), "end 1000000 0 secs"])
    icdprof.parse_stk(data)                                # whole: reads
    for cut in (len(data) - 4, 40 + 4, 39, 8):
        with pytest.raises(ValueError):
            icdprof.parse_stk(data[:cut])
    with pytest.raises(ValueError):
        icdprof.parse_stk(b"RGLSTK2\0" + data[8:])
    rd, nrec, nfr, chain, raw, dropped = struct.unpack_from("<6I", data, 8)
    assert (rd, nrec, nfr, chain, raw, dropped) == (28, 2, 1, 8, 16, 0)
    assert data[32:40] == b"\0" * 8


MINGW = shutil.which("i686-w64-mingw32-gcc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")


@pytest.mark.skipif(not (MINGW and OBJDUMP and shutil.which("make")),
                    reason="NO MINGW TOOLCHAIN: vcrsamp.exe was NOT rebuilt or import-checked")
def test_the_exe_builds_and_imports_only_what_xp_has(tmp_path):
    out = tmp_path / "vcrsamp.exe"
    r = subprocess.run(["make", "-s", "-C", str(TOOL), f"OUT={out}"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "check_exe: " in r.stdout and " ok - imports KERNEL32.DLL PSAPI.DLL WINMM.DLL" in r.stdout
    # and the check itself fails a binary that imports the C runtime (a check that cannot fail
    # proves nothing)
    bad = subprocess.run(["sh", str(TOOL / "check_exe.sh"), str(_a_crt_exe(tmp_path))],
                         capture_output=True, text=True)
    assert bad.returncode == 1 and "msvcrt" in bad.stderr.lower(), bad.stdout + bad.stderr


def _a_crt_exe(tmp_path):
    src = tmp_path / "crt.c"
    src.write_text('#include <stdio.h>\nint main(void){puts("x");return 0;}\n')
    exe = tmp_path / "crt.exe"
    subprocess.run([MINGW, "-O2", str(src), "-o", str(exe)], check=True)
    return exe


def test_the_kept_exe_is_the_one_the_readme_names():
    exe = TOOL / "vcrsamp.exe"
    readme = TOOL / "README.md"
    if not exe.exists():
        pytest.skip("vcrsamp.exe is not in this tree (built files are not committed): "
                    "`make -C voodoo-cleanroom/tools/vcrsamp` builds it")
    m = re.search(r"vcrsamp\.exe md5 `([0-9a-f]{32})`", readme.read_text())
    assert m, "README.md must name the kept vcrsamp.exe's md5 as: vcrsamp.exe md5 `<md5>`"
    assert hashlib.md5(exe.read_bytes()).hexdigest() == m.group(1), \
        "vcrsamp.exe differs from the README's md5: rebuild (make) and update README.md"
