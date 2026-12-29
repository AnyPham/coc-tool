"""Tổng tiến công: nhìn ảnh thật (bản Trung chụp trên MuMu 27/12/2026, bản Việt trên LDPlayer 28/12), còn luồng thì chạy với game giả."""
import itertools
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

import chat_gia
from coc import climb, learn, rally
from coc.climb import BACK
from coc.device import DeviceError
from coc.rally import CHAT, EMPTY, GOLD, HEAD, JOIN, NO, ROW, ZOOM, Rally, Watcher, bars, cards, clocks, hidden, horn, pile
from doc_nho import quick_reader

HERE = Path(__file__).parent.parent


# ---- bản Việt ----
@pytest.fixture(scope="module")
def reader():
    return quick_reader()


@pytest.fixture(scope="module")
def anh():
    """Các màn thật của bản Việt. Loa và bảng chưa xin thì ghép từ ảnh thật của bản Trung, hai bản dùng chung hình."""
    real = lambda name: cv2.imread(str(next((HERE / "tests" / "anh-that").glob(name + ".*"))))
    out = {n: real("viet-" + n) for n in ("nha", "nha-danh", "nha-thua", "nha-trum", "xep-auto-tat", "xep-auto-bat", "tran-auto",
                                          "ban-do-vang", "bao-cao", "tin-ngay", "chat-het-han", "chat-con-han")}
    out |= {"bảng": real("trung-tong-bang"), "bảng đã xin": real("viet-tong-bang-da-xin"), "loa": out["nha"].copy(),
            "thẻ": real("viet-tong-moi"), "thẻ đã xin": real("viet-tong-the-da-xin"),
            "tổng xong": real("viet-tong-xong"), "thẻ sát giờ": real("viet-tong-the-sat-gio"),
            "thẻ kề nhau": real("viet-tong-the-canh-nhau"), "thẻ bị đè": real("viet-tong-the-bi-de"), "thẻ ria": real("viet-tong-the-ria"),
            "chồng đã xin": real("viet-tong-chong-da-xin"), "chồng đang đánh": real("viet-tong-chong-dang-danh"), "bảng nhiều trận": real("viet-tong-danh-sach"),
            "hỏi ô đất": real("viet-hoi-o-dat"), "bản đồ đang tải": real("viet-tong-dang-tai")}
    out["loa"][1370:1510, 270:380] = real("trung-nha-loa")[1370:1510, 270:380]
    return out


class May:
    """Game giả: mỗi màn là một ảnh, bấm đúng nút thì sang màn khác."""
    def __init__(self, anh, at, moves):
        self.anh, self.at, self.moves, self.taps = anh, at, moves, []

    def screenshot(self):
        return self.anh[self.at]

    def front(self):
        return climb.GAME

    def tap(self, x, y):
        self.taps.append((x, y))
        self.at = next((to for (at, tx, ty), to in self.moves.items() if at == self.at and abs(tx - x) < 40 and abs(ty - y) < 40), self.at)

    def hit(self, x, y):
        self.tap(x, y)

    def swipe(self, x1, y1, x2, y2, ms):
        """Kéo ở cột kênh chat hay ở giữa màn hình thì sang màn ghi trong moves: (màn, 72 hay 0, 1 là kéo xuống, -1 là kéo lên)."""
        self.at = self.moves.get((self.at, 72 if x1 == 72 else 0, 1 if y2 > y1 else -1), self.at)


@pytest.fixture
def clock(monkeypatch):
    """Đồng hồ giả, chỉ nhích khi tool chờ, để bài thử khỏi chờ thật."""
    now = [1e9]
    fake = type("", (), {"time": staticmethod(lambda: now[0]), "strftime": staticmethod(time.strftime)})
    monkeypatch.setattr(climb, "time", fake)
    monkeypatch.setattr(rally, "time", fake)
    monkeypatch.setattr(learn.Escape.__init__, "__defaults__", (None, fake.time))
    return now


def ticking(monkeypatch, clock):
    """Ảnh thì đứng yên, cho đồng hồ của các thẻ trên bản đồ chạy theo giờ giả."""
    for name, find in (("cards", cards), ("clocks", clocks)):
        monkeypatch.setattr(rally, name, lambda *seen, find=find: [(x, y, left - int(clock[0] - 1e9)) for x, y, left in find(*seen)])


def test_viet_nhin_dung_man(anh, reader):
    c = climb.Climber(None, reader, print)
    c.rally = Rally(c)
    assert {n: c.where(i) for n, i in anh.items() if "ả" not in n} == {
        "nha": "nhà", "nha-danh": "nhà", "nha-thua": "nhà", "nha-trum": "nhà", "loa": "nhà", "xep-auto-tat": "xếp", "xep-auto-bat": "xếp", "tran-auto": "đánh",
        "ban-do-vang": "bản đồ vàng", "thẻ": "bản đồ vàng", "thẻ đã xin": "bản đồ vàng", "thẻ sát giờ": "bản đồ vàng", "thẻ kề nhau": "bản đồ vàng",
        "thẻ bị đè": "bản đồ vàng", "thẻ ria": "bản đồ vàng", "tổng xong": "tổng xong", "bao-cao": None, "tin-ngay": None, "chat-het-han": None, "chat-con-han": None,
        "chồng đã xin": "bản đồ vàng", "chồng đang đánh": "bản đồ vàng", "hỏi ô đất": None}
    assert c.rally.place(anh["bản đồ đang tải"]) is None and c.rally.loading(anh["bản đồ đang tải"]) and not c.rally.loading(anh["thẻ"])
    assert [c.rally.mini(anh[n]) for n in ("nha", "nha-danh", "nha-thua", "nha-trum")] == [None, "33-13", "thua", "trùm"]
    assert [horn(anh[n]) for n in ("loa", "nha", "nha-danh", "nha-thua")] == [True, False, False, False]
    assert not climb.auto_on(anh["xep-auto-tat"]) and climb.auto_on(anh["xep-auto-bat"])
    assert [len(cards(reader.read(anh[n]))) for n in ("thẻ", "thẻ đã xin", "ban-do-vang")] == [1, 0, 0]
    assert [len(hidden(reader.read(anh[n]), anh[n])) for n in ("thẻ bị đè", "thẻ ria", "thẻ kề nhau", "thẻ", "thẻ đã xin", "thẻ sát giờ", "ban-do-vang")] == [1, 1, 0, 0, 0, 0, 0]
    assert c.rally.ready(anh["bảng"]) and not c.rally.ready(anh["bảng đã xin"])


