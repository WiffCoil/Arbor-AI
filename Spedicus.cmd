@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python Spedicus.py %*) else (py -3 Spedicus.py %*)
if errorlevel 1 pause
