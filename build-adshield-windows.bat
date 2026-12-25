@echo off
setlocal enabledelayedexpansion
title Build Ad Shield .exe
cd /d "%~dp0"
echo ==================================================
echo    Building Ad Shield.exe
echo ==================================================
echo.
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY ( where py >nul 2>&1 && set "PY=py" )
if not defined PY (
  echo [X] Python was not found on this PC.
  echo     Install it from https://www.python.org/downloads/
  echo     ^(tick "Add Python to PATH" during setup^), then run this again.
  echo.
  pause
  exit /b 1
)
echo [1/3] Using Python: %PY%
if not exist "AdShield.pyw" (
  echo [X] AdShield.pyw is not in this folder.
  echo     Put this .bat next to AdShield.pyw ^(and adshield.ico^), then run it again.
  echo.
  pause
  exit /b 1
)
echo [2/3] Installing PyInstaller + tray libraries ^(one-time, needs internet^)...
%PY% -m pip install --upgrade --quiet pyinstaller pystray pillow
if errorlevel 1 (
  echo [X] Could not install the build tools. Check your internet and try again.
  echo.
  pause
  exit /b 1
)
echo [3/3] Building the .exe ^(this takes a minute, please wait^)...
set "ICON="
if exist "adshield.ico" set "ICON=--icon adshield.ico"
%PY% -m PyInstaller --onefile --noconsole --clean --uac-admin --name "Ad Shield" %ICON% ^
  --hidden-import pystray._win32 AdShield.pyw
if errorlevel 1 (
  echo.
  echo [X] The build failed. Scroll up for the red error text and send it to me.
  echo.
  pause
  exit /b 1
)
echo.
echo ==================================================
echo    Done!  Your app is here:
echo    "%cd%\dist\Ad Shield.exe"
echo ==================================================
echo.
echo  - You can move "Ad Shield.exe" anywhere (Desktop, etc).
echo  - It asks for administrator permission when opened - that's expected,
echo    it needs it to switch blocking on and off.
echo.
pause
