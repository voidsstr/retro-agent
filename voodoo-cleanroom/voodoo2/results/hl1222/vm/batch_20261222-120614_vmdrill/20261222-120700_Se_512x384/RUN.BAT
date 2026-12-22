@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
C:
cd \HL1222\HalfLife1
hl.exe -nosierra -windowed -soft -w 512 -h 384 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg
