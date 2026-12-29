"""Cửa sổ chung: chọn từng tool, đọc ô cài đặt, chạy và dừng."""
import ctypes
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from tkinter import TclError

import pytest

import app
from coc.tools import TOOLS, Tool


@pytest.fixture(scope="module")
def window():
    with pytest.MonkeyPatch.context() as m:
        m.setattr(app.Device, "list", staticmethod(lambda adb=None: ["emulator-5554"]))
        m.setattr(app.Device, "fit", lambda self: 1)
        m.setattr(app, "set_up_ld", lambda serial, say, halted: serial)
        for _ in range(3):   # Tk trên Windows thỉnh thoảng đọc hụt tệp của nó, app.main cũng mở lại như vậy
            with suppress(TclError):
                w = app.App()
                break
        w.withdraw()
        w.look()   # chọn sẵn giả lập, để bài nào chạy trước cũng được
        yield w
        w.destroy()


@pytest.fixture(autouse=True)
def locks(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "LOCKS", tmp_path)
    monkeypatch.setattr(app, "LOG", tmp_path / "nhat-ky.txt")
    monkeypatch.setattr(app, "PAST", tmp_path / "lich-su")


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
    old = box.get()
    box.delete(0, "end"), box.insert(0, "abc")
    window.start()
    assert window.thread is None and "nhập số từ 1 đến 999" in window.out.get("1.0", "end")
    box.delete(0, "end"), box.insert(0, old)


def test_bat_dau_va_dung(window, monkeypatch):
    class Fake:
        def __init__(self, log):
            self.log, self.off = log, threading.Event()

        def run(self):
            self.log("đang chạy bài này")
            self.off.wait(5)
            self.log("đã dừng")

        def stop(self):
            self.off.set()

    window.look()   # bài chạy trước có khi để ô chọn trống
    monkeypatch.setattr(app, "Reader", lambda: None)
    monkeypatch.setattr(app, "Device", lambda serial: type("", (), {"fit": lambda self: 1})())
    window.tool = Tool("Chạy ải", "", lambda device, reader, log, v: Fake(log))
    window.start()
    wait(window, lambda: "đang chạy bài này" in window.out.get("1.0", "end"))
    assert window.start_btn.cget("state") == "disabled"
    window.stop()
    wait(window, lambda: window.start_btn.cget("state") == "normal")
    assert "đã dừng" in window.out.get("1.0", "end")
    lines = app.LOG.read_text("utf-8").splitlines()   # nhật ký chép ra tệp, chỉ có lần chạy này
    assert [line[6:] for line in lines] == ["--- Chạy ải ---", "đang chạy bài này", "đã dừng"]


def test_xem_lai_nhat_ky_cac_lan_truoc(window, monkeypatch):
    """29/12: muốn mỗi lần chạy đều được lưu lại để biết lỗi xảy ra lúc nào."""
    app.PAST.mkdir()
    for i in range(app.KEEP + 3):
        (app.PAST / f"20261228-1000{i:02d} Câu cá.txt").write_text(f"lần {i}", "utf-8")
    window.look()
    monkeypatch.setattr(window, "reader", object())
    monkeypatch.setattr(app, "Device", lambda serial: type("", (), {"fit": lambda self: 1})())
    window.tool = Tool("Chạy ải", "", lambda device, reader, log, v: type("", (), {"run": lambda self: log("lần này đây"), "stop": lambda self: None})())
    window.start()
    wait(window, lambda: window.thread is None)
    names = window.pick.cget("values")
    assert names[:2] == [app.NOW, f"10:00:{app.KEEP + 2} 28/12  Câu cá"] and len([*app.PAST.iterdir()]) == app.KEEP and "lần này đây" in window.file.read_text("utf-8")
    window.show(names[1])
    assert window.old.winfo_manager() and not window.out.winfo_manager() and window.old.get("1.0", "end").strip() == f"lần {app.KEEP + 2}"
    window.show(app.NOW)
    assert window.out.winfo_manager() and not window.old.winfo_manager() and "lần này đây" in window.out.get("1.0", "end")
    window.show(names[1])
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *_, **__: False)
    window.wipe.invoke()
    assert len([*app.PAST.iterdir()]) == app.KEEP and window.old.winfo_manager()
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *_, **__: True)
    window.wipe.invoke()   # xóa hết thì vẫn chừa lần này
    assert [*app.PAST.iterdir()] == [window.file] and window.pick.cget("values") == [app.NOW] and window.out.winfo_manager()
    assert window.wipe.cget("state") == "disabled"


