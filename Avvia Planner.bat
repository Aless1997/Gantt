@echo off
rem Doppio clic per avviare Planner. Chiudere questa finestra per spegnere l'applicazione.
title Planner
cd /d "%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
if errorlevel 1 (
  echo.
  echo Si e' verificato un errore. Premere un tasto per chiudere.
  pause >nul
)
