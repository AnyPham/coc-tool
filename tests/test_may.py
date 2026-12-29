"""Chụp màn hình: chụp thẳng từ LDPlayer, không được thì quay về lệnh screencap."""
import ctypes
import gzip
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from coc import ban, device
from coc.vision import picture

UP = np.random.default_rng(1).integers(0, 255, (1600, 900, 3), np.uint8)   # ảnh đúng chiều


def grabber(turn, frame):
    g = device.Grabber.__new__(device.Grabber)
    raw = np.ascontiguousarray(cv2.flip(frame, 0))   # LDPlayer đưa ảnh lộn ngược
    g.size, g.turn, g.at, g.raw = frame.shape[:2], g.TURN.get(turn), 1, raw
    g.cap = lambda at: raw.ctypes.data_as(ctypes.c_void_p).value
    return g


@pytest.mark.parametrize("turn, frame", [(0, UP), (270, cv2.rotate(UP, cv2.ROTATE_90_COUNTERCLOCKWISE)),
                                         (90, cv2.rotate(UP, cv2.ROTATE_90_CLOCKWISE)), (180, cv2.rotate(UP, cv2.ROTATE_180))])
def test_anh_chup_thang_tu_ldplayer_dung_chieu(turn, frame):
    assert (grabber(turn, frame).shot() == UP).all()


@pytest.mark.parametrize("fault", ["không có dll", "chụp hụt"])
def test_khong_chup_thang_duoc_thi_dung_screencap(fault, monkeypatch, tmp_path):
    def make(*_):
        if fault == "không có dll":
            raise OSError("không tìm thấy")
        g = grabber(0, UP)
        g.cap = lambda at: None
        return g
    raw = np.array([900, 1600, 1, 0], np.uint32).tobytes() + cv2.cvtColor(UP, cv2.COLOR_BGR2RGBA).tobytes()
    monkeypatch.setattr(device, "Grabber", make)
    d = device.Device("emulator-5554", adb=str(tmp_path / "adb.exe"))
    d._run = lambda *args: b"mCurrentRotation=ROTATION_0" if "dumpsys" in args[1] else gzip.compress(raw, 1)
    assert (d.screenshot() == UP).all()


BAR = slice(1040, 1091)


@pytest.mark.parametrize("cut", [True, False], ids=["cắt được", "Android 7 không cắt được"])
def test_chi_chup_may_hang_can_canh(cut, monkeypatch, tmp_path):
    """Máy không chụp thẳng được: canh thanh kéo cá thì chỉ lấy mấy hàng có thanh, còn lại giữ của ảnh cũ."""
    def make(*_):
        raise OSError("không tìm thấy")
    now = np.random.default_rng(2).integers(0, 255, UP.shape, np.uint8)
    raw = np.array([900, 1600, 1, 0], np.uint32).tobytes() + cv2.cvtColor(now, cv2.COLOR_BGR2RGBA).tobytes()
    sent = []

    def run(*args, **k):
        sent.append(args[-1])
        tail, head = (re.search(rf"{name} -c \+?(\d+)", args[-1]) for name in ("tail", "head"))
        if tail:
            return raw[int(tail[1]) - 1:][:int(head[1])] if cut else b""
        return gzip.compress(raw, 1)
    monkeypatch.setattr(device, "Grabber", make)
    d = device.Device("emulator-5554", adb=str(tmp_path / "adb.exe"))
    d._run = run
    assert (d.screenshot() == now).all()
    sent.clear()
    img = d.rows(UP, BAR)
    assert (img[BAR] == now[BAR]).all() and (img[0] == (UP if cut else now)[0]).all() and len(sent) == 2 - cut
    assert (UP == np.random.default_rng(1).integers(0, 255, UP.shape, np.uint8)).all()   # ảnh cũ không bị sửa
    sent.clear()
    assert (d.rows(UP, BAR)[BAR] == now[BAR]).all() and len(sent) == 1   # không cắt được thì lần sau chụp cả màn luôn


def test_canh_ca_thi_khong_do_lai_cach_chup(monkeypatch, tmp_path):
    """Cứ 10 giây tool dò lại cách chụp một lần, mất cả giây: đang canh thanh thì để sau."""
    made = []

    def make(*_):
        made.append(1)
        raise OSError("không tìm thấy")
    monkeypatch.setattr(device, "Grabber", make)
    d = device.Device("emulator-5554", adb=str(tmp_path / "adb.exe"))
    d._screencap = lambda: UP
    d.screenshot()
    d.recheck = 0
    d.rows(UP, BAR)
    assert len(made) == 1
    d.recheck = 0
    d.screenshot()
    assert len(made) == 2