def test_cua_so_ngu_quen_thi_nhat_ky_van_du_va_danh_thuc_no(window):
    """29/12: cửa sổ đứng 9 phút, tool vẫn chơi mà tệp nhật ký không có dòng nào, lúc cửa sổ tỉnh thì ghi dồn với giờ sai."""
    window.update()
    threading.Timer(0.3, window.note, ["dòng từ tool"]).start()
    posted = 8
    assert ctypes.windll.user32.MsgWaitForMultipleObjectsEx(0, None, 3000, posted, 0) == 0   # hết 3 giây không ai gọi thì trả về 258
    assert "dòng từ tool" in app.LOG.read_text("utf-8") and "dòng từ tool" not in window.out.get("1.0", "end")
    wait(window, lambda: "dòng từ tool" in window.out.get("1.0", "end"))


def test_hai_cua_so_khong_cung_chay_mot_gia_lap(window, monkeypatch):
    monkeypatch.setattr(window, "reader", object())
    with app.only_one("emulator-5554"):
        window.start()
        wait(window, lambda: window.thread is None)
    assert "đang có cửa sổ COC Tool khác chạy" in window.out.get("1.0", "end")
    with app.only_one("emulator-5554"), app.only_one("emulator-5556"), app.only_one("127.0.0.1:16384"):
        with pytest.raises(RuntimeError), app.only_one("127.0.0.2:5555"):   # vẫn là máy emulator-5554, chỉ gọi bằng địa chỉ khác
            pass   # nhả ra rồi thì chạy lại được, máy khác không bị chặn


@pytest.mark.parametrize("fit, chosen", [
    ({"127.0.0.1:16384": 0, "emulator-5554": 1}, "emulator-5554"),    # MuMu đang chơi bản Trung
    ({"emulator-5554": 1, "emulator-5556": 2}, "emulator-5556"),      # máy đang mở game thì lấy trước
    ({"127.0.0.1:16384": 0}, app.NO_DEVICE), ({}, app.NO_DEVICE)])
def test_hai_gia_lap_cung_mo_thi_chon_may_co_game_ban_nay(window, monkeypatch, fit, chosen):
    monkeypatch.setattr(app.Device, "list", staticmethod(lambda adb=None: list(fit)))
    monkeypatch.setattr(app.Device, "fit", lambda self: fit[self.serial])
    monkeypatch.setattr("coc.device.running", lambda *names: [])
    window.refresh()
    assert window.device.get() == chosen and set(window.device.cget("values")) == set(fit)   # máy kia vẫn chọn tay được
    if chosen == app.NO_DEVICE:   # chưa mở giả lập nào thì bấm Bắt đầu chỉ nhắc, mở rồi bấm lại là tự thấy
        window.start()
        assert window.thread is None and ("chưa có game bản Việt" if fit else "Chưa thấy LDPlayer đang mở") in window.out.get("1.0", "end")
        fit["emulator-5554"] = 1
        monkeypatch.setattr(window, "work", lambda *a: None)
        window.start()
        wait(window, lambda: window.thread is None)
        assert window.device.get() == "emulator-5554"


@pytest.mark.parametrize("found, halt, fit, want", [
    ("emulator-5554", False, 2, "đang chạy"), (None, True, 0, "Đã dừng."), (None, False, 0, "Chưa thấy LDPlayer đang mở"), ("emulator-5554", False, 0, "chưa có game bản Việt")])
