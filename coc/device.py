"""Nói chuyện với giả lập: chụp màn hình và bấm."""
import ctypes
import glob
import re
import socket
import subprocess
import time
import winreg
import zlib
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .ban import GAME, OTHER, TRUNG

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


BADGE = (636, 86, 860, 170)   # nhãn 18+ của bản Việt đè lên mọi màn: trái, trên, phải, dưới


def on_badge(x, y):
    left, top, right, bottom = BADGE
    return not TRUNG and left < x < right and top < y < bottom


def beside(x, y):
    """Bấm trúng nhãn 18+ thì game không nhận: dời ra khỏi mép gần nhất. Nút X của bảng gói quà hay nằm sát nhãn này."""
    left, top, right, bottom = BADGE
    spots = (left - 10, y), (right + 18, y), (x, top - 10), (x, bottom + 15)
    return min(spots, key=lambda p: abs(p[0] - x) + abs(p[1] - y)) if on_badge(x, y) else (x, y)


class DeviceError(Exception):
    pass


MUMU_PORT = 16384   # cổng ADB của máy MuMu số 0, mỗi máy sau cộng thêm 32


def installed(root, name, value):
    """Thư mục mà bộ cài ghi lại trong registry, phòng khi máy khác cài ở chỗ lạ: ô value của các khóa con có tên chứa name."""
    found = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        with suppress(OSError), winreg.OpenKey(hive, root) as key:   # máy này không có khóa hoặc ô đó thì thôi
            for sub in [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]:
                with suppress(OSError), winreg.OpenKey(key, sub) as k:
                    if name in sub:
                        found.append(Path(winreg.QueryValueEx(k, value)[0]))
    return found


def running(*names):
    """Đường dẫn các chương trình đang chạy có tên trong names. Nhờ vậy giả lập đang mở thì cài ở đâu cũng tìm ra."""
    kernel, found = ctypes.WinDLL("kernel32"), []
    kernel.OpenProcess.restype = ctypes.c_void_p
    pids, size = (ctypes.c_uint32 * 8192)(), ctypes.c_uint32()
    kernel.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(size))
    for pid in pids[:size.value // 4]:
        process = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid))   # chỉ xin quyền xem tên, chương trình chạy bằng quyền cao hơn cũng cho
        path, length = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
        if process and kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length)) and Path(path.value).name in names:
            found.append(Path(path.value))
        if process:
            kernel.CloseHandle(process)
    return found


def find_ld():
    """Thư mục LDPlayer: máy đang mở trước, rồi mới tới các bản đã cài. None nếu không có."""
    ready = [Path(p).parent for drive in "ECD" for p in glob.glob(drive + ":/LDPlayer/*/adb.exe")] + installed(r"Software\XuanZhi", "LDPlayer", "InstallDir")
    found = [p.parent for p in running("dnplayer.exe")] + sorted(ready, key=lambda p: "LDPlayer9" not in str(p))
    return next((p for p in found if (p / "adb.exe").exists()), None)


def find_mumu():
    """Thư mục cài MuMu, None nếu chưa cài."""
    found = [up for p in running("MuMuNxDevice.exe", "MuMuNxMain.exe") for up in p.parents]
    found += [Path(p) for drive in "CED" for p in glob.glob(drive + ":/Program Files/Netease/MuMuPlayer*")]
    for wow in ("", r"\WOW6432Node"):
        found += installed(rf"Software{wow}\Microsoft\Windows\CurrentVersion\Uninstall", "MuMu", "InstallLocation")
    return next((p for p in found if (p / "nx_main" / "adb.exe").exists()), None)


def find_adb():
    if folder := find_ld():
        return str(folder / "adb.exe")
    if folder := find_mumu():
        return str(folder / "nx_main" / "adb.exe")
    raise DeviceError(why_none(False))


def why_none(seen):
    """Không có giả lập nào dùng được thì nói vì sao và phải làm gì. seen: ADB có thấy giả lập nào không."""
    if seen:
        return f"Giả lập đang mở chưa có game bản {'Trung' if TRUNG else 'Việt'}. Mở đúng giả lập có game đó rồi bấm Bắt đầu lại."
    if running("dnplayer.exe") and not TRUNG:
        return ("LDPlayer đang mở nhưng chưa cho tool điều khiển. Vào Cài Đặt của LDPlayer, chọn Mục khác, dòng Debug ADB chọn Bật kết nối local, "
                "bấm Lưu, mở lại LDPlayer rồi bấm Bắt đầu lại.")
    if running("MuMuNxDevice.exe") and TRUNG:
        return ("MuMu đang mở nhưng chưa cho tool điều khiển. Vào Device Settings, chọn Developer options, dòng ADB debug chọn Enable local connection, "
                "bấm Restart Device rồi bấm Bắt đầu lại.")
    return f"Chưa thấy {'MuMu' if TRUNG else 'LDPlayer'} đang mở. Mở lên, vào game rồi bấm Bắt đầu lại."


