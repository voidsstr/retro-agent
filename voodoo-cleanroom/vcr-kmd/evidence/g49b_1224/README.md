# G49 parts A and B on `.124`: the merged supervised verification plan (clean-room lane, vcr-kmd D3D HAL)

**Status: NOT RUN.** Written 2026-12-24 together with part B's build. Nothing was deployed or
published, and no fleet box, VM or 86Box bed was used. Everything below is a plan, ready to run
later in ONE supervised session that covers both parts, one Diag change per clean boot. It
follows design [`../d3dplan_1112/designs/G49.md`](../d3dplan_1112/designs/G49.md) §8 and
**supersedes part A's plan** ([`../g49a_1224/README.md`](../g49a_1224/README.md)): every boot of
that plan is here, with the same value and the same runs, and part B's boots are added.

Part A's plan named its boot C "0x1d (bit 3), not applicable". Here bit 3 runs ALONE first
(boot C, 0x19), so a fault is part B's before it can be the two parts together (boot E, 0x1d,
which is design §8's boot C). Part A's boot D keeps its letter and value.

## What is under test

- **Part A** (bit 2, `VCR_FS_STRIP`, 0x04): explicit strips and fans continued on the chip. Its
  plan's "What is under test" applies unchanged.
- **Part B** (bit 3, `VCR_FS_AUTOSTRIP`, 0x08): INDEXEDTRIANGLELIST (DP2 opcode 3) and
  INDEXEDTRIANGLELIST2 (26, its base vertex added) send a triangle that shares the edge the setup
  unit keeps as ONE vertex and an sDrawTriCMD, as 3dfx's NT HAL did (design §3.2):
  - a strip step, or a fan step with sSetupMode's fan bit set mid-list where the planner
    (`include/vcr_3dstrip.h` `vcr_strip_tri`) switches; the fan bit is put back after the list
    (`strip_b_end`);
  - any other triangle as three vertices (a START);
  - each DP2 command starts the strip again; a degenerate triangle is a START and closes it;
  - with culling on (`SM_CULL`), a triangle the chip would wind the other way is a START;
  - **the y-tie rule** (added 2026-12-24 after review): the setup unit sets a triangle up from
    its three slots sorted by sVy, and breaks a tie by the slot (86Box's `voodoo_setup.c`: the
    higher slot first). A continuation leaves the two kept vertices where they were and writes
    the new one over the slot it drops, so a tied pair can reach the sort in the other order
    than a START would give it - another vertex A, other start values and gradients, 1 LSB
    here and there. The planner tracks which physical slot each age is in and STARTs any
    triangle whose tied pair would change order, or that has a NaN y
    (`VCR_ST_WHY_TIE`; `strip_b` hands it the sVy words `vertex_seq` writes, bias included).
    Without a tie the sort is the vertices' own and nothing changes. The rule gives the same
    (A, B, C) as a START under either fixed slot priority, but NOT under a setup unit that
    breaks a tie by age: only the y-tie frame on silicon decides that (boot C);
  - part A's refusals all apply: flat shading, a point or wireframe fill, the command FIFO on or
    armed (`Diag\D3DCmdFifo`, default off);
  - a triangle with an index out of range is skipped, as today, and breaks the strip;
  - once a vertex passes 256 in S/W or T/W (design §4.2) the rest of the list goes as STARTs;
  - a stall the G01 FIFO guard RECOVERS (`Diag\D3DSafe` bit 0, absent = 0, only while a Glide
    command FIFO is on) costs one triangle, as on today's path;
  - TRIANGLELIST (non-indexed) is never autostripped.
- **Bits 2 and 3 are independent.** Bit 3 alone arms part B alone; bit 2 alone is part A's build.
- **Bit 8** (`VCR_FS_NOGUARD`, 0x100) is TEST ONLY: the guard off, for bit 2 or bit 3, ignored
  without either. Bit 7 belongs to G58 part C and stays reserved.
- **The default is unchanged.** An absent value is still `VCR_FS_DEFAULT` = 0x11: neither part.
- **Ring lines.**
  - 513 what 33 at every mode change: b = the bits armed, c = the word as read.
  - 513 what 52 `armed: D3DFastSetup bit 2 - strip and fan continuation, S/W guard on` (or
    `OFF (test only)`), only with bit 2; b = bits, c = word, d = 1 when the guard is on.
  - 513 what 54 `armed: D3DFastSetup bit 3 - autostrip of indexed lists, S/W guard on` (or
    `OFF (test only)`), only with bit 3; the same fields.
  - 513 what 51 `context N part A sent: T tris -> V vertices, P prims, S S/W trips`, and 513 what
    53 `context N part B sent: T tris -> V vertices, L lists, S S/W trips`, at a context's end,
    each only when that part sent something (a = the context, b = T, c = V).
  - The census, 513 what 45-50, stays as it is: 45 names each family's commands and triangles
    (`IL`, `IL2` among them), 47 is the shadow planner's part B (START + CONT, an upper bound with
    no S/W guard). With bit 3 the census counts what was sent.

## The build

From this commit's tree: `make -C voodoo-cleanroom/vcr-kmd clean all out/d3dprobe.exe imports`,
`i686-w64-mingw32-gcc` 13-win32, no warnings, every import present on XP SP3 (`vcrmp.sys` 43,
`vcrdd.dll` 39, `vcrprobe.sys` 12), `.buildnum` 1 (not bumped):

| file | bytes | md5 |
|---|---|---|
| `vcrdd.dll` | 166,542 | `e6f7cc79582242541ad9ed6872efe252` |
| `vcrmp.sys` | 138,035 | `cdde0edb381ad685f79e4068c5a495fb` |
| `vcrctl.exe` | 340,636 | `6433849fa19d4d39f38327ee97462466` |
| `vcrprobe.sys` | 10,440 | `78406c7a2c01db9d248d765aa4e28ba6` |
| `out/d3dprobe.exe` | 543,531 | `c28d4ae37312a107da955b500ef8b9d4` |

- Every link stamps the PE header with its time, so every rebuild has new md5s. With the time
  stamps and checksum zeroed, `vcrmp.sys`, `vcrctl.exe` and `vcrprobe.sys` are byte-identical to a
  build of part A's commit made beside it the same day. `vcrdd.dll` gains `strip_b()`,
  `strip_b_end()`, the planner's `vcr_strip_tri` with the y-tie rule and `VcrDd3dStripY`
  (rebuilt after the 2026-12-24 review); its context grows by part B's counters, so
  the functions that reach past them differ too. `d3dprobe.exe` gains `ilist_ab`.
- **Part A's build (`vcrdd.dll` `d4395251`) is superseded**: this one contains it. Rebuild from the
  commit that lands and record the md5s that are deployed.
- **Deploy** with `../../tools/deploy_box.py install 192.168.1.124` from the tree that built the
  pair. First keep the box's current pair (`vcrmp.sys` `acded001`, `vcrdd.dll` `52818d76`,
  `scripts/benchmarks/v56k_dataset.py` KNOWN_BUILDS) on the box and on the host: it is the
  rollback. Check both installed files' md5 against the tree's. The tree is master's, so it also
  carries master's other default-off switches (G47's command FIFO among them): every boot below
  is judged against boot A **on the same build**, never against the old pair.

## Host proofs, already passing

