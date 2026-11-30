@echo off
REM Start the Render AI web app (Windows). Run setup steps from README.md first.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Create the venv first: see README.md & exit /b 1)
.venv\Scripts\python.exe -m streamlit run app.py
