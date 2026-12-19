# .243 (N5R5L9) Voodoo 2 survey, 2026-12-19: read-only, nothing changed on the box

I made one connection at a time on :9898, used only `DOWNLOAD`, `DIRLIST`, `REGREAD`, `HWPROFILE`, `SYSINFO`, `PCIRESCAN` (report only), `GAMESYNC STATUS` and `PROCLIST`, and ran no `EXEC`. The downloaded copies are in `/tmp/claude-1000/s/853737761776/scratchpad/s243/dl/` and `/tmp/claude-1000/s/853737761776/scratchpad/s243/titles/`. That is the scratchpad, so it is temporary; the next stage should copy anything it needs into `voodoo-cleanroom/voodoo2/results/`.

## Two things the next stages must know first

1. **GAMESYNC is running right now and has about 3 hours left.** `state=copying`, 64 %, 18 of 181 titles done, 42 gated, 13,163 of 20,445 MB, 0.63 MB/s, currently copying `Motorhead`, `failed_files 0`, `provisioned:false`, started at boot about 1,608 s earlier. A reboot now would abort it, and any benchmark taken now runs against SMB copy load on a 166 MHz CPU. The `E:\GAMES\Motorhead` tree is still partial (no `launch.txt` yet).
2. **3dfx's property-page DLL runs the system Glide 3 at every logon.** The HKLM `Run` value `Voodoo2` = `rundll32.exe 3dfxv2ps.dll,UpdateRegSettings`. I disassembled the export `UpdateRegSettings` (RVA 0x1480) in `3DFXV2PS.DLL` 4.12.01.0082:
   - it calls `LoadLibraryA("Glide3x.dll")` at VA 0x1c0014a3;
   - it resolves `_grGlideInit@0`, `_grGlideShutdown@0` and `_grGet@12`;
   - it calls `grGlideInit`, then `grGet(0xf, 4, …)`;
   - it writes the results to `HKLM\Software\3Dfx Interactive\Voodoo2\PropPage`.

   So **a system-wide `GLIDE3X.DLL` replacement executes unattended on every boot**, inside rundll32, possibly before the agent's PCI rescue. A hang or a bad hardware mapping there happens with nobody connected. Either keep Glide 3 game-local, or remove or neutralise that Run value as an explicit plan step. The same logon call is also an existing risk on a boot where the BIOS leaves BAR0 at 0.

## 1. System files (`C:\WINDOWS\SYSTEM`; `C:\WINDOWS\SYSTEM32` holds only `DRIVERS\`)

All of these are the 3dfx Voodoo 2 reference kit, installed by `INF\OTHER\3DFXV2.INF`. Every one is dated 1980-01-04 because of the dead CMOS clock.

