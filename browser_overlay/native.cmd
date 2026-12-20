@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" -B -m browser_overlay.native
