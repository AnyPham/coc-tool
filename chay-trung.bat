@echo off
cd /d "%~dp0"
if not exist app.py (
    echo Ban dang mo tool ngay trong file nen nen no khong chay duoc.
    echo Bam chuot phai vao file nen, chon Extract All, hoac 7-Zip roi Extract Here. Xong mo thu muc vua giai nen va bam lai.
    pause
    exit /b 1
)
rem Ban tai ve co san thu muc python. Ban ma nguon thi khong, phai cai mot lan vao .venv
set "PY=python\pythonw.exe"
if not exist %PY% set "PY=.venv\Scripts\pythonw.exe"
if not exist %PY% call "%~dp0cai-dat.bat" || exit /b
start "" %PY% -E -s app.py --trung
