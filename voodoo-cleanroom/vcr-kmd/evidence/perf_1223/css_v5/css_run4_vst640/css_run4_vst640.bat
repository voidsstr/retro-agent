@echo off
cd /d "C:\Games\CounterStrikeSourceV34"
start "" "hl2.exe" -game cstrike -novid -fullscreen -w 640 -h 480 -freq 120 -condebug +sv_cheats 1 +map test_hardware
exit
