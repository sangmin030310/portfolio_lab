@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -m venv "%LOCALAPPDATA%\PortfolioLab\venv"
) else (
  py -3 -m venv "%LOCALAPPDATA%\PortfolioLab\venv"
)
if errorlevel 1 goto fail
"%LOCALAPPDATA%\PortfolioLab\venv\Scripts\python.exe" -m pip install -r admin\requirements.txt
if errorlevel 1 goto fail
"%LOCALAPPDATA%\PortfolioLab\venv\Scripts\python.exe" admin\server.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check Python and the error above.
pause
exit /b 1
