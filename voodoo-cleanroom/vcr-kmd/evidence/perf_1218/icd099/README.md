# ICD 0.1.99 on `.124` (2026-12-18, clean-room lane)

In 0.1.99 face mode is DOOM 3's default: an unset `RETROGL_CUBEMAP` reads as `doom3`, which means
face inside `RETROGL_EMULATE`'s scope and skip elsewhere.
- **Fork:** master `7018a68`.
- **DLL:** `opengl32_retail_v0.1.99.dll`, md5 `b28e5e02cb9803d48d20b3faa5ad1b3a`.
- **Run:** `run_ab.sh` ran one boot, cfg 5, four chips, with bench defaults (`RETROGL_CUBEMAP`
  unset in both arms). 0.1.98 (`c5816ebb`) ran first and 0.1.99 last, so 0.1.99 stays as the
  system ICD.

| cell | 0.1.98 (skip by default) | 0.1.99 (face by default) |
|---|---|---|
| DOOM 3 640x480x32, bump mapping, warm-up | 12.1 | 12.1 |
| DOOM 3 640x480x32, bump mapping | 12.1 / 12.1 | 12.1 / 12.1 |
| Quake III 1024x768x32, compressed textures, warm-up / timed | 133.4 / 133.5 | 132.9 / 133.4 |

**Face mode was actually on.** `retrogl_doom3_099.log` is the ICD log from the DOOM 3 process
(`round_099_log/`, which also read 12.1 fps). It reads:
`RETROGL_CUBEMAP=doom3 (face: in RETROGL_EMULATE's scope)`, and the demo run gives
`cubeface totals: ... 4510 cube draw(s) drawn on the card face by face`. The same log line from
Quake II reads `skip: not in RETROGL_EMULATE's scope`; that run is the overwritten log noted in
`round_099_shots/`.

**Result:** face mode costs nothing measurable at 640x480. Its picture was settled in
`../../perf_1217/d3ref/`: glass matches the full-OpenGL reference since 0.1.97 and 0.1.98, and
the skies are drawn (`../../perf_1217/d3sky/`). Since 11:05, `.124`'s system `retroicd.dll` is
`b28e5e02`.
