# The inverted colours on `.124` (V5 6000) - investigation, 2026-12-14

Clean-room lane (vcr-kmd + our h5 Glide + ICD 0.1.86). `.124` was **powered off** for the whole
investigation: everything here comes from source, ring dumps and the transcript. Nothing below
has run on the card yet.

## The reports

- **2026-12-05 04:28Z** (user, to the session): "quake 3 the colors are all inverted and its slow".
  The slowness was the CPU's lost overclock (fixed by the user). The colours were never
  root-caused.
- **2026-12-05 19:14Z / 19:59Z** - the session told the user the colours were "fixed" from an
  engine screenshot and `vcrctl fbshot --probe`. **That was wrong**: neither capture can see a
  colour fault after memory (the CLUT the DAC uses). Withdrawn in
  `../lan_20261205/NOTES.md`.
- **2026-12-11** (user, retro chat ON `.124`, `chat_1211/prompt-1797023699.txt`): "when running
  quake 3 the spash screen's colors are all mixed up". The local chat model's answer
  (`chat_1211/response-*.txt`) changed nothing. Its two findings are wrong:
  - "half-installed driver": `deploy_box.py install` put in both halves on 12-08, and the
    kernel half is provably the one running. The boots after it (B, D1', D2' in
    `../fastsetup_boots/`) acted on `Diag\D3DFastSetup`, which only that miniport reads and
    hands to the display DLL. The copies in `C:\vcr` are the deploy's staging files.
  - "SLI is off": SLI is only on while a Glide game runs; `sli_chips 0` is the idle reading.
- **2026-12-14** (user): "last i checked the colors were all inverted in the game".

The user has never described the picture: a photographic negative, false colours, or stripes.
See the questions at the end.

## Most likely cause (R1) - every code link confirmed, one XP step inferred

1. **Trigger.** The saved desktop became **1024x768** on 12-04/05; at the LAN party it was
   1280x1024@85. FLEETRES hands a 4:3 CRT the largest 4:3 mode not above the saved desktop:
   1024x768 itself (`provisioning/fleetres/fleetres.c` ~851-876).
2. **Our h5 Glide's "DDraw communication hack"** (`glide3x/h5/minihwc/win_mode.c` setVideoMode)
   asks DirectDraw for **8 bpp** whenever Glide's width and height equal the saved desktop's.
   The rings show it for every 1024x768 Quake III session:
   - the user's own session before the 12-05 report: `../ss2_1204/ring_q3_user_2320.tsv`
     seq 24784-24886 and 25623-25725: "DirectDraw exclusive 1", "mode 52: 1024x768x8@100",
     "SLI/AA on";
   - the 12-05 lan_check: `../ss2_1204/ring_q3_lancheck_2331.tsv` seq 26033-26037, 26461-26465;
   - the afternoon "recheck": `../lan_20261205/ss2/ring_afterq3.tsv` seq 330, 758, 1186.

   Under the LAN-like setup (12-04 noon, desktop 1280x1024) Glide ran 1280x960x16/x32 with no
   8 bpp.
3. **The overlay and the 8 bpp palette share colour-table bank 0.**
   - The Glide overlay reads bank 0, not bypassed (minihwc.c hwcInitVideoOverlaySurface). With
     AA off the desktop surface is off, so the overlay alone is on screen.
   - vcr-kmd puts every 8 bpp palette in chip 0's entries 0-255: `display/vcrdd.c`
     VcrDdLoadPalette (load_palette before this change), then IOCTL_VIDEO_SET_COLOR_REGISTERS,
     then `miniport/vcrmp_hw.c` VcrHwSetClut.
   - In SLI the slaves take the master's DAC writes through init-register snooping
     (`miniport/vcrmp_sli.c`).
   - **3dfx's own NT display driver drops exactly this write while Glide holds the board**
     (`GLIDE_EXCLUSION` in PALETTE.C DrvSetPalette/HWSetPalette). vcr-kmd's DrvSetPalette had no
     owner check, although every 2D, DirectDraw, D3D and pointer path does have one.
