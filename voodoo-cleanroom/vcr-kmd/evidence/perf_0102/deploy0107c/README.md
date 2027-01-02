# Deploy ICD 0.1.107-pgo124h `db0685a6` on `.124`, third try: `../deploy0107b/` run again unchanged (2027-01-02)

Clean-room lane. An explicit 3dfx driver change: the user decided trilinear should be the default
(remaining-work item 4).

`../deploy0107b/` ran INVALID on its I6 rule: one RtCW baseline run (A1 r2, 94.5 against 106 around it) put
A1 and A2 5.3 % apart. An INVALID run gives no verdict, so the step runs again in a fresh boot. **Nothing is
changed**: `run_deploy.sh` differs from 0107b's only in its folder, backup and hold names. `pairsum.py`,
`texmodes.py`, `pieces.txt` and `cells_*.json` are byte-identical copies. The rules, arms, order, INVALID/PASS
conditions and rollback are 0107b's README, "Decision" and "After the run", word for word.

Written before this run: if it is INVALID on I6 again, RtCW x16's run-to-run spread is the finding. The next
step would then be designed around that spread, in its own folder, before any run. These rules stay as they are.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107c/run_deploy.sh   # host only (dryrun.txt)
setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107c/run_deploy.sh \
  > voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107c/run_0102.log 2>&1 < /dev/null &
```

## Run of 2027-01-02 09:09-11:19: PASS, DEPLOYED

`pairsum.txt` has the table and `run_0102.log` has the whole run. Every row read its arm's ICD, Glide
`1a9c053b` and a full-speed CPU. The B rounds' ICD log carried `trilinear: RETROGL_TRILINEAR=dither`.
A1 and A2 agreed within 3 % on every floored cell.

| title | mean A | mean B | B-A | rule | met |
|---|---|---|---|---|---|
| TSE x32 | 54.35 | 54.33 | -0.05 % | B >= A x 0.98 | yes |
| RtCW x16 | 105.57 | 106.78 | +1.14 % | B >= A x 0.98 | yes |
| Quake III x16 | 162.35 | 161.82 | -0.32 % | B >= A x 0.98 | yes |
| Quake III x32 | 122.60 | 122.95 | +0.29 % | B >= A x 0.98 | yes |
| Quake II x32 (trilinear) | 175.30 | 160.20 | -8.61 % | B >= A x 0.90 | yes |
| UT99 Glide (control, I5) | 65.58 | 65.50 | -0.11 % | within 3 % | yes |
| CS 1.6 | 95.17 | 119.53 | +25.58 % | reported only | - |

B2 left every census site on `db0685a6`: system32 `retroicd.dll`, and `retrogl.dll` in Quake2Complete,
Quake3-TeamArena and RtCW. Each was read back. system32 `glide3x.dll` is still `1a9c053b`, and no game has a
local Glide (`box_state_after.txt`, `local_glides_after.txt`).

**Quake II is 8.6 % slower by design.** It archives `GL_LINEAR_MIPMAP_LINEAR`, so it now gets the chip's LOD
dither instead of the nearest mip level. To opt out per game, set `RETROGL_TRILINEAR=0`.

**Rollback:** `~/.retro-fleet/v5-builds/deploy0107c-backup` holds `5599d4d2`.

The rings are xz'd.
