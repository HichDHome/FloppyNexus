@echo off
rem Met a jour Ziskbit (applications, lanceur, skin) depuis GitHub.
rem Remplace Mettre-a-jour-les-applications.vbs (VBScript depécié par Microsoft).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\mettre-a-jour-apps.ps1"
pause
