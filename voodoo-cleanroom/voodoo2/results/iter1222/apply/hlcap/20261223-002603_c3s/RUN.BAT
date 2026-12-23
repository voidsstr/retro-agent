@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
set G2REC_LOG=E:\V2\g2c3.log
set G2REC_FRAMES=420-423
set G2REC_OUTSIDE=state
set G2REC_FRESH=1
set G2REC_DUMP=1
set G2REC_MAX=50331648
set G2REC_DUMP_MAX=167772160
set FX_GLIDE_NO_SPLASH=1
set FX_GLIDE_SWAPINTERVAL=0
E:
cd \GAMES\HalfLife1
hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg
