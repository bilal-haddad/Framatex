@echo off
rem FRAMATEX - recette mobile sur Wi-Fi prive uniquement (Ctrl+C pour fermer).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_mobile_test.ps1" %*
exit /b %errorlevel%
