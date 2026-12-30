@echo off
setlocal
call "%~dp0harness.cmd" dashboard --live --open
if not errorlevel 1 exit /b 0
pause
exit /b 1
