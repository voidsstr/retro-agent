@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
set FX_V2_TRACE=C:\V2\T.LOG
set FX_GLIDE_SWAPINTERVAL=0
set SSTH3_ALPHADITHERMODE=3
E:
cd \GAMES\HalfLife1
hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg
