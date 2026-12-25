@echo off
REM ============================================================
REM  Starts Ad Shield WITH administrator rights.
REM  You'll get a Windows UAC prompt -- click YES.
REM  Use this if double-clicking AdShield.pyw doesn't ask for admin
REM  (Windows won't put "Run as administrator" on a .pyw file).
REM ============================================================
cd /d "%~dp0"
set "APP=%~dp0AdShield.pyw"
powershell -NoProfile -Command ^
 "try { Start-Process -FilePath 'pythonw.exe' -ArgumentList '\"%APP%\"' -Verb RunAs } catch { Start-Process -FilePath 'python.exe' -ArgumentList '\"%APP%\"' -Verb RunAs }"
