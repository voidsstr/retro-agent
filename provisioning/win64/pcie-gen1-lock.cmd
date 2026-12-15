@echo off
rem pcie-gen1-lock.cmd - hold every NVIDIA display adapter on this box at PCIe Gen1, 2.5 GT/s,
rem with the NVIDIA driver's own registry value RMPcieLinkSpeed. Run as administrator, then reboot.
rem     pcie-gen1-lock.cmd         set it on every NVIDIA key, then read it back
rem     pcie-gen1-lock.cmd check   only read it back
rem     pcie-gen1-lock.cmd undo    remove it, then POWER OFF - the lock may outlive a warm restart
rem EXIT: 0 = done and read back, 1 = missing or wrong on at least one NVIDIA key,
rem 2 = no NVIDIA display adapter key found, 3 = unknown argument - nothing changed.
rem
rem WHY: .186 - MSI GTX 1650 TU117 on an ASUS P5QL/EPU, Intel P43, BIOS 0408, Windows 7 x64.
rem Without the lock the card failed to start on most boots - Code 43 - and when it did start the
rem box hard-hung after logon or hit a TDR / 0x116 hours later. The likely cause is the driver
rem changing the link speed from 2.5 to 5 GT/s, which this board does not do reliably. With the
rem lock: 5 of 5 reboots Code 0 at 1920x1080 60 Hz, link x16 Gen1, and Doom 3 timedemos at
rem 1920x1080 with the link at Gen1 through every P-state change - 2026-12-15.
rem Fleetbook: turing-on-intel-p43-pcie-gen1-lock
rem
rem VALUE: 0x8000000A = bits 1:0 = 2 Gen2 disallowed, bits 3:2 = 2 Gen3 disallowed,
rem bit 31 = lock at driver load. Field layout: NVIDIA open-gpu-kernel-modules nvrm_registry.h.
rem KEYS: every Control\Class\{4d36e968-...}\NNNN and Control\Video\{GUID}\NNNN key whose
rem MatchingDeviceId is an NVIDIA id. While the driver runs, Windows 7 makes the Video keys links
rem to the Class key, so several paths show one value. At Code 43 Video\{GUID}\0000 is a separate
rem stub holding only Device Description: an NVIDIA stub is written too, as in the 5 of 5 trial,
rem and the driver replaces it with the link when it starts.
rem A CLEAN driver install deletes the value - run this again after any NVIDIA driver reinstall.
rem
rem VERIFY after the reboot - nvidia-smi is not on PATH, give its full path:
rem "C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe" --query-gpu=pcie.link.gen.max,pcie.link.gen.current --format=csv
rem must print 1, 1. From the retro agent: EXECW 60 cmd /c <path>\pcie-gen1-lock.cmd
setlocal
set MODE=
if "%~1"=="" set MODE=set
if /i "%~1"=="check" set MODE=check
if /i "%~1"=="undo" set MODE=undo
if not defined MODE goto :usage
set BAD=0
set FOUND=0
if %MODE%==check goto :verify
set ACT=1
call :walk
:verify
set ACT=0
set FOUND=0
call :walk
if %FOUND% equ 0 goto :none
if %BAD% gtr 0 goto :failed
if %MODE%==set echo Lock set: all %FOUND% NVIDIA key paths read back RMPcieLinkSpeed = 0x8000000A.
if %MODE%==set echo Reboot to apply, then verify with nvidia-smi - the full path is in this script's header.
if %MODE%==check echo Lock in place: all %FOUND% NVIDIA key paths read RMPcieLinkSpeed = 0x8000000A.
if %MODE%==undo echo Lock removed: none of the %FOUND% NVIDIA key paths holds RMPcieLinkSpeed now.
if %MODE%==undo echo Now power the box fully OFF and on again - a warm restart may keep the link locked.
exit /b 0

:usage
echo UNKNOWN ARGUMENT - nothing changed. Run it with no argument, with check, or with undo.
exit /b 3

:none
echo ****************************************************************
echo   NOTHING CHANGED: no NVIDIA display adapter key was found under
echo   Control\Class or Control\Video. Is the NVIDIA driver installed?
echo ****************************************************************
exit /b 2

:failed
echo ****************************************************************
if %MODE%==check echo   THE LOCK IS NOT SET on %BAD% of %FOUND% NVIDIA key paths, listed above.
if %MODE%==check echo   Run pcie-gen1-lock.cmd as administrator, then reboot.
if not %MODE%==check echo   FAILED on %BAD% of %FOUND% NVIDIA key paths, listed above.
if not %MODE%==check echo   Run it as administrator.
echo ****************************************************************
exit /b 1

:walk
for /f "delims=" %%k in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}" 2^>nul ^| findstr /r /c:"\\[0-9][0-9][0-9][0-9]$"') do call :one "%%k"
for /f "delims=" %%g in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Video" 2^>nul ^| findstr /b /c:"HKEY_"') do call :heads "%%g"
goto :eof

:heads
for /f "delims=" %%k in ('reg query %1 2^>nul ^| findstr /r /c:"\\[0-9][0-9][0-9][0-9]$"') do call :one "%%k"
goto :eof

:one
reg query %1 /v MatchingDeviceId 2>nul | findstr /i "ven_10de" >nul && goto :nvidia
reg query %1 /v MatchingDeviceId >nul 2>&1 && goto :eof
reg query %1 /v "Device Description" 2>nul | findstr /i "NVIDIA" >nul || goto :eof
:nvidia
set /a FOUND+=1
if %ACT%==0 goto :check
if %MODE%==undo goto :del
reg add %1 /v RMPcieLinkSpeed /t REG_DWORD /d 0x8000000A /f >nul 2>&1
echo set      %~1
goto :eof

:del
reg query %1 /v RMPcieLinkSpeed >nul 2>&1 || goto :eof
reg delete %1 /v RMPcieLinkSpeed /f >nul 2>&1
echo removed  %~1
goto :eof

:check
if %MODE%==undo goto :checkundo
reg query %1 /v RMPcieLinkSpeed 2>nul | findstr /i "0x8000000a" >nul || goto :bad
if %MODE%==check echo ok       %~1
goto :eof

:checkundo
reg query %1 /v RMPcieLinkSpeed >nul 2>&1 && goto :bad
goto :eof

:bad
set /a BAD+=1
echo FAILED   %~1
goto :eof
