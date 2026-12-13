@echo off
rem ---------- Delta: one-time set-up ----------
rem Installs the Python packages Delta needs (listed in requirements.txt).
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo.
    echo Something went wrong. Is Python installed and on your PATH?
) else (
    echo.
    echo Done. Double-click Delta.pyw to start Delta.
)
pause
