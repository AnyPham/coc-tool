"""Gom tool cho app Android: chép coc, doi-hinh, kich-ban thành một tệp zip, kèm hai mô hình đọc chữ, danh sách tool và danh sách các bản cho app vẽ màn hình.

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

from coc.tools import TOOLS  # noqa: E402

LEARNED = "doi-hinh/da-hoc.json", "doi-hinh/nho-the.json"   # tool đang chạy ở máy này ghi vào đây suốt: lấy bản đã cất trong git
FOLDERS = "coc", "doi-hinh", "kich-ban"


def git(*command):
    return subprocess.run(["git", "-c", "core.quotepath=off", *command], cwd=ROOT, capture_output=True, check=True).stdout


def names(*command):
    return git(*command, *FOLDERS).decode().splitlines()


def blobs():
    """Mọi tệp của tool như đang cất trong git: {tên: nội dung}. Tệp trên đĩa thì Windows đã đổi dấu xuống dòng nên mã sẽ khác."""
    all_ = names("ls-tree", "-r", "--name-only", "HEAD")
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input="".join(f"HEAD:{n}\n" for n in all_).encode(), capture_output=True, check=True).stdout
    data, at = {}, 0
    for name in all_:   # mỗi tệp: một dòng "mã loại cỡ", nội dung, một dấu xuống dòng
        end = out.index(b"\n", at)
        size = int(out[at:end].split()[2])
        data[name] = out[end + 1:end + 1 + size]
        at = end + size + 2
    return data


def versions(data=None):
    """Các bản đã ra, bản mới nhất đứng đầu."""
    return json.loads(data or (ROOT / "coc" / "cac-ban.json").read_text("utf-8"))


def tools():
    return [{"name": t.name, "hint": t.hint, "numbers": t.numbers, "switches": t.switches} for t in TOOLS]


def main(out, game):
    import rapidocr_onnxruntime
    out.mkdir(parents=True, exist_ok=True)
    sign = hashlib.sha1()
    # Chỉ lấy tệp có trong git: trí nhớ và đội hình tải về là của riêng từng máy. Tệp nào đang sửa dở thì mới lấy bản trên đĩa,
    # còn lại lấy bản cất trong git cho đúng mã với bản vá, kẻo lần vá đầu tiên lại phải tải hết.
    kept, changed = blobs(), {*names("diff", "--name-only", "HEAD", "--"), *names("ls-files", "-o", "--exclude-standard")} - {*LEARNED}
    with zipfile.ZipFile(out / "tool.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted({*kept, *changed}):
            if name.endswith((".pyc", ".tmp")) or not (ROOT / name).exists():
                continue
            data = (ROOT / name).read_bytes() if name in changed else kept[name]
            if name == "coc/ban.py":   # lúc thử app thì chơi game giả
                data = data.replace(b"com.farlightgames.pgame.gp.vn", game.encode())
            z.writestr(name, data)
            sign.update(name.encode() + data)
    (out / "tool.txt").write_text(f"{versions()[0]['so']} {sign.hexdigest()}", "utf-8")   # khác đi thì app biết là phải chép lại
    for short in "det", "rec":
        shutil.copy(Path(rapidocr_onnxruntime.__file__).parent / "models" / f"ch_PP-OCRv4_{short}_infer.onnx", out / f"{short}.onnx")
    (out / "tools.json").write_text(json.dumps(tools(), ensure_ascii=False), "utf-8")
    shutil.copy(ROOT / "coc" / "cac-ban.json", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
