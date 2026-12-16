@echo off
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo Khong tim thay Python trong .venv cua workspace.
  pause
  exit /b 1
)
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0scripts\review_training_supplement.py"
