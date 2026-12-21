@echo off
setlocal
chcp 65001 >nul
set "ECG_ROOT=%~dp0..\..\work\p2\final\独立运行"
if exist "%~dp0..\..\work\p2copy\final\独立运行\runtime\python.exe" set "ECG_ROOT=%~dp0..\..\work\p2copy\final\独立运行"
if not "%~1"=="" set "ECG_ROOT=%~f1"
if not exist "%ECG_ROOT%\runtime\python.exe" (
  echo 请将已解压的 Windows 心伴版文件夹拖到本脚本上。
  pause
  exit /b 1
)
"%ECG_ROOT%\runtime\python.exe" -B -X utf8 "%~dp0showcase.py" %2
if errorlevel 1 (
  pause
  exit /b 1
)