| file | size | md5 | version / role |
|---|---|---|---|
| GLIDE2X.DLL | 226,304 | 33688d39d219b8531397665d5d57e455 | Glide 2.56.00.0459. Imports K32/ADVAPI32/USER32. LoadLibrary `3dfxspl2.dll` |
| GLIDE3X.DLL | 256,512 | d3adeab79052c96694c5f2a5c67e68f0 | Glide 3.03.00.0670 "for Voodoo^2". Loads `3dfxspl3.dll` |
| FXMEMMAP.VXD | 8,104 | f100ce266dbfd1cc1ee3bde59c4462e3 | "Fxmemmap MS Version 4.10.01.0015, Glide Version 2.5"; reads `HKLM\SOFTWARE\3Dfx Interactive\Shared\DisableP6WCfix` |
| FXOEM2X.DLL | 47,104 | 4147382f403e476034affb3fe210d3b5 | OEM hooks (`_fxoemInitMapBoard@4` …). Imports only K32 |
| 3DFXSPL2.DLL | 1,105,408 | b453996bc7985e7d1a8b48831daa7a7d | 3dfx splash 1.00.00.0004. Exports `_fxSplash@20`, `_fxSplashInit@24`, `_fxSplashPlug@16`, `_fxSplashShutdown@0`. **Imports 37 Glide 2 calls from `glide2x.dll`** (it draws through Glide) |
| 3DFXSPL3.DLL | 1,105,408 | 28cb18687ca97f0bc9ccd19770e49065 | Same four exports; imports about 43 Glide 3 calls from `glide3x.dll` |
| 3DFX32V2.DLL | 462,848 | 1c3a3001d642d355bd8ba5222dae31ab | "DirectX7 Driver" 4.12.01.1151, the D3D HAL. Imports DDRAW/K32/ADVAPI32/MSVCRT and opens `\\.\FXMEMMAP.VXD`. **It does not import Glide**, so a Glide swap does not touch D3D |
| 3DFX16V2.DLL | 12,112 | b5ed2b404ff39668b415d65d8d9864c3 | 16-bit DirectDraw half |
| 3DFXV2.DRV | 39,996 | 3429433c3b53abad27e0e3067c678c63 | DirectDraw driver (`DriverName=3dfxV2`) |
| 3DFXV2PS.DLL | 591,872 | 3bd60b166df07c340a22755a119956ad | Property page 4.12.01.0082 (the logon Glide 3 call above) |
| 3DFXVGL.DLL | 1,298,432 | 5ba4c7d7cdee3e0c7fd49187c4a0cc8c | 3dfx "OpenGL 1.1 Client Driver" 1.0.0.0508 ICD over glide3x. **Not registered**: `...\CurrentVersion\OpenGLdrivers` does not exist |
| OPENGL32.DLL | 753,808 | 9ba53a2b027528190d65de799bba3318 | Microsoft 4.00 (software) |
| GLU32.DLL | 140,224 | 5d17a6cc5aee495684e959f346a54dcf | Microsoft |
| MSVCRT.DLL | 266,293 | not hashed | dated 1998-07-29 (our cvg build takes stdio from it) |
| CSH.DLL | 50,176 | not hashed | redistributable used by the property page |

In `C:\WINDOWS`: `GLIDE2X.OVL` (228,196 B, DOS Glide), `VOODOO2.BMP` (481,078 B) and `VOODOO2.VAR` (68 B). None of these were hashed.

`3DFXV2.INF` (7,250 B, md5 3cba90fca066aeb2f851e2f998ad4b10): `Class=MEDIA`, section `[Voodoo]`. It writes the DirectDraw driver key and the `Run\Voodoo2` value; its `DelFiles` lists every file above.

## 2. PnP and registry

- `Enum\PCI\VEN_121A&DEV_0002&SUBSYS_00000000&REV_02\BUS_00&DEV_03&FUNC_00`: `DeviceDesc` "Voodoo2 3D Accelerator", `Class=MEDIA`, `Driver=MEDIA\0002`, `ConfigFlags 00`, `HWRevision 002`, and a `LogConfig\0000` blob.
- `Services\Class\MEDIA\0002`: `InfPath 3DFXV2.INF`, `InfSection Voodoo`, `MatchingDeviceId PCI\VEN_121A&DEV_0002`. It has **no** `DevLoader` and no VxD; `Services\VxD` has no 3dfx entry. FXMEMMAP is opened on demand through `\\.\FXMEMMAP.VXD`.
- `hardware\DirectDrawDrivers\472BEA00-40DF-11D1-A9-DF-00-60-97-C2-ED-B2` = "Voodoo2 DirectX 7 Driver" / `3dfxV2`. DirectX is 4.07.00.0700; DX7 was installed 2026-12-15 so D3D can reach the card.
- `Software\3Dfx Interactive\Voodoo2\Glide` and `\D3D`: `SSTV2_RGAMMA`/`GGAMMA`/`BGAMMA` = "1.30"; D3D also has `SSTV2_ANTIALIAS=0`. Stock Glide reads this key (string `Software\3Dfx Interactive\Voodoo2\Glide`), and so does our cvg build (`init/parse.c` `sst1InitGetenv`), so **gamma 1.30 is in force for both Glides**. Any image-quality A/B must keep it the same.
- `Voodoo2\PropPage`: `FBRam` 4,194,304, `TMUMem` 4,194,304, `Texelfx` 2, `Pixelfx` 1, `RealFBIRev` 260, `TMURev` 4, `LastHardware` "33". That is 4 MB of framebuffer plus 2 × 4 MB of texture memory, a 12 MB board.
- `PciRescueBoot`: "agent 1.105.1, uptime 43s: all 6 installed PCI device(s) present - nothing to do". A live `PCIRESCAN` agrees (`missing_before []`, `rescued false`). On this boot the card enumerated without a rescue.
- I could not read `HKEY_DYN_DATA` ("Invalid registry root"), so the live BAR0 address is **not verified**.

