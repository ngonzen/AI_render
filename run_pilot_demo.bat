@echo off
REM Offline pilot on synthetic demo data. For the real pilot see README.md (section "Pilot thật").
cd /d "%~dp0"
.venv\Scripts\python.exe -m render_ai.pilot --manifest demo\bakery\manifest.json --out pilot_out
echo Report: pilot_out\report.md
