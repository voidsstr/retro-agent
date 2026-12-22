@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
set FX_V2_TRACE=C:\V2\T.LOG
E:
cd \GAMES\HalfLife1
hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 800 -h 600 -toconsole -nocdaudio -condebug +exec v2hl.cfg
