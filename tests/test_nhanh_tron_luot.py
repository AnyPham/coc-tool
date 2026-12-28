"""Chơi trọn lượt trên game giả bằng phần đọc nhanh."""
from coc.fast import FastReader
from coc.vision import Reader
from test_co_vat import CodexGame, play


def test_co_ky_luc_thi_rut_lui(tmp_path):
    g = CodexGame(value=913)
    logs = play(FastReader(Reader()), tmp_path, g, protect=True, rounds=1, min_win=50)
    assert g.path[-4:] == ["backpack", "zobo", "ended", "start"] and g.missed == 0
    assert "Kỷ lục mới: Bát Đất Nung 913, cũ 465" in logs and "rút lui ngay để giữ đồ" in logs
