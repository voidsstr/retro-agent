# Deploy ICD 0.1.107-pgo124h `db0685a6` on `.124`, second try: paired in one clean boot (2027-01-02)

Clean-room lane. The user decided trilinear should be the default (remaining-work item 4), and
0.1.107-pgo124h makes `RETROGL_TRILINEAR=dither` the default. This is an explicit 3dfx driver change.

## Why a second try

- **The gate** (`../icd0107trilin/`) was VALID, NOT-PASS, on a wrong premise. Quake II archives
  `gl_texturemode GL_LINEAR_MIPMAP_LINEAR` on `.124`. **`../q2attrib/`** shows that its 7 % loss is the
  dither's own cost: the plain builds show the same loss.
- **The first deploy** (`../deploy0107/`) rolled back. Two bilinear cells came in 0.1 fps under floors set
  1 % below the lower of two A runs from an earlier boot: Quake III x16 read 162.7 against 162.8, and RtCW x16
  read 101.7 against 101.8. Those floors could not tell a cost from boot-to-boot noise.

This step measures its own baseline in the same boot. The rules below were written before any run of this
step. `pairsum.py` is the same rules in code, and the run does not change them.

## Arms and order

- **A** = 0.1.106-pgo124h `5599d4d2`, which every census site holds today.
- **B** = 0.1.107-pgo124h `db0685a6`.
- Both are outside git: `$PGO_ARCHIVE` and `~/.retro-fleet/v5-builds/icd0107trilin/`.
- The rounds run **A1, B1, A2, B2** in one clean boot. Only A1 safe-reboots. Every census site is set to the
  round's ICD and read back before the round.
- Every cell is a warm-up, then two timed runs (r1, r2). The cells are `../deploy0107/cells_smoke.json`'s
  titles and settings: TSE x32, RtCW x16, Quake III x16 and x32, CS 1.6, UT99 Glide, and Quake II x32.
- system32 `glide3x.dll` (094k C `1a9c053b`) is never written.

## Texture modes

`texmodes.py` reads them on the box at run time, with DOWNLOAD only, into `texmodes_before.txt` and
`texmodes.json`. A title's mode is its rows' own `texture_mode` column. The bench pins Quake III and RtCW
to `GL_LINEAR_MIPMAP_NEAREST`, and the rows log that. A title whose rows log none takes its archived value:
Quake II's `baseq2\config.cfg`. With neither, the title counts as bilinear, the stricter rule.

## Decision (written before the run)

A title's value per arm is the mean of that arm's four timed runs (A1 r1 r2 + A2 r1 r2; B1 r1 r2 + B2 r1 r2).

**INVALID**, any one:
- **I1** a timed cell has no fps line, or a round is missing;
- **I2** a row names an ICD other than its arm's, or a Glide other than `1a9c053b` (UT99 loads no ICD); or
  no row records them;
- **I3** a row's `cpu_mhz` is below 1950 (HWPROFILE is checked before anything is touched, too);
- **I4** the B rounds' ICD log lacks `trilinear: RETROGL_TRILINEAR=dither`, or has `=0` or `[unknown value`;
- **I5** UT99 Glide, the control with no ICD, moves more than 3 % between mean(A) and mean(B);
- **I6** on a floored title, mean(A1) and mean(A2) differ by more than 3 %.

**PASS** needs every floored title (TSE, RtCW x16, Quake III x16, Quake III x32, Quake II x32) to meet its floor:
- **bilinear mode** (not `*_MIPMAP_LINEAR`): mean(B) >= mean(A) x **0.98**;
- **trilinear mode** (`*_MIPMAP_LINEAR`): mean(B) >= mean(A) x **0.90**. That is the gate's S2 band for the
  dither's cost, measured at 1.5-8.6 % before the decision (`perf_1219/trilin`).

Counter-Strike 1.6 is reported only, because its cells climb from run to run. Anything else is **NOT-PASS**.

- **PASS:** B2 leaves every site on `db0685a6`, and the step checks that every site and system32 read the
  deployed pair.
- **NOT-PASS, INVALID, a round that did not finish, or an early end (EXIT trap):** every site goes back to
  its own BEFORE bytes (`5599d4d2`) through `icd_sites.py rollback`. Then `box_state.py` checks the box.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107b/run_deploy.sh   # host only
setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107b/run_deploy.sh \
  > voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107b/run_0102.log 2>&1 < /dev/null &
```

Run from the repo root. It takes about 3 h: 84 cells at about 2 min each, plus one reboot. It refuses to
run if evidence from an earlier run is in this folder. The BEFORE bytes are backed up in
`~/.retro-fleet/v5-builds/deploy0107b-backup`, outside git.

## Files

- `run_deploy.sh`: the step.
- `pairsum.py`: the verdict, with a 14-case `--selftest`.
- `texmodes.py`: the archived texture modes, with `--selftest`.
- `pieces.txt`, `cells_{a1,b1,a2,b2}.json`: the plan.
- `dryrun.txt`: output of the DRY run.

## Run of 2027-01-02 06:57-09:07: INVALID, rolled back

`pairsum.txt` has the table; `run_0102.log` the whole run. Every row read the right ICD and Glide, the CPU
read at full speed, and the B rounds' ICD log carried `trilinear: RETROGL_TRILINEAR=dither`.

| title | mean A | mean B | B-A | rule | met |
|---|---|---|---|---|---|
| TSE x32 | 54.80 | 54.90 | +0.18 % | B >= A x 0.98 | yes |
| RtCW x16 | 103.17 | 106.50 | +3.22 % | B >= A x 0.98 | yes |
| Quake III x16 | 162.43 | 162.45 | +0.02 % | B >= A x 0.98 | yes |
| Quake III x32 | 123.10 | 122.38 | -0.59 % | B >= A x 0.98 | yes |
| Quake II x32 (trilinear) | 175.20 | 161.12 | -8.03 % | B >= A x 0.90 | yes |
| UT99 Glide (control, I5) | 65.55 | 65.60 | +0.08 % | within 3 % | yes |
| CS 1.6 | 73.10 | 97.70 | +33.65 % | reported only | - |

**INVALID on I6:** RtCW x16's A1 read 106.5 then 94.5 (mean 100.5) and A2 106.2 / 106.7 (mean 105.8), 5.32 %
apart. One timed run, A1 r2, fell 11 % below its neighbours, while B1 and B2 held 105.2-106.7. I6 exists so a
drifting boot cannot fake a pass, and it did its job: the run gives no verdict. Every other rule was met.

Per the rules every site went back to `5599d4d2` (`rollback_icd.log`, `sites_after.txt`), and
`box_state_after.txt` reads `BOX STATE: as found`. The rules are not changed for this run. The rings are
xz'd (`round_*/ring_cfg5.txt.xz`).

Next: `../deploy0107c/`, the same rules and pieces run again in a fresh boot.
