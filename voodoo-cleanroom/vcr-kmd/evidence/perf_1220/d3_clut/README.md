# On our stack the monitor gets DOOM 3's own gamma, exactly (queue H1 part b, 2026-12-20)

**Stack:** clean-room lane, all ours. ICD `retroicd.dll` 0.1.100 (`GL_VERSION 1.2 Mesa 6.2.2
[voodoo-cleanroom 0.1.100]`), our h5 `glide3x.dll`, vcr-kmd. The modules were read from the running
`DOOM3.exe` (`tasklist /m`): `3dfxspl3.dll gdi32.dll glide3x.dll opengl32.dll retroicd.dll`. The
board is the V5 6000 on `.124`, 4-chip SLI, `Diag\ClutRead` armed (`vcrctl info` flags `0xAF90`).

**Question.** Does the gamma DOOM 3 asks for reach what the monitor shows? Its `r_gamma` and
`r_brightness` build a ramp that the engine hands to Windows (GDI). An engine screenshot, or
`fbshot` without `--clut`, reads the frame BEFORE the colour table (CLUT) the DAC uses, so neither
can answer it.

**Method.** `d3_clut_run.py` starts DOOM 3 the way `v56k_bench` does (the campaign's own tree, the
`config.spec` marker, `image_useNormalCompression 1`). There is no timedemo, so the game sits at its
main menu at 1024x768x32, fullscreen. After a 40 s settle the script reads:
- the CLUT itself (`vcrctl clut`, both banks: entries 0-15, 120-135 and 248-255 of each);
- two `fbshot --clut` captures;
- DOOM 3's `qconsole.log`.

The game is then closed with WM_CLOSE (taskkill without `/f`), which id Tech 4 turns into a clean
quit.

| run | DOOM 3 cvars | CLUT bank 0 (the overlay's, `tc_clut_bank 0`) | bank 1 | `tc_clut_kind` |
|---|---|---|---|---|
| `d3menu_0100/` | defaults (`r_gamma 1`, `r_brightness 1`) | identity (`not_identity 0`) | identity | `identity`, exact |
| `d3menu_0100_g16/` | `r_gamma 1.6`, `r_brightness 1.3` | a ramp: entry 1 = `08`, 128 = `c3`, 248-255 = `ff` | identity | `ramp`, exact |

**Every one of the 40 bank-0 entries read in the second run equals id Tech 4's own
`R_SetColorMappings` ramp.** That is `j = min(255, (int)(i * r_brightness))`, then
`0xffff * pow(j/255, 1/r_gamma) + 0.5`, high byte. The cvars are single-precision floats, so
`10 * 1.3f` truncates to 12, not 13. Computing that in double precision is what made two of the
entries look one step off before the float model was used.

The frames agree. `fbshot_2.png` of the second run is visibly brighter, with lifted shadows and
the grid and the planet's night side showing, and its colours are right. The first run's frame is
the menu as the game ships it.

**Answer.** The queue asked whether the ICD's default 1.3 ramp (`fxapi.c` loads it with
`grLoadGammaTable` at context creation; `FX_GAMMA` overrides it) reaches the monitor in DOOM 3, or
whether DOOM 3's GDI ramp wins. **DOOM 3's ramp wins, as it should.** id Tech 4 sets its gamma
through `SetDeviceGammaRamp` at renderer start, even at its defaults. vcr-kmd puts that ramp into
the bank the overlay is scanned out through, after the ICD's.
- At DOOM 3's defaults the monitor gets the identity ramp the game asks for, not 1.3. That is the
  same picture any other card shows the game.
- Any gamma or brightness the player sets reaches the monitor exactly as the engine computes it.
- Nothing in the ICD or the driver is missing here. The ICD's 1.3 is for a game that sets no ramp
  of its own; that case was NOT measured in this run.

The horizontal dark lines in the frames are the read spanning 53-59 flips of a moving menu. That
is the documented `fbshot` limit for a moving scene, not a rendering fault.

Files per run: `run.json` (the CLUT reads, both fbshot JSONs, modules, timings), `fbshot_{1,2}.png`,
`qconsole.log` (DOOM 3's own log, no key material), `ring.tsv` (the vcr-kmd flight recorder).
