# ICD 0.1.100 on `.124`: the release round, and the deploy (2026-12-20, clean-room lane)

**What ran:**
- **Build:** 0.1.100 `aa5b20e2` (2,900,821 bytes), from fork `voidsstr/retro3dfx-gl` `0faa1de`. Fork
  master was fast-forwarded to it after this round.
- **Change:** `RETROGL_LIGHTSPLIT=1` is opt-in. Unset, it draws what 0.1.99 draws
  (`../lsplit/README.md`).
- **Box:** cfg 5 (4 chips, no AA), 32-bit.
- **Boot:** one clean boot, `safe-reboot.py`, with the activation check passed.

`run_0100.sh` is the whole run. `round_0100.log` and `round_0100/round.json` are the round, and
`run_0100.log` is what the script printed.

**The box was quiet for every cell.**
- At 01:49 autodeploy started a sync of two new library titles (EnemyTerritory, RogueSpear).
  The round's reboot cut it short.
- The agent's own start-up sync then copied RogueSpear. The round saw it and waited, from
  01:55:59 to 02:00:29, before the first cell.
- After that its autodeploy hold kept every other sync off the box.

| cell | DOOM 3 640x480 | DOOM 3 1024x768 | Quake III 1024x768x32 | Quake II 1024x768x32 |
|---|---|---|---|---|
| warm-up (not counted) | 11.9 | | 133.7 | 170.1 |
| `RETROGL_LIGHTSPLIT` unset | **12.1**, 12.1 | **9.5** | **133.9** | **173.3** |
| `RETROGL_LIGHTSPLIT=1` | 10.6 | | | |

**Against 0.1.99:**
- DOOM 3 640x480 unset is 12.1, the same as 0.1.99's 12.1 (`../../perf_1218/icd099/`), and 1024x768
  is 9.5.
- Quake III 1024x768x32 is 133.9, against 0.1.99's 133.4-133.9.
- Quake II reads 173.3.
- With the switch on, DOOM 3 costs 12 % (12.1 to 10.6), the cost the lsplit gate measured for
  revisions 2-4. That is why it ships off.
- DOOM 3 ran with its game settings from the bench: `image_useNormalCompression=1`,
  `RETROGL_DOT3PAL=fast`, `RETROGL_TNL_REUSE=0`.

**The deploy.**
- At the end of the run 0.1.100 is `.124`'s system ICD (`retroicd.dll`, read back `aa5b20e2`).
- `restore_icd.py --local` made every game-local `retrogl.dll` the same DLL: Quake III Team Arena and
  Quake II Complete read back `aa5b20e2`.
- Rollback is 0.1.99 `b28e5e02` (`../../perf_1218/icd099/`): the same `restore_icd.py` with that
  DLL.

The DLL is this folder's `opengl32_retail_v0.1.100.dll` (our own build; the repo keeps release
builds of our code, never a vendor's). It is rebuilt from the fork commit with
`voodoo-cleanroom/build-mesafx-retail.sh`.
