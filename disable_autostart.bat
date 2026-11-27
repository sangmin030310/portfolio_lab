@echo off
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PortfolioLab.cmd" del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PortfolioLab.cmd"
echo Automatic startup disabled. Close the running local server window if necessary.
echo Saved credentials remain in Windows Credential Manager. Remove PortfolioLab entries there if desired.
pause
