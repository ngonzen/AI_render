@echo off
REM Offline test suite (no API keys needed).
cd /d "%~dp0"
.venv\Scripts\python.exe -m pytest -q