def test_bam_canh_ca_khong_cho_lenh_chay_xong(tmp_path):
    """Android 9 mất cả phần ba giây một cú bấm, chờ nó thì không đo được bấm xong bao lâu mới trúng."""
    slow = tmp_path / "adb.bat"
    slow.write_text("@echo %* > \"%~dp0sent.txt\"\n@ping -n 3 127.0.0.1 > nul\n", "ascii")
    begin = time.perf_counter()
    tap = device.Device("emulator-5554", adb=str(slow)).hit(452.4, 1315)
    assert tap.poll() is None and time.perf_counter() - begin < 1
    assert tap.wait(20) == 0 and time.perf_counter() - begin > 1
    assert (tmp_path / "sent.txt").read_text("ascii").split() == "-s emulator-5554 shell input tap 452 1315".split()


def test_mumu_thi_cham_thang_khong_qua_adb(monkeypatch, tmp_path):
    """30/12: bấm qua ADB lúc nhanh lúc chậm nên kéo cá hay trượt. MuMu cho chạm thẳng vào màn hình.
    Bản MuMu cũ không có, nó không nhận, hay màn hình của nó để ngang thì vẫn bấm qua ADB."""
    sent = []

    class Dll:
        def __init__(self, answer):
            self.answer = answer

        def nemu_input_event_touch_down(self, link, screen, x, y):
            sent.append(("xuống", link, screen, x, y))
            return self.answer

        def nemu_input_event_touch_up(self, link, screen):
            sent.append(("lên", link, screen))
            return 0
    monkeypatch.setattr(device.subprocess, "Popen", lambda args, **k: sent.append(args[-4:]) or "lệnh adb")
    d = device.Device("127.0.0.1:16384", adb=str(tmp_path / "adb.exe"))
    d.grabber = device.MumuGrabber.__new__(device.MumuGrabber)
    d.grabber.index, touch, adb = 7, ("xuống", 5, 0, 452, 1315), ["input", "tap", "452", "1315"]
    for dll, turn, seen in ((Dll(0), 0, [touch, ("lên", 5, 0)]), (Dll(1), 0, [touch, adb]), (object(), 0, [adb]), (Dll(0), 90, [adb]), (Dll(0), None, [adb])):
        monkeypatch.setitem(device.MumuGrabber.links, 7, (dll, 5))
        asked = []
        d._turned = lambda: asked.append(1) or turn
        for _ in range(3):
            sent.clear()
            tap = d.hit(452.4, 1315)
            assert sent == seen and (tap == "lệnh adb" or tap.poll() == tap.wait(9) == 0)
        assert len(asked) == 1   # hỏi hướng màn hình mất 0,2 giây, đừng hỏi lúc đang canh
    d.grabber = None   # chưa chụp thẳng được
    assert d.hit(452.4, 1315) == "lệnh adb"


def android(monkeypatch, frame, answer, real):
    """Máy LDPlayer đời lạ: cửa sổ đưa ra ảnh frame, hỏi hướng xoay thì trả lời answer (None là không có câu trả lời)."""
    g = grabber(None, frame)

    def make(folder, serial):
        g.size, g.turn = (900, 1600), None   # ldconsole luôn ghi cỡ màn hình nằm ngang
        return g
    raw = gzip.compress(np.array([900, 1600, 1, 0], np.uint32).tobytes() + cv2.cvtColor(real, cv2.COLOR_BGR2RGBA).tobytes(), 1)

    def run(*args, **k):
        if "dumpsys" not in args[1]:
            shots.append(args)
            return raw
        if answer is None:
            raise device.DeviceError("giả lập không làm được lệnh")
        return answer
    shots = []
    monkeypatch.setattr(device, "Grabber", make)
    monkeypatch.setattr(device, "find_ld", lambda: None)
    d = device.Device("emulator-5554", adb="adb")
    d._run = run
    return d, shots


@pytest.mark.parametrize("answer", [b"    mCurrentRotation=ROTATION_90\n", b"    mCurrentOrientation=1\n", b"    mCurrentOrientation=0\n", None])
@pytest.mark.parametrize("back", [None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE])
def test_doi_ldplayer_nao_cung_chup_thang_dung_chieu(monkeypatch, answer, back):
    """Đời nào đưa ảnh xoay kiểu gì, báo hướng xoay ra sao thì cũng tự dò ra bằng cách so với ảnh của Android."""
    real = picture(Path(__file__).parent / "anh-that" / "ai-22-5.png")
    d, shots = android(monkeypatch, real if back is None else cv2.rotate(real, back), answer, real)
    assert all((d.screenshot() == real).all() for _ in range(3)) and d.grabber and len(shots) == 1   # chỉ hỏi Android một lần
    d.recheck = 0   # 10 giây sau xem lại
    assert (d.screenshot() == real).all() and len(shots) == (2 if answer is None else 1)


