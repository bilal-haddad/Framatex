@echo off
rem Sauvegarde locale automatique FRAMATEX (facultative, desactivee par defaut). Sans option : etat seulement.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0schedule_backup_windows.ps1" %*
exit /b %ERRORLEVEL%
