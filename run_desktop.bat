@echo off
REM Start the Render AI desktop app (Windows) from source. Run install.bat first.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (echo Run install.bat first & pause & exit /b 1)
start "" .venv\Scripts\pythonw.exe -m render_ai.desktop
