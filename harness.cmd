@echo off
setlocal
where.exe py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 -I -B -X utf8 "%~dp0Core\harness.py" %*
exit /b %errorlevel%
:python
python -I -B -X utf8 "%~dp0Core\harness.py" %*
exit /b %errorlevel%