def mumu_index(serial):
    """Số thứ tự máy MuMu của một địa chỉ ADB, None nếu là LDPlayer."""
    port = int(re.search(r"\d+$", serial)[0])
    return (port - MUMU_PORT) // 32 if port >= MUMU_PORT else None


def ld_index(serial):
    """Số thứ tự máy LDPlayer của một địa chỉ ADB: emulator-5554, 127.0.0.1:5555 và 127.0.0.2:5555 đều là máy số 0."""
    return (int(re.search(r"\d+$", serial)[0]) - 5554) // 2


def _open(port, host="127.0.0.1"):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


@lru_cache(maxsize=None)
def _window(dll, index, pid):
    """Tay cầm để chụp cửa sổ LDPlayer số index đang chạy với mã tiến trình pid."""
    make = ctypes.WinDLL(dll).CreateScreenShotInstance
    make.argtypes, make.restype = [ctypes.c_uint, ctypes.c_uint], ctypes.c_void_p
    return make(index, pid)


class Grabber:
    """Chụp thẳng từ LDPlayer bằng ldopengl64.dll đi kèm, 0,01 giây một ảnh.

    Lệnh screencap của Android mất 0,3 giây, và mỗi lần chụp LDPlayer giữ luôn chừng 6 MB không trả,
    tool chạy hơn nửa tiếng là máy hết bộ nhớ.
    """
    TURN = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}

    def __init__(self, folder, serial, turn):
        index = ld_index(serial)
        out = subprocess.run([folder / "ldconsole.exe", "list2"], capture_output=True, timeout=15, creationflags=NO_WINDOW)
        rows = [line.split(",") for line in out.stdout.decode("utf-8", "replace").splitlines()]
        pid, _, width, height, _ = map(int, next(row for row in rows if row[0] == str(index))[-5:])
        self.size, self.turn = (height, width), self.TURN.get(turn)
        self.at = _window(str(folder / "ldopengl64.dll"), index, pid)
        self.cap = ctypes.WINFUNCTYPE(ctypes.c_void_p)(1, "cap")

    def shot(self):
        data = self.at and self.cap(ctypes.c_void_p(self.at))
        if not data:
            return None
        h, w = self.size
        img = np.ctypeslib.as_array(ctypes.cast(data, ctypes.POINTER(ctypes.c_ubyte * (h * w * 3))).contents).reshape(h, w, 3)
        img = cv2.flip(img, 0)   # ảnh gốc lộn ngược
        return img if self.turn is None else cv2.rotate(img, self.turn)


class MumuGrabber:
    """Chụp thẳng từ MuMu bằng external_renderer_ipc.dll đi kèm, cũng 0,01 giây một ảnh."""
    links = {}   # máy số mấy: (dll, tay cầm), giữ lại để khỏi nối lại mỗi lần

    def __init__(self, folder, index):
        self.index = index
        if index not in self.links:
            dll = ctypes.CDLL(str(folder / "nx_main" / "sdk" / "external_renderer_ipc.dll"))
            dll.nemu_connect.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
            self.links[index] = dll, dll.nemu_connect(str(folder), index)

    def shot(self):
        if self.index not in self.links:
            return None
        dll, link = self.links[self.index]
        w, h = ctypes.c_int(), ctypes.c_int()

        def capture(size, data):   # số 0 đầu là màn hình chính
            return dll.nemu_capture_display(link, 0, size, ctypes.byref(w), ctypes.byref(h), data)
        if link and capture(0, None) == 0 and w.value > 0 and h.value > 0:
            img = np.empty((h.value, w.value, 4), np.uint8)
            if capture(img.nbytes, img.ctypes.data_as(ctypes.c_void_p)) == 0:
                return cv2.cvtColor(cv2.flip(img, 0), cv2.COLOR_RGBA2BGR)   # ảnh gốc lộn ngược
        if link:
            dll.nemu_disconnect(link)
        del self.links[self.index]   # MuMu vừa tắt hay mở lại: lần sau nối lại
        return None


