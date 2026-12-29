"""Nói chuyện với giả lập: chụp màn hình và bấm."""
import ctypes
import glob
import json
import re
import socket
import subprocess
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from functools import cached_property, lru_cache
from pathlib import Path

import cv2
import numpy as np

from .ban import GAME, HERE, OTHER, TRUNG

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


def spread(device, img):
    """Cả màn hình vừa nhìn, cho thứ có thể nằm ở bất cứ đâu như thẻ trên bản đồ: (ảnh, mép trên chừa bao nhiêu điểm, mép dưới dôi ra bao nhiêu,
    phải kèm gì vào chỗ bấm). Giả lập thì là chính ảnh đó, điện thoại màn dài thì là ảnh dài chưa ghép (xem long.py)."""
    flat = getattr(device, "flat", None)
    return flat() if flat else (img, 0, 0, ())


class DeviceError(Exception):
    pass


ELSEWHERE = 77
# Đứng đầu mọi lệnh bấm: đang mở app khác thì thôi luôn, không bấm gì. Mất chừng 0,02 giây. Bảng của Android (không có dấu /) thì vẫn cho bấm.
ONLY_GAME = f'case "$(dumpsys window | grep mCurrentFocus)" in *{GAME}/*) ;; */*) exit {ELSEWHERE};; esac'
MUMU_PORT = 16384   # cổng ADB của máy MuMu số 0, mỗi máy sau cộng thêm 32
WAKING = "Giả lập đang khởi động. Chờ nó lên rồi bấm Bắt đầu lại." if TRUNG else "Giả lập đang khởi động. Bấm Bắt đầu thì tool chờ nó lên rồi chạy."
LD_VM = "Ld9BoxSVC.exe", "Ld9BoxHeadless.exe", "LdVBoxSVC.exe", "LdVBoxHeadless.exe"   # máy ảo chạy ngầm của LDPlayer, tắt sau cửa sổ vài giây
LD_SETTINGS = {"basicSettings.adbDebug": 1, "advancedSettings.resolution": {"width": 1600, "height": 900}, "advancedSettings.resolutionDpi": 240}
BY_HAND = ("tool không tự chỉnh LDPlayer được. Bạn vào Cài Đặt của LDPlayer: mục Hiển thị chọn Ngang, 1600 x 900 (DPI 240); "
           "vào Mục khác, dòng Debug ADB chọn Bật kết nối local. Bấm Lưu, mở lại LDPlayer rồi bấm Bắt đầu lại.")


def installed(root, name, value):
    """Thư mục mà bộ cài ghi lại trong registry, phòng khi máy khác cài ở chỗ lạ: ô value của các khóa con có tên chứa name."""
    import winreg   # chỉ Windows mới có, mà điện thoại cũng dùng tệp này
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
    ready = [Path(p).parent for drive in "ECD" for p in glob.glob(drive + ":/LDPlayer/*/dnplayer.exe")] + installed(r"Software\XuanZhi", "LDPlayer", "InstallDir")
    found = [p.parent for p in running("dnplayer.exe")] + sorted(ready, key=lambda p: "LDPlayer9" not in str(p))
    return next((p for p in found if (p / "dnplayer.exe").exists()), None)


def find_mumu():
    """Thư mục cài MuMu, None nếu chưa cài."""
    found = [up for p in running("MuMuNxDevice.exe", "MuMuNxMain.exe") for up in p.parents]
    found += [Path(p) for drive in "CED" for p in glob.glob(drive + ":/Program Files/Netease/MuMuPlayer*")]
    for wow in ("", r"\WOW6432Node"):
        found += installed(rf"Software{wow}\Microsoft\Windows\CurrentVersion\Uninstall", "MuMu", "InstallLocation")
    return next((p for p in found if (p / "nx_main" / "adb.exe").exists()), None)


def find_adb():
    """adb.exe của giả lập, giả lập không có thì dùng bản kèm trong tệp tải về."""
    for find in find_ld, lambda: (mumu := find_mumu()) and mumu / "nx_main", lambda: HERE / "adb":
        if (folder := find()) and (folder / "adb.exe").exists():
            return str(folder / "adb.exe")
    raise DeviceError(why_none([]))


