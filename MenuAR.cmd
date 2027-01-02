@echo off
setlocal
pushd "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\portable\menu.ps1" %*
set "result=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %result%