class Device:
    def __init__(self, serial, adb=None):
        self.serial = serial
        self.adb = adb or find_adb()
        self.grabber, self.recheck = None, 0

    @staticmethod
    def list(adb=None):
        """Địa chỉ ADB của các giả lập đang mở, mỗi máy một địa chỉ."""
        adb = adb or find_adb()

        def call(*args):
            return subprocess.run([adb, *args], capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW).stdout

        def ready():
            return [l.split("\t")[0] for l in call("devices").splitlines() if l.endswith("\tdevice")]

        mumu = [port for port in (range(MUMU_PORT, MUMU_PORT + 4 * 32, 32) if find_mumu() else ()) if _open(port)]
        for port in mumu:   # MuMu không tự hiện, phải gọi nối
            call("connect", f"127.0.0.1:{port}")
        found = ready()
        if mumu:
            # MuMu nghe cả ở 127.0.0.1:5555 là chỗ của LDPlayer, nên emulator-5554 lúc là LDPlayer, lúc lại là MuMu.
            # LDPlayer nghe ở mọi địa chỉ, gọi nó qua 127.0.0.2 thì không lẫn được.
            ports = [int(s[9:]) + 1 for s in found if s.startswith("emulator-")]
            sure = {f"127.0.0.2:{port}" for port in ports if _open(port, "127.0.0.2")}
            for serial in sure:
                call("connect", serial)
            for _ in range(8):   # vừa nối xong còn báo offline một chút
                found = ready()
                if sure <= set(found):
                    break
                time.sleep(0.4)
        if len(found) < 2:
            return found
        boots = {}   # mã của lần khởi động: hai địa chỉ cùng mã là một máy, giữ địa chỉ chắc chắn
        for serial in sorted(found, key=lambda s: s.startswith("emulator-")):
            boot = ""
            with suppress(subprocess.TimeoutExpired):   # máy đang đơ thì cứ coi là máy riêng
                boot = call("-s", serial, "shell", "cat /proc/sys/kernel/random/boot_id")
            boots.setdefault(boot or serial, serial)
        return [*boots.values()]

    def _run(self, *args):
        try:
            r = subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True,
                               timeout=20, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise DeviceError("Giả lập không phản hồi.")
        if r.returncode != 0:
            error = r.stderr.decode("utf-8", "replace").strip()
            if "not found" in error or "offline" in error:   # giả lập vừa tắt hay mở lại: nối lại để lần sau gọi được
                with suppress(OSError, subprocess.TimeoutExpired):
                    Device.list(self.adb)
            raise DeviceError(error or "Lệnh ADB bị lỗi.")
        return r.stdout

    def _grab(self):
        """Ảnh chụp thẳng từ giả lập, None nếu máy này không dùng được cách đó."""
        try:
            if time.time() > self.recheck:   # LDPlayer mở lại hoặc màn hình xoay thì 10 giây sau biết
                self.grabber, self.recheck = None, time.time() + 10
                index = mumu_index(self.serial)
                if index is not None:
                    self.grabber = MumuGrabber(find_mumu(), index)
                    return self.grabber.shot()
                turn = re.search(rb"ROTATION_(\d+)", self._run("shell", "dumpsys window displays | grep -m1 mCurrentRotation"))
                self.grabber = Grabber(find_ld(), self.serial, int(turn[1]))
            return self.grabber and self.grabber.shot()
        except (OSError, ValueError, TypeError, StopIteration, subprocess.TimeoutExpired):
            return None

    def screenshot(self):
        img = self._grab()
        if img is not None:
            return img
        # Ảnh thô nén nhẹ nhanh gần gấp đôi PNG: 16 byte đầu là rộng, cao, kiểu màu (1 = RGBA), rồi tới điểm ảnh.
        try:
            data = zlib.decompress(self._run("exec-out", "screencap | gzip -1"), 31)
        except zlib.error:
            data = b""
        if data and len(data) > 16:
            w, h, kind = (int(v) for v in np.frombuffer(data[:12], np.uint32))
            if kind == 1 and len(data) == 16 + w * h * 4:
                return cv2.cvtColor(np.frombuffer(data, np.uint8, offset=16).reshape(h, w, 4), cv2.COLOR_RGBA2BGR)
        data = self._run("exec-out", "screencap", "-p")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if img is None:
            raise DeviceError("Không chụp được màn hình.")
        return img

    def swipe(self, x1, y1, x2, y2, ms=700):
        self._run("shell", "input", "swipe", *(str(int(v)) for v in (x1, y1, x2, y2, ms)))

    def shell(self, steps):
        """Chạy nhiều thao tác trong một lệnh cho nhanh."""
        self._run("shell", "; ".join(steps))

    def front(self):
        """Tên gói của app đang mở trên màn hình, None nếu chưa rõ."""
        m = re.search(r"mCurrentFocus=.* ([\w.]+)/", self._run("shell", "dumpsys window | grep mCurrentFocus").decode("utf-8", "replace"))
        return m and m[1]

    def fit(self):
        """Giả lập này hợp với bản game đang chơi tới đâu: 2 là đang mở game đó, 1 là có cài mà chưa mở, 0 là đừng chọn."""
        try:
            front = self.front()
            if front == GAME:
                return 2
            if front == OTHER or TRUNG and mumu_index(self.serial) is None:   # đang chơi bản kia; bản Trung mở trên LDPlayer là sập
                return 0
            return int(GAME in self._run("shell", "pm", "list", "packages", GAME).decode("utf-8", "replace"))
        except DeviceError:   # máy đang khởi động, chưa trả lời được
            return 0

    def open(self, package):
        """Mở app. Trả về True nếu app vẫn đang chạy ngầm, chỉ bị đẩy ra ngoài."""
        out = self._run("shell", f'pidof {package}; am start -n "$(cmd package resolve-activity --brief {package} | tail -n 1)"')
        return out[:1].isdigit()

    def close(self, package):
        self._run("shell", "am", "force-stop", package)

    def tap(self, x, y):
        x, y = beside(x, y)
        self._run("shell", "input", "tap", str(int(x)), str(int(y)))
