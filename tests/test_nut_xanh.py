"""Nút xanh lá ngoài kịch bản: bấm để đi tiếp, nhưng không bấm nút tốn tiền."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from coc.engine import Runner, green_button
from coc.vision import Reader, Word

REAL = Path(__file__).parent / "anh-that"
GREEN, GREY, BLUE, YELLOW = (45, 210, 120), (120, 120, 120), (220, 120, 40), (30, 190, 250)


def button(text, color=GREEN, *extra):
    img = np.zeros((1600, 900, 3), np.uint8)
    cv2.rectangle(img, (250, 1360), (650, 1480), color, -1)
    return img, [Word(text, 450, 1420), *extra]


@pytest.mark.parametrize("text", ["Nhận Ngay", "Nhận Quà", "Nhận", "Nhận Thưởng", "Mở Thêm Nhóm", "Tiếp Tục", "Xác Nhận", "Đồng Ý"])
def test_nut_xanh_thi_bam(text):
    assert green_button(*button(text))


@pytest.mark.parametrize("text", ["Mua Ngay", "Nạp Ngay", "Nhận 99.000₫", "Nhận bằng Kim Cương", "Nâng Cấp", "Mở Khóa", "Thách Đấu"])
def test_nut_tien_hay_chu_la_thi_khong(text):
    assert green_button(*button(text)) is None


def test_mau_khac_hoac_co_gia_ben_canh_thi_khong():
    for color in (GREY, BLUE, YELLOW):
        assert green_button(*button("Nhận Ngay", color)) is None
    assert green_button(*button("Mở Thêm Nhóm", GREEN, Word("300", 560, 1440))) is None


def test_anh_that_va_tu_choi_luat_rieng(tmp_path):
    reader = Reader()
    for name, y in (("bua", 1480), ("mo-trung", 1426)):
        img = cv2.imread(str(REAL / f"{name}.png"))
        word = green_button(img, reader.read(img))
        assert word and abs(word.x - 450) < 60 and abs(word.y - y) < 40
    img = cv2.imread(str(REAL / "3819.png"))
    assert green_button(img, reader.read(img)) is None


def test_chay_that_bam_nut_xanh(tmp_path):
    img, words = button("Nhận Quà")

    class Device:
        taps = []

        def screenshot(self):
            return img

        def tap(self, x, y):
            self.taps.append((x, y))
    d, logs = Device(), []
    r = Runner(d, None, {"ready": True, "rules": []}, log=logs.append, live=True, shots=tmp_path)
    r.img = img
    r.step(words)
    assert d.taps == [(450, 1420)] and "Nút xanh 'Nhận Quà'" in logs[0] and r.unknown == 0
