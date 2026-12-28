@echo off
rem Cai mot lan tren may moi, chay.bat tu goi tep nay khi chua cai. Chu khong dau de cua so den nao cung hien dung.
cd /d "%~dp0"
set "PY="
set "HOME312=%LocalAppData%\Programs\Python\Python312\python.exe"
py -3.12 -c "import tkinter" >nul 2>nul && set "PY=py -3.12"
if not defined PY if exist "%HOME312%" set PY="%HOME312%"
if not defined PY (
    echo May nay chua co Python 3.12. Bam phim bat ky de tai tu python.org va cai, hoac dong cua so nay de thoi.
    pause >nul
    echo Dang tai Python, 27 MB...
    curl -fL -o "%TEMP%\python-3.12.10.exe" https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
    echo Dang cai Python, chung mot phut...
    if exist "%TEMP%\python-3.12.10.exe" start /wait "" "%TEMP%\python-3.12.10.exe" /quiet InstallAllUsers=0 Include_launcher=0 Include_test=0
    del "%TEMP%\python-3.12.10.exe" 2>nul
)
if not defined PY if exist "%HOME312%" set PY="%HOME312%"
if not defined PY goto thieu
echo Dang cai thu vien, chung vai phut, dung dong cua so nay...
%PY% -m venv .venv || goto hong
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto hong
echo Xong.
exit /b 0

:thieu
echo Khong tu cai duoc Python. Trinh duyet se tai bo cai ve, ban mo len, bam Install Now, xong thi mo lai tool.
start "" https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
pause
exit /b 1

:hong
if exist .venv rmdir /s /q .venv
echo Cai chua xong, xem dong loi o tren, kiem tra mang roi mo lai.
pause
exit /b 1
