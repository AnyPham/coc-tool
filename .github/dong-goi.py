"""Gom tool, Python và thư viện vào coc-tool.zip, tải về giải nén là chạy, khỏi cài gì. GitHub tự chạy tệp này mỗi khi có bản mới.

Muốn thử ở máy mình thì ghi thay đổi vào git trước, rồi: .venv\\Scripts\\python .github\\dong-goi.py <thư mục chưa có>
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE, OUT = Path(__file__).parent.parent, Path(sys.argv[1]).resolve()
BOX = OUT / "coc-tool"
PY = BOX / "python"
SITE = PY / "Lib" / "site-packages"
BASE = Path(sys.base_prefix)
SYSTEM = Path(os.environ["SystemRoot"], "System32")

OUT.mkdir(parents=True)
subprocess.run(["git", "archive", "--format=zip", "-o", OUT / "ma.zip", "HEAD"], cwd=HERE, check=True)   # đúng những tệp có trên GitHub, không kèm bài thử
shutil.unpack_archive(OUT / "ma.zip", BOX)
(OUT / "ma.zip").unlink()
new = json.loads((HERE / "coc" / "cac-ban.json").read_text("utf-8"))[0]
(BOX / "so-ban.txt").write_text(str(new["so"]))   # hiện trên tiêu đề cửa sổ, trùng với số trên trang tải và trong app điện thoại
(OUT / "moi.md").write_text("Có gì mới:\n" + "".join(f"- {line}\n" for line in new["moi"]) + "\nMáy tính: tải coc-tool.zip, giải nén ra rồi bấm đúp chay.bat (bản Trung là chay-trung.bat). "
                            "Điện thoại Android: tải coc-tool.apk rồi mở lên cài.\n", "utf-8")

# Python: bỏ phần dành cho lập trình viên và thư viện cài riêng của máy đang đóng gói
drop = {BASE: {"Doc", "Tools", "include", "libs", "Scripts", "NEWS.txt"},
        BASE / "Lib": {"test", "idlelib", "ensurepip", "turtledemo", "pydoc_data", "lib2to3", "site-packages"},
        BASE / "tcl": {"tix8.4.3"}, BASE / "tcl" / "tcl8.6": {"tzdata"}, BASE / "tcl" / "tk8.6": {"demos"}}
shutil.copytree(BASE, PY, ignore=lambda folder, names: {"__pycache__"} | drop.get(Path(folder), set())
                | {n for n in names if n.startswith("python-")})   # máy của GitHub để quên bộ cài Python trong đó, 27 MB
for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"):   # máy mới cài Windows chưa có, đọc chữ cần tới
    if not (PY / name).exists():
        shutil.copy(SYSTEM / name, PY)

# adb của Google để điều khiển giả lập, phòng khi giả lập ở máy người dùng không có hay nằm chỗ lạ
(BOX / "adb").mkdir()
urllib.request.urlretrieve("https://dl.google.com/android/repository/platform-tools-latest-windows.zip", OUT / "adb.zip")
shutil.unpack_archive(OUT / "adb.zip", OUT / "adb")
for name in ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll", "NOTICE.txt"):
    shutil.copy(OUT / "adb" / "platform-tools" / name, BOX / "adb")

subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-compile", "--target", SITE, "-r", HERE / "requirements.txt"], check=True)
shutil.rmtree(SITE / "bin", ignore_errors=True)
for f in [*SITE.glob("cv2/opencv_videoio_ffmpeg*.dll"), *SITE.glob("PIL/_avif*.pyd")]:   # chỉ để đọc video và ảnh AVIF, nặng 47 MB
    f.unlink()
for d in [*(SITE / "onnxruntime" / n for n in ("tools", "transformers", "quantization")), *SITE.rglob("tests")]:   # nửa số tệp, tool không dùng
    shutil.rmtree(d, ignore_errors=True)

# Chạy bằng đúng Python vừa gom, giấu mọi thứ khác của máy đi: dịch sẵn cho lần mở đầu khỏi chậm, rồi thử nạp hết và đọc một dòng chữ
env = {"SystemRoot": os.environ["SystemRoot"], "PATH": str(SYSTEM), "PYTHONIOENCODING": "utf-8"} | {k: os.environ[k] for k in ("TEMP", "LOCALAPPDATA", "APPDATA", "USERPROFILE") if k in os.environ}
run = [PY / "python.exe", "-E", "-s"]
for mode, folder in (("unchecked-hash", PY / "Lib"), ("checked-hash", BOX / "coc")):   # mã của tool thì vẫn sửa được, sửa là nhận ngay
    subprocess.run([*run, "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", mode, folder], cwd=BOX, env=env, check=True)
code = """
import app, cv2, numpy, tkinter
from coc.device import HERE, Device
from coc.vision import Reader
tkinter.Tcl()
print("adb kem theo thay:", Device.list(str(HERE / "adb" / "adb.exe")))
img = numpy.full((90, 420, 3), 255, numpy.uint8)
cv2.putText(img, "COC Tool 2026", (15, 60), 0, 1.6, (0, 0, 0), 4)
text = Reader().read(img)[0].text
assert "2026" in text, text
print("Chay duoc, doc ra:", text)
"""
subprocess.run([*run, "-c", code], cwd=BOX, env=env, check=True)
subprocess.run(["curl", "--version"], env=env, check=True, capture_output=True)   # Windows phải có sẵn curl, xem coc/formation.py
assert (PY / "pythonw.exe").exists()   # chay.bat mở tool bằng tệp này

shutil.make_archive(str(OUT / "coc-tool"), "zip", OUT, "coc-tool")
print(f"{(OUT / 'coc-tool.zip').stat().st_size / 1e6:.0f} MB")
