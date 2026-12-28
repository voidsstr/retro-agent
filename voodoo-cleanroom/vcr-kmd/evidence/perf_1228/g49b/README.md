# G49 part B on `.124`: `Diag\D3DFastSetup` bit 3 on silicon for the first time (clean-room lane, vcr-kmd D3D HAL)

**Status: ABANDONED by the user, 2026-12-28 12:08**, during boot A: Counter-Strike: Source (and
DOOM 3) on the V5 6000 were dropped as too slow to be worth it, so this lane stops. No 0x19
(bit 3) boot ran; part B is still NOT measured on silicon. The rule below was written at 10:53,
before the run, and is unchanged.

## The question

Does part B (bit 3, `VCR_FS_AUTOSTRIP`: INDEXEDTRIANGLELIST / INDEXEDTRIANGLELIST2 sent as strips
and fans on the setup unit) make Counter-Strike: Source's timedemo faster on the V5 6000, with the
same pixels? The census (`../../perf_1223/css_fs/`, 2026-12-25) found the timedemo is 94.7 %
INDEXEDTRIANGLELIST2 and put the vertex saving at 45.9 % at most (no S/W guard, no y-tie rule).
The HAL was 22 % of CS:S's 300 ms frame with 0x11 (66.7 ms), so even a large cut in the HAL's
register writes buys a few per cent of the frame, not tens.

## The build (one build, both arms)

`~/.retro-fleet/v5-builds/g49b_silicon_1228/` (MD5SUMS, `tree.patch`, `TREE.txt`):

| file | md5 | what |
|---|---|---|
| `vcrdd.dll` | `21f30df82377ff8bb63af5bac8663d22` | the census tree + part B, rebuilt |
| `vcrmp.sys` | `acded001a9557f87e8ff8891c2590913` | the box's own miniport, unchanged (absent `D3DFastSetup` = 0) |
| `vcrctl.exe` | `3bc5454b58461b38644e217d45c108df` | the box's own |
| `d3dprobe.exe` | `6bd5b7b45c3aefc25fec11a7cf492b98` | master 29c2329b (`d3dprobe.c` = 74720f36's: `ilist_ab`) |

How the tree was made and proven:
- **Base = the census build.** f1b3673f + the census `tree.patch` (8f116c66 + 0b15329a) rebuilds the
  box's `vcrdd.dll` f0ab04f8: same size, `cmp` differs only in the PE time stamp (137-139,
  115717-115719) and checksum (217-218).
- **Part B on top.** The delta 0b15329a -> 74720f36 on vcr-kmd `display/` and `include/` only
  (`git merge-file` per file). That range holds exactly six commits there: 0b63f390 (the 0x11
  default - in the DLL only comments and the `VCR_FS_DEFAULT` macro; the miniport, where it acts,
  is NOT taken), b445368a (the DP2 walker's IMM-pad bound, a fix), a7fc9a64 + 25ef03f7 (part A,
  bit 2, default off), 077100ab + 74720f36 (part B). One conflict, in `vcr_ioctl.h`'s comment and
  macro block, resolved to part B's lines without G47's `D3DCmdFifo` text and macros.
- **No G47.** For every file, the lines this tree differs from 74720f36 by are exactly the lines the
  census tree differs from 0b15329a by (the G47 command FIFO hunks, which the census proved are the
  only ones), compared line for line with the hunk positions stripped - plus ONE edit: `strip_a()`
  and `strip_b()` refuse `pd->cf.on || pd->cf.armed`, fields G47 adds. With no G47 there is no
  command FIFO, so the two conditions are dropped; on master's tree they are false on `.124`
  (`D3DCmdFifo` absent), so the code path is the same.
- **The miniport stays acded001**, so the box's default (`D3DFastSetup` absent = 0) does not move;
  both arms write the word explicitly.

## The arms

