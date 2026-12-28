"""Các lỗi gặp ở lượt chạy thật 23/12: món hiếm, cú bấm trễ, không nhận ra Zobo."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from coc import codex
from coc.engine import Runner, load, match
from coc.vision import Reader, Word

HERE = Path(__file__).parent
SCENARIO = load(HERE.parent / "kich-ban" / "co-vat.json")
REAL = {3819: "Vòng Tay Mãng Xà", 2565: "Vòng Tay Mãng Xà", 7232: "Quyền Trượng Linh Thiêng",
        3894: "Tượng Mèo Hắc Diện Thạch", 3190: "Mắt Thần Horus", 6531: "Quyền Trượng Linh Thiêng"}


@pytest.fixture(scope="module")
def reader():
    return Reader()


class Device:
    def __init__(self, *frames):
        self.frames, self.taps = list(frames), []

    def screenshot(self):
        return self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]

    def tap(self, x, y):
        self.taps.append((x, y))


def runner(device, reader, tmp_path):
    logs = []
    r = Runner(device, reader, SCENARIO, log=logs.append, live=True, protect=True, shots=tmp_path)
    r.img, r.guard = device.frames[0], None
    r.records = {"Vòng Tay Mãng Xà": 3993, "Quyền Trượng Linh Thiêng": 8611, "Tượng Mèo Hắc Diện Thạch": 3673,
                 "Mắt Thần Horus": 3828}
    return r, logs


def test_doc_mon_hiem_trong_anh_that(reader, tmp_path):
    for value, name in REAL.items():
        img = cv2.imread(str(HERE / "anh-that" / f"{value}.png"))
        words = reader.read(img)
        assert codex.loot(words, img.shape) == (name, value)
        r, logs = runner(Device(img), reader, tmp_path)
        r.step(words), r.step(words)
        assert bool(r.guard) == (value == 3894), logs  # chỉ Tượng Mèo 3894 hơn 3673


def test_ky_luc_xong_gap_zobo_thi_rut_lui(reader, tmp_path):
    cat = cv2.imread(str(HERE / "anh-that" / "3894.png"))
    zobo = cv2.resize(cv2.imread(str(HERE / "anh-mau" / "vi-zobo.png")), (900, 2000))
    d = Device(cat)
    r, logs = runner(d, reader, tmp_path)
    words = reader.read(cat)
    r.step(words), r.step(words)
    d.frames, r.img = [zobo], zobo
    r.step(reader.read(zobo))
    assert abs(d.taps[-1][0] - 234) < 40 and abs(d.taps[-1][1] - 1641) < 40 and "3894 (cũ 3673)" in logs[-1]


def test_man_hinh_doi_giua_chung_thi_khong_bam(reader, tmp_path):
    go = cv2.resize(cv2.imread(str(HERE / "anh-mau" / "vi-advance.png")), (900, 1600))
    popup = cv2.imread(str(HERE / "anh-that" / "3894.png"))
    words = reader.read(go)
    late = Device(popup)
    r, _ = runner(late, reader, tmp_path)
    r.img = go
    r.step(words)
    assert late.taps == []
    still = Device(go)
    r, _ = runner(still, reader, tmp_path)
    r.step(words), r.step(words)
    assert len(still.taps) == 1  # không bấm hai lần liền


@pytest.mark.parametrize("texts", [["Rút Lui", "Chiến Đấu"], ["Giữ lại toàn bộ cổ", "Chiến Đấu"], ["Rút Lui", "Nếu thua sẽ mất"]])
def test_zobo_doc_thieu_chu_van_rut_lui(texts, tmp_path):
    img = np.zeros((1600, 900, 3), "uint8")
    d = Device(img)
    r, _ = runner(d, None, tmp_path)
    r.guard = "Tượng Mèo 3894"
    r.step([Word(t, x, 1300) for t, x in zip(texts, (234, 656))])
    assert d.taps == [(234, 1300)]


def test_cac_man_khac_khong_bi_nham_la_zobo(reader):
    for f in ["nha", "start", "codex", "advance", "artifact", "lost", "ended"]:
        rule = match(SCENARIO["rules"], reader.read(cv2.imread(str(HERE / "anh-mau" / f"vi-{f}.png"))))
        assert rule is None or rule["name"] != "Gặp Zobo", f


def test_bam_tien_len_tre_thi_roi_vao_rut_lui(reader, tmp_path):
    """Điểm bấm Tiến Lên phải nằm trong nút Tiến Lên, và nằm gọn trong thẻ Rút Lui của màn Zobo."""
    go = cv2.resize(cv2.imread(str(HERE / "anh-mau" / "vi-advance.png")), (900, 2000))
    d = Device(go)
    r, _ = runner(d, reader, tmp_path)
    r.step(reader.read(go))
    (x, y), = d.taps
    assert np.hypot(x - 450, y - 1705) < 130  # nút tròn Tiến Lên
    assert 60 < x < 400 and 1450 < y < 1830   # thẻ Rút Lui


def test_gap_bua_thi_bam_nhan_ngay_va_van_giu_ky_luc(reader, tmp_path):
    img = cv2.imread(str(HERE / "anh-that" / "bua.png"))
    d = Device(img)
    r, logs = runner(d, reader, tmp_path)
    r.guard = "Tượng Mèo 3894"
    r.step(reader.read(img))
    (x, y), = d.taps
    assert abs(x - 450) < 60 and 1400 < y < 1550 and "Nhận bùa" in logs[-1] and r.guard


def test_man_mo_trung_thi_bam_mo_them_nhom(reader, tmp_path):
    img = cv2.imread(str(HERE / "anh-that" / "mo-trung.png"))
    d = Device(img)
    r, logs = runner(d, reader, tmp_path)
    r.step(reader.read(img))
    (x, y), = d.taps
    assert abs(x - 450) < 60 and abs(y - 1426) < 40 and "Mở trứng thưởng" in logs[-1]


def test_nut_nhan_khong_nham_voi_chu_khac():
    def name(*texts):
        rule = match(SCENARIO["rules"], [Word(t, 450, 100 * i) for i, t in enumerate(texts)])
        return rule and rule["name"]
    assert name("Nhận") == name("Nhan Ngay") == "Nhận bùa"
    assert name("Tổng thu:", "Chấp Nhận") == "Kết thúc lượt"
    assert name("Chấp Nhận") is None and name("Phần Thưởng") is None and name("Mua Ngay") is None
