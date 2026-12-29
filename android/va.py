"""Đưa bản vá lên cho app điện thoại: người dùng mở app là thấy bảng báo, bấm Cập nhật là xong, khỏi tải lại app.

Làm sau khi đã ghi bản mới vào coc/cac-ban.json, ghi vào git và đẩy nhánh main:
    .venv\\Scripts\\python -X utf8 android\\va.py           đưa lên GitHub, thẻ va
    .venv\\Scripts\\python -X utf8 android\\va.py thu-mục    chỉ ghi ra thư mục đó để thử (xem -Pva trong app/build.gradle.kts)

App lấy từng tệp ở đúng lần ghi (commit) đó trên GitHub, tệp nào mã SHA-256 khác với tệp nó đang có thì mới tải.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from gom import ROOT, blobs, git, tools, versions

JAVA = r"C:\Program Files\Java\jdk-17\bin\java.exe"


def plan():
    files = blobs()
    return {"ma": git("rev-parse", "HEAD").decode().strip(), "cac-ban": versions(files["coc/cac-ban.json"])[:20], "tool": tools(),
            "tep": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}


def write(folder):
    """Tệp va.json: dòng đầu là chữ ký, từ dòng hai là nội dung đã ký."""
    body = json.dumps(plan(), ensure_ascii=False).encode()
    with tempfile.TemporaryDirectory() as box:
        (Path(box) / "va").write_bytes(body)
        sign = subprocess.run([JAVA, str(ROOT / "android" / "Ky.java"), str(Path(box) / "va")], capture_output=True, check=True).stdout.strip()
    (folder / "va.json").write_bytes(sign + b"\n" + body)


def push(folder):
    """Thẻ (tag) va mỗi lần là một tệp mới, không giữ bản cũ. Không dùng nhánh, kẻo GitHub cứ gợi ý gộp nó vào main."""
    own = {k: git("config", k).decode().strip() for k in ("user.name", "user.email", "credential.https://github.com.username")}
    url = git("remote", "get-url", "origin").decode().strip()
    run = lambda *c: subprocess.run(["git", *c], cwd=folder, check=True)
    run("init", "-q")
    for k, v in own.items():
        run("config", k, v)
    run("add", ".")
    run("commit", "-qm", f"Bản vá số {versions()[0]['so']}")
    run("push", "-qf", url, "HEAD:refs/tags/va")


if __name__ == "__main__":
    if git("status", "--porcelain", "--", "coc", "kich-ban"):
        sys.exit("Còn thay đổi chưa ghi vào git.")
    if len(sys.argv) > 1:
        write(Path(sys.argv[1]))
    else:
        git("fetch", "-q", "origin", "main")
        if subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"], cwd=ROOT).returncode:
            sys.exit("Chưa đẩy nhánh main nên app không tải được tệp.")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as box:
            write(Path(box))
            push(box)
        print(f"Đã đưa lên bản vá số {versions()[0]['so']}.")
