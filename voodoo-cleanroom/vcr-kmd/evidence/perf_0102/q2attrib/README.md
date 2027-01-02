# q2attrib - where does ICD 0.1.107-pgo124h lose Quake II? (.124, clean-room lane, 2027-01-02)

## Question
The ICD 0.1.107 gate (`../icd0107trilin`, VALID NOT-PASS) measured Quake II 1024x768x32 at
**161.2 fps** on B = 0.1.107-pgo124h `db0685a6` against **175.3** on A = 0.1.106-pgo124h `5599d4d2`.
Quake II never asks for `GL_LINEAR_MIPMAP_LINEAR` (its default `gl_texturemode` is
`GL_LINEAR_MIPMAP_NEAREST`), so the new trilinear default is not what draws there. B was built
with A's recipe and A's .124 profile (`pgo_124.tar.xz`) reused over the 0.1.107 source (0 profile
mismatches). Is the loss the **0.1.107 source** or the **reused profile's code layout**?

Two plain (non-PGO) builds of the same recipe separate the two: P6 = 0.1.106 `8b5f1da7` (reproduces
the original 0.1.106 build exactly) and P7 = 0.1.107 `82b30ae8`. Their only difference is the
source change.

| arm | build | md5 |
|---|---|---|
| A | 0.1.106-pgo124h (deployed) | 5599d4d24d7e7fbc561f6a105bb03372 |
| P6 | 0.1.106 plain | 8b5f1da7c7a72098219d5c37441ffd48 |
| P7 | 0.1.107 plain | 82b30ae8acc5d4123d72eee3350b49c2 |
| B | 0.1.107-pgo124h | db0685a67f7ca526e6b4404667665b00 |

Pieces, in order: a1 (A, safe-reboot clean boot), p6, p7, b, a2 (A), all `--no-reboot` after the first.
In each: UT99 Glide (no ICD: the drift control), Quake III 1024x768x16 and Quake II 1024x768x32, a
warm-up and two timed runs each. The box's system32 glide3x (094k `1a9c053b`) is never written; the
ICD found (5599d4d2) goes back from the EXIT trap. DLLs are not in git (`~/.retro-fleet/v5-builds/`).

## Decision (written before the run; `q2sum.py` is the same rules in code)
**INVALID** if any of: a piece or timed cell has no fps (P1); a row names another arm's ICD (P2); an
ICD log has no `trilinear:` line or the wrong one - A and P6 `=0`, P7 and B `=dither` (P3); CPU below
1950 MHz (P5); UT99 Glide piece means span more than 3 % (P6); Quake II a1 vs a2 differs by more
than 2 % (P8).

Otherwise, on the Quake II means (A = a1 and a2 pooled):
- **LAYOUT**: P7 >= P6 x 0.98 and B < A x 0.97. The source is neutral and the reused profile costs;
  retrain the PGO profile on 0.1.107.
- **SOURCE**: P7 < P6 x 0.98. The 0.1.107 source change itself costs Quake II.
- **NEITHER**: otherwise. The gate's Quake II loss did not reproduce.

Quake III x16 is reported with the same ratios and is not judged.

    DRY=1 bash run_step.sh     host only (dryrun.txt)
    bash run_step.sh           the step (about 1 h, one safe-reboot)

## Run
2027-01-02 04:28-05:33, CPU 2004 MHz, one safe-reboot. RESULT: **VALID, verdict SOURCE**
(`q2sum.txt`, `run_0102.log`). The box was put back as found: system32 ICD and both game-local copies
5599d4d2, glide3x 1a9c053b (`box_state_after.txt`).

| Quake II x32 | a1 A | p6 P6 | p7 P7 | b B | a2 A |
|---|--:|--:|--:|--:|--:|
| runs | 175.1 171.1 | 166.8 173.4 | 160.5 157.1 | 161.2 160.9 | 175.2 175.2 |

Means: A 174.1, P6 170.1, P7 158.8, B 161.1. P7/P6 **-6.64 %**, B/A -7.52 %. Quake III x16: P7/P6 +0.54 %,
B/A +0.18 % (no loss). UT99 Glide held at 65.2-65.7 in every piece.

**Reading:** the plain builds lose as much as the PGO builds, so the profile is not the cause. The 0.1.107
source change costs Quake II about 7 % and Quake III nothing.

**Correction, 05:50, the cause found.** The paragraph first written here said "Quake II never asks for
trilinear". That was wrong. `.124`'s own `C:\Games\Quake2Complete\baseq2\config.cfg`, which Quake II archives
and re-reads at every start, holds `set gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"`. The bench sets no texture
mode for Quake II: the `texture_mode` column of every Quake II row is empty. So every Quake II cell in this step
and in the 0.1.107 gate was a trilinear cell. The `fxddtex.c` diff fits this: for a GL_*_MIPMAP_NEAREST
texture, 0.1.107 draws exactly what 0.1.106 drew. And `GR_ALLOW_MIPMAP_DITHER` (h5 `gtex.c`) affects only
`GR_MIPMAP_NEAREST_DITHER`. **The 6.6-7.5 % is the dither's own cost in Quake II.** That is inside the
1.5-8.6 % band measured before the default was decided (`perf_1219/trilin`). Quake III x16 requests nearest-mip
and shows no cost (+0.54 %). The gate's S1 rule treated Quake II as a title the default does not touch, so the
gate's NOT-PASS comes from a wrong premise, not a fault in 0.1.107.
