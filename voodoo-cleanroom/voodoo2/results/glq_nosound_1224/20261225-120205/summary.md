# glq_nosound_1224 - GLQuake on .243, -nosound -nocdaudio, FX_GLIDE_SWAPINTERVAL=0 (n: not set)

Target: [S2] P166, demo1 640x480, 60.5 fps. demo2 has no published figure.

| # | arm | Glide 2 | demo1 fps | demo1 vs 60.5 | demo2 fps | GL_RENDERER | errors |
|---|---|---|---|---|---|---|---|
| 1 | w | ours (warm-up) | 63.0 | +4.1% | 66.4 | 3Dfx Interactive Voodoo^2(tm) |  |
| 2 | k | 3dfx 3.02.02 kit | 63.8 | +5.5% | 67.7 | 3Dfx Interactive Voodoo^2(tm) |  |
| 3 | n | 3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL | 54.0 | -10.7% | 54.7 | 3Dfx Interactive Voodoo^2(tm) |  |
| 4 | g | ours cff8df2d | 63.3 | +4.6% | 66.7 | 3Dfx Interactive Voodoo^2(tm) |  |
| 5 | g | ours cff8df2d | 64.0 | +5.8% | 67.0 | 3Dfx Interactive Voodoo^2(tm) |  |
| 6 | n | 3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL | 54.6 | -9.8% | 54.1 | 3Dfx Interactive Voodoo^2(tm) |  |
| 7 | k | 3dfx 3.02.02 kit | 64.6 | +6.8% | 67.5 | 3Dfx Interactive Voodoo^2(tm) |  |
| 8 | k | 3dfx 3.02.02 kit | 64.0 | +5.8% | 67.7 | 3Dfx Interactive Voodoo^2(tm) |  |
| 9 | g | ours cff8df2d | 63.7 | +5.3% | 67.2 | 3Dfx Interactive Voodoo^2(tm) |  |

- k (3dfx 3.02.02 kit) demo1: mean 64.1 fps over 3 (63.8, 64.6, 64.0), +6.0% against 60.5; above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - not recorded [I]
- k (3dfx 3.02.02 kit) demo2: mean 67.6 fps over 3 (67.7, 67.5, 67.7); above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - not recorded [I]
- n (3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL) demo1: mean 54.3 fps over 2 (54.0, 54.6), -10.2% against 60.5
- n (3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL) demo2: mean 54.4 fps over 2 (54.7, 54.1)
- g (ours cff8df2d) demo1: mean 63.7 fps over 3 (63.3, 64.0, 63.7), +5.2% against 60.5; above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - not recorded [I]
- g (ours cff8df2d) demo2: mean 67.0 fps over 3 (66.7, 67.0, 67.2); above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - not recorded [I]

- the variable's measured effect, k - n demo1: +9.8 fps (k 64.1, n 54.3), both on 3dfx's kit
- the variable's measured effect, k - n demo2: +13.2 fps (k 67.6, n 54.4), both on 3dfx's kit

## Not matched with [S2]

- board and L2: [S2] DFI K6XV3+/66 (VIA MVP3); .243 a Compaq Deskpro 2000 (Intel 430HX), which caches the first 64 MB
- RAM: [S2] 128 MB PC133; .243 ram_mb 63 (HWPROFILE; Windows held there by MaxPhysPage=4000)
- CPU: [S2] Pentium 166; .243 GenuineIntel family 5 at 165 MHz (HWPROFILE)
- MiniGL: [S2] not stated; here Kingpin's MiniGL 1.48 (4cfb7da7)
- GLQuake: [S2] not stated; here 0.97 (the library's tree, research doc)
- Voodoo 2 board and clock: [S2] STB 12 MB at 90 MHz; .243's board clock not recorded
- command line: here also -condebug (the result is read from qconsole.log) and -bpp 16; [S2] did not state either
- RETRO_CHAT.EXE left running (its polls park in the agent); earlier GLQuake baselines had it stopped
- the refresh rate the swap was synced to (n arms): not recorded
- agent polls inside a timed demo: none - every run's first poll (45 s) found its result

FX_GLIDE_SWAPINTERVAL=0 was SET by C:\Q1B\RUN.BAT in every k, g and w arm that passed the check (meta.env), and not in n. The game does not show it; k - n is what it did.
Glide's registry keys on the box (every value; both Glides read FX_*/SSTV2_* names there when the environment has none): {"Software\\3Dfx Interactive\\Voodoo2\\Glide": {"(Default)": "", "SSTV2_RGAMMA": "1.30", "SSTV2_GGAMMA": "1.30", "SSTV2_BGAMMA": "1.30"}, "Software\\3Dfx Interactive\\Voodoo2": {"(Default)": ""}}
