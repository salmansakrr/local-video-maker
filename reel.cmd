@echo off
set "PYTHONPATH=%~dp0"
"%~dp0venv\Scripts\python.exe" -X utf8 -m reel %*