def asleep(seen):
    """LDPlayer đang mở mà không có trong các máy ADB thấy: chưa bật Debug ADB, hoặc còn đang khởi động. Bấm Bắt đầu thì set_up_ld lo."""
    return not TRUNG and all(mumu_index(s) is not None for s in seen) and bool(running("dnplayer.exe"))


def why_none(seen):
    """Không có giả lập nào dùng được thì nói vì sao và phải làm gì. seen là các máy ADB thấy."""
    if asleep(seen):
        return "LDPlayer đang mở nhưng chưa bật Debug ADB. Bấm Bắt đầu là tool tự bật giúp."
    if seen:
        return f"Giả lập đang mở chưa có game bản {'Trung' if TRUNG else 'Việt'}. Mở đúng giả lập có game đó rồi bấm Bắt đầu lại."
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


def ld_names(index):
    """Các địa chỉ ADB của máy LDPlayer số index."""
    return f"emulator-{5554 + 2 * index}", f"127.0.0.1:{5555 + 2 * index}", f"127.0.0.2:{5555 + 2 * index}"


REOPENING = 180   # giây, LDPlayer sập thì chờ nó mở lại chừng này rồi mới mở lần nữa
LD_PORTS = range(5555, 5563, 2)   # tìm 4 máy LDPlayer đầu
LD_ALL = {name for index in range(len(LD_PORTS)) for name in ld_names(index)}


def _open(port, host="127.0.0.1"):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def _listening(ports, host="127.0.0.1"):
    """Những cổng đang có chương trình nghe, hỏi cùng lúc cho nhanh."""
    with ThreadPoolExecutor() as pool:
        return [port for port, on in zip(ports, pool.map(lambda port: _open(port, host), ports)) if on]


def ldconsole(folder, *args):
    out = subprocess.run([folder / "ldconsole.exe", *args], capture_output=True, timeout=30, creationflags=NO_WINDOW)
    return out.stdout.decode("utf-8", "replace")


def ld_machines(folder):
    """Các máy LDPlayer: {số thứ tự: (Android chạy chưa, mã tiến trình, rộng, cao)}, máy đang tắt thì mã tiến trình là -1."""
    rows = [line.split(",") for line in ldconsole(folder, "list2").splitlines()]
    return {int(r[0]): (r[-6] == "1", int(r[-5]), int(r[-3]), int(r[-2])) for r in rows if len(r) > 9}