## 3. Titles in E:\GAMES that use the Voodoo 2

Every Voodoo launcher only checks that `%windir%\SYSTEM\GLIDE2X.DLL` exists, then starts the game.

**Every Voodoo title uses Glide 2. No staged title uses Glide 3**; the only Glide 3 users are `3DFXVGL.DLL` (not registered), `3DFXSPL3.DLL` and the logon call. I took import evidence from the library copies under `/mnt/retro-share/Files/Games-Library` rather than downloading the exes from the box.

| title | launcher | 3D path | game-local 3dfx files (md5) |
|---|---|---|---|
| Quake2Win9x | `Play Quake II - Voodoo.bat`: writes `baseq2\fleetres.cfg` (`gl_driver 3dfxgl`, `gl_mode 3`, `s_loadas8bit 0`), `quake2.exe +set s_khz 22` | 3dfx MiniGL → glide2x | `3dfxgl.dll` 142,848 332ee07bf420eae26476223be1cbab1d ("3Dfx OpenGL 1.1 For Quake"); **`glide2x.dll` 505,928 5d3297983df684a6486d046025ec0870 = ours** |
| Quake2Complete (base, Reckoning, Ground Zero) | `+set game rogue/xatrix`, same cfg pattern | MiniGL → glide2x | `3dfxgl.dll` 332ee07b… |
| Quake1 | `Q1V640.BAT` / `Q1V800.BAT` / `Q1HIPV.BAT` / `Q1ROGV.BAT` → `VOODOO\GLQUAKE.EXE -width 640/800 -bpp 16` | MiniGL renamed `VOODOO\OPENGL32.DLL` → glide2x | `VOODOO\OPENGL32.DLL` 142,848 332ee07b… |
| HexenII | `VOODOO\GLH2.EXE -width 640 -height 480 -bpp 16 -heapsize 32768` | same | `VOODOO\OPENGL32.DLL` 332ee07b… |
| SiNGold | `sin.exe +set gl_driver 3dfxgl +set gl_mode 3` plus a cfg (`gl_picmip 0`, `con_texmode 2`) | MiniGL → glide2x | `3dfxgl.dll` 137,728 226edb2549982e019c8d8246990da448. **No game-local glide2x any more** |
| HalfLife1 (HL, TFC, DMC Voodoo) | `regedit /s HLV9X.REG`, then `hl.exe -gl -gldrv 3dfxgl.dll -w 640 -h 480` | MiniGL 1.45 → glide2x | `3dfxgl.dll` 137,728 d3d7c67f2004431488d03b801804c601 |
| UnrealTournament436 | `System\UnrealTournament.exe -INI=Voodoo.ini` (`GlideDrv`, 640x480x16, `RefreshRate=60Hz`, `DetailTextures=False`) | GlideDrv → glide2x | `GlideDrv.dll` 81,920 9261d20e…, `D3DDrv.dll` dd6e3692… |
| UnrealGold | deletes `System\GLIDE2X.DLL`, copies `Voodoo.tpl` to `Voodoo.ini`, runs `Unreal.exe -INI=Voodoo.ini` | GlideDrv → glide2x | `GlideDrv.dll` 86,016 b0c91ce1…; **`System\3DfxSpl2.dll` 08a1b06fe2fee5a1e3b33f1d71b84705**; nGlide leftovers (`nglide_config.exe`, readme) |
| Carmageddon2 | deletes game-local `GLIDE2X`/`GLIDE3X`/`GLIDE`/`WSOCK32`/…, runs `CARMA2_HW.EXE` | `3dfx_win.bdd` / `hardware_3dfx.bdd` → glide2x | **`3DfxSpl2.dll` 08a1b06f…, `3DfxSpl3.dll` 28cb1868…, `3DfxSpl.dll` eff462ca…** (Glide 1); nGlide leftovers |
| DieByTheSword | `WINDIE.EXE -3dfx -nocd` | `rl3dfx.dll` → glide2x | none |
| RogueSquadron | `ROGUE\"Rogue Squadron.EXE"` | glide2x | none |
| NeedForSpeed3 | `nfs3.exe` | `VOODOO2A.DLL` → glide2x | `D3DA.DLL` 9a83b83c… (D3D renderer); renderer choice is in `nfs3.ini`, not checked |
| NeedForSpeed2SE | DAEMON Tools mount, then `NFS2SEA.EXE` | glide2x | none |
| PODGold | DAEMON Tools mount, then `WPOD3DFX.EXE` | glide2x | none |
| WCProphecy / Secret Ops | `PROPHECY\PROPHECY.EXE` | `GL_00002.DLL` → glide2x | none |
| Motorhead (sync in progress) | library `MOTORV.BAT` | `motor.exe` → glide2x | none |

