import json

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from coc.engine import Runner, load
from coc.vision import Reader, Word, find, win_rate

RULES = {"ready": True, "rules": [
    {"name": "Hết đuốc", "see": ["Không đủ đuốc"], "do": "stop", "reason": "hết đuốc"},
    {"name": "Gặp Zobo", "see": ["Tỷ lệ thắng"], "do": "battle", "rate": "Tỷ lệ thắng",
     "fight": "Chiến đấu", "retreat": "Rút lui"},
    {"name": "Nhận thưởng", "see": ["Nhận thưởng"], "do": "tap", "target": "Nhận thưởng", "count": True},
    {"name": "Bắt đầu", "see": ["Bắt đầu"], "do": "tap", "target": "Bắt đầu"},
]}


class FakeDevice:
    def __init__(self):
        self.taps = []

    def screenshot(self):
        return np.zeros((800, 600, 3), np.uint8)

    def tap(self, x, y):
        self.taps.append((x, y))


class FakeReader:
    def __init__(self, screens):
        self.screens = list(screens)

    def read(self, _):
        return self.screens.pop(0) if len(self.screens) > 1 else self.screens[0]


def zobo(rate):
    return [Word(f"Tỷ lệ thắng: {rate}", 300, 300), Word("Chiến đấu", 400, 700), Word("Rút lui", 200, 700)]


def play(screens, tmp_path, **kw):
    dev, logs = FakeDevice(), []
    kw.setdefault("live", True)
    r = Runner(dev, FakeReader(screens), kw.pop("scenario", RULES), log=logs.append,
               shots=tmp_path, sleep=lambda _: None, **kw)
    r.run()
    return dev.taps, logs


END = [Word("Không đủ đuốc", 1, 1)]


@pytest.mark.parametrize("rate,x", [("95%", 400), ("90%", 400), ("85%", 200), ("??", 200)])
def test_danh_hay_rut(rate, x, tmp_path):
    taps, _ = play([zobo(rate), END], tmp_path, min_win=90)
    assert taps == [(x, 700)]


def test_het_duoc_thi_dung_va_luu_anh(tmp_path):
    taps, logs = play([END], tmp_path)
    assert taps == [] and "hết đuốc" in logs[0]
    assert len(list(tmp_path.glob("*.png"))) == 1


def test_chi_xem_khong_bam(tmp_path):
    taps, logs = play([zobo("99%"), END], tmp_path, live=False)
    assert taps == [] and "Chỉ xem" in logs[0]


def test_du_so_luot(tmp_path):
    a, b = [Word("Nhận thưởng", 5, 5)], [Word("Bắt đầu", 9, 9)]
    taps, logs = play([a, b, a, b, a], tmp_path, rounds=2)
    assert taps == [(5, 5), (9, 9), (5, 5)] and "đủ số lượt" in logs[-3]


def test_man_hinh_la_thi_dung(tmp_path):
    taps, logs = play([[Word("Sự kiện mới", 1, 1)]], tmp_path)
    assert taps == [] and "màn hình lạ, chưa biết" in logs[-3]


def test_bam_mai_khong_doi_thi_dung(tmp_path):
    taps, logs = play([[Word("Bắt đầu", 9, 9)]], tmp_path)
    assert len(taps) == 8 and "không đổi" in logs[-3]


def test_khong_bam_nut_ton_tien(tmp_path):
    taps, logs = play([[Word("Bắt đầu - Mua 50 kim cương", 9, 9)]], tmp_path)
    assert taps == [] and "tốn tiền" in logs[0]


def test_kich_ban_chua_kiem_thu_khong_chay_that(tmp_path):
    with pytest.raises(ValueError):
        play([END], tmp_path, scenario={"rules": RULES["rules"]})


def test_ty_le_mo_ho_thi_khong_doan():
    assert win_rate([Word("Tỷ lệ thắng", 300, 300), Word("80%", 350, 330), Word("95%", 350, 340)], "Tỷ lệ thắng") is None
    assert win_rate([Word("Tỷ lệ thắng", 300, 300), Word("85.5%", 350, 330)], "Tỷ lệ thắng") == 85


def test_kich_ban_sai_bi_tu_choi(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"rules": [{"name": "x", "see": ["a"], "do": "nhay"}]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load(p)


def test_ocr_doc_chu_viet_that():
    img = Image.new("RGB", (600, 920), (30, 60, 50))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype("arialbd.ttf", 30)
    d.text((150, 300), "Tỷ lệ thắng: 85%", font=f, fill="white")
    d.text((80, 700), "Rút lui", font=f, fill="white")
    d.text((380, 700), "Chiến đấu", font=f, fill="white")
    words = Reader().read(np.array(img)[:, :, ::-1].copy())
    assert win_rate(words, "Tỷ lệ thắng") == 85
    assert find(words, "Rút lui").x < 200 < find(words, "Chiến đấu").x


def test_xong_luot_xoa_anh_cu_khong_dung_tep_khac(tmp_path):
    for name in ("20261223-014051-441693-bo-suu-tap.png", "20261223-014051-441693-bo-suu-tap.json",
                 "20261223-014252-397430-khong-doc-duoc.png", "anh-cua-toi.png", "ghi-chu.txt"):
        (tmp_path / name).write_text("x")
    Runner(None, None, RULES, shots=tmp_path).clear_shots()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["anh-cua-toi.png", "ghi-chu.txt"]


def test_chi_giu_anh_moi_nhat(tmp_path):
    r = Runner(None, None, RULES, shots=tmp_path)
    r.img = np.zeros((20, 20, 3), np.uint8)
    paths = [r.save_shot(name) for name in ("bo-suu-tap", "man-la", "dung")]
    assert list(tmp_path.iterdir()) == paths[-1:]