def test_ldplayer_chua_bat_debug_adb_thi_bam_bat_dau_la_tool_tu_bat(window, monkeypatch, found, halt, fit, want):
    def set_up(serial, say, halted):
        assert serial is None
        say("Tool tự chỉnh")
        window.halt = halt
        monkeypatch.setattr("coc.device.running", lambda *names: [])   # tắt LDPlayer giữa chừng thì cũng không kẹt
        return found
    monkeypatch.setattr(app, "set_up_ld", set_up)
    monkeypatch.setattr(app.Device, "fit", lambda self: fit)
    monkeypatch.setattr(app.Device, "list", staticmethod(lambda adb=None: []))
    monkeypatch.setattr("coc.device.running", lambda *names: ["dnplayer.exe"] * ("dnplayer.exe" in names))
    monkeypatch.setattr(app, "Reader", lambda: None)
    window.look()
    assert "Bấm Bắt đầu là tool tự bật giúp" in window.out.get("1.0", "end") and window.device.get() == app.NO_DEVICE
    window.tool = Tool("Chạy ải", "", lambda device, reader, log, v: type("", (), {"run": lambda self: log("đang chạy"), "stop": lambda self: None})())
    window.start()
    wait(window, lambda: window.thread is None)
    log = window.out.get("1.0", "end").split("Tool tự chỉnh")[-1]   # chỉ xem phần vừa ghi, cửa sổ này nhiều bài thử dùng chung
    assert want in log and "Lỗi" not in log and window.device.get() == (found if fit else app.NO_DEVICE)


@pytest.mark.parametrize("fit, want", [(2, "đang chạy"), (0, "chưa có game bản Việt"), (-1, "đang khởi động")])
def test_android_dang_len_thi_bao_dung_va_bam_bat_dau_la_cho(window, monkeypatch, fit, want):
    """29/12: LDPlayer vừa mở, Android chưa lên hẳn mà tool báo là máy đó chưa có game."""
    now = [-1]
    monkeypatch.setattr(app, "set_up_ld", lambda serial, say, halted: now.__setitem__(0, fit) or "emulator-5554")
    monkeypatch.setattr(app.Device, "fit", lambda self: now[0])
    monkeypatch.setattr(app.Device, "list", staticmethod(lambda adb=None: ["emulator-5554"]))
    monkeypatch.setattr("coc.device.running", lambda *names: [])
    monkeypatch.setattr(app, "Reader", lambda: None)
    window.look()
    said = window.out.get("1.0", "end").splitlines()[-2]
    assert "Giả lập đang khởi động" in said and "chưa có game" not in said and window.device.get() == app.NO_DEVICE
    window.tool = Tool("Chạy ải", "", lambda device, reader, log, v: type("", (), {"run": lambda self: log("đang chạy"), "stop": lambda self: None})())
    window.start()
    wait(window, lambda: window.thread is None)
    assert want in window.out.get("1.0", "end").split("--- Chạy ải ---")[-1]


@pytest.mark.parametrize("bad, opened, told", [(0, 1, 0), (1, 1, 0), (3, 0, 1)])
def test_mo_hut_thi_mo_lai_khong_duoc_thi_bao(monkeypatch, bad, opened, told):
    """29/12: có lúc Tk báo không đọc được một tệp .tcl vẫn nằm đó. Tool mở bằng pythonw nên lỗi này không hiện ra đâu cả."""
    left, seen = [bad], {"mở": 0, "báo": 0}

    class Fake:
        def __init__(self):
            left[0] -= 1
            if left[0] >= 0:
                raise RuntimeError("Can't find a usable tk.tcl")

        def mainloop(self):
            seen["mở"] += 1
    monkeypatch.setattr(app, "App", Fake)
    box = type("", (), {"MessageBoxW": staticmethod(lambda *a: seen.__setitem__("báo", seen["báo"] + 1))})
    monkeypatch.setattr(app, "ctypes", type("", (), {"windll": type("", (), {"user32": box})}))
    app.main()
    assert seen == {"mở": opened, "báo": told}


def test_may_de_giao_dien_sang_van_doc_duoc_chu():
    """28/12: máy khác để Windows giao diện sáng nên chữ thành màu đen, chìm vào nền xanh sẫm."""
    code = "import darkdetect; darkdetect.theme = lambda: 'Light'; import app; print(app.ctk.get_appearance_mode())"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(app.__file__).parent, capture_output=True, text=True)
    assert out.stdout.split() == ["Dark"], out.stderr


def test_khong_giu_thua_bo_nho():
    """numpy nạp trước khi coc đặt số luồng thì app ăn thêm hơn 350 MB RAM."""
    code = "import sys, customtkinter; early = 'numpy' in sys.modules; import app, os; print(early, os.environ['OPENBLAS_NUM_THREADS'])"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(app.__file__).parent, capture_output=True, text=True)
    assert out.stdout.split() == ["False", "1"]