@pytest.mark.parametrize("answer", [b"    mCurrentOrientation=1\n", None])
def test_doi_ldplayer_khong_chup_thang_duoc_thi_khong_bao_gio_bo_do(monkeypatch, answer):
    """29/12: LDPlayer ở quán net (Android 9) không có dòng mCurrentRotation. Cứ 10 giây tool hỏi lại một lần là hỏng việc đang làm,
    nên ghi nhớ thẻ thú mười lần liền không xong."""
    real = picture(Path(__file__).parent / "anh-that" / "ai-22-5.png")
    d, _ = android(monkeypatch, np.zeros((900, 1600, 3), np.uint8), answer, real)
    for _ in range(40):
        assert (d.screenshot() == real).all()
    assert not d.grabber and (d.recheck > 0 or answer is None)   # dò mãi không khớp thì thôi hẳn, khỏi dò cho chậm


@pytest.mark.parametrize("case", ["thôi vẽ", "game đứng yên", "vừa kịp đổi màn"])
def test_cua_so_gia_lap_thoi_ve_hinh_thi_chup_bang_android(monkeypatch, case):
    """Thu nhỏ giả lập mà nó thôi vẽ thì ảnh chụp thẳng đứng im mãi, tool sẽ tưởng bấm gì cũng không ăn."""
    old, new = (picture(Path(__file__).parent / "anh-that" / f"ai-{n}.png") for n in ("22-5", "thang"))
    d, clock, seen = device.Device("emulator-5554", "adb"), [1000.0], []
    monkeypatch.setattr(device, "time", type("", (), {"time": staticmethod(lambda: clock[0])}))
    now = {"thẳng": old, "android": old}
    window = type("", (), {"shot": lambda self: now["thẳng"].copy()})()

    def grab():
        if clock[0] > d.recheck:
            d.grabber = window
        return d.grabber and d.grabber.shot()
    d._grab = grab

    def screencap():
        seen.append(clock[0])
        if case == "vừa kịp đổi màn":
            now["thẳng"] = now["android"] = new
        return now["android"]
    d._screencap = screencap
    if case == "thôi vẽ":
        now["android"] = new
    shots = []
    for _ in range(200):   # 100 giây, quá một phút là có lần thử chụp thẳng lại
        shots.append(d.screenshot())
        clock[0] += 0.5
    if case == "thôi vẽ":
        assert all((s == new).all() for s in shots[11:]) and d.grabber is None
    else:
        assert d.grabber and len(seen) < 6 and (shots[-1] == now["thẳng"]).all()


@pytest.mark.parametrize("head", [12, 16])
def test_anh_tho_cua_android_cu_ngan_hon_4_byte(head):
    d = device.Device("emulator-5554", "adb")
    raw = np.array([900, 1600, 1, 0], np.uint32).tobytes()[:head] + cv2.cvtColor(UP, cv2.COLOR_BGR2RGBA).tobytes()
    d._run = lambda *args: gzip.compress(raw, 1) if "gzip" in args[1] else pytest.fail("chụp lại bằng PNG, chậm gấp đôi")
    assert (d._screencap() == UP).all()


def test_dang_mo_app_khac_thi_khong_bam(monkeypatch):
    """29/12: mở app khác trong giả lập thì tool không được bấm vào app đó."""
    sent = []
    monkeypatch.setattr(device.subprocess, "run", lambda cmd, **k: sent.append(cmd[-1]) or type("", (), {"returncode": device.ELSEWHERE, "stderr": b"", "stdout": b""}))
    d = device.Device("emulator-5554", "adb")
    for act in (lambda: d.tap(1, 2), lambda: d.swipe(1, 2, 3, 4), lambda: d.shell(["input tap 1 2", "sleep 1"])):
        with pytest.raises(device.DeviceError, match="đang mở app khác"):
            act()
    assert len(sent) == 3 and all(s.startswith(device.ONLY_GAME + "; input ") for s in sent) and ban.GAME in device.ONLY_GAME


@pytest.mark.parametrize("usage, bends", [(b"tap <x> <y>\n swipe <x1> <y1> <x2> <y2>", False), (b"motionevent <DOWN|UP|MOVE> <x> <y>", True)])
def test_doi_android_nao_keo_gap_khuc_duoc(monkeypatch, usage, bends):
    asked = []
    monkeypatch.setattr(device.subprocess, "run", lambda cmd, **k: asked.append(cmd) or type("", (), {"returncode": 0, "stderr": b"", "stdout": usage}))
    d = device.Device("emulator-5554", "adb")
    assert d.bends is bends and d.bends is bends and len(asked) == 1


def test_dia_chi_nao_la_mumu():
    assert [device.mumu_index(s) for s in ("emulator-5554", "127.0.0.1:5555", "127.0.0.1:16384", "127.0.0.1:16416")] == [None, None, 0, 1]


def test_mumu_chup_dung_chieu_va_noi_lai_khi_mumu_tat(monkeypatch):
    class Dll:
        on, closed = True, 0

        def nemu_capture_display(self, link, display, size, w, h, data):
            if not self.on:
                return 1
            w._obj.value, h._obj.value = 900, 1600
            if data:
                raw = np.ascontiguousarray(cv2.cvtColor(cv2.flip(UP, 0), cv2.COLOR_BGR2RGBA))
                ctypes.memmove(data, raw.ctypes.data, size)
            return 0

        def nemu_disconnect(self, link):
            self.closed += 1
    dll = Dll()
    monkeypatch.setattr(device.MumuGrabber, "links", {0: (dll, 1)})
    g = device.MumuGrabber(None, 0)
    assert (g.shot() == UP).all()
    dll.on = False
    assert g.shot() is None and g.shot() is None and dll.closed == 1 and not device.MumuGrabber.links


