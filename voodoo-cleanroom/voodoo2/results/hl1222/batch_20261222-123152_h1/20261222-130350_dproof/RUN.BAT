@echo off
rem written per run by voodoo-cleanroom/voodoo2/v2run.py
E:
cd \GAMES\HalfLife1
hl.exe -nosierra -full -d3d -w 640 -h 480 -toconsole -nocdaudio -condebug -nosound +exec v2hl.cfg