- **`tests/python/test_vcr_kmd_strip_b.py`.** It runs part A's harness with a third side: the
  driver's true functions pasted from part A's commit (found by its subject with `git log --grep`,
  so a rebase loses nothing; frozen digests without it) and from this tree, around a traced PCI
  FIFO.
  - Proof 1, bit 3 clear: 20,249 runs (the value absent, and 20 explicit words with and without
    bit 2) give part A's register writes, status reads, counters, census and log lines byte for
    byte. 10,033 of them (the value absent, or bits 2 and 3 clear) also equal the base tree
    (25830b52, before part A).
  - Proof 2, bit 3 set: 20,870 runs over 19 words before the tied streams below (alone and with bit 2, the credit, VERIFY,
    NORESERVE, the reserved bit 7, the guard off). An independent setup-unit model sees the same
    triangles, vertex words, culling and parameters as the three-vertex stream. Each triangle is
    a START or a CONT exactly where a second formulation of §4.1, which tracks the chip's physical
    slots by age, puts it. Part B sent 21,157 lists: 141,931 continuations, 46,055 of them fan
    steps, and 23,397 fan/strip switches. With culling on, 51,884 continued triangles were drawn
    and 52,044 culled by the chip, each as the three-vertex path decides. The runs also covered:
    - 6,626 STARTs forced by the cull parity;
    - 5,010 S/W guard trips, 2,807 of them on a triangle that would have continued;
    - 287 lists refused (flat shading, a point or wireframe fill, the command FIFO), 4,214
      out-of-range triangles skipped, and 7,035 repeated-index starts;
    - 528 runs with no list for part B, whose stream equals part A's tree's.
  - **The y sort** (2026-12-24 review). The setup-unit model sorts each triangle's slots by sVy
    as 86Box does and checks every triangle part B draws is set up from the three-vertex
    stream's own (A, B, C) (P2_SORT); the oracle STARTs a continuation whose slots would sort
    otherwise (BW_TIE). Tied streams run in proof 2 only (`t_ties`: a quad grid on rows of one
    y, a band strip with culling on and off, a fan with rim pairs on one y at both parities,
    two y's the 0.5 bias makes one, a NaN y, 400 random lists on two to four rows), so proof
    1's streams and digest are untouched. With them proof 2 is 21,692 runs: 9,860 tie STARTs,
    3,787 continued triangles with a tied pair kept in order. Part A's strip and fan on the same
    tied vertices are counted, not failed (`asort` 6): part A applies no tie rule (its own y-tie
    A/B on silicon is its plan's question). Proof 3 ends with a tied stream (P3_SORT). Eight
    more MUTANTS break the rule (a strip or fan step ignoring a tie, the new vertex tracked in
    the wrong slot, the slot test reversed, a NaN continuing, `strip_b` passing no y, one
    vertex's y for all three, the y without the bias): each is caught.
  - Counts with ties: the 3x2 grid on rows of one y 36 -> 32 (16 without the rule); a band strip
    24 -> 18; a tied fan 18 -> 10; a NaN in a 6-triangle strip 18 -> 14.
  - Proof 3, a recovered stall: 14,842 runs, 18,966 recoveries with bit 3 (8,128 and 8,839
    before the tied stream was added). Each recovery costs at
    most one of the three-vertex stream's own triangles, in its order; the census counts what was
    drawn; and no vertex reaches the setup unit after the reset before the state is sent again.
  - 35 planted driver bugs (`MUTANTS`, 27 + the 8 above), each caught in its named category.
  - The vertex counts: 18 vertex commands become 8 for a 6-triangle list in strip order (88
    payload words for 198), 8 with two mode writes as a fan, 16 of 36 for a 12-triangle grid, 10
    of 24 for a fan that turns into a strip and back. Under culling, a list wound against itself
    stays at 18, every triangle a START.
- **`tests/python/test_vcr_kmd_strip_probe.py`** checks `ilist_ab` on the host. The driver's own
  planner, run over the probe's 49-triangle list, continues 32 of them: 83 vertex commands for
  147. On the y-tie frame (the same list, every grid row on one y) the y-tie rule continues 17:
  113 for 147, and a slot model of the setup unit finds 0 triangles set up from another
  (A, B, C). Without the rule (part B as first built) 32 continue and 14 reach the sort in
  another order, 10 with another vertex A - the review's re-implementation of 86Box's setup and
  span arithmetic had those 10 render 27 pixels 1 LSB apart, so copy A could not equal copy B.
- **`tests/python/test_vcr_kmd_d3d.py`** (§7.2): bit 3 is read only by `fast_arm` and `strip_b`,
  as its first statement. `prepare()` runs once, before any vertex. The two list loops are
  today's after `strip_b()`. A RESTART keeps the chip's fan bit, a FAIL counts it on, and 513/53
  comes only from `ctx_free`.
- Part A's own proofs (`test_vcr_kmd_strip_a.py`, its words now all with bit 3 clear, and
  `native/test_vcr_kmd_strip.c`) still pass on this tree.

## Host evidence in this folder

- **`mutrun.py`** proves that each new or touched test fails when the thing it guards breaks. Run
  it as `python3 voodoo-cleanroom/vcr-kmd/evidence/g49b_1224/mutrun.py <scratch dir>`. It copies
  the part of the repo these tests read, runs the unmutated copy (which must pass), then makes one
  breakage at a time and runs the tests named for it.
- **`mutrun.log`** is the 2026-12-24 run: **29 of 29 caught**, each with the test that caught it.
  - 14 break `ilist_ab`: the y-tie grid, each row's pattern, the degenerate, a triangle wound the
    other way, the centroids, `ab_crc`, `ab_exact`, the CW frame, copy A not indexed, and the
    wiring.
  - 4 break the driver through the source tests: the fan bit forgotten at a FAIL, a failed
    `prepare()` not single, `strip_b` reading bit 2, and `strip_b` armed with bit 3 clear.
  - 1 breaks the census: part B's culls uncounted.
  - 6 break the switch: bit 3 not implemented, bit 3 reserved again, the table calling it
    reserved, the next free what not moved, NOGUARD only with bit 2, and the 54 line said as 52.
  - The last 4 are part A's (`g49a:`), whose lines part B changed, re-anchored.
- **`mutrun_g49a_here.log`** is part A's runner (`../g49a_1224/mutrun.py`) on this tree, with its
  other 36 breakages: **36 of 36 caught**. So all 40 of part A's are caught here.
- **The 27 driver mutants** of `test_vcr_kmd_strip_b.py` cover the planner, `strip_b()`,
  `strip_b_end()`, `fast_arm()`, the census and the logs. They are part of that test and run with
  it.

## Before each boot (every boot below)

1. **Check the box is free.** Use `scripts/fleet/boxbusy.py 192.168.1.124` (exit 0 = idle),
   because `.124` is a LAN-party machine. Look again before the deploy and before each title.
2. **Activation first.** Run `LICSTATUS` (the `wpa` entry) or
   `wmic path Win32_WindowsProductActivation get /value`. `safe-reboot.py` refuses on
   `ActivationRequired=1`.
3. **Set the value**, then reboot only through `scripts/fleet/safe-reboot.py 192.168.1.124`.
   - Write ONE value per clean boot, as a REG_DWORD, under
     `HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag`. Read it back.
   - For boot A, delete the value: `EXEC reg delete "<Diag key>" /v D3DFastSetup /f`. Never
     `REGDELETE` the Diag key: it holds every other switch, including the kill switches.
4. **Cold boot.** Run no Glide or OpenGL session before the Direct3D runs. G01's stale command FIFO
   drops every triangle; `d3dprobe_run.py` reports that as `STALE COMMAND FIFO (G01)` and fails the
   run.
5. **Record**:
   - the md5s of the deployed `vcrdd.dll` and `vcrmp.sys`;
   - `vcrctl info`: the `d3d_fastsetup` word and `flags`;
   - the ring's 513/16, 513/18, 513/33, 513/52 and 513/54 lines;
   - the desktop mode.
6. **Leave the other switches alone.** `D3D32=1` and `D3DBigTex=7` stay as they are.
7. **Pace and read.** Pass `--pace 5000` on every d3dprobe run. Never run `vcrctl` while a Direct3D
   game is running; read the ring (`vcrctl log`) after each title exits. Max Payne runs only with
   a person watching (G04).

**Off-box first** (G49 §8): `bash tests/run_all.sh` green, then the 86Box Voodoo3 bed
(`../../tools/86box/`) with `D3DFastSetup` = 0x15, then 0x19, then 0x1d:
- d3dprobe `render` (the default list);
- `render --tests prims,strip_bigst`;
- `perf --prim strip|fan|list`.

86Box implements the setup unit's parity model, so this checks the plumbing and the planner, not
the silicon.

## The boots (each judged against boot A, on the same build)

| boot | `D3DFastSetup` | parts armed | proves |
|---|---|---|---|
| A | **absent** (0x11) | neither | E0 |
| B | **0x15** (0x11 + bit 2) | A | E1, E2 |
| C | **0x19** (0x11 + bit 3) | B | E3 |
| D | **0x115** (0x15 + bit 8, the guard off) | A, no guard | E4 for strips |
| E | **0x1d** (0x11 + bits 2 and 3) | A and B | E3 beside part A, the gain |
| F | **0x11d** (0x1d + bit 8, the guard off) | A and B, no guard | E4 for lists |

Run them in this order. Each needs boot A, and C needs B to have passed. Stop at the first
failure and read "What each outcome means" before going on.

**Boot A: absent (0x11).**
- Runs, as part A's boot A:
  - `d3dprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 16 --pace 5000` (40/40);
  - the same at `--res 1024x768 --bpp 32` (40/40);
  - windowed on the 32 bpp desktop, `render --pace 5000` (42/42);
  - `render --full --tests prims,strip_bigst --pace 5000`, which must be all identical. `prims`
    now includes `ilist_ab`. Record its y-tie frame's two CRC32s (`crc_a` and `crc_b`, equal
    here): copy B's is the reference for boots B to F;
  - **the y-tie A/B:** `render --full --res 1024x768 --bpp 32 --tests
    iterexact,texpersp,tex2persp,tex2persp_fogv --pace 5000`. Record iterexact's two CRC32s
    (rgb, alpha) and each texpersp-family test's mismatch count;
  - `perf --full --novsync --prim list|strip|fan --tex 0|1|2 --pace 5000`;
  - the census titles of G49 §8 boot A: UT2003 flyby, UT2004 botmatch, Halo `-timedemo`, Jedi
    Knight and MotS, SS2, CS:S `fsab_d2b`. Put their frames in this folder.
- Read the census after d3dprobe's runs:
  - its 513/45 lines must show `ilist_ab`'s copy A arriving as IL or IL2 (the runtime may pick
    either) and copy B as L;
  - per title, 513/45 says which families it sends, and 513/47 says what part B would continue
    (the shadow's f, an upper bound). That is the first measured input to the gain model below.
- Proves E0: the off path is unchanged, and the comparator is sound. Both copies of every A/B
  test take today's path. The ring shows no 513/51 to 54.

**Boot B: 0x15 (0x11 + bit 2).** Part A's boot B, unchanged:
- Runs:
  - the same d3dprobe matrix (40/40, 42/42);
  - `--tests prims,strip_bigst`. `ilist_ab` still takes today's path (bit 3 is clear), so its
    copy B CRC32 must equal boot A's;
  - the y-tie A/B, equal to boot A's;
  - `perf --prim list|strip|fan` against boot A;
  - the titles.
- Proves E1 and E2, as part A's plan says.
- Expected in the ring: 513/52 with d = 1, 513/51 at the contexts that drew a strip or fan, and
  no 513/53 or 54.

**Boot C: 0x19 (0x11 + bit 3), part B alone.**
- Runs:
  - the same d3dprobe matrix (40/40, 42/42);
  - `--tests prims,strip_bigst`. Part A's tests take today's path (bit 2 is clear) and must be
    identical. Then:
    - `ilist_ab`'s CULLMODE NONE frame passes A/B with its 4 centroids;
    - its CW frame passes A/B. D3D keeps every triangle there, so a continuation the chip winds
      the other way shows as a hole;
    - its y-tie frame is **exact**: copy A's CRC32 equals copy B's, and copy B's equals boot A's.
      This is what the y-tie rule predicts (17 of 49 continue, none with its tied pair
      reordered); on the 86Box bed it must hold, since 86Box is the model the rule follows;
    - `cull_prims`' 12-triangle indexed list, at NONE, CW and CCW: every centroid as D3D's
      facing says;
    - `prim_mix`: its indexed list is drawn after a fan;
  - the y-tie A/B: d3dprobe's quads are strips (bit 2 is clear), so these must equal boot A's;
  - `perf --prim list|strip|fan`: nothing here is indexed, so it must not move against boot A.
    (`perf --prim ilist` is not built.)
  - The titles, frames against boot A's:
    - UT2003 flyby `avgfps` and frames;
    - UT2004 `stat fps` and frames;
    - Jedi Knight and MotS in game (DX5 execute buffers: INDEXEDTRIANGLELIST);
    - Halo's timedemo frames at 30/60/90/120/180 s;
    - SS2 and CS:S `fsab_d2b`.
- Proves E3 for part B alone: autostrip, mid-list mode writes, and parity across modes.
- Expected in the ring: 513/54 with d = 1, 513/53 at the contexts that autostripped a list, and
  no 513/52 or 51.

**Boot D: 0x115 (0x15 + bit 8, the guard off).** Part A's boot D, unchanged:
- Runs `strip_bigst` (|S/W| up to about 3,800), and UT2003 flyby frames compared with boot B's
  (terrain).
- Proves E4: whether the vendor's continuation WRAP bug exists on this silicon, for strips.
- Expected in the ring: 513/52 with d = 0.

**Boot E: 0x1d (0x11 + bits 2 and 3).** This is design §8's boot C.
- Runs:
  - the whole of boot C's list, plus `perf --prim list|strip|fan` against boots A and B;
  - every A/B test now has both parts live. The y-tie A/B equals boot A's, and `ilist_ab` is
    exact.
- The titles, with each frame compared against boot A's:
  - UT2003 flyby `avgfps`;
  - UT2004 `stat fps`;
  - JK and MotS;
  - Halo's timedemo frames.
- Proves E3 with part A beside it (a strip or fan, then a list, in one call: `prim_mix`), and the
  gain on indexed content (below).
- Expected in the ring: 513/52 and 513/54, both with d = 1, 513/51 and 513/53.

**Boot F: 0x11d (0x1d + bit 8, the guard off).** This is design §8's boot D.
- Runs `strip_bigst`, and UT2003 flyby frames compared with boot E's. UE2's terrain is indexed
  lists, and its tiling S/W often passes 256 (**inferred**, not measured).
- Proves E4 for lists.
- Expected in the ring: 513/52 and 513/54 with d = 0.

**Afterwards:**
1. Delete the value: `EXEC reg delete "HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag" /v
   D3DFastSetup /f` (absent = 0x11, the default).
2. Read it back absent.
3. Do one more clean boot. Its 513/33 line must show b = 0x11, with no 513/52 and no 513/54.
4. Keep the new pair installed only if boot A matches the old pair's behaviour. Otherwise roll
   back to the kept pair with `deploy_box.py` from the tree that built it.

## What each outcome means (from G49 §8)

Part A's outcomes (E0, E1, its y-tie A/B, the PARMADJUST drift, E2, and E4 for strips) are its
plan's, unchanged. Part B adds these:

- **`ilist_ab`'s copy A arrives as something other than IL or IL2 in boot A's census** (the
  runtime de-indexed it): the probe does not exercise part B. Fix the probe before boot C.
- **Copy B's CRC32 differs from boot A's in any boot:** copy B never takes part B, so the reference
  itself moved. Something else changed between the boots (the build, another Diag value), and that
  boot's results are void.
- **E3 fails at CULLMODE NONE in boot C** (a coverage mismatch on a continued triangle), while
  boot B passed: the planner's choice between a strip step and a fan step disagrees with the
  edge the chip keeps. Bit 3 stays off. A minimal probe separates the cases: a 2-triangle indexed
  list in strip order, then in fan order, with its register stream logged.
- **E3 fails only in the CW frame, or only in `cull_prims`' list row** (a kept triangle missing):
  the parity does not survive a mid-list `sSetupMode` write in register mode. The fallback has
  part B continue only in the current mode (no switch), or not continue with culling on.
- **The y-tie frame is not exact** (copy A's CRC32 is not copy B's) while A/B passes: a continued
  triangle with two vertices on one y is set up differently from the START that drew it, even
  with the y-tie rule. On the 86Box bed that is a planner bug (the rule follows 86Box's sort).
  On `.124` alone it says the VSA-100 does not break a tie by fixed slot priority (by age, say).
  This is part A's y-tie question, asked of lists. Bit 3 stays off; the known fallback is the
  stricter rule - START every triangle with two vertices on one y - which is exact by
  construction but leaves the y-tie frame no continuation to test.
- **`prim_mix` fails with bit 3 alone:** sSetupMode's fan bit outlived a list, or a list drawn
  after a fan inherited it. `strip_b_end` should prevent both, so read 513/53 and the frame
  before anything else.
- **E4 for lists** (boot F): if it is identical with the guard off, the wrap bug does not hit
  lists here (or not at these values); if it differs, keep the guard, which is on by default.
- **The gain gate:**
  - UT2003 `avgfps` rises in boot C or E against boot A on the same build. Its size follows the
    census's continuation rate for that title;
  - `perf --prim list` does not move (it is not indexed);
  - a title gain is reported only against boot A on the same build.

## What the gain is - measured and estimated

- **Measured, on the host only:** the vertex commands the driver sends for the test streams (the
  counts under "Host proofs", and `ilist_ab`'s 83 for 147 - 113 for 147 on its y-tie frame).
  That is writes saved, not time. Content with many vertices on one screen row (axis-aligned
  grids, UI, terrain seen square on) gains less: the y-tie rule STARTs those triangles, and the
  census's shadow planner (513/47) does not apply it, so its f is an upper bound there.
  Nothing has run on silicon, so no frame time has been measured.
- **Estimated** (G49 §9, an inferred model): an indexed list with fraction f of its triangles
  continued costs 36 - 24f setup writes a triangle instead of 36. For UT2003's flyby, f = 0.5
  gives about 12 fps from 9.4, and f = 0.8 about 16. Both are upper bounds: the runtime's software
  T&L share is unmeasured (G76), and the guard can take terrain out of f (E4).
- **Unmeasured:** which DP2 opcodes UT2003, UT2004, CS:S and Halo send, and in what share. No
  title census has run yet: `../perf_1223/css_fs`'s `census_run.py` was armed and never ran.
  Jedi Knight and MotS use DX5 execute buffers, i.e. INDEXEDTRIANGLELIST, so part B is the part
  they can gain from. Boot A's 513/45 and 513/47 lines are the first measurement of f.

## Limits that stay

- **A recovered stall costs the CHIP more with bit 3**, as with bit 2. The G01 guard's engine reset
  discards what the 31-entry PCI FIFO still held, and the driver counts those triangles as drawn,
  on every path. A continued triangle is one vertex, so more of them fit in 31 entries. Proof 3
  measured this over its streams (it is not a bound): one recovery cost the chip at most 3
  triangles on today's path and at most 6 with bit 3. The driver itself loses one triangle per
  recovery on both paths.
- **`perf --prim ilist|ilist_strip` (design §6) is not built**, so part B has no microbenchmark.
  Its speed is read from the titles only, until that mode exists.
- **The host model is not the silicon.** The model and 86Box both follow the vendor's parity
  model (§3.4). Only E3 on `.124` shows whether the setup unit keeps that parity across a
  mid-list mode write in register mode.
- **The default does not change** until boots A-F pass and a title gains. That flip is a separate
  change, with its own boot.
