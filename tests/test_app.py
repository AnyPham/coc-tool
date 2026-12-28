"""Cửa sổ chung: chọn từng tool, đọc ô cài đặt, chạy và dừng."""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import app
from coc.tools import TOOLS, Tool


@pytest.fixture(scope="module")
def window():
    app.Device.list = staticmethod(lambda adb=None: ["emulator-5554"])
    w = app.App()
    w.withdraw()
    yield w
    w.destroy()


@pytest.fixture(autouse=True)
def locks(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "LOCKS", tmp_path)
    monkeypatch.setattr(app, "LOG", tmp_path / "nhat-ky.txt")


def wait(window, done, seconds=5):
    end = time.time() + seconds
    while not done() and time.time() < end:
        window.update()
        time.sleep(0.02)
    assert done()


def test_moi_tool_mot_muc_va_cai_dat_rieng(window):
    assert list(window.buttons) == ["Tìm cổ vật", "Chạy ải", "Câu cá", "Tổng tiến công"]
    for tool in TOOLS:
        window.choose(tool)
        window.update()
        assert [n for n, p in window.panels.items() if p.winfo_manager()] == [tool.name]
        assert window.values() == {k: v for k, _, v, *_ in tool.numbers} | {k: on for k, _, on in tool.switches}


def test_tool_nao_cung_tao_ra_duoc(window):
    for tool in TOOLS:
        window.choose(tool)
        made = tool.make(None, None, print, window.values())
        assert callable(made.run) and callable(made.stop)


def test_nhap_sai_thi_bao_chu_khong_chay(window):
    window.choose(TOOLS[1])
    box = window.panels["Chạy ải"].numbers["tries"]
    box.delete(0, "end"), box.insert(0, "abc")
    window.start()
    assert window.thread is None and "nhập số từ 1 đến 999" in window.out.get("1.0", "end")
    box.delete(0, "end"), box.insert(0, "4")


def test_bat_dau_va_dung(window, monkeypatch):
    class Fake:
        def __init__(self, log):
            self.log, self.off = log, threading.Event()

        def run(self):
            self.log("đang chạy")
            self.off.wait(5)
            self.log("đã dừng")

        def stop(self):
            self.off.set()

    monkeypatch.setattr(app, "Reader", lambda: None)
    monkeypatch.setattr(app, "Device", lambda serial: None)
    window.tool = Tool("Chạy ải", "", lambda device, reader, log, v: Fake(log))
    window.start()
    wait(window, lambda: "đang chạy" in window.out.get("1.0", "end"))
    assert window.start_btn.cget("state") == "disabled"
    window.stop()
    wait(window, lambda: window.start_btn.cget("state") == "normal")
    assert "đã dừng" in window.out.get("1.0", "end")
    lines = app.LOG.read_text("utf-8").splitlines()   # nhật ký chép ra tệp, chỉ có lần chạy này
    assert [line[6:] for line in lines] == ["--- Chạy ải ---", "đang chạy", "đã dừng"]


def test_hai_cua_so_khong_cung_chay_mot_gia_lap(window, monkeypatch):
    monkeypatch.setattr(window, "reader", object())
    with app.only_one("emulator-5554"):
        window.start()
        wait(window, lambda: window.thread is None)
    assert "đang có cửa sổ COC Tool khác chạy" in window.out.get("1.0", "end")
    with app.only_one("emulator-5554"), app.only_one("emulator-5556"):
        pass   # nhả ra rồi thì chạy lại được, máy khác không bị chặn


def test_khong_giu_thua_bo_nho():
    """numpy nạp trước khi coc đặt số luồng thì app ăn thêm hơn 350 MB RAM."""
    code = "import sys, customtkinter; early = 'numpy' in sys.modules; import app, os; print(early, os.environ['OPENBLAS_NUM_THREADS'])"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(app.__file__).parent, capture_output=True, text=True)
    assert out.stdout.split() == ["False", "1"]
