"""Chạy tool ngay trên điện thoại Android. App gọi run() và stop() ở cuối tệp này, mọi thứ khác là chung với bản máy tính.

hands là dịch vụ Trợ năng của app (Hands.kt), nó làm thay cho ADB:
  shot(live)       : ảnh RGBA: data, wide, tall, stride (một hàng dài mấy byte), screen (bề ngang thật của màn hình, vì ảnh có khi đã thu nhỏ);
                     live là lấy từ luồng quay màn hình cho nhanh, người dùng không cho quay thì vẫn là chụp
  touch(nét)       : vẽ các nét lên màn hình, trả về vật có over() và rest(mili giây)
  think(tên, số, cỡ): chạy một mô hình đọc chữ
  threads(số)      : từ giờ đọc chữ bằng chừng này luồng
  calling()        : đang có cuộc gọi
  scene()          : dòng đầu là rộng, cao của màn hình, mỗi dòng sau là một cửa sổ đang mở, cái trên cùng trước: số hiệu, loại, trái, trên, phải, dưới
  owner(số hiệu)   : cửa sổ đó của app nào, None nếu Android không nói
  fresh()          : bắt Android đếm lại các cửa sổ, đừng đưa cái nó nhớ sẵn
  home(), open(gói), close(gói), notch(), letters()
  say(chữ), done(chữ) : một dòng nhật ký; kết quả của cả lần chạy
"""
import json
import re
import time

import cv2
import numpy as np

from .ban import GAME
from .device import DeviceError, beside
from .learn import Paused
from .long import TALL, WIDE, Long, bare, notch
from .ocr import Ocr
from .tools import TOOLS
from .vision import Reader

TAP, GAP, BEND = 40, 30, 260   # mili giây: một cú bấm, nghỉ giữa hai nét, ít nhất cho một đường gấp khúc
MOST = 18                      # Android cho mỗi lượt nhiều nhất 20 nét
PATIENCE = {"home": 15, "bang": 60}   # ra màn hình chính của máy hay bị bảng gì đó đè lên game quá chừng này giây thì tool đưa game lên lại
EDGE = 6                       # đừng chạm sát mép màn hình hơn thế, kẻo thành cử chỉ của Android
WALL, WHOLE = 0.25, 0.9        # cửa sổ chiếm chưa tới một phần tư màn hình là bong bóng chat hay thứ gì nhỏ nổi trên game; hơn chín phần mười là cả một app
NUDGE = 40                     # nút bị bong bóng che thì nhích ra tối đa chừng này điểm (ảnh rộng 900), xa hơn là trượt nút
ASKING = {"com.google.android.gms", "com.android.permissioncontroller", "com.google.android.permissioncontroller", "com.lbe.security.miui"}   # app của máy chỉ hiện ra để hỏi, có khi chiếm cả màn hình
NAMES = {"com.facebook.orca": "Messenger", "com.facebook.katana": "Facebook", "com.zing.zalo": "Zalo", "com.google.android.youtube": "YouTube",
         "com.android.systemui": "thanh thông báo hoặc màn hình khóa", "com.android.settings": "Cài đặt", "vn.coctool": "COC Tool"}


class Press:
    """Cú bấm đang chạy, dùng như lệnh ADB đang chạy bên máy tính."""

    def __init__(self, touch):
        self.touch = touch

    def poll(self):
        return 0 if self.touch.over() else None

    def wait(self, seconds):
        self.touch.rest(int(1000 * seconds))


