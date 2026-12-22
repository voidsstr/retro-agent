# Half-Life on .243's Voodoo 2: how to measure it (design, 2026-12-22)

Clean-room lane, Voodoo 2 (`.243`). This is a design, not a result. Nothing was run, no fleet
box or VM was contacted, and nothing on the share was changed. Every claim below comes from the
binaries in `\\192.168.1.122\files\Files\Games-Library\HalfLife1` (read through
`/mnt/retro-share`), from earlier evidence in this repo, or is marked **verify**.

The request behind it is the user's, from 2026-12-15: "Half-Life tuning in OpenGL, Glide and
Direct3D" on the Voodoo 2. The goal is the fastest path at an equal or better picture, staged so
that every Voodoo 2 box gets it.

## 1. The answers in short

| question | decision |
|---|---|
| Q1 timing | `timedemo` of **our own demo**: 1,000-1,200 frames of `c0a0` (Black Mesa Inbound, the tram ride, which needs no input), recorded with the same `hl.exe`/`hw.dll` 1.1.0.8 in the **XP build VM**. It starts from a per-run `valve\v2hl.cfg` given as `+exec`. HL ships no demo and has no built-in benchmark scene. |
| Q2 readback | Use `-condebug`, which writes `valve\qconsole.log`. Read that file with `DOWNLOAD` after a quiet window, never with `EXEC type`. The result is the line `%i frames %5.3f seconds %5.3f fps`. The proof of which renderer drew comes from the banner (`hw build` or `sw build`), `gl_dump` and the md5 of the staged MiniGL. |
| Q2 quit | Bind `F12` to `quit` in the cfg and send `UIKEY F12`. The fallback is console `quit`, which was already proven on .243 on 2026-10-03. Killing the game is the last resort, and it stops the batch. |
| Q3 pictures | The primary capture is GoldSrc `snapshot` at fixed demo frames, using a `wait` chain under `timedemo`. Under a MiniGL, `hw.dll` reads the **front buffer through whichever `glide2x.dll` is loaded**. `FX_V2_SHOT_SWAPS` (our Glide) and `g2shot` (3dfx's Glide) are cross-checks. The agent's `SCREENSHOT` is used only for `-d3d` and software, and it doubles as the test of which device `-d3d` drew on. |
| Q4 matrix | Five arms at 640x480x16: (a) 1.45 as staged, (b) Kingpin's 1.48, (c) the better of the two over our Glide, (d) `-d3d`, (e) software. Each arm runs in two conditions: **as played** (sound and vsync as the launcher leaves them) and **renderer only** (`-nosound`, plus `FX_GLIDE_SWAPINTERVAL=0` on the Glide arms). Each cell runs twice in palindromic order. `-d3d` is **probably not the Voodoo 2**: `hw.dll` asks for the primary display, and Valve's readme says "Half-Life does not support Direct3D on Voodoo cards". One proof run settles it before any `-d3d` timing (section 3.3). The winner is then measured at 800x600x16. |
| Q5 runner | Add a `--game hl` profile to `v2run.py` and make `v2batch.py` game-aware. Wait until the uncommitted mglx work in those two files has been committed. If it cannot wait, write a thin sibling `hlrun.py` that imports v2run's helpers. The Quake II default must not change. |
| Q6 library | If (b) wins, the MiniGL becomes `MINIGL_148` in `HALFLIFE1["copies"]`: one pin with Quake, Quake II and Hexen II, plus a test. **A live-named `glide2x.dll` never goes into `HalfLife1`.** If (c) wins, that is decision 11 (the user's). |

## 2. What the binaries say

| file | md5 | role |
|---|---|---|
| `HalfLife1/hl.exe` | `77cce9925d2a039ae38b679b1225e944` | launcher: chooses the renderer and loads `hw.dll` or `sw.dll` |
| `HalfLife1/hw.dll` | `374a87fd6175a6a9541656bc959bc822` | the OpenGL engine, plus Microsoft's GL-on-Direct3D wrapper |
| `HalfLife1/sw.dll` | `8dca902ec1e31441adf5fde45c90b378` | the software engine |
| `HalfLife1/3dfxgl.dll`, `gldrv/3dfxgl.dll` | `d3d7c67f2004431488d03b801804c601` | 3Dfx MiniGL 1.45, the staged `HL_MINIGL`, 52 glide2x imports |
| `Kingpin/3dfxgl.dll` | `4cfb7da7421ae4f7b919a1b9d30b5128` | MiniGL 1.48, `MINIGL_148`: 53 imports, the extra one being `_grTexMaxAddress@4` |
| `voodoo2-30202-fleet/GLIDE2X.DLL` (share) | `33688d39...` | 3dfx Glide 2 3.02.02, the fleet copy of what sits in .243's SYSTEM |
| `HalfLife1/valve/config.cfg` | `39574ac6f7dd49782bd3f80ac26d296e` | staged config: `hisound 1`, `volume 0.8`, `gamma 2.5`, F10 `quit prompt` |
| `HalfLife1/version.txt` | | `1.1.0.8`, 9/24/2001 |

Strings were read with `strings`, and code with `objdump -M intel` plus `pefile` import tables.
The addresses are virtual addresses in these exact files.

1. **Which renderer runs** (`hl.exe` 0x423b40-0x423d40). `HKCU\Software\Valve\Half-Life\Settings\EngineType` defaults to 1. `-d3d` sets 3, `-gl` or `-opengl` sets 2, and `-soft` or `-software` sets 1. Any value outside 1-3 becomes 1. `hl.exe` writes the value back at **every start** (0x423d04 calls 0x424cb0). Types 2 and 3 load `hw.dll`; anything else loads `sw.dll` (0x463cae). **So `EngineType` 1 means software.** The comment in the library's `install.reg` that calls 1 "hardware/OpenGL" is wrong (see section 10). It does no harm, because every launcher passes `-gl`.
2. **`-gldrv` changes only the value in memory.** `EngineGLDriver` (staged as `Default`) is read from the registry and then replaced by the `-gldrv` value **verbatim** (0x423b5f-0x423b7d), with no check against `gldrv\drvmap.txt`. Valve's readme names only `Default` and `3dfxgl.dll`, but any file name works. `hl.exe` probes `LoadLibrary("glide2x")` and writes `3dfxgl.dll` or `Default` back to the registry only when the value is empty or `-wipe` is given (0x423a32 sets the `-wipe` flag; the probe is 0x423b94-0x423be1). `hw.dll` holds no `3dfxgl` string, so it never special-cases the MiniGL's file name. It loads the name it is given with `LoadLibraryA` (0x10061f5b), so Windows looks in the exe's folder first.
3. **HL has no native Glide renderer.** `hw.dll` touches Glide in three places only:
   - a perf-stats lookup (0x1003b800: `GetModuleHandleA("glide2x")` + `GetProcAddress` for `_grSstPerfStats@4` etc.);
   - the frame capture in item 7;
   - the environment in item 4.

   So "Glide" in the request means the MiniGL path (`3dfxgl.dll` → `glide2x.dll`), and the choice of Glide underneath it: 3dfx's or ours.
4. **`hw.dll` sets the Glide environment before it loads the GL driver** (`QGL_Init`, 0x10061e90). It is called from 0x10038bd4 with the driver name and a second string, which is the caller's sixth argument.
   - It calls `putenv("FX_GLIDE_NO_SPLASH=1")` every time (0x10061f4a).
   - Unless the second string is `3dfxgamma` (the compare is at 0x10061eaf), it first sets `SSTV2_GAMMA`, `SST_GAMMA` and `SSTH3_GAMMA` to `1.000000`. `hl.exe` holds no `3dfxgamma` string, in ASCII or UTF-16, so this override most likely runs at every start.
   - The static CRT's `putenv` also updates the process environment. All HL modules import `SetEnvironmentVariableA`, and none imports msvcrt.
   - How the CVG Glide uses the value. The source is our fork `9b594e6`, which built `79b8644c`, the Glide Quake II runs on .243:
     - In `glide2x/cvg/init/gamma.c` lines 97-114, `SSTV2_GAMMA`, when found, **replaces** the per-channel `SSTV2_RGAMMA`/`GGAMMA`/`BGAMMA`.
     - Each name is looked up in the environment first, then in `HKLM\Software\3Dfx Interactive\Voodoo2\Glide` (`init/parse.c` `sst1InitGetenv`).
     - .243's registry holds only the per-channel values, 1.30 (`voodoo2/research/2026-12-19/01-243-inventory.md`).
   - **3dfx's Glide sees HL's 1.0.** 3dfx's `GLIDE2X.DLL` 3.02.02 links its C runtime statically: it imports only KERNEL32, ADVAPI32 and USER32. Its runtime copies the environment when the DLL loads, and the MiniGL loads it after the `putenv`.
   - **Ours may not.** It reads the variable through msvcrt's `getenv` (`parse.c` `myGetenv`). msvcrt keeps its own copy of the environment, taken when msvcrt.dll loads. If anything in the process loaded msvcrt before `hw.dll`'s `putenv`, our Glide misses the value and renders HL at the registry's 1.30 instead of 1.0. This is quality.md B2.
   - **No capture can show this**, because every capture reads the frame before the gamma table (section 5). Gamma costs no speed (it is the DAC's colour table), so the timings are unaffected. Section 5 describes how the runs keep the picture equal.
5. **Direct3D is a GL-to-D3D wrapper bound to the primary display.**
   - The wrapper's strings are `Wrapper: ...`, vendor `Microsoft Corp.` and renderer `Direct3D`.
   - Its init (0x10056e40) calls `CoInitialize(NULL)` (0x10056e95), then `DirectDrawCreate(NULL, &dd, NULL)` (0x10056eaa through the thunk 0x100a4658 to IAT 0x100c501c, `DDRAW.dll!DirectDrawCreate`). It is the only `DirectDrawCreate` call in `hw.dll`. A NULL GUID means the primary display driver, and on .243 that is the **Cirrus GD5436 with 1 MB**, which has no 3D HAL.
   - `hl.exe` enumerates DirectDraw devices for its video dialog and stores `EngineD3DDevice` (0x423bf8, 0x423c3b, 0x46cefc). `hw.dll` holds no reference to that string.
   - The wrapper reads `HKLM\Software\Microsoft\Quake` (0x10056f4d), with the values `Emulation` (0x10056f76), `DisableMipMap` (0x100571a6) and `DoFlip` (0x10057581).
   - The library's other Voodoo 2 Direct3D titles reach the card only by **naming its DirectDraw device**: the `{472BEA00-40DF-11D1-A9DF-006097C2EDB2}` "Voodoo2 DirectX 7 Driver" that `VOODOO2.INF` registers. Mysteries of the Sith does it through `displayDeviceGUID` (`stage-win9x.py` around line 1773), and Re-Volt through `-device 1`. `hw.dll` has no such input.
   - Valve's own `readme.txt` in the tree, line 411, says: "Half-Life does not support Direct3D on Voodoo cards." Line 449 says that cards which do not fully support Direct3D "fall back to a software emulation mode. These modes are very slow."
   - **Expectation: `-d3d` draws on the Cirrus (the RGB emulator), or fails to start.** The 2026-12-15 DirectX 7 note in `stage-win9x.py` measured that `D3DPROBE` finds the Voodoo 2's own device under DirectX 7. It did not measure `hw.dll` choosing that device.
6. **Timing commands.** Both `hw.dll` and `sw.dll` have all of these.
   - `timedemo <demo> [speed]` ends with `%i frames %5.3f seconds %5.3f fps`. There is no comma and no colon, unlike Quake II's `frames, ... seconds:`.
   - `gg <demoname> : Game Gauge 99` writes `fps.txt` (`fopen("fps.txt","w")`, relative to the current folder) and prints `%5.2f Half-Life v%s`, `%d Min`, `%d Max` and `%d Second %d`.
   - `CL_StopPlayback` (0x10006230) runs the gg finish (0x10006f90) and then the timedemo finish. The gg finish **jumps to `Host_Quit_f` unless `-noquit` is given**.
   - `Host_Quit_f` (0x10043b40) quits cleanly only when the command has a single word. Otherwise it takes the `giActive=2` / "quit prompt" path, which probably raises a dialog. gg's quit runs with the word count of the last tokenized command, so it may take the prompt path (**verify**).
   - `Host_FilterTime` (0x10041970) skips the `fps_max` cap while `cls.timedemo` (0x10e9f24c) is set.
   - `timerefresh` also exists.
7. **Frame capture.**
   - `snapshot` writes `<map>NNNN.bmp` in the mod folder (`%s%04d.bmp`, used at 0x1000e6bb), for example `valve\c0a00000.bmp`. `screenshot` writes `HalfLife.tga`.
   - Under a MiniGL, the renderer's capture functions (callers 0x10038e83, 0x1003905e, 0x100391f1) first try 0x1003b8c0. That function finds the loaded `glide2x` module and calls its `_grLfbReadRegion@28` with buffer **0 (`GR_BUFFER_FRONTBUFFER`)**, a stride of 2 x width (565), and rows flipped. It falls back to the GL path only when no `glide2x` is loaded.
   - So a GoldSrc snapshot over a MiniGL **bypasses the MiniGL's `glReadPixels`**, and with it the grab gamma that quality.md C11 describes. It **exercises the Glide's own LFB read** instead, which on our Glide is the path that had the stripe bug fixed in `79b8644c`.
8. **Logging.**
   - `-condebug` (0x10021d46) deletes `<com_gamedir>/qconsole.log` at start: `DeleteFileA` through the CRT's `_unlink` (0x10021d9e). After that, each console line is written by opening the file with `O_WRONLY|O_CREAT|O_APPEND` (0x109), writing that one line and closing it again (0x10022100). So the log on disk is complete up to the last printed line at every moment, and a `DOWNLOAD` mid-run cannot catch a half-written buffer. `com_gamedir` (0x10e49d20) should place it at `E:\GAMES\HalfLife1\valve\qconsole.log` (**verify** the folder in the VM).
   - The banner reads `Half-Life %i/%s (hw build %d)` or `(sw build %d)`.
   - At init, `GL_VENDOR:` and `GL_RENDERER:` are printed with `Con_DPrintf`, so they appear only at `developer` > 0.
   - The console command `gl_dump` (handler 0x10032030) prints `GL Vendor: %s`, `GL Renderer: %s`, `GL Version: %s` and `GL Extensions: %s` with `Con_Printf`. `sw.dll` has no `gl_dump`.
9. **Per-vendor config.** A vendor `3Dfx` with `Voodoo(tm)` gets `hw/3DfxVoodoo1.cfg`, `Voodoo^2` gets `hw/3DfxVoodoo2.cfg`, and any other 3Dfx gets `hw/3Dfx.cfg`. Direct3D gets `hw/d3d.cfg` (`gl_ztrick 0`, `gl_polyoffset -0.001`) plus `hw/opengl.cfg`, which is not in the tree. MiniGL 1.45 and 1.48 **both** report `3Dfx Interactive Voodoo^2(tm)` on .243 (`results/batch_20261221-165820_mgl1221`), so they get the same config, and **the renderer string cannot tell them apart**. Only the md5 of the staged file can.
10. **No swap-interval control.** `hw.dll` has no `gl_vsync`, `wglSwapIntervalEXT` or `swap_control` string, so vsync is the MiniGL's default. Both Glides read `FX_GLIDE_SWAPINTERVAL`: 3dfx's has the string, and ours reads it at `glide2x/cvg/glide/src/gpci.c:768`.
11. **No demo ships.** This was checked case-insensitively in four places:
    - the tree on disk;
    - every pak (`pak0.pak` holds 111 maps and no `.dem`);
    - `Files/Games/Benchmarks & Tech Demos`;
    - `find -iname '*.dem'` over `Files/Games` and `Files/Games-Library` (only Descent 1/3 and SWOTL demos).

    The format is `HLDEMO` with a protocol check (`ERROR: demo protocol outdated`), so a demo has to be recorded with this same engine.
12. **Maps.** `pak0.pak` has `c0a0`-`c0a0e` (the tram ride; `liblist.gam` `startmap "c0a0"`), `c1a0`..., `t0a0`... and the DM maps `boot_camp bounce datacore lambda_bunker snark_pit stalkyard subtransit undertow`. `valve\maps` adds `crossfire frenzy rapidcore`.
13. **Command-line switches.** `hl.exe` has `-nosierra -full -windowed -startwindowed -gldrv -d3d -soft -gamegauge -toconsole`. The engines have `-nosound -condebug -noquit -nocdaudio -toconsole -console`. The cvars needed exist: `con_notifytime`, `wait`, `alias`, `bind`, `echo`, `version`, `fps_max`, `host_framerate`, and the `gl_*` set (`hw.dll` only).

Earlier evidence that this design relies on:

- `docs/evidence/2026-10-03-243-metal-pass/`: "Half-Life - 3dfx Voodoo" ran on .243 from its own `.bat`, raised no dialog, and closed by `UIKEY TILDE`, `TEXT:quit`, `RETURN`. That is a console quit proven on this box, followed by `glreset9x` "OK". TFC and DMC behaved the same way.
- `results/batch_20261221-165820_mgl1221`: Quake II demo1 at 640x480 on .243 with sound off (`s_initsound 0`). 1.45 read 29.3/29.1 fps over our Glide (`12edd324`, the build before `79b8644c`) and 29.4/29.7 over 3dfx's. 1.48 read 30.5/30.2 and 30.6/30.6. The tree's own `332ee07b` read 29.2/29.0 and 29.3/29.1. That is +3-4 % for 1.48, with runs repeating within about 1 %. The renderer string was `3Dfx Interactive Voodoo^2(tm)` for 1.45 and 1.48 alike.

## 3. Q1: timing GoldSrc 1.1.0.8 with nobody present

### 3.1 The method: `timedemo` of our own demo

- `timedemo` over `gg`, for four reasons:
  - The demo's frame count is fixed, so every run renders the same frames, the way Quake II's `timedemo 1` does.
  - Its finish never calls `Host_Quit_f`, so it cannot open the quit-prompt dialog.
  - It is not capped by `fps_max`.
  - Both `hw.dll` and `sw.dll` have it.
- `gg` with `-noquit` stays available as an optional diagnostic, because it gives the min/max/per-second spread. It is used only after the VM shows that it prints and does not quit or raise a dialog. With `-noquit` added, the GL game line is 122 characters, still inside the limit.
- The scene is `c0a0`, the tram ride. The game scripts the movement, so the recording needs no input at all, and it is the scene every Half-Life player has seen. It stays inside one map: the recording stops **before the first tram changelevel**, so no level load lands in the timing. A second demo on a DM map, driven by `+forward`/`+left` aliases, is optional if one heavier open scene is wanted.
- Length: record at `fps_max 25` for about 45 s, which gives 1,000-1,200 frames. The VM's recording rate sets the frame count, and timedemo then renders every recorded frame. At .243's expected 20-30 fps that is about 40-60 s of measurement per run. Quake II's `demo1` is 688 frames.
- Name: `v2hl1.dem`, an 8.3 name. The runner puts it in `valve\` for the run and deletes it afterwards.
- Where the demo is kept: on the share, **not in git**, at `Files/Games/Benchmarks & Tech Demos/Half-Life 1.1.0.8 - v2hl/v2hl1.dem`. Write it with `scripts/fleet/sharewrite.py put`, read it back through `/mnt`, and add a README.txt beside it. Pin its md5 in the plans. That folder is outside `Games-Library`, so writing to it triggers no autodeploy. `results/hl1222/` keeps the md5, size and header/directory dump.

### 3.2 Recording it (XP build VM only, through `~/retro-vm/vmagent.py` at 127.0.0.1:19898; never the Win98 VMs)

There is no Wine on this host, and the demo must come from the same `hl.exe`/`hw.dll`/game DLL.

1. **Check the VM is free.** Other sessions use it. Run `vmagent.py` `PROCLIST` and look for no installer or tree copy in flight. Do not reboot it without a reason.
2. **Move the tree in without slirp SMB**, which corrupts large files (CLAUDE.md):
   - On the host, build a FAT32 image with a partition table holding `HalfLife1` (`sfdisk` + `mkfs.fat --offset 2048`, `mcopy -i img@@1M`) and an md5 manifest.
   - Hot-plug it from `~/retro-vm/mon.sock` (`drive_add 0 if=none,id=hl1,file=...,format=raw`, then `device_add usb-storage,id=hlu,drive=hl1`).
   - Copy it to the guest with `xcopy ... < nul`, or run it from the USB disk.
   - Verify it with `~/retro-vm/ut2003/tools/md5tree.exe` by **file count, bytes and md5**. Never trust `xcopy`'s "File(s) copied" line.
3. **Merge the tree's own `install.reg`** with `regedit /s`, as GAMESYNC would. It holds a CD-key value, which must never be printed.
4. **Write `valve\v2rec.cfg` and launch the recording.** The cfg is:

       fps_max 25
       con_notifytime 0
       skill 1
       map c0a0
       w100 ... (frame-counted wait aliases until the client is active)
       record v2hl1
       w100 x 11  (about 1,100 frames)
       stop
       quit

   Launch with `hl.exe -nosierra -soft -windowed -w 640 -h 480 -nosound -nocdaudio -condebug +exec v2rec.cfg`. Watch it on VNC `:5`.

   If `record` comes too early, the log says so. In that case lengthen the first wait.
5. `DOWNLOAD` `valve\qconsole.log` and `valve\v2hl1.dem`. On the host, parse the `HLDEMO` header and directory, using the published layout (verify it against the file):
   - an 8-byte magic, the demo and network protocols, the map name [260], the game folder [260], the map CRC and the directory offset;
   - directory entries of 92 bytes: type, description[64], flags, CD track, time, frames, offset, length.

   Accept the demo only if the header names **map `c0a0`** and the directory holds **the LOADING entry plus exactly one playback entry, with a frame count**. Shorten and re-record if a changelevel was caught.
6. **Verify in the VM** (software renderer) before .243 sees any of it:
   - [ ] the folder `qconsole.log` lands in (`valve\` or the tree root). The code writes each line with open, append and close, so one `DOWNLOAD` mid-run should read it whole; confirm that once;
   - [ ] `timedemo v2hl1` prints the frames line in the format of item 6. Two runs give **the same frame count**. The game then stays at the console or menu.
   - [ ] `bind F12 quit` + `UIKEY F12` exits cleanly with no `#32770` in three states: after the demo, at the menu, and with the console down;
   - [ ] what `gg v2hl1` with `-noquit` prints, and what it does without `-noquit` (clean exit, or the quit-prompt dialog);
   - [ ] with `host_framerate 0.04`, the snapshot `wait` chain of section 5 writes `c0a0NNNN.bmp` at the same frames in two runs with **identical md5s**. The software renderer is deterministic, so identical files prove the moment is fixed. Run it once without `host_framerate` as well, to see how far the frames drift apart;
   - [ ] `gl_dump` under `sw.dll` prints only "Unknown command";
   - [ ] the `HKCU\Software\Valve\Half-Life\Settings` values the game writes at start and exit (`EngineType`, `EngineMode*`, `Screen*`, `EngineD3DDevice`).
7. Detach the image (remove it in the guest, then `device_del hlu`). Publish the demo as in 3.1, and save the VM's evidence in `results/hl1222/vm/`.

### 3.3 Before any Direct3D timing: prove which device drew

Run one untimed `-d3d` cell at the end of the first batch on .243:

- Before it, `REGREAD HKLM Software\Microsoft\Quake`: `Emulation` must be absent or 0.
- Use `--timeout 900`, because the RGB emulator may run at 1-3 fps.
- Read the evidence:
  - `GL Vendor: Microsoft Corp.` and `GL Renderer: Direct3D` from `gl_dump`, and every `Wrapper:` line;
  - **one agent `SCREENSHOT` taken mid-demo**, a deliberate poke, which is why this run is not a timing;
  - `DISPLAYCFG get` afterwards, which must show the desktop mode unchanged.
- How to read it:
  - The game frame shows in a GDI screenshot: the Cirrus primary drew it. The answer is then "Direct3D cannot reach the Voodoo 2 in GoldSrc 1.1.0.8". Record it and drop the arm.
  - The desktop or black shows, with a Voodoo-class fps: it reached the Voodoo 2. Time (d) as in section 6.
  - The run fails at init, with a dialog closed by its own button: record that and drop the arm.

## 4. Q2: reading the result back without `EXEC type`

- **Where it prints:**
  - `timedemo` prints to the console. `-condebug` copies the console to `<com_gamedir>\qconsole.log`, which is `valve\qconsole.log`, and is deleted at each start.
  - `gg` also writes `fps.txt` in the current folder, which is the tree root, because the batch `cd`s there.
  - `gl_dump`, `version` and each bare cvar name (which prints `"name" is "value"`) come from the run's cfg. That puts the renderer and the effective settings into the same log.
- **How v2run.py does it for Quake II** (committed `v2run.py`):
  - `+set logfile 2` is set early, so `baseq2\qconsole.log` exists from start-up.
  - `Box.read()` is the agent's `DOWNLOAD`. `Box.exists()` is `DIRLIST` of the parent folder.
  - It polls every `--poll` (8) s, up to `--timeout` (240), until `Q2_FPS_RE` matches. It then parses `GL_RENDERER: (.*)` and `setting mode`. It never uses `EXEC`.
- **For HL:** the same `DOWNLOAD` of `valve\qconsole.log`, plus `fps.txt` when gg is used. The changes:
  - Use the regexes below.
  - Add **a quiet window**. After `LAUNCH`, send no agent command for `--quiet-for` seconds. The value is the untimed warm-up's launch-to-frames-line time x 1.15. Only then poll every 8 s. That honours "do not poke the box during a timed run". `results.json` records how many polls came before the frames line, and any above zero gets a `!!!` note.
  - Expect a timeout of 600-900 s: HL starts slowly on a P166, and the software and D3D arms are slow too.

      HL_FPS_RE    = r"(\d+) frames ([\d.]+) seconds ([\d.]+) fps"
      HL_BANNER_RE = r"Half-Life (\d+)/(\S+) \((hw|sw) build (\d+)\)"
      HL_VENDOR_RE = r"GL Vendor: (.*)"         # gl_dump
      HL_RENDER_RE = r"GL Renderer: (.*)"
      HL_CVAR_RE   = r'"(\w+)" is "([^"]*)"'
      HL_GG_RE     = r"([\d.]+) Half-Life v(\S+)" ; r"(\d+) Min" ; r"(\d+) Max"

- **Proving what drew each run** (`results.json`, with a `!!!` note for anything not proven):

  | proof | how |
  |---|---|
  | engine | the banner says `hw build` or `sw build` |
  | API and vendor | `gl_dump`: `3Dfx` / `Voodoo^2(tm)` for (a)-(c), `Microsoft Corp.` / `Direct3D` for (d), no GL lines for (e) |
  | which MiniGL | the md5 of the file `-gldrv` named, read back from the box (1.45 = `d3d7c67f`, 1.48 = `4cfb7da7`) |
  | which Glide | `FX_V2_TRACE` lines for ours (v2run already flags "our glide2x staged and no trace came back"). For 3dfx's: no game-local `glide2x.dll` in the root (`DIRLIST`), and the md5 of SYSTEM's `GLIDE2X.DLL` read once per batch. |
  | device for (d) | section 3.3 |
  | mode | the registry values the runner wrote and read back, plus the `Screen*`/`EngineMode*` values the game wrote at exit |

## 5. Q3: photographing a frame for each renderer

| method | (a), (b): MiniGL over 3dfx's Glide | (c): MiniGL over our Glide | (d) `-d3d` | (e) software |
|---|---|---|---|---|
| GoldSrc `snapshot` at fixed demo frames | **yes**: the front buffer through 3dfx's `grLfbReadRegion` (item 7) | **yes**: the same call into OUR `grLfbReadRegion` | yes: the wrapper's read path (no `glide2x` loaded) | yes: the 8-bit framebuffer |
| `FX_V2_SHOT_SWAPS` (our Glide's back buffer at listed swaps) | no | **yes**, as a cross-check of the snapshot path | no | no |
| `tools/g2shot` (a proxy `glide2x.dll` with 3dfx's renamed to `G2STOCK.DLL`) | **yes**, as a cross-check. `hw.dll`'s `GetModuleHandleA("glide2x")` finds the proxy, which forwards to the real Glide. | not needed | no | no |
| agent `SCREENSHOT` (GDI) | no: the Voodoo 2 drives the monitor through the passthrough | no | **yes, if it drew on the Cirrus**. This is the device test of 3.3. | yes |

- **Fixed frames.** `timedemo` advances exactly one demo frame per rendered frame, and the command buffer runs once per frame. So a `wait` chain started on the line after `timedemo` takes snapshots at the same demo frames in every renderer.
- **The same demo frame is not yet the same moment.** The GLQuake shots showed that Quake moves entities by real frame time, so frame N is a different moment in every run. Only with the game clock fixed (`+host_framerate 0.02 +con_notifytime 0`) did all runs show the same view (README, the GLQuake 1.48 section). GoldSrc has the same `host_framerate` cvar. So HL shot runs set `host_framerate 0.04`, the demo's recorded frame time at `fps_max 25`, and timing runs never set it. The shot cfg:

      alias w10  "wait;wait;wait;wait;wait;wait;wait;wait;wait;wait"
      alias w100 "w10;w10;w10;w10;w10;w10;w10;w10;w10;w10"
      alias s1 "w100;w10;w10;snapshot;s2"     // frame ~120, then every 120
      ...
      alias s8 "w100;w10;w10;snapshot"
      timedemo v2hl1
      s1

  Item 6 of 3.2 checks this determinism in the VM. Before a shot run, the runner lists `valve\c0a0*.bmp`. Afterwards it downloads only the new files, deletes them, and checks they are gone. **A shot run is never a timing.**
- **Comparing.**
  - Use `q1shots.py compare`: `frame_diff` with an 8-level threshold, matched against frames n-1, n and n+1, because double and triple buffering can be one swap apart (the g2shot README). Adapt its file pattern to `c0a0NNNN.bmp`.
  - The bar is Quake II's result for 1.48 against that tree's own MiniGL (`332ee07b`) over our Glide: frames 245-276 matched with a median of 0 pixels more than 8 apart, at most 11 of 307,200 (README, the 1.48 section).
  - (d) and (e) are different renderers, so they are judged by eye, not by pixel count.
- **What none of these see.** The gamma table and the video filter are invisible to every capture (`README.md`: "before the video filter and the gamma table"). So the gamma question of item 4 is handled in two parts:
  - **For the runs:** every GL arm's `RUN.BAT` sets `SSTV2_GAMMA=1.000000` (v2run's `--env`), which is the value `hw.dll` itself sets. It changes nothing for 3dfx's Glide, which gets the same value from `hw.dll` anyway. It makes our Glide see that value from process start, whatever msvcrt does. Both Glides then render HL at the same gamma, and gamma costs no speed.
  - **For shipping (c):** find out which gamma our Glide picks when the plain launcher runs it. That needs one trace line in our Glide's `init/gamma.c` that logs the user gamma it settled on (a build change), or the user's eye at the monitor, which belongs with decision 12's monitor session. If ours misses the value, a shipped (c) needs either the same `set` line in the generated launcher or the `GetEnvironmentVariableA` fix proposed in quality.md (line 305).

## 6. Q4: the matrix

All cells run at 640x480x16. The registry is set exactly as `HLV9X.REG` sets it, and the command line is the launcher's own `hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole` plus `-nocdaudio -condebug [-nosound] +exec v2hl.cfg`:

- `-nocdaudio` is a deliberate change from the launcher, recorded in every result. The demo's `cd` commands would otherwise spin up whatever disc is in .243's drive mid-timing, and that is box state nobody can see remotely.
- Each game line must fit COMMAND.COM's 127 characters (`run_bat()` refuses one over 126):

| arm | game line | chars |
|---|---|---|
| (a) 1.45 as staged | `hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg` | 114 |
| (b) 1.48 | `... -gldrv mgl148.dll ...`: 1.48 is staged beside the exe as `mgl148.dll` through `--gl-dll`, so the staged `3dfxgl.dll` is never overwritten | 114 |
| (c) M* over our Glide | (a) or (b)'s line, plus our `glide2x.dll` staged in the tree root through `--dll` (the build Quake II runs, `79b8644c`; rollback `5d329798`) | 114 |
| (d) | `hl.exe -nosierra -full -d3d -w 640 -h 480 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg` | 97 |
| (e) | `... -soft ...` | 98 |

Without `-nosound` each line is 9 characters shorter. 800x600 has the same length.

**The two conditions** (the brief's "sound as the launcher runs it, and off", made into two complete settings):

- **As played:** sound as staged (`hisound 1`, `volume 0.8`), and vsync left to the MiniGL default, because `hw.dll` cannot set it. This is the number the player gets.
- **Renderer only:** `-nosound`, plus `FX_GLIDE_SWAPINTERVAL=0` for (a)-(c). This is the renderer's own cost. The Quake II bench measures the same way: sound off, and `gl_swapinterval 0` in `bench_cfg()`. (GLQuake's 1.48 rows were measured as its launcher runs it.)
- Why both:
  - On this box the two conditions have already disagreed. In Quake II, 1.48 saved 1.4 ms a frame with sound off (+4.3 %, `mgl1221`), but only 0.5 ms with the launcher's DirectSound (+1.2 %). Why the saving shrinks is not known (`voodoo2/README.md`, the 1.48 section).
  - Sound is a large share of the frame: 22 kHz 16-bit costs 14 % in Quake II on this box (README, the sound-path table).
  - On a P166 at 20-30 fps, double-buffered vsync at 60 Hz rounds frame times up to whole 16.7 ms steps. That can hide or invent a 3-4 % difference between MiniGLs. With vsync on, a MiniGL that opens three buffers can win in a way the player really sees (README: "MiniGL | buffers it opens").

**The batches**, all in one boot (this campaign allows no reboot):

| batch | runs (W = an untimed warm-up or smoke run) | why |
|---|---|---|
| H1 | W(a, renderer only) -> renderer only: `a b e e b a` -> as played: `a b e e b a` -> the (d) proof of 3.3 | It compares the MiniGLs and sets the floor. The warm-up proves the quit path on metal and gives `--quiet-for`. The renderer-only block comes first: it is the comparison that decides M*, and a run with no sound cannot leave DirectSound degraded if it has to be killed. |
| decide M* | | **1.48, unless 1.45 is faster beyond noise** (every 1.45 run above every 1.48 run, the rule that moved Quake and Hexen II) **or 1.48's picture is worse.** A tie goes to 1.48, so one MiniGL pin serves Quake, Quake II, Hexen II and Half-Life. |
| H2 | W(c smoke, trace on) -> renderer only: `x c c x` -> as played: `x c c x` | x is M* over 3dfx's Glide and c is M* over ours. x also repeats an H1 arm, which serves as a drift check. |
| S (shots) | one untimed shot run each of a, b, c (with `FX_V2_SHOT`), x (with g2shot), e, and d if it reached the Voodoo | the picture comparison of section 5 |
| H4 | renderer only: `v640 v800 v800 v640` -> as played: the same | The winning arm v at 800x600x16, the Voodoo 2's largest single-card mode (even three colour buffers + Z fit: 3.84 MB of its 4 MB framebuffer). Glide arms only. In Quake II the box was CPU-bound and 800x600 cost nothing (README). |
| (d) timing | `x d d x` in both conditions | **only if** 3.3 proves `-d3d` drew on the Voodoo 2 |

- **Count.** 28 timed runs (H1 12, H2 8, H4 8) and 8-9 untimed ones (two warm-ups, the (d) proof, 5-6 shot runs): 36-37 in all. At about 3-4 min each (P166 start, about 45 s of demo, quit), plus up to 15 min for the (d) proof, that is about 2-2.75 h. The optional (d) timing adds 8 runs. The 240-minute hold covers it, and `v2batch.py` refreshes it before every cell.
- **The decision rule.** Faster means every run of one arm is above every run of the other, in both conditions. Anything less is reported as "no difference measured". The winner is the fastest **as-played** arm whose picture is equal or better: by the pixel bar for (a)-(c), and by eye for (d) and (e).
- **Period reviews.** This demo is ours, so its numbers are not directly comparable with 1998-99 review figures. Those reviews used their own demos. Do not source such a demo from the internet without asking.

## 7. Q5: the runner

### 7.1 What v2run.py cannot do for HL today

These parts are Quake II only:

- `Q2_FPS_RE` (`frames, ... seconds:`), `Q2_MODES`/`gl_mode`, and the `+set` command line in `game_args()`;
- `bench_cfg()` (`demomap`, `nextserver`) and `fleetres_cfg()`;
- the `baseq2\` paths for `config.cfg`, `qconsole.log` and `bench.cfg`;
- the image name `QUAKE2.EXE`;
- the `GL_RENDERER:` parse;
- the quit chain, which types `quit` in two ways and then kills;
- `v2batch.py`'s `baseq2\config.cfg` downloads before and after.

These parts carry over as they are:

- `Box` (command, `DOWNLOAD`/`DIRLIST`, `PROCLIST`, `put` with read-back, `WINLIST` `#32770` checks);
- `run_bat()` with its 126-character guard;
- `gl_dll_stage()` (a fresh 8.3 name; `3dfxgl` is refused) and `extra_stage()` (for g2shot's `G2STOCK.DLL`);
- the save, stage, restore and verify of game-local DLLs;
- the `HWPROFILE` record;
- the quiesce: `RETRO_CHAT.EXE` is stopped before the run and relaunched after it;
- `DESKFIX9.EXE` after the run (the `HalfLife1` root has its own copy), and `win9xclose` for leftover DOS boxes;
- the trace and shot fetch;
- `run_checks()` (`MINIGL_RENDERERS` already includes `Voodoo^2(tm)`);
- `results.json`.

### 7.2 `--game hl`: the specification

**When.** `v2run.py` and `v2batch.py` carry another agent's uncommitted mglx work in this same worktree (about 360 lines). Add the profile once that work is committed. If the HL batch cannot wait, write `voodoo2/hlrun.py` that imports v2run's helpers and changes nothing in v2run, then fold it in later.

1. **A `GAMES` profile table**, with `--game {q2,hl}` defaulting to q2. The q2 profile holds today's constants, unchanged.

   The hl profile:

   | key | value |
   |---|---|
   | exe / image | `hl.exe` / `HL.EXE` |
   | `--game-dir` default | `E:\GAMES\HalfLife1` |
   | moddir | `valve` |
   | log | `valve\qconsole.log` (and `qconsole.log` in the root as a fallback until the VM settles it) |
   | result | `HL_FPS_RE` |
   | renderer | `HL_RENDER_RE` / `HL_VENDOR_RE` / `HL_BANNER_RE` |
   | config | `valve\config.cfg` |
   | bench file | `valve\v2hl.cfg` |
   | timeout | 900 |

2. **New options.** `--renderer {gl,d3d,soft}`, `--nosound`, `--hl-demo PATH` (its md5 is pinned and it is staged in `valve\`), `--shots-at N,N,...` (the snapshot chain, which also sets `host_framerate 0.04`), and `--quiet-for SECONDS` (default 0 keeps Quake II's polling as it is). The existing options carry over:
   - `--gl-driver`/`--gl-dll` map to `-gldrv <name>.dll`;
   - `--dll` stages our `glide2x.dll` in the tree root;
   - `--stage` stages g2shot's `G2STOCK.DLL`;
   - `--env` handles `FX_GLIDE_SWAPINTERVAL=0`, `SSTV2_GAMMA=1.000000` (every GL arm, section 5) and g2shot's variables;
   - `--mode WxH` sets `-w/-h` and the registry.
3. **`v2hl.cfg`**, written for each run and deleted afterwards:

       con_notifytime "0"          // no console lines drawn over the demo (shots, cost)
       developer "0"
       bind "F12" "quit"           // single-word quit: argc 1, the clean exit
       echo V2HL begin
       version
       gl_dump
       fps_max
       host_framerate
       gamma
       brightness
       texgamma
       lightgamma
       hisound
       volume
       gl_ztrick
       gl_overbright
       gl_dither
       gl_spriteblend
       gl_polyoffset
       gl_max_size
       gl_round_down
       gl_picmip
       gl_keeptjunctions
       gl_lightholes
       gl_wateramp
       gl_palette_tex
       r_dynamic
       <--cvar overrides>
       [host_framerate 0.04 when --shots-at]
       timedemo v2hl1
       [s1 when --shots-at]

   It contains no `quit` of its own, so a demo's end never reaches `Host_Quit_f` with two words. The tree's `valve\valve.rc` runs `language.cfg`, `joystick.cfg` and `autoexec.cfg` and then `stuffcmds`, so `+exec v2hl.cfg` runs after every staged config and its settings win. `valve.rc` starts no attract-mode demos.
4. **Registry.**
   - Before the run, `REGREAD HKCU Software\Valve\Half-Life\Settings` and keep every value. That key is **shared with every GoldSrc title on the box**, including the `CounterStrike16` tree.
   - Write `ScreenWidth/Height/BPP` and `EngineModeW/H/BPP` for the mode, using the five-token `REGWRITE`, and read each one back.
   - After the run, put back every value that changed and read it back. That includes `EngineType`: `hl.exe` writes it from the switch at every start, so a `-soft` or `-d3d` run leaves 1 or 3 behind. **Never use `REGDELETE` there**: it deletes the whole key, recursively. A value that is new after the run is reported, not deleted.
5. **Files.**
   - Save `valve\config.cfg` (HL rewrites it at quit, including the F12 bind) and put it back afterwards, md5 checked.
   - Delete `qconsole.log` and `fps.txt` before the run.
   - Upload the demo and the cfg with read-back.
   - Afterwards, remove the demo, the cfg, `qconsole.log`, `fps.txt` and new snapshots, and check that each is gone.
   - **After every run, `DIRLIST` the tree root and fail loudly on any `glide2x.dll`, `glide3x.dll`, `G2STOCK.DLL` or `mgl*.dll` left behind.** One left in `HalfLife1` would silently change every HL, TFC and DMC Voodoo launch on the box. GAMESYNC never deletes, so nothing else would remove it.
6. **Quitting.**
   1. Once the frames line is in, check that `WINLIST`'s foreground is HL's window and not a `#32770`. Then send `UIKEY F12` and wait up to 30 s for `HL.EXE` to exit.
   2. If it has not exited, send `UIKEY TILDE`, `TEXT:quit`, `RETURN` (the 2026-10-03 path).
   3. If it still has not exited, check for a fault dialog. If there is one, close it with its own button (`wintext9x` lists the buttons) and never `PROCKILL` a faulted process. Otherwise `PROCKILL`, then run `glreset9x` (`LAUNCH C:\RETRO_AGENT\GLRESET9.EXE`, then `DOWNLOAD C:\RETRO_AGENT\GLRESET.TXT`), and mark the run `killed` so that `v2batch.py` stops the batch.
7. **`results.json`** adds:
   - `game`, `renderer`, the banner, the GL vendor and renderer, and the cvar values;
   - the MiniGL name, md5 and label;
   - the Glide (SYSTEM or ours, with its md5);
   - the `condition` (sound and vsync);
   - the dialogs before and after, the quit method, the poll count before the frames line, and the restore check.
8. **`v2batch.py`.**
   - Take the game from the plan's `common` (`--game hl`) and use that profile's config path.
   - The summary gains renderer and MiniGL columns.
   - Stop-at-first-kill stays as it is.
   - **No `--reboot` in this campaign.**
   - Before each cell it waits for GAMESYNC to be idle and refreshes the hold, as it already does.
9. **Tests**, all host-only, in a new `tests/python/test_v2run_hl.py`:
   - [ ] the q2 profile builds byte-identical `RUN.BAT`, `bench.cfg` and command lines to today's (a golden check);
   - [ ] every HL arm's game line is 126 characters or fewer and holds the expected switches;
   - [ ] `HL_FPS_RE` parses `1100 frames 45.678 seconds 24.082 fps` and not Quake II's line, and the reverse for `Q2_FPS_RE`;
   - [ ] the banner, `gl_dump` and cvar regexes parse sample lines;
   - [ ] the registry mode for 640x480x16 equals `stage-win9x.HL_REG`'s values, parsed from the generator;
   - [ ] `v2hl.cfg` binds F12, ends with `timedemo`, holds no bare `quit`, and rejects quotes in `--cvar` values;
   - [ ] the after-run root check flags a leftover `glide2x.dll` and `mgl148.dll`;
   - [ ] `--gl-dll` still refuses `3dfxgl`.

   The tests that touch the runner today must stay green: `test_v2run_gl_dll.py`, `test_v2run_proves_its_driver.py`, `test_q2_bench_nextserver.py`, `test_q2_renderer_once.py`, `test_g2shot.py`, `test_q1shots.py`, `test_voodoo2_glide_fixes.py`, `test_win9x_voodoo.py` and `test_stage_win9x.py`. In this worktree on 2026-12-22, with the other agent's changes in place, they gave 513 passed and 3 skipped.

### 7.3 Before a batch on .243 (preflight, all read-only)

- `PING`.
- `REGREAD HKLM Software\RetroAgent`, then read `PciRescueBoot` from it. The Voodoo 2 must have a live devnode with BAR0 assigned before any Glide run, because Glide on a BAR0-0 Voodoo maps the board over RAM. `glreset9x` must not run otherwise.
- `HWPROFILE`, for the DirectX version and to confirm 7.0 is present.
- `PROCLIST`, compared against the batch's first run. A new CPU user gets a `!!!` note. `retro_chat` is stopped for each run by v2run, as it is for Quake II.
- `WINLIST`, which must show no `#32770`.
- `GAMESYNC STATUS`, which must be idle.
- `DIRLIST` of the HL root, which must hold no game-local Glide or MiniGL to start with.
- The md5 of SYSTEM's `GLIDE2X.DLL`, once per batch. It is 226 KB, so a `DOWNLOAD` is fine; for large files use `hash9x` instead.

## 8. Q6: the library side

**How the launchers are made.** `scripts/fleet/stage-win9x.py` lines 765-864:

- `HL_MINIGL` is `{"lib": "CounterStrike16/gldrv/3dfxgl.dll", "md5": "d3d7c67f..."}`.
- `HL_REG` is `HLV9X.REG`: `HKCU\...\Settings` 640x480x16.
- `hl_bat()` writes `if exist HLV9X.REG start /w regedit /s HLV9X.REG`, then `start /w hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole[ -game tfc|dmc]`. `voodoo_bat()` wraps it with the `GLIDE2X.DLL` check, `DESKFIX9` and `cls`.
- `HALFLIFE1` holds:
  - `copies` `{"DESKFIX9.EXE", "3dfxgl.dll": HL_MINIGL, "gldrv/3dfxgl.dll": HL_MINIGL}`;
  - `files` `{"HLV9X.REG": HL_REG}`;
  - three Voodoo `.bat`s (Half-Life, Team Fortress Classic, Deathmatch Classic);
  - `requires`: `GLIDE_RULE` (`glide` capability + `max_os win9x`) on the three, `NT_ONLY` on the five cmd.exe launchers, and `DX7_TOP`.

  It is written through `libwrite.py`, with `launch.txt` last. Opposing Force and Blue Shift have no Voodoo launcher (`KNOWN-BROKEN-bshift-and-gearbox.txt`).

**Where a change would be declared, and who it reaches:**

- **A different MiniGL** (if (b) wins):
  - Set `HL_MINIGL = MINIGL_148`. Both copies follow, because the generator writes them from the one pin.
  - Update `HL_HEADER` (52 imports becomes 53, "Kingpin's MiniGL 1.48") and the notes.
  - Add `test_half_life_carries_the_same_minigl_1_48` next to the Quake, Quake II and Hexen II tests (`sw9.HALFLIFE1["copies"]["3dfxgl.dll"] is sw9.MINIGL_148 is sw9.Q2_MINIGL`).
  - Regenerate the share with the generator, never by hand, and keep `test_the_share_is_what_the_generator_makes` green.
  - Then run purge, GAMESYNC and a file md5 check on .243, and push it to every box (the staged-game loop).
  - **Reach.** GAMESYNC copies whole trees, so every box with `HalfLife1` gets the file: the XP and 7 boxes, .243, and the games-only boxes. The gate hides only the Voodoo shortcuts, which go to Win9x boxes with Glide: .243 and the W98BUILD VM's 86Box Voodoo 2.
  - On NT boxes the file is inert. Their launchers pass `-gl` with `EngineGLDriver=Default`, which means `opengl32`. The MiniGL loads only if someone picks "3Dfx Mini Driver" in HL's video options (`gldrv/drvmap.txt`). No Voodoo 1/2 MiniGL is known to work on .124 (V5 6000, g2on3 `glide2x` in system32): the GLQuake and Hexen II launcher notes record the MiniGL then in those trees failing `wglCreateContext` there before it called `grSstWinOpen` (glide2probe, 2026-09-28). Neither 1.45 nor 1.48 has been tried on .124 under HL. The one import 1.48 adds, `_grTexMaxAddress@4`, is exported by g2on3 (`vcr-kmd/evidence/perf_1217/g2on3/glide2x_g2on3_79983c9.dll`), so the swap cannot add a load failure there.
  - TFC and DMC load the same root file, so they change too, with the valve demo as their only evidence. Say so in the commit.
- **Our Glide** (if (c) wins):
  - **Never as a live `glide2x.dll` in `HalfLife1`.** It would reach every box with the title. Through GoldSrc's `glide2x` probe and its direct `GetModuleHandleA("glide2x")` paths, it would shadow .124's and .143's system Glide inside the HL process. Our CVG Glide is Voodoo 2 only. This is the INERT NAMES rule in `stage-fleetres.py` (`glide_swap()`).
  - The route is **decision 11**, which is open and the user's to make. There are two options:
    1. **Box-local, like Quake II.** Generalise `tools/deploy_glide243.py` (`TARGET E:\GAMES\Quake2Win9x\glide2x.dll`) to a per-title target, `E:\GAMES\HalfLife1\glide2x.dll`, outside the library, with its rollback.
    2. **An inert library name, copied in by the launcher on a Voodoo 2 only.** That needs a new gate: `GLIDE_RULE` cannot tell a Voodoo 2 from a Voodoo 3 or Banshee, and COMMAND.COM has no `reg.exe` to read PCI ids. It would take a new agent capability (for example `voodoo2`, from `121A:0002`) or a small helper exe.
- **A Direct3D launcher:** only if 3.3 proves the Voodoo 2 and (d) wins, which is unlikely. It would need `DX7_TOP` (already declared) and would reach the same Win9x Glide boxes through `GLIDE_RULE`.
- **800x600:** change both `HL_REG` and `hl_bat()`'s `-w/-h`. All three Voodoo launchers share them. Decision 12 asks this for Quake II, where 800x600 cost nothing because the box is CPU-bound. HL's answer waits the same way: the user sees 800x600 on .243's monitor before an 800x600 launcher ships.
- **The shared registry key.** `HKCU\Software\Valve\Half-Life\Settings` serves every GoldSrc title on a box. The Voodoo launchers merge `HLV9X.REG` before each start, and the runner restores the key after every run (7.2 item 4).

## 9. .243 rules (from the brief, verbatim)

> one agent connection at a time, always closed gracefully (Win98 Winsock dies on RST); read
> files with DOWNLOAD, never EXEC type/find/findstr; keep EXEC to short commands; LAUNCH command
> lines under 127 characters; TCP timeouts >= 8 s; after a restart talk to :9897 until :9898
> answers; take a hold first: python3 scripts/fleet/deployhold.py hold 192.168.1.243 <minutes>
> "<why>" and release it at the end (deployhold.py release 192.168.1.243); do not poke the box
> during a timed run; check WINLIST for a #32770 dialog before and after every run and close it
> with its own button / UIKEY, never PROCKILL a faulted Win9x process; after a Glide game was
> killed rather than quit, run the glreset9x recovery the voodoo2 README describes; no real-DOS
> tests (rundos) at all; no REBOOT (if the box stops answering, stop and report). 3dfx drivers
> in SYSTEM are never changed; staging a DLL game-local for one run and putting the original
> back is fine (v2run does this and verifies it).

For this campaign: hold 240 minutes, for example `deployhold.py hold 192.168.1.243 240 "hl1222
Half-Life Voodoo 2 matrix"`. `v2batch.py` refreshes it before every cell. Release it at the end.
The `LAUNCH` line is v2run's `LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C C:\V2\RUN.BAT` (54
characters, including the verb). The game line lives in `RUN.BAT`, where it is checked against
126 characters.

## 10. Blockers, risks and open decisions

1. **There is no demo, so step 3.2 must come first.** It needs the XP build VM, which other sessions share. Check it is free first. There is no Wine on the host.
2. **Unverified details of this build**, each with a VM check in 3.2:
   - the quit path (`F12`, and gg's argument count);
   - where `qconsole.log` lands;
   - whether the frame count and the snapshot frames are deterministic.
3. **`-d3d` very likely draws on the Cirrus, not the Voodoo 2.** Two things point that way: `hw.dll` calls `DirectDrawCreate(NULL)`, and Valve's readme says "Half-Life does not support Direct3D on Voodoo cards" (item 5). One proof run settles it. If confirmed, the user's "Direct3D" question has the answer "not on this card in GoldSrc 1.1.0.8". That is Valve's answer in 1998 too, now measured.
4. **Runner timing.** `v2run.py` and `v2batch.py` hold another agent's uncommitted changes. The `--game hl` work waits for them to be committed, or goes into a sibling `hlrun.py`.
5. **No reboot is allowed.** The batch starts from whatever boot .243 is in. The Quake II lane used one clean boot per batch. A kill stops the batch, because DirectSound stays degraded until a reboot and the passthrough needs `glreset9x`. The remaining cells wait for a boot the user provides.
6. **The picture under our Glide.** `hw.dll` sets `SSTV2_GAMMA=1.0`. 3dfx's Glide sees it, and ours may not (item 4), which would make HL brighter under ours (1.30). No capture shows the gamma table. The runs equalise it with `SSTV2_GAMMA=1.000000` in `RUN.BAT`. Before (c) can ship, a trace line or the user's eye must settle what the plain launcher gets.
7. **Decision 11** (the Voodoo 2 deploy route beyond Quake II, which decides how our Glide could reach HL) **and decision 12** (800x600, asked for Quake II, the same question for HL) are the user's (`voodoo-cleanroom/docs/remaining-work.md`).
8. **Period comparisons** need the reviews' own demos. Ask before sourcing them.

## 11. Findings outside this design (reported, not changed)

- `Games-Library/HalfLife1/install.reg` comments that `EngineType 1` means hardware/OpenGL. `hl.exe` loads `sw.dll` for 1 (item 1). It does no harm while every launcher passes `-gl`, `-d3d` or `-soft`, and any box that starts `hl.exe` with no switch gets the software renderer. Fix the comment, and decide whether the value should be 2, in the library's own staging, not here.
- `Files/hl1110.exe` (86,022,604 bytes) sits at the share root and is most likely the WON 1.1.1.0 update. If the library ever moves off 1.1.0.8, the demo must be recorded again, because of the protocol check.
