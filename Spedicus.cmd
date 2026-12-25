@echo off
title Spedicus
cd /d "%~dp0"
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
if defined TOONEW echo The voices for videos need Python 3.10 to 3.13, and this PC only has a newer one. The rest works.
if defined TOONEW echo To get the voices too, install Python 3.13 next to it: winget install -e --id Python.Python.3.13 --scope user
%PY% Spedicus.py %*
if errorlevel 1 pause
exit /b

:find
rem The voices for videos (kokoro-onnx in addons.py) do not work with Python 3.14 or later, so an older one goes first.
set "PY="
set "TOONEW="
set "TEST=import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 13))"
call :try
for %%V in (3.13 3.12 3.11 3.10) do (
  if not defined PY (py -%%V -c "%TEST%" >nul 2>nul && set "PY=py -%%V")
)
if defined PY exit /b
set "TEST=import sys; sys.exit(sys.version_info < (3, 10))"
call :try
if defined PY set "TOONEW=1"
exit /b

:try
rem The full paths are for a Python installed a moment ago, which this window cannot see yet.
for %%P in ("py" "python" "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe") do (
  if not defined PY (%%P -c "%TEST%" >nul 2>nul && set PY=%%P)
)
exit /b