- The two MiniGL builds (332ee07b at 142,848 B, and 226edb25 / d3d7c67f at 137,728 B) are different 3dfx MiniGL releases; only the HL one says 1.45. That is a quality/performance variable to pin in the benchmarks.
- `HKLM\...\DirectDraw\MostRecentApplication` = `D3DPROBE.EXE`, left over from the 12-15 test.
- The DOS Glide titles on D: (GTA, Wreckin Crew 3Dfx) are out of scope by the lane rules.

## 4. Environment

- `C:\AUTOEXEC.BAT` (md5 d5ff2393…): only `PATH`, `BLASTER=A220 I5 D1 H5 P330 T6`, `MIDI`, CTMOUSE, the cmosmbr ONCE hook and the rundos v2 hook. **No `SST_*`, `SSTV2_*` or `FX_*` variables.**
- `C:\CONFIG.SYS` (md5 236061d6…): boot menu with BASE (XMS only, the default after 5 s) and EMS; `HIMEM`, `SHELL /E:1024`, `FILES=60`.
- `SYSTEM.INI` (md5 d3a72df1…): Cirrus `pnpdrvr.drv`, nothing 3dfx in `[386Enh]`.
- `MSDOS.SYS`: `BootMulti=1`, `BootDelay=2`, `Logo=0`.
- So the only Glide tuning in force is the registry gamma 1.30. The filter threshold default 0x180c18 comes from inside our build.

## 5. Machine state

- **HWPROFILE**:
  - CPU: GenuineIntel family 5, model 2, stepping 12, 165 MHz (TSC); features `fpu` only.
  - RAM: 127 MB.
  - Display: Cirrus GD5436 at 800x600x16, panel from the registry, no EDID.
  - Capabilities: `glide:true`; one accelerator, "Voodoo2 3D Accelerator"; `disc_mount:false`.
  - Network: IPX active.
  - Profile hash: b9a3b8c66827032c.
