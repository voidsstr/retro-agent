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
