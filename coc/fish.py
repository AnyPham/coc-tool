"""Câu cá ở sự kiện Cuộc Thi Câu Cá: nhìn xem đang ở khúc nào rồi làm đúng một việc của khúc đó.

Nút tròn ở dưới màn hình cho biết đang ở khúc nào: xanh lá là thả cần được, xám là đang chờ, tím là cá cắn.
Cá cắn mà không bấm thì game tự kéo. Cá hiếm hiện thêm một thanh có vùng vàng và con trượt chạy qua chạy lại:
bấm lúc con trượt ở trong vùng vàng, mỗi lần trúng thì vùng vàng đổi chỗ và hẹp dần. Bấm trượt bị trừ 2 giây,
hết 30 giây là mất cá. Con cá đã được định sẵn từ lúc thả cần: kéo trúng hết là lấy đủ, không làm nó nặng thêm được.
Hệ số nhân chỉ nhân xu bạc nên để x1 là được bốc nhiều cá nhất, dễ ra con nặng nhất.
"""
import difflib
import re
import time
from collections import Counter

import cv2
import numpy as np

from .ban import keys
from .climb import CLOSE, GAME, SIZE, system_notice
from .engine import Stop, green_button
from .learn import CROSS, GO_ON, Escape
from .vision import Word, find, plain

TITLE = "Thi Câu Cá|Fishing Contest"
CAST, TIMES, GIFT = (452, 1315), (611, 1239), (804, 1375)   # nút tròn, hệ số nhân, ô Phần thưởng
RODS, BUBBLE = (slice(1413, 1465), slice(340, 530)), (slice(1212, 1264), slice(574, 650))   # chỗ ghi số cần, hệ số nhân
CALM, ASIDE = (450, 1000), (25, 1000)     # chạm để đóng màn kết quả; bảng lạ thì chạm sát mép, tránh trúng nút mua
PINBALL, BACK = (807, 1500), (70, 1507)   # nút sang màn Pinball, mũi tên ở màn xếp đội hình
LEFT, RIGHT = 258, 673      # con trượt chạy qua chạy lại giữa hai chỗ này
SPEED = 296                 # điểm ảnh mỗi giây
LAG = 0.09                  # từ lúc bấm tới lúc thấy kết quả, tool tự đo lại trong lúc câu
AIM = 0.2                   # nhắm sớm hơn chính giữa bao nhiêu phần của vùng vàng
STUCK, LOST = 60, 240       # quá chừng này giây một khúc không đổi, hoặc không thấy màn câu cá, là kẹt
AGAIN = 4                   # mở lại game liền mấy lần mà chưa câu thêm được con nào thì thôi
RECORDS = {"máy chủ": ("maychu", "server"), "cá nhân": ("canhan", "personal"), "đội": ("doi", "team")}
RECORDS = {kind: (*words, *keys(kind)) for kind, words in RECORDS.items()}
FISH = ["Cá Bốc Mùi", "Cá Đao", "Cá Ngừ Xanh", "Cá Mập Búa", "Cá Sư Tử", "Cá Heo", "Cá Đuối Đỏ", "Cá Mập Giày", "Cá Mập Voi",
        "Cá Hố", "Bạch Tuộc", "Tôm Trắng", "Cá Sú Mì", "Cá Hề", "Cá Tầm", "Cá Dẹt", "Cá Thu", "Cá Piranha", "Cá Thù Lù",
        "Cá Pixel", "Cá Kinh Ngạc", "Cá Bảy Màu", "Cá Mỏ Dài", "Cá Trích Hộp", "Cá Chép", "Cá Chó", "Cá Vàng", "Cá Rô Phi",
        "Sò", "Cá Mòi", "Cá Tráp", "Mực", "Cá Khế", "Cá Vược"]   # để ghi nhật ký cho đủ dấu, cá khác thì ghi như máy đọc được

