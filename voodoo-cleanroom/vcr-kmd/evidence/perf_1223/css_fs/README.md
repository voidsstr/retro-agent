# Diag\D3DFastSetup 0x11 on Counter-Strike: Source's timedemo (`.124`, vcr-kmd D3D HAL, clean-room lane)

**Status: RUN 2026-12-23 19:23-20:10 on `.124`. 0x11 is 5.2 % faster on CS:S, with the same
pixels on the exactness set.** With System Shock 2's +1.8 % (2026-12-08), that is the multi-game
check 0x11 waited on before it could be a default.

## Results

The timedemo `fsab_d2b` (de_dust2, six bots, 220 frames), 800x600x32, three clean boots, three
timed plays each after a warm-up (`chain.log`, `summary.json`):

| boot | D3DFastSetup | timed fps | median |
|---|---|---|---|
| A | absent | 4.24, 4.25, 4.25 | 4.25 |
| B | 0x11 | 4.43, 4.47, 4.47 | **4.47** |
| A2 | absent | 4.25, 4.25, 4.27 | 4.25 |

- **B is 5.2 % faster** (4.47 against 4.25), and every B run is above every A and A2 run (B's
  lowest 4.43, A's highest 4.27). A2 equals A, so the box did not drift between boots.
- **The work is identical:** every one of the twelve plays drew 4,258,457 triangles in 10,409
  DrawPrimitives2 calls (513 what 2 in each boot's ring).
- **Setup words per triangle:** 37.55 absent, 28.03 with 0x11 (159,919,632 and 119,348,388 for the
  play; 513 what 35), 25.4 % fewer.
- **The driver's profile** (`boot_*/prof_*.txt`, complete 256-frame windows, 1.954 GHz). A2 and B
  had identical windows (1,024 frames, 12,357 triangles a frame), so they compare directly:

  | | A2 (absent) | B (0x11) |
  |---|---|---|
  | frame | 314.6 ms | 299.6 ms |
  | HAL (d3d) | 75.8 ms | 66.7 ms |
  | HAL per triangle | 6.13 us | 5.40 us |
  | FIFO room waits | 10.73 ms | 6.50 ms |
  | status reads per triangle | 3.78 | 3.26 |

  A's windows (which include the recording match) read 6.15 us a triangle, the same as A2.
  These windows also hold the map loads, so their frame time is longer than the timedemo's.
- **Pixels:** d3dprobe's exactness set (`iterexact,texpersp,tex2persp,tex2persp_fogv`, 12 checks)
  passed in A and B, and every field of the two results is identical (`boot_A/d3dprobe_exact.txt`,
  `boot_B/d3dprobe_exact.txt`).
- **No timedemo frames were captured:** `css_td.py` takes them 200 s after the launch by default,
  and a play ends about 120 s after it (it renders from about 68 s). The census run below takes
  them at 80 s.
- **What 0x11 does not touch:** about 233 ms of the 300 ms frame is outside our HAL: Source itself
  and the Direct3D 9 runtime, which does the vertex processing in software on the Athlon XP (the
  card has no T&L). That time is not broken down yet. The HAL's share fell from 24 % to 22 %.

**Next:** make 0x11 the default when `D3DFastSetup` is absent (an explicit 0 keeps it off), in
the next display-driver build, measured with this timedemo again. *Built 2026-12-23 in the
miniport, not the display DLL: a vcrmp.sys from then on reads an absent value as `VCR_FS_DEFAULT`
= 0x11 (`../../../include/vcr_ioctl.h`); host-tested, NOT yet on `.124`. So "absent" in the table
above means 0 only on the vcrmp.sys these boots ran on (`boot_*/vcrctl_info.json`).*

**The question.** Does `D3DFastSetup` 0x11 (the vertex colour as one packed sARGB write, and TMU1
taking W from W0; the FIFO credit stays off) make a bus-bound Direct3D title faster, with the same
pictures? 0x11 was pixel-exact on silicon on 2026-12-08 and gave System Shock 2 +1.8 % with 26 %
fewer setup words (`../../fastsetup_boots`). SS2 draws about 1,000 triangles a frame and its frame
is the chip's. Counter-Strike: Source draws 13,000-19,000, at 37.8 setup words and about 6.2 us
of HAL time per triangle (`../css_v5`, run 7), so the transport is most of its HAL time. This is
the multi-game check 0x11 waits on before it can be a default.

**How** (`css_fs_ab.py`, which drives `css_td.py`):
- A timedemo, not a match: `css_td.py record` records one de_dust2 match with six bots, watched
  in-eye as a spectator (`fsab_d2b.dem`, 75 s). `css_td.py play` runs `+timedemoquit fsab_d2b`,
  which renders every recorded frame as fast as it can and quits. The engine's own line
  (`N frames S seconds F fps V fps variability`, read from `-condebug`'s console.log) is the
  result.
- Three clean `safe-reboot.py` boots, because Diag is read at boot: **A** (absent), **B** (0x11),
  **A2** (absent again, the drift check). Each boot: a warm-up play with two GDI frames (not
  timed), then three timed plays. *Since 2026-12-23 `css_fs_ab.py` writes A and A2 as an explicit
  REG_DWORD 0: on a vcrmp.sys from then on an absent value is 0x11, B's word, and boot A would stop
  at its own check of the word `vcrctl info` reads back. Its read-back also accepts a 0 now (it read
  one as -1).*
- A and B also run `d3dprobe render --tests iterexact,texpersp,tex2persp,tex2persp_fogv`
  (windowed): the pixel-exactness set of 2026-12-08, on today's build.
- After each boot's plays, with `hl2.exe` gone, the flight recorder is read: the driver's `prof`
  lines (HAL time per frame, FIFO room, status reads) and `513 what 35` (setup words per
  triangle), in `boot_*/prof_*.txt`.
- The value is written with `REGWRITE` and read back, and removed with `reg delete /v` (never
  `REGDELETE` on `Services\vcrmp\Diag`) and read back absent. The script's `finally` removes it
  whatever happens, and releases its deploy hold.
  If `.124` does not answer at that moment, it keeps trying for 20 minutes and then says, loudly,
  that the value may still be set and how to remove it.

## Then: G49's census on the same timedemo (`census_run.py`; RUN 2026-12-25 19:41-19:58 on `.124`, `census/` - results first, the method after them)

**Result (2026-12-25).** Counter-Strike: Source's timedemo is **94.7 % indexed triangle lists**
(INDEXEDTRIANGLELIST2), and the planner would send **45.9 % fewer vertices** - 12,775,371 to
6,915,787 for the play, an upper bound. The census costs nothing measurable: the two timed plays ran
4.22 and 4.27 fps against arm A/A2's 4.25, with the same work.

**The build** (`~/.retro-fleet/v5-builds/census_g49_1225/`, MD5SUMS, `tree.patch`, `TREE.txt`). The
12-23 tree (`kmd_f1b3`) was in a scratchpad and is gone, so it was rebuilt as f1b3673f plus
`git apply --3way` of the handle-table fix 8f116c66 and the census commit 0b15329a. Only
vcr-kmd's `display/` and `include/` changed: `vcrdd_d3d.c`, `vcr_htab.h`, `vcr_3dstrip.h`,
`vcr_events.h` and `vcr_ioctl.h`. How it was checked:
- **The base is the deployed build.** f1b3673f + 8f116c66 alone rebuilds the box's `vcrdd.dll`
  52818d76 and `vcrmp.sys` acded001. The files are the same size, and `cmp` finds them identical
  except the PE time stamp (bytes 137-139, and 110085-110087 in the DLL's export directory) and
  the PE checksum (217-218).
- **Nothing of G47 came in.** For `vcrdd_d3d.c`, `vcr_events.h` and `vcr_ioctl.h`, the rebuilt
  file differs from 0b15329a's in exactly the hunks between f1b3673f and 8f116c66^, line numbers
  aside. Those hunks are G47's command FIFO and its event text. The two new headers are the
  commits' own.
- **The emitters are the deployed build's.** `vcrdd_3d.o` 9cedfa1d is byte-identical between the
  census build and the f1b3673f + 8f116c66 build.
- **What was installed.** The census `vcrdd.dll` is f0ab04f8 (146,511 B). The tree's own
  `vcrmp.sys` and `vcrctl.exe` differ from the box's copies only in the time stamp and checksum
  bytes, so the box's own files (acded001, vcrctl 3bc5454b) went into `out/`. Only the DLL
  changed: the miniport the box ran stayed byte for byte, and it reads an absent `D3DFastSetup`
  as 0, as on the A/B chain's boots. A vcrmp.sys from the 0x11-default commit (0b63f390) was not
  used. It would have moved the box's default stream and made the comparison arm B.

**The run** (`census/run.log`, `summary.json`). boxbusy said idle and census_run took its own hold.
It kept the old pair as `C:\vcr\htab\vcrdd_52818d76.dll` and `vcrmp_acded001.sys`, ran
deploy_box.py (DRVUPDATE + safe-reboot; back, LastDecline 0) and checked both md5s. The latched
word was **0**, so the plays compare with arm **A/A2 (4.25)**.

| play | fps | A / A2 (12-23) |
|---|---|---|
| warm-up (not timed) | 4.17 | 4.26 / 4.24 |
| t1 | 4.22 | A 4.24-4.25, A2 4.25-4.27 |
| t2 | 4.27 | |

- **The timed plays match the arm** (mean 4.245 against 4.25), so the census build stays
  installed. The warm-up ran 2 % low (0.08 fps); both timed plays are back in A's range. Each of
  the three plays drew 10,409 DrawPrimitives2 and 4,258,457 triangles, with 159,919,632 setup
  words (513 what 35, `D3DFastSetup 0`), exactly arm A's. GDI frame `td_census_warm_01.png` is
  textured.
- **d3dprobe.** census_run's own d3dprobe step failed: the worktree had no `out/d3dprobe.exe`
  (rc 1, traceback in `d3dprobe_render.txt`; the ring it read then was the CS:S one again).
  After `make out/d3dprobe.exe` (c0fef759), the step was run alone under its own hold
  (`census/probe_rerun/`): the default render set passed **42/42**.

**What each drawing family drew** (513 what 45-50, `census_css.txt`; the same at every play's end):

| family | commands | triangles |
|---|---|---|
| INDEXEDTRIANGLELIST2 | 75,037 | 4,032,756 (94.7 %) |
| TRIANGLEFAN_IMM | 148,116 | 225,701 (5.3 %) |

- **Part A** (strips and fans): the fans' 225,701 triangles would go as 521,933 vertices instead of
  677,103 (-22.9 %), with 148,116 primitives and 296,232 sSetupMode writes.
- **Part B** (autostripped indexed lists): 1,180,549 STARTs and **2,852,207 continuations**, so
  70.7 % of the list triangles share the setup unit's edge. That is 6,393,854 vertices instead of
  12,098,268, with 913,132 mode writes and 0 culling starts.
- **No refusals** (no what 48 line: parts A and B refused nothing).
- **State sends** (G53): 10,225 first in a DP2 call, and 25,651 again in the middle of one.
- **Two upper bounds.** The census has no S/W guard. It also predates part B's y-tie rule
  (74720f36), which makes some continuations STARTs. So 6,915,787 is the most the parts can save.
  What part B actually wins on this title is measured by its bit 3 on silicon.
- **d3dprobe's default set** drew 19 TRIANGLESTRIP commands (38 triangles: 114 vertices, 76 by
  part A).

### The census method (as armed 2026-12-23)

(The 12-23 history: armed 19:13. The first attempt refused at 20:11 on a status check of its own,
before changing anything (`census/attempt1/`). Re-armed behind the NV10 S6a step, it was stopped at
20:31 because a person was using `.124`: it deploys a display driver and restarts the box.)

G49's census (`../../../docs/d3d-plan.md` G49; 513 what 45-50) counts, per Direct3D context,
what each drawing family drew and what the strip and fan planner would send if it were built -
run in shadow, so no register write changes. `census_run.py` starts when `css_fs_ab.py` has
ended and:

- refuses, before it holds or deploys anything, if a person or another job is using `.124`
  (added 2026-12-23 after the stop at 20:31): `scripts/fleet/boxbusy.py 192.168.1.124` must say
  idle (exit 0). Busy (1) and "could not ask" (2) both refuse; when unsure, the box is busy. With
  `--wait`, once `css_fs_ab.py` and the S6a step have ended, it waits up to `--idle-wait` (default
  43200 s) for two idle looks in a row, `--idle-every` (default 180 s) apart, and is not run if they
  do not come. A job that starts during that wait is waited for again. `tests/python/test_boxbusy.py`
  pins the order: boxbusy first, then the hold;
- looks again, one `boxbusy.py` look each, right before the deploy (`DRVUPDATE` and a
  safe-reboot), before each of the three plays and before `d3dprobe` (added after the review on
  2026-12-23: a person who sits down during the run must not be rebooted under). When the box is
  not free, the run stops there and does nothing more on the box, and its hold is released.
  `css_td.py` `record` and `play` also refuse to launch while an `hl2.exe` already runs, so
  nothing is typed into a person's CS:S and nothing closes it. Before this, `play` closed every
  `hl2.exe` it saw at its bound;
- refuses if another job holds `.124`, if `fsab_d2b.dem` is not on the box, if
  `D3DFastSetup` is still set, or if this folder's `summary.json` (the chain's arms) cannot be read;
- keeps the box's current `vcrdd.dll` (52818d76: f1b3673f + the handle-table fix) and
  `vcrmp.sys` on the box, as `C:\vcr\htab\vcrdd_<md5>.dll` and `vcrmp_<md5>.sys`, and on the host;
- installs the census build with `tools/deploy_box.py install` from the tree that built it -
  the DEPLOYED source (f1b3673f + the handle-table fix) plus the census commit's four source
  files, so nothing of master's default-off command FIFO (G47) reaches the box; its emitters'
  code (`vcrdd_3d.o`) is byte-identical to the deployed build's;
- checks both installed files' md5 against the tree's, then reads the `D3DFastSetup` word the
  miniport latched (`vcrctl info`) and picks the chain's arm that ran it: 0 -> A and A2 (4.25 fps),
  0x11 -> B (4.47). Any other word stops it before the plays;
- plays the timedemo once to warm up and twice timed, reads the flight recorder, runs
  `d3dprobe render` (the default set) and reads it again (`census/`).

The census build stays installed afterwards if its timed plays match that arm. The census changes
nothing the chip receives, but `deploy_box.py` installs the tree's `vcrmp.sys` with the DLL, and
a tree from 2026-12-23 on carries the 0x11 default: deployed from it, the box's default Direct3D
stream changes too, which is why the arm follows the latched word and never defaults to A.
`census/summary.json` records the word, the arm and both drivers' md5 before and after. The
rollback is the kept pair (`deploy_box.py` from the tree that built it), or `D3DFastSetup` =
REG_DWORD 0 for the transport alone.
