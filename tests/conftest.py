"""Bài thử không được ghi vào sổ kinh nghiệm và ảnh kẹt thật của người dùng."""
import pytest

from coc import learn


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    for name, file in (("BOOK", "kinh-nghiem.json"), ("STUCK", "man-la.png"), ("ERRORS", "loi.txt")):
        monkeypatch.setattr(learn, name, tmp_path / file)
    return tmp_path / "kinh-nghiem.json"
