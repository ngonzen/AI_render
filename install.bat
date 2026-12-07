@echo off
REM Render AI - cai dat mot lan tren Windows: tao .venv, cai thu vien, tao .env va loi tat tren Desktop.
REM Chay lai an toan: buoc nao da xong se duoc bo qua (.env cu duoc giu nguyen).
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Cai dat Render AI

echo.
echo === Render AI: cai dat ===
echo Thu muc: %CD%
echo.

REM 1. Tim Python 3.11 tro len (uu tien py launcher)
set "PY="
for %%V in (3.13 3.12 3.11) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [!] Chua co Python 3.11 tro len.
    where winget >nul 2>&1
    if errorlevel 1 goto :nopython
    choice /m "Cai Python 3.12 bang winget ngay bay gio"
    if errorlevel 2 goto :nopython
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto :nopython
    echo.
    echo Da cai Python. Dong cua so nay va chay lai install.bat.
    pause
    exit /b 0
)
echo [1/4] Python: %PY%

REM 2. Moi truong ao
if exist ".venv\Scripts\python.exe" (
    echo [2/4] .venv da co, bo qua.
) else (
    echo [2/4] Tao .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail
)

REM 3. Thu vien
echo [3/4] Cai thu vien (lan dau mat vai phut) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto :fail

REM 4. .env va loi tat
if exist ".env" (
    echo [4/4] .env da co, giu nguyen.
) else (
    copy /y ".env.example" ".env" >nul
    echo [4/4] Da tao .env - dien OPENAI_API_KEY, GEMINI_API_KEY va RENDER_AI_LIVE=1 khi muon chay that.
)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Render AI.lnk');" ^
  "$s.TargetPath='%CD%\run_desktop.bat'; $s.WorkingDirectory='%CD%'; $s.WindowStyle=7; $s.Save()" >nul 2>&1
if errorlevel 1 (echo     Khong tao duoc loi tat Desktop - mo run_desktop.bat de chay.) else (echo     Da tao loi tat "Render AI" tren Desktop.)

echo.
echo === Xong. Mo "Render AI" tren Desktop hoac chay run_desktop.bat (ban web: run_app.bat) ===
choice /m "Mo app ngay"
if errorlevel 2 exit /b 0
start "" "%CD%\run_desktop.bat"
exit /b 0

:nopython
echo.
echo Hay cai Python 3.11+ tu https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo roi chay lai install.bat.
pause
exit /b 1

:fail
echo.
echo [!] Cai dat that bai. Xem loi o tren, kiem tra mang roi chay lai install.bat.
pause
exit /b 1
