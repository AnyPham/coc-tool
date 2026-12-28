"""Gom tool cho app Android: chép coc, doi-hinh, kich-ban thành một tệp zip, hai mô hình đọc chữ, và ghi danh sách tool cho app vẽ màn hình.

    python gom.py thư-mục-ra tên-gói-game
"""
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import rapidocr_onnxruntime  # noqa: E402
from coc.tools import TOOLS  # noqa: E402

LEARNED = "doi-hinh/da-hoc.json", "doi-hinh/nho-the.json"   # tool đang chạy ở máy này ghi vào đây suốt: lấy bản đã cất trong git
out, game, sign = Path(sys.argv[1]), sys.argv[2], hashlib.sha1()
out.mkdir(parents=True, exist_ok=True)
# chỉ lấy tệp có trong git: trí nhớ và đội hình tải về là của riêng từng máy
files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "coc", "doi-hinh", "kich-ban"], cwd=ROOT, capture_output=True, check=True).stdout
with zipfile.ZipFile(out / "tool.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in files.decode().splitlines():
        if not name.endswith((".pyc", ".tmp")):
            data = (ROOT / name).read_bytes()
            if name in LEARNED:
                data = subprocess.run(["git", "show", f"HEAD:{name}"], cwd=ROOT, capture_output=True, check=True).stdout
            if name == "coc/ban.py":   # lúc thử app thì chơi game giả
                data = data.replace(b"com.farlightgames.pgame.gp.vn", game.encode())
            z.writestr(name, data)
            sign.update(name.encode() + data)
(out / "tool.txt").write_text(sign.hexdigest(), "utf-8")   # khác đi thì app biết là phải chép lại
for short in "det", "rec":
    shutil.copy(Path(rapidocr_onnxruntime.__file__).parent / "models" / f"ch_PP-OCRv4_{short}_infer.onnx", out / f"{short}.onnx")
(out / "tools.json").write_text(json.dumps(
    [{"name": t.name, "hint": t.hint, "numbers": t.numbers, "switches": t.switches} for t in TOOLS], ensure_ascii=False), "utf-8")