@pytest.mark.parametrize("ldplayers, open_ports, shown, machines, want", [
    (0, {("127.0.0.1", 16384)}, {"127.0.0.1:16384": "M", "emulator-5554": "M"}, {}, ["127.0.0.1:16384"]),   # chỉ mở MuMu mà ADB báo hai máy
    (1, {("127.0.0.1", 16384)}, {"127.0.0.1:16384": "M", "emulator-5554": "M"}, {}, ["127.0.0.1:16384"]),   # LDPlayer mở mà chưa bật Debug ADB
    (1, {("127.0.0.1", 16384), ("127.0.0.2", 5555)}, {"127.0.0.1:16384": "M", "emulator-5554": "M"}, {"127.0.0.2:5555": "L"}, ["127.0.0.1:16384", "127.0.0.2:5555"]),
    (1, {("127.0.0.1", 16384), ("127.0.0.2", 5555)}, {"127.0.0.1:16384": "M", "emulator-5554": "L"}, {"127.0.0.2:5555": "L"}, ["127.0.0.1:16384", "127.0.0.2:5555"]),
    (1, {("127.0.0.1", 16384), ("127.0.0.2", 5555)}, {"127.0.0.1:16384": "M"}, {"127.0.0.2:5555": "L"}, ["127.0.0.1:16384", "127.0.0.2:5555"]),
    (1, set(), {"emulator-5554": "L"}, {}, ["emulator-5554"]),                                                # không mở MuMu thì khỏi gọi gì
    (2, set(), {"emulator-5554": "L", "emulator-5556": "K"}, {}, ["emulator-5554", "emulator-5556"]),
    (2, set(), {"emulator-5554": "", "emulator-5556": ""}, {}, ["emulator-5554", "emulator-5556"]),           # hỏi không ra thì để riêng
    (1, set(), {"RF8N30ABCDE": "Đ", "192.168.1.9:5555": "Đ", "emulator-5554": "L"}, {}, ["emulator-5554"]),   # điện thoại cắm vào máy thì không đụng tới
    (1, set(), {"127.0.0.2:5555": "L", "emulator-5554": "L"}, {}, ["127.0.0.2:5555"]),                        # vừa tắt MuMu, địa chỉ gọi lúc nãy còn đó
    (1, {("127.0.0.1", 5555), ("127.0.0.2", 5555)}, {}, {"127.0.0.2:5555": "L"}, ["127.0.0.2:5555"]),         # LDPlayer mở sau tool thì adb không tự thấy
    (1, {("127.0.0.1", 5555)}, {}, {"127.0.0.1:5555": "L"}, ["127.0.0.1:5555"]),
    (2, {("127.0.0.2", 5555), ("127.0.0.2", 5557)}, {"emulator-5554": "L"}, {"127.0.0.2:5555": "L", "127.0.0.2:5557": "K"}, ["127.0.0.2:5555", "127.0.0.2:5557"])])
def test_mo_ca_mumu_va_ldplayer_thi_khong_lan_may(monkeypatch, ldplayers, open_ports, shown, machines, want):
    """28/12: MuMu nghe luôn ở cổng 5555 của LDPlayer, nên emulator-5554 lúc là máy này, lúc là máy kia."""
    now, asked = dict(shown), []

    def run(cmd, **k):
        asked.append(cmd[1:])
        if cmd[1] == "connect" and cmd[2] in machines:
            now[cmd[2]] = machines[cmd[2]]
        out = "".join(f"{s}\tdevice\n" for s in now) if cmd[1] == "devices" else now[cmd[2]] if cmd[1] == "-s" else ""
        return type("", (), {"stdout": out})
    monkeypatch.setattr(device.subprocess, "run", run)
    monkeypatch.setattr(device, "find_mumu", lambda: "C:/MuMu")
    monkeypatch.setattr(device, "running", lambda name: ["dnplayer.exe"] * ldplayers)
    monkeypatch.setattr(device, "_open", lambda port, host="127.0.0.1": (host, port) in open_ports)
    monkeypatch.setattr(device.time, "sleep", lambda s: None)
    assert sorted(device.Device.list("adb")) == want
    assert open_ports or not any(a[0] == "connect" for a in asked)
    assert open_ports or len(shown) > 1 or asked == [["devices"]]


def test_adb_do_thi_khong_lam_hong_cua_so(monkeypatch):
    def run(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, 15)
    monkeypatch.setattr(device.subprocess, "run", run)
    monkeypatch.setattr(device, "find_mumu", lambda: None)
    monkeypatch.setattr(device, "running", lambda name: [])
    assert device.Device.list("adb") == []


