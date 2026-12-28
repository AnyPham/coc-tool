"""Chụp màn hình: chụp thẳng từ LDPlayer, không được thì quay về lệnh screencap."""
import ctypes
import gzip
import subprocess
import sys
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


@pytest.mark.parametrize("open_ports, shown, machines, want", [
    ({("127.0.0.1", 16384)}, {"127.0.0.1:16384": "M", "emulator-5554": "M"}, {}, ["127.0.0.1:16384"]),   # chỉ mở MuMu mà ADB báo hai máy
    ({("127.0.0.1", 16384), ("127.0.0.2", 5555)}, {"127.0.0.1:16384": "M", "emulator-5554": "M"}, {"127.0.0.2:5555": "L"}, ["127.0.0.1:16384", "127.0.0.2:5555"]),
    ({("127.0.0.1", 16384), ("127.0.0.2", 5555)}, {"127.0.0.1:16384": "M", "emulator-5554": "L"}, {"127.0.0.2:5555": "L"}, ["127.0.0.1:16384", "127.0.0.2:5555"]),
    (set(), {"emulator-5554": "L"}, {}, ["emulator-5554"]),                                                # không mở MuMu thì như cũ
    (set(), {"emulator-5554": "L", "emulator-5556": "K"}, {}, ["emulator-5554", "emulator-5556"]),
    (set(), {"emulator-5554": "", "emulator-5556": ""}, {}, ["emulator-5554", "emulator-5556"]),           # hỏi không ra thì để riêng
    (set(), {"127.0.0.2:5555": "L", "emulator-5554": "L"}, {}, ["127.0.0.2:5555"])])                       # vừa tắt MuMu, địa chỉ gọi lúc nãy còn đó
def test_mo_ca_mumu_va_ldplayer_thi_khong_lan_may(monkeypatch, open_ports, shown, machines, want):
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
    monkeypatch.setattr(device, "_open", lambda port, host="127.0.0.1": (host, port) in open_ports)
    assert sorted(device.Device.list("adb")) == want
    assert open_ports or not any(a[0] == "connect" for a in asked)
    assert len(shown) + len(open_ports) > 1 or asked == [["devices"]]


@pytest.mark.parametrize("front, packages, fit", [
    (ban.GAME, "", 2), (ban.OTHER, ban.GAME, 0),   # đang mở game bản này, đang chơi bản kia
    ("com.android.launcher3", ban.GAME, 1), (None, ban.OTHER, 0), (device.DeviceError("đang khởi động"), ban.GAME, 0)])
def test_gia_lap_co_hop_voi_ban_dang_choi(monkeypatch, front, packages, fit):
    def look(self):
        if isinstance(front, Exception):
            raise front
        return front
    monkeypatch.setattr(device.Device, "front", look)
    monkeypatch.setattr(device.Device, "_run", lambda self, *a: f"package:{packages}\n".encode())
    assert device.Device("127.0.0.1:16384", "adb").fit() == fit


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
    (other / "adb.exe").touch()
    monkeypatch.setattr(device.glob, "glob", lambda pattern: [])
    monkeypatch.setattr(device, "installed", lambda root, key, value: [other] if key == "LDPlayer" and "dn" in program else [])
    monkeypatch.setattr(device, "running", lambda *names: [folder / program] if Path(program).name in names else [])
    assert device.find_adb() == str(adb)


def test_thay_chuong_trinh_dang_chay():
    here = subprocess.run([sys.executable, "-c", "import sys; from coc.device import running; from pathlib import Path; "
                           "print(any(p.name.startswith('python') for p in running(*{Path(sys.executable).name, Path(sys._base_executable).name})))"],
                          cwd=Path(device.__file__).parent.parent, capture_output=True, text=True)
    assert here.stdout.strip() == "True", here.stderr
    assert device.running("khong-co-chuong-trinh-nay.exe") == []


@pytest.mark.parametrize("trung, seen, opened, want", [
    (False, False, "dnplayer.exe", "Debug ADB"), (True, False, "MuMuNxDevice.exe", "ADB debug"), (False, False, "", "Chưa thấy LDPlayer đang mở"),
    (True, False, "dnplayer.exe", "Chưa thấy MuMu đang mở"), (False, True, "dnplayer.exe", "chưa có game bản Việt")])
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
    d._run = lambda *words: sent.append(words)
    sent = []
    d.tap(*at)
    assert sent == [("shell", "input", "tap", str(to[0]), str(to[1]))]
