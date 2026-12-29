"""Câu cá ở sự kiện Cuộc Thi Câu Cá: nhìn xem đang ở khúc nào rồi làm đúng một việc của khúc đó.

Nút tròn ở dưới màn hình cho biết đang ở khúc nào: xanh lá là thả cần được, xám là đang chờ, tím là cá cắn.
Cá cắn mà không bấm thì game tự kéo. Cá to hiện thêm một thanh có vùng vàng và con trượt chạy qua chạy lại:
bấm lúc con trượt ở trong vùng vàng, mỗi lần trúng thì vùng vàng đổi chỗ và hẹp dần, con đỏ nặng nhất phải trúng 8 lần.
Bấm trượt bị trừ 2 giây, hết 30 giây là mất cá.
Một lần câu tốn số cần bằng hệ số nhân, và xu bạc cũng nhân lên đúng chừng đó. Xếp hạng thì tính theo con nặng nhất nên không nhân.
Cá nhỏ thì bảng kết quả tự đóng, có kỷ lục thì chờ mình chạm.
Thỉnh thoảng câu được bịch mồi, nó nằm ở ô bên phải hồ. Xả một bịch thì cả đội may mắn hơn trong 10 phút, nên lúc nào xả là việc của người chơi:
tool chỉ đếm rồi báo, tuyệt đối không bấm vào ô đó.
Mồi còn tác dụng thì dưới cỏ bốn lá có đồng hồ đen đếm ngược. Bật "chỉ câu trong 10 phút xả mồi" thì tool nhìn đồng hồ đó: chưa có thì đứng chờ
người chơi xả, đang chạy thì câu, tắt thì dừng.
"""
import difflib
import re
import time
from collections import Counter

import cv2
import numpy as np

from .ban import HERE, TRUNG, keys
from .climb import CLOSE, GAME, SIZE, away, system_notice
from .device import spread
from .engine import Stop
from .learn import PATIENCE, Escape, about_bait, cross, glow, go_on
from .vision import Word, find, picture, plain

TITLE = "Câu Cá|Fishing"
TILES = [picture(HERE / "doi-hinh" / f"o-cau-ca-{n}.png") for n in (1, 2)]   # hình con cá trên ô sự kiện, mỗi hồ một hình
BAG, SHELF = picture(HERE / "doi-hinh" / "bich-moi.png"), (slice(1140, 1310), slice(715, 900))   # bịch mồi; ô để nó, tuyệt đối không bấm vào đây
BAIT = "bịch mồi"
OFFER = slice(920, 990), slice(590, 840)   # nút xanh để xả, ở bảng trắng hiện ra khi người chơi bấm vào ô bịch mồi
CLOCK, LUCK = (slice(1235, 1305), slice(44, 146)), (66, 1180, 122, 1240)   # chỗ có đồng hồ xả mồi, số may mắn trên cỏ bốn lá
CAST, TIMES, GIFT = (452, 1315), (611, 1239), (804, 1375)   # nút tròn, hệ số nhân, ô Phần thưởng
RODS, BUBBLE = (slice(1413, 1465), slice(340, 530)), (slice(1212, 1264), slice(574, 650))   # chỗ ghi số cần, hệ số nhân
BAR = slice(1040, 1091)                   # mấy hàng có thanh kéo cá
CALM, ASIDE = (230, 1430), (25, 1000)     # chạm để đóng màn kết quả: phải ở dưới hẳn khung con cá, chạm trong khung thì game không đóng; bảng lạ thì chạm sát mép, tránh trúng nút mua
PINBALL, BACK = (807, 1500), (70, 1507)   # nút sang màn Pinball, mũi tên ở màn xếp đội hình
LEFT, RIGHT = 258, 673      # con trượt chạy qua chạy lại giữa hai chỗ này
LOOP = 2 * (RIGHT - LEFT)   # một vòng chạy đi rồi chạy về
SPEED, SPEEDS = 296, np.arange(120, 481, 12.0)   # điểm ảnh mỗi giây lúc máy rảnh; các vận tốc để thử
LAG = 0.12                  # từ lúc bấm tới lúc thấy kết quả ít nhất chừng này giây, vì game còn phải vẽ lại hình; tool tự đo thêm từ lần thả cần đầu tiên
AIM = 0.15                  # nhắm sớm hơn chính giữa bao nhiêu phần của vùng vàng: lệnh bấm trễ thì trôi quá, game rớt khung hình thì lại chưa tới
STUCK, LOST = 60, 240       # quá chừng này giây một khúc không đổi, hoặc không thấy màn câu cá, là kẹt
AGAIN, ENOUGH = 4, 280      # gỡ kẹt liền mấy lần mà chưa câu thêm được con nào thì mỗi lần sau nghỉ 5 phút; chừng một ngày thì thôi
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
    hsv = cv2.cvtColor(img[BAR, 225:700], cv2.COLOR_BGR2HSV)
    gold = np.flatnonzero(cv2.inRange(hsv[39:], (22, 130, 170), (36, 255, 255)).mean(0) > 127)
    red = cv2.inRange(hsv[:36], (0, 150, 130), (9, 255, 255)) | cv2.inRange(hsv[:36], (172, 150, 130), (180, 255, 255))
    if len(gold) < 10 or not 300 < cv2.countNonZero(red) < 1500:   # con trượt rộng chừng 52, che gần hết vùng vàng hẹp
        return None
    return 225 + np.average(np.arange(red.shape[1]), weights=red.sum(0)), 225 + int(gold[0]), 225 + int(gold[-1])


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


