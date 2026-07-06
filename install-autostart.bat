@echo off
rem Set up LocalFlow to start automatically (and silently) when you log in.
rem Double-click this once. To undo, delete LocalFlow.lnk from shell:startup.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-autostart.ps1"
echo.
pause
