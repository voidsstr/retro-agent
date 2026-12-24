# G49 part A on `.124`: the supervised verification plan (clean-room lane, vcr-kmd D3D HAL)

**Status: NOT RUN.** Written 2026-12-24 together with the build, and revised the same day after
its review (below). Nothing was deployed or published, and no fleet box, VM or 86Box bed was
used. Everything below is a plan, ready to run later. It follows design
[`../d3dplan_1112/designs/G49.md`](../d3dplan_1112/designs/G49.md) §8, cut down to part A.

**The review (2026-12-24) found one driver defect, now fixed.** When the G01 FIFO guard
RECOVERED a stall in the middle of a part A strip or fan, the first build stopped that primitive
and lost the rest of its triangles; today's loop loses only the stalled one. `strip_a()` now
hands triangles k + 1..n-1 to today's loop after a recovered stall at triangle k, and proof 3 of
`tests/python/test_vcr_kmd_strip_a.py` holds both paths to one triangle per recovery. The same
review added the y-tie A/B to boots A and B below.

## What is under test

- **The switch.** `Diag\D3DFastSetup` bit 2 (`VCR_FS_STRIP`, 0x04) continues explicit strips and
  fans on the chip. The covered opcodes are TRIANGLESTRIP, TRIANGLEFAN, INDEXEDTRIANGLESTRIP,
  INDEXEDTRIANGLEFAN and TRIANGLEFAN_IMM. Each primitive goes out as one BEGIN, then one DRAW per
  triangle.
- **Fans.** A fan sets sSetupMode's fan bit and puts it back before the next primitive.
- **The guard.** Once a vertex's S/W or T/W passes 256 in magnitude (design §4.2), the rest of that
  primitive goes out as START triangles.
- **Bit 8** (`VCR_FS_NOGUARD`, 0x100) is TEST ONLY. It turns the guard off, and is ignored
  without bit 2. It is bit 8 because bit 7 belongs to G58 part C.
- **Bit 3** (part B, autostrip) is not built. It is reserved and never read.
- **The default is unchanged.** An absent value is still `VCR_FS_DEFAULT` = 0x11, so bit 2 is off
  by default.
- **The build** comes from this commit's tree
  (`make -C voodoo-cleanroom/vcr-kmd clean all out/d3dprobe.exe imports`, mingw 13-win32,
  `.buildnum` 1), after the review's fix:

  | file | bytes | md5 |
  |---|---|---|
  | `vcrdd.dll` | 162,776 | `d4395251d8ec23718ca8f5b3db686e52` |
  | `vcrmp.sys` | 138,035 | `d5a676993e8f7cec7189388fdb9ab7f7` |
  | `out/d3dprobe.exe` | 541,647 | `03a9a55a416284655e602ec56dfdfc03` |

  The first build (before the review) was `vcrdd.dll` `8af5c228a83f0a91a01574a59f609c93`; it is
  superseded and must not be deployed.

  Rebuild from the commit that lands, and record the md5s that are deployed: every link stamps
  the PE header with its time, so every rebuild has new md5s (with the time stamps and checksum
  zeroed, `vcrmp.sys` and `d3dprobe.exe` above are the pre-review build's, and `vcrdd.dll`
  differs from it in `strip_a()` only).
- **Host proofs, already passing:**
  - `tests/python/test_vcr_kmd_strip_a.py`. With bit 2 clear, the register stream is the base
    build's (25830b52) byte for byte. With bit 2 set, a setup-unit model forms the same triangles
    and culling. With a stall the G01 guard recovers (proof 3), each recovery costs at most one
    triangle on either path, and no vertex reaches the setup unit before the state is sent again.
  - `tests/python/test_vcr_kmd_strip_probe.py`: d3dprobe's A/B helpers.
  - The `test_vcr_kmd_d3d.py` §7.2 tests.
  - `tests/native/test_vcr_kmd_strip.c`.
- **Ring lines.**
  - 513 what 33 at every mode change: b = the bits armed, c = the word as read.
  - 513 what 52 `armed: D3DFastSetup bit 2 - strip and fan continuation, S/W guard on` (or
    `OFF (test only)`). Fields b = bits, c = word, d = 1 when the guard is on.
  - 513 what 51 `context N part A sent: T tris -> V vertices, P prims, S S/W trips`, at a context's
    end, only when the context drew a strip or fan (a = the context, b = T, c = V).
  - The census lines 513 what 45-50 stay as they are.

## Host evidence in this folder

- **`mutrun.py`** proves that each new or touched test fails when the thing it guards breaks. Run
  it as `python3 voodoo-cleanroom/vcr-kmd/evidence/g49a_1224/mutrun.py <scratch dir>`. It copies
  the part of the repo these tests read, runs the unmutated copy (which must pass), then makes
  one deliberate breakage at a time and runs the tests named for it.
