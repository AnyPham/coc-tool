"""Chụp màn hình: chụp thẳng từ LDPlayer, không được thì quay về lệnh screencap."""
import ctypes
import gzip

import cv2
import numpy as np
import pytest

from coc import device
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
    assert device.find_adb() == str(adb)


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