_y, _x = np.mgrid[-150:150:3, -150:150:3]   # nhìn thưa 3 điểm một cho nhẹ máy
_far = np.hypot(_x, _y)
RING, RIM = (_far > 84) & (_far < 108), (_far > 122) & (_far < 140)   # vòng màu và viền đen của nút tròn
AROUND = slice(CAST[1] - 150, CAST[1] + 150, 3), slice(CAST[0] - 150, CAST[0] + 150, 3)


# ---- nhìn ----
def button(img):
    """Màu của nút tròn, None nếu đang ở màn khác."""
    area = cv2.cvtColor(img[AROUND], cv2.COLOR_BGR2HSV)
    if np.median(area[RIM][:, 2]) > 75:
        return None
    h, s, v = area[RING].T
    for name, seen in (("xanh", (h > 35) & (h < 75) & (s > 120) & (v > 120)), ("xám", (s < 40) & (v > 90)),
                       ("tím", (h > 135) & (h < 165) & (s > 120) & (v > 150))):
        if seen.mean() > 0.6:
            return name
    return None


def share(area, low, high):
    """Bao nhiêu phần của ô có màu nằm giữa low và high."""
    return cv2.inRange(cv2.cvtColor(area, cv2.COLOR_BGR2HSV), low, high).mean() / 255


def biting(img):
    """Bảng tím "Kéo cần đi!" đang hiện."""
    return share(img[955:1000, 240:660], (120, 90, 110), (150, 255, 255)) > 0.5


def bar(img):
    """Thanh kéo cá: (chỗ con trượt, mép trái, mép phải của vùng vàng), None nếu không có hoặc đang lóa sáng."""
    hsv = cv2.cvtColor(img[1040:1091, 225:700], cv2.COLOR_BGR2HSV)
    gold = np.flatnonzero(cv2.inRange(hsv[39:], (22, 130, 170), (36, 255, 255)).mean(0) > 127)
    red = cv2.inRange(hsv[:36], (0, 150, 130), (9, 255, 255)) | cv2.inRange(hsv[:36], (172, 150, 130), (180, 255, 255))
    if len(gold) < 10 or not 300 < cv2.countNonZero(red) < 1500:   # con trượt rộng chừng 52, che gần hết vùng vàng hẹp
        return None
    return 225 + np.average(np.arange(red.shape[1]), weights=red.sum(0)), 225 + int(gold[0]), 225 + int(gold[-1])


def glow(img):
    """Độ sáng ở chỗ nút X dưới đáy."""
    return np.median(img[1525:1557, 436:468].max(2))


def cross(img):
    """Nút X dưới đáy đang bấm được."""
    return glow(img) > 200 and cv2.matchTemplate(img[1480:1600, 380:520], CROSS, cv2.TM_CCOEFF_NORMED).max() > 0.7


def dark(img):
    """Màn kết quả làm tối cả màn hình, tối luôn nút X."""
    return glow(img) < 110 and np.median(img[AROUND].max(2)) < 110


