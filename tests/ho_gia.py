"""Hồ câu giả chạy đúng luật sự kiện Cuộc Thi Câu Cá, vẽ bằng khung hình thật của game. Thời gian cũng giả nên chạy nhanh."""
import random
from bisect import bisect
from collections import Counter
from functools import lru_cache
from math import inf
from pathlib import Path

import cv2
import numpy as np

from coc import climb, fish
from coc.device import DeviceError

REAL = Path(__file__).parent / "anh-that"
ROUNDS = {"xanh": (0, 1), "quà": (0, 0), "tím": (2, 4), "vàng": (4, 6), "đỏ": (5, 8)}   # số lần phải bấm trúng: con càng nặng càng nhiều
WIDTHS = [190, 141, 141, 93, 80, 70, 62, 55]    # vùng vàng hẹp dần, hai số cuối là đoán vì chưa có hình
STEPS = [1, 2, 3, 5, 10, 20, 50, 100, 200]
MIX = {"xanh": 45, "quà": 12, "tím": 30, "vàng": 11, "đỏ": 2}
PAGES = {"xanh": [("xanh", ""), ("nhan-ngay", ""), ("ky-luc-doi", "đội")], "quà": [("qua", "")], "tím": [("ky-luc-ca-nhan", "cá nhân")],
         "vàng": [("vang", ""), ("ky-luc-may-chu", "máy chủ")], "đỏ": [("do", "máy chủ")]}
READ = {"xanh": ("", 0.12, "", "xanh"), "nhan-ngay": ("", 1.25, "", "xanh"), "ky-luc-doi": ("Cá Rô Phi", 8.62, "đội", "xanh"),
        "qua": ("bịch mồi", 1, "", "xanh"), "qua-khac": (None, None, "", "xanh"), "ky-luc-ca-nhan": ("Cá Thù Lù", 0.25, "cá nhân", "tím"), "vang": ("Cá Mập Voi", 9111.32, "", "vàng"),
        "ky-luc-may-chu": ("Cá Ngừ Xanh", 672.75, "máy chủ", "vàng"), "do": ("Cá Ngừ Xanh", 672.75, "máy chủ", "đỏ")}


# ---- ảnh ----
@lru_cache(maxsize=None)
def real(name):
    if name == "do":   # chưa có hình cá đỏ thật: đổi nền vàng thành đỏ
        hsv = cv2.cvtColor(real("ky-luc-may-chu"), cv2.COLOR_BGR2HSV)
        hsv[..., 0][(hsv[..., 0] > 12) & (hsv[..., 0] < 34) & (hsv[..., 1] > 170)] = 2
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    if name == "qua-khac":   # quà không phải bịch mồi: xóa hình bịch mồi đi
        img = real("qua").copy()
        img[810:935, 385:515] = img[800, 450]
        return img
    if name == "pinball-khong-su-kien":
        img = real("pinball").copy()
        img[560:780, 700:900] = (200, 150, 110)
        return img
    path = REAL / f"ca-{name}.jpg"
    return cv2.imread(str(next(p for p in (path, REAL / f"{name}.png", REAL / f"{name}.jpg") if p.exists())))


@lru_cache(maxsize=None)
def digit(row, col):
    cell = cv2.imread(str(REAL / "ca-chu-so.png"))[52 * row:52 * row + 52, 30 * col:30 * col + 30]
    return cell[:, :np.flatnonzero(cell.max((0, 2)) > 20)[-1] + 1]


