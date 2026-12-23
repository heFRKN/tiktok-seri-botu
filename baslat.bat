@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Ilk kurulum yapiliyor...
    py -3 -m venv .venv || python -m venv .venv || goto :hata
)
if not exist .venv\kuruldu (
    .venv\Scripts\python -m pip install -q -r requirements.txt || goto :hata
    .venv\Scripts\python -m playwright install chromium || goto :hata
    echo ok> .venv\kuruldu
)
if not exist data\session.json (
    .venv\Scripts\python streak.py login || goto :hata
)
if not exist data\kisiler.txt (
    .venv\Scripts\python streak.py sec || goto :hata
)
.venv\Scripts\python streak.py
:hata
echo.
echo Bot durdu. Yukaridaki mesaja bak. Python 3.11+ kurulu olmali: https://www.python.org/downloads/
pause
