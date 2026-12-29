"""Bản game đang chơi: bản Việt (chay.bat) hoặc bản Trung (chay-trung.bat). Hai bản dùng chung mọi thứ, chỉ khác những gì ghi ở đây.

Chữ tiếng Trung nằm trong kich-ban/tieng-trung.json: bên trái là chữ tool vẫn tìm ở bản Việt, bên phải là chữ của bản Trung.
Game hiện chữ khác thì chỉ sửa tệp đó. Tool không có tên trong "da_kiem" thì chỉ xem, không bấm.
"""
import json
import os
from pathlib import Path

HERE = Path(__file__).parent.parent
TRUNG = os.environ.get("COC_BAN") == "trung"   # app.py đặt khi mở bằng chay-trung.bat
GAME, OTHER = "com.farlightgames.pgame.gp.vn", "com.lilithgame.pgame.android.cn"   # game của bản này, game của bản kia
if TRUNG:
    GAME, OTHER = OTHER, GAME
MARK = "-trung" if TRUNG else ""   # gắn vào tên các tệp trí nhớ, kẻo thú và trận đánh của hai bản lẫn vào nhau
_book = json.loads((HERE / "kich-ban" / "tieng-trung.json").read_text("utf-8")) if TRUNG else {}
TEXT = _book.get("chu", {})
CHECKED = _book.get("da_kiem", [])


def keys(name):
    """Các mẩu chữ tiếng Trung của một nhóm (đi tiếp, tiền, kỷ lục...), bản Việt thì rỗng."""
    return _book.get("nhom", {}).get(name, [])


def must_be_checked(tool):
    if TRUNG and tool not in CHECKED:
        raise ValueError(f"{tool} ở bản Trung còn khóa. Sự kiện này chưa mở trong game Trung nên tool chưa học được chữ của nó, bấm bừa là dễ mất đồ. "
                         "Muốn xem thử thì bật 'Chỉ xem, không bấm'.")