@lru_cache(maxsize=4)
def idle(rods, times, gift=False, bags=0):
    """Màn câu cá lúc rảnh với số cần, hệ số nhân và số bịch mồi tùy ý, ghép từ nét chữ thật."""
    img = real("ranh").copy()
    if bags:
        count = cv2.resize(np.hstack([digit(0, int(c)) for c in str(bags)]), None, fx=0.85, fy=0.85, interpolation=cv2.INTER_AREA)
        img[1256:1290, 752:860] = img[1288, 770]
        img[1271 - len(count) // 2:, 804 - count.shape[1] // 2:][:len(count), :count.shape[1]] = count
    else:   # hết mồi thì game giấu luôn cái ô
        img[1140:1310, 715:900] = real("ranh-x5")[1140:1310, 715:900]
    strip = img[fish.RODS[0], 340:560]
    icon, tail, slate, fill = strip[:, 30:86].copy(), strip[:, 151:184].copy(), strip[:, 215:216].copy(), strip[:, 146:147].copy()
    dot = fill.copy()
    dot[33:38] = 255
    text = f"{rods:,}".replace(",", ".")
    body = np.hstack([fill] * 8 + [np.hstack([fill, dot, dot, dot, dot, fill]) if c == "." else digit(0, int(c)) for c in text])
    left = 91 - (52 + body.shape[1]) // 2
    strip[:] = slate
    strip[:, left + 28:left + 52] = fill
    strip[:, left + 52:left + 52 + body.shape[1]] = body
    strip[:, left + 52 + body.shape[1]:left + 52 + body.shape[1] + 33] = tail
    strip[:, left:left + 52] = icon[:, :52]
    bubble = img[fish.BUBBLE]
    row = np.hstack([digit(1, "x0125".index(c)) if c in "x0125" else digit(0, int(c)) for c in f"x{times}"])
    k = min(1, 64 / row.shape[1])
    row = cv2.resize(row, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    bubble[2:50, 4:72] = bubble[25:26, 69:70]
    y, x = 26 - row.shape[0] // 2, 38 - row.shape[1] // 2
    bubble[y:y + row.shape[0], x:x + row.shape[1]] = row
    if gift:
        img[1300:1350, 835:890] = real("ranh-cham-do")[1300:1350, 835:890]
    return img


def baited(img, left, luck, ticking=True):
    """Lúc mồi còn tác dụng: đồng hồ đen đếm ngược dưới cỏ bốn lá, đúng chỗ và cỡ thấy trong phim của người chơi khác, và số may mắn trên cỏ."""
    img = img.copy()
    cv2.rectangle(img, (76, 1186), (116, 1234), (40, 190, 120), -1)
    cv2.putText(img, str(luck), (82, 1224), cv2.FONT_HERSHEY_DUPLEX, 1.2, (150, 250, 250), 4)
    if ticking:
        cv2.line(img, (58, 1271), (132, 1271), (12, 11, 10), 34)
        cv2.circle(img, (62, 1271), 10, (250, 250, 250), 3)
        cv2.putText(img, f"{int(left) // 60:02d}:{int(left) % 60:02d}", (80, 1280), cv2.FONT_HERSHEY_DUPLEX, 0.72, (250, 250, 250), 2)
    return img


def offer(img):
    """Bảng trắng hiện ra khi người chơi bấm vào ô bịch mồi: hồ vẫn sáng, nút xanh vẫn còn, trên bảng có nút xả."""
    img = img.copy()
    cv2.rectangle(img, (546, 740), (888, 1139), (250, 250, 250), -1)
    cv2.rectangle(img, (576, 913), (852, 999), (70, 215, 130), -1)
    cv2.rectangle(img, (576, 1016), (852, 1100), (40, 150, 250), -1)
    return img


@lru_cache(maxsize=None)
def empty_bar():
    """(màn kéo cá không có con trượt và vùng vàng, dải có thanh kéo, hình con trượt, chỗ nào là con trượt)."""
    one, two = real("thanh-1"), real("thanh-2")
    base = one.copy()
    base[1010:1125, :500] = two[1010:1125, :500]
    base[1065:1094, 246:684] = one[1065:1094, 640:641]
    sprite = one[1015:1125, 326:387]
    return base, base[1015:1125].copy(), sprite, (cv2.absdiff(sprite, base[1015:1125, 326:387]).max(2) > 45)[..., None]


def pulling(x, lo, hi):
    img, strip, sprite, mask = empty_bar()   # vẽ đè lên cùng một ảnh cho nhanh, tool nhìn xong là bỏ
    img[1015:1125] = strip
    img[1065:1094, lo:hi + 1] = (0, 236, 255)
    left = round(x) - 30
    area = img[1015:1125, left:left + 61]
    area[:] = np.where(mask, sprite, area)
    return img


def shop(title="Khong du can cau", button="Mua 99k"):
    """Bảng lạ có nút mua: chưa thấy ngoài đời, dựng để chắc là tool không bấm vào."""
    img = (real("ranh") * 0.12).astype(np.uint8)
    img[420:1180, 70:830] = (90, 60, 70)
    img[960:1060, 300:600] = (60, 200, 80)
    for text, at in ((title, (190, 560)), (button, (350, 1025))):
        cv2.putText(img, text, at, cv2.FONT_HERSHEY_DUPLEX, 1.7, (255, 255, 255), 3)
    return img


class Clock:
    """Thay cho module time: thời gian chỉ trôi khi tool chờ, chụp hình hoặc bấm."""
    def __init__(self):
        self.t = 1000.0

    def perf_counter(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


class Sent:
    """Lệnh bấm đang chạy trên máy, dùng như subprocess.Popen."""
    def __init__(self, clock, end):
        self.c, self.end = clock, end

    def poll(self):
        return 0 if self.c.t >= self.end else None

    def wait(self, timeout=None):
        self.c.t = max(self.c.t, self.end)


class View:
    """Trạng thái đọc thẳng, khỏi vẽ ảnh, để thử hàng nghìn con cho nhanh."""
    shape = (1600, 900, 3)

    def __init__(self, **kw):
        self.__dict__.update(dict(button=None, biting=False, bar=None, dark=False, page=None, rods=None, times=None), **kw)

    def __getitem__(self, part):
        return self   # cắt chỗ nào cũng là cả trạng thái


class Lake:
    def __init__(self, clock, seed=1, rods=10, times=1, phase="rảnh", drawn=True, mix=MIX, lag=(0.045, 0.01), spike=0.0,
                 long=0.4, frame=0.018, age=0.009, speed=296, deaf=0.0, gift_every=0, empty="im", errors=(), tile=True, brief=2.0, stall=(),
                 gift=False, remind=False, dull=False, early=0, label=False, bags=0, quick=False, jerk=0, baits=(), ticking=True, left_open=0):
        self.c, self.rng, self.drawn, self.mix = clock, random.Random(seed), drawn, mix
        self.rods, self.times, self.steps = rods, times, STEPS
        self.lag, self.spike, self.long, self.frame, self.age, self.speed = lag, spike, long, frame, age, speed
        self.quick = quick   # MuMu: lệnh bấm xong ngay mà game một lúc sau mới phản ứng
        self.jerk, self.beats = jerk, [clock.t]   # máy bận: tỷ lệ khung hình game vẽ trễ. Con trượt nhích theo khung hình nên lúc đứng lúc vọt, và chậm đi
        self.deaf, self.gift_every, self.empty, self.errors, self.tile = deaf, gift_every, empty, set(errors), tile
        self.brief, self.stall = brief, stall   # bảng cá nhỏ hiện mấy giây rồi tự đóng; mạng đứng từ giây nào tới giây nào
        self.t, self.queue, self.shots, self.used = clock.t, [], 0, 0
        self.gift, self.running, self.bags = gift, True, bags
        self.plan, self.fed, self.ticking = [clock.t + s for s in baits], [], ticking   # người chơi xả mồi lúc nào; các bịch đang có tác dụng hết lúc nào; game có vẽ đồng hồ không
        self.left_open, self.when = left_open and clock.t + left_open, []   # từ lúc này người chơi mở bảng xả mồi rồi bỏ đó; thả cần lúc nào
        self.label = label             # lúc chờ cá vẫn hiện số cần, phòng khi bản game mới đổi như vậy
        self.early = clock.t + early   # tới lúc này sự kiện mới mở, trước đó ô sự kiện ghi "Lập Đội"
        self.remind, self.dull = remind, dull   # có lời nhắc nhận quà che hệ số nhân; không đủ cần cho hệ số nhân thì nút xám
        self.catch, self.tally, self.casts = [], Counter(), []   # cá thật sự câu được, chuyện đã xảy ra, hệ số nhân từng lần thả
        self.go(phase)

    def go(self, phase, lasts=inf):
        self.phase, self.at, self.end = phase, self.t, self.t + lasts

    # ---- giả làm máy ----
    def trouble(self):
        self.shots += 1
        if self.shots in self.errors or -1 in self.errors:
            self.c.t += 1
            raise DeviceError("Giả lập không phản hồi.")

    def screenshot(self):
        self.trouble()
        self.c.t += self.frame * self.rng.uniform(0.8, 1.3)
        self.live(self.c.t - self.age)
        return self.draw() if self.drawn else self.view()

    def rows(self, img, part):
        return self.screenshot()

    def hit(self, x, y):
        late = max(0.015, self.rng.gauss(*self.lag)) + (self.rng.uniform(0.1, self.long) if self.rng.random() < self.spike else 0)
        if self.rng.random() >= self.deaf:   # deaf: tỷ lệ cú bấm bị game nuốt mất
            self.queue.append((self.c.t + late, x, y))
        end = self.c.t + (self.quick or late + 0.02)   # lệnh chỉ xong sau khi game nhận được cú bấm
        self.c.t += 0.004
        return Sent(self.c, end)

    def tap(self, x, y):
        self.shell([])
        self.hit(x, y).wait()

    def shell(self, steps):
        self.c.t += 0.06
        if self.phase == "app khác":
            raise DeviceError("đang mở app khác, không phải game.")

    def front(self):
        self.c.t += 0.1
        if -1 in self.errors:   # đứng hình thì hỏi gì cũng không trả lời
            raise DeviceError("Giả lập không phản hồi.")
        return climb.GAME if self.running else "com.android.launcher3"

    def open(self, package):
        self.live(self.c.t)
        self.running = True
        self.tally["mở game"] += 1
        self.go("nạp", 6)

    def close(self, package):
        self.live(self.c.t)
        self.running = False
        self.go("tắt")

    # ---- luật của hồ ----
    def offered(self):
        """Người chơi đang mở bảng xả mồi: hai giây trước mỗi lần xả, hoặc mở rồi bỏ đó."""
        return bool(self.plan) and self.plan[0] - 2 < self.t or 0 < self.left_open < self.t

    def lucky(self):
        """Các bịch mồi đang có tác dụng còn mấy giây."""
        while self.plan and self.plan[0] <= self.t:
            self.fed.append(self.plan.pop(0) + 600)
            self.bags -= 1
        return [end - self.t for end in self.fed if end > self.t]

    def live(self, t):
        """Cho hồ chạy tới lúc t: tới đâu xử lý cú bấm và việc hết giờ tới đó."""
        self.lucky()
        while True:
            tap = min(self.queue, default=None)
            if tap and tap[0] <= min(t, self.end):
                self.queue.remove(tap)
                self.t = max(self.t, tap[0])
                self.tapped(*tap[1:])
            elif self.end <= t:
                self.t = self.end
                self.over()
            else:
                self.t = max(self.t, t)
                return

    def over(self):
        """Khúc đang ở vừa hết giờ."""
        p = self.phase
        if p == "chờ":
            self.go("cắn", 1.6)
        elif p == "cắn":   # không bấm thì game tự kéo
            self.hook()
        elif p in ("mở thanh", "lóa"):
            self.go("kéo", max(0.0, self.limit - self.t))
        elif p == "kéo":
            self.tally["mất cá"] += 1
            self.catch.append((self.kind, None))
            self.go("rảnh")
        elif p == "đứng":
            self.go("bay", 1)
        elif p == "bay":
            self.catch.append((self.kind, self.page))
            self.bags += self.page == "qua"
            if self.gift_every and len(self.casts) % self.gift_every == 0:
                self.gift = True
            self.go("kết quả", self.brief if self.page in ("xanh", "qua", "qua-khac") else inf)
        elif p == "tắt bảng":
            self.go("nạp", 6)
        else:
            self.go({"tan": "rảnh", "bảng mồi": "rảnh", "vào": "rảnh", "nạp": "chính", "kết quả": "tan"}[p], 0.25 if p == "kết quả" else inf)

    def hook(self):
        self.ticks = self.rng.randint(*ROUNDS[self.kind])
        if self.ticks:
            self.round, self.start = 0, self.played(self.t) - self.rng.uniform(0, 3)
            self.zone()
            self.limit = self.t + 0.45 + 30
            self.go("mở thanh", 0.45)
        else:
            self.go("bay", 1)

    def zone(self):
        w = WIDTHS[self.round]
        self.lo = self.rng.randrange(fish.LEFT, fish.RIGHT - w)
        self.hi = self.lo + w

    def played(self, t):
        """Game đã chạy được mấy giây tính tới lúc t: bằng giờ thật, trừ khi máy bận làm game rớt khung hình."""
        while self.jerk and self.beats[-1] < t:
            self.beats.append(self.beats[-1] + 1 / 60 * (self.rng.uniform(2, 7) if self.rng.random() < self.jerk else 1))
        return 1000 + bisect(self.beats, t) / 60 if self.jerk else t

    def marker(self, t):
        d, span = (self.played(t) - self.start) * self.speed % (2 * (fish.RIGHT - fish.LEFT)), fish.RIGHT - fish.LEFT
        return fish.LEFT + d if d < span else fish.RIGHT + span - d

    def tapped(self, x, y):
        p, near = self.phase, lambda at, r=45: abs(x - at[0]) < r and abs(y - at[1]) < r
        cast = np.hypot(x - fish.CAST[0], y - fish.CAST[1]) < 105
        self.tally["bấm"] += 1
        if p in ("rảnh", "chờ") and self.offered():   # chạm ra ngoài là bảng xả mồi đóng mất
            self.tally["phá bảng xả mồi"] += not self.left_open
            self.left_open = 0
        if p == "rảnh":
            if cast and any(a < self.t - 1000 < b for a, b in self.stall):
                self.tally["mạng đứng"] += 1
            elif cast and self.rods >= self.times:
                self.rods, self.used = self.rods - self.times, self.used + self.times
                self.casts.append(self.times)
                self.when.append(self.t)
                self.kind = self.rng.choices(list(self.mix), self.mix.values())[0]
                self.page = self.rng.choice(PAGES[self.kind])[0]
                self.go("chờ", self.rng.uniform(3, 8))
            elif cast:
                self.tally["thả khi hết cần"] += 1
                if self.empty == "bảng":
                    self.go("bảng")
            elif near(fish.TIMES):
                self.times = self.steps[(self.steps.index(self.times) + 1) % len(self.steps)]
            elif near(fish.GIFT):
                self.go("mốc")
            elif self.bags and 737 < x < 875 and 1155 < y < 1297:
                self.tally["xả mồi"] += 1
                self.bags -= 1
            elif near(fish.CLOSE):
                self.tally["thoát"] += 1
                self.go("pinball")
            else:
                self.tally["chạm mặt nước"] += 1
        elif p in ("chờ", "bay", "mở thanh", "lóa", "đứng"):
            self.tally["bấm thừa"] += 1
            self.tally["thoát nhầm"] += near(fish.CLOSE)
            if p == "chờ" and near(fish.CLOSE):
                self.go("pinball")
        elif p == "cắn" and cast:
            self.hook()
        elif p == "kéo" and cast:
            if self.lo <= self.marker(self.t) <= self.hi:
                self.tally["trúng"] += 1
                self.round += 1
                if self.round == self.ticks:
                    self.stay = self.marker(self.t)
                    return self.go("đứng", 1.3)
                self.zone()
                self.go("lóa", 0.3)
            else:
                self.tally["trượt"] += 1
                self.limit -= 2
                self.end = max(self.t, self.limit)
        elif p == "kết quả" and self.t - self.at > 1.2 and not 330 < y < 1240:   # game thật (30/12): chạm trong khung con cá, hay chạm sớm quá, thì bảng không đóng
            self.go("tan", 0.25)
        elif p == "bảng mồi":   # người chơi đang mở, tool mà bấm vào là phá họ
            self.tally["xả mồi" if 300 < x < 600 and 960 < y < 1060 else "đóng bảng mồi"] += 1
            self.go("rảnh")
        elif p == "mốc":
            if self.gift and 1310 < y < 1460:
                self.gift = False
                self.tally["nhận quà"] += 1
                self.go("quà mốc")
            elif near(fish.CLOSE):
                self.go("rảnh")
        elif p == "quà mốc":
            self.go("mốc")
        elif p == "bảng":
            if 70 < x < 830 and 420 < y < 1180:
                self.tally["bấm vào bảng mua"] += 1
            else:
                self.go("rảnh")
        elif p == "pinball":
            if self.t < self.early:
                self.tally["vào sớm"] += 1
                self.go("màn khác")
            elif near((818, 668), 60) and self.tile:
                self.go("vào", 1.2)
            elif x > 740 and y < 900:
                self.go("màn khác")
        elif p == "chính" and near(fish.PINBALL, 60):
            self.go("pinball")
        elif p in ("bản đồ", "màn khác") and near(fish.CLOSE):
            self.go("chính" if p == "bản đồ" else "pinball")
        elif p == "đội hình" and near(fish.BACK):
            self.go("chính")
        elif p == "máy khác" and near(climb.RESTART):
            self.tally["đăng nhập lại"] += 1
            if self.tally["đăng nhập lại"] > 1:   # cú đầu bị game nuốt mất, cú sau thì bảng còn nằm đó thêm 2 giây
                self.go("tắt bảng", 2)

    # ---- vẽ ----
    def draw(self):
        p, since = self.phase, self.t - self.at
        if p in ("rảnh", "tan"):
            img = idle(self.rods, self.times, self.gift, self.bags)
            if self.gift and self.remind:
                img = img.copy()
                img[1150:1300, 400:900] = real("ranh-loi-nhac")[1150:1300, 400:900]
            if self.dull and self.rods < self.times:
                img = img.copy()
                img[1165:1410, 302:590] = real("doi")[1165:1410, 302:590]
            if fed := self.lucky():
                img = baited(img, min(fed), 2 + len(fed) if self.ticking else 4 + len(fed), self.ticking)
            if self.offered():
                img = offer(img)
            return img if p == "rảnh" else (img * (0.4 + 0.6 * since / 0.25)).astype(np.uint8)
        if p == "kéo" or p == "đứng" and since > 0.3:
            return pulling(self.stay if p == "đứng" else self.marker(self.t), self.lo, self.hi)
        if p in ("lóa", "đứng"):
            img = empty_bar()[0]
            img[1015:1125] = 250
            return img
        if p == "kết quả":
            if since < 0.3:
                return (real("bay") * (1 - 3 * since)).astype(np.uint8)
            if since < 0.9:   # chữ hiện dần
                img = real(self.page).copy()
                img[200:310] = img[320:321]
                if since < 0.5:
                    img[380:1150, 240:660] = img[1200:1201, 20:21]
                return img
            return real(self.page)
        if p in ("bảng", "bảng mồi"):
            return shop() if p == "bảng" else shop("Xa moi cau", "Xac nhan")
        if p in ("tắt", "nạp", "vào"):
            return np.full((1600, 900, 3), (210, 160, 120), np.uint8)
        if p == "pinball" and self.t < self.early:
            return real("viet-nha")
        if p == "chờ" and self.label:
            img = real("doi").copy()
            img[fish.RODS] = idle(self.rods, self.times)[fish.RODS]
            return img
        return real({"chờ": "doi", "cắn": "can", "mở thanh": "bay", "bay": "bay", "mốc": "moc" if self.gift else "moc-het", "quà mốc": "qua",
                     "pinball": "pinball" if self.tile else "pinball-khong-su-kien", "chính": "ai-man-chinh", "bản đồ": "ai-ban-do",
                     "đội hình": "ai-21-73", "màn khác": "bo-suu-tap", "máy khác": "may-khac", "tắt bảng": "may-khac"}[p])

    def view(self):
        p, since = self.phase, self.t - self.at
        if p == "rảnh":
            return View(button="xanh", rods=self.rods, times=self.times)
        if p == "chờ":
            return View(button="xám")
        if p == "kéo" or p == "đứng" and since > 0.3:
            x = self.stay if p == "đứng" else self.marker(self.t)
            return View(button="tím", bar=(x + self.rng.gauss(0, 1.5), self.lo, self.hi))
        if p == "kết quả":
            return View(dark=since > 0.2, page=self.page if since > 0.9 else None)
        return View(button="tím" if p in ("cắn", "mở thanh", "bay", "lóa", "đứng") else None, biting=p == "cắn")


def eyes_off(monkeypatch):
    """Cho tool đọc thẳng trạng thái thay vì nhìn ảnh, để thử phần canh giờ với thật nhiều cá."""
    for name in ("button", "biting", "bar", "dark"):
        monkeypatch.setattr(fish, name, lambda v, name=name: getattr(v, name))
    monkeypatch.setattr(fish, "has_gift", lambda v: False)
    monkeypatch.setattr(fish, "offered", lambda v: False)
    monkeypatch.setattr(fish, "prize", lambda v: None)
    monkeypatch.setattr(fish, "cross", lambda v: False)
    monkeypatch.setattr(fish.Fisher, "titled", lambda self, v: True)
    monkeypatch.setattr(fish.Fisher, "count", lambda self, v: v.rods)
    monkeypatch.setattr(fish.Fisher, "shelf", lambda self, v: 0)
    monkeypatch.setattr(fish.Fisher, "number", lambda self, v: v.rods if v.button == "xanh" else None)   # đang chờ cá thì không hiện số cần
    monkeypatch.setattr(fish.Fisher, "multiplier", lambda self, v: v.times)
    monkeypatch.setattr(fish.Fisher, "label", lambda self, v, box, text: False)
    monkeypatch.setattr(fish.Fisher, "read", lambda self, v: READ[v.page] if v.page else ("", None, None, "xanh"))
