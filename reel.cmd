@echo off
set "PYTHONPATH=%~dp0"
if not exist "%~dp0venv\Scripts\python.exe" (echo Local Video Maker is not installed yet. In this folder run:  python install.py & pause & exit /b 1)
"%~dp0venv\Scripts\python.exe" -X utf8 -m reel %*
