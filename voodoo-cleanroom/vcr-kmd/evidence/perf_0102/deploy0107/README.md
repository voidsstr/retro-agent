# Deploy ICD 0.1.107-pgo124h (trilinear dither by default) as `.124`'s ICD (2027-01-02)

**Lane:** clean-room (`voodoo-cleanroom/`), the Voodoo 5 6000 on `.124`. Not the vintage `retro-3dfx` stack.
**Status:** RUN 2027-01-02 05:39-06:11: **ROLLED BACK** by its own rules (below). `.124` is on 0.1.106-pgo124h `5599d4d2` at every site.

**Why.** The user decided (remaining-work item 4) that trilinear, `RETROGL_TRILINEAR=dither`, becomes the
default: an explicit request for a 3dfx driver change. 0.1.107 makes it the default. Its gate
(`../icd0107trilin/`) was VALID, NOT-PASS, on a wrong premise. Its rule S1 treated Quake II as a title the
default does not touch, but `.124`'s archived `baseq2\config.cfg` asks for `GL_LINEAR_MIPMAP_LINEAR`.
`../q2attrib/` showed the same 7 % with the plain builds, which is the dither's own cost, inside the
1.5-8.6 % band known before the decision. Everything else passed: the dither reaches the chip, the opt-out
is 0.1.106's picture, and no cost appeared where the default does not apply. This step puts 0.1.107 on the
box under rules that classify each title by the texture mode it really runs with.

## The builds

| | file | md5 | where |
|---|---|---|---|
| ICD (new) | `opengl32_retail_v0.1.107-pgo124h_db0685a6.dll` | `db0685a67f7ca526e6b4404667665b00` | `~/.retro-fleet/v5-builds/icd0107trilin` (not in git; `../icd0107trilin/build_0107.sh pgo`) |
| ICD (replaced, rollback) | `opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll` | `5599d4d24d7e7fbc561f6a105bb03372` | `~/.retro-fleet/v5-builds/q2once-1223-full` (not in git) |
| Glide (untouched) | system32 `glide3x.dll` 094k C | `1a9c053b882edd6bbd012b5e774d1a4d` | checked before and after, never written |

Rollback puts back each census site's own BEFORE bytes (`icd_sites.py`, backup in
`~/.retro-fleet/v5-builds/deploy0107-backup`). The census must find every site at 5599d4d2, or nothing is
deployed.

## What the titles ask for (`texmodes_before.txt`, read off the box before these rules were written)

| title | archived on `.124` | what the smoke cell runs with |
|---|---|---|
| Quake II | `gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"` | the archived value: the bench sets none, and the row logs none. **Trilinear: the dither applies** |
| Quake III | `r_textureMode "GL_LINEAR_MIPMAP_LINEAR"` (baseq3 and per-user) | `GL_LINEAR_MIPMAP_NEAREST`: the bench pins it by `+set`, and the row logs it |
| RtCW | `r_textureMode "GL_LINEAR_MIPMAP_LINEAR"` | `GL_LINEAR_MIPMAP_NEAREST`: the cell's `--cvar`, logged in the row |
| Counter-Strike 1.6 | no `gl_texturemode` line | the engine's own; no floor |
| Serious Sam TSE | (its own filtering settings) | judged as the gate judged it |
| UT99 | Glide (g2on3), no ICD | control |

So a player's Quake III and RtCW get trilinear from this deploy too (their archived configs ask for it). The
smoke cells measure them bilinear, as every committed row has.

## Decision (written before the run; `smoke_check.py` is the same rules in code)

The baseline is the 0.1.107 gate's A arm: 0.1.106-pgo124h `5599d4d2`, the same cells, box and clock,
2027-01-02 02:32-04:24, with A1 and A2 one cell each (`../icd0107trilin/gatesum.txt`).