4. **GDI takes ioquake3's gamma ramp at 8 bpp without our hook.** ioquake3 1.36 sets an
   overbright ramp with GDI SetDeviceGammaRamp (SDL 1.2). The ring shows XP accepted and
   stored it on the 8 bpp PDEV:
   - identity before the session (seq 25548);
   - the 2x ramp pushed into the next 32 bpp PDEV 2-3 ms after DrvEnableSurface (seq 24926;
     afterq3 seq 468/896), and 41 ms after it at seq 25765;
   - yet "gamma ramp refused" never appears, so XP never called our hook there.

   Microsoft calls the gamma capability optional in palettized 8 bpp mode. GDI's way to apply
   a ramp there is the palette, through **DrvSetPalette**. That call is the inferred step: it
   logs at TRACE, and `.124` runs LogLevel 2. A palette realization during the session would do
   the same.
5. **What that does to the picture.** At 15-32 bpp the CLUT is a per-channel lookup, so the
   overlay's red goes through entry[r].red, green through entry[g].green and blue through
   entry[b].blue of a 3-3-2 palette plus Windows' 20 reserved colours:
   - red becomes an 8-step staircase, green a period-32 sawtooth, blue a period-4 sawtooth;
   - a brown wall 6b4a2b comes out 6d48ff (violet-blue);
   - near-black 050505 comes out 800080 (dark magenta), so shadows turn colourful;
   - near-white comes out pure green.

   Pinned in `tests/native/test_vcr_kmd_palguard.c`.
6. **Why no capture saw it.** These all read memory BEFORE the table:
   - the engine screenshot;
   - ddglide's LFB grabs;
   - GDI SCREENSHOT;
   - `fbshot`, which decoded 15-32 bpp raw until today, while `--probe` reads no CLUT at all.

**Predictions:**
- Colours are wrong whenever Glide's resolution equals the saved desktop's.
- They are right at 1280x960 under a 1280x1024 desktop (the LAN), and in the user's
  1600x1200x32 segment on 12-05 (seq 25224-25328: the ramp reached our hook live).
- System Shock 2 through ddglide is not affected at a 1024x768 desktop: it renders 1280x960 and
  sets gamma with grLoadGammaTable.
- The **3dfx logo** plays in ioquake3's first Glide open (SDL's 320x200 probe, a 16/32 bpp PDEV),
  so R1 predicts it CORRECT. If the 12-11 "splash screen" was the 3dfx logo, a second, unexplained
  fault exists. If it was the id Software intro, it fits R1.

## Refuted (adversarial verification, `investigation.json`)

| id | hypothesis | why not |
|---|---|---|
| R2 | a scan-out fault at 1024x768@100 in 4-chip analog SLI (the September "correct in memory, wrong on screen" class) | nothing mode-specific in vcr-kmd's SLI setup; the ICS307 word at 1024x768@100 is exact; every 1024x768@100 session on record was also 8 bpp; the September fault was the vintage lane on .191. hw step A3 still tests it |
| R3 | the vendor splash plugin draws the logo wrong under MesaFX's ABGR open | 3dfxspl3 packs its colour per format, ABGR included; it calls no grLfb*; unchanged since the LAN |
| R4 | the same trigger, but XP only stores the ramp (a dark picture, right hues) | the user said "inverted" three times, never "dark". It IS the expected picture with the kernel guard alone, without the Glide change |
| R5 | slave CLUTs out of step in SLI (banded colours) | slaves snoop the master's DAC writes; Glide reloads bank 0 after every SLI enable; 272 snapshots agree |
| R6 | a CLUT loaded with the address-invert bit clear (a true negative) | miscInit1 bit 0 set on every chip before every load; the code dates from 09-26, before the good LAN |

## The fixes (built and tested on the host, NOT on silicon)

- **vcr-kmd `Diag\PalGuard`** (`include/vcr_palguard.h`; default OFF, read at every mode change):
  - DrvSetPalette takes the colours into the PDEV but writes no hardware while a Glide program
    owns the chip.
  - The owner's release and DrvAssertMode(TRUE) load the palette again.
  - Either way, one INFO line 509 (d = 3) per owner says a palette write came under a Glide
    owner, and whether it was `held` or `WRITTEN`. That is how LogLevel 2 tells this fault
    from another.
- **Our h5 Glide, fork branch `retro3dfx-samemode` (104fa84):**
  - The same-mode hack asks for a TRUECOLOUR depth the desktop is not at: Glide's own, else
    the other of 16/32. 8 bpp is now only the last resort.
  - The PDEV then takes ioquake3's ramp through our gamma hook, as at any other resolution.
  - `FX_GLIDE_SAMEMODE_BPP=8` restores 3dfx's behaviour for an A/B.
  - Not merged into `glide-devel-sezero` until it has run on the card.