def prize(img):
    """Mốc quà đang nhận được (cả ô màu vàng) ở bảng phần thưởng: chỗ trống bên phải ô, tránh bấm trúng hình món quà."""
    side = cv2.cvtColor(img[120:1480, 842:864], cv2.COLOR_BGR2HSV)
    gold = cv2.inRange(side, (20, 140, 220), (32, 255, 255)).mean(1) > 200
    edge = np.flatnonzero(np.diff(np.r_[False, gold, False]))
    return next(((853, 120 + int(a + b) // 2) for a, b in zip(edge[::2], edge[1::2]) if b - a > 90), None)


def has_gift(img):
    """Chấm đỏ ở ô Phần thưởng: có quà chưa nhận."""
    return share(img[1314:1338, 851:875], (0, 150, 150), (8, 255, 255)) > 0.5


def speed(path):
    """Vận tốc con trượt. 0 nếu chưa rõ, vừa dội lại ở đầu thanh, hoặc đang đứng yên."""
    near = [p for p in path if path[-1][0] - p[0] < 0.13]
    near = near if len(near) > 3 else path[-3:]
    if len(near) < 3:
        return 0
    (t0, x0), (tm, xm), (t1, x1) = near[0], near[len(near) // 2], near[-1]
    v = (x1 - x0) / max(t1 - t0, 0.001)
    if not 0.04 < t1 - t0 < 0.9 or abs(v) < 100 or abs(x0 + v * (tm - t0) - xm) > abs(x1 - x0) / 4:
        return 0
    return SPEED * np.sign(v) if abs(abs(v) - SPEED) < 60 else v


# ---- đọc ----
def record(text):
    p = plain(text)
    return next((kind for kind, keys in RECORDS.items() if any(k in p for k in keys)), None)


def fish_name(text):
    names = {plain(n): n for n in FISH}
    close = difflib.get_close_matches(plain(text), names, 1, 0.75)
    return names[close[0]] if close else text.strip(" -.'")


class Fisher:
    def __init__(self, device, reader, log=print, casts=0, times=1, keep=0, claim=True):
        self.device, self.reader, self.log = device, reader, log
        self.casts, self.times, self.keep, self.claim = casts, times, keep, claim
        self.stopped, self.starting = False, 3   # starting: vừa bấm Bắt đầu, còn được đăng nhập lại mấy lần
        self.inside, self.tried, self.looked = False, [], 0   # đã chắc là màn câu cá; các ô sự kiện đã mở nhầm; số lần tìm
        self.state, self.since = None, 0        # đang ở khúc nào, từ lúc nào
        self.seen, self.acted, self.peek, self.x_since = 0, 0, 0, None   # lúc cuối thấy màn câu cá, lúc cuối bấm, xem game còn mở, nút X hiện
        self.now, self.rods, self.shown = None, None, None   # hệ số nhân trong game; số cần theo phép trừ; số cần đọc lần trước
        self.open, self.void, self.shut = False, 0, 0   # đang câu dở; số lần thả cần không được, số lần đóng bảng chưa được
        self.gift_at, self.gifts, self.rescued = 0, 0, 0   # từ lần câu nào thì ngó lại quà; số mốc vừa nhận; đã mở lại game mấy lần
        self.escape = Escape(self, self.rescue, lambda: time.perf_counter())   # tự gỡ màn lạ và ghi nhớ, xem learn.py
        self.lags, self.hits, self.misses = [], 0, 0
        self.done, self.lost, self.lost_row = 0, 0, 0
        self.catch, self.records, self.best = Counter(), Counter(), (0, "")

    # ---- chạy ----
    def stop(self):
        self.stopped = True

    def check(self):
        if self.stopped:
            raise Stop("")

    def wait(self, seconds):
        end = time.perf_counter() + seconds
        while (left := end - time.perf_counter()) > 0:
            self.check()
            time.sleep(min(left, 0.1))

    def go(self, at):
        self.device.tap(*at)
        self.wait(0.5)
        self.acted = time.perf_counter()

    def run(self):
        self.seen = self.escape.opened = time.perf_counter()
        failed = 0
        try:
            while True:
                self.check()
                try:
                    self.step(self.device.screenshot())
                    failed = 0
                except Stop:
                    raise
                except Exception as e:   # giả lập khựng, hay lỗi chưa lường tới: tự chữa rồi câu tiếp
                    failed += 1
                    self.escape.caught(e, failed, {"nhìn lại từ đầu": lambda: None, "tắt game mở lại": self.rescue})
        except Stop as e:
            self.log("Đã dừng." if self.stopped else f"Dừng: {e}")
        self.log(self.summary())

    def step(self, img):
        now, state = time.perf_counter(), button(img) if img.shape[:2] == SIZE else None
        if state != self.state:
            self.state, self.since = state, now
        if not state:
            return self.other(img)
        self.shut, self.x_since, self.starting = 0, None, 0
        self.escape.home()
        if state == "xanh":
            self.cast(img)
        elif now - self.since > STUCK:
            return self.rescue()
        else:
            self.hooked()
            if state == "tím":
                self.pull(img)
            elif now - self.since > 15 and self.number(img[RODS]) is not None:   # đang chờ cá thì không hiện số cần
                raise Stop("hết cần câu.")
            else:
                self.wait(0.15)
        self.seen = self.acted = time.perf_counter()

    def rescue(self):
        """Kẹt: tắt game mở lại, mấy lần liền vẫn chưa câu được thì dừng."""
        if self.rescued >= AGAIN:
            raise Stop("màn hình lạ, chưa biết xử lý.")
        self.log("Bị kẹt, tool tắt game rồi mở lại.")
        self.device.close(GAME)
        self.rescued, self.inside, self.open, self.state, self.shut, self.peek = self.rescued + 1, False, False, None, 0, 0
        self.wait(3)
        self.seen = time.perf_counter()

    # ---- đọc màn hình ----
    def line(self, img, x0, y0, x1, y1):
        return self.reader.line(img[y0:y1, x0:x1])[0]

    def label(self, img, box, text):
        return find([Word(self.line(img, *box), 0, 0)], text) is not None

    def titled(self, img):
        return self.label(img, (220, 18, 680, 100), TITLE)

    def number(self, area):
        """Số trắng viền đen ở giữa ô. Đọc trên ảnh màu và ảnh chỉ còn nét chữ, không khớp nhau thì None."""
        white = cv2.inRange(cv2.cvtColor(area, cv2.COLOR_BGR2HSV), (0, 0, 165), (180, 85, 255))
        _, spots, boxes, _ = cv2.connectedComponentsWithStats(white)
        parts = [(x, x + w, h, i) for i, (x, y, w, h, a) in enumerate(boxes)
                 if 10 <= h <= 30 >= w and a > 40 and abs(y + h / 2 - len(area) / 2) < 6]
        tall = max((h for _, _, h, _ in parts), default=0)
        digits = sorted(p for p in parts if p[2] > 0.8 * tall)   # bỏ dấu chấm, chữ x và mẩu của hình bên cạnh
        thin = [x1 - x0 < 0.5 * h for x0, x1, h, _ in digits]    # chỉ có số 1 là hẹp
        if all(thin):
            return int("1" * len(digits)) if digits else None
        cut = slice(max(0, digits[0][0] - 4), digits[-1][1] + 4)
        clean = np.where(np.isin(spots, [p[3] for p in digits]), white, 0)[:, cut]
        clean = cv2.cvtColor(cv2.copyMakeBorder(clean, 0, 0, 10, 10, cv2.BORDER_CONSTANT), cv2.COLOR_GRAY2BGR)
        texts = {re.sub(r"\D", "", self.reader.line(a)[0]) for a in (area[:, cut], clean)}
        good = {t for t in texts if len(t) == len(thin) and all((c == "1") == one for c, one in zip(t, thin))}
        return int(good.pop()) if len(good) == 1 else None

    # ---- thả cần ----
    def cast(self, img):
        if not self.inside and not self.arrived(img):
            return
        if self.open:   # về lại nút xanh mà không thấy màn kết quả
            self.open = False
            self.done, self.lost, self.lost_row = self.done + 1, self.lost + 1, self.lost_row + 1
            self.log(f"Lần {self.done}: mất cá.")
            if self.lost_row >= 5:
                raise Stop("5 lần liền không câu được con nào, xem lại giúp mình.")
        self.gifts = 0
        if self.claim and has_gift(img) and self.done >= self.gift_at:
            self.gift_at = self.done + 10   # mở ra mà không có gì để nhận thì 10 lần câu nữa mới ngó lại
            return self.go(GIFT)
        if self.casts and self.done >= self.casts:
            raise Stop("đủ số lần câu đã đặt.")
        rods, now = self.count(img), self.multiplier(img) or self.now
        if rods is not None and rods <= self.keep:
            raise Stop(f"còn {rods} cần câu, đúng số muốn giữ lại." if self.keep else "hết cần câu.")
        want = self.times if rods is None else min(self.times, rods - self.keep)
        if self.now is None or now != self.now or now > want:
            return self.set_times(want)
        if self.void >= 4:
            raise Stop("bấm thả cần mà game không câu, chắc là hết cần.")
        self.void += 1
        self.device.tap(*CAST)
        self.acted = end = time.perf_counter()
        while button(self.device.screenshot()) == "xanh" and time.perf_counter() - end < 1.5:
            self.wait(0.08)

    def hooked(self):
        """Đã thả cần được: trừ số cần."""
        if self.open:
            return
        self.open, self.void = True, 0
        if self.now:
            self.rods, self.shown = (n if n is None else max(0, n - self.now) for n in (self.rods, self.shown))

    def arrived(self, img):
        """Đọc tên màn hình cho chắc đang ở Cuộc Thi Câu Cá, sự kiện khác cũng có thể có nút tròn xanh."""
        for _ in range(4):
            if self.titled(img):
                self.inside, self.tried, self.looked, self.gift_at = True, [], 0, 0
                return True
            self.wait(0.4)
            img = self.device.screenshot()
        if button(img) == "xanh":   # mở nhầm sự kiện khác
            self.go(CLOSE)
        return False

    def count(self, img):
        """Số cần còn lại. Số vừa đọc phải khớp phép trừ, hoặc khớp với lần đọc trước, mới tin: lỡ đọc nhầm một lần cũng không sao."""
        got = self.number(img[RODS])
        if got is not None and (self.rods is None or got in (self.rods, self.shown) or self.rods <= self.keep < got):
            self.rods = got
        self.shown = got
        return self.rods

    def multiplier(self, img):
        """Hệ số nhân đang đặt trong game, None nếu bị che hoặc đọc chưa chắc."""
        n = self.number(img[BUBBLE])
        return n if n and re.fullmatch("[125]0*|250?", str(n)) else None

    def set_times(self, want):
        """Bấm hệ số nhân cho tới số cần dùng. Game không có số đó thì lấy số lớn nhất nhỏ hơn nó."""
        seen, hidden = [], 0
        while len(seen) < 25 and hidden < 12:
            img = self.device.screenshot()
            if button(img) != "xanh":
                return
            now = self.multiplier(img)
            if now is None and share(img[BUBBLE], (10, 150, 180), (30, 255, 255)) < 0.25:   # có lời nhắc đang che
                hidden += 1
                self.wait(0.5)
                continue
            if now and now in seen:   # đã đi hết một vòng
                want = max((n for n in seen if n and n <= want), default=min(n for n in seen if n))
            if now == want:
                self.now = now
                return self.log(f"Hệ số nhân x{now}" + (f", còn {self.rods} cần." if self.rods else "."))
            seen.append(now)
            self.go(TIMES)
        if hidden < 12 or share(img[BUBBLE], (0, 0, 235), (180, 30, 255)) > 0.4:
            raise Stop("không đọc được hệ số nhân, bạn mở ô Phần thưởng nhận quà rồi chạy lại giúp mình.")
        self.now = 1   # game chưa cho nhân: mỗi lần câu tốn 1 cần

    # ---- kéo cá ----
    def pull(self, img):
        if bar(img):
            self.reel()
        elif biting(img):
            self.device.tap(*CAST)
            self.wait(0.35)   # chờ bảng "Kéo cần đi!" tắt hẳn, bấm thừa vào lúc thanh vừa hiện là bị trừ giây
        else:
            self.wait(0.05)

    def reel(self):
        """Canh con trượt tới giữa vùng vàng thì bấm, tới khi thanh biến mất."""
        path, zone, clear, old = [], None, False, None   # old: vùng vàng của cú bấm trước mà bấm xong không thấy gì đổi
        last = start = now = time.perf_counter()
        while now - last < 0.8 and now - start < STUCK:
            self.check()
            img = self.device.screenshot()
            now = time.perf_counter()
            if dark(img):
                break
            at = bar(img) if button(img) == "tím" else None
            if not at:   # đang lóa sáng sau cú bấm trúng, hoặc thanh vừa biến mất
                path = []
                time.sleep(0.01)
                continue
            last, (x, lo, hi) = now, at
            if zone and lo > zone[0] - 8 and hi < zone[1] + 8:   # con trượt che mất một mép: dùng mép đã thấy
                lo, hi = min(lo, zone[0]), max(hi, zone[1])
            zone, clear = (lo, hi), clear or min(abs(x - lo), abs(x - hi)) > 35
            path = path[-20:] + [(now, x)]
            left = self.due(path, lo, hi) if clear else None
            if left is not None and left < 1.3 * (now - path[-2][0]):   # tới lượt chụp sau là lỡ mất
                time.sleep(left)
                self.judge(old, zone)
                old = None if self.press(lo, hi) else zone
                path, zone, clear = [], None, False
            else:
                time.sleep(0.005)
        self.judge(old, None)

    def judge(self, old, zone):
        """Cú bấm trước không thấy lóa sáng: vùng vàng còn nguyên chỗ cũ là trượt, đã đổi chỗ hoặc thanh biến mất là trúng."""
        if old:
            missed = bool(zone) and abs(zone[0] - old[0]) < 9 and abs(zone[1] - old[1]) < 9
            self.misses, self.hits = self.misses + missed, self.hits + (not missed)

    def lag(self):
        """Độ trễ của cú bấm, theo các lần gần đây. Nghiêng về số nhỏ vì máy khựng chỉ làm trễ thêm chứ không sớm hơn."""
        last = sorted(([LAG] * 2 + self.lags)[-9:])
        return last[len(last) * 2 // 5]

    def due(self, path, lo, hi):
        """Bao lâu nữa thì bấm để con trượt rơi vào khoảng giữa vùng vàng, None nếu chưa rõ nó đang chạy thế nào.

        Coi một vòng qua lại như đường thẳng dài gấp đôi thanh. Nhắm hơi sớm, vì máy khựng thì con trượt chỉ có trôi quá.
        """
        v = speed(path)
        if not v:
            return None
        loop, part = 2 * (RIGHT - LEFT), (hi - lo) * AIM
        x = path[-1][1] - LEFT
        x = (x if v > 0 else loop - x) + abs(v) * self.lag()
        gaps = [(mid - part - x) % loop for mid in ((lo + hi) / 2 - LEFT, loop - (lo + hi) / 2 + LEFT)]
        return 0 if max(gaps) > loop - 2 * part else min(gaps) / abs(v)

    def press(self, lo, hi):
        """Bấm rồi đo xem bao lâu thì thanh lóa sáng hoặc vùng vàng nhảy chỗ: đâu đó giữa hai lần chụp trước và sau lúc đổi.

        Trả về True nếu thấy đổi, tức là trúng.
        """
        sent = before = time.perf_counter()
        self.device.tap(*CAST)
        while before - sent < 0.8:
            at = bar(self.device.screenshot())
            now = time.perf_counter()
            if not at or at[1] < lo - 8 or at[2] > hi + 8:
                self.lags.append((before + now) / 2 - sent)
                self.hits += 1
                return True
            before = now
            time.sleep(0.005)
        return False

    # ---- kết quả ----
    def result(self, img):
        """Màn hình bị tối: màn kết quả thì đọc, ghi nhật ký rồi đóng lại, bảng lạ thì đóng lại."""
        end = time.perf_counter() + (2.5 if self.open else 0)
        while True:
            name, kg, kind, color = self.read(img)
            if color and kg and kind is not None or time.perf_counter() >= end:
                break
            self.wait(0.25)   # chữ chưa hiện đủ
            img = self.device.screenshot()
            if not dark(img):
                return
        if self.open and color:
            self.note(name, kg, kind, color)
        self.shut += 1
        if not color and system_notice(self, img):
            return
        if self.shut % 5:
            return self.go(CALM if color else ASIDE)
        word = green_button(img, self.reader.read(img), GO_ON)   # chạm không đóng được: tìm nút xanh như Nhận Ngay
        self.go((int(word.x), int(word.y)) if word else CLOSE)

    def read(self, img):
        """(tên, cân nặng, kỷ lục, độ hiếm). Độ hiếm "" là không phải màn kết quả, kỷ lục None là chưa đọc ra."""
        hue, sat, light = np.median(cv2.cvtColor(img[640:760, 20:90], cv2.COLOR_BGR2HSV).reshape(-1, 3), axis=0)
        if light < 150 or sat < 120:   # nền tối: cá xanh không phá kỷ lục, hoặc quà. Nền nhạt: bảng khác
            reward = self.label(img, (90, 200, 820, 290), "Phần Thưởng|Rewards")
            return "", self.weight(img[915:978, 232:652]), "", "xanh" if reward else ""
        color = "đỏ" if hue < 12 or hue > 168 else "vàng" if hue < 40 else "xanh" if hue < 125 else "tím"
        head = self.line(img, 200, 253, 700, 307)
        kind = record(head) or record(self.line(img, 200, 222, 700, 278))   # chữ dài thì xuống hai dòng
        if not kind and find([Word(head, 0, 0)], "Phần Thưởng|Rewards"):
            kind = ""
        area = img[388:448, 225:675]
        tag = np.flatnonzero(cv2.inRange(cv2.cvtColor(area, cv2.COLOR_BGR2HSV), (0, 200, 150), (8, 255, 255)).mean(0) > 90)
        name = self.reader.line(area[:, :tag[0]] if len(tag) and tag[0] > 60 else area)[0]   # bỏ nhãn "Mới" màu đỏ
        return fish_name(name), self.weight(img[1003:1065, 262:642]), kind, color

    def weight(self, area):
        """Cân nặng. Bỏ hình quả cân ở đầu ô, kẻo máy đọc tưởng là số 6. Game luôn ghi hai số lẻ, thiếu là đọc hỏng."""
        lit = (area.max(2) > 105).mean(0) > 0.06
        first = next(iter(np.flatnonzero(lit)), len(lit))
        gap = next((x for x in range(first + 34, min(len(lit) - 2, first + 75)) if not lit[x:x + 2].any()), None)
        m = gap and re.search(r"(\d+)[.,](\d\d)\s*[kK公千]", self.reader.line(area[:, gap:])[0])
        return float(f"{m[1]}.{m[2]}") if m else None

    def note(self, name, kg, kind, color):
        gift = not name and kg is None
        self.open, self.rescued = False, 0
        self.escape.well()
        self.done, self.lost_row = self.done + 1, 0
        self.catch["quà" if gift else color] += 1
        left = "" if self.rods is None else f", còn {self.rods} cần"
        if gift:
            return self.log(f"Lần {self.done}: được quà{left}.")
        text = f"{name or 'cá'} {kg:.2f} kg".replace(".", ",") if kg else f"{name or 'cá'} (không đọc được cân nặng)"
        self.best = max(self.best, (kg or 0, text))
        self.records[kind or ""] += 1
        self.log(f"Lần {self.done}: {text}, {color}{left}." + (f" KỶ LỤC {kind.upper()} MỚI!" if kind else ""))

    def summary(self):
        got = ", ".join(f"{n} {'lần được quà' if c == 'quà' else 'cá ' + c}" for c, n in self.catch.most_common())
        new = ", ".join(f"{n} {kind}" for kind, n in self.records.most_common() if kind)
        return (f"Đã câu {self.done} lần" + (f": {got}" if got else "") + (f", mất {self.lost}" if self.lost else "") + "."
                + (f" Kỷ lục mới: {new}." if new else "") + (f" Nặng nhất: {self.best[1]}." if self.best[1] else "")
                + (f" Canh vùng vàng trúng {self.hits}/{self.hits + self.misses}." if self.hits + self.misses else ""))

    # ---- màn khác ----
    def other(self, img):
        """Không phải lúc câu: đóng màn kết quả, nhận quà ở các mốc, hoặc tìm đường vào sự kiện."""
        now, upright = time.perf_counter(), img.shape[:2] == SIZE
        if upright and dark(img) and now - self.acted > 0.2 and self.shut < 15:
            self.seen = now
            return self.result(img)
        if now - self.acted < 1.5:   # đang chuyển cảnh hoặc chớp sáng
            return self.wait(0.1)
        quiet = now - self.seen
        if now - max(self.seen, self.escape.alive) > LOST:   # alive: game đang tải bản mới, tắt đi là phải tải lại từ đầu
            return self.rescue()
        if quiet > 8 and now > self.peek:
            self.inside, self.peek = False, now + 10
            if self.device.front() not in (GAME, None):
                self.log("Game chưa mở, tool tự mở.")
                self.device.open(GAME)
                self.peek += self.escape.opening()
                return self.wait(5)
        if not upright:
            if now - max(self.seen, self.escape.opened) > 60:
                raise Stop("Câu cá cần giả lập để màn hình dọc 900x1600.")
            return self.wait(1)
        at = self.gifts < 25 and self.claim and prize(img)
        if at:
            self.gifts, self.gift_at = self.gifts + 1, 0
            self.log("Nhận quà ở mốc vừa đạt.")
        elif cross(img):
            at = self.leave(img, now)
        elif self.label(img, (735, 1535, 880, 1582), "Trại|Camp"):
            at = self.entrance(img)
        elif self.label(img, (735, 1535, 880, 1582), "Pinball"):
            at = PINBALL
        elif self.label(img, (200, 1452, 460, 1502), "Triển Khai"):   # màn xếp đội hình
            at = BACK
        elif self.escape.turn(img, max(self.seen, self.acted)):
            return None
        if at:
            self.escape.home()
            return self.go(at)
        self.wait(0.3 if quiet < 10 else 1)

    def leave(self, img, now):
        """Màn có nút X: chờ hiện đủ rồi mới đóng. Đúng là màn câu cá thì không đóng, X ở đó là thoát sự kiện."""
        self.x_since = self.x_since or now
        lasted = now - self.x_since
        if lasted < (0.5 if self.gifts else 2.5):
            return None
        if self.titled(img):
            if self.number(img[RODS]) == 0:
                raise Stop("hết cần câu.")
            if lasted > 20:
                raise Stop("không nhận ra nút thả cần, bạn xem giúp mình.")
            return None
        self.x_since = None
        return CLOSE

    def entrance(self, img):
        """Ô sự kiện câu cá ở cột bên phải màn Pinball: có bong bóng ghi số cần ở góc trên bên phải."""
        words = self.reader.read(img[180:900, 700:900])
        spots = [int(w.y) + 236 for w in words if w.x > 140 and re.fullmatch(r"\d[\d.,]*[KkMm]?", w.text.strip())]
        spots = [y for y in spots if all(abs(y - t) > 60 for t in self.tried)]
        self.looked += 1
        if spots:
            self.tried.append(spots[0])
            return 818, spots[0]
        if self.looked > 6:
            raise Stop("chưa thấy sự kiện Cuộc Thi Câu Cá ở màn Pinball. Bạn mở sự kiện lên rồi bấm Bắt đầu.")
        return None
