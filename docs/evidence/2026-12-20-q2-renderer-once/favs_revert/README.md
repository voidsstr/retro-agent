# FAVAPPLY put the OLD autoexec.cfg back over the library fix (.240, 2026-12-20)

The files here were downloaded from `.240` at 13:2x, before the fixed favourites agent
(`45be1a16`) rewrote the box's index:

| file | bytes | fingerprint | what it is |
|---|---|---|---|
| `box_baseq2_autoexec.cfg` | 4714 | `4714:4a8f654a` (md5 `1386f957`) | `C:\Games\Quake2Complete\baseq2\autoexec.cfg` as the engine read it |
| `box_autofaef.fav` | 4714 | `4714:4a8f654a` | the host's staged payload for that file, staged 13:59 box time (08:59 EST), from the OLD library autoexec plus favourites |
| `box_FAVS.TXT` | 1750 | | the index FAVAPPLY reads: for that target `want 4714:4a8f654a`, and among the accepted states **`4422:c88cbdf3` - the library's NEW autoexec** (md5 `c8408e02`) |

## How it happened

1. The library fix was published (the new autoexec, `4422:c88cbdf3`).
2. The next host pass found the box still on the old payload ("unchanged"), staged it
   again and, as every pass did, appended the library's CURRENT fingerprint to the accepted
   states - the new file's, though the payload was rendered from the old one.
3. GAMESYNC delivered the new file: `../redeploy_md5.json`, read at 12:44:10, has the box
   equal to the library.
4. The first launch (12:44:15) ran FLEETRES.BAT, whose FAVAPPLY found the box's file in the
   accepted list and replaced it with the payload. The host's own pass at 12:45:21 logged
   `unchanged: ...\baseq2\autoexec.cfg (c6e98a147af16442)` - the same content it had seen at
   12:40:21, before the redeploy. (The file's time on the box reads 17:43:37: `.240`'s clock
   runs about 40 s slow against the host, which was 12:44:17 EST.)
5. From then on every launch read the old autoexec (`set gl_mode "6"` and the renderer
   lines), so the renderer loaded twice at every mode but 6 (`../bisect_mode*`), while the
   library, GAMESYNC and an md5 check all said the fix was in place.

## The fix and its proof

`scripts/gameindex/sync.py` `carries_the_library`: the library's copy is accepted only
while the payload is that copy plus our favourites, and a copy that is not is struck from
the list, even one an earlier pass accepted. Test:
`tests/python/test_favapply_staging.py::TheLibraryMovedOn` (its sequence test fails against
the old rule). Live: the fixed service's first pass rewrote `.240`'s FAVS.TXT without
`4422:c88cbdf3` (18:27:24 box time); GAMESYNC RESET + START then delivered the library
autoexec again, three launches through `Quake II.bat` left it in place (still md5
`c8408e02` afterwards), and each loaded the renderer once (`../fixed_*`).