- **Agent** 1.105.1, `LastUpdateVer` 1.93.2. Running processes include `RETRO_CHAT.EXE` (stop it for benchmarks, as earlier runs did).
- **Free space** (from HWPROFILE): C: 320 MB of 1,220; D: 3,693 MB; E: 62,187 MB of 72,277. SYSINFO saturates at 2047 for D: and E:, so do not use its figures.
- **`E:\GAMES\Quake2Win9x`**:
  - Standard Quake II 3.20 files: `quake2.exe` 362,496, `ref_gl.dll` 234,496, `ref_soft.dll`, `3dfxgl.dll`, `DESKFIX9.EXE`, both launchers, `baseq2\`.
  - Our `glide2x.dll` (505,928 B, md5 5d3297983df684a6486d046025ec0870, written 2026-12-05 06:32).
  - `g2probe.log` from 12-05. It shows our DLL reporting `grGlideGetVersion: 2.56`, `num_sst 1, fbRam 4`, and **`grSstWinOpen` taking about 3.26 s**.
  - A `tourney\` folder (`config.cfg`, `maps`, `save`), apparently a 12-05 test leftover.
  - That md5 is the asm build in `.claude/worktrees/voodoo2-lane/voodoo-cleanroom/voodoo2/out/glide2x_v2.dll`. Its `BUILD.txt` says "38d0bfc (voodoo2) +uncommitted, 2026-12-05T06:32:37Z", so it is most likely the 83ca6d9 content before that commit. **That exact commit is not verified.**

## 6. What makes a system-wide Glide deploy risky

1. **The logon Glide 3 init** described at the top: system `GLIDE3X.DLL` is executed automatically by `Run\Voodoo2` on every boot.
2. **Game-local splash DLLs would hide a system splash.**
   - Glide does `LoadLibrary("3dfxspl2.dll")`, which looks in the exe's folder first. That is 3dfx's code and also our cvg `gsst.c:1578`.
   - Carmageddon2 (root) and UnrealGold (`System\`) ship 3dfx's own `3DfxSpl2.dll` (08a1b06f…), and Carmageddon2 also ships `3DfxSpl3.dll`.
   - These come from the library, and GAMESYNC puts missing files back. They would have to be removed in the staged trees or deleted by the launchers.
3. **The stock splash calls back into Glide.** `3DFXSPL2.DLL` imports 37 functions from `glide2x.dll`, and `3DFXSPL3.DLL` imports about 43 from `glide3x.dll`. Our vcrsplash is an h5 Glide 3 plugin that imports only kernel32, so it is not yet a drop-in for cvg's `3dfxspl2.dll` interface. That has to be checked against `gsplash.c` / `gsst.c`.
4. **One system `GLIDE2X.DLL` serves every Voodoo shortcut**: 14 titles, 20+ desktop `.pif`s. A Glide hang wedges a single-threaded Win98 box until someone reboots it. Glide is not loaded at boot (apart from point 1), so rolling back over the agent stays possible as long as no game is running.
5. **FXMEMMAP version check.** Both Glides print "Expected VxD version V%d.%d, got …". The installed VxD is 4.10.01.0015 ("Glide Version 2.5"), and any Glide we ship must accept it.
6. **Benchmarking now is invalid**: GAMESYNC (point 1 at the top) is still copying, and the earlier SMB copy load and DirectSound wedge after a forced kill already cost two power cycles (fleetbook, 12-05 and 12-15).
7. **Dead CMOS clock**: every system file is dated 1980, so file dates prove nothing; compare md5s.

## What I could not verify

- The live BAR0 address and resources (`HKEY_DYN_DATA` is not readable through the agent).
- Whether `GLIDE2X.OVL`, `VOODOO2.BMP`, `MSVCRT.DLL` and `CSH.DLL` match the 3.02.02 kit (sizes only, no md5).
- The exact fork commit of the game-local glide2x.
- NFS3's chosen renderer (`nfs3.ini`) and Motorhead's on-box launcher, because the sync is still copying it.
- Whether the renderer DLLs in each title's tree on the box match the library; the imports were checked on the library copies only.
