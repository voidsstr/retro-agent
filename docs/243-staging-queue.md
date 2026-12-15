# .243 staging queue — what goes on the Voodoo 2 box, in what order

`.243` = Compaq Deskpro 2000, Pentium 166 (165 MHz measured), Voodoo 2,
Windows 98 SE, games on `E:\GAMES`, DirectX **6.1** already installed
(`HKLM\SOFTWARE\Microsoft\DirectX\Version` = `4.06.03.0518`, read 2026-12-15).

## What the user asked (2026-12-15)

1. "install dark forces 1 on the voodoo 2 computer and as many of the popular
   dos games as possible … the dos game links can be in a subfolder on the
   desktop. add this as core functionality in the game sync system"
2. "order the dos game staging by popularity, make sure there are all the
   racing games"
3. "when half life is installed it also installs the right direct x version -
   this computer needs direct x 6 to run half life"
4. "make sure the drivers also work very well (optimized for quality and
   speed) in half life in opengl, glide and direct 3d - the driver work can
   happen after the games are all stagable and all the ones that fit are staged"
5. "also prioritize the cutting edge games during the release of the voodoo 2
   that can run on this computer — those games should be staged as well"

This supersedes the 2026-09-29 curation ("prioritize quake / quake 2 /
unreal tournament, then flight simulator games; you can eject other games
unless they are noteworthy from a 3d perspective in this era") **for the
Voodoo 2-era 3D games**: they go back on. Each still gets a Win9x launcher
proven on .243 before its override flips to `run`.

## Order

### Tier 1 — Voodoo 2-era (1997–1999) 3D games a P166 can run

Already in the library (need a Win9x/Voodoo launcher + the override flipped):
Jedi Knight, Mysteries of the Sith, Turok 2, Shogo, Thief Gold,
Carmageddon 1 (3dfx), Rainbow Six, Descent 3, Aliens vs Predator.
(Already on .243: Quake, Quake II + packs, Hexen II, Half-Life/TFC/DMC,
SiN, Unreal Gold, UT 436, Carmageddon 2, Descent 1/2, Wing Commander
Prophecy, Die by the Sword, Rogue Squadron, Shadow Warrior.)

On the share, not yet staged (install on the Win98 build VM, then stage):
Need for Speed III, Need for Speed II SE, Forsaken, Incoming (Voodoo 2
bundle), Motorhead, POD Gold, Tomb Raider II/III, MechWarrior 2 (3dfx),
Interstate 76, Re-Volt, Rollcage, Wipeout 2097, Ignition, Screamer Rally,
Starsiege Tribes, Turok, Requiem, Kingpin, Drakan, MDK, Midtown Madness,
Dungeon Keeper Gold.

### Tier 2 — popular DOS games, all DOS racing games

`scripts/dosgames/specs/popular-dos-queue.txt` (141 titles, ranked; every
DOS racing game on the share, ~70). Staged as `DOS-*` titles by
`scripts/dosgames/stage_win9x_dos.py`; their shortcuts go in the desktop's
**DOS Games** folder (launch.txt 4th column, agent 1.102.0).

### Tier 3 — Half-Life DirectX, then the drivers

DirectX 6.1 is already on .243. GAMESYNC is to ensure it for any 9x box
that gets Half-Life. Driver tuning for Half-Life in OpenGL (3dfx MiniGL),
Glide and Direct3D follows once the staging above is done.

## Skipped DOS titles and their way back (2026-12-15)

| title | why skipped | route back |
|---|---|---|
| DOS-IndyAtlantis | floppy build's manual stone-disk copy protection, no manual/CD build on the share | find the CD talkie build |
| DOS-Heroes, DOS-Heroes2 | each needs its CD in the drive; the rip's crack file is absent | once DAEMON Tools is on .243 (user decision 2026-12-15), mount the disc image before the game - a Win98 DOS box sees Windows' virtual CD drive. Needs the images located |
| DOS-CrusaderNoRemorse | reads its data from the drive letter in `crusader.cfg` | launcher `SUBST`s the title folder to that letter (SUBST is in `C:\WINDOWS\COMMAND`) - DOSBox has no SUBST, so prove it in the Win98 build VM |
| DOS-Screamer2 (a racer) | STAGED but gated `no` for .243 in `scripts/gamegate/overrides.txt`: Hybrid's cracked `STARTH.EXE` hangs in real DOS and page-faults in a Win98 DOS box (W98BUILD, 2026-09-30); the retail `START0\STARTH.EXE` from the CD image plays its intro and title | once DAEMON Tools is on .243: stage the retail exe plus the CD image, mount it before the game, prove it in W98BUILD, then flip the override to `run` |
| DOS-CommandConquer | the share's only build still asks for its CD with every data file in the folder; its own workaround is a fake-CD driver loaded before Windows | the DAEMON Tools mount route, with the GDI disc image located |

Staged with caveats: DOS-Worms and DOS-Rayman need a CD-ROM drive LETTER (empty is fine - .243 has one,
untested); DOS-UltimaUnderworld is real_dos + EMS (restarts into DOS); DOS-Daggerfall launches
`FALL.EXE Z.CFG` (DAGGER.EXE checks the CD), save slots carry a placeholder SLOT.TXT because the stager
drops empty folders.
