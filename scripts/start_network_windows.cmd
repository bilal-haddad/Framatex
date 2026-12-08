@echo off
rem FRAMATEX - acces ordinateur + telephone sur Wi-Fi prive, mode normal, HTTPS (Ctrl+C pour fermer).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_network_windows.ps1" %*
exit /b %errorlevel%