- **`vcrctl fbshot`:** 15-32 bpp now go through the layer's CLUT bank (`tc_clut_kind` identity /
  ramp / palette). The picture is exact only at 24/32 bpp through a point-sampled layer
  (`tc_clut_exact`); the kind is always exact. An unread table is reported
  `"colours":"UNVERIFIED ..."` in the JSON. It needs `Diag\ClutRead = 1` at boot.
  - While the overlay is on, the table is read only with `--clut`. A read that lands inside one
    of Glide's user-mode gamma loads can put that write into another entry of the live table.
    Glide loads gamma at open, at a gamma change, at vid_restart and at close, so read during
    steady play.

**The guard alone leaves Quake III darker (R4); the Glide change is what restores overbright.**
The Glide change covers our h5 Glide (Voodoo 4/5) only. The guard is the safety net for every
other Glide:
- the vendor's glide2x/glide3x keep the 8 bpp hack;
- so do our own h3 builds for a Banshee/Voodoo 3 (`glide3x/h3` and `glide2x/h3` win_mode.c ask for
  8 bpp when the CURRENT desktop is 16 bpp at Glide's resolution), for which the guard is the
  only protection. That cannot happen on `.124`, a V5 6000.

**Stop-gap with no code:** set `.124`'s saved desktop back to 1280x1024x32@85 (the LAN state).
FLEETRES then hands out 1280x960 and the hack does not fire. Any 4:3 desktop (1024x768, 1152x864,
1280x960) does not help, because FLEETRES then hands out the desktop's own mode.

## Hardware plan (when `.124` is on; the user at the CRT)

Ground rules: one game at a time, no AA, quit from the menu, at least 5 s between mode switches,
and only modes the CPD-G200 has already shown.

0. **Preflight:** protocol PING; HWPROFILE (about 2004 MHz); LICSTATUS; DISPLAYCFG get / GAMERES;
   the Diag key as found.
1. **A1, as found:**
   - Staged Quake III shortcut. The user reports the 3dfx logo, the id intro, the menu and the
     game separately.
   - The ring must show `mode 52: 1024x768x8@100`.
2. **A1b:** `r_ignorehwgamma 1` + `vid_restart`.
   - Right hues mean the gamma-ramp trigger; still wrong means a palette realization.
   - Put it back afterwards (`r_ignorehwgamma 0`): it is saved in q3config.cfg.
3. **A2:** `DISPLAYCFG set 1280 1024 32 85`. Quake III at 1280x960 must be right (the stop-gap).
4. **A3 (keep the 1280x1024 desktop):**
   - `ResCapW/ResCapH` = 1024x768, so Glide runs 1024x768@100 on a 32 bpp PDEV.
   - Right means R1; wrong means a 1024x768@100 scan-out fault (R2).
   - Delete both values with `reg delete ... /v`, never REGDELETE.
5. **B, the proof (one `safe-reboot.py` boot with `LogLevel` 4, `ClutRead` 1):**
   - At a 1024x768 desktop, during play, run `vcrctl clut 0 16` and `vcrctl clut 120 16`
     through plain EXEC, never `start`.
   - A palette signature confirms R1: entry 1 800000, 7 c0c0c0, 128 910000, or their
     gamma-scaled forms.
   - A monotonic ramp refutes it.
   - Event 509 between SLI on and off shows the write path.
   - Or use the new `fbshot --clut`: `tc_clut_kind` palette or ramp.
6. **The fix:**
   - Deploy the new vcr-kmd + vcrctl, arm `PalGuard` = 1, and put the samemode Glide in place.
   - Expect right colours at full brightness at a 1024x768 desktop, and the ring to show a
     16 bpp PDEV with `gamma ramp loaded ... 128 ffffff`.
   - With the user watching: a normal quit, vid_restart and alt-tab.

## Questions for the user

- What did it look like: a negative, false colours (brown walls blue/cyan, shadows colourful),
  stripes, or just dark?
- The 12-11 "splash screen": the spinning 3dfx logo, the id Software logo movie, or the menu?
- Was the desktop set to 1024x768 on purpose? It was changed at the box around 22:27Z on 12-04
  and 04:25Z on 12-05.
