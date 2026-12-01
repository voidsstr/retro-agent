@echo off
rem xp-setup.bat - run ONCE on an off-site XP retro box, logged on as its console user.
rem
rem  * Firewall off, as on every fleet box: retail XP SP3 ships it ON, and it drops
rem    the agent's 9898/9899 - the bridge then reports "agent NOT answering".
rem  * Fleet auto-login (docs/fleet-auto-login.md): the account password and the
rem    Winlogon values are set TOGETHER, or the next reboot locks the box out.
rem  * RetroAgent Run key, if retro_agent.exe sits next to this file.

netsh firewall set opmode mode=DISABLE

net user %USERNAME% password
set WL=HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon
reg add "%WL%" /v AutoAdminLogon    /t REG_SZ /d 1 /f
reg add "%WL%" /v ForceAutoLogon    /t REG_SZ /d 1 /f
reg add "%WL%" /v DefaultUserName   /t REG_SZ /d %USERNAME% /f
reg add "%WL%" /v DefaultDomainName /t REG_SZ /d %COMPUTERNAME% /f
reg add "%WL%" /v DefaultPassword   /t REG_SZ /d password /f

if not exist "%~dp0retro_agent.exe" goto noagent
if not exist C:\RETRO_AGENT mkdir C:\RETRO_AGENT
copy /Y "%~dp0retro_agent.exe" C:\RETRO_AGENT\retro_agent.exe
reg add "HKLM\Software\Microsoft\Windows\CurrentVersion\Run" /v RetroAgent /t REG_SZ /d "C:\RETRO_AGENT\retro_agent.exe" /f
start "" C:\RETRO_AGENT\retro_agent.exe
goto done
:noagent
echo NOTE: no retro_agent.exe beside this file - agent NOT installed.
:done
echo.
echo IP address of this box (give it to office-bridge.sh start):
ipconfig | find "IP Address"
pause