@pytest.mark.parametrize("shown, want", [(["127.0.0.1:16384", "127.0.0.2:5555"], "127.0.0.2:5555"), (["127.0.0.2:5557"], "emulator-5554"), ([], "emulator-5554")])
def test_ldplayer_mo_lai_mang_dia_chi_khac_thi_theo_dia_chi_do(monkeypatch, shown, want):
    monkeypatch.setattr(device.subprocess, "run", lambda cmd, **k: type("", (), {"returncode": 1, "stderr": b"adb.exe: device 'emulator-5554' not found", "stdout": b""}))
    monkeypatch.setattr(device.Device, "list", staticmethod(lambda adb=None: shown))
    d = device.Device("emulator-5554", "adb")
    with pytest.raises(device.DeviceError):
        d.shell([])
    assert d.serial == want


@pytest.mark.parametrize("crash, opened", [("vừa sập", 1), ("sập từ hôm qua", 0), ("người dùng tự tắt", 0), ("đang chạy", 0)])
def test_ldplayer_tu_sap_thi_mo_lai(monkeypatch, tmp_path, crash, opened):
    """29/12 lúc 5h25: LDPlayer tự sập giữa chừng, để lại tệp ghi lỗi. Tool phải tự mở lại, còn người dùng tự tắt thì đừng mở."""
    now, on, calls = [1e6], [True], []
    monkeypatch.setattr(device.subprocess, "run", lambda cmd, **k: type("", (), {"returncode": int(not on[0]), "stderr": b"adb.exe: device '127.0.0.2:5555' not found", "stdout": b"ok"}))
    monkeypatch.setattr(device.Device, "list", staticmethod(lambda adb=None: []))
    monkeypatch.setattr(device, "time", type("", (), {"time": staticmethod(lambda: now[0])}))
    monkeypatch.setattr(device, "ld_machines", lambda folder: {0: (on[0] or crash == "đang chạy", 77 if on[0] or crash == "đang chạy" else -1, 1600, 900)})
    monkeypatch.setattr(device, "ldconsole", lambda folder, *args: calls.append((folder, *args)) or "")
    (tmp_path / "log").mkdir()
    d = device.Device("127.0.0.2:5555", "adb")
    d.home = tmp_path
    d.shell([])
    if crash != "người dùng tự tắt":
        file = tmp_path / "log" / "2026-12-29 crash 20708_0.txt"
        file.write_text("Module=dnplayer.exe", "utf-8")
        os.utime(file, (now[0] - 86400,) * 2 if crash == "sập từ hôm qua" else (now[0] + 2,) * 2)
    on[0] = False
    for _ in range(20):   # một phút sau LDPlayer vẫn chưa lên: không mở chồng thêm lần nữa
        now[0] += 3
        with pytest.raises(device.DeviceError, match="tự sập" if opened else "not found"):
            d.shell([])
    assert calls == [(tmp_path, "launchex", "--index", "0", "--packagename", ban.GAME)] * opened
    now[0] += 200   # mở rồi mà lại tắt ngay thì thử lần nữa
    with pytest.raises(device.DeviceError):
        d.shell([])
    assert len(calls) == 2 * opened


@pytest.mark.parametrize("front, packages, fit", [
    (ban.GAME, "", 2), (ban.OTHER, ban.GAME, 0),   # đang mở game bản này, đang chơi bản kia
    ("com.android.launcher3", ban.GAME, 1), (None, ban.OTHER, 0), (device.DeviceError("đang khởi động"), ban.GAME, -1)])
def test_gia_lap_co_hop_voi_ban_dang_choi(monkeypatch, front, packages, fit):
    def look(self):
        if isinstance(front, Exception):
            raise front
        return front
    monkeypatch.setattr(device.Device, "front", look)
    monkeypatch.setattr(device.Device, "_run", lambda self, *a: f"package:{packages}\n".encode())
    assert device.Device("127.0.0.1:16384", "adb").fit() == fit