- **`mutrun.log`** is the 2026-12-24 run, after the review: **40 of 40 breakages caught**, each
  with the test that caught it.
  - Proof 2 by itself: d3dprobe's comparator, cull sign, strip winding, occluder, y jitter, guard
    margin, readback and wiring, plus the runner.
  - The driver, through the §7.2 tests: bit 2 ignored, NOGUARD without bit 2, the default gaining
    bit 2, a write before the guard, sSetupMode on every vertex, a lost restore or fan bit, a log
    line per primitive, flat shading continued, refused primitives taken, the old winding changed.
  - The census and DP2-walk harnesses, the 513 pointer pins, the FS bit table, and the planner's
    256 guard (three ways).
  - Proof 3's fake recovery against the guard's true one: a recovered stall that gives the engine
    up, and an engine reset that does not move `g_vcr_eng_resets`.
- **Driver mutants.** The 22 driver mutants of `tests/python/test_vcr_kmd_strip_a.py` (`MUTANTS`)
  are part of that test and run with it. Three are proof 3's: the first build's behaviour (a
  recovered stall stops the primitive: `P3_LOST`), a primitive that keeps continuing after the
  reset (`P3_RESET`), and a census that counts the dropped triangle (`P3_CENSUS`).

## Before each boot (every boot below)

1. **Activation first.** Run `LICSTATUS` (the `wpa` entry) or
   `wmic path Win32_WindowsProductActivation get /value`. `safe-reboot.py` refuses on
   `ActivationRequired=1`.
2. **Set the value**, then reboot only through `scripts/fleet/safe-reboot.py 192.168.1.124`.
   - Write one value per clean boot, as a REG_DWORD, under
     `HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag`. Read it back.
   - For boot A, delete the value: `EXEC reg delete "<Diag key>" /v D3DFastSetup /f`. Never
     `REGDELETE` the Diag key: it holds every other switch, including the kill switches.
3. **Cold boot.** Run no Glide or OpenGL session before the Direct3D runs. G01's stale command FIFO
   drops every triangle. d3dprobe_run.py reports that as `STALE COMMAND FIFO (G01)` and fails the
   run.
4. **Record**:
   - the md5s of the deployed `vcrdd.dll` and `vcrmp.sys`;
   - `vcrctl info`: the `d3d_fastsetup` word and `flags`;
   - the ring's 513/16, 513/18, 513/33 and 513/52 lines;
   - the desktop mode.
5. **Leave the other switches alone.** `D3D32=1` and `D3DBigTex=7` stay as they are.
6. **Pace and read.** Pass `--pace 5000` on every d3dprobe run. Never run `vcrctl` while a Direct3D
   game is running; read the ring (`vcrctl log`) after each title exits. Max Payne runs only with
   a person watching (G04).
7. **Check the box is free.** Use `scripts/fleet/boxbusy.py` first, because `.124` is a LAN-party
   machine.

**Off-box first** (G49 §8). Before `.124`, run the 86Box Voodoo3 bed (`../../tools/86box/`)
with `D3DFastSetup` = 0x15:
- d3dprobe `render` (the default list);
- `render --tests prims,strip_bigst`;
- `perf --prim strip|fan|list`.

86Box implements the setup unit's parity model, so this checks the plumbing and the planner, not
the silicon.

## The boots (each judged against boot A, on the same build)

| boot | `D3DFastSetup` | runs | proves |
|---|---|---|---|
| A | **absent** (0x11) | see below | E0 |
| B | **0x15** (0x11 + bit 2) | see below | E1, E2 |
| C | 0x1d (bit 3) | **not applicable: part B is not built** | - |
| D | **0x115** (0x15 + bit 8, the guard off) | see below | E4 |

**Boot A: absent (0x11).**
- Runs:
  - `d3dprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 16 --pace 5000` (40/40);
  - the same at `--res 1024x768 --bpp 32` (40/40);
  - windowed on the 32 bpp desktop, `render --pace 5000` (42/42);
  - `render --full --tests prims,strip_bigst --pace 5000`, which must be all identical;
  - **the y-tie A/B:** `render --full --res 1024x768 --bpp 32 --tests
    iterexact,texpersp,tex2persp,tex2persp_fogv --pace 5000`. Record iterexact's two CRC32s
    (rgb, alpha) and each texpersp-family test's mismatch count. These quads are 2-triangle
    TRIANGLESTRIPs whose vertices share a y two by two - the common axis-aligned case, which the
    `prims` meshes avoid on purpose (no two vertices of a mesh share a y);
  - `perf --full --novsync --prim list|strip|fan --tex 0|1|2 --pace 5000`;
  - the census titles of G49 §8 boot A: UT2003 flyby, UT2004 botmatch, Halo `-timedemo`, Jedi
    Knight and MotS, SS2, CS:S `fsab_d2b`. Frames go into this folder.
- Proves E0: the off path is unchanged and the comparator is sound. Both copies of every A/B
  test take the old path here. The ring shows no 513/52 and no 513/51.

**Boot B: 0x15 (0x11 + bit 2).**
- Runs:
  - the same d3dprobe matrix (40/40, 42/42). d3dprobe's quads are 2-triangle TRIANGLESTRIPs
    (`quad_c`, `quad_t2`), so the default matrix already runs part A;
  - `--tests prims,strip_bigst`: strip_ab, strip_ab_tex, strip_ab_tex2, fan_ab, istrip_ab,
    ifan_ab, cull_prims, clipfan, prim_mix;
  - **the y-tie A/B**, the same line as boot A's. Boot B's iterexact CRC32s (rgb and alpha) and
    its texpersp, tex2persp and tex2persp_fogv mismatch counts must EQUAL boot A's - not merely
    pass: with bit 2 each quad's second triangle is a CONT, built from vertices the setup unit
    already holds, and its y sort may order the two tied vertices otherwise than the START that
    drew that triangle before;
  - `perf --prim list|strip|fan` against boot A;
  - the same titles. Compare Halo's timedemo frames at 30/60/90/120/180 s and UT2003's `avgfps`
    with boot A's, and JK/MotS frames by eye.
- Proves E1 (continuation in register mode: coverage, interpolation, no double PARMADJUST
  correction) and E2 (ping-pong for strips, none for fans, the CW/CCW mapping).
- Expected in the ring: 513/52 with d = 1, and 513/51 at the contexts that drew a strip or fan.

**Boot C: 0x1d (bit 3) - not applicable.** Part B is not built. `fast_arm` masks bit 3 out, so
0x1d would run exactly as 0x15 (513/33's c & ~b shows the unread bit).

**Boot D: 0x115 (0x15 + bit 8, the guard off).**
- Runs `strip_bigst` (|S/W| up to about 3,800), and UT2003 flyby frames compared with boot B's
  (terrain).
- Proves E4: whether the vendor's continuation WRAP bug exists on this silicon.
- Expected in the ring: 513/52 with d = 0.

**Afterwards:** delete the value (absent = 0x11, the default) and read it back absent. Then one
more clean boot. Its 513/33 line must show b = 0x11 and no 513/52.

## What each outcome means (from G49 §8)

- **E0 fails** (A/B differs with the bit off): the probe is wrong, not the HAL. Fix the probe.
  Nothing gets armed until A/B reads identical on the old path.
- **E1 fails on the default matrix** (2-triangle quads): register-mode continuation is not what
  the spec and packet 3 imply. Bit 2 stays off. A minimal probe separates "never continues" from
  "wrong vertex kept": one 2-triangle strip with its register stream logged.
- **The y-tie A/B differs** (an iterexact CRC32 or a texpersp-family mismatch count is not boot
  A's): a continued triangle with two vertices on one y is set up differently from the START
  that drew it on the old path. Bit 2 stays off until a minimal probe (one 2-triangle quad, its
  register stream logged, as for E1) shows why.
- **E1 coverage is right but colours drift on continued triangles only:** this is the double
  PARMADJUST correction. Continuation is unusable in register mode, so the bits stay off. Record it
  in `retro-3dfx/FINDINGS.md`.
- **E2 fails for strips only, or for fans only:** the ping-pong model is wrong for that family.
  The fallback is to arm it only with CULLMODE NONE.
- **E2's absolute check also fails on boot A:** the HAL's CW/CCW mapping is wrong everywhere. File
  it as a new P0 defect, independent of G49.
- **E4 is identical with the guard off:** the wrap bug does not exist here, at least for these
  values. After one more title check, the guard can go.
- **E4 differs:** keep the guard. It is on by default.
- **The perf gate:**
  - `perf --prim strip` microseconds per triangle should fall by about 50-70 % (G49 §9, an
    inferred model);
  - `perf --prim list` should not move;
  - a title gain is reported only against boot A on the same build.

## Limits that stay

- **What a recovered stall costs the CHIP is larger with bit 2.** The G01 guard is armed by
  `Diag\D3DSafe` bit 0 (absent = 0) and recovers only a stall while a Glide command FIFO is on.
  Its engine reset discards what the 31-entry PCI FIFO still held, and the driver counts those
  triangles as drawn, on today's path as on part A's. A continued triangle is one vertex, so
  more of them fit in 31 entries. Measured by proof 3 over its streams (not a bound - a smaller
  vertex fits more): one recovery cost the chip at most 3 triangles on today's path and at
  most 6 with bit 2. The driver itself loses one triangle per recovery on both paths.
- **The default does not change** until boots A, B and D pass and a title gains. That flip is a
  separate change, with its own boot.