def timer(img):
    """Đồng hồ đen đếm ngược dưới cỏ bốn lá, chỉ có trong lúc mồi còn tác dụng: (mép trên, mép dưới), None nếu không có.
    Có đồng hồ thì chừng 40 hàng liền có nhiều điểm đen, không có thì nhiều nhất 18 hàng."""
    rows = (cv2.inRange(img[CLOCK], (0, 0, 0), (60, 60, 60)).mean(1) > 56).astype(np.uint8)
    rows = cv2.morphologyEx(rows[:, None], cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8)).ravel()
    edge = np.flatnonzero(np.diff(np.r_[0, rows, 0]))
    top, low = max(zip(edge[::2], edge[1::2]), key=lambda run: run[1] - run[0], default=(0, 0))
    return (CLOCK[0].start + int(top), CLOCK[0].start + int(low)) if low - top > 27 else None


def offered(img):
    """Người chơi đang mở bảng xả mồi. Mở thì chỗ này xanh lá hơn 80%, không mở thì là mặt hồ, 0%."""
    return share(img[OFFER], (35, 120, 120), (80, 255, 255)) > 0.5


def bagged(area, size=1.0):
    """Trong khúc ảnh này có hình bịch mồi. Đo trên hình thật: có thì khớp từ 0,8 trở lên, không có thì cao nhất 0,43."""
    return cv2.minMaxLoc(cv2.matchTemplate(area, cv2.resize(BAG, None, fx=size, fy=size), cv2.TM_CCOEFF_NORMED))[1] > 0.62


