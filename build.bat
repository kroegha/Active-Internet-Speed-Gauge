@echo off
REM ============================================================
REM  Build SpeedGauge.exe  (Windows, double-click or run in cmd)
REM  Produces: dist\SpeedGauge.exe  (standalone, no Python needed)
REM ============================================================
setlocal

echo.
echo === [1/5] Checking Python ===
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found on PATH. Install Python 3.10+ from python.org
    echo        and tick "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)
python --version

echo.
echo === [2/5] Creating virtual environment (venv\) ===
if not exist venv (
    python -m venv venv
) else (
    echo venv already exists, reusing it.
)

echo.
echo === [3/5] Installing dependencies ===
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller
if errorlevel 1 (
    echo ERROR: dependency install failed. See messages above.
    pause
    exit /b 1
)

echo.
echo === [4/5] Building executable with PyInstaller ===
REM --collect-all PyQt6 ensures the Qt WebEngine runtime is bundled
REM so the Plotly gauge renders in the packaged build.
pyinstaller --onefile --windowed --name SpeedGauge --collect-all PyQt6 main.py
if errorlevel 1 (
    echo ERROR: PyInstaller build failed. See messages above.
    pause
    exit /b 1
)

echo.
echo === [5/5] Done ===
echo Executable written to:  dist\SpeedGauge.exe
echo You can copy that single file to any Windows PC - no Python required.
echo.
pause
endlocal
