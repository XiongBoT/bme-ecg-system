@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
for %%I in ("%~dp0.") do set "MOD=%%~nxI"
if not exist ".venv\Scripts\python.exe" set "PY=..\..\..\%MOD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\.venv\Scripts\python.exe"
if exist "..\runtime\python.exe" set "PY=..\runtime\python.exe"
if not exist "%PY%" set "PY=python"
echo Starting offline ECG replay. Keep this window open.
"%PY%" -B -X utf8 -m course --offline %*
if errorlevel 1 pause
