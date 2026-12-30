@echo off
setlocal
call "%~dp0harness.cmd" --version
if errorlevel 1 goto fail
call "%~dp0harness.cmd" memory init --confirm
if errorlevel 1 goto fail
call "%~dp0harness.cmd" doctor
if errorlevel 1 goto fail
if /i "%~1"=="--no-open" exit /b 0
call "%~dp0Panel.cmd"
exit /b %errorlevel%
:fail
echo Setup failed. Check that Python 3.10+ is installed and this folder is writable.
if /i not "%~1"=="--no-open" pause
exit /b 1
