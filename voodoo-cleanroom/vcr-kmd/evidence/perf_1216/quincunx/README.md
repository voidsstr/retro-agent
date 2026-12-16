# Quincunx-class AA resolve filters - the build to test (2026-12-16)

Clean-room lane. Design, switches, read-back paths, risks and the round-by-round
hardware test plan: [`docs/research/doom3-v5/impl-quincunx.md`](../../../../docs/research/doom3-v5/impl-quincunx.md).
**Nothing here has run on silicon yet.**

| file | md5 | what |
|---|---|---|
| `glide3x_h5_aaf_52d6aed_3b713ebe.dll` | `3b713ebe1b879bc883c5399805d692e1` | our h5 Glide, fork `voidsstr/retro3dfx-glide` branch `retro3dfx-quincunx` at `52d6aed` (from `104fa84`, the `0fa2da0a` build `.124` runs), C triangle setup, built by `voodoo-cleanroom/tools/build-h5-glide-c.sh` (the build-stack.sh flags). Same imports and exports as `0fa2da0a`, 0 SSE2 (`tools/pe_compare.py`). Deploy as `system32\glide3x.dll`; keep `0fa2da0a` as the rollback |
| `vcrctl_aaf_60094656.exe` | `600946569b04aeffc497dfcc219d1269` | `vcr-kmd/tools/vcrctl.c` of this branch (adds `aafilter`), the Makefile's command line (`-O2 -Wall -Wextra -march=i586 ... -static -lgdi32 -luser32`). Deploy as `C:\vcr\vcrctl_aaf.exe` so the round tooling's `C:\vcr\vcrctl.exe` stays as it is |

With no `FX_GLIDE_AA_FILTER` / `FX_GLIDE_AA_LOD_BIAS` / `FX_GLIDE_AA8_ROOKS` set, the
DLL behaves as `104fa84` (every new statement is behind `hwcAafOn`, which those three
switches alone set) and writes no file.

What to collect per round: `C:\glideaa.log` (DOWNLOAD it; the same lines, prefixed
`aaf: `, also land in `RETRO_GLIDE_MAPLOG` when a title sets it), `vcrctl_aaf.exe
aafilter` output during play and once after the game, the round tool's own results, and
the user's verdict on the CRT. Afterwards delete the `FX_GLIDE_AA_*` VALUES from both
glide keys (`reg delete ... /v`, never `REGDELETE`) - see the design note.
