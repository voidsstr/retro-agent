@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
set FX_V2_TRACE=C:\V2\T.LOG
set SSTV2_GAMMA=1.000000
C:
cd \HL1222\HalfLife1
hl.exe -nosierra -windowed -gl -gldrv opengl32.dll -w 512 -h 384 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg
