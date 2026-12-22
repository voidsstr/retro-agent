@echo off
rem xp_cases.bat - wine_check.sh's cases on real Windows XP, run from C:\vcrsamp_test
rem beside vcrsamp.exe and vstarget.exe (xp_check.py puts them there, runs this,
rem fetches out\ and removes the folder). Results: out\<case>.*, out\rc.txt,
rem out\ALL.done last. vcrsamp runs in the foreground so its exit code is real;
rem a target that must start AFTER vcrsamp (--new) is started 2 s later by a
rem background cmd. Note `>> file echo x %errorlevel%`: written the usual way
rem round, a 0 before >> would be read as a handle number.
setlocal
cd /d C:\vcrsamp_test
if exist out rd /s /q out
mkdir out
ver > out\env.txt

rem 1. spin: busiest thread with stacks; vcrsamp first, the target 2 s later
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 24 spin"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\spin.txt --new --wait 30 --delay 2 --secs 8 --stack --log C:\vcrsamp_test\out\spin.log > out\spin.stdout 2>&1
>> out\rc.txt echo spin %errorlevel%
call :keep spin

rem 2. the target exits while it is sampled
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 7 spin"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\exit.txt --new --wait 30 --delay 1 --secs 60 --stack --log C:\vcrsamp_test\out\exit.log > out\exit.stdout 2>&1
>> out\rc.txt echo exit %errorlevel%
call :keep exit

rem 3. a chain deeper than --chain
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 14 deep"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\deep.txt --new --wait 30 --delay 2 --secs 6 --stack --chain 32 --raw 32 --log C:\vcrsamp_test\out\deep.log > out\deep.stdout 2>&1
>> out\rc.txt echo deep %errorlevel%
call :keep deep

rem 4. a thread inside a system call, by --thread first
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 14 wait"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\wait.txt --new --wait 30 --delay 2 --secs 6 --stack --thread first --log C:\vcrsamp_test\out\wait.log > out\wait.stdout 2>&1
>> out\rc.txt echo wait %errorlevel%
call :keep wait

rem 5. an idle process: busiest refuses (7)
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 8 idle"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\idle.txt --new --wait 30 --delay 1 --secs 4 --log C:\vcrsamp_test\out\idle.log > out\idle.stdout 2>&1
>> out\rc.txt echo idle %errorlevel%
call :keep idle

rem 6. one named thread: the decoy
call :fresh
start "" /min vstarget.exe 16 spin
call :txt
for /f "tokens=2,4,6 delims== " %%a in (vstarget.txt) do set MTID=%%b& set DTID=%%c
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\decoy.txt --delay 1 --secs 6 --stack --thread %DTID% --log C:\vcrsamp_test\out\decoy.log > out\decoy.stdout 2>&1
>> out\rc.txt echo decoy %errorlevel%
call :keep decoy

rem 7. refusals: no such process (4), bad arguments (2)
vcrsamp.exe nosuch.exe C:\vcrsamp_test\out\none.txt --wait 1 > out\none.stdout 2>&1
>> out\rc.txt echo none %errorlevel%
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\args.txt --hz 5000 > out\args.stdout 2>&1
>> out\rc.txt echo args %errorlevel%

rem 8. the stop file ends a run early (0)
call :fresh
start "" /min vstarget.exe 20 spin
call :txt
start "" /min cmd /c "ping -n 7 127.0.0.1 >nul & type nul > C:\vcrsamp_test\out\stopf.txt.stop"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\stopf.txt --delay 1 --secs 60 > out\stopf.stdout 2>&1
>> out\rc.txt echo stopf %errorlevel%
call :keep stopf

rem 9. --resume on a running thread: nothing to undo (0)
call :fresh
start "" /min vstarget.exe 8 spin
call :txt
for /f "tokens=2,4,6 delims== " %%a in (vstarget.txt) do set MTID=%%b& set DTID=%%c
vcrsamp.exe --resume %MTID% > out\resume.stdout 2>&1
>> out\rc.txt echo resume %errorlevel%
call :keep resume

rem 10. the target alone, nothing attached: its own iteration rate (the overhead baseline)
call :fresh
start "" /min vstarget.exe 12 spin
call :keep alone

rem 11. --nth 2: a warm-up run first (seen and skipped), then the one sampled
call :fresh
start "" /min cmd /c "ping -n 3 127.0.0.1 >nul & vstarget.exe 5 spin & copy /y vstarget.txt out\nth1.vstarget.txt >nul & del /q vstarget.txt vstarget.log & ping -n 2 127.0.0.1 >nul & vstarget.exe 12 spin"
vcrsamp.exe vstarget.exe C:\vcrsamp_test\out\nth.txt --nth 2 --wait 60 --delay 1 --secs 4 --stack --log C:\vcrsamp_test\out\nth.log > out\nth.stdout 2>&1
>> out\rc.txt echo nth %errorlevel%
call :keep nth

> out\ALL.done echo done
goto :eof

:fresh
del /q vstarget.txt vstarget.log 2>nul
goto :eof

rem wait for the target's vstarget.txt (up to ~40 s)
:txt
set /a N=0
:txt_loop
if exist vstarget.txt goto txt_ok
set /a N+=1
if %N% gtr 20 goto :eof
ping -n 3 127.0.0.1 >nul
goto txt_loop
:txt_ok
ping -n 2 127.0.0.1 >nul
goto :eof

rem wait for the target to end (its log's last line is "end", up to ~80 s), then keep its files
:keep
set /a N=0
:keep_loop
findstr /x /c:"end" vstarget.log >nul 2>&1 && goto keep_ok
set /a N+=1
if %N% gtr 40 goto keep_ok
ping -n 3 127.0.0.1 >nul
goto keep_loop
:keep_ok
copy /y vstarget.txt out\%1.vstarget.txt >nul 2>&1
copy /y vstarget.log out\%1.vstarget.log >nul 2>&1
goto :eof
