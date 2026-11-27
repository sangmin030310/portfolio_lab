@echo off
cd /d "%~dp0"
if not exist "%LOCALAPPDATA%\PortfolioLab\venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv "%LOCALAPPDATA%\PortfolioLab\venv"
  ) else (
    py -3 -m venv "%LOCALAPPDATA%\PortfolioLab\venv"
  )
)
if errorlevel 1 goto fail
"%LOCALAPPDATA%\PortfolioLab\venv\Scripts\python.exe" -m pip install -r admin\requirements.txt
if errorlevel 1 goto fail
"%LOCALAPPDATA%\PortfolioLab\venv\Scripts\python.exe" admin\setup_windows.py
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Setup failed. Check the error above.
pause
exit /b 1