def set_up_ld(serial, say, halted):
    """LDPlayer mới cài thì chưa bật Debug ADB, màn hình cũng chưa đúng cỡ: tự chỉnh rồi mở lại, người dùng khỏi phải vào Cài Đặt.

    serial là địa chỉ ADB của máy, None nếu ADB chưa thấy máy nào. Trả về địa chỉ dùng được, None nếu LDPlayer không mở hay người dùng bấm Dừng.
    """
    folder, on = find_ld(), {}
    with suppress(OSError, ValueError, subprocess.TimeoutExpired):   # bản LDPlayer lạ thì không hỏi được, ADB thấy máy là cứ chơi
        on = {i: m for i, m in ld_machines(folder).items() if m[1] > 0} if folder else {}
    index = next((i for i in on if serial in (None, *ld_names(i))), None)
    if index is None:
        if not serial and asleep([]):
            raise DeviceError(BY_HAND)
        return serial   # đang chơi trên MuMu
    homes = folder / "vms", *installed(r"Software\XuanZhi", folder.name, "DataDir")
    file = next((f for f in (home / "config" / f"leidian{index}.config" for home in homes) if f.exists()), None)

    def settings():
        return json.loads(file.read_text("utf-8-sig"))

    def machine():
        with suppress(OSError, ValueError, subprocess.TimeoutExpired):   # đang bận thì lát hỏi lại
            return ld_machines(folder)[index]
        return False, 0, 0, 0

    def seen():
        with suppress(DeviceError, OSError, subprocess.TimeoutExpired):
            return next((s for s in Device.list() if s in ld_names(index)), None)

    def fits(m):
        return {*m[2:]} == {1600, 900}

    def up():
        with suppress(DeviceError):   # đang khởi động thì chưa trả lời được
            return (at := seen()) and fits(machine()) and Device(at).front() and at

    def off():
        return machine()[1] < 0 and (len(on) > 1 or not running(*LD_VM))

    def wait(seconds, done, stop=halted):
        end = time.time() + seconds
        while not (ok := done()) and time.time() < end and not stop():
            time.sleep(1.5)
        return ok

    good, patience = fits(on[index]), 0
    with suppress(OSError, ValueError, AttributeError):
        if good and settings().get("basicSettings.adbDebug"):   # bật Debug ADB rồi mà chưa thấy: có khi LDPlayer chỉ đang khởi động
            patience = 15 if on[index][0] else 90
    at = wait(patience, seen)
    if halted() or good and at:
        if at and Device(at).fit() < 0:   # vừa mở thì ADB thấy trước, Android lên sau
            say("LDPlayer đang khởi động, tool chờ nó lên.")
            wait(90, lambda: Device(at).fit() >= 0)
        return at
    if not file:
        raise DeviceError(BY_HAND)
    say(f"LDPlayer {'chưa cho tool nối vào' if good else 'chưa để màn hình 1600 x 900'}. Tool tự chỉnh rồi mở lại LDPlayer và game, chừng 1 phút.")
    for turn in range(2):   # có khi LDPlayer lên mà quên mở cổng ADB, mở lại lần nữa là được
        if turn:
            say("LDPlayer lên rồi mà chưa nối được, tool mở lại lần nữa.")
        ldconsole(folder, "quit", "--index", str(index))
        if not wait(40, off, lambda: False):   # chưa tắt hẳn mà ghi thì LDPlayer ghi đè mất, chưa tắt hẳn mà mở lại thì nó không mở cổng ADB
            break
        time.sleep(2)
        saved = False
        with suppress(OSError, ValueError):
            tmp = file.with_suffix(".tmp")
            tmp.write_text(json.dumps(settings() | LD_SETTINGS, ensure_ascii=False, indent=4), "utf-8")
            tmp.replace(file)
            saved = True
        ldconsole(folder, "launchex", "--index", str(index), "--packagename", GAME)   # bấm Dừng giữa chừng thì cũng mở lại cho người dùng
        if not saved:
            break
        wait(150, lambda: machine()[0])
        if wait(45, seen) or halted():   # thấy cổng rồi thì chỉ còn chờ Android lên hẳn
            if (at := wait(120, up)) or halted():
                return at or None
            break
    raise DeviceError(BY_HAND)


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

    def __init__(self, folder, serial):
        index = ld_index(serial)
        _, pid, width, height = ld_machines(folder)[index]
        if pid < 0:
            raise DeviceError("LDPlayer đang tắt.")
        self.size, self.turn = (height, width), None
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

    def match(self, real, turn):
        """Dò cách xoay để ảnh chụp thẳng giống ảnh real của Android, vì mỗi đời LDPlayer một khác. turn là góc Android báo, thử trước."""
        ways = [(size, way) for size in (self.size, self.size[::-1]) for way in (self.TURN.get(turn), None, *self.TURN.values())]
        for self.size, self.turn in ways:
            img = self.shot()
            if img is not None and img.shape == real.shape and gap(img, real) < ALIKE:
                return self.size, self.turn


ALIKE = 12   # hai ảnh cùng một màn lệch chưa tới chừng này, kể cả khi hình đang động; lộn ngược thì lệch từ 24 (đo trên 90 ảnh thật)


def gap(a, b):
    """Hai ảnh lệch nhau bao nhiêu, tính trên ảnh thu nhỏ."""
    a, b = (cv2.resize(img, None, fx=0.05, fy=0.05, interpolation=cv2.INTER_AREA) for img in (a, b))
    return cv2.absdiff(a, b).mean()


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

    def touch(self, x, y):
        """Chạm thẳng vào màn hình: game nhận sau một phần nghìn giây, lúc nào cũng như nhau. Lệnh ADB mất gần một phần mười giây
        mà máy bận thì còn lâu hơn. Trả về True nếu MuMu nhận."""
        dll, link = self.links.get(self.index, (None, 0))
        if not link or not hasattr(dll, "nemu_input_event_touch_down") or dll.nemu_input_event_touch_down(link, 0, x, y):
            return False
        time.sleep(0.02)   # nhấc tay ngay lập tức thì có khi game không kịp thấy
        return dll.nemu_input_event_touch_up(link, 0) == 0


class Done:
    """Cú bấm đã xong rồi, dùng như lệnh ADB đang chạy."""

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0


class Device:
    def __init__(self, serial, adb=None):
        self.serial = serial
        self.adb = adb or find_adb()
        self.grabber, self.recheck = None, 0
        self.upright = None, False   # nối với MuMu lần nào, lần đó màn hình của nó có để dọc sẵn không
        self.views, self.tried = {}, 0   # cách xoay ảnh chụp thẳng đã dò được; dò hụt mấy lần rồi
        self.head = 0   # đầu tệp ảnh thô của máy này dài mấy byte, 0 là chưa biết, None là máy không cắt được ảnh
        self.last, self.moved, self.calm = None, 0, 5   # ảnh chụp thẳng vừa rồi, lần cuối nó đổi, đứng im mấy giây thì phải ngờ
        self.home, self.alive, self.revived = None, 0, 0   # thư mục LDPlayer đang chơi, lần cuối nó còn trả lời, lần cuối tool mở lại vì nó sập

    @staticmethod
    def list(adb=None):
        """Địa chỉ ADB của các giả lập đang mở, mỗi máy một địa chỉ."""
        adb = adb or find_adb()

        def call(*args):
            with suppress(subprocess.TimeoutExpired):   # máy đang đơ thì coi như không trả lời
                return subprocess.run([adb, *args], capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW).stdout
            return ""

        def ready():
            # Chỉ lấy giả lập trên máy này. Điện thoại cắm dây hay nối qua wifi cũng hiện ở đây, tool không đụng tới.
            return re.findall(r"^(emulator-\d+|127\.0\.0\.\d+:\d+)\tdevice$", call("devices"), re.M)

        mumu = _listening(range(MUMU_PORT, MUMU_PORT + 4 * 32, 32)) if find_mumu() else []
        for port in mumu:   # MuMu không tự hiện, phải gọi nối
            call("connect", f"127.0.0.1:{port}")
        found = ready()
        # LDPlayer thì adb chỉ tự dò lúc adb vừa chạy và trong một phút sau khi mất nối, mở trễ hơn cũng phải gọi.
        # MuMu nghe cả ở 127.0.0.1:5555 là chỗ của LDPlayer, nên emulator-5554 lúc là LDPlayer, lúc lại là MuMu.
        # LDPlayer nghe ở mọi địa chỉ, gọi nó qua 127.0.0.2 thì không lẫn được.
        if len(running("dnplayer.exe")) > (0 if mumu else sum(s in LD_ALL for s in found)):
            near = set() if mumu else {f"127.0.0.1:{port}" for port in _listening(LD_PORTS)}   # phòng khi có bản LDPlayer chỉ nghe ở 127.0.0.1
            sure = {f"127.0.0.2:{port}" for port in _listening(LD_PORTS, "127.0.0.2")} or near
            for serial in sure - {*found}:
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
            boot = call("-s", serial, "shell", "cat /proc/sys/kernel/random/boot_id")
            boots.setdefault(boot or serial, serial)   # hỏi không ra thì cứ coi là máy riêng
        return [*boots.values()]

    def _run(self, *args, timeout=20):
        try:
            r = subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True,
                               timeout=timeout, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise DeviceError("Giả lập không phản hồi.")
        if r.returncode == ELSEWHERE:
            raise DeviceError("đang mở app khác, không phải game.")
        if r.returncode != 0:
            error = r.stderr.decode("utf-8", "replace").strip()
            if "not found" in error or "offline" in error:   # giả lập vừa tắt hay mở lại: nối lại để lần sau gọi được
                with suppress(OSError):
                    same = ld_names(ld_index(self.serial)) if mumu_index(self.serial) is None else ()   # LDPlayer mở lại có khi mang địa chỉ khác
                    self.serial = next((s for s in Device.list(self.adb) if s in same), self.serial)
                error = self._fell() or error
            raise DeviceError(error or f"giả lập không làm được lệnh {' '.join(args)[:90]}")
        self.alive = time.time()
        return r.stdout

    def _fell(self):
        """LDPlayer tự sập thì mở lại nó cùng với game, trả về lời báo. Người dùng tự tắt thì thôi: chỉ lúc sập LDPlayer mới để lại tệp ghi lỗi."""
        if self.home and time.time() > self.revived + REOPENING and mumu_index(self.serial) is None:
            with suppress(OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                index = ld_index(self.serial)
                if any(f.stat().st_mtime > self.alive - 20 for f in (self.home / "log").glob("*crash*.txt")) and ld_machines(self.home)[index][1] < 0:
                    ldconsole(self.home, "launchex", "--index", str(index), "--packagename", GAME)
                    self.revived = time.time()
        return "LDPlayer tự sập, tool đang mở nó lên lại, chừng 1 phút." if time.time() < self.revived + REOPENING else None

    def _grab(self):
        """Ảnh chụp thẳng từ giả lập, None nếu máy này không dùng được cách đó."""
        try:
            if time.time() > self.recheck:   # LDPlayer mở lại hoặc màn hình xoay thì 10 giây sau biết
                self.grabber, self.recheck = None, time.time() + 10
                index = mumu_index(self.serial)
                if index is not None:
                    self.grabber = MumuGrabber(find_mumu(), index)
                    return self.grabber.shot()
                self.home = find_ld() if running("dnplayer.exe") else self.home
                grabber, turn = Grabber(self.home, self.serial), self._turned()
                view = self.views.get((grabber.at, turn), "chưa dò")
                if view == "chưa dò":
                    real = self._screencap()
                    if gap(real, cv2.rotate(real, cv2.ROTATE_180)) < 2 * ALIKE:   # màn trơn thì xoay kiểu nào cũng giống: lần chụp sau dò
                        self.recheck = 0
                        return real
                    view, self.tried = grabber.match(real, turn), self.tried + 1
                    if not view and self.tried < 30:   # game vừa đổi màn giữa hai lần chụp
                        self.recheck = 0
                        return real
                    if turn is not None:   # không biết hướng xoay thì 10 giây sau dò lại
                        self.views[grabber.at, turn] = view
                if view:
                    (grabber.size, grabber.turn), self.grabber, self.tried = view, grabber, 0
            return self.grabber and self.grabber.shot()
        except (DeviceError, OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
            return None

    def _turned(self):
        """Android báo màn hình đang xoay mấy độ, None nếu không hỏi được. Android 14 (LDPlayer 14) và Android 9 (LDPlayer 9) ghi ở hai chỗ."""
        with suppress(DeviceError, TypeError):
            out = self._run("shell", "dumpsys window displays | grep -m1 mCurrentRotation || dumpsys display | grep -m1 mCurrentOrientation")
            turn = int(re.search(rb"=\D*(\d+)", out)[1])
            return turn if turn > 3 else turn * 90

    @cached_property
    def bends(self):
        """Có lệnh motionevent để kéo theo đường gấp khúc không. LDPlayer 9 thì chưa có."""
        return b"motionevent" in self._run("shell", "input 2>&1; true")

    def screenshot(self):
        img = self._grab()
        return self._screencap() if img is None or self._frozen(img) else img

    def rows(self, img, part):
        """Ảnh img với mấy hàng part vừa chụp lại, để canh thứ chạy nhanh. Máy chụp thẳng được thì chụp cả màn,
        không thì chỉ lấy đúng mấy hàng đó, nhanh gấp ba."""
        self.recheck = max(self.recheck, time.time() + 1)   # đang canh thì khoan dò lại cách chụp, kẻo khựng
        fresh = self._grab()
        if fresh is not None and not self._frozen(fresh):
            return fresh
        if self.head:
            wide, count = 4 * img.shape[1], part.stop - part.start
            data = self._run("exec-out", f"screencap | tail -c +{self.head + part.start * wide + 1} | head -c {count * wide}")
            if len(data) == count * wide:
                fresh = img.copy()
                fresh[part] = cv2.cvtColor(np.frombuffer(data, np.uint8).reshape(count, -1, 4), cv2.COLOR_RGBA2BGR)
                return fresh
            self.head = None
        return self._screencap()

    def _frozen(self, img):
        """Ảnh chụp thẳng đứng im dù game vẫn chạy: có thể vì cửa sổ giả lập bị thu nhỏ nên thôi vẽ. Khi đó chụp bằng lệnh của Android.
        Hình trong game gần như lúc nào cũng động, nên im lâu mới so một lần, mỗi lần thấy không sao thì chờ lâu gấp đôi."""
        now = time.time()
        if not self.grabber:   # ảnh này là của Android
            return False
        if self.last is None or not np.array_equal(img, self.last):
            self.last, self.moved, self.calm = img, now, 5
        elif now - self.moved > self.calm:
            self.moved, self.calm = now, min(300, 2 * self.calm)
            real, again = self._screencap(), self.grabber.shot()
            if again is not None and np.array_equal(again, img) and (img.shape != real.shape or gap(img, real) > ALIKE):
                self.grabber, self.recheck, self.moved = None, now + 60, 0   # phút sau thử lại mà vẫn ra ảnh cũ này thì biết ngay
                return True
        return False

    def _screencap(self):
        # Ảnh thô nén nhẹ nhanh gần gấp đôi PNG: 16 byte đầu (Android cũ thì 12) là rộng, cao, kiểu màu (1 = RGBA), rồi tới điểm ảnh.
        try:
            data = zlib.decompress(self._run("exec-out", "screencap | gzip -1"), 31)
        except zlib.error:
            data = b""
        if data and len(data) > 16:
            w, h, kind = (int(v) for v in np.frombuffer(data[:12], np.uint32))
            head = len(data) - w * h * 4
            if kind == 1 and head in (12, 16):
                self.head = None if self.head is None else head
                return cv2.cvtColor(np.frombuffer(data, np.uint8, offset=head).reshape(h, w, 4), cv2.COLOR_RGBA2BGR)
        data = self._run("exec-out", "screencap", "-p")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if img is None:
            raise DeviceError("Không chụp được màn hình.")
        return img

    def swipe(self, x1, y1, x2, y2, ms=700):
        self.shell(["input swipe " + " ".join(str(int(v)) for v in (x1, y1, x2, y2, ms))])

    def shell(self, steps):
        """Chạy nhiều thao tác trong một lệnh cho nhanh, chỉ khi game đang mở trước màn hình."""
        self._run("shell", "; ".join([ONLY_GAME, *steps]), timeout=20 + len(steps))   # LDPlayer 9 mất 0,2 giây một lệnh, máy yếu còn lâu hơn

    def front(self):
        """Tên gói của app đang mở trên màn hình, None nếu chưa rõ."""
        m = re.search(r"mCurrentFocus=.* ([\w.]+)/", self._run("shell", "dumpsys window | grep mCurrentFocus").decode("utf-8", "replace"))
        return m and m[1]

    def fit(self):
        """Giả lập này hợp với bản game đang chơi tới đâu: 2 là đang mở game đó, 1 là có cài mà chưa mở, 0 là đừng chọn,
        -1 là đang khởi động nên chưa trả lời được."""
        try:
            front = self.front()
            if front == GAME:
                return 2
            if front == OTHER or TRUNG and mumu_index(self.serial) is None:   # đang chơi bản kia; bản Trung mở trên LDPlayer là sập
                return 0
            return int(GAME in self._run("shell", "pm", "list", "packages", GAME).decode("utf-8", "replace"))
        except DeviceError:
            return -1

    def open(self, package):
        """Mở app. Trả về True nếu app vẫn đang chạy ngầm, chỉ bị đẩy ra ngoài."""
        out = self._run("shell", f'pidof {package}; am start -n "$(cmd package resolve-activity --brief {package} | tail -n 1)"')
        return out[:1].isdigit()

    def close(self, package):
        self._run("shell", "am", "force-stop", package)

    def tap(self, x, y):
        x, y = beside(x, y)
        self.shell([f"input tap {int(x)} {int(y)}"])

    def _direct(self):
        """MuMu chạm thẳng được không. Nó để nằm ngang rồi game tự xoay dọc thì chỗ chạm có thể lệch, nên cứ bấm qua ADB."""
        link = isinstance(self.grabber, MumuGrabber) and self.grabber.links.get(self.grabber.index)
        if link and self.upright[0] != link:   # hỏi một lần lúc thả cần, lần đó chưa phải canh giờ
            self.upright = link, self._turned() == 0
        return link and self.upright[1]

    def hit(self, x, y):
        """Bấm ngay, khỏi hỏi app nào đang mở: lúc canh kéo cá, trễ một chút là trượt, mà ảnh vừa nhìn đã cho biết đang ở trong game.
        Không chờ lệnh chạy xong, vì Android 9 mất 0,2 đến 0,4 giây một cú bấm: trả về lệnh đang chạy. MuMu thì chạm thẳng, khỏi qua ADB."""
        x, y = beside(x, y)
        if self._direct() and self.grabber.touch(int(x), int(y)):
            return Done()
        return subprocess.Popen([self.adb, "-s", self.serial, "shell", "input", "tap", str(int(x)), str(int(y))], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