class Phone:
    bends = True

    def __init__(self, hands, fold=True, live=False):
        self.hands, self.fold, self.live = hands, fold, live
        self.long, self.k, self.size = Long(), 1, (TALL, WIDE)   # k: một điểm của ảnh rộng 900 là mấy điểm của màn hình thật; size: cao, rộng thật
        self.zoom = 1          # một điểm của ảnh nhận được là mấy điểm của màn hình thật
        self.wide = 0          # máy gập, máy tính bảng ngang hơn 9:16: bỏ mỗi bên chừng này điểm
        self.stopped, self.job = False, None
        self.left = None       # ra khỏi game từ lúc nào
        self.lost = 0          # mấy lần liền đưa game lên trước mà không được
        self.owners = {}       # số hiệu cửa sổ: tên gói
        self.bubbles = []      # chỗ của các thứ nhỏ nổi trên game: (trái, trên, phải, dưới), điểm của màn hình thật
        self.kept = -9, None   # ảnh vừa chụp để xem game có bị che không: (lúc nào, ảnh)
        self.looks, self.looking = 0, 0   # đã nhìn mấy lần, tổng cộng mất mấy giây
        self.bar = None        # nút nổi kéo đi được (bubble.py), None nếu không gắn được

    def stop(self):
        self.stopped = True
        if self.job:
            self.job.stop()

    # ---- nhìn ----
    def busy(self):
        """Người dùng đang bận dùng điện thoại: lời báo, None nếu đang ở trong game."""
        if self.bar and self.bar.taken():
            return "Bạn đang dùng nút nổi, tool đứng chờ."
        if self.hands.calling():
            return "Đang có cuộc gọi, tool đứng chờ."
        name, place = self.scene()
        if place and (label := self.label()) == "sáng":
            place = None
        elif place == "bang" and not label and name not in ASKING:   # bảng của app khác, mà phía dưới cũng không phải game
            place = "app"
        if place not in PATIENCE:
            self.left = None
            return f"Bạn đang mở {NAMES.get(name, name)}, tool đứng chờ." if place else None
        self.left = self.left or time.time()   # có khi là game văng, hay máy hiện bảng mà không có ai ở đó, nên không chờ mãi
        if time.time() - self.left < PATIENCE[place]:
            return "Bạn vừa ra khỏi game, lát nữa tool mở lại. Muốn nghỉ thì bấm nút đỏ."

    def scene(self):
        """App đang nằm trên cùng: (tên gói, None nếu đó là game hay không rõ, còn lại là "home", "bang", "app"). Nhớ luôn chỗ các bong bóng.
        Không hỏi cửa sổ nào đang nhận phím: có bong bóng chat thì Android trả lời sai, tắt bong bóng rồi vẫn sai."""
        size, *rows = self.hands.scene().splitlines()
        (wide, tall), self.bubbles = map(int, size.split()), []
        for number, kind, x0, y0, x1, y1 in (map(int, row.split()) for row in rows):
            if kind not in (1, 3):   # bàn phím, thanh nổi của tool
                continue
            share = (x1 - x0) * (y1 - y0) / (wide * tall)
            if share < WALL:
                bar = x1 - x0 > 0.8 * wide and (y1 - y0 < 0.04 * tall or y0 > tall / 2)   # thanh trạng thái, thanh điều hướng của máy
                if not bar and (kind == 3 or self.owner(number) not in (GAME, None)):
                    self.bubbles.append((x0, y0, x1, y1))
            elif name := self.owner(number):
                return name, None if name in (GAME, "android") else "home" if name == self.hands.home() or "launcher" in name else \
                    "bang" if name in ASKING or share < WHOLE else "app"
        return None, None

    def owner(self, number):
        """Cửa sổ số number của app nào. Hỏi Android thì có khi phải chờ app đó trả lời, nên biết rồi thì nhớ."""
        name = self.owners.get(number) or self.hands.owner(number)
        if name:
            self.owners[number] = name
        return name

    def label(self):
        """Android nói có app khác nằm trên: chụp thử xem nhãn 18+ của game. "sáng" là thứ kia trong suốt, cứ chơi tiếp; "mờ" là có bảng đè lên game;
        None là không thấy game đâu."""
        if not 0 <= time.time() - self.kept[0] < 1:
            self.kept = time.time(), self.picture()
        raw = self.kept[1]
        if raw is None or raw.shape[0] <= raw.shape[1]:
            return None
        img = self.small(raw)
        return "sáng" if bare(img) else None if notch(img) is None else "mờ"

    def wait(self):
        begin, told = time.time(), None
        while why := self.busy():
            if self.stopped:   # bấm dừng lúc đang ở app khác: đừng nhìn vào màn hình của app đó
                raise DeviceError("đã dừng.")
            if why != told and time.time() - begin > 3:   # game vừa mở thì app cũ còn ở trước màn hình một chút
                self.hands.say(why)
                told = why
            for _ in range(5 if time.time() - begin < 30 else 15):
                if not self.stopped:
                    time.sleep(0.2)
            self.hands.fresh()
        if told and not self.left and not self.stopped:
            raise Paused

    def picture(self):
        begin = time.perf_counter()
        shot = self.hands.shot(self.live)
        if shot is None:
            return None
        self.looks, self.looking = self.looks + 1, self.looking + time.perf_counter() - begin
        self.zoom = shot.screen / shot.wide
        raw = np.frombuffer(shot.data, np.uint8).reshape(shot.tall, shot.stride)[:, :4 * shot.wide].reshape(shot.tall, shot.wide, 4)
        return self.bar.through(raw, self.zoom) if self.bar else raw

    def raw(self):
        """Màn hình thật, đủ nét."""
        begin = time.time()
        self.wait()
        raw = self.kept[1] if self.kept[0] > begin else self.picture()
        if raw is None:
            raise DeviceError("Không chụp được màn hình.")
        return raw

    def small(self, raw):
        """Thu ảnh về rộng 900."""
        h, w = raw.shape[:2]
        k = min(w / WIDE, h / TALL)   # ngang hơn 9:16 thì game vẽ theo bề cao, dư ra hai bên
        self.size, self.k = (h * self.zoom, w * self.zoom), k * self.zoom
        img = cv2.cvtColor(raw, cv2.COLOR_RGBA2BGR)
        if (size := (round(w / k), round(h / k))) != (w, h):
            img = cv2.resize(img, size, interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_LINEAR)
        self.wide = (img.shape[1] - WIDE) // 2
        return img[:, self.wide:self.wide + WIDE]

    def screenshot(self):
        raw = self.raw()
        if raw.shape[0] < raw.shape[1]:   # màn hình đang xoay ngang: không phải game
            self.long.img = None
            return cv2.cvtColor(raw, cv2.COLOR_RGBA2BGR)
        img = self.small(raw)
        self.long.top = self.long.top or round(self.hands.notch() / self.k)
        return self.long.look(img, self.fold)

    def flat(self):
        return self.long.flat()

    def whole(self, img):
        """Trọn màn hình vừa chụp, để gỡ màn lạ."""
        return img if self.long.img is None or len(self.long.img) <= TALL else self.long.whole()

    def rows(self, img, part):
        """Ảnh img với khúc dưới vừa chụp lại, để canh kéo cá: từ bảng "Kéo cần đi!" trên thanh kéo tới hết nút X. Chỉ thu nhỏ khúc đó cho nhanh."""
        raw = self.raw()
        h, w = raw.shape[:2]
        if (h * self.zoom, w * self.zoom) != self.size:
            return self.screenshot()
        y0, y1 = part.start - 90, 1560
        k = self.k / self.zoom
        a, b = (round((y - TALL) * k) + h for y in (y0, y1))
        piece = cv2.resize(cv2.cvtColor(raw[a:b], cv2.COLOR_RGBA2BGR), (round(w / k), y1 - y0), interpolation=cv2.INTER_LINEAR)
        img = img.copy()
        img[y0:y1] = piece[:, self.wide:self.wide + WIDE]
        return img

    # ---- tay ----
    def real(self, x, y, part=None):
        """Điểm (x, y) của ảnh vừa nhìn nằm ở đâu trên màn hình thật."""
        x, y = self.long.view.real(x, y, part)
        h, w = self.size
        return min(max((x + self.wide) * self.k, EDGE), w - EDGE), min(max(y * self.k, EDGE), h - EDGE)

    def touch(self, strokes, wait=True):
        """strokes: [[lúc bắt đầu, dài bao lâu, x, y, x, y...]], mili giây và điểm của màn hình thật."""
        for stroke in strokes if self.bubbles else ():
            stroke[2:4] = self.dodge(*stroke[2:4])
        return self.draw(strokes, wait)

    def draw(self, strokes, wait=True):
        if self.bar:
            if self.bar.taken():   # cửa sổ nhỏ vừa mở ra: đừng bấm trúng nó
                raise Paused
            self.bar.under(strokes)
        first = strokes[0][0]
        flat = [len(strokes)]
        for start, last, *spots in strokes:
            flat += [round(start - first), round(last), len(spots) // 2, *(round(v) for v in spots)]
        done = self.hands.touch(flat)
        if not wait:
            return Press(done)
        if not done.rest(round(strokes[-1][0] - first + strokes[-1][1] + 3000)):
            raise DeviceError("Android không nhận cú bấm.")   # hay gặp nhất là người dùng đang chạm vào màn hình

    def dodge(self, x, y):
        """Chỗ sắp chạm có bong bóng chat che: nhích ra sát mép nó, phải nhích xa quá thì kéo nó đi chỗ khác. Chạm trúng bong bóng là mở khung chat."""
        h, w = self.size
        for turn in range(12):
            box = next((b for b in self.bubbles if b[0] - 5 < x < b[2] + 5 and b[1] - 5 < y < b[3] + 5), None)
            if not box:
                return x, y
            x0, y0, x1, y1 = box
            spots = [p for p in ((x0 - 9, y), (x1 + 9, y), (x, y0 - 9), (x, y1 + 9)) if 0 < p[0] < w and 0 < p[1] < h]
            near = min(spots, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
            if abs(near[0] - x) + abs(near[1] - y) <= NUDGE * self.k:
                x, y = near
            elif x1 - x0 < 0.8 * w and turn < 4:   # sang mép trái, ngang chỗ game không có nút nào
                to = h * (0.33 if abs(y0 + y1 - 0.66 * h) > 0.2 * h else 0.5)
                self.draw([[0, 600, (x0 + x1) / 2, (y0 + y1) / 2, max((x1 - x0) / 2, 2 * EDGE), to]])
                time.sleep(1)
                self.scene()
            else:   # thông báo mới hiện ở mép trên thì vài giây là hết
                time.sleep(1)
                self.scene()
        raise DeviceError("có bong bóng chat hay thông báo che mất nút cần bấm.")

    def shell(self, steps):
        """Làm liền mấy thao tác viết theo lệnh input của Android, chỉ khi game đang mở trước màn hình."""
        if self.stopped:
            raise DeviceError("đã dừng.")
        self.wait()
        if self.front() not in (GAME, None):
            self.hands.open(GAME)
            self.lost += 1
            raise DeviceError("game không nằm trước màn hình, tool vừa mở lại." if self.lost < 4 else
                              "máy không cho tool mở lại game. Mở COC Tool, bấm Xem lại các quyền rồi bật cho đủ.")   # Xiaomi chặn app chạy nền mở app khác
        self.lost = 0
        now, strokes = 0, []
        for step in steps:
            what, *rest = step.replace("input ", "").split()
            spots = [float(v) for v in rest if re.fullmatch(r"-?[\d.]+", v)]
            if what == "sleep":
                now += 1000 * spots[0]
            elif rest[0] == "MOVE":
                strokes[-1] += self.real(*spots)
            elif rest[0] == "UP":
                strokes[-1] += self.real(*spots)
                strokes[-1][1] = max(BEND, now - strokes[-1][0])
                now = strokes[-1][0] + strokes[-1][1] + GAP
            else:   # tap, swipe, motionevent DOWN
                last = spots[4] if what == "swipe" else TAP
                strokes.append([now, last, *(v for i in range(0, 4 if what == "swipe" else 2, 2) for v in self.real(*spots[i:i + 2]))])
                now += last + GAP if what != "motionevent" else 0
        begin = time.time()
        for i in range(0, len(strokes), MOST):
            part = strokes[i:i + MOST]
            time.sleep(max(0, begin + part[0][0] / 1000 - time.time()))
            self.touch(part)
        time.sleep(max(0, begin + now / 1000 - time.time()))

    def press(self, x, y, wait, view=None):
        """Bấm điểm (x, y) của ảnh vừa nhìn, tránh nhãn 18+. Điểm lấy từ flat() thì kèm view của nó."""
        x, y = (view or self.long.view).real(x, y)
        x, y = beside(x, y - self.long.top)
        x, y = (x + self.wide) * self.k, (y + self.long.top) * self.k
        h, w = self.size
        return self.touch([[0, TAP, min(max(x, EDGE), w - EDGE), min(max(y, EDGE), h - EDGE)]], wait)

    def tap(self, x, y, view=None):
        self.shell([])
        self.press(x, y, True, view)

    def hit(self, x, y, view=None):
        """Bấm ngay, khỏi hỏi app nào đang mở, không chờ bấm xong."""
        return self.press(x, y, False, view)

    def swipe(self, x1, y1, x2, y2, ms=700):
        """Kéo hay cuộn trong một khúc của màn hình: hai đầu đổi chỗ như nhau."""
        self.shell([])
        part = self.long.view.part(x1, y1)
        self.touch([[0, ms, *self.real(x1, y1, part), *self.real(x2, y2, part)]])

    # ---- app ----
    def front(self):
        """Tên gói của app đang mở trên màn hình, None nếu chưa rõ. Bảng hỏi của Android ("android") hiện đè lên game thì vẫn là đang ở trong game."""
        name, place = self.scene()
        return GAME if place and self.label() == "sáng" else None if name == "android" else name

    def open(self, package):
        """Mở game. Không biết được nó có còn chạy ngầm không, nên coi như mở lại từ đầu."""
        self.hands.open(package)
        return False

    def close(self, package):
        self.hands.close(package)
        self.left = 1   # tự mình tắt game thì khỏi chờ


def model(hands, name):
    """Hàm chạy một mô hình đọc chữ qua thư viện của Android."""
    def run(batch):
        heat = hands.think(name, batch.tobytes(), list(batch.shape))
        return np.frombuffer(heat.data, np.float32).reshape(list(heat.shape))
    return run


def quickest(hands, ocr):
    """Chọn số luồng đọc chữ nhanh nhất trên máy này: máy có nhân nhanh lẫn nhân chậm mà chia việc cho cả nhân chậm thì phải đứng chờ nó."""
    line, took = np.zeros((48, 192, 3), np.uint8), {}
    for count in (4, 2):
        hands.threads(count)
        for _ in range(5):   # lượt đầu còn nạp mô hình, nên lấy lượt nhanh nhất
            begin = time.perf_counter()
            ocr.read([line])
            took[count] = min(took.get(count, 99), time.perf_counter() - begin)
    best = min(took, key=took.get)
    hands.threads(best)
    return best, took[best]


def bubble(hands):
    """Gắn phần kéo đi được và cửa sổ nhỏ vào nút nổi của app. Không gắn được thì nút vẫn dùng như cũ."""
    try:
        from .bubble import attach
        return attach(hands)
    except ImportError:   # máy tính không có nút nổi
        return None
    except Exception as e:
        hands.say(f"Không mở được cửa sổ nhỏ cho nút nổi: {e}")


reader, now, speed = None, None, ""   # máy đọc chữ nạp một lần dùng mãi; điện thoại đang được bấm; máy này đọc chữ nhanh chừng nào


def run(hands, name, values):
    """Chạy tool tên name tới khi xong, người dùng chọn tool khác trong cửa sổ nhỏ thì chạy tiếp tool đó.
    values là các ô cài đặt, viết kiểu JSON. App lo để mỗi lúc chỉ một tool chạy."""
    bar = bubble(hands)
    while name:
        play(hands, bar, name, values)
        name, values = bar.turn() if bar else (None, None)


def play(hands, bar, name, values):
    global reader, now, speed
    now = phone = Phone(hands, fold=name != "Tìm cổ vật", live=True)   # màn cổ vật thì tool tự tìm chữ, khỏi ghép
    phone.bar = bar
    if bar:
        bar.phone = phone
    try:
        if phone.front() != GAME:
            phone.open(GAME)
        if not reader:
            ocr = Ocr(model(hands, "det"), model(hands, "rec"), hands.letters().splitlines())
            count, took = quickest(hands, ocr)
            reader, speed = Reader(ocr), f"đọc một dòng chữ mất {1000 * took:.0f} mili giây, dùng {count} luồng"
        tool = next(t for t in TOOLS if t.name == name)
        phone.job = job = tool.make(phone, reader, hands.say, tool.usual() | json.loads(values))   # vừa vá xong mà app còn đưa danh sách ô cũ thì ô mới lấy số có sẵn
        if getattr(job, "escape", None):
            job.escape.whole, job.escape.seat = phone.whole, phone.long.seat
        if phone.stopped:   # bấm dừng lúc còn đang nạp
            hands.say("Đã dừng.")
        else:
            job.run()
            hands.say(f"Tốc độ của máy: nhìn màn hình mất {1000 * phone.looking / max(1, phone.looks):.0f} mili giây một lần, {speed}.")
            hands.done(job.summary())
    except Exception as e:
        hands.say(f"Lỗi: {e}")
        hands.done(f"Bị lỗi: {e}")


def stop():
    if now:
        if now.bar:
            now.bar.next = None   # dừng hẳn, thôi đổi tool
        now.stop()
