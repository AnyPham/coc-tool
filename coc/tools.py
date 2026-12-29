"""Các tool có trong app. Muốn thêm tool mới: viết một hàm tạo rồi thêm một mục vào TOOLS.

Hàm tạo nhận (device, reader, log, v) với v là các ô cài đặt theo tên, trả về thứ có run() và stop().
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .ban import MARK, must_be_checked
from .climb import Climber
from .engine import Runner, load
from .fast import FastReader
from .fish import Fisher
from .learn import Escape
from .rally import Rally, Watcher

HERE = Path(__file__).parent.parent


@dataclass
class Tool:
    name: str
    hint: str
    make: Callable
    numbers: list = field(default_factory=list)    # (tên, nhãn, mặc định, nhỏ nhất, lớn nhất)
    switches: list = field(default_factory=list)   # (tên, nhãn, bật sẵn)

    def usual(self):
        """Các ô cài đặt lúc chưa ai chỉnh."""
        return {key: value for key, _, value, *_ in self.numbers} | {key: on for key, _, on in self.switches}


def artifacts(device, reader, log, v):
    if not v["watch"]:
        must_be_checked("Tìm cổ vật")
    runner = Runner(device, FastReader(reader), load(HERE / "kich-ban" / "co-vat.json"), log=log, live=not v["watch"],
                    rounds=v["rounds"], min_win=v["win"], keep=v["keep"], max_mult=v["mult"], protect=v["protect"],
                    pause=0.8, shots=HERE / f"anh-dung{MARK}")
    runner.escape = None if v["watch"] else Escape(runner)
    return runner


def stages(device, reader, log, v):
    must_be_checked("Chạy ải")
    climber = Climber(device, reader, log, rounds=v["rounds"], tries=v["tries"], link=v["link"], relearn=v["relearn"])
    if v.get("rally"):
        must_be_checked("Tổng tiến công")
        climber.rally = Rally(climber)
    return climber


def rallies(device, reader, log, v):
    must_be_checked("Tổng tiến công")
    return Watcher(device, reader, log)


def fishing(device, reader, log, v):
    must_be_checked("Câu cá")
    return Fisher(device, reader, log, limit=v["rods"], times=v["times"], keep=v["keep"], claim=v["claim"], bait=v["bait"])


TOOLS = [
    Tool("Tìm cổ vật", "Mở màn Phiêu Lưu Cổ Vật trong game rồi bấm Bắt đầu.", artifacts,
         [("win", "Không có kỷ lục: đánh khi tỷ lệ thắng từ (%)", 0, 0, 100),
          ("rounds", "Số lượt (0 = tới khi hết đuốc)", 0, 0, 9999),
          ("keep", "Giữ lại ít nhất (đuốc)", 0, 0, 99999),
          ("mult", "Hệ số nhân tối đa", 1, 1, 100)],
         [("protect", "Có cổ vật phá kỷ lục thì gặp Zobo là rút lui", True),
          ("watch", "Chỉ xem, không bấm", False)]),
    Tool("Chạy ải", "Bấm Bắt đầu là tool tự vào ải, sắp đội hình theo critterformations.com rồi đánh. "
                    "Không qua thì đổi đội khác, hết đội thì tự xếp.", stages,
         [("rounds", "Số ải (0 = chạy tới khi không qua được)", 0, 0, 9999),
          ("link", "Đội của link: đánh mấy trận rồi mới đổi", 2, 1, 99),
          ("tries", "Mỗi ải đánh tối đa (trận)", 300, 1, 999)],
         [("relearn", "Ghi nhớ lại thẻ thú (khi có thú mới)", False),
          ("rally", "Chạy song song: canh tổng tiến công, trận đánh chạy ngầm", False)]),
    Tool("Câu cá", "Bấm Bắt đầu là tool tự vào Cuộc Thi Câu Cá rồi câu, sự kiện chưa mở thì nó chờ tới giờ. "
                   "Hệ số nhân 10 thì mỗi lần câu tốn 10 cần và điểm nhân 10. "
                   "Tool không bao giờ tự xả mồi, chỉ báo bạn đang có mấy bịch: bạn tự xả trong game rồi tool câu.", fishing,
         [("keep", "Chừa lại bao nhiêu cần", 0, 0, 99999),
          ("times", "Hệ số nhân cần (0 = để như trong game)", 0, 0, 500),
          ("rods", "Câu bao nhiêu cần thì dừng (0 = câu tới hết)", 0, 0, 99999)],
         [("bait", "Chỉ câu trong 10 phút xả mồi, hết giờ là dừng", False),
          ("claim", "Tự nhận quà ở các mốc, có cần câu tốt hơn", False)]),
    Tool("Tổng tiến công", "Đứng ở màn chính canh loa báo, có người mở tổng tiến công là vào xin tham gia ngay. "
                           "Xin rồi phải được người mở trận duyệt mới vào đánh. Đánh xong tool ghi hạng và số huy hiệu được thưởng, cộng dồn lại. "
                           "Muốn vừa đánh ải vừa canh thì bật công tắc ở tool Chạy ải.", rallies),
]
