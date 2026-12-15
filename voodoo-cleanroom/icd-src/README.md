# icd-src - ICD source the host tests compile

Byte-identical copies of self-contained files from our MesaFX ICD fork
([voidsstr/retro3dfx-gl](https://github.com/voidsstr/retro3dfx-gl),
`src/mesa/drivers/glide/`). The fork is the canonical copy: the ICD build
compiles the fork's file, and `tests/native/` compiles this one, so the host
tests run the code the ICD runs. The fork clone under `build/` is gitignored and
may be missing on a checkout; this copy is not.

| file | what | pinned by |
|---|---|---|
| `fxstrips.h` | ICD 0.1.87 `RETROGL_STRIPS`: the run builder (`fxs_build`), the cull-safety classifier (`fxs_classify`), the switch parser (`fxs_mode_from_env`) and the STRIPS report's 64-bit arithmetic (`fxs_tenths`, `fxs_percent`) | `tests/python/test_icd_strips_source.py` (identical to the fork's, byte for byte; skips loudly without the clone) |

Change the fork's file, then copy it here in the same change. The native test
is `tests/native/test_icd_strips.c`.
