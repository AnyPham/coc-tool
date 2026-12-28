@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe call "%~dp0cai-dat.bat" || exit /b
start "" .venv\Scripts\pythonw.exe app.py --trung
