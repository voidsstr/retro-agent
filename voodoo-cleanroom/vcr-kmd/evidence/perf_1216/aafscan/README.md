# Per-chip AA sample dump - the build to test (2026-12-16)

Clean-room lane. Design, switches, file formats, the model, the validation plan and
the exact commands: [`docs/research/doom3-v5/impl-aafscan.md`](../../../../docs/research/doom3-v5/impl-aafscan.md).
**Nothing here has run on silicon yet.**

| file | md5 | what |
|---|---|---|
| `glide3x_h5_aafscan_c638eb9_7486738c.dll` | `7486738c2b04aed9517b30b7b0595514` | our h5 Glide, fork `voidsstr/retro3dfx-glide` branch `retro3dfx-aafscan` at `c638eb9` (the review fixes over `3d0c3be`, from `retro3dfx-quincunx` `1addbe8`), C triangle setup, built by `voodoo-cleanroom/tools/build-h5-glide-c.sh` (the build-stack.sh flags), 1144480 bytes. Same 105 imports and 393 exports as the AAF build `13812fea` (and `0fa2da0a`), 0 SSE2 (`tools/pe_compare.py`). Deploy as `system32\glide3x.dll`; keep the DLL it replaces as the rollback |

It supersedes `glide3x_h5_aafscan_3d0c3be_b2327503.dll` (removed; in git history), which
never ran on silicon: that build defaulted to `RETRO_GLIDE_AA_DUMP_REGS=1`, reading the
slave chips' video registers - never read on `.124` - in every documented cell. This one
defaults to 0, reads the slaves' registers only with vcr-kmd `Diag\AaDumpSlaveRegs` = 1
(set once impl-quincunx's Round B ran clean), and refuses every READ lock - the engine's
own included - of an open whose AA read it found unsafe (the design note's "guard").

With no `RETRO_GLIDE_AA_DUMP` in a process's environment this DLL is the AAF build
`1addbe8` call for call (every added statement is behind `_grAadOn`, which only that
variable sets; `tests/python/test_h5_glide_aadump.py` strips the marked lines and
compares the files with `1addbe8`'s byte for byte), and with no `FX_GLIDE_AA_*` it is
`104fa84`'s behaviour too.

**Run it through `scripts/benchmarks/v56k_aa_round.py --aa-dump`**, never by putting a
`RETRO_GLIDE_AA_*` value in a registry or environment key: the round passes the dump's
switches in each cell's process environment, refuses a dump name left in any glide or
environment key, runs the FIRST round at each cfg `--attended` with `FX_GLIDE_TRACE=2`
(and records a clean one in `../../aadump_proven.json` - commit it; `--dump-proven` is
refused for a cfg without its row), checks every downloaded file's size and CRC-32
before it removes the box's copy, judges every cell by its own `C:\glideaa.log` and
stops at the first cell that is not clean. Both rounds below read no register beyond
the safety reads (`--dump-regs 0`, the default):

```bash
# D7: cfg 7, no filter - stock + Q4 positions + row 10's A/B, V1/V2 repeats, the a1
# control (SSTH3_OVERLAYMODE=-1) - 20 cells
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
    --aa-dump stock,q4,cfg6,a1 --attended \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7
# D6: cfg 6 - the read merge V4 checks the model against (one cell); its own first
# round at cfg 6, so attended and traced as well
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 6 \
    --aa-dump plain --attended \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6
# the model over both: V0 for every cell, V1/V2, V2b/V2c, A1, V4 (exit 1 beyond a
# bound, 2 when nothing was decided)
python3 voodoo-cleanroom/tools/aaf_scanout.py \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7/dumps \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6/dumps \
    --any-frame --out voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/model
```

`--dump-regs 1` (every chip's video registers into `f<frame>_regs.json`) only once
impl-quincunx's Round B ran clean and the lead set `REGWRITE HKLM
SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaDumpSlaveRegs REG_DWORD 1` (read it back):
the round's preflight and the Glide both refuse it before that, and it is a new
(attended) round at its cfg.

**Kill switch:** `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaDump
REG_DWORD 0` (read it back) refuses every dump at the next open. **After a freeze**:
DOWNLOAD `C:\glideaa.log` and `C:\glideaa_trace.log` - the last `dump: step:` line
names the read the board died in.
