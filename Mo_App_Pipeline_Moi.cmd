@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" scripts\govdoc_web.py --pipeline research --port 8766 --data-dir data\operational_research_trial
pause
