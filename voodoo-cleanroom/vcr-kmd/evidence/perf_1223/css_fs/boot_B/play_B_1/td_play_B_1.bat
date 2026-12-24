@echo off
cd /d "C:\Games\CounterStrikeSourceV34"
start "" hl2.exe -game cstrike -novid -fullscreen -w 800 -h 600 -freq 120 -condebug +sv_lan 1 +cl_showfps 0 +timedemoquit fsab_d2b
exit