Four clean `safe-reboot.py` boots on that build, interleaved: **A** 0x11, **B** 0x19, **A2** 0x11,
**B2** 0x19 (0x11 = the 12-23 default, packed colour + TMU1's W; 0x19 = 0x11 + bit 3). The first
boot is the deploy's own reboot, with 0x11 written before it. Each boot:
1. `vcrctl info` must read the word written, and the installed `vcrdd.dll` must be 21f30df8;
2. `d3dprobe_run.py render --pace 5000` (the default set) and
   `render --tests prims,strip_bigst --pace 5000`;
3. CS:S `fsab_d2b` (800x600x32@120): one warm-up play (two GDI frames at 80 s) and three timed;
4. the ring, with `hl2.exe` gone;
5. UT2003's flyby (DM-Antalus, `-benchmark`, closed from the console), its `avgfps-*.log`, the
   ring again.

`scripts/fleet/boxbusy.py` must say idle before the run, before the deploy and before every
reboot, probe, play and flyby; a busy box stops the run where it is (the hold is released and the
box put back as far as that can be done without disturbing whoever is on it).

## The decision rule (fixed before the first play)

**V - the run is valid** only if all of these hold; otherwise no verdict on speed:
- every boot latched its own word and ran 21f30df8;
- every timed CS:S play drew the same work: 10,409 DrawPrimitives2 and 4,258,457 triangles
  (513 what 2), as in every 12-23/12-25 play;
- drift: A2's median timed fps is within 1.0 % of A's, and B2's within 1.0 % of B's.

**P - pixels.** Part B fails on pixels if any of these fails:
- the default render set passes **42/42** in all four boots;
- `prims,strip_bigst` passes in all four boots (A/B tests identical), and in B and B2
  `ilist_ab`'s y-tie frame is exact (`crc_a == crc_b`) and its copy B CRC equals boot A's;
- the CS:S warm-up frames are textured and look like A's (looked at, not scored).

**R - the ring.** In B and B2: 513/54 `armed: D3DFastSetup bit 3` with d = 1, and 513/53 for the
CS:S contexts with fewer vertices than 3 x triangles. In A and A2: no 513/53 or 513/54.

**S - speed on CS:S** (fps = frames / seconds from the engine's own line, finer than its
two-decimal fps):
- **GAIN** if every B/B2 timed play (6) is above every A/A2 timed play (6) AND the B-arm median is
  at least **+1.0 %** over the A-arm median;
- **REGRESSION** if the B-arm median is more than 1.0 % below the A-arm median;
- otherwise **NO MEASURABLE GAIN** (the 12-23 runs spread 0.7 % inside one arm).

**U - UT2003 flyby** (avgfps, two runs per arm): reported. It is a gate only for regression: if both
B runs are more than 2 % below both A runs, part B does not pass.

**Verdict:** part B **passes on silicon** if V, P, R hold, S says GAIN and U shows no regression.
It is NOT made the default here either way: `D3DFastSetup` is removed at the end, and a default
flip is a separate change with its own boot. P failing = bit 3 stays off and the failure is the
finding. S saying NO MEASURABLE GAIN with P passing = bit 3 is correct on this silicon and not worth
a default on this title.

## The box afterwards

`D3DFastSetup` deleted (`reg delete /v`, read back absent), then the census pair (`vcrdd.dll`
f0ab04f8, `vcrmp.sys` acded001) re-installed with `deploy_box.py` and its md5s read back from the
box.

## Results (incomplete: abandoned in boot A)

`run/run.log`, `run/summary.json`, `run/boot_A/`. Run 11:54-12:08 (the dev host had crashed at
11:23 and come back at 11:49 before the run; `.124` was not touched by then).
- **Deploy:** `deploy_box.py install` (DRVUPDATE + safe-reboot) with `D3DFastSetup` = 0x11 written
  first. The box came back on vcrdd.dll 21f30df8 / vcrmp.sys acded001, latched word **0x11** (17).
- **d3dprobe, boot A (bit 3 off, so part B not exercised):** default render set **42/42**;
  `prims,strip_bigst` **38/38**, `ilist_ab`'s y-tie frame crc_a = crc_b = `7a8fae85` (both copies on
  today's path - the reference copy B's CRC for a bit-3 boot).
- **CS:S `fsab_d2b`, 0x11:** warm-up 4.39 fps (220 frames / 50.166 s = 4.385), timed play 1
  4.45 fps (220 / 49.488 = 4.446). The 12-23 0x11 arm read 4.43-4.47 on the old DLL, so this build
  with bit 3 off is in that range. Timed plays 2 and 3 and boots B, A2, B2 never ran.
- **Stopped** at 12:08 between plays (the runner killed by its PID; no `hl2.exe` was running -
  PROCLIST read none). No verdict: the rule's V, P (for bit 3), R, S and U all need a 0x19 boot.

## Afterwards

`D3DFastSetup` removed by hand (`reg delete /v ... /f`; `reg query` then: value not found), and the
census pair re-installed from the same build tree with its vcrdd.dll swapped back to f0ab04f8
(`deploy_box.py install`, `run/restore_install.log`). The final state read back from the box is in
the last section.

## The box's final state (read back 2026-12-28 ~12:15)

- `vcrdd.dll` **f0ab04f8** (146,511 B) and `vcrmp.sys` **acded001** (138,035 B): the census pair, as found.
- `Diag\D3DFastSetup` **absent** (`reg query /v`: not found); `vcrctl info` `d3d_fastsetup` **0**.
- Restore boot clean: `BootAttempts` 0, `LastDecline` 0, desktop 1280x1024x32@85;
  `OpenGLDrivers\3dfx` DLL `retroicd.dll` as before. Deploy hold released; boxbusy: idle.
- Two clean reboots in all, both via `deploy_box.py` -> `safe-reboot.py`.
- The part B build stays archived in `~/.retro-fleet/v5-builds/g49b_silicon_1228/` (not deployed).