| cell | A1, A2 | mode the cell runs with | rule | floor |
|---|---|---|---|--:|
| Quake II 1024x768x32 | 175.3, 175.2 | trilinear (archived) | A mean x 0.90 | **157.7** |
| Quake III 1024x768x16 | 164.4, 164.6 | bilinear (pinned) | A min x 0.99 | **162.8** |
| Quake III 1024x768x32 | 121.3, 123.1 | bilinear (pinned) | A min x 0.99 | **120.1** |
| RtCW 1024x768x16 | 102.8, 104.5 | bilinear (pinned) | A min x 0.99 | **101.8** |
| Serious Sam TSE 1024x768x32 | 54.3, 54.3 | (gate S2) | A mean x 0.90 | **48.9** |
| UT99 Glide 1024x768x16 | 65.5, 65.2 | no ICD (gate P6 drift) | A min x 0.97 | **63.2** |
| Counter-Strike 1.6 | - | - | no floor (its cells climb run after run) | - |

A row's own logged `texture_mode` decides the rule. If a row logs `*_MIPMAP_LINEAR`, it gets the trilinear
floor. If it logs nothing, the archived value applies (only Quake II has one). With neither, the stricter
floor applies.

**KEEP** only when all of these hold:
1. Every cell printed an fps line.
2. Every `_a1` cell with a floor reads at least that floor.
3. Every row names ICD `db0685a6` and Glide `1a9c053b` (UT99: the Glide only), and at least one row records
   each.
4. Every recorded `cpu_mhz` is at least 1950, and HWPROFILE reads at least 1950 before the step starts, or
   nothing is deployed.
5. The ICD log fetched after the round has a `trilinear: RETROGL_TRILINEAR=dither` line, and no `=0` line
   and no `[unknown value` note.

**Anything else: ROLL BACK** every site to 5599d4d2 and read it back. That includes the step ending early,
from the EXIT trap.

Note, written before the run: in the gate, one of B's two Quake III x16 runs read 159.0, below this
162.8 floor, while `../q2attrib/`'s B read 164.3. A single noisy cell can roll this deploy back. That is
accepted; a rollback costs nothing but a re-run.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107/run_deploy.sh   # host only
bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107/run_deploy.sh         # the step, touches .124
```

## Run of 2027-01-02 05:39-06:11: ROLLED BACK

CPU 2004 MHz. The census found four sites, all at 5599d4d2: system32 `retroicd.dll` and the `retrogl.dll`
in Quake2Complete, Quake3-TeamArena and RtCW. Each one was deployed to db0685a6 and read back, with one clean
boot for the smoke round. Every row records db0685a6 over 1a9c053b, and the ICD log has the dither line
twice and no `=0` line. Full table: `smoke_check.txt`.

| cell | fps | floor | |
|---|--:|--:|---|
| TSE | 54.4 | 48.9 | ok |
| RtCW x16 (bilinear) | **101.7** | 101.8 | **0.1 under** |
| Quake III x16 (bilinear) | **162.7** | 162.8 | **0.1 under** |
| Quake III x32 (bilinear) | 123.2 | 120.1 | ok |
| Counter-Strike 1.6 | 83.9 | - | reported |
| UT99 Glide | 65.7 | 63.2 | ok |
| Quake II (trilinear, archived) | 161.0 | 157.7 | ok |

Two bilinear cells sat 0.1 fps (0.06-0.1 %) under floors of A min x 0.99. Those floors come from one cell per
arm, and the A arm's own two cells in the gate were 102.8/104.5 and 164.4/164.6. So rule 2 rolled the
deploy back, as written. The rollback put every site back to 5599d4d2 and read each one back
(`rollback_icd.log`, `sites_after.txt`, `box_state_after.txt`: as found). Nothing in the round points at a
cost in 0.1.107 on the bilinear path: the gate's B read 107.7/106.6 on RtCW x16 and 164.8/159.0 on
Quake III x16. It is the noise the note above named, against a floor set 1 % under a two-sample minimum.


- `run_deploy.sh`: the step.
- `smoke_check.py`: the decision, with `--selftest`.
- `cells_smoke.json`: deploy0106pgo's smoke cells, the same cells as the gate's.
- `texmodes_before.txt`: the archived texture modes.
- `dryrun.txt`: output of the DRY run.
- `MD5SUMS`: the two DLLs first (outside git), then this folder's files.
- The rest is run evidence.
