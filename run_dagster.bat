@echo off
cd /d "%~dp0"
".\.venv\Scripts\dagster.exe" dev -f orchestration/definitions.py %*
