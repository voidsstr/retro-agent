# ICD 0.1.106 built with PGO + LTO, and its `.124` step: ran 2026-12-23 16:55:58-19:20:31, RESULT: VALID

Clean-room lane, 2026-12-23. Our MesaFX ICD for the Voodoo 5 6000 in `.124`. The toolchain, the builds
and the Wine runs are host work. The one `.124` step (`run_step.sh`) ran on the box from the queue. Its
result is in "Results", just below the status lines.

- **What it is:** ICD 0.1.106 built with profile-guided optimization (PGO) and link-time optimization
  (LTO). The source does not change: fork `retro3dfx-gl` `88d45a2`, plain DLL `8b5f1da7`. This folder
  holds the toolchain, proven on the host, and one `.124` queue step. The step trains a profile on the
  box, builds the candidate B from it on the host, and gates B against plain 0.1.106.
- **Why:** the 0.1.106 gate (2026-12-23 06:12-08:14) did not pass on two shifts of about a quarter of a
  percent: Quake III 16-bit -0.25 % and TSE -0.27 % (`../icd0106/README.md`). The 0.1.106-quality build
  had read the opposite way on the same two titles (+0.27 %, +0.30 %). Shifts that change sign from one
  build to the next fit code and data layout. That is inferred, not measured. PGO sets the layout from
  measured counts instead of the compiler's static guesses: the order of functions, which blocks are hot
  or cold, what is inlined. If layout is what moved those titles, a PGO build tests it directly.
- **The step ran** on `.124` on 2026-12-23, 16:55:58-19:20:31 (2 h 24 min 33 s). It ended `RESULT:
  VALID`, `PROBLEMS: none`, exit 0 (`run_step.log`). The box went back as found: `box_state_after.txt`
  is `box_state_before.txt` (ICD 0.1.100 `aa5b20e2`, h5 Glide `d2c099dc`), `local_glides_after.txt` is
  `local_glides_before.txt`, and `C:\pgo` is gone (`pgo_absent.txt`). The `READY` file read "armed
  2026-12-23 16:55:58 by the css-v5 session after the CS:S work (dry run OK 16:55)". `READY` is the
  coordinator's arming file and is not committed.
- **Wine frame rates are not a benchmark.** No speed claim rests on them. The speed answer is the `.124`
  gate's (Results), and it is in-sample.
- *History, before the run:* the step was written, reviewed twice and dry-run, and stayed unarmed until
  the coordinator added the queue line and `READY`. Every review finding that was right is applied
  ("After the review", below). The queue line (relative to `perf_1221`) is:

      ../perf_1223/icd0106pgo ../perf_1223/icd0106pgo/run_step.sh

## Results (.124, 2026-12-23)

One queue step trained, built and gated, over two clean cfg 5 boots (4 chips, no AA): one before the
training, one before the gate. Every number below is copied from `pgosum.txt`, the same text that ends
`run_step.log`, unless another file is named beside it. The ring reading under Closes says how it was
read.

- **A** = plain 0.1.106, `8b5f1da7`. **B** = `0.1.106-pgo124h`, md5 `5599d4d24d7e7fbc561f6a105bb03372`,
  3,289,708 bytes: pgo-host-hot's recipe on the box's own profile (`b_arm.txt`, `builds/pgo124h.txt`).
- **The training** (arm T, gen `fe275ffe`; its fps are not results): all seven cells COUNTED, and none
  counted a swap from a second thread. The profile came off the box whole: 146 files, 412,208 bytes (145
  `.gcda` and `pgo_status.txt`), 5,184 function records, 888 with non-zero arc counts
  (`pgo_124_stat.txt`). The `.gcda` files are kept in `pgo_124.tar.xz`. TSE and DOOM 3 were closed by
  force in the training too, so their counts are the periodic dumps' (12 and 14 dump lines, no detach
  dump).
- **The build of B:** the four profile verdicts are 0 (missing-profile, missing-function, coverage
  mismatches, corrupted). The ten checks are ALL PASS, `athlon-xp-isa` included
  (`pgo_build_b_check.txt`).
- **The data is whole:** every cell loaded its arm's ICD (section 1), and `PROBLEMS: none`.

**The answer**, as section 8 states it:

| title | verdict | B - A | multiple of A's spread | frames |
|---|---|---|---|---|
| Quake III 1024x768x16 \* | **B FASTER, confirmed** | +4.17 % | 7.22x, every B run above every A run | the same frame |
| Serious Sam TSE 1024x768x32 \* | **B FASTER, confirmed** | +4.15 % | 20.03x, every B run above every A run | not compared in this step |
| Counter-Strike 1.6 1024x768x32 \* | NO VERDICT | - | - | not compared in this step |
| Quake II 1024x768x32 \* | faster, NOT confirmed | +1.00 % | 4.31x; a confirm needs 5.47x and every B run above every A run | not compared in this step |
| RtCW 1024x768x16 \* | within A's spread | +2.24 % | under 1x (0.57x in section 2) | the same frame |
| Quake III 1024x768x32 | faster, NOT confirmed | +0.43 % | 5.25x; a confirm needs 5.47x and every B run above every A run | the same frame |
| DOOM 3 640x480x32 | **B FASTER, confirmed** | +9.28 % | 78.40x, every B run above every A run | not compared in this step (the host DOOM 3 stream proof covers the host-trained builds, not this B) |