def test_viet_co_loa_thi_vao_xin_roi_quay_ra(anh, reader):
    """Lần đầu trong ngày vào bản đồ còn gặp bảng báo cáo và tin mùa giải: đóng rồi mới xin."""
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    may = May(anh, "tran-auto", {("tran-auto", *climb.HIDE): "loa", ("loa", *GOLD): "bao-cao", ("bao-cao", *EMPTY): "tin-ngay", ("tin-ngay", *EMPTY): "thẻ",
                                 ("thẻ", x, y): "bảng", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "thẻ đã xin", ("thẻ đã xin", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: w.check()
    for _ in range(2):
        w.step(may.screenshot())
    assert may.at == "nha" and w.summary() == "Lần này xin vào 1 tổng tiến công, được vào đánh và nhận thưởng 0 trận, còn 1 trận chưa tới giờ đánh.", (may.at, said)
    assert may.taps.count(JOIN) == 1, (may.at, may.taps, said)
    may.taps.clear()
    w.step(may.screenshot())   # hết loa thì đứng yên
    assert not may.taps


def test_viet_the_sat_gio_thi_quay_ra_luon(anh, reader):
    """28/12 lúc 17:01: hiện bảng kết quả của trận trước, bấm Xác Nhận xong thì chỉ còn một thẻ 29 giây, bấm vào không ra bảng."""
    may = May(anh, "loa", {("loa", *GOLD): "tổng xong", ("tổng xong", *climb.DONE): "thẻ sát giờ", ("thẻ sát giờ", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: w.check()
    w.step(may.screenshot())
    (x, y, left), = cards(reader.read(anh["thẻ sát giờ"]))
    assert left == 29 and may.at == "nha" and (x, y) not in may.taps, (left, may.at, may.taps)
    assert (w.rally.joined, w.rally.failed) == (0, 0) and "chỉ còn 29 giây, không kịp xin" in said[-1], said


def test_viet_loa_con_keu_ma_da_xin_roi_thi_noi_ro_va_quay_ra(anh, reader, clock):
    """28/12 lúc 22:51: xin rồi mà trận chưa đánh nên loa còn kêu, tool vào ngó lại rồi im lặng quay ra, đọc nhật ký không biết chuyện gì."""
    may = May(anh, "loa", {("loa", *GOLD): "thẻ đã xin", ("thẻ đã xin", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    w.step(may.screenshot())
    assert may.at == "nha" and JOIN not in may.taps and (w.rally.joined, w.rally.failed) == (0, 0), (may.at, may.taps)
    assert [s for s in said if "Không có trận nào mới" in s] == said[-1:], said


def test_viet_nhin_ra_chong_the_va_bang_danh_sach_that(anh, reader):
    """29/12 lúc 7:00 cả liên minh đánh chung một ô: trên bản đồ là một chồng thẻ, trận mới nằm dưới thẻ đã xin hay đang đánh."""
    assert {n: pile(anh[n]) for n in anh if n.startswith(("thẻ", "chồng", "ban-do"))} == {
        "ban-do-vang": None, "thẻ": None, "thẻ đã xin": None, "thẻ sát giờ": None, "thẻ kề nhau": None, "thẻ bị đè": None, "thẻ ria": None,
        "chồng đã xin": (531, 274), "chồng đang đánh": (472, 695)}
    assert not clocks(anh["chồng đã xin"], reader) and not clocks(anh["chồng đang đánh"], reader)
    r = Rally(climb.Climber(None, reader, print))
    assert (r.place(anh["bảng nhiều trận"]), bars(anh["bảng nhiều trận"], ROW)) == ("danh sách", [510, 854, 1198])
    assert [r.left(anh["bảng nhiều trận"], (slice(y - 248, y - 192), HEAD)) for y in (854, 1198)] == [103, 131]


def test_tim_o_gio_den_khop_voi_doc_ca_ban_do(anh, reader):
    for name in ("thẻ", "thẻ kề nhau", "thẻ sát giờ", "thẻ đã xin", "thẻ bị đè", "thẻ ria", "ban-do-vang"):
        full, quick = cards(reader.read(anh[name])), clocks(anh[name], reader)
        assert len(quick) == len(full) and all(abs(a[0] - b[0]) < 6 and abs(a[1] - b[1]) < 6 and a[2] == b[2] for a, b in zip(quick, full)), (name, full, quick)
    for f in (HERE / "tests" / "anh-that").iterdir():   # màn khác thì không được nhận nhầm
        img = cv2.imread(str(f)) if "-the" not in f.stem and "-tong-" not in f.stem else None
        assert img is None or img.shape[:2] != climb.SIZE or not clocks(img, reader), f.name


def test_viet_the_vua_hien_la_bam_ngay_khong_doc_ca_ban_do(anh, reader):
    """29/12 lúc 6:28: thẻ hiện ra rồi mà 10 giây sau tool mới bấm vì mải đọc chữ cả bản đồ, trong khi trận chỉ có 4 chỗ."""
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    looks, full = [], []

    class Slow(May):
        def screenshot(self):
            looks.append(self.at)
            self.at = "thẻ" if looks.count("ban-do-vang") > 2 and self.at == "ban-do-vang" else self.at   # bản đồ mở trước, thẻ hiện sau một nhịp
            return super().screenshot()

    may = Slow(anh, "loa", {("loa", *GOLD): "ban-do-vang", ("thẻ", x, y): "bảng", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "thẻ đã xin",
                            ("thẻ đã xin", *climb.CLOSE): "nha"})
    spy = type("Spy", (), {"read": lambda self, img: (full.append(may.at), reader.read(img))[1], "line": lambda self, img: reader.line(img)})()
    w = Watcher(may, spy, (said := []).append)
    w.wait = lambda seconds: w.check()
    w.step(may.screenshot())
    assert may.at == "nha" and w.rally.joined == 1 and set(full) <= {"thẻ đã xin"}, (may.at, may.taps, full, said)


def test_viet_thay_ro_the_thi_xin_luon_khong_thu_nho(anh, reader):
    """28/12 lúc 22:05: vào bản đồ thấy rõ thẻ còn 1 phút 53 giây, tool thu nhỏ trước nên hai thẻ đang đánh đè lên nó, không xin được."""
    (x, y, left), = cards(reader.read(anh["thẻ kề nhau"]))
    may = May(anh, "loa", {("loa", *GOLD): "thẻ kề nhau", ("thẻ kề nhau", *ZOOM): "thẻ bị đè", ("thẻ kề nhau", x, y): "bảng", ("bảng", *JOIN): "bảng đã xin",
                           ("bảng đã xin", 70, 1505): "ban-do-vang", ("ban-do-vang", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: w.check()
    w.step(may.screenshot())
    assert left == 113 and may.at == "nha" and w.rally.joined == 1 and ZOOM not in may.taps, (left, may.at, may.taps, said)


@pytest.mark.parametrize("opens", [True, False])
def test_viet_the_bi_de_thi_bam_cho_con_thay(anh, reader, clock, opens):
    """Chỉ còn thấy hai số giây của thẻ: bấm vào đó, mỗi lần vào bản đồ chỉ thử một lần."""
    (x, y), = hidden(reader.read(anh["thẻ bị đè"]), anh["thẻ bị đè"])
    may = May(anh, "loa", {("loa", *GOLD): "ban-do-vang", ("ban-do-vang", *ZOOM): "thẻ bị đè", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "thẻ bị đè",
                           ("thẻ bị đè", *climb.CLOSE): "nha"} | ({("thẻ bị đè", x, y): "bảng"} if opens else {}))
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    w.step(may.screenshot())
    assert may.at == "nha" and w.rally.joined == opens and ("bấm không mở được" in said[-1]) != opens, (may.at, may.taps, said)


@pytest.mark.parametrize("found", [True, False])
def test_viet_bam_truot_the_thi_nhin_lai_roi_bam_lan_nua(anh, reader, monkeypatch, clock, found):
    """28/12 ba lần bấm thẻ mà bảng không mở. Bản đồ còn trôi thì thẻ đã sang chỗ khác: nhìn lại rồi bấm chỗ mới."""
    now = clock
    ticking(monkeypatch, clock)
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    x, y, gone = int(x), int(y), anh["thẻ"].copy()
    block, gone[y - 60:y + 80, x - 80:x + 80] = gone[y - 60:y + 80, x - 80:x + 80].copy(), 110
    gone[y + 140:y + 280, x - 180:x - 20] = block
    (x2, y2, _), = cards(reader.read(gone))
    assert abs(x2 - x) > 60
    may = May(anh | {"thẻ trôi": gone}, "loa", {("loa", *GOLD): "thẻ", ("thẻ", x, y): "thẻ trôi", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "thẻ đã xin",
                                               ("thẻ đã xin", *climb.CLOSE): "nha", ("thẻ trôi", *climb.CLOSE): "nha"} | ({("thẻ trôi", x2, y2): "bảng"} if found else {}))
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: now.__setitem__(0, now[0] + seconds)
    w.step(may.screenshot())
    assert may.at == "nha" and w.rally.joined == found and ("bảng không mở" in said[-1]) != found, (may.at, may.taps, said)


@pytest.mark.parametrize("stage, at, rally, taps", [("33-13", "xep-auto-tat", True, 1), ("33-13", "xep-auto-bat", True, 0), ("33-13", "xep-auto-bat", False, 1),
                                                    ("33-13", "xep-auto-tat", False, 0), ("33-10", "xep-auto-tat", True, 0)])
def test_viet_nut_tu_dong(stage, at, rally, taps, anh, reader):
    """Chạy song song thì bật nút A, chạy thường thì tắt, ải trùm thì nút đó bị khóa nên không đụng."""
    may = May(anh, at, {("xep-auto-tat", *climb.AUTO): "xep-auto-bat", ("xep-auto-bat", *climb.AUTO): "xep-auto-tat"})
    c = climb.Climber(may, reader, print)
    c.wait, c.stage, c.rally = lambda seconds: None, stage, Rally(c) if rally else None
    c.set_auto()
    assert may.taps == [climb.AUTO] * taps


# ---- tìm trong chat liên minh ----
WAIT = "Đang Chờ"
A, B = ("Ảo Ảnh(9, 21)", "Tham Gia", "BeTi"), ("Mỏ Vàng Lớn(15, 14)", "Tham Gia", "Mochi")
A0, B0 = ((c[0], WAIT, c[2]) for c in (A, B))   # đã xin vào


@pytest.fixture(scope="module")
def chat(anh):
    """Khung chat và bảng danh sách vẽ giả theo hình thật (xem chat_gia.py), thêm bản đồ không hiện thẻ nào."""
    board = lambda *texts: chat_gia.board([("(9, 21)", "1/12", text, who) for text, who in zip(texts, ("BeTi", "Mochi", "Nami"))])
    return {"chat": chat_gia.chat([(744, *A), (1192, *B0)]), "chat đã xin": chat_gia.chat([(744, *A0), (1192, *B0)]), "chat hai thẻ": chat_gia.chat([(744, *A), (1192, *B)]),
            "chat trống": chat_gia.chat(), "chat mời nhóm": chat_gia.chat(invites=[900]), "chat thế giới": chat_gia.chat(tab=0, invites=[700]),
            "chat kênh khuất": chat_gia.chat(tab=4, top=-400), "bảng 0": board(WAIT, "Tham Gia", "Tham Gia"), "bảng 1": board(WAIT, WAIT, "Tham Gia"), "bảng 2": board(WAIT, WAIT, WAIT)}


def watch(anh, chat, reader, clock, moves, at="loa", blind=None):
    """Canh loa một lượt trên game giả, bản đồ không hiện thẻ nào: (máy giả, tool, các câu báo)."""
    may = May(anh | chat | {"bản đồ": anh["ban-do-vang"], "xong": anh["ban-do-vang"]}, at,
              {("loa", *GOLD): "bản đồ", ("bản đồ", *climb.CLOSE): "nha", ("xong", *climb.CLOSE): "nha", ("bản đồ", *CHAT): "chat", ("xong", *CHAT): "chat đã xin",
               **{(n, *climb.CLOSE): "bản đồ" for n in chat}, ("chat đã xin", *climb.CLOSE): "xong", ("bảng 2", *climb.CLOSE): "xong"} | moves)
    if blind:   # cứ mấy ảnh thì có một ảnh chụp trúng lúc màn đang đổi, không nhìn ra gì
        shot, count = may.screenshot, itertools.count()
        may.screenshot = lambda: np.full_like(shot(), 90) if next(count) % blind == 1 else shot()
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: (clock.__setitem__(0, clock[0] + seconds), w.check())
    w.step(may.screenshot())
    return may, w, said


SIGN = {("bảng 0", 700, 888): "bảng 1", ("bảng 1", 700, 1232): "bảng 2"}   # bảng danh sách: bấm từng dòng


def test_viet_nhin_ra_chat_va_bang_danh_sach(anh, chat, reader):
    r = Rally(climb.Climber(None, reader, print))
    assert {n: r.place(i) for n, i in chat.items()} == {n: "chat" if "chat" in n else "danh sách" for n in chat}
    assert [n for n, i in anh.items() if rally.chatting(i) or r.listed(i)] == ["chat-het-han", "chat-con-han", "bảng nhiều trận"]
    assert [[c[1] for c in rally.invites(chat[n], reader)] for n in ("chat", "chat hai thẻ", "chat đã xin", "chat trống", "chat mời nhóm", "chat thế giới")] == [
        ["(9, 21)"], ["(15, 14)", "(9, 21)"], [], [], [], []]
    assert [len(rally.bars(chat[f"bảng {i}"], rally.ROW)) for i in range(3)] == [2, 1, 0]
    assert rally.shield(chat["chat"]) == 220 and rally.shield(chat["chat kênh khuất"]) is None


def test_viet_chat_that(anh, reader):
    """Ảnh chat thật của bản Việt lúc hai trận đều "Đã hết hạn" (tên đã che). Tô hai nút thành xanh lá thì phải nhận ra cả thẻ bị ô "Tin nhắn chưa đọc" che mất tên."""
    img = anh["chat-het-han"].copy()
    assert Rally(climb.Climber(None, reader, print)).place(img) == "chat" and rally.shield(img) == 387
    assert not [*rally.invites(img, reader)]
    for y in (712, 1160):
        img[y - 32:y + 32, 292:752] = chat_gia.GREEN
    img = chat_gia.write(img, [("Tham Gia", 522, y, 30, (255, 255, 255), True) for y in (712, 1160)])
    assert [c[:2] for c in rally.invites(img, reader)] == [(1160, "(28, 21)"), (712, "(31, 21)")]


def test_viet_the_that_con_han_trong_chat(anh, reader):
    """Trận thật 29/12 lúc 6:09, xin vào được từ chat. Tên người đã che."""
    img = anh["chat-con-han"]
    assert Rally(climb.Climber(None, reader, print)).place(img) == "chat" and rally.shield(img) == 387
    assert [c[:2] for c in rally.invites(img, reader)] == [(1156, "(31, 21)")]


@pytest.mark.parametrize("at", ["thẻ ria", "thẻ"])
def test_viet_the_tren_ban_do_khong_mo_duoc_thi_vao_chat(at, anh, chat, reader, clock):
    """29/12 lúc 6:06: thẻ còn hơn 4 phút chỉ ló một nửa ở mép phải, tool bấm vào đó, bảng không mở, thế là quay ra mà không xem chat. Loa thì đã tắt nên không vào lại nữa."""
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): at, (at, *CHAT): "chat", ("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and ZOOM not in may.taps, (may.at, may.taps, said)
    assert at == "thẻ" or not [t for t in may.taps if t[0] > 850], may.taps


@pytest.mark.parametrize("at, taps", [("thẻ ria", 2), ("thẻ", 4)])
def test_viet_chat_cung_khong_co_thi_thu_lai_the_tren_ban_do(at, taps, anh, chat, reader, clock, monkeypatch):
    """Trận do phe mình mở mà không phải liên minh mình thì chat không có. Thử lại thẻ một lượt nữa rồi quay ra, đừng loay hoay."""
    ticking(monkeypatch, clock)
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): at, (at, *CHAT): "chat trống", ("chat trống", *climb.CLOSE): at, (at, *climb.CLOSE): "nha"})
    fixed = [GOLD, CHAT, climb.CLOSE, ZOOM]
    assert may.at == "nha" and w.rally.joined == 0 and may.taps.count(CHAT) == 1, (may.at, may.taps, said)
    assert len([t for t in may.taps if t not in fixed and t[0] != 72]) == taps and "không mở" in said[-1], (may.taps, said)


def test_viet_ban_do_khong_thay_thi_vao_chat_xin(anh, chat, reader, clock):
    """29/12: có loa mà bản đồ không hiện thẻ nào nên tool quay ra, trong khi chat liên minh có thẻ Tham Gia. Bấm vào đó thì ra bảng danh sách."""
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and ZOOM not in may.taps, (may.at, may.taps, said)
    assert any("ở ô (9, 21)" in s for s in said) and any("4 phút 56 giây nữa đánh" in s for s in said), said


@pytest.mark.parametrize("blind", [2, 3, 50])
def test_viet_lo_mot_anh_nhin_khong_ra_thi_nhin_lai(anh, chat, reader, clock, blind):
    """29/12: ngay lần nhìn đầu tiên không ra màn nào thì tool đứng chờ, không bấm vào bản đồ nữa."""
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "bảng 0"} | SIGN, blind=blind)
    assert may.at == "nha" and w.rally.joined == 2, (may.at, may.taps, said)


def test_viet_chat_mo_thang_bang_xin_vao(anh, chat, reader, clock):
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "bảng", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "xong"})
    assert may.at == "nha" and w.rally.joined == 1, (may.at, may.taps, said)


def test_viet_chat_chi_dua_toi_o_dat_thi_bam_the_tren_ban_do(anh, chat, reader, clock):
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "thẻ", ("thẻ", x, y): "bảng", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "xong"})
    assert may.at == "nha" and w.rally.joined == 1, (may.at, may.taps, said)


@pytest.mark.parametrize("moves", [{("chat thế giới", 72, 220): "chat"}, {("chat thế giới", 72, 220): "chat trống", ("chat trống", 0, 1): "chat"}])
def test_viet_chat_dang_o_kenh_khac_thi_sang_kenh_lien_minh(anh, chat, reader, clock, moves):
    """Kênh khác có thư mời vào nhóm cũng ghi Tham Gia: không được bấm. Thẻ bị tin mới đẩy lên thì kéo xuống tìm."""
    may, w, said = watch(anh, chat, reader, clock, {("bản đồ", *CHAT): "chat thế giới", ("chat", 524, 744): "bảng 0", **moves} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and (524, 700) not in may.taps, (may.at, may.taps, said)


def test_viet_kenh_lien_minh_bi_khuat_thi_keo_cot_kenh(anh, chat, reader, clock):
    may, w, said = watch(anh, chat, reader, clock, {("bản đồ", *CHAT): "chat kênh khuất", ("chat kênh khuất", 72, 1): "chat thế giới", ("chat thế giới", 72, 220): "chat",
                                                   ("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2, (may.at, may.taps, said)


@pytest.mark.parametrize("at", ["chat trống", "chat mời nhóm", "chat đã xin", "chat kênh khuất"])
def test_viet_chat_khong_co_tran_nao_thi_quay_ra(at, anh, chat, reader, clock):
    may, w, said = watch(anh, chat, reader, clock, {("bản đồ", *CHAT): at, ("chat đã xin", *climb.CLOSE): "bản đồ"})
    assert may.at == "nha" and w.rally.joined == 0 and not [t for t in may.taps if t[0] == 524], (may.at, may.taps, said)
    assert ZOOM in may.taps and "Không có trận nào mới" in said[-1], said


def test_viet_the_trong_chat_bam_khong_ra_gi_thi_khong_bam_lai(anh, chat, reader, clock):
    """Trận vừa đánh xong mà thẻ còn xanh: bấm lại một lần phòng khi khung chat trôi, vẫn không ra gì thì sang thẻ khác."""
    may, w, said = watch(anh, chat, reader, clock, {("bản đồ", *CHAT): "chat hai thẻ", ("chat hai thẻ", 524, 744): "bảng 0", ("bảng 2", *climb.CLOSE): "bản đồ"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2, (may.at, may.taps, said)
    assert [t for t in may.taps if t[0] == 524] == [(524, 1191)] * 2 + [(524, 743)], may.taps


def test_viet_khung_chat_dang_troi_thi_bam_dung_cho_moi(anh, chat, reader, clock, monkeypatch):
    """29/12 lúc 7:13: đang đọc chữ thì có tin mới đẩy khung chat lên, tool bấm chỗ cũ trúng thẻ chia sẻ ô đất, hiện bảng "Kiểm tra ô này?"."""
    old = chat["chat"].copy()
    old[640:1240, 143:] = chat["chat"][192:792, 143:]   # lúc đọc thì thẻ còn nằm thấp hơn 448 điểm
    shot, looks = May.screenshot, itertools.count()
    monkeypatch.setattr(May, "screenshot", lambda self: old if self.at == "chat" and next(looks) < 2 else shot(self))
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 1192): "hỏi ô đất", ("hỏi ô đất", *NO): "chat", ("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and NO not in may.taps and [t for t in may.taps if t[0] == 524] == [(524, 743)], (may.at, may.taps, said)


def test_viet_ban_do_tai_hong_thi_vao_lai(anh, chat, reader, clock, monkeypatch):
    """29/12 lúc 7:36: bản đồ đang tải thì game báo "Tải tài nguyên thất bại" rồi đẩy về màn Pinball, tool đứng chờ 15 giây rồi bỏ cuộc."""
    shot, looks = May.screenshot, itertools.count()

    def screenshot(self):
        if self.at == "bản đồ đang tải" and next(looks) > 3:
            self.at = "nha-danh"
        return shot(self)
    monkeypatch.setattr(May, "screenshot", screenshot)
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): "bản đồ đang tải", ("nha-danh", *GOLD): "chồng đã xin", ("chồng đã xin", 531, 274): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and may.taps[:3] == [GOLD, GOLD, (531, 274)], (may.at, may.taps, said)


def test_viet_lenh_bam_bi_treo_thi_van_nhin_lai(anh, chat, reader, clock, monkeypatch):
    """29/12 lúc 7:33: máy ì, lệnh bấm nút chat treo 20 giây. Chat mở rồi mà tool hết giờ chờ nên bỏ đi, không nhìn lại lấy một lần."""
    tap = May.tap
    monkeypatch.setattr(May, "tap", lambda self, *at: (clock.__setitem__(0, clock[0] + 20 * (at == CHAT)), tap(self, *at))[1])
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2, (may.at, may.taps, said)


def test_viet_bang_danh_sach_con_troi_thi_cho_dung_yen(anh, chat, reader, clock, monkeypatch):
    """29/12 lúc 7:20: bảng còn trôi 52 điểm mà tool đã bấm, trượt nút nên game mở bảng của riêng trận đó."""
    moving = chat["bảng 0"].copy()
    moving[286:1480] = np.roll(moving[286:1480], 52, axis=0)
    shot, looks = May.screenshot, itertools.count()
    monkeypatch.setattr(May, "screenshot", lambda self: moving if self.at == "bảng 0" and next(looks) < 2 else shot(self))
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and [t for t in may.taps if t[0] == 700] == [(700, 888), (700, 1232)], (may.at, may.taps, said)


def test_viet_bang_danh_sach_dong_giua_chung_thi_mo_lai(anh, chat, reader, clock):
    """29/12 lúc 7:20: bấm dòng đầu lại ra bảng của riêng trận đó, xin xong thì về bản đồ. Danh sách còn trận khác nên phải mở lại."""
    moves = {("chat", 524, 744): "bảng 0", ("bảng 0", 700, 888): "bảng", ("bảng", *JOIN): "bảng đã xin", ("bảng đã xin", 70, 1505): "xong", ("xong", *CHAT): "chat lại",
             ("chat lại", 524, 744): "bảng 1", ("bảng 1", 700, 1232): "bảng 2"}
    may, w, said = watch(anh, chat | {"chat lại": chat["chat"]}, reader, clock, moves)
    assert may.at == "nha" and w.rally.joined == 2 and may.taps.count((524, 743)) == 2, (may.at, may.taps, said)


def test_viet_lo_bam_trung_the_chia_se_o_dat_thi_bam_huy(anh, chat, reader, clock):
    may, w, said = watch(anh, chat, reader, clock, {("chat", 524, 744): "hỏi ô đất", ("hỏi ô đất", *NO): "chat"})
    assert may.at == "nha" and w.rally.joined == 0 and not [s for s in said if "Màn lạ" in s], (may.at, may.taps, said)


@pytest.mark.parametrize("at, x, y", [("chồng đã xin", 531, 274), ("chồng đang đánh", 472, 695)])
def test_viet_tran_moi_nam_duoi_the_khac_thi_mo_chong_the(at, x, y, anh, chat, reader, clock):
    """29/12 lúc 7:06: loa kêu mà thẻ trên cùng "Đang Chiến Đấu!", tool nói không có trận mới rồi quay ra. Trận mới nằm trong chồng thẻ."""
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): at, (at, x, y): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and CHAT not in may.taps, (may.at, may.taps, said)


def test_viet_chong_the_khong_con_tran_moi_thi_vao_chat(anh, chat, reader, clock):
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): "chồng đã xin", ("chồng đã xin", 531, 274): "bảng 2", ("xong", *CHAT): "chat", ("chat", 524, 744): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and may.taps.count((531, 274)) == 1, (may.at, may.taps, said)


def test_viet_the_chong_nhau_tren_ban_do_mo_ra_bang_danh_sach(anh, chat, reader, clock):
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    may, w, said = watch(anh, chat, reader, clock, {("loa", *GOLD): "thẻ", ("thẻ", x, y): "bảng 0"} | SIGN)
    assert may.at == "nha" and w.rally.joined == 2 and CHAT not in may.taps, (may.at, may.taps, said)


def test_viet_loa_keu_la_co_tran_moi_nen_lan_nao_cung_xem_chat(anh, chat, reader, clock):
    """29/12 lúc 7:06 và 7:10: bản đồ chỉ thấy thẻ đã xin, tool tưởng loa kêu vì trận đó nên không xem chat, lỡ mất trận mới."""
    moves = {("loa", *GOLD): "thẻ đã xin", ("thẻ đã xin", *CHAT): "chat đã xin", ("chat đã xin", *climb.CLOSE): "thẻ đã xin", ("thẻ đã xin", *climb.CLOSE): "nha"}
    may, w, said = watch(anh, chat, reader, clock, moves)
    seen = [may.taps.count(CHAT)]
    for later in (60, 200):
        may.at, w.rally.next, clock[0] = "loa", 0, clock[0] + later
        w.step(may.screenshot())
        seen.append(may.taps.count(CHAT))
    assert seen == [1, 2, 3] and w.rally.joined == 0, (seen, may.taps, said)


# ---- đếm kết quả, treo cả ngày ----
def test_viet_tran_da_xin_danh_xong_thi_ghe_xem_ket_qua_roi_dem(anh, reader, clock):
    """30/12: nhật ký chỉ ghi xin vào mấy trận, không cho biết được vào đánh mấy trận và thưởng bao nhiêu. Bảng kết quả chỉ hiện ở bản đồ,
    nên hết loa thì chờ trận đánh xong rồi ghé vào đọc một lần."""
    may = May(anh, "nha", {("nha", *GOLD): "tổng xong", ("tổng xong", *climb.DONE): "ban-do-vang", ("ban-do-vang", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    w.rally.at = "bảng"
    w.rally.got(290)
    while clock[0] < 1e9 + 290 + rally.FOUGHT:
        w.step(may.screenshot())
    assert not may.taps and "còn 1 trận chưa tới giờ đánh" not in w.summary(), (may.taps, said)
    for _ in range(60):
        w.step(may.screenshot())
    assert may.taps == [GOLD, climb.DONE, climb.CLOSE] and may.at == "nha", (may.taps, said)   # chỉ vào một lần, không lục chat
    assert "hạng 3, được thưởng 63 huy hiệu" in said[-1] and w.summary() == "Lần này xin vào 1 tổng tiến công, được vào đánh và nhận thưởng 1 trận, tổng cộng 63 huy hiệu.", said


def test_viet_xin_ma_khong_duoc_duyet_thi_ghe_xem_mot_lan_roi_thoi(anh, reader, clock):
    may = May(anh, "nha", {("nha", *GOLD): "ban-do-vang", ("ban-do-vang", *climb.CLOSE): "nha"})
    w = Watcher(may, reader, (said := []).append)
    w.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    w.rally.got(100), w.rally.got(290)
    while clock[0] < 1e9 + 290 + rally.FOUGHT + 150:
        w.step(may.screenshot())
    assert may.taps == [GOLD, climb.CLOSE] and "được vào đánh và nhận thưởng 0 trận" in w.summary() and "chưa duyệt" in said[-1], (may.taps, said)


def test_viet_dung_canh_thi_loa_vua_keu_la_vao(anh, reader, clock):
    """Có trận chỉ 4 chỗ: đứng canh thì liếc cái loa liên tục. Máy phải chụp bằng lệnh của Android thì liếc thưa, vì chụp nhiều là LDPlayer hết bộ nhớ."""
    begin, looks, slow = clock[0], [], [0]
    may = May(anh, "nha", {})
    def shot():
        looks.append(clock[0])
        clock[0] += slow[0]
        return anh["loa" if clock[0] >= begin + 1 else "nha"]
    may.screenshot = shot
    w = Watcher(may, reader, print)
    w.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    w.rally.guard(2)
    assert 1 <= clock[0] - begin < 1.4, clock[0] - begin
    begin, slow[0] = 1e12, 0.5   # từ đây không còn loa
    looks.clear()
    for _ in range(30):
        w.rally.guard(2)
    assert len(looks) < 5, len(looks)


class Ngay(May):
    """Một ngày của game giả: người trong liên minh mở trận lúc nào thì loa kêu lúc đó, trận nào được duyệt thì đánh xong có bảng kết quả chờ ở bản đồ.
    Giữa chừng có lúc game tự tắt, giả lập đứng hình mấy tiếng, bảng tin hiện đè lên, nút bấm không ăn."""
    def __init__(self, anh, clock, seed, card):
        super().__init__(anh, "nha", {})
        self.clock, self.rng, self.card, self.begin = clock, random.Random(seed), card, clock[0]
        self.opened, t = [], clock[0] + 60   # [lúc mở, lúc đánh, lúc xin]
        while t < self.begin + 86400:
            self.opened.append([t, t + 300, None])
            t += self.rng.choice((25, 90, 400, 1500, 4000))
        self.later, self.live = [*self.opened], []   # các trận chưa mở; các trận đang chờ đánh hay đang đánh
        self.boards, self.shown = [], 0   # bảng kết quả đang chờ; đã cho xem mấy bảng
        self.fell = [(self.begin + a, self.begin + b) for a, b in ((9000, 9040), (20000, 31000), (60000, 60300))]   # giả lập đứng hình từ lúc nào tới lúc nào
        self.crash = [self.begin + s for s in (4000, 40000, 70000)]
        self.news = [self.begin + s for s in range(2500, 86400, 7000)]   # bảng tin
        self.ready, self.gap, self.running = 0, 0, True   # lúc nào chuyển cảnh xong; đóng một bảng kết quả rồi thì tới lúc này mới hiện bảng nữa

    def new(self):
        """Các trận còn xin được."""
        while self.later and self.later[0][0] <= self.clock[0]:
            self.live.append(self.later.pop(0))
        return [r for r in self.live if self.clock[0] < r[1] and not r[2]]

    def screenshot(self):
        now = self.clock[0]
        if any(a < now < b for a, b in self.fell):
            self.clock[0] += 5
            raise DeviceError("Giả lập không phản hồi.")
        if self.crash and now > self.crash[0]:
            self.crash.pop(0)
            self.running, self.at = False, "tắt"
        if self.at == "nạp" and now > self.ready:
            self.at = "nha"
        if self.at == "nha" and self.news and now > self.news[0]:
            self.news.pop(0)
            self.at = "tin-ngay"
        for r in [r for r in self.live if now > r[1] + 120]:   # đánh xong: ba phần tư số trận đã xin là được duyệt
            self.live.remove(r)
            self.boards += [r] * (r[2] is not None and self.rng.random() < 0.75)
        if now < self.ready or self.at in ("tắt", "nạp"):
            return self.anh["trống" if self.at in ("tắt", "nạp") else "bản đồ đang tải"]
        if self.at == "nha":
            return self.anh["loa" if self.new() else "nha"]
        if self.at == "bản đồ":
            return self.anh["tổng xong" if self.boards and now > self.gap else "thẻ" if self.new() else "ban-do-vang"]
        return self.anh[self.at]

    def front(self):
        if any(a < self.clock[0] < b for a, b in self.fell):
            raise DeviceError("Giả lập không phản hồi.")
        return climb.GAME if self.running else "launcher"

    def open(self, package):
        self.running, self.at, self.ready = True, "nạp", self.clock[0] + 40

    def close(self, package):
        self.running, self.at = False, "tắt"

    def cards(self, *seen):
        return [(*self.card, int(r[1] - self.clock[0])) for r in self.new()] if self.at == "bản đồ" and not (self.boards and self.clock[0] > self.gap) else []

    def tap(self, x, y):
        self.clock[0] += 0.03
        near = lambda at: abs(x - at[0]) < 40 and abs(y - at[1]) < 60
        if self.clock[0] < self.ready or self.rng.random() < 0.1:   # đang chuyển cảnh, hay game bỏ sót cú bấm
            return
        def to(at, seconds):
            self.at, self.ready = at, self.clock[0] + seconds
        if self.at == "nha" and near(GOLD):
            to("bản đồ", self.rng.uniform(1, 4))
        elif self.at == "tin-ngay":
            to("nha", 0.3)
        elif self.at == "bản đồ" and self.boards and self.clock[0] > self.gap:
            if near(climb.DONE):
                self.boards.pop(0)
                self.shown, self.gap = self.shown + 1, self.clock[0] + 1.2
                to("bản đồ", 0.3)
        elif self.at == "bản đồ" and self.new() and near(self.card):
            self.one = self.new()[0]
            to("bảng", 0.5)
        elif self.at == "bản đồ" and near(climb.CLOSE):
            to("nha", self.rng.uniform(1, 2))
        elif self.at == "bảng" and near(JOIN):
            self.one[2] = self.clock[0]
            to("bảng đã xin", 0.2)
        elif self.at in ("bảng", "bảng đã xin") and near(BACK):
            to("bản đồ", 0.4)


def test_viet_treo_ca_ngay(anh, reader, clock, monkeypatch, tmp_path, seed=1):
    """30/12: "có thể là tôi sẽ treo cả ngày luôn, tôi không muốn có bất kỳ trường hợp bị lỗi nào". Giả lập đứng hình 3 tiếng cũng phải tự chạy lại."""
    (x, y, _), = cards(reader.read(anh["thẻ"]))
    may = Ngay(anh | {"trống": np.full((1600, 900, 3), 60, np.uint8)}, clock, seed, (x, y))
    looks = {id(may.anh["loa"])}
    monkeypatch.setattr(rally, "horn", lambda img: id(img) in looks)
    for name in ("clocks", "cards"):
        monkeypatch.setattr(rally, name, may.cards)
    monkeypatch.setattr(rally, "clouded", lambda img: False)
    monkeypatch.setattr(learn, "BOOK", tmp_path / "so.json"), monkeypatch.setattr(learn, "STUCK", tmp_path / "la.png"), monkeypatch.setattr(learn, "ERRORS", tmp_path / "loi.txt")
    w = Watcher(may, reader, lambda s: said.append((clock[0], s)))
    said = []
    def wait(seconds):
        clock[0] += seconds
        if clock[0] > may.begin + 86400:
            w.stop()
        w.check()
    w.wait = wait
    w.run()
    lines = [s for _, s in said]
    assert lines[-2] == "Đã dừng." and clock[0] > may.begin + 86400, lines[-5:]
    asked = [r for r in may.opened if r[2]]
    blind = lambda r: any(a - 60 < r[0] < b + 60 for a, b in may.fell) or any(may.begin + s - 60 < r[0] < may.begin + s + 400 for s in (4000, 40000, 70000))
    missed = [r for r in may.opened if not r[2] and not blind(r)]
    assert not missed and w.rally.joined == len(asked) > 50, (len(missed), w.rally.joined, len(asked), lines[-30:])
    slow = sorted(r[2] - r[0] for r in asked if not blind(r))
    assert slow[len(slow) // 2] < 6 and slow[-1] < 40, slow   # loa vừa kêu là vài giây sau đã xin xong
    assert w.rally.fought == may.shown and w.rally.medals == 63 * may.shown > 63 * 30 and len(may.boards) <= 2, (w.rally.fought, may.shown, len(may.boards))
    assert f"được vào đánh và nhận thưởng {may.shown} trận, tổng cộng {63 * may.shown} huy hiệu" in lines[-1]


# ---- bản Trung ----
CODE = r'''
import os, sys, time
os.environ["COC_BAN"] = "trung"
import cv2
from coc import climb, rally
from coc.climb import Climber
from coc.rally import Rally, Watcher, cards, covered, horn
sys.path.append("tests")
from doc_nho import quick_reader

anh = {n: cv2.imread(f"tests/anh-that/trung-{n}.png") for n in ("nha-loa", "nha-thua", "nha-danh", "tran-auto", "xep-auto-tat",
       "xep-auto-bat", "tong-moi", "tong-da-xin", "tong-dang-danh", "tong-bi-che", "tong-bang", "tong-bang-da-xin", "tong-xong", "nha-trum", "nha-loa-to", "xep-trum", "chinh", "thua", "ban-do")}
anh |= {n: cv2.imread(f"tests/anh-that/trung-{n}.jpg") for n in ("tong-mep", "tong-che-1", "tong-che-2", "tong-may", "chat")}   # chụp 30/12/2026
reader = quick_reader()

class May:
    """Game giả: mỗi màn là một ảnh thật, bấm đúng nút thì sang màn khác."""
    def __init__(self, at, moves): self.at, self.moves, self.taps, self.clouds = at, moves, [], 6
    def screenshot(self):
        if self.at == "tong-may":   # mây che bản đồ một lúc rồi mới tan
            self.clouds -= 1
            self.at = self.at if self.clouds else "tong-moi"
        return anh[self.at]
    def front(self): return climb.GAME
    def hit(self, x, y): self.tap(x, y)
    def tap(self, x, y):
        self.taps.append((x, y))
        for (a, tx, ty), to in self.moves.items():
            if a == self.at and abs(tx - x) < 40 and abs(ty - y) < 40:
                self.at = to
                return

def tool(at="nha-loa", moves=None):
    c = Climber(May(at, moves or {}), reader, said.append)
    c.wait = lambda s: c.check()
    c.rally = Rally(c)
    return c
said = []

# nhìn
c = tool()
for n, where in {"nha-loa": "nhà", "nha-thua": "nhà", "nha-danh": "nhà", "nha-trum": "nhà", "xep-trum": "xếp", "tran-auto": "đánh", "xep-auto-tat": "xếp", "chinh": "màn chính",
                 "tong-moi": "bản đồ vàng", "tong-bang": None, "tong-xong": "tổng xong"}.items():
    assert c.where(anh[n]) == where, (n, c.where(anh[n]))
assert [horn(anh[n]) for n in ("nha-loa", "nha-loa-to", "nha-thua", "nha-danh", "nha-trum")] == [True, True, False, False, False]
assert [c.rally.mini(anh[n]) for n in ("nha-loa", "nha-thua", "nha-danh", "nha-trum")] == ["41-74", "thua", "41-74", "trùm"]
assert not climb.auto_on(anh["xep-auto-tat"]) and climb.auto_on(anh["xep-auto-bat"])
moi, = cards(reader.read(anh["tong-moi"]))
assert not covered(*moi[:2]) and 200 < moi[2] < 300, moi
assert not cards(reader.read(anh["tong-da-xin"])) and not cards(reader.read(anh["tong-dang-danh"]))
che, = cards(reader.read(anh["tong-bi-che"]))
assert covered(*che[:2])
assert "参与" in c.rally.button(anh["tong-bang"]) and "申请中" in c.rally.button(anh["tong-bang-da-xin"])
assert c.rally.button(anh["tong-moi"]) is None and c.rally.button(anh["tran-auto"]) is None
assert [climb.passed("41-74", s) for s in ("41-75", "41-76", "42-1", "41-7", "41-74", "41-73")] == [1, 2, 1, 0, 0, 0]

# có loa: vào, bấm thẻ, xin vào, quay ra
x, y, _ = moi
duong = {("nha-loa", 450, 1510): "tong-xong", ("tong-xong", 450, 1332): "tong-moi", ("tong-moi", x, y): "tong-bang", ("tong-bang", 515, 1505): "tong-bang-da-xin",
         ("tong-bang-da-xin", 70, 1505): "tong-da-xin", ("tong-da-xin", 450, 1542): "nha-danh"}
c = tool(moves=dict(duong))
assert c.rally.turn(c.device.screenshot())
assert c.device.at == "nha-danh" and c.rally.joined == 1 and c.rally.failed == 0, (c.device.at, said)
assert c.device.taps.count((515, 1505)) == 1
c.rally.next = 0
assert not c.rally.turn(anh["nha-danh"])             # không có loa: đứng yên, không vào bản đồ
c.device.at = "nha-loa"
c.device.moves[("nha-loa", 450, 1510)] = "tong-da-xin"
assert c.rally.turn(c.device.screenshot())           # thẻ đã xin thì không bấm nữa
assert not c.rally.turn(anh["nha-loa"])              # vừa vào xong mà loa còn thì chờ một lúc
assert c.device.at == "nha-danh" and c.rally.joined == 1 and c.device.taps.count((515, 1505)) == 1
assert rally.CHAT not in c.device.taps                # chat bản Trung không có kênh liên minh, vào đó chỉ mất giờ

# 30/12: thẻ bị mép màn hình cắt mất, thẻ bị thẻ khác đè mất một bên ô giờ, mây che, khung chat có viền tối
assert sorted(rally.clocks(anh["tong-mep"], reader)) == [(700, 946, 254), (859, 1014, 225)]
assert rally.halves(anh["tong-che-1"], reader) == [(446, 742, "phút", 3)] and rally.halves(anh["tong-che-2"], reader) == [(565, 742, "giây", 37)]
assert not any(rally.halves(anh[n], reader) for n in ("tong-mep", "tong-moi", "tong-da-xin", "tong-dang-danh", "tong-bi-che"))
assert [n for n in anh if n.startswith("tong") and rally.clouded(anh[n])] == ["tong-may"]
assert [n for n in anh if rally.chatting(anh[n])] == ["chat"]

# mây còn che thì chờ tan rồi mới nhìn, và bấm vào ô giờ trước: ảnh đại diện có khi bị thẻ khác đè
c = tool(moves=duong | {("nha-loa", 450, 1510): "tong-may", ("tong-moi", x, y + 48): "tong-bang"})
assert c.rally.turn(c.device.screenshot())
assert c.device.at == "nha-danh" and c.rally.joined == 1 and c.device.taps[:3] == [(450, 1510), (676, 785), (515, 1505)], c.device.taps

# thẻ bị đè một bên: bấm đúng chỗ còn thấy là vào xin được. Bấm không ra bảng thì thôi, quay ra chứ không dò mãi
for che, spot in (("tong-che-1", (446, 742)), ("tong-che-2", (565, 742))):
    for opens in (True, False):
        c = tool(moves=duong | {("nha-loa", 450, 1510): che, (che, *spot): "tong-bang" if opens else che, (che, 450, 1542): "nha-danh"})
        c.rally.known = [time.time() + 255]          # thẻ 04:15 thấy rõ bên cạnh thì đã xin rồi
        until = c.rally.until
        c.rally.until = lambda where, seconds, *spots, sure=None: until(where, min(seconds, 0.2), *spots, sure=sure)   # bảng không mở thì khỏi chờ đủ 5 giây
        assert c.rally.turn(c.device.screenshot())
        assert c.device.at == "nha-danh" and c.rally.joined == opens and c.device.taps.count(spot) == 1, (che, opens, c.device.taps, said[-3:])

# ô đất hết đánh được thì game hiện bảng ngắn hơn, nút nằm cao hơn (30/12: chữ và chỗ nút lấy từ sổ tự học của tool, hình thì vẽ lại)
import numpy as np
from PIL import Image, ImageDraw, ImageFont
def bang(title, button="确定", y=1034):
    nen = anh["tong-xong"].copy()
    nen[60:1400] = (30, 25, 20)
    im = Image.fromarray(cv2.cvtColor(nen, cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(im)
    d.rectangle((60, 520, 840, y + 90), fill=(110, 60, 190)); d.rectangle((268, y - 52, 632, y + 52), fill=(110, 205, 45))   # nút thật cao 104 điểm
    for at, text, size in ((590, title, 64), (760, "目标地块无法攻击", 40), (y, button, 44)):
        d.text((450, at), text, "white", ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", size), anchor="mm")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
c = tool()
for at in (1034, 1150):
    assert c.ended(bang("总攻未完成", y=at))[0] == (450, at) and c.where(bang("总攻未完成", y=at)) == "tổng xong"
assert c.ended(bang("商店")) is None and c.ended(bang("总攻未完成", "购买")) is None   # bảng khác, nút khác thì không đụng
c.step(bang("总攻未完成"))
assert c.device.taps == [(450, 1034)] and "总攻未完成" in said[-1], (c.device.taps, said[-1])

# trận ngầm: sang ải mới là ải trước thắng, vẫn đội đó; thua thì bấm Chiến Đấu để vào xếp đội
c = tool("nha-danh")
c.rally.turn = lambda img: False
c.remember, c.choices, climb.formation.forget = (lambda r: said.append((r, c.stage))), (lambda s: iter(())), (lambda s: None)
doi = ({"name": "đội 1 (link)", "level": 1, "team": []}, {}, [])
c.stage, c.team, c.fight = "41-73", doi, "41-73 trận 1"
said.clear()
c.step(anh["nha-danh"])
assert c.stage == "41-73"                             # mới nhìn một lần thì chưa tin
c.step(anh["nha-danh"])
assert (c.stage, c.done, c.team) == ("41-74", 1, doi) and c.fight and ("thắng", "41-73") in said
c.step(anh["nha-thua"])
assert not c.device.taps
c.step(anh["nha-thua"])
assert c.device.taps == [climb.HOME] and c.fight
c.device.taps.clear()
c.step(anh["nha-trum"]), c.step(anh["nha-trum"])
assert c.device.taps == [climb.HOME]
c.device.taps.clear()
c.glance, c.glimpsed = None, 0                        # ô nhỏ không đọc được đã lâu: vào xem
c.rally.mini = lambda img: None
c.step(anh["nha-danh"])
assert c.device.taps == [climb.HOME]

# trận ngầm thua thì ghi theo máu địch còn lại ở ô nhỏ, không có đồng hồ
assert [round(climb.foe_health(anh[n]) or -1, 2) for n in ("nha-danh", "nha-loa", "nha-thua", "nha-trum")] == [1, 0.29, -1, -1]
c = tool("nha-loa")
c.rally.turn = lambda img: False
c.stage, c.team, c.fight, c.clock = "41-74", doi, "41-74 trận 1", []
c.remember = lambda r: said.append((r, c.short()))
c.step(anh["nha-loa"])
c.step(anh["nha-thua"])                               # ô nhỏ báo thua thì vẫn nhớ lần nhìn cuối
c.lose()
assert said[-2:] == ["41-74 trận 1, thua khi địch còn 29% máu", ("thua", 24)], said[-2:]

# đánh trùm lâu quá chưa nhìn màn Pinball: thua thì đóng ra xem loa, còn mới nhìn thì đánh lại luôn
for ago, taps in ((10, [climb.RETRY, climb.MAP, climb.HOME]), (999, [climb.CLOSE, climb.CLOSE, climb.PINBALL])):
    c = tool("thua")
    c.looked -= ago
    for at in ("thua", "ban-do", "chinh"):
        c.step(anh[at])
    assert c.device.taps == taps, (ago, c.device.taps)

# nút A: canh thì bật, không canh thì tắt
for at, want, canh in (("xep-auto-tat", "xep-auto-bat", True), ("xep-auto-bat", "xep-auto-tat", False)):
    c = tool(at, {(at, 834, 847): want})
    c.rally, c.stage = c.rally if canh else None, "41-74"
    c.set_auto()
    assert c.device.at == want and len(c.device.taps) == 1

# chỉ canh: đang trong trận thì cho chạy ngầm, về nhà rồi mới canh
w = Watcher(May("tran-auto", {("tran-auto", *climb.HIDE): "nha-loa", **duong}), reader, said.append)
w.wait = lambda s: w.check()
for _ in range(2):
    w.step(w.device.screenshot())
assert w.device.at == "nha-danh" and w.summary() == ("Lần này xin vào 1 tổng tiến công, được vào đánh và nhận thưởng 1 trận, tổng cộng 23 huy hiệu, "
                                                     "còn 1 trận chưa tới giờ đánh."), w.summary()
assert any("hạng 9, được thưởng 23 huy hiệu" in str(s) for s in said), said
print("XONG")
'''


def test_doc_duoc_so_ai_ngan():
    """44-1 bản Trung: một cách đọc sót còn 4-1."""
    code = ("import cv2; from coc.vision import Reader; from coc.arrange import Arranger; "
            "a = Arranger(None, Reader(), None); print(a.stage(cv2.imread('tests/anh-that/trung-xep-44-1.png')))")
    assert run_trung(code) == "44-1"


def test_man_dang_nhap_thi_cho_khong_tat_game():
    """Tắt game là phải gõ lại mật khẩu: thấy màn đăng nhập thì chỉ nhắc một lần rồi chờ."""
    code = ("import cv2, time; from coc.vision import Reader; from coc import climb; lines = []; "
            "c = climb.Climber(type('D', (), {'front': lambda s: climb.GAME})(), Reader(), lines.append); c.wait = lambda s: None; "
            "img = cv2.imread('tests/anh-that/trung-dang-nhap.png'); c.seen = time.time() - 999; c.unknown(img); c.unknown(img); "
            "print(len(lines), time.time() - c.seen < 5)")
    assert run_trung(code) == "1 True"


def test_bang_quang_cao_thi_bam_dung_nut_x():
    """Bảng bán gói quà hiện lên lúc mới vào game: chỉ bấm nút X ở góc, không đụng nút mua."""
    code = ("import cv2, glob, time; from coc.vision import Reader; from coc import climb; taps = []; "
            "D = type('D', (), {'front': lambda s: climb.GAME, 'tap': lambda s, *at: taps.append(at)}); "
            "c = climb.Climber(D(), Reader(), print); c.wait = lambda s: None; c.seen = time.time() - 9; "
            "c.unknown(cv2.imread('tests/anh-that/trung-goi-qua.png')); "
            "others = [f for f in glob.glob('tests/anh-that/*.png') if 'goi-qua' not in f]; "
            "imgs = [i for i in map(cv2.imread, others) if i.shape == (1600, 900, 3)]; "
            "print(taps, len(imgs) > 20, sum(climb.corner(i) is not None for i in imgs))")
    assert run_trung(code) == "[(848, 193)] True 0"


def run_trung(code):
    import os, subprocess, sys
    env = os.environ | {"COC_BAN": "trung"}
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True).stdout.strip()


def test_tong_tien_cong():
    env = os.environ | {"PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-c", CODE], cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0 and "XONG" in r.stdout, r.stderr[-3000:]
