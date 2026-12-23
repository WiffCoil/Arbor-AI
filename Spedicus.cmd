@echo off
title Spedicus
cd /d "%~dp0"
set "TEST=import sys; sys.exit(sys.version_info < (3, 10))"
call :find
if defined PY goto run

echo Spedicus needs Python 3.10 or later, a free program. It was not found on this PC.
where winget >nul 2>nul
if errorlevel 1 goto manual
choice /c YN /m "Install Python now"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.13 --scope user
call :find
if defined PY goto run
echo Python is not ready yet. Close this window and double-click Spedicus.cmd again.
pause
exit /b 1

:manual
echo Install Python from https://www.python.org/downloads/ and then double-click Spedicus.cmd again.
pause
exit /b 1

:run
%PY% Spedicus.py %*
if errorlevel 1 pause
exit /b

:find
rem The full paths are for a Python installed a moment ago, which this window cannot see yet.
set "PY="
for %%P in ("py" "python" "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe") do (
  if not defined PY (%%P -c "%TEST%" >nul 2>nul && set PY=%%P)
)
exit /b
