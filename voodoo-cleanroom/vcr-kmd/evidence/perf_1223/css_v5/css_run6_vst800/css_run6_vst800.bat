@echo off
cd /d "C:\Games\CounterStrikeSourceV34"
start "" "hl2.exe" -game cstrike -novid -fullscreen -w 800 -h 600 -freq 120 -condebug +sv_cheats 1 +map test_hardware
exit
