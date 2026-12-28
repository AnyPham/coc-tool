"""Phần đọc nhanh phải cho cùng kết quả với đọc cả màn hình, và không nhầm khi màn hình đang chuyển."""
from pathlib import Path

import cv2
import pytest

from coc import codex
from coc.engine import Runner, load, match
from coc.fast import GO, FastReader
from coc.vision import Reader, find, number_under

HERE = Path(__file__).parent
RULES = load(HERE.parent / "kich-ban" / "co-vat.json")


def real(v):
    return cv2.imread(str(HERE / "anh-that" / f"{v}.png"))


def phone(name):
    return cv2.resize(cv2.imread(str(HERE / "anh-mau" / f"vi-{name}.png")), (900, 2000))


@pytest.fixture(scope="module")
def full():
    return Reader()


@pytest.fixture(scope="module")
def fast(full):
    r = FastReader(full)
    r.read(phone("advance")), r.read(phone("artifact"))
    return r


def test_tien_len_doc_nhanh_ra_dung(fast):
    img = phone("advance")
    words = fast.read(img)
    assert fast.was_fast and match(RULES["rules"], words)["name"] == "Đi tiếp"
    assert number_under(words, find(words, GO)) == 681


def test_mon_thuong_doc_nhanh_ra_dung(fast):
    img = phone("artifact")
    words = fast.read(img)
    assert fast.was_fast and codex.loot(words, img.shape) == ("Thảo Dược Huyền Bí", 380)


@pytest.mark.parametrize("name", ["zobo", "lost"])
def test_man_khac_van_doc_ca_man_hinh(name, fast):
    rule = match(RULES["rules"], fast.read(phone(name)))
    assert not fast.was_fast and rule["name"] in ("Gặp Zobo", "Thua Zobo")


def test_nut_mo_di_khi_bang_dang_hien_thi_khong_bam(fast):
    img = phone("advance")
    assert fast.read_go(cv2.convertScaleAbs(img, alpha=0.6)) is None
    assert fast.read_go(cv2.GaussianBlur(img, (0, 0), 6)) is None


def test_ky_luc_phai_doc_lai_ca_man_hinh(full, tmp_path):
    fast = FastReader(full)
    fast.read(real(3819))
    logs = []
    r = Runner(None, fast, RULES, log=logs.append, live=False, protect=True, shots=tmp_path)
    r.img, r.guard, r.records = real(3894), None, {"Tượng Mèo Hắc Diện Thạch": 3673}
    kinds = []
    for _ in range(3):
        r.step(fast.read(r.img))
        kinds.append(fast.was_fast)
    assert kinds == [True, True, False] and "Kỷ lục mới" in logs[0]
