# Diag\D3DFastSetup 0x11 on Counter-Strike: Source's timedemo (`.124`, vcr-kmd D3D HAL, clean-room lane)

**Status: armed 2026-12-23 17:02, not yet run.** It starts when the ICD 0.1.106 PGO step
(`../icd0106pgo`, in the q2once worktree's queue) has ended, about 19:25, and takes about 1.5 h.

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
  timed), then three timed plays.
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

## Then: G49's census on the same timedemo (`census_run.py`, armed 2026-12-23 19:13, not yet run)

G49's census (`../../../docs/d3d-plan.md` G49; 513 what 45-50) counts, per Direct3D context,
what each drawing family drew and what the strip and fan planner would send if it were built -
run in shadow, so no register write changes. `census_run.py` starts when `css_fs_ab.py` has
ended and:

- refuses if another job holds `.124`, if `fsab_d2b.dem` is not on the box, or if
  `D3DFastSetup` is still set (its plays are compared with the chain's absent arm);
- keeps the box's current `vcrdd.dll` (52818d76: f1b3673f + the handle-table fix) on the box,
  as `C:\vcr\htab\vcrdd_<md5>.dll`, and on the host;
- installs the census build with `tools/deploy_box.py install` from the tree that built it -
  the DEPLOYED source (f1b3673f + the handle-table fix) plus the census commit's four source
  files, so nothing of master's default-off command FIFO (G47) reaches the box; its emitters'
  code (`vcrdd_3d.o`) is byte-identical to the deployed build's;
- plays the timedemo once to warm up and twice timed, reads the flight recorder, runs
  `d3dprobe render` (the default set) and reads it again (`census/`).

The census build stays installed afterwards if its timed plays match the chain's absent arm:
it changes nothing the chip receives. The rollback is the kept DLL.