def glide(path, usual=SPEED):
    """(vận tốc, đang ở đâu trên vòng chạy đi rồi chạy về) của con trượt, None nếu chưa rõ hoặc nó đang đứng yên.

    Game nhích con trượt theo từng khung hình: máy bận thì nó lúc đứng lúc vọt và chậm đi, tin mấy ảnh cuối là đoán sai. Nên thử từng vận tốc,
    xem đường chạy đều nào khớp nhất với khúc vừa rồi. usual: vận tốc của lần trước, khớp ngang nhau thì chọn cái gần nó.
    """
    near = [p for p in path if path[-1][0] - p[0] < 0.6]
    near = near[::-1 - len(near) // 12][::-1] if len(near) > 3 else path[-4:]   # chừng chục ảnh là đủ
    if len(near) < 4 or not 0.09 < near[-1][0] - near[0][0] < 0.9 or np.ptp([x for t, x in near if near[-1][0] - t < 0.15]) < 3:
        return None
    t, x = np.array(near).T
    run, x, n = SPEEDS[:, None] * (t[-1] - t), x - LEFT, len(x)
    spots = np.hstack([x + run, LOOP - x + run]) % LOOP   # ảnh đó chụp lúc đang chạy đi, hay đang chạy về, thì bây giờ nó ở đâu
    off = (spots[:, None] - spots[:, :, None] + LOOP / 2) % LOOP - LOOP / 2   # với từng vận tốc, từng chỗ đoán: các ảnh lệch bao nhiêu
    off = np.where(abs(off[..., :n]) < abs(off[..., n:]), off[..., :n], off[..., n:])
    miss = np.minimum(abs(off), 50).mean(2)
    v, i = np.unravel_index((miss + 0.06 * abs(SPEEDS - usual)[:, None]).argmin(), miss.shape)
    if miss[v, i] > 13:
        return None
    return SPEEDS[v], spots[v, i] + off[v, i][abs(off[v, i]) < 25].mean()


# ---- đọc ----
def record(text):
    p = plain(text)
    return next((kind for kind, keys in RECORDS.items() if any(k in p for k in keys)), None)


def rare(hue):
    return "đỏ" if hue < 12 or hue > 168 else "vàng" if hue < 40 else "xanh" if hue < 125 else "tím"


def fish_name(text):
    names = {plain(n): n for n in FISH}
    close = difflib.get_close_matches(plain(text), names, 1, 0.75)
    return names[close[0]] if close else text.strip(" -.'|—一丨")   # vạch trang trí cạnh tên hay bị đọc thành chữ 一


class Fisher:
    def __init__(self, device, reader, log=print, limit=0, times=0, keep=0, claim=False, bait=False):
        """limit: câu bao nhiêu cần thì dừng, times: hệ số nhân, keep: chừa lại bao nhiêu cần, 0 là không đặt.
        claim: tự nhận quà ở các mốc, bait: chỉ câu lúc mồi còn tác dụng."""
        self.device, self.reader, self.log = device, reader, log
        self.limit, self.times, self.keep, self.claim, self.bait = limit, times, keep, claim, bait
        self.stopped, self.starting = False, 3   # starting: vừa bấm Bắt đầu, còn được đăng nhập lại mấy lần
        self.inside, self.tried, self.looked, self.opens = False, [], 0, 0   # đã chắc là màn câu cá; các ô sự kiện đã mở nhầm; số lần tìm; lúc sự kiện mở
        self.state, self.since = None, 0        # đang ở khúc nào, từ lúc nào
        self.seen, self.acted, self.peek, self.x_since = 0, 0, 0, None   # lúc cuối thấy màn câu cá, lúc cuối bấm, xem game còn mở, nút X hiện
        self.now, self.rods, self.shown = None, None, None   # hệ số nhân trong game; số cần theo phép trừ; số cần đọc lần trước
        self.open, self.paged, self.pulled = False, False, None    # đang câu dở; đã thấy bảng kết quả của lần câu này; lúc bắt đầu kéo đã trúng, trượt mấy cú
        self.void, self.shut, self.dull = 0, 0, 0   # số lần thả cần không được, đóng bảng chưa được, nút cứ xám
        self.gift_at, self.gifts, self.rescued = 0, 0, 0   # từ lần câu nào thì ngó lại quà; số mốc vừa nhận; đã mở lại game mấy lần
        self.escape = Escape(self, None if TRUNG else self.rescue, lambda: time.perf_counter())   # tự gỡ màn lạ và ghi nhớ, xem learn.py
        self.calls, self.lags, self.hits, self.misses = [], [], 0, 0   # lệnh bấm chạy mất bao lâu, bấm xong bao lâu thì thấy trúng
        self.pace = SPEED   # con trượt dạo này chạy nhanh chừng nào
        self.done, self.used, self.lost, self.lost_row = 0, 0, 0, 0   # đã câu mấy lần, tốn mấy cần, mất mấy con, mất mấy con liền
        self.catch, self.records, self.best = Counter(), Counter(), (0, "")
        self.bags, self.baited, self.img = 0, 0, None   # đang có mấy bịch mồi, đã câu được mấy bịch; ảnh vừa nhìn
        self.asked = False   # đã xem bảng lạ đang mở có phải bảng mồi câu không
        self.offer, self.busy = False, 0   # bảng xả mồi đang mở; tới lúc này thì người chơi còn đang xả, chưa thả cần
        self.until, self.gone = 0, 0   # mồi còn tác dụng tới lúc nào, 0 là chưa thấy ai xả; đồng hồ tắt từ lúc nào
        self.meal, self.ticked = None, False   # đang "chờ" người ta xả mồi hay đang "câu"; đã từng thấy đồng hồ xả mồi chưa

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
        if SHELF[0].start < at[1] < SHELF[0].stop and SHELF[1].start < at[0] and self.img is not None and bagged(self.img[SHELF]):
            return self.wait(0.5)   # trúng ô bịch mồi: chưa được người chơi cho phép thì không bao giờ bấm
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
                    self.escape.caught(e, failed, {"nhìn lại từ đầu": self.again, "ra khỏi hồ rồi vào lại" if TRUNG else "tắt game mở lại": self.rescue})
        except Stop as e:
            self.log("Đã dừng." if self.stopped else f"Dừng: {e}")
        self.log(self.summary())

    def again(self):
        self.seen = self.acted = self.since = time.perf_counter()

    def step(self, img):
        now, state = time.perf_counter(), button(img) if img.shape[:2] == SIZE else None
        self.img = img if img.shape[:2] == SIZE else None
        if state != self.state:
            self.state, self.since = state, now
        if not state:
            return self.other(img)
        self.shut, self.x_since, self.starting, self.asked = 0, None, 0, False
        self.escape.home()
        if state == "xanh":
            self.dull = 0
            self.cast(img)
        elif now - self.since > STUCK:
            return self.rescue()
        elif state == "xám" and not self.open and not self.void and (left := self.number(img[RODS])) is not None:
            self.wait(0.15)   # chưa bấm thả mà nút đã xám, vẫn hiện số cần: chưa phải đang chờ cá
            if now - self.since > 5:   # xám hoài: hết cần, hay không đủ cần cho hệ số nhân đang đặt
                if left <= self.keep or self.dull > 8:
                    raise Stop("hết cần câu.")
                self.dull += 1
                self.go(TIMES)
        else:
            self.hooked()
            if state == "tím":
                self.pull(img)
            else:
                self.wait(0.15)
        self.seen = self.acted = time.perf_counter()

    def rescue(self, why="màn hình lạ, chưa biết xử lý."):
        """Kẹt: tắt game mở lại. Bản Trung tắt game là phải gõ lại mật khẩu nên chỉ ra khỏi hồ rồi vào lại.
        Mấy lần liền vẫn chưa câu được thì nghỉ lâu hơn rồi thử tiếp, vì có khi mất mạng hay game bảo trì cả tiếng."""
        if self.rescued >= ENOUGH:
            raise Stop(why)
        if self.rescued >= AGAIN:
            if self.rescued == AGAIN:
                self.log(f"Gỡ kẹt {AGAIN} lần liền chưa được, từ giờ cứ 5 phút tool thử lại một lần.")
            self.wait(300)
        if not TRUNG:
            self.log("Bị kẹt, tool tắt game rồi mở lại.")
            self.device.close(GAME)
        elif self.state:
            self.log("Bị kẹt, tool ra khỏi hồ rồi vào lại.")
            self.device.tap(*CLOSE)
        self.rescued, self.inside, self.open, self.state, self.shut, self.peek, self.void = self.rescued + 1, False, False, None, 0, 0, 0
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
        if self.open:
            self.settle()
        self.stock(img)
        self.gifts = 0
        if self.yielding(img) or self.bait and not self.fed(img):
            return None
        if self.claim and has_gift(img) and self.done >= self.gift_at:
            self.gift_at = self.done + 10   # mở ra mà không có gì để nhận thì 10 lần câu nữa mới ngó lại
            return self.go(GIFT)
        if self.limit and self.used >= self.limit:
            raise Stop(f"đã câu {self.used} cần, đủ số đã đặt.")
        rods, now = self.count(img), self.multiplier(img) or self.now
        if rods is not None and rods <= self.keep:
            raise Stop(f"còn {rods} cần câu, đúng số muốn giữ lại." if self.keep else "hết cần câu.")
        want = self.times or now   # 0: cứ để như trong game, gần hết cần mới tự hạ
        if want and rods is not None:
            want = min(want, rods - self.keep)
        if want and self.limit:
            want = min(want, self.limit - self.used)
        if self.times and (self.now is None or now != self.now) or now and now > want:
            return self.set_times(want)
        if now != self.now:
            self.now = now
            self.log(f"Hệ số nhân x{now}" + (f", còn {rods} cần." if rods else "."))
        if self.void > 1 and now is None and self.unveil(img):
            return None
        if self.void >= 4:
            if rods:
                return self.rescue("còn cần mà bấm thả không được.")
            raise Stop("bấm thả cần mà game không câu, chắc là hết cần.")
        self.void += 1
        self.device.shell([])   # đang mở app khác thì báo lỗi ở đây, khỏi bấm
        sent = time.perf_counter()
        self.device.hit(*CAST).wait(9)
        self.calls = self.calls[-4:] + [time.perf_counter() - sent]
        while button(self.device.screenshot()) == "xanh":
            if time.perf_counter() - sent > 1.5:   # mạng chậm: chờ thêm, mỗi lần lâu hơn
                return self.wait(2 * self.void - 2)
            self.wait(0.08)

    def settle(self):
        """Về lại nút xanh mà chưa ghi được con nào: mất cá, hoặc bảng kết quả tự đóng trước khi đọc kịp."""
        self.open, self.done = False, self.done + 1
        if self.paged:
            self.lost_row = self.rescued = 0
        if self.paged or not self.pulled:   # chưa phải kéo thì không mất cá được: máy khựng nên không kịp thấy bảng
            self.catch["chưa kịp đọc"] += 1
            self.log(f"Lần {self.done}: được cá, bảng tự đóng trước khi đọc kịp.")
        else:
            self.lost += 1
            self.log(f"Lần {self.done}: mất cá (bấm trúng {self.hits - self.pulled[0]}, trượt {self.misses - self.pulled[1]}).")
        if self.paged:
            return
        self.lost_row += 1
        if self.lost_row >= 8:
            raise Stop("8 lần liền không câu được con nào, xem lại giúp mình.")
        if self.lost_row == 4:   # có khi máy vừa chậm hẳn đi: đo lại độ trễ từ đầu
            self.lags = []

    def hooked(self):
        """Đã thả cần được: trừ số cần."""
        if self.open:
            return
        self.open, self.paged, self.pulled, self.void, self.used = True, False, None, 0, self.used + (self.now or 1)
        self.rods, self.shown = (max(0, n - self.now) if n is not None and self.now else None for n in (self.rods, self.shown))

    def unveil(self, img):
        """Lời nhắc nhận quà cứ che hệ số nhân: nhận quà thì nó mới tắt. True nếu lần nhìn tới sẽ đi nhận."""
        if self.claim or not has_gift(img):
            return False
        self.log("Lời nhắc nhận quà che mất hệ số nhân, tool nhận quà cho nó tắt.")
        self.claim, self.gift_at = True, 0
        return True

    def stock(self, img):
        """Đếm bịch mồi, có thêm thì báo. Chỉ đếm: xả lúc nào, xả bao nhiêu là việc của người chơi."""
        got = self.shelf(img)
        if got in (None, self.bags):
            return
        if got < self.bags:   # bớt đi thì có khi chỉ là bị che thoáng qua
            self.wait(0.5)
        if self.shelf(self.device.screenshot()) != got:   # nhìn hai lần giống nhau mới tin
            return
        more, self.bags = got > self.bags, got
        if more:
            return self.log(f"Bạn đang có {got} bịch mồi, ở ô bịch đỏ bên phải hồ. Tool không tự xả, muốn xả bao nhiêu thì bạn tự bấm.")
        self.log(f"Bạn vừa xả mồi, còn {got} bịch.")
        self.busy = time.perf_counter() + 5   # người ta hay xả mấy bịch liền
        self.until = self.until or time.perf_counter() + 600

    def shelf(self, img):
        """Số ghi ở ô bịch mồi: 0 nếu không có ô đó, None nếu bị che hoặc đọc chưa chắc."""
        if bagged(img[SHELF]):
            return self.number(img[1248:1294, 745:865])
        return None if share(img[SHELF], (0, 0, 235), (180, 30, 255)) > 0.2 else 0   # lời nhắc nhận quà nằm đè lên

    def yielding(self, img):
        """Người chơi đang mở bảng xả mồi hay vừa xả xong một bịch: đứng yên cho họ xả tiếp, nhưng đừng chờ mãi. True là vừa chờ."""
        now, was, self.offer = time.perf_counter(), self.offer, offered(img)
        if self.offer and not was:
            self.busy = now + 10
        if now > self.busy:
            return False
        self.wait(0.3)
        return True

    def feed(self, img):
        """Mồi còn tác dụng mấy giây nữa, theo đồng hồ dưới cỏ bốn lá. 0: có mồi mà không rõ còn bao lâu. None: không có mồi nào."""
        if at := timer(img):
            self.ticked = True
            n = re.sub(r"\D", "", self.line(img, 78, at[0] - 2, 148, at[1] + 2))
            return int(n[:2]) * 60 + int(n[2:]) if len(n) == 4 and int(n) <= 1000 else 0
        return 0 if not self.ticked and self.lucky(img) and self.lucky(self.device.screenshot()) else None

    def lucky(self, img):
        """Số trên cỏ bốn lá lớn hơn 4: cần tốt nhất cũng chỉ cho 4 may mắn, hơn là nhờ mồi. Phòng khi không nhận ra đồng hồ."""
        luck = self.line(img, *LUCK).strip()
        return luck.isdigit() and 4 < int(luck) < 20

    def fed(self, img):
        """Chế độ chỉ câu lúc mồi còn tác dụng. Chưa ai xả thì đứng chờ chứ không tự xả, đang có thì câu, hết giờ thì dừng."""
        now, left = time.perf_counter(), self.feed(img)
        self.gone = 0 if left is not None else self.gone or now
        if left is None and now > self.until:
            if self.until and now - self.gone > 2:   # đang chuyển cảnh thì đồng hồ có khi chưa kịp hiện
                raise Stop("hết giờ xả mồi.")
            if not self.until and not self.meal:
                self.meal = "chờ"
                self.log("Đang chờ xả mồi. Bạn hay người trong đội xả ở ô bịch đỏ bên phải hồ, xả xong là tool câu ngay, hết 10 phút thì dừng. "
                         "Tool không tự xả.")
            self.wait(0.3 if self.until else 1)   # có khi phải chờ mấy tiếng
            return False
        fresh = self.meal == "chờ" and not self.until
        self.until = now + left if left else self.until or now
        if fresh:   # vừa chờ xong: người ta hay xả mấy bịch liền
            self.busy = now + 5
        if self.meal != "câu":
            self.meal = "câu"
            self.log("Mồi đang có tác dụng" + (f", còn {left // 60} phút {left % 60:02d} giây" if left else "") + ". Hết giờ là tool dừng.")
        if now < self.busy or left and left < 3:   # còn hai giây thì thả cần cũng không kịp ăn mồi
            self.wait(0.3)
            return False
        return True

    def player(self, img):
        """Người chơi đang mở bảng mồi câu: để yên cho họ xả, quá một phút thì coi như bỏ quên ở đó. True là vừa chờ."""
        first, self.asked, end = not self.asked, True, time.perf_counter() + 60
        # Nhìn hai lần: vừa bấm Bắt đầu thì trang Câu cá của app điện thoại còn chưa tắt hẳn, trang đó cũng nói về bịch mồi.
        if not first or not all(about_bait(self.reader.read(i())) for i in (lambda: img, self.device.screenshot)):
            return False
        self.log("Bạn đang mở bảng mồi câu, tool đứng chờ bạn làm xong.")
        while time.perf_counter() < end and not button(self.device.screenshot()):
            self.wait(1)
        self.seen = self.acted = time.perf_counter()
        return True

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
        return n if n and re.fullmatch("[1235]0*|250?", str(n)) else None

    def set_times(self, want):
        """Bấm hệ số nhân cho tới số cần dùng. Game không có số đó thì lấy số lớn nhất nhỏ hơn nó."""
        seen, hidden = [], 0
        while len(seen) < 25 and hidden < 12:
            img = self.device.screenshot()
            if button(img) != "xanh":
                return
            now = self.multiplier(img)
            if now is None and max(share(img[BUBBLE], (10, 150, 180), (30, 255, 255)),   # từ x200 thì màu tím
                                   share(img[BUBBLE], (125, 90, 130), (165, 255, 255))) < 0.25:   # có lời nhắc đang che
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
        if hidden >= 12 and self.unveil(img):
            return
        if hidden < 12 or share(img[BUBBLE], (0, 0, 235), (180, 30, 255)) > 0.4:
            raise Stop("không đọc được hệ số nhân, bạn mở ô Phần thưởng nhận quà rồi chạy lại giúp mình.")
        self.now = 1   # game chưa cho nhân: mỗi lần câu tốn 1 cần

    # ---- kéo cá ----
    def pull(self, img):
        if bar(img):
            self.reel(img)
        elif biting(img):
            self.device.hit(*CAST).wait(9)
            self.wait(0.35)   # chờ bảng "Kéo cần đi!" tắt hẳn, bấm thừa vào lúc thanh vừa hiện là bị trừ giây
        else:
            self.wait(0.05)

    def watch(self, img):
        """Chụp lại thanh kéo cá. Trả về (ảnh, nó được chụp vào lúc nào): đâu đó giữa lúc hỏi và lúc nhận."""
        asked = time.perf_counter()
        img = self.device.rows(img, BAR)
        return img, (asked + time.perf_counter()) / 2

    def reel(self, img):
        """Canh con trượt tới giữa vùng vàng thì bấm, tới khi thanh biến mất."""
        self.pulled = self.pulled or (self.hits, self.misses)
        path, zone, clear, old = [], None, False, None   # old: vùng vàng của cú bấm trước mà bấm xong không thấy gì đổi
        last = start = now = time.perf_counter()
        while now - last < 0.8 and now - start < STUCK:
            self.check()
            img, now = self.watch(img)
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
            left = self.due(path, lo, hi, time.perf_counter() - now) if clear else None
            if left is not None and left < 1.3 * (now - path[-2][0]):   # tới lượt chụp sau là lỡ mất
                time.sleep(left)
                self.judge(old, zone)
                old = None if self.press(img, lo, hi) else zone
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
        """Độ trễ của cú bấm, theo các lần gần đây. Mới câu thì theo lệnh bấm chạy mất bao lâu lúc thả cần.
        Nghiêng về số nhỏ vì máy khựng chỉ làm trễ thêm chứ không sớm hơn."""
        call = max([LAG, *sorted(self.calls)[(len(self.calls) - 1) // 2:][:1]])   # máy có lệnh bấm chạy rất nhanh thì game vẫn cần chừng LAG
        last = sorted(([call] * 2 + self.lags)[-9:])
        return last[len(last) * 2 // 5]

    def due(self, path, lo, hi, age=0.0):
        """Bao lâu nữa thì bấm để con trượt rơi vào khoảng giữa vùng vàng, None nếu chưa rõ nó đang chạy thế nào.
        age: ảnh cuối trong path chụp cách đây bao lâu.

        Coi một vòng qua lại như đường thẳng dài gấp đôi thanh. Nhắm hơi sớm, vì máy khựng thì con trượt chỉ có trôi quá.
        """
        now = glide(path, self.pace)
        if not now:
            return None
        v, x = now
        self.pace += (v - self.pace) / 20
        part, x = (hi - lo) * AIM, x + v * (self.lag() + age)
        gaps = [(mid - part - x) % LOOP for mid in ((lo + hi) / 2 - LEFT, LOOP - (lo + hi) / 2 + LEFT)]
        return 0 if max(gaps) > LOOP - 2 * part else min(gaps) / v

    def press(self, img, lo, hi):
        """Bấm rồi đo xem bao lâu thì thanh lóa sáng hoặc vùng vàng nhảy chỗ: đâu đó giữa hai lần chụp trước và sau lúc đổi.
        Vừa bấm vừa chụp, vì máy chậm thì lệnh bấm chạy cả phần ba giây.

        Trả về True nếu thấy đổi, tức là trúng. Lệnh chạy xong đã lâu mà không thấy gì đổi là trượt.
        """
        sent = before = time.perf_counter()
        tap, end = self.device.hit(*CAST), None
        while before - sent < 1.5 and (end is None or before - end < 0.4):
            img, now = self.watch(img)
            at = bar(img)
            if not at or at[1] < lo - 8 or at[2] > hi + 8:
                self.lags.append((before + now) / 2 - sent)
                self.hits += 1
                return True
            if end is None and tap.poll() is not None:
                end = now
            before = now
            time.sleep(0.005)
        if end:   # trượt thì cũng biết thêm lệnh bấm trên máy này chạy mất bao lâu
            self.calls = self.calls[-4:] + [end - sent]
        return False

    # ---- kết quả ----
    def result(self, img):
        """Màn hình bị tối: màn kết quả thì đọc, ghi nhật ký rồi đóng lại, bảng lạ thì đóng lại."""
        self.paged = True
        begin, wait = time.perf_counter(), 2.5 if self.open else 0
        while True:
            name, kg, kind, color = self.read(img)
            lasted, gift = time.perf_counter() - begin, name in (None, BAIT) and not kg   # quà thì không có cân nặng
            if color and kg and kind is not None or lasted >= wait or gift and lasted > 1:
                break
            self.wait(0.25)   # chữ chưa hiện đủ
            img = self.device.screenshot()
            if not dark(img):
                if gift and self.open:   # bảng quà chỉ hiện chừng một giây rồi tự đóng
                    self.note(name, kg, kind, color)
                return
        if self.open and color:
            self.note(name, kg, kind, color)
        if not color and self.player(img):
            return
        self.shut += 1
        if not color and system_notice(self, img):
            return
        if self.shut % 5:
            return self.go(CALM if color else ASIDE)
        word = go_on(img, self.reader.read(img))   # chạm không đóng được: tìm nút xanh như Nhận Ngay
        self.go((int(word.x), int(word.y)) if word else CLOSE)

    def read(self, img):
        """(tên, cân nặng, kỷ lục, độ hiếm). Độ hiếm "" là không phải màn kết quả, kỷ lục None là chưa đọc ra. Quà thì tên là None, bịch mồi thì thay cân nặng bằng mấy bịch."""
        hue, sat, light = np.median(cv2.cvtColor(img[640:760, 20:90], cv2.COLOR_BGR2HSV).reshape(-1, 3), axis=0)
        if light < 150 or sat < 120:   # nền tối: cá xanh không phá kỷ lục, hoặc quà. Nền nhạt: bảng khác
            reward = self.label(img, (90, 200, 820, 290), "Phần Thưởng|Rewards")
            if reward and bagged(img[790:950, 360:540], 1.15):
                return BAIT, self.number(cv2.resize(img[934:1018, 370:530], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)), "", "xanh"
            kg = self.weight(img[915:978, 232:652])
            hue, sat, light = np.median(cv2.cvtColor(img[600:680, 275:300], cv2.COLOR_BGR2HSV).reshape(-1, 3), axis=0)   # quầng sáng quanh con cá không phá kỷ lục
            return "" if kg or not reward else None, kg, "", (rare(hue) if min(sat, light) > 90 else "xanh") if reward else ""
        color = rare(hue)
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
        gift = name == BAIT or not name and kg is None
        self.open, self.rescued = False, 0
        self.escape.well()
        self.done, self.lost_row = self.done + 1, 0
        self.catch[name if name == BAIT else "quà" if gift else color] += 1
        left = ("" if self.rods is None else f", còn {self.rods} cần") + (f", có {self.bags} bịch mồi" if self.bags and name != BAIT else "")
        if self.bait and (more := int(self.until - time.perf_counter())) > 0:
            left += f", mồi còn {more // 60}:{more % 60:02d}"
        if name == BAIT:
            self.baited += kg or 1
            return self.log(f"Lần {self.done}: CÂU ĐƯỢC {kg or 1} BỊCH MỒI{left}.")
        if gift:
            return self.log(f"Lần {self.done}: được quà{left}.")
        text = f"{name or 'cá'} {kg:.2f} kg".replace(".", ",") if kg else f"{name or 'cá'} (không đọc được cân nặng)"
        self.best = max(self.best, (kg or 0, text))
        self.records[kind or ""] += 1
        self.log(f"Lần {self.done}: {text}, {color}{left}." + (f" KỶ LỤC {kind.upper()} MỚI!" if kind else ""))

    def summary(self):
        got = ", ".join(f"{n} {'lần được ' + c if c in ('quà', BAIT) else 'cá ' + c}" for c, n in self.catch.most_common())
        new = ", ".join(f"{n} {kind}" for kind, n in self.records.most_common() if kind)
        return (f"Đã câu {self.done} lần" + (f", tốn {self.used} cần" if self.used else "") + (f": {got}" if got else "") + (f", mất {self.lost}" if self.lost else "") + "."
                + (f" Bịch mồi: câu được {self.baited}, đang có {self.bags}, tool không xả bịch nào." if self.baited or self.bags else "")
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
            if away(self.device):
                self.log("Game chưa mở, tool tự mở.")
                self.device.open(GAME)
                self.peek += self.escape.opening()
                return self.wait(5)
        if not upright:
            if now - max(self.seen, self.escape.opened) > (PATIENCE if self.done else 60):   # câu được rồi thì màn hình đúng rồi, chỉ là máy khởi động lại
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
        if lasted < (0.5 if self.gifts else 2.5) or self.inside and not self.gifts and self.player(img):
            return None
        if self.titled(img):
            if self.number(img[RODS]) == 0:
                raise Stop("hết cần câu.")
            if lasted > 20:
                if self.rescued >= AGAIN:
                    raise Stop("không nhận ra nút thả cần, bạn xem giúp mình.")
                self.rescue()
            return None
        self.x_since = None
        return CLOSE

    def entrance(self, img):
        """Ô sự kiện câu cá ở cột bên phải màn Pinball: tìm hình con cá, không thấy thì tìm bong bóng ghi số cần ở góc trên bên phải."""
        page, _, low, pin = spread(self.device, img)
        _, score, _, (_, y) = max((cv2.minMaxLoc(cv2.matchTemplate(page[180:1200 + low, 700:900], tile, cv2.TM_CCOEFF_NORMED)) for tile in TILES),
                                  key=lambda found: found[1])
        if score > 0.7:
            spots = [y + 250]
            words = self.reader.read(page[y + 190:y + 340, 700:900])
            if find(words, "Lập Đội|Team Up") and self.early(words):
                return None
        else:
            words = self.reader.read(page[180:900 + low, 700:900])
            spots = [int(w.y) + 236 for w in words if w.x > 140 and re.fullmatch(r"\d[\d.,]*[KkMm]?", w.text.strip())]
        spots = [y for y in spots if all(abs(y - t) > 60 for t in self.tried)]
        self.looked += 1
        if spots:
            self.tried.append(spots[0])
            return 818, spots[0], *pin
        if self.looked > 6:
            raise Stop("chưa vào được Cuộc Thi Câu Cá. Bạn mở sự kiện lên, game đòi lập đội thì lập đội trước, rồi bấm Bắt đầu.")
        return None

    def early(self, words):
        """Ô sự kiện còn ghi "Lập Đội" và đếm ngược: chờ tới lúc mở. False là tới giờ rồi mà nó vẫn ghi vậy, cứ vào xem."""
        now = time.perf_counter()
        left = next((w.text.strip() for w in words if re.fullmatch(r"(\d+:)?\d+:\d\d", w.text.strip())), None)
        if left and (not self.opens or now < self.opens - 120):   # sát giờ thì thôi đọc lại, kẻo nhầm với đồng hồ đếm tới lúc sự kiện hết
            if not self.opens:
                self.log(f"Sự kiện câu cá còn {left} nữa mới mở. Bạn cứ để đó, tới giờ tool tự vào câu.")
            self.opens = now + 30 + sum(int(n) * 60 ** i for i, n in enumerate(reversed(left.split(":"))))
        if now > self.opens:
            return False
        self.wait(20)
        self.seen = self.acted = time.perf_counter()
        return True
