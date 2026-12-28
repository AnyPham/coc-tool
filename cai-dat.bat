@echo off
rem Cai mot lan tren may moi, chay.bat tu goi tep nay khi chua cai. Chu khong dau de cua so den nao cung hien dung.
cd /d "%~dp0"
set "PY="
set "HOME312=%LocalAppData%\Programs\Python\Python312\python.exe"
py -3.12 -c "import tkinter" >nul 2>nul && set "PY=py -3.12"
if not defined PY if exist "%HOME312%" set PY="%HOME312%"
if not defined PY (
    echo May nay chua co Python 3.12. Bam phim bat ky de cai bang winget cua Windows, hoac dong cua so nay de thoi.
    pause >nul
    call winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
)
if not defined PY if exist "%HOME312%" set PY="%HOME312%"
if not defined PY goto thieu
echo Dang cai thu vien, chung vai phut, dung dong cua so nay...
%PY% -m venv .venv || goto hong
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto hong
echo Xong.
exit /b 0

:thieu
echo Khong cai duoc Python. Ban tai Python 3.12 o python.org, cai xong thi mo lai.
pause
exit /b 1

:hong
if exist .venv rmdir /s /q .venv
echo Cai chua xong, xem dong loi o tren, kiem tra mang roi mo lai.
pause
exit /b 1