\* = the titles the question names. The runs behind it (section 2, fps; A's runs come from the rounds
before and after B's):

| title | A runs | A mean | B runs | B mean |
|---|---|---|---|---|
| Quake III 16 | 155.9 155.9 155.2 156.1 | 155.775 | 162.3 162.2 162.4 162.2 | 162.275 |
| TSE | 49.422 49.320 | 49.371 | 51.391 51.451 | 51.421 |
| Quake II 32 | 172.6 172.4 172.8 172.8 | 172.650 | 174.3 174.1 174.7 174.4 | 174.375 |
| RtCW 16 | 98.6 102.6 102.0 102.3 | 101.375 | 106.4 100.7 102.9 104.6 | 103.650 |
| Quake III 32 | 121.8 121.7 121.8 121.7 | 121.750 | 122.3 122.2 122.2 122.4 | 122.275 |
| DOOM 3 | 12.081 12.081 | 12.081 | 13.227 13.178 | 13.202 |
| Counter-Strike | 132.0 130.2 (round `cs_a1`), 99.7 100.6 (round `cs_a2`) | - | 140.0 138.9 140.7 141.1 (round `cs_b`) | - |

**Frames** (section 4). In Quake III 32 and 16 and RtCW 16, B drew plain's frame: 0 pixels differ from
either A shot, over the rows stable in all three shots (718, 737 and 730 of 768). The `FX_LOD_BIAS=1`
control was seen (170,049 B-specific pixels), so the comparison can see a change.

**The answer note: Counter-Strike got no verdict.** The rule gives no CS verdict when a round's first
timed run is more than 3 % below the round's fastest run, warm-ups included. In round `cs_a2` the
fastest run was a warm-up: the second, `cs_warm2`, at 112.3 fps. The first timed run (cell `cs_a3`),
99.7 fps, was 11.3 % below it. The two timed runs, 99.7 and 100.6, were level with the third and fourth
warm-ups (98.5 and 99.4). Only the 112.3 put the first timed run more than 3 % below the fastest. The
0.1.106 gate's second A round was slow too (99.3 and 100.3 fps, `../icd0106/g106sum.txt`), but none of
its warm-ups ran faster than its timed runs. That round was judged warm, and its CS line read "within
A's spread". The CS rounds ran first after this gate's reboot, so no forced close came before round
`cs_a2` in that boot. Free memory as round `cs_a2`'s timed cells started was 168 MB, against 174-176 MB
in round `cs_a1`'s timed cells and in round `cs_b`. `cs_warm2`, the 112.3 fps run, also read 168 MB
(section 4b, reported only). `../cswarm` found that CS's speed follows how much it reads from the disk
(r = -0.95); its reading of the cause is marked unproven there.

**In-sample.** B was trained on the same titles, modes and demos it was timed on: Quake II `demo1.dm2`,
RtCW `wolfbench.dm_60`, Quake III `demo four` at 32 and 16 bits, TSE `auto-demo0001`, DOOM 3 `timedemo
demo1`, Counter-Strike `cs16_bench` on de_dust. A gain here shows that the profile fits these runs. It
does not show that other maps, demos or games gain.

**Closes** (section 6, reported only):

- DOOM 3 closed within the bench's close allowance in all 7 cells, and the board came back each time.
  No DOOM 3 row has a CD-key note (section 7).
- TSE was force-killed after WM_CLOSE in all 7 cells: every round, warm-ups included, A and B alike
  (the row notes). That predates this step: the 0.1.106 gate force-killed TSE in 5 of its 7 cells
  (`../icd0106/g106sum.txt`, section 6).
- For every TSE cell section 6 says "the board never came back in the window". That window ends at the
  next cell's row stamp. The rings show the board did come back for all seven TSE processes ('SLI/AA
  off': six 'Glide asked', one 'display reset'). By the box's clock it came back 1.6 to 16.4 s after the
  next cell's row stamp, which is the host's clock; the offset between the two clocks was not measured.
  Each time the next game opened Glide 23 to 38 s later. In the 0.1.106 gate the board came back inside
  each TSE cell's window. Why this run's closes came later was not looked into. To read it: `xz -dk`
  a `round_tse_*/all/ring_cfg5.txt.xz`; `python3 -B pgosum.py --ring <ring>` lists every board return,
  and the next process's 'SLI/AA on' line is its open.

**What is NOT claimed:**

- a gain on any map, demo, game or mode outside the training set;
- a gain in Counter-Strike (no verdict), Quake II or Quake III 32-bit (not confirmed), or RtCW (within
  A's spread);
- that B draws plain's frame in Quake II, TSE, Counter-Strike or DOOM 3 (not compared in this step);
- which part of the profile's work makes the gain (function order, hot and cold blocks, inlining, the
  extra SSE1 code), or that layout caused the 0.1.106 gate's quarter-percent shifts;
- that B is ready to ship. It is not deployed (Next).

## Next

What this decides: on `.124`, on the seven trained cells, B beats plain 0.1.106 by the step's confirm
rule in Quake III 16-bit, TSE and DOOM 3, and draws plain's frame in the three cells that were compared.

What it does not decide: whether a PGO build should be our shipping ICD. B is not deployed. The box runs
its ICD 0.1.100 `aa5b20e2` again, and the step writes nothing to the share.

Adopting a PGO build needs an out-of-sample check, and then the user's decision. The check would be one
`.124` step with the same A and B, the same A B A rounds and the same confirm rule, on cells the training
never saw:

- the trained titles on other demos or maps: Quake II, RtCW, Quake III, TSE and DOOM 3 each on a demo
  other than its training demo, and Counter-Strike off de_dust (some need a new demo staged first);
- titles that load our ICD and were not trained, for example Serious Sam TFE (the bench's `serioussam`
  and `serioussam_mp1`);
- other modes than the trained ones (another resolution or depth per title);
- the frames this step did not compare: Quake II, TSE, Counter-Strike and DOOM 3 (for DOOM 3, the host
  proof: `d3wine.sh` with B, then `streamcmp.py --set` against plain);
- a warm Counter-Strike: enough warm-up runs that each round's first timed run is within 3 % of its
  fastest.

A shipping PGO build must also be trained again after every source change: a changed function no longer
matches its record, and `pgo_build.sh` refuses a coverage mismatch.

## The builds

All from the clone `build/cand-pgo/build/retro3dfx-gl` on branch `retro3dfx-0106-pgo`: `88d45a2` plus one
commit, `b71c1e2`. That commit adds `fxpgo.c` (code only under `RETROGL_PGO_GEN`) and `fxaudit.c` (only
under `RETROGL_THREAD_AUDIT`). Makefile.mgw does not list them; the script compiles each into
`build/cand-pgo/obj/` and links it into its own build only. The branch was local until 2026-12-23 23:00; it is now on the fork (`voidsstr/retro3dfx-gl` `retro3dfx-0106-pgo`). The step's A and B DLLs are archived outside git, md5-checked, in `~/.retro-fleet/v5-builds/q2once-1223-full/` at their paths in this folder (the repo is public; corrected 2026-12-23 23:35 - they were not in `q2once-1223`, which an earlier line here named).

Toolchain: `i686-w64-mingw32-gcc` 13-win32, GNU ld 2.45.90.20260125. Stock flags (Makefile.mgw):
`-Wall -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse -DNDEBUG`. A mode adds flags only
through make's `CC=` and `LD=`; no Makefile is edited. Between modes the source differs only in the
GL_VERSION tag line, which the build sets with `build-mesafx-retail.sh`'s own sed.

| variant | flags beyond stock | md5 | bytes | checks |
|---|---|---|---|---|
| plain (the step's A) | none: `build-mesafx-retail.sh`'s make line | `8b5f1da7c7a72098219d5c37441ffd48` | 2,941,498 | 11 PASS, byte-identical to the reference |
| lto | `-flto`; link `-flto=auto -flto-partition=one` | `4c96ce0c201a63cbdf3af20b466d12e6` | 2,978,299 | 10 PASS |
| gen (the step's T) | `-fprofile-generate=C:/pgo -fprofile-prefix-path=<clone>/src/mesa -fprofile-update=single -frandom-seed=retrogl-0106-pgo-gen`; link `-Wl,--wrap=grBufferSwap@4 fxpgo.o` | `fe275ffec899acf94ba2d3cea9b49e75` | 6,139,899 | 10 PASS |
| gen, unseeded (made the host profile) | gen without `-frandom-seed` | `136444e953d30f40026e925548a178de` | 6,139,899 | 10 PASS |
| audit (host only) | `-finstrument-functions`; link `fxaudit.o` | `58f37749295cc70b98fa5f8e4ec5d4f4` | 3,604,784 | 10 PASS |
| pgo-host | lto's flags plus `P` on compile and link: `-fprofile-use=<copy> -fprofile-prefix-path=<clone>/src/mesa -fprofile-partial-training -fprofile-correction` | `56551f390f6451d1de0c4cb7c4e0ad39` | 3,189,135 | 10 PASS |
| pgo-host-tg | pgo-host with `PGO_NOPROF=tnl/t_vb_texgen.c` (that one file without `P`) | `8b3621c32cfbe60301f121fc3cb2235d` | 3,187,087 | 10 PASS |
| pgo-host-hot | pgo-host plus `--param=hot-bb-count-ws-permille=1000` (`PGO_HOTALL=1`) | `1ca764db93e9fb27b4b00c49f5bad2dc` | 3,287,176 | 10 PASS |
| B of the dry run | pgo-host-hot's recipe on `fixture_profile/`, tag `0.1.106-pgo124h` | `75ff06fb` (the dry run prints 8 digits) | not kept | 10 PASS |
| B of the step (built 2026-12-23 17:16) | pgo-host-hot's recipe on `pgo_124/`, the box's profile, tag `0.1.106-pgo124h` | `5599d4d24d7e7fbc561f6a105bb03372` | 3,289,708 | 10 PASS |

The step's B uses pgo-host-hot's recipe on the box's own profile. Before the run its md5 could not be
known; the step built it as `5599d4d2` (`builds/pgo124h.txt`, `pgo_build_b_check.txt`).

**The checks** (`pgo_build.sh --check`, `pgocheck.py`), each against `8b5f1da7`:

- the reference's md5; for plain, byte-identical;
- the GL_VERSION tag exactly once;
- 966 exports, names and ordinals equal (games import 352 gl*/wgl* names);
- the imports equal, except dead drops (LTO drops `msvcrt!exp`, which is never called) and, for gen and
  audit only, additions that are in XP SP3's own kernel32/msvcrt export tables;
- no SSE2 instruction (the classifier of `tests/python/test_icd0106_gate.py`, imported);
- **`athlon-xp-isa`, new with the review:** no instruction of an extension past SSE2 that the Athlon XP
  lacks (SSE3 and later, POPCNT/LZCNT, BMI, AVX, MOVBE, RDRAND and the like). `tzcnt` passes: its
  encoding is `rep bsf`, which the K7 runs as `bsf` with the same result for the input gcc gives it, and
  the reference holds eight of them (mingw's gdtoa). `lzcnt` fails: run as `bsr` it gives 31 minus the
  answer;
- no `crtfastmath`;
- instrumentation only in its own build;
- no `.gnu.lto_*` section left;
- the PE loader fields and the TLS directory equal to the reference's.

`checks/pgocheck_all.txt` is the check run on all eight DLLs after the review: every one exit 0, ALL
PASS. `md5sum -c MD5SUMS`: 8 OK then, 9 OK after the step (`pgo_build.sh` rewrites `MD5SUMS` after each
build, so B's line was added). The DLLs are never committed (`.gitignore` here: `*.dll *.exe *.gcda`,
and the raw rings `ring_cfg5.txt`, which are committed xz-compressed).
The checks caught two bad builds early in development, both kept in `build/cand-pgo/failed/`: the first
`lto` (the dropped `exp`, before the dead-import rule existed) and the first `gen` (`c018981a`, the tag
string twice).

More about each build:

| variant | make wall (-j24) | functions / instructions | imports |
|---|---|---|---|
| plain | 3.4 s | 5,975 / 395,915 | 195 (= the reference) |
| lto | 18.7 s (the link ~17 s) | 6,096 / 412,318 | 194 (`exp` dropped, dead) |
| gen | 5.0 s | 6,077 / 667,370 | 209 (+14 from libgcov) |
| audit | 3.9 s | 6,760 / 506,601 | 196 (+`CreateDirectoryA`) |
| pgo-host | 20.8-22.5 s | 6,178 / 456,484 | 194 |
| pgo-host-tg | 21.3 s | 6,178 / 455,987 | 194 |
| pgo-host-hot | 22.0 s | 6,211 / 475,750 | 194 |

**Profile-use packs more SSE1.** Packed single-precision ops: plain 1,717, lto 1,983, pgo-host 3,958.
Under the profile, gcc 13 uses its dynamic-cost vectorizer, unrolls and peels loops, and promotes
indirect calls. All of it is SSE1; no build has an SSE2 instruction.

**Warnings.** The plain, gen and audit builds print 543-545 warnings. The LTO and use builds print
59-61. The missing ones are exactly the optimizer-pass warnings (`-Wmaybe-uninitialized` 474,
`-Warray-bounds` 6, `-Wuninitialized` 4). Under LTO those passes run at link time, and the link line
carries no `-Wall` (the likely cause; not checked further). Nothing is fixed; the warnings are only not
printed. There are no `lto-type-mismatch` or ODR warnings.

## Reproducibility

`pgo_build.sh plain` gives `8b5f1da7` byte for byte, with make `-j24`, all three times the script ran it.
Every repeat gave the same md5: lto (three builds), audit (two), pgo-host (two, plus a third without
`-fprofile-correction`) and seeded gen (two). After the review the three host use builds were built
again (2026-12-23, with the new verdict line and the new check): `56551f39`, `8b3621c3` and `1ca764db`
came back, so `MD5SUMS` did not change. Every recorded dry run (12:17, 12:30, 15:11) built B from the
fixture as `75ff06fb`. Three facts make this work:

- **The PE timestamp.** ld stamps the COFF header and the export directory from `SOURCE_DATE_EPOCH`.
  `pgo_build.sh` sets it to 1798009680, `8b5f1da7`'s link time. Without it, every link differs.
- **The image base.** `--enable-auto-image-base` hashes the literal `-o` string into the ImageBase
  (`0x63380000` for `../../lib/opengl32.dll`). The same link to another output name moves every absolute
  address (about 84 KB of different bytes, measured). The script always links through the Makefile's own
  `-o`.
- **gen needs a fixed seed.** Without `-frandom-seed`, gcc stamps every instrumented object with the time
  of day: two gen builds differed in 146 four-byte words, one per instrumented object. With the seed the
  stamps are 0xffffffff and gen is reproducible (`fe275ffe`, twice). The DLL the host profile came from,
  `136444e9`, was built before the seed was added. It differs from `fe275ffe` only in those 146 stamps
  and the PE checksum. The function checksums the profile depends on are the same, and its profile
  merges with the seeded build's (below).

## On the host, under Wine: what is proven

| what | result |
|---|---|
| LTO | one partition gives `4c96ce0c`, reproducible, every check passed. The default partition exports a duplicate symbol and is refused |
| the instrumented build | `fe275ffe` dumps `C:\pgo\*.gcda` every N swaps and once at detach. Its 14 added imports are all in XP SP3 |
| libgcov under Wine | each dump adds to the file, a reset re-arms the dump, `runs` counts processes, builds with different stamps merge, and `TerminateProcess` loses the counts since the last dump |
| threads | DOOM 3 and TSE each run ICD code on one thread. The others only enter `DllMain`. `-fprofile-update=single` is safe there |
| host training | DOOM 3 demo1 twice: 145 `.gcda`, runs = 2, 5,184 function records, 769 of them executed |
| profile use | `pgo-host` found its profile in 145 of 145 files: 0 missing units, 0 missing functions, 0 coverage mismatches, 0 corrupted |
| the call stream | **no build's stream is identical to another run's after frame 2154, not even plain's to plain's.** Judged against plain's own variance at frame 2155: lto, pgo-host-tg and pgo-host-hot show no difference of their own; **pgo-host differs** in 980 words in 41 draw calls, at most 13 ulp, at most 0.000275 px |

### LTO

**Partition: one.** The measurement is in `lto_partition.txt`. The default balanced partition (1.6 s
link) gives a wrong export table: it promotes a partial-inlining clone,
`_fxMesaDestroyContext@4.part.0`, to a global, and `--kill-at` then exports it as a second
`fxMesaDestroyContext` (967 exports). `pgocheck` refuses that DLL. One partition keeps every clone local
(966 exports, names and ordinals equal to `8b5f1da7`'s) and lets the late IPA passes see the whole ICD.
The price is a 17 s serial link. `-flto=auto` stays on the link; with one partition the job count never
changed the output.

**The `msvcrt!exp` import.** LTO drops it. `8b5f1da7` imports `exp` and never calls it: no byte of the
file holds its IAT slot's address. The import check therefore allows only dead drops. A dropped import
whose slot is referenced fails (pinned by a test).

### The instrumented build (gen)

**Why `-fprofile-update=single`.**

- Mesa here is built without `THREADS`: one global current context, so the ICD serves one rendering
  thread by design.
- Measured with the audit build (`-finstrument-functions` on every ICD file; a per-thread table of every
  function entry, written every 300 swaps and at detach):
  - **DOOM 3** (demo1): 4 threads. Thread 308 runs all the ICD code: 1,583,258,916 function entries,
    64,935,881 of them calls into the ICD from outside. Threads 328, 428 and 432 each entered
    `_DllMain@12` exactly once.
  - **TSE** (v1.05 attract demo, 200 s, 32,700 swaps): 3 threads. Thread 36 runs all the ICD code
    (2,044,454,699 entries, 125,797,346 from outside). Threads 260 and 264 each entered `_DllMain@12`
    once.
  - Both runs: lost threads 0, overlapping entries 0. `DllMain` thread attach runs under the loader lock.
- So in these two games no counter is updated from two threads at once. `atomic` would make every
  counter update a `lock cmpxchg8b` loop on i686 and slow the instrumented game. In a time-based demo that
  can change which frames it renders (reasoning, not measured).
- The status file records `other_thread_swaps` on the box too (0 in both host runs).

TSE under Wine needed three things beyond the staged tree (`tsewine.sh` documents each): the disc's whole
`Install\Bin` folder on a CD-ROM-type drive (the engine walks the CD a second time and opens
`D:\Install\Bin\EntitiesMP.dll`); that drive registered with Wine's mount manager restarted
(`wineserver -k`); and a `PersistentSymbols.ini` with `sam_bFirstStarted=0`, or a first-start MessageBox
waits for OK forever.

**Where the profile goes: `-fprofile-generate=C:/pgo` + `-fprofile-prefix-path=<clone>/src/mesa`.**
`-fprofile-generate=C:/pgo` sets the profile directory. `-fprofile-prefix-path` strips the clone's
`src/mesa` prefix, so `main/context.o` writes `C:\pgo\main#context.gcda` wherever the clone sits. The
directory is compiled into the DLL, so the box needs no environment variable, and libgcov creates
`C:\pgo` itself. The use build reads the same names through the same `-fprofile-prefix-path`.
`GCOV_PREFIX`/`GCOV_PREFIX_STRIP` were rejected: they need a variable in the game's process on the box,
and they depend on where the clone sits. Under Wine, 145 files with these names appeared in the mapped
`C:\pgo`, and the use build found all 145.

**The dump hook (`fxpgo.c`, gen only).**

- The gen link wraps `grBufferSwap@4`. The ICD makes exactly one `grBufferSwap` per frame
  (`fxMesaSwapBuffers`). The wrapper calls Glide, then every `RETROGL_PGO_EVERY` swaps it calls
  `__gcov_dump()` and `__gcov_reset()`. N is read once from the process environment; the default is 600,
  and a value <= 0 or unparsable means 600.
- A destructor dumps once more at `DLL_PROCESS_DETACH`.
- No ICD function is edited, so the profile's CFG checksums match the use build's exactly.
- `C:\pgo\pgo_status.txt` gets one line at the first swap, one per dump and one at detach (pid, exe,
  swaps, dumps, first-swap thread, `other_thread_swaps`, ms). A box run can be checked without reading
  the `.gcda` files; the step does exactly that after each training cell.

**libgcov's behaviour under Wine** (gcc 13 mingw, Wine 8). Each stage's record is in
`libgcov_semantics/stage_<X>.txt`; the sources and container scripts are in `src/`.

| stage | what ran | the `.gcda` after |
|---|---|---|
| A | 5 work, 10 swaps (one dump+reset), 3 work, `TerminateProcess` | runs=1, only the counts up to the dump: **a kill loses the counts since the last dump** |
| B | 2 work, 10 swaps, 4 work, `ExitProcess` | runs=2, counts ADDED to A's: the periodic dump and the detach dump (DllMain `PROCESS_DETACH` first, then the gcov destructor) |
| C | 1 work, `FreeLibrary` | runs=3: the destructor dumps at FreeLibrary as well |
| D | 3 work, 25 swaps (dumps at 10 and 20), kill | runs=4: **a reset re-arms the dump** (two dumps in one process, each writing only what came after the last reset); `runs` counts processes, not dumps |
| E | build A, then a rebuild B (different stamps), then A again | runs 1 -> 2 -> 3: **libgcov 13 merges across builds of the same source** (the file takes the last writer's stamp); with `-frandom-seed` both builds are byte-identical (stamp 0xffffffff) and merge as well |

On the real ICD, the seeded gen build (`fe275ffe`) ran DOOM 3 into a copy of the host profile made by
`136444e9`: runs went 2 -> 3 in all 145 files, the arc sum went 14,091,625,529 -> 21,138,002,894, and
no counter shrank (`profile_merge_seeded.json`).

**Imports libgcov adds, all present in XP SP3:** `kernel32!CreateDirectoryA`; msvcrt `_access`,
`_close`, `_fdopen`, `_getpid`, `_locking`, `_mkdir`, `_open`, `atol`, `feof`, `fread`, `fseek`,
`strcat`, `strrchr`. `pgocheck.py` looks every import beyond `8b5f1da7`'s up in
`scripts/3dfx/3dfxctl/xp_exports/{kernel32,msvcrt}.dll.txt`, the export tables of XP SP3's own
`kernel32.dll` and `msvcrt.dll` (5.1.2600.5512 and 7.0.2600.5512, from the I386 CAB). All 14 are there.
The gen DLL imports no DLL the reference does not (libgcc is static).

### Training on the host

The workload is DOOM 3 1.3 `+timedemo demo1 usecache`, about 2 minutes a run.

- Settings: the `.124` bench's `r_mode -1` 640x480, `r_swapInterval 0`, `com_machineSpec 0`, windowed
  (Xvfb). The game picks the ARB renderer on 0.1.106, as on `.124`.
- Wine 8 in the Docker image `retro-wine-gl:bookworm`, `--network none`. The ICD sits over a recording
  glide3x that answers every Glide call (no hardware).
- `d3wine.sh` uses `tools/nv10s0e_d3wine.sh`'s tree copy and check unchanged. The CD key is copied by the
  container into its own prefix and is never printed or kept. A search of this folder, the fork tree and
  the scratch folder found no file holding it (2026-12-23).

Each run: 4,573 swaps. Frames 1-2154 are start-up and level load; the demo starts at frame 2155 and runs
2,148 frames in about 88-90 s. With `RETROGL_PGO_EVERY=500` there were 9 periodic dumps and 1 detach dump
a run. The first-swap thread was 308 and `other_thread_swaps` was 0. The instrumented build ran the demo
as fast as plain (23.8-24.4 fps), so these Wine runs are probably not bound by the ICD at all.

Result (`profiles/host-train` in build/cand-pgo; `profile_merge.json`; `fixture_profile/` keeps it as a
74,132-byte tarball):

- 145 `.gcda` files, runs = 2;
- 5,184 function records, 769 of them executed;
- arc sum 7,047,291,889 after run 1 and 14,091,625,529 after run 2; runs grew in all 145 files and no
  counter shrank;
- the 6 other compiled C files (151 in all) define no function, so they write no `.gcda`.

### The profile-use build

`pgo_build.sh use <dir> [name]` copies the profile into `build/cand-pgo/profiles/<name>-<stamp>/`
(md5-checked), builds from the copy, and fails unless all four profile verdicts are 0:

- **missing-profile:** a unit found no `.gcda` ("profile count data file not found");
- **missing-function** (new with the review): a function has no record in its unit's `.gcda` ("profile
  for function ... not found in profile data"). A `.gcda` cut short at a record boundary gives exactly
  this, and gcc only warns;
- **coverage mismatches:** a function's record does not fit its code (a changed source, a stale profile);
- **corrupted:** gcc could not read a file.

`pgo-host` from `host-train`: verdicts 0, 0, 0, 0. 769 of 5,184 functions executed. The build is the same
with and without `-fprofile-correction` (`56551f39` both ways), so no count needed correcting.

**The functions the training never ran are NOT compiled as in lto.** This README said they were. Review
2 found that wrong; `experiments/untrained_code.txt` holds the evidence.

- `-fprofile-use` turns on a set of optimizations for every function, trained or not:
  `-fbranch-probabilities -fgcse-after-reload -fipa-cp-clone -floop-interchange -floop-unroll-and-jam
  -fpeel-loops -fpredictive-commoning -fprofile-reorder-functions -fsplit-loops -ftracer
  -ftree-loop-distribution -funroll-completely-grow-size -funswitch-loops -fversion-loops-for-strides
  -fvpt`, and the vectorizer's cost model goes from very-cheap to dynamic. It turns
  `-fdevirtualize-speculatively` off.
- `-fprofile-partial-training` makes gcc ignore the profile for a function the training never ran. gcc's
  manual says such functions are "optimized as if they were compiled without profile feedback": from
  static guesses, instead of for size. That is about the counts. The flags above still apply.
- Measured between lto and pgo-host-hot: none of the 20 `light_*` functions (fixed-function lighting,
  `tnl/t_vb_light.c`) and none of the 3 `_mesa_convolve_*` functions is instruction-identical. The
  training ran none of them. In `t_vb_light.c` only `check_lighting` and `dtr` ran, and
  `_mesa_convolve_2d_image`'s record holds 0 in every count.
- The numbers: each DLL's own `_mesa_convolve_2d_image`, called on a seeded 64x64 image (the reviewer's
  harness, kept in `experiments/untrained_convolve/`). With `GL_REDUCE` every build gives the same 13,456
  words. With `GL_CONSTANT_BORDER` lto gives plain's 16,384 words exactly; pgo-host-hot differs in 297 of
  them, by at most 8.5e-5 relative.

So a PGO build can change results by rounding in code the training never reached, not only in code it
made cold. The recipe does not change. The risk list below and "Unproven" now name untrained
fixed-function lighting, texgen and imaging.

### The call stream compared: not identical, and by how much

**Method.** The recording glide3x writes a hash line per frame: the vertex stream, the Glide state at each
draw, and the texture downloads. It also dumps every vertex word of frames 2155-2156 (`D3W_VDUMP`).

- Frames 1-2154 hash the same in every run of every build. They are start-up and level-load screens, so
  they exercise little of the 3D path.
- From frame 2155 DOOM 3 is not deterministic under Wine, even on one DLL: plain runs differ from plain-1
  in 2,113-2,129 of the 2,419 later frames. So no two runs have identical streams there, plain against
  plain included, and the frames after 2155 are not compared at all. `+set s_noSound 1` and `+aviDemo`
  both crash DOOM3.exe here, so neither can make it deterministic.
- At frame 2155 (20,526 draw calls, 1,795,664 vertex words) plain-1/2/3 disagree on 11,753 packed-colour
  words in 1,245 calls, each by exactly 4 per channel, and on nothing else. `streamcmp.py --set`
  compares each candidate with plain-1. A difference at a position where plain's own runs also disagree
  counts as EXPLAINED; anything else is UNEXPLAINED, split into colour and geometry/other state.
- Four more plain runs (plain-4, plain-5, and two with the container held to 2 and 4 CPUs) show no
  unexplained difference. That checks that three base runs cover plain's variance at this frame.

| build | runs | at frame 2155, beyond plain's own variance |
|---|---|---|
| plain (4 more runs) | 4 | nothing, in all 4 |
| **lto** `4c96ce0c` | 3 | lto-3: nothing. lto-1, lto-2: colour only (see below) |
| **pgo-host** `56551f39` | 2 | **980 geometry words in 41 draw calls**, the same 980 in both; pgo-2 also has the colour-only words |
| **pgo-host-tg** `8b3621c3` | 2 | tg-2: nothing. tg-1: colour only (the same words as lto-1) |
| **pgo-host-hot** `1ca764db` (and its code twin, the permille1000 experiment) | 2 + 1 | nothing, in all three |

So "equal to plain" here means: no difference at frame 2155 that plain's own runs do not also show. It is
one frame of one game, and only for builds trained on the host.

**The colour-only words are the game's variance, not the build's.** The same 6 packed-colour words (call
24562, `ff83969f` -> `ff879aa4`) and 6 `grConstantColorValueExt` TMU0 entries (calls 20329-20334) appear
in 5 of the 20 candidate runs, across four builds. They are absent in lto-3 and tg-2, which are the same
DLLs as lto-1/2 and tg-1, and in the noprof-texgenonly hybrid, whose code is instruction-identical to
pgo-host-tg. They move a channel by 4-5, which the ICD's float-to-ubyte conversion cannot do (±1 at most).
And the constant colour varies between runs of the same DLL: lto-1 `ffa39a82`, lto-2 `ffa39a86`.

**pgo-host's 980 words.**

- By parameter: st0 310, st1 310, q0 175, q1 175 (texture coordinates and per-TMU w), xy 5, q 5.
- At most 13 ulp; relative <= 1.1e-6. The largest texture-coordinate difference is 1.55e-6 (st0
  1.6939666 vs 1.6939682).
- The 5 xy/q words are one vertex the clipper made at the screen edge (x = 640), used 5 times (calls
  24717 x2, 24718, 24780, 24781): y = 256.063293 vs 256.063019, 9 ulp = 0.000275 px.

**The inputs behind this comparison are gone.** `equivalence/doom3_demo1_f2155.json` names its inputs,
the recordings under `build/cand-pgo/d3work/vd-*`. They sat beside the work copies of the DOOM 3 tree,
which hold the CD key, and were deleted with them (the key rule and the space rule). What remains are the
summaries: the JSON and every run's record in `equivalence/runs/doom3-*.txt` (DLL md5, recorder md5,
exit, frame rate). To check a number again, run `d3wine.sh` again.

**Bisection.** Each hybrid is pgo-host's exact make line with one change (`experiments/hybrid.sh`,
`flagx.sh`), compared with the same `--set` run. The DLLs are listed in `experiments/DLLS.txt`.

| hybrid | change | frame 2155 |
|---|---|---|
| null-wrapper | the compiler wrapper only | DLL byte-identical to pgo-host (the wrapper is neutral) |
| noprof-tnl | 24 `tnl/` files without the profile | nothing unexplained |
| noprof-texgen | `t_vb_texgen.c` + `t_vb_texmat.c` without the profile | nothing |
| noprof-texmat | `t_vb_texmat.c` only | the 980 |
| **noprof-texgenonly** | **`t_vb_texgen.c` only** | **nothing** |
| texgen-novec | `t_vb_texgen.c` with the profile + `-fno-tree-vectorize` | the 980: vectorization is not the cause |
| pgo-host-fxvbnovec | `fxvb.c` `-fno-tree-vectorize` | the 980 |
| fpcontract-off | `-ffp-contract=off` on all 151 compiles | byte-identical DLL (pentium3 has no FMA) |
| buildf3-hot | `__attribute__((hot))` on `build_f3` (temporary source edit, reverted) | byte-identical DLL: the profile overrides the attribute |
| permille1000 | `--param=hot-bb-count-ws-permille=1000` on compile and link | nothing: `build_f3` back to `rsqrtss` (code identical to pgo-host-hot) |

**Mechanism.** `build_f3` makes the reflection vector for `GL_REFLECTION_MAP`/`GL_SPHERE_MAP`. It
normalizes with `INV_SQRTF(x) = 1.0F / SQRTF(x)` (`main/imports.h:265`). Under `-ffast-math` gcc expands
`1/sqrtf` to `rsqrtss` plus one Newton-Raphson step, but only where it optimizes for speed. Plain, lto
and pgo-host-tg have that sequence. In pgo-host, `build_f3` holds an exact `sqrtss` + `divss`, a few ulp
away: the profile calls its loop cold (9,020 calls and 484,784 iterations in two runs, against a hottest
count of 49,349,178), so gcc optimizes it for size and skips the expansion. That explains the
texture-coordinate words. **It does not explain the one clip vertex whose position moved**: Mesa's
clipper interpolates position from clip coordinates, which texgen does not write. It was not traced
further. The bisection shows `t_vb_texgen.c`'s profile is needed for both.

**The two remedies.**

| | `PGO_NOPROF=tnl/t_vb_texgen.c` (pgo-host-tg) | `PGO_HOTALL=1` (pgo-host-hot) |
|---|---|---|
| what changes | that one file compiles without the profile; the rest keep it | every file keeps the profile; every block the training ran more than `runs` times counts as hot |
| DOOM 3 frame 2155 | equal to plain (as defined above) | equal to plain (as defined above) |
| other `INV_SQRTF` sites | not covered: a cold one elsewhere can differ the same way | covered where the training ran them more than `runs` times |
| not covered | the code the training made cold outside `t_vb_texgen.c`, and all untrained code | blocks run at most `runs` times, and all untrained code (the `-fprofile-use` flags above) |
| code size | 3,187,087 B, 455,987 instructions | 3,287,176 B (+3 %), 475,750 instructions |

The step's B uses `PGO_HOTALL=1`. Neither remedy is proven faster or slower; that is the gate's question.

**Where the same thing can happen.** Any function that uses `INV_SQRTF` and is executed but cold in the
profile: `main/light.c`, `main/rastpos.c`, `math/m_norm.c` (`m_norm_tmp.h`), `tnl/t_vb_light.c`
(`t_vb_lighttmp.h`), `tnl/t_vb_texgen.c`, `tnl/t_vtx_eval.c`, `shader/nvvertexec.c`, `shader/program.c`,
`swrast/s_nvfragprog.c`. And any code the training never ran: fixed-function lighting, the texgen modes
it did not use, the imaging paths. A title that leans on these in a part the training did not cover can
differ by rounding there. The training should cover each title the gate tests, and the box's frame
checks stay the judge where they exist.

### `pgo_build.sh`

```
pgo_build.sh plain                     # must give 8b5f1da7, or it fails
pgo_build.sh lto
pgo_build.sh gen                       # the training DLL
pgo_build.sh use <profile dir> [name]  # name: [a-z0-9-], <= 16 chars, becomes 0.1.106-<name>
PGO_NOPROF="tnl/t_vb_texgen.c" pgo_build.sh use <profile dir> <name>
PGO_HOTALL=1 pgo_build.sh use <profile dir> <name>
pgo_build.sh audit                     # host only
pgo_build.sh ready                     # can B be built here? (the step asks before it touches the box)
pgo_build.sh --check <dll> [variant]   # every check against 8b5f1da7; the variant from the file name if omitted
```

A build mode prints its checks, then `DLL <path>` and `MD5 <md5>`, and exits 0 only if every check
passed. A use build also prints `profile verdicts: missing-profile N, missing-function N, coverage
mismatches N, corrupted N`. On any failure it prints `PGO_BUILD FAILED: <why>` and exits non-zero. The
DLL is checked under a temporary name and moved into this folder only after it passes; a failed one goes
to `build/cand-pgo/failed/`, never here. `MD5SUMS` is rewritten from the DLLs present.

**No `-` inside a box build's name.** `v56k_bench` reads a build's tag with
`\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]`, so `0.1.106-pgo-124h` reads as "unknown", and
every cell that checks the drawing build would refuse it. `pgo124h` reads as `0.1.106-pgo124h`. `use`
prints a NOTE for a hyphenated name; the host builds keep theirs, as they never go to the box.

It refuses to run when:

- it is not in this folder, or `build/cand-pgo` is missing, reached through a symlink, or lacks the
  `CAND_PGO_TREE` marker naming this folder;
- the clone is not a standalone clone on `retro3dfx-0106-pgo`, or the branch changes anything past
  `88d45a2` other than `fxpgo.c`/`fxaudit.c`;
- a source differs from `88d45a2` beyond the tag line, or there are untracked sources;
- a tool is missing, gcc is not 13, the reference or the Glide import library has the wrong md5, or
  another build holds the lock;
- `use`: the profile directory has no `.gcda`, the copy does not read back, or any of the four profile
  verdicts is not 0;
- `PGO_NOPROF` names a file that is not a `src/mesa`-relative `.c` that exists, or a file twice, or is
  set outside `use`, or a named file was not compiled exactly once without the profile;
- `PGO_HOTALL` is anything but 0 or 1, or is set outside `use`.

It writes only to `build/cand-pgo/` (the clone, logs, objects, profile copies, `failed/`) and this folder.

## The `.124` step (`run_step.sh`)

This section describes the step as it was written, reviewed and dry-run, before it ran. It ran on
2026-12-23, 16:55:58-19:20:31 (Results, above).

One queue step trains, builds and gates. It is modelled on the 0.1.106 gate
(`perf_1223/icd0106/run_gate.sh`) and reuses its rounds, cells, pieces, judges, signal handling and
put-back. Every reused file is a copy in this folder or is read by path, never edited.

**Arms.**

- **T** = gen `fe275ffe`, the instrumented build. Training only: its fps are not results.
- **A** = plain 0.1.106, `opengl32_retail_v0.1.106-plain_8b5f1da7.dll`, byte-identical to the 0.1.106
  gate's B.
- **B** = `PGO_HOTALL=1 pgo_build.sh use pgo_124 pgo124h`, built by the step from the box's own profile.
  Its path and md5 go into `b_arm.txt`.
- ALLOW (the bench's downgrade override) is empty: `checks/icdpick.py --list` shows no step needs it.

**Two clean cfg 5 boots** (4 chips, no AA). The training's first piece safe-reboots, and so does the
gate's first piece, `cs_a1`'s. Every other `v56k_aa_round` call is `--no-reboot`, and every call is
`--stop-on-cell-failure`.

**Before anything:** the DLLs' md5s and tags, every tool present, the cells and pieces are the plan
(`checks/mkcells.py --check`), the bench is master's (`checks/benchfeat.py`), `pgo_build.sh ready` (B can
be built here before the box is touched), `gcov-dump`, no evidence of an earlier run. Then the box state
(0100 or 0104, `box_state.py`), no `glide3x.dll` beside a game, and the autodeploy hold.

### PHASE T: train

- `pgobox.py preflight`: `C:\pgo` must be absent. A leftover holding only profile files is fetched into
  `pgo_leftover/` and removed; anything else there stops the step.
- Seven pieces, one cell each, the 0.1.106 gate's rows: Quake II 1024x768x32, RtCW 16, Quake III 32 and
  16, TSE, DOOM 3 640x480x32, Counter-Strike 1.6. T goes in the way the gate installs an arm.
- **It judges, after each cell** (`pgobox.py snap`): did this cell's counts arrive? That means a `first
  swap` line and a dump line from its game in `pgo_status.txt`, `runs` up in two sentinel `.gcda` files,
  and fxdd's arc sum up. A cell whose counts did not arrive stops the step. Swaps from a second thread
  are reported; the training goes on.
- **Then, in this order:** games gone; `pgobox.py fetch pgo_124` (every file by DOWNLOAD, size-checked,
  `FETCH_MANIFEST.txt`); games gone and `restore_icd.py --local` (T off the box, so nothing can write a
  new `C:\pgo`); `pgobox.py clean` (each file deleted by name, `C:\pgo` read back empty, then the folder,
  `C:\` read back without it); `box_state.py` and `local_glides.py` read the box.
- **It judges the profile:** `profstat.py` must read 145 `.gcda` and 5,184 function records
  (`pgo_124_stat.txt`). A `.gcda` cut short loses records. `pgo_124.tar.xz` keeps the profile, its 145
  `.gcda` files included; loose `.gcda` files are not committed (`.gitignore`).

### PHASE B: build (host only; the box is idle and as found)

- `build_b` runs `PGO_HOTALL=1 pgo_build.sh use pgo_124 pgo124h`.
- **It judges:** the build's four verdicts all 0; the DLL's md5 and name; its tag; the build record
  (`builds/pgo124h.txt`: the verdict line, `ALL PASS`); `pgo_build.sh --check` (the ten checks, the
  Athlon XP's instruction set included); then `checks/icdpick.py` says the bench would stage B with that
  md5 and tag. Any failure ends the step here.

### PHASE G: gate

- The 0.1.106 gate's twelve rounds, A B A per group: `cs_a1 cs_b cs_a2` (Counter-Strike), `main_a1 main_b
  main_a2` (Quake II, RtCW, Quake III 32 and 16), `tse_a1 d3_a1 tse_b d3_b tse_a2 d3_a2`. A is installed
  as the system ICD before the rebooting `cs_a1`, as in the 0.1.106 gate.
- Page reads around every Quake III 32-bit and DOOM 3 piece, and the two calibrations.
- The eleven frozen-frame shots: Quake III 32 and 16 and RtCW 16 as A B A, the `FX_LOD_BIAS=1` control,
  the I4 pair; then `framecmp.py`.

**`pgosum.py` judges it all**, in two lists:

- **PROBLEMS** (`!!!`): the data is not whole or not right. Every cell on its arm; the logs and shots
  there and on their build; the I7 rule (no per-frame log writer); the training's counts; the profile's
  145/5,184; B's build record. Any problem makes `RESULT: INVALID` and exit 1: the answer does not stand.
- **ANSWER NOTES** (`>>>`): the answer itself. They never void the result:
  - B SLOWER: A's mean minus B's beyond 1x A's own spread;
  - B FASTER only CONFIRMED: B's mean minus A's beyond 5.47x A's spread, **and** every B run above every
    A run. Beyond 1x only reads "faster, NOT confirmed" (next sections);
  - the Quake II pair rule: B slower in every pair by >= 0.25 % is a cost;
  - no Counter-Strike verdict when a round's first timed run is more than 3 % below the round's fastest
    run, warm-ups included;
  - the frames: B must draw plain's frame wherever the two A shots agree; a blind `FX_LOD_BIAS` control
    means no frame verdict. Quake II, TSE, Counter-Strike and DOOM 3 read "frames not compared in this
    step".
- Each Counter-Strike cell's fps is printed beside its `mem_avail_mb`.
- The answer ends: B was trained on these same titles, modes and demos, so a gain here is in-sample.

**The box goes back however the step ends.** `put_back` = `games_gone.py`, `restore_icd.py --local`
(three tries), and once T may have reached the box, `pgobox.py rescue` (whatever is in `C:\pgo` fetched
into `pgo_left/`, then removed; it says afterwards whether the clean removed it) and `pgobox.py absent`;
then `box_state.py` and `local_glides.py`. The end path runs it before it marks the step clean; the EXIT
trap runs it whenever the step ends before that; the hold is released by name.
INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first.

**Exit 1** when a step did not finish, the box was not put back as found, or `pgosum.py` says `RESULT:
INVALID`. A B that is slower, draws a different frame or gets no verdict is the answer, not a failed
step.

### Time

About **2 h 32 min**: training ~27 min (its reboot ~7, seven cells, TSE and DOOM 3 slower when
instrumented, the fetch and the clean), the build ~1 min, the gate ~122 min with its own reboot (the
0.1.106 gate ran 06:12-08:14, its reboot included), put-back and table ~2 min. The hold is set to 300
min and refreshed before every step; before a piece it is that piece's cells x 40 min (the cell timeout)
+ 30, at least 300, at most 720. The longest piece, `cs_a1` with 11 cells, gets 470.

Measured on the day: 2 h 24 min 33 s (16:55:58-19:20:31). The training ran 16:56:01-17:15:35, its
reboot included. The build and A's install ran 17:15:48-17:16:16. The gate's twelve rounds ran
17:16:16-19:07:56, the gate's reboot included. The eleven shots ran 19:07:56-19:20:24. The frame
comparison, the put-back and the judge took until 19:20:31.

### What a gain must be before the step calls it confirmed

`K_CONFIRM` = √1.5 / (√2 · tan(0.05π)) = **5.468**. In the worst case the gap over A's range behaves
like 0.866 times a Cauchy variable, so the chance that a B equal to A is called FASTER is
1/2 - atan(K·√2/√1.5)/π = 5 %. The old 1x rule's worst case was 22.7 %. `checks/kconfirm.py` derives
K and checks it with a seeded Monte Carlo (`checks/kconfirm.txt`, `.json`): every false-confirm rate,
with and without a round-to-round offset, is at most 5 % (within 3 Monte Carlo sd).

The price is power. How often a real gain is confirmed (run-to-run sd 1, no round offset):

| A and B runs | gain 1 sd | 2 sd | 4 sd | 8 sd |
|---|---|---|---|---|
| 4 each (Quake II, Quake III, RtCW, Counter-Strike) | 0.2 % | 0.8 % | 4.8 % | 27.4 % |
| 2 each (TSE, DOOM 3) | 10.1 % | 19.8 % | 39.1 % | 69.7 % |

The gain needed for a confirm, K x A's spread:

| title | from the 0.1.106 gate's A runs | from the dry run's set (real rows of earlier gates) |
|---|---|---|
| Quake III 1024x768x16 | spread 0.1 -> 0.55 fps (0.35 %) | 0.6 -> 3.3 fps (2.1 %) |
| Serious Sam TSE 1024x768x32 | 0.048 -> 0.26 fps (0.53 %) | 0.132 -> 0.72 fps (1.4 %) |
| Quake III 1024x768x32 | 0.1 -> 0.55 fps (0.45 %) | 0.1 -> 0.55 fps (0.45 %) |
| Quake II 1024x768x32 | 0.3 -> 1.6 fps (0.95 %) | 0.5 -> 2.7 fps (1.6 %) |
| DOOM 3 640x480x32 | 0.021 -> 0.11 fps (0.94 %) | 0.026 -> 0.14 fps (1.2 %) |
| RtCW 1024x768x16 | 4.4 -> 24 fps (24 %) | 3.2 -> 17.5 fps (17 %) |
| Counter-Strike 1.6 1024x768x32 | 31.7 -> 173 fps (151 %) | 1.7 -> 9.3 fps (7.1 %) |

So a gain of the size the layout question is about (a quarter of a percent) cannot be confirmed on any
title. At best it reads "faster, NOT confirmed". For Quake III, TSE, Quake II and DOOM 3 a confirm needs
from about 0.35 % to 2.1 %, depending on the title and on A's spread on the day. RtCW, and
Counter-Strike with a slow second A round, cannot be confirmed by this design. A SLOWER B is judged at
1x, as in the 0.1.106 gate, which caught costs of a quarter of a percent in Quake III 16-bit and TSE. A
cost smaller than A's own spread is not seen.

### The dry run

```
DRY_RUN=1 DRY_STATE=0100 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/run_step.sh
```

It talks to no box. Every piece, the training's too, is planned through `v56k_aa_round.py --dry-run`,
and every step's ICD choice through `checks/icdpick.py`, all under `checks/guard.py` (no socket, no
child process). B is built for real from `fixture_profile/` in a scratch tree (`mkscratch.sh`, under
`build/cand-pgo/dryrun/`, deleted at the end), and `profstat.py` checks the fixture as `train_done`
checks the box's profile. The selftests of `pgobox.py` (40 checks), `games_gone.py` and `pagereads.py`
run. `pgosum.py` runs on three synthetic sets built from real `.124` rows (`checks/mksyn.py`): good ->
VALID, exit 0, no note; fourteen planted faults -> 8 problem lines and 8 answer notes, INVALID, exit 1;
answers -> 7 notes, one CONFIRMED and one unconfirmed gain, VALID, exit 0. And `--ring` on a real ring.
It prints `DRY RUN OK` only when every check passed.

Measured 2026-12-23 15:11:03-15:11:37 (34 s), box state 0100. `run_step_dryrun.txt` is the transcript;
its 8 indented `!!!` lines are `pgosum.py` reporting the planted faults, which the dry run requires. Its
last lines:

```
DRY (not run): python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/pgosum.py voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo --glide d2c099dc > voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/pgosum.txt
DRY (not run): the EXIT trap - python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "icd0106pgo/run_step.sh pid <pid>"
DRY RESULT: every step planned, B built from the fixture, nothing talked to the box
done 15:11:37
DRY RUN OK
```

`tests/python/test_icd0106pgo.py` pins the step's safety, and runs it with `python3` replaced by a
recorder. Since the run, this folder holds the run's outputs. The step refuses a folder that holds
them, and its dry run then ends "PROBLEMS above" ("evidence of an earlier run"). So the test's dry-run
case runs on a scratch checkout of this folder without them, read from `run_step.sh`'s own list (after
the landing review, 2026-12-23: 60 passed with the untracked DLLs and the `build/cand-pgo` clone present).

### Other candidates, and the risks

**Other candidates from the same profile** (NOPROF, plain PGO) need no box time to build: `tar xJf
pgo_124.tar.xz` into an empty folder, then `pgo_build.sh use <that>/pgo_124 <name>`. Gating one needs a
step like this one with its own arm.

**Risks to the box** (as written before the run; what happened is after the list).

- T has run only under Wine. It is 6.1 MB and writes 145 files to `C:\pgo` (the FAT32 C: volume) every
  600 swaps and at exit. A title killed rather than quit loses at most its last 599 frames of counts.
- A failed cell or a wedged board stops the step without a reboot; the put-back still runs.
- `pgobox.py clean` sends a folder DELETE (the agent deletes a folder's tree) only after `C:\pgo` reads
  back empty.

On the day: T trained all seven cells, and TSE and DOOM 3 were killed rather than quit, as expected
(their counts came from the periodic dumps). The fetch got 146 files, the clean deleted them one by
one and read `C:\pgo` back empty, then removed it. No cell failed, and after every shot the agent
answered and the board brought Glide up (`alive.txt`).

## After the review (2026-12-23)

Two adversarial reviews: one of the step, one of the toolchain. Ten findings. Nine were right and are
applied; one (review 1, finding 3) was right and only partly possible. **None changed a DLL's code:** the
three host use builds were built again and gave their old md5s.

### Review 1: the step

| # | finding | what was done | where it is tested |
|---|---|---|---|
| 1 (major) `box-faster-rule-two-run-spread` | "B FASTER" beyond 1x A's spread is too easy when the spread is the range of two runs: in the worst case a B equal to A is called faster 22.7 % of the time | FASTER is CONFIRMED only beyond `K_CONFIRM` = 5.47x A's spread and with every B run above every A run; beyond 1x only reads "faster, NOT confirmed"; SLOWER stays at 1x. `checks/kconfirm.py` derives K (5 % worst case) and checks it by Monte Carlo. A third synthetic set, `answers`: TSE's real rows (+0.32 %, 1.20x A's spread, every B run above every A run), which the old rule called "B FASTER", now read "faster, NOT confirmed"; a planted Quake III 32 gain (6.75x) reads confirmed | `test_k_confirm_is_the_closed_form_for_a_5_percent_false_faster`, `test_speed_verdict_says_faster_only_when_confirmed`, `test_kconfirm_prints_its_committed_table_again`, the answers set in `test_pgosum_passes_a_good_set_and_names_every_planted_fault`, the dry run |
| 2 (major) `box-gate-after-training-kills` | the gate ran in the training's boot. The training force-kills TSE and DOOM 3, and after a forced kill Counter-Strike runs 22-32 % slower for the rest of the boot (`retro-3dfx/FINDINGS.md` 2026-12-22 21:15) | the gate's first piece (`cs_a1`) safe-reboots too: two clean cfg 5 boots. This matches the 0.1.106 gate (A installed as the system ICD, then a rebooting `cs_a1`). Time 2 h 25 -> 2 h 32 | `test_the_step_trains_builds_and_gates_in_order_with_every_arm_on_its_cells` (reboots before the training's first piece and before `cs_a1` only; A installed between the build and `cs_a1`); the dry-run test (only `round_train/tq2_32_warm` and `round_cs_a1/all` plan without `--no-reboot`) |
| 3 (minor) `box-pictures-not-checked` | B's frames are checked in Quake III and RtCW only | **partly**: `trishot.py` captures Quake III and RtCW only, so no frame check for Quake II, TSE, Counter-Strike or DOOM 3 can be added to this step. The answer now says "frames not compared in this step" for those four, and for DOOM 3 that the host stream proof covers the host-trained builds, not this B. Listed under Unproven, with the host follow-up for DOOM 3 (`d3wine.sh` with B, then `streamcmp.py --set` against plain) | the good set's answer lines in `test_pgosum_passes_a_good_set_and_names_every_planted_fault` |
| 4 (minor) `box-problems-voids-verdicts` | one problem list mixed faults in the data with the answer itself (a slower B, no verdict, a different frame), so the step could not say whether its answer stood | two lists: PROBLEMS (the data) make `RESULT: INVALID` and exit 1; ANSWER NOTES (a slower B, no verdict, a different frame, the Quake II pair rule, a blind control) are the answer and leave the result `VALID`. The step's end message follows | the three sets (good: 0 and 0, VALID; faults: 8 problems and 8 notes, INVALID, exit 1; answers: 0 problems and 7 notes, VALID); the dry run |
| 5 (nit) `box-pgo-clean-before-restore` | `C:\pgo` was removed while T was still the box's ICD, so a game in between could write a new one; and `pgobox.py rescue` said "removed" before the clean had run | after the training: games gone, fetch, games gone and `restore_icd.py --local`, then `clean`, then `box_state.py`. `rescue` speaks after the clean, from what the clean did: "removed all the same", or "NOT removed" when the clean refused | the order assertions of the in-order test (fetch < games gone < ICD back < clean < box state < profstat < build); `pgobox.py --selftest` (40 of 40; new: a foreign file and a failed fetch say "NOT removed") |
| 6 (nit) `box-in-sample-speed` | B is trained on the same cells it is timed on | said in `pgosum.py`'s answer and docstring, and here: a gain is in-sample. It shows the profile fits these runs, not that other maps, demos or games gain | the good set's answer footer in the set test |

### Review 2: the toolchain

| # | finding | what was done | where it is tested |
|---|---|---|---|
| 1 (minor) `tool-partial-training-not-lto-equivalent` | this README said untrained functions are optimized as if there were no profile; `-fprofile-use` in fact turns on its own optimizations for every function | right. "The profile-use build" now says what happens, with the evidence in `experiments/untrained_code.txt` and the reviewer's harness in `experiments/untrained_convolve/`: no untrained lighting or convolve function is instruction-identical to lto's, and `_mesa_convolve_2d_image` with a constant border differs from plain in 297 of 16,384 words (at most 8.5e-5 relative). The risk list names untrained lighting, texgen and imaging. The recipe is unchanged | this README |
| 2 (minor) `tool-truncated-gcda-passes-verdicts` | a `.gcda` cut at a record boundary passes every profile verdict: gcc only warns, per function, and builds | `pgo_build.sh` counts "not found in profile data" as `missing-function` and refuses any. The step requires 145 `.gcda` and 5,184 function records from `profstat.py` before the build, and `pgosum.py` checks both again (faults 13 and 14). Proven with a real build: `fxvb.gcda` cut to its 32-byte header gave 260 missing functions and `PGO_BUILD FAILED`, nothing written here (`experiments/truncated_profile.txt`) | `test_pgo_build_use_stops_on_a_profile_with_a_unit_cut_to_its_header` (the real build, ~25 s), `test_pgo_build_counts_a_function_missing_from_the_profile`, and two new failure cases: a profile of 5,156 records, a build record with 260 missing functions |
| 3 (nit) `tool-equivalence-inputs-deleted` | `equivalence/doom3_demo1_f2155.json` names inputs that no longer exist | right, and said in "The call stream compared": the recordings were deleted with the DOOM 3 tree copies; only the summaries remain; to check again, run `d3wine.sh` again | this README |
| 4 (nit) `tool-sse2-classifier-scope` | the instruction-set check looks for SSE2 only; an SSE3, SSSE3, SSE4, POPCNT, LZCNT, BMI or AVX instruction would pass, and each is #UD on the Athlon XP | the `athlon-xp-isa` check in `pgocheck.py`. All eight DLLs pass (`checks/pgocheck_all.txt`); an `lzcnt` mutant of the reference fails | `test_an_instruction_the_athlon_xp_lacks_fails`, `test_the_athlon_xp_isa_classifier_flags_what_the_k7_lacks`, `test_the_reference_passes_as_plain` |

### Re-run after the fixes

| what | result |
|---|---|
| `tests/python/test_icd0106pgo.py` | 60 passed, ~100 s (the dry run and the cut-profile build are the slow two) |
| `pgo_build.sh --check`, all eight DLLs | exit 0, ALL PASS, `athlon-xp-isa` PASS on each (`checks/pgocheck_all.txt`) |
| the three host use builds, built again | the same md5s (`56551f39`, `8b3621c3`, `1ca764db`); their records carry the four-verdict line and the new check |
| a fixture with `fxvb.gcda` cut to its header | refused: 260 missing functions, `PGO_BUILD FAILED` |
| `checks/kconfirm.py` | `KCONFIRM OK`: every false-confirm rate at most 5 % |
| `pgobox.py --selftest` | 40 of 40 |
| `checks/mkcells.py --check` | the 13 rounds' cells and pieces are the plan |
| `md5sum -c MD5SUMS` | 8 OK |
| the dry run, box state 0100 | exit 0 in 34 s, `DRY RUN OK`, B `75ff06fb` |
| time | about 2 h 32 min (was 2 h 25) |

## Files

| file | what |
|---|---|
| `pgo_build.sh` | the one build script: `plain`, `lto`, `gen`, `use <dir> [name]`, `audit`, `ready`, `--check <dll> [variant]` |
| `pgo_cc.sh` | the compiler `use` runs when `PGO_NOPROF` names files: it drops the profile flags for those files only |
| `pgocheck.py` | the DLL checks behind `--check` (run with `python3 -B`) |
| `builds/<variant>.txt` | per build: flags, make lines, toolchain, timing, warnings, profile verdicts, every check |
| `MD5SUMS` | the DLLs here, B included. The DLLs are untracked: `.gitignore` = `*.dll *.exe *.gcda` and `ring_cfg5.txt` (the rings are committed as `.xz`) |
| `d3wine.sh` | DOOM 3 1.3 `timedemo demo1` under Wine 8 in Docker over a recording glide3x: training and the call-stream runs |
| `tsewine.sh` | Serious Sam TSE v1.05 under Wine, for the thread audit; `tse_tools/drivetype.c` is its CD-check probe |
| `streamcmp.py` | compares recorded Glide streams: frame hashes, vertex dumps, and `--set` (candidate against plain's own variance) |
| `profstat.py` | what a `.gcda` folder holds (files, runs, function records, executed functions, arc sum), and whether a second is a merge of the first |
| `lto_partition.txt` | partition one against balanced, measured |
| `libgcov_semantics/` | the dump/reset/merge experiments under Wine (`stage_A.txt` ... `stage_E.txt`; sources and container scripts in `src/`) |
| `profile_merge.json`, `profile_merge_seeded.json` | gen-1 -> gen-2; the host profile plus one run of the seeded gen build |
| `thread_audit_doom3.txt`, `thread_audit_tse.txt` | the thread audits, symbolized |
| `equivalence/doom3_demo1_f2155.json` | `streamcmp --set` for all 20 candidate runs against plain-1/2/3 (its inputs are deleted) |
| `equivalence/runs/doom3-*.txt` | every DOOM 3 run's record (DLL md5, recorder md5, exit, frame rate) |
| `tse_runs/` | the TSE runs' records and log tails |
| `fixture_profile/` | the host's DOOM 3 profile as a tarball (145 `.gcda` + `pgo_status.txt`, 74,132 bytes, md5 `df1742d0`), with md5 lists and `SOURCE.txt`: the dry run builds B from it |
| `experiments/` | the bisection helpers (`ccwrap.sh`, `hybrid.sh`, `flagx.sh`, `ccwrap_fxvb_novec.sh`); `DLLS.txt` (the experiment DLLs with md5, size, change and result; the DLLs stay in `build/cand-pgo/experiments/`); `truncated_profile.txt` (review 2, finding 2: the cut-profile build); `untrained_code.txt` and `untrained_convolve/` (review 2, finding 1) |
| `run_step.sh` | **the `.124` queue step.** Ran 2026-12-23 16:55:58-19:20:31 |
| `run_step.log` | the run's log; it ends with `pgosum.py`'s judgement |
| `pgosum.txt` | `pgosum.py`'s judgement of the run: sections 0-8, PROBLEMS, RESULT |
| `round_<name>/` | one folder per round (`train`, then the gate's twelve): each piece's `round.json`, the cells' logs and `results.csv`, the kernel ring as `ring_cfg5.txt.xz` (`xz -dk` gives the file `pgosum.py` reads), and per cell `diag/.gitignore`, the bench's guard that keeps Dr Watson dumps out of git (no dump was fetched) |
| `train/`, `train_snap_<cell>.txt` | the training's `pgo_status.txt` after each cell (its two sentinel `.gcda` are not committed), and the per-cell judgement |
| `pgo_124/`, `pgo_124.tar.xz` (+ `.md5`), `pgo_124_stat.txt` | the box's profile: the fetch manifest and `pgo_status.txt`; the 145 `.gcda` only in the tarball |
| `pgo_preflight.txt`, `pgo_fetch.txt`, `pgo_clean.txt`, `pgo_rescue.txt`, `pgo_absent.txt` | `C:\pgo` on the box: before the training, the fetch, the clean, and at the end |
| `pgo_build_b.log`, `pgo_build_b_check.txt`, `builds/pgo124h.txt`, `b_arm.txt`, `b_pick.txt` | B's build, its checks, its path and md5, and the bench's ICD choice for it |
| `box_state_*.txt`, `local_glides_*.txt` | the box's ICD and Glide files, read before the step, after the training and at the end |
| `icdlog_<round>.log`, `icdlog_shot_<label>.log` | `C:\retrogl.log` per round and per shot (section 3) |
| `pagereads.csv` | XP's paging counters around each DOOM 3 and Quake III 32-bit piece (section 5) |
| `shots/<label>/`, `trishot_<label>.log`, `framecmp.txt` | the eleven frozen-frame shots (two PNGs each) and their comparison (section 4) |
| `alive.txt` | the agent and the board after each shot |
| `run_step_dryrun.txt` | the step's dry run, 2026-12-23 15:11, box state 0100 |
| `pgobox.py` | `C:\pgo` on the box: `preflight`, `snap`, `fetch`, `clean`, `rescue`, `absent`; `--selftest` against a simulated box |
| `pgosum.py` | the step's judge: a copy of the 0.1.106 gate's `g106sum.py` plus the training, the build, the confirm rule, the two lists and THE ANSWER |
| `mkscratch.sh` | a scratch copy of the build tree for the dry run: the scripts, the reference DLL, a clone of `retro3dfx-0106-pgo`, the fixture profile |
| `games_gone.py`, `pagereads.py` | copies of the 0.1.106 gate's tools (no game holding the ICD; XP's paging counters) |
| `cells_*.json`, `pieces_*.txt` | the step's cells and pieces: the 0.1.106 gate's twelve rounds plus `train` (seven cells, one a piece) |
| `checks/guard.py` | a run that may not leave the process (no socket, no child, no exec) |
| `checks/icdpick.py` | each step's ICD choice against the bench's real guard |
| `checks/mkcells.py` | writes and checks the cells and pieces |
| `checks/mksyn.py` | the synthetic sets for `pgosum.py`: good, faults (fourteen), answers |
| `checks/benchfeat.py` | the bench is master's (DOOM 3's 60 s close and its CD-key guard) |
| `checks/kconfirm.py`, `kconfirm.txt`, `kconfirm.json` | `K_CONFIRM`'s closed form and its Monte Carlo check (review 1, finding 1) |
| `checks/pgocheck_all.txt` | `--check` on all eight DLLs after the review |

## Unproven

- **On `.124`.** *History:* before the run nothing here had run on `.124`. Now T has trained there, and
  B has run in the gate's four B rounds and four of the eleven shots. The call-stream proof is still of
  builds trained on the host, at one frame of one game; B has none.
- **Speed.** Only the in-sample gains in Results are claimed. The confirm rule is strict on purpose: for
  a four-run title a real gain of 4 run-sd is confirmed 4.8 % of the time. *History:* before the run
  "faster, NOT confirmed" looked the likely line even for a real gain of a quarter of a percent. The
  confirmed gains came out larger (+4.15 % to +9.28 %). Quake II (+1.00 %) and Quake III 32-bit
  (+0.43 %) read "faster, NOT confirmed". More A/B rounds would buy power, at the price of box time.
- **In-sample.** B is trained on the titles, modes and demos it is timed on. A gain shows the profile fits
  these runs. It does not show that other maps, demos or games gain.
- **Frames.** On the box only Quake III 32/16 and RtCW 16 are compared. Quake II, TSE, Counter-Strike and
  DOOM 3 have no frame check for B in this step. A host follow-up would cover DOOM 3: `d3wine.sh` with B,
  then `streamcmp.py --set` against plain.
- **Untrained code.** It is still compiled under `-fprofile-use`'s flags, and its results can move by
  rounding (the convolve example: 297 of 16,384 words, at most 8.5e-5 relative). Fixed-function lighting,
  texgen and the imaging paths are the exposed ones. A title that uses them and is not in the training is
  covered by no check here.
- **The one clip vertex** whose position moved in pgo-host (9 ulp in y) is not explained. It is gone with
  either remedy.
- **Counter-Strike.** The 0.1.106 gate's second A round ran 99.3 and 100.3 fps against 129.7 and 131.0
  before it, cause unknown (`../cswarm` has looked since: see Results). The new reboot removes the
  training's forced kills from the gate's boot; it does not fix that slow round. With that spread no CS
  gain can be confirmed. `retro-3dfx/FINDINGS.md` (2026-12-23) also found that CS starts slow after
  every clean boot and needs about eight runs to warm up. Whether the forced-kill slowdown is the same
  warm-up is not settled. A round whose first timed run is more than 3 % below the round's fastest run,
  warm-ups included, gets no CS verdict. In this step the second A round was slow again (99.7 and 100.6
  fps against 132.0 and 130.2 in the first), after the gate's own reboot and with no forced close before
  it in that boot. CS got no verdict because of one fast warm-up, `cs_warm2` at 112.3 fps: the first
  timed run was 11.3 % below it, and the two timed runs were level with the third and fourth warm-ups
  (98.5 and 99.4). The 0.1.106 gate's slow round had no such warm-up. It was judged warm, and its CS
  line read "within A's spread" (`../icd0106/g106sum.txt`).
- **Threads on the box.** `-fprofile-update=single` rests on the Wine thread audits of DOOM 3 and TSE.
  Quake II, Quake III, RtCW and Counter-Strike were not audited. The training reports swaps from a second
  thread and goes on. On the box it counted none in any of the seven cells (section 0). That counts
  swaps only, not every counter update.
- **The DOOM 3 equivalence inputs are deleted.** The summaries remain.
- **The LTO and use builds print 59-61 warnings instead of 543.** The likely cause (no `-Wall` at the LTO
  link) was not checked.
- **A third box state is refused.** The step knows 0100 and 0104 (`box_state.py`). If the box holds
  anything else, the step does not run and needs a third state.

## Next levers this step does not cover

Each is its own gate, one variable at a time, so a result can be traced to its cause.

- **PGO for our h5 Glide.** The Glide fork (`voidsstr/retro3dfx-glide`, GPL) can take the same method:
  an instrumented build with a dump hook, training on the box, a use build from that profile, and the same
  kinds of checks (exports, imports, instruction set, reproducibility). The work belongs in that fork.
  The ICD is MIT and takes no GPL code, so nothing moves between the two trees except our own scripts
  from this folder. The B of this step runs over whatever h5 Glide the box has (094g `d2c099dc` or 094i
  `877684c2`). A Glide profile needs its own step.
- **`-mtune=athlon-xp`.** The stock flags tune for the Pentium 4, and `.124` runs an Athlon XP 2400+.
  Tuning changes instruction scheduling and selection inside the same instruction set; `-march` stays
  `pentium3`, so `no-sse2` and `athlon-xp-isa` still hold. It is a second compiler variable: measured
  together with PGO, a speed change could not be put on either one. So: plain against plain with
  `-mtune=athlon-xp` first. Whether a profile trained under one `-mtune` can be used under another was
  not tested; `pgo_build.sh`'s coverage-mismatch verdict would say.
- **The fused vertex path** (`voodoo-cleanroom/docs/research/v5-1222/fused-vertex-path.md`, a design, not
  built): one loop per eligible draw that fetches, transforms, clip-tests, divides, viewport-maps and
  writes the `GrVertex`, at the place Mesa left for it (`drivers/glide/fxdd.c:1719`). The design's own
  estimate, inferred: RtCW +1.1-2.3 %, TSE +0.6-2.3 %, Quake III +0.7-1.4 %, DOOM 3 +1.0-2.0 %. It is a
  source change, so it needs its own gate. Any PGO profile must then be trained again: a changed
  function no longer matches its record, and `pgo_build.sh` refuses a coverage mismatch.