class LDPlayer:
    """LDPlayer giả: đang chạy thì giữ cấu hình trong bộ nhớ, lúc tắt mới ghi ra tệp, y như thật."""
    def __init__(self, folder, adb, width, height, boot=20):
        self.file = folder / "vms" / "config" / "leidian0.config"
        self.file.parent.mkdir(parents=True)
        self.now = {"basicSettings.adbDebug": adb, "advancedSettings.resolution": {"width": width, "height": height}, "statusSettings.playerName": "Máy của tôi"}
        self.file.write_text(json.dumps(self.now), "utf-8")
        self.t, self.calls, self.up_at, self.off_at, self.vm_off, self.boot, self.said = 1000.0, [], 0, None, 0, boot, []
        self.forget, self.port = 0, True   # mấy lần mở lại đầu thì Android lên mà không có cổng ADB

    def time(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds
        if self.off_at and self.t >= self.off_at and self.now:
            self.file.write_text(json.dumps(self.now), "utf-8")
            self.now = None

    def ldconsole(self, folder, *args):
        if args[0] == "list2":
            size = (self.now or json.loads(self.file.read_text("utf-8")))["advancedSettings.resolution"]
            on = self.now is not None
            return f"0,LDPlayer,1,1,{int(on and self.t >= self.up_at)},{77 if on else -1},{78 if on else -1},{size['width']},{size['height']},240\n1,Máy phụ,0,0,0,-1,-1,1280,720,240\n"
        self.calls.append(args)
        if args[0] == "quit":
            self.off_at, self.vm_off = self.t + 6, self.t + 12
        if args[0] == "launchex":
            self.now, self.off_at, self.up_at = json.loads(self.file.read_text("utf-8")), None, self.t + self.boot
            self.port, self.forget = self.t >= self.vm_off and not self.forget, max(0, self.forget - 1)   # máy ảo cũ chưa tắt hẳn thì cũng quên
        return ""

    def running(self, *names):
        return ["Ld9BoxSVC.exe"] * (self.t < self.vm_off)

    def list(self, adb=None):
        return ["127.0.0.1:16384"] + ["emulator-5554"] * bool(self.now and self.now.get("basicSettings.adbDebug") and self.port and self.t >= self.up_at)


@pytest.fixture
def ld(monkeypatch, tmp_path):
    def make(*args, **k):
        fake = LDPlayer(tmp_path, *args, **k)
        monkeypatch.setattr(device, "find_ld", lambda: tmp_path)
        monkeypatch.setattr(device, "installed", lambda *a: [])
        monkeypatch.setattr(device, "ldconsole", fake.ldconsole)
        monkeypatch.setattr(device, "running", fake.running)
        monkeypatch.setattr(device, "time", fake)
        monkeypatch.setattr(device, "find_adb", lambda: "adb")
        monkeypatch.setattr(device.Device, "list", staticmethod(fake.list))
        monkeypatch.setattr(device.Device, "front", lambda self: ban.GAME)
        return fake
    return make


@pytest.mark.parametrize("adb, width, height, serial, why", [
    (0, 1600, 900, None, "chưa cho tool nối vào"), (0, 1280, 720, None, "chưa để màn hình 1600 x 900"), (1, 1280, 720, "emulator-5554", "chưa để màn hình 1600 x 900")])
def test_ldplayer_moi_cai_thi_tu_chinh_roi_mo_lai(ld, adb, width, height, serial, why):
    fake = ld(adb, width, height)
    assert device.set_up_ld(serial, fake.said.append, lambda: False) == "emulator-5554"
    assert fake.calls == [("quit", "--index", "0"), ("launchex", "--index", "0", "--packagename", ban.GAME)] and why in fake.said[0] and len(fake.said) == 1
    assert fake.now == {"statusSettings.playerName": "Máy của tôi"} | device.LD_SETTINGS   # không đụng gì khác trong cấu hình
    assert fake.t < 1045   # chưa bật Debug ADB thì làm ngay, không đứng chờ


def test_ldplayer_len_ma_quen_mo_cong_adb_thi_mo_lai_lan_nua(ld):
    """28/12: LDPlayer chưa tắt hẳn đã mở lại thì Android lên mà ADB không thấy."""
    fake = ld(0, 1600, 900)
    fake.forget = 1
    assert device.set_up_ld(None, fake.said.append, lambda: False) == "emulator-5554"
    assert [c[0] for c in fake.calls] == ["quit", "launchex"] * 2 and "lần nữa" in fake.said[1] and fake.t < 1150


def test_ldplayer_vua_cai_chua_luu_cai_dat_lan_nao(ld):
    fake = ld(0, 1600, 900)
    del fake.now["basicSettings.adbDebug"]
    fake.file.write_text(json.dumps(fake.now), "utf-8")
    assert device.set_up_ld(None, fake.said.append, lambda: False) == "emulator-5554" and fake.now["basicSettings.adbDebug"] == 1


def test_may_yeu_android_len_cham_thi_cho_khong_mo_lai_nua(ld, monkeypatch):
    fake = ld(0, 1280, 720, boot=100)
    monkeypatch.setattr(device.Device, "front", lambda self: ban.GAME if fake.t > fake.up_at + 80 else None)
    assert device.set_up_ld(None, fake.said.append, lambda: False) == "emulator-5554" and len(fake.calls) == 2


def test_da_bat_debug_adb_ma_cong_khong_mo_thi_cung_tu_mo_lai(ld):
    fake = ld(1, 1600, 900)
    fake.port = False
    assert device.set_up_ld(None, fake.said.append, lambda: False) == "emulator-5554" and len(fake.calls) == 2


@pytest.mark.parametrize("width, height, wait, serial", [(1600, 900, 0, "emulator-5554"), (900, 1600, 0, "127.0.0.2:5555"), (1600, 900, 40, None)])
def test_ldplayer_dung_roi_hoac_dang_khoi_dong_thi_khong_tat(ld, width, height, wait, serial, monkeypatch):
    fake = ld(1, width, height)
    fake.up_at = fake.t + wait
    if serial == "127.0.0.2:5555":
        monkeypatch.setattr(device.Device, "list", staticmethod(lambda adb=None: [serial]))
    assert device.set_up_ld(serial, fake.said.append, lambda: False) == (serial or "emulator-5554") and not fake.calls and not fake.said


def test_adb_thay_roi_ma_android_chua_len_thi_cho(ld, monkeypatch):
    """29/12: LDPlayer vừa mở, tool bấm luôn thì hỏng, báo là máy đó chưa có game."""
    fake = ld(1, 1600, 900)
    monkeypatch.setattr(device.Device, "fit", lambda self: 2 if fake.t > 1030 else -1)
    assert device.set_up_ld("emulator-5554", fake.said.append, lambda: False) == "emulator-5554" and not fake.calls
    assert 1030 < fake.t < 1035 and fake.said == ["LDPlayer đang khởi động, tool chờ nó lên."]


@pytest.mark.parametrize("trouble", ["tệp bị khóa", "không tắt được", "không có tệp", "ldconsole hỏng", "mở mãi không nối được"])
def test_khong_chinh_duoc_thi_chi_cach_lam_tay(ld, monkeypatch, trouble):
    fake, console = ld(0, 1280, 720), device.ldconsole
    if trouble == "tệp bị khóa":
        monkeypatch.setattr(Path, "replace", lambda *a: (_ for _ in ()).throw(PermissionError()))
    if trouble == "không tắt được":   # LDPlayer mở bằng quyền quản trị
        monkeypatch.setattr(device, "ldconsole", lambda folder, *a: console(folder, *a) if a[0] == "list2" else fake.calls.append(a))
    if trouble == "không có tệp":
        fake.file.unlink()
    if trouble == "ldconsole hỏng":
        monkeypatch.setattr(device, "ldconsole", lambda *a: (_ for _ in ()).throw(FileNotFoundError()))
        monkeypatch.setattr(device, "running", lambda *names: ["dnplayer.exe"] * ("dnplayer.exe" in names))
    if trouble == "mở mãi không nối được":
        fake.forget = 9
    with pytest.raises(device.DeviceError, match="Bật kết nối local"):
        device.set_up_ld(None, fake.said.append, lambda: False)
    assert [c[0] for c in fake.calls] == {"tệp bị khóa": ["quit", "launchex"], "không tắt được": ["quit"],
                                          "mở mãi không nối được": ["quit", "launchex"] * 2}.get(trouble, [])   # đã tắt thì phải mở lại cho người dùng
    assert fake.t < (1200 if "mãi" in trouble else 1050)


def test_khong_hoi_duoc_ldplayer_ma_adb_thay_may_thi_cu_choi(ld, monkeypatch):
    ld(1, 1600, 900)
    monkeypatch.setattr(device, "ldconsole", lambda *a: (_ for _ in ()).throw(FileNotFoundError()))
    assert device.set_up_ld("emulator-5554", None, lambda: False) == "emulator-5554"


def test_bam_dung_luc_ldplayer_dang_tat_thi_van_mo_lai_cho_nguoi_dung(ld):
    fake = ld(0, 1600, 900)
    assert device.set_up_ld(None, fake.said.append, lambda: fake.t > 1003) is None
    assert [c[0] for c in fake.calls] == ["quit", "launchex"]


def test_dang_chinh_ma_bam_dung_hoac_choi_tren_mumu(ld, monkeypatch):
    fake = ld(1, 1600, 900)
    fake.up_at = fake.t + 60
    assert device.set_up_ld(None, fake.said.append, lambda: fake.t > 1010) is None and not fake.calls   # bấm Dừng lúc đang chờ máy lên
    assert device.set_up_ld("127.0.0.1:16384", fake.said.append, lambda: False) == "127.0.0.1:16384" and not fake.calls
    monkeypatch.setattr(device, "find_ld", lambda: None)
    assert device.set_up_ld("127.0.0.1:16384", fake.said.append, lambda: False) == "127.0.0.1:16384"


def test_doc_anh_trong_thu_muc_ten_co_dau(tmp_path):
    folder = tmp_path / "Tuấn tải về"
    folder.mkdir()
    cv2.imencode(".png", UP)[1].tofile(folder / "a.png")
    assert (picture(folder / "a.png") == UP).all()


@pytest.mark.parametrize("name", ["LDPlayer", "MuMu"])
def test_gia_lap_cai_cho_la_thi_tim_theo_registry(name, monkeypatch, tmp_path):
    adb = tmp_path / ("adb.exe" if name == "LDPlayer" else "nx_main/adb.exe")
    adb.parent.mkdir(exist_ok=True)
    adb.touch()
    (tmp_path / "dnplayer.exe").touch()
    monkeypatch.setattr(device.glob, "glob", lambda pattern: [])
    monkeypatch.setattr(device, "installed", lambda root, key, value: [tmp_path] if key == name else [])
    monkeypatch.setattr(device, "running", lambda *names: [])
    assert device.find_adb() == str(adb)


@pytest.mark.parametrize("program, adb", [("dnplayer.exe", "LDPlayer9/adb.exe"), ("nx_device/12.0/shell/MuMuNxDevice.exe", "nx_main/adb.exe")])
def test_may_quan_net_thi_tim_theo_gia_lap_dang_mo(monkeypatch, tmp_path, program, adb):
    """28/12: LDPlayer ở quán net nằm trên ổ game, không ghi gì trong registry, tool báo không tìm thấy adb.exe."""
    folder = tmp_path / "Game Online" / "LDPlayer9" if "dn" in program else tmp_path / "Game Online"
    adb = tmp_path / "Game Online" / adb
    adb.parent.mkdir(parents=True)
    adb.touch()
    other = tmp_path / "LDPlayer" / "LDPlayer14"   # bản khác cài sẵn mà không mở thì đừng lấy
    other.mkdir(parents=True)
    for spot in folder, other:
        (spot / "dnplayer.exe").touch()
        (spot / "adb.exe").touch()
    monkeypatch.setattr(device.glob, "glob", lambda pattern: [])
    monkeypatch.setattr(device, "installed", lambda root, key, value: [other] if key == "LDPlayer" and "dn" in program else [])
    monkeypatch.setattr(device, "running", lambda *names: [folder / program] if Path(program).name in names else [])
    assert device.find_adb() == str(adb)


def test_gia_lap_khong_co_adb_thi_dung_ban_kem_theo_tool(monkeypatch, tmp_path):
    ld, own = tmp_path / "LDPlayer9", tmp_path / "coc-tool"
    for d in ld, own / "adb":
        d.mkdir(parents=True)
    monkeypatch.setattr(device, "HERE", own)
    monkeypatch.setattr(device, "find_mumu", lambda: None)
    monkeypatch.setattr(device.glob, "glob", lambda pattern: [])
    monkeypatch.setattr(device, "installed", lambda *a: [])
    monkeypatch.setattr(device, "running", lambda *names: [ld / "dnplayer.exe"] * ("dnplayer.exe" in names))
    (ld / "dnplayer.exe").touch()
    with pytest.raises(device.DeviceError, match="Bấm Bắt đầu là tool tự bật giúp"):   # bản chép bằng git thì không có adb kèm theo
        device.find_adb()
    (own / "adb" / "adb.exe").touch()
    assert device.find_adb() == str(own / "adb" / "adb.exe") and device.find_ld() == ld


def test_thay_chuong_trinh_dang_chay():
    here = subprocess.run([sys.executable, "-c", "import sys; from coc.device import running; from pathlib import Path; "
                           "print(any(p.name.startswith('python') for p in running(*{Path(sys.executable).name, Path(sys._base_executable).name})))"],
                          cwd=Path(device.__file__).parent.parent, capture_output=True, text=True)
    assert here.stdout.strip() == "True", here.stderr
    assert device.running("khong-co-chuong-trinh-nay.exe") == []


@pytest.mark.parametrize("trung, seen, opened, want", [
    (False, [], "dnplayer.exe", "Debug ADB"), (True, [], "MuMuNxDevice.exe", "ADB debug"), (False, [], "", "Chưa thấy LDPlayer đang mở"),
    (True, [], "dnplayer.exe", "Chưa thấy MuMu đang mở"), (False, ["emulator-5554"], "dnplayer.exe", "chưa có game bản Việt"),
    (False, ["127.0.0.1:16384"], "dnplayer.exe", "Debug ADB"), (False, ["127.0.0.1:16384"], "", "chưa có game bản Việt")])   # MuMu thì thấy, LDPlayer thì không
def test_noi_ro_vi_sao_khong_thay_gia_lap(monkeypatch, trung, seen, opened, want):
    monkeypatch.setattr(device, "TRUNG", trung)
    monkeypatch.setattr(device, "running", lambda *names: [Path(opened)] if opened in names else [])
    assert want in device.why_none(seen)


@pytest.mark.parametrize("trung, at, to", [(False, (849, 150), (878, 150)), (False, (450, 1505), (450, 1505)), (False, (700, 100), (700, 76)),
                                           (False, (700, 160), (700, 185)), (True, (849, 150), (849, 150))])
def test_bam_trung_nhan_18_thi_doi_ra_ngoai(monkeypatch, trung, at, to):
    """28/12: nút X của bảng gói quà nằm sát nhãn 18+, bấm trúng nhãn thì game không nhận. Bản Trung không có nhãn này."""
    monkeypatch.setattr(device, "TRUNG", trung)
    d = device.Device.__new__(device.Device)
    d._run = lambda *words, **k: sent.append(words[-1])
    sent = []
    d.tap(*at)
    assert sent[0].endswith(f"; input tap {to[0]} {to[1]}")
