@echo off
cd /d "C:\Games\CounterStrikeSourceV34"
start "" hl2.exe -game cstrike -novid -fullscreen -w 800 -h 600 -freq 120 -condebug +sv_lan 1 +bot_quota 6 +bot_join_after_player 0 +cl_showfps 1 +map de_dust2
exit
