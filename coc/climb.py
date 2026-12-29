"""Tự qua ải: nhìn xem game đang ở màn nào rồi làm đúng một việc của màn đó, xong lại nhìn tiếp.

Màn xếp đội hình: sắp đội rồi bấm Chiến Đấu. Thắng: bấm Tiếp Tục. Thua: bấm Thử Lại.
Đội của critterformations.com đánh trước, mỗi đội mấy trận; không qua thì tới đội khác, đội tự xếp (xem guess.py).
"""
import json
import re
import time

import cv2
import numpy as np

from . import arrange, formation, guess
from .ban import GAME, MARK, OTHER, TRUNG, keys
from .engine import Stop
from .learn import CROSS, PATIENCE, Escape, Trouble, corner, glow
from .vision import Word, find, plain

LEARNED = formation.HERE / f"da-hoc{MARK}.json"   # {ải: {"thắng": [đội], "thua": [đội], "còn": {thứ tự đội thua: [giây]}, "cấp": cấp thú lúc thua}},
# mỗi đội là {"hàng,cột": dòng thú}, giây là đồng hồ còn mấy giây lúc thua: càng ít là càng suýt thắng
FIGHT, NEXT, RETRY = (705, 1505), (730, 1490), (328, 1386)
PINBALL = (807, 1500)                 # nút sang màn Pinball
HOME, MAP = (90, 1510), (450, 1410)   # nút Chiến Đấu ở màn chính, ở bản đồ
SIZE = (1600, 900)                    # cao, rộng
CLOCK = slice(22, 76), slice(789, 890)   # đồng hồ đếm ngược của trận đang đánh
CLOSE = (450, 1542)                   # nút X dưới đáy các bảng
AUTO, HIDE = (834, 847), (450, 1519)   # nút A ở màn xếp đội (vàng là đang bật), nút Quay lại cho trận chạy ngầm
DONE = (450, 1332)                    # nút Xác Nhận ở bảng kết quả tổng tiến công
NAMES = ["tongtan", "tongtien", "tancong", *keys("tong_cong")]   # game gọi là "Tổng Tấn Công"
RESTART = (450, 1096)                 # nút ở bảng Thông Báo Hệ Thống
BACK = (70, 1505)                     # mũi tên quay ra ở màn xếp đội
OUT = {"màn chính": PINBALL, "bản đồ": CLOSE, "bản đồ vàng": CLOSE, "xếp": BACK, "thắng": NEXT, "thua": RETRY, "đánh": HIDE}   # đường về màn Pinball
# Chữ ở hàng nút dưới đáy: (hàng trên, hàng dưới, [(chữ, trái, phải)]). Đọc ra một nút là đủ biết màn nào.
FOOT = {"bản đồ vàng": (1410, 1456, [("Liên Minh", 740, 870), ("Chiến Báo", 190, 322), ("Phần Thưởng", 570, 706), ("Cửa Hàng", 25, 151)]),
        "nhà": (1535, 1586, [("Săn Vàng", 385, 515), ("Chế Độ", 207, 335), ("Chiến Đấu", 28, 160)])}
LACK = 2        # đội hình trên tatariwiki.com mà mình thiếu quá 2 con thì bỏ qua
FRESH = 0.07    # ở ải khó, đội trên trang chưa đánh thì 100 lần được chừng 7 lần qua (đo trên 54 trận)
TIRED = 5       # đội thua chừng này trận ở một ải thì chỉ còn tin một nửa, 10 trận còn một phần năm
GROWN = 1.03    # thú lên cấp quá 3% so với lúc thua thì coi các trận thua cũ không còn đúng
STRANGE = 8     # quá chừng này giây không thấy màn quen thì xem game có còn mở không
AWAY = 120      # ải trùm không chạy ngầm được: chừng này giây chưa nhìn màn Pinball thì thua xong ghé ra xem có loa không
BLIND = 20      # trận chạy ngầm mà chừng này giây không đọc được ô nhỏ thì vào xem
BAR = 72        # thanh máu của trùm dài chừng này điểm ảnh khi còn đầy
FOE = 66         # thanh máu của địch ở ô nhỏ dài chừng này điểm ảnh khi còn đầy
LONGEST = 240   # không trận nào dài tới chừng này giây
STILL = 20      # đồng hồ của trận đứng yên chừng này giây là không còn đang đánh nữa
IDLE = 600      # chừng này giây mà không đánh thêm được trận nào là tool đang chạy vòng vòng
REST = 1800     # chạy song song mà đánh hoài không qua được ải thì nghỉ đánh chừng này giây, chỉ canh tổng tiến công
RETRIES = 10    # nghỉ xong thì đánh thêm chừng này trận, vẫn không qua thì nghỉ tiếp


def green(img, y1, y2, x1=540, x2=870):
    """Tỷ lệ màu xanh lá ở chỗ một cái nút, thường là nút bên phải."""
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (35, 150, 150), (75, 255, 255)).mean() / 255


def bars(img, sides, most=100):
    """Các nút xanh lá cao dưới most điểm, có hai bên ở sides: [y giữa nút]. Chỉ nhìn hai bên vì giữa nút là chữ."""
    solid = np.ones(len(img), bool)
    for x1, x2 in sides:
        solid &= cv2.inRange(cv2.cvtColor(img[:, x1:x2], cv2.COLOR_BGR2HSV), (35, 150, 150), (75, 255, 255)).mean(axis=1) > 200
    edge = np.flatnonzero(np.diff(np.r_[False, solid, False]))
    return [int(a + b) // 2 for a, b in zip(edge[::2], edge[1::2]) if 35 < b - a < most]


def auto_on(img):
    hsv = cv2.cvtColor(img[820:875, 800:870], cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (20, 100, 190), (35, 255, 255)).mean() / 255 > 0.1


def boss_health(img):
    """Thanh máu cam trên đầu con trùm còn bao nhiêu phần, None nếu không thấy. Lá cây, tia lửa cũng màu cam nên phải có viền tối
    chạy suốt phía trên và phía dưới, chỗ đã mất máu cũng tối. Quái nhỏ thì thanh mỏng và ngắn hơn."""
    area, found = img[150:1000], []
    bars = cv2.connectedComponentsWithStats(cv2.inRange(cv2.cvtColor(area, cv2.COLOR_BGR2HSV), (5, 150, 180), (18, 255, 255)))[2]
    light = area.max(axis=2)
    for x, y, w, h, size in bars[1:].tolist():
        if 8 <= y < 830 and x + BAR <= 900 and 3 <= w <= 80 and (7 if w > 8 else 4) <= h <= 12 and size > 0.7 * w * h:
            end, wide, gone = y + h, slice(x + 4, x + BAR - 4), light[y + 2:y + h - 2, x + w + 2:x + BAR - 2] < 75
            rims = (light[y - 3:y], light[y - 8:y - 5]), (light[end:end + 3], light[end + 5:end + 10])   # viền và phần nền sát ngoài viền
            if (all((rim[:, wide].min(0) < 0.6 * out[:, wide].max(0)).mean() > 0.8 for rim, out in rims)   # thanh thật từ 0,98; hình khác tới 0,5
                    and (not gone.size or gone.mean() > 0.8)):
                found.append(w)
    return min(1, max(found) / BAR) if found else None


def foe_health(img):
    """Ô nhỏ của trận chạy ngầm ở màn Pinball: máu của cả đội địch còn bao nhiêu phần, None nếu không thấy."""
    bar = cv2.inRange(cv2.cvtColor(img[1282:1302, 142:224], cv2.COLOR_BGR2HSV), (35, 90, 150), (48, 255, 255))
    return min(1, long / FOE) if (long := int(((bar > 0).sum(0) >= 5).sum())) else None


def passed(old, new):
    """Từ ải old tới ải new là qua mấy ải, 0 nếu không phải các ải ngay sau đó (đọc nhầm)."""
    (c1, n1), (c2, n2) = (map(int, s.split("-")) for s in (old, new))
    return n2 - n1 if c1 == c2 and 0 < n2 - n1 <= 5 else n2 if c2 == c1 + 1 and n2 <= 5 else 0


def after(stage):
    """Các ải có thể là ải kế tiếp."""
    chapter, number = map(int, stage.split("-"))
    return f"{chapter}-{number + 1}", f"{chapter + 1}-1"


def save(path, data):
    """Ghi ra tệp tạm rồi mới thế vào, lỡ tắt máy giữa chừng cũng không hỏng trí nhớ."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), "utf-8")
    tmp.replace(path)


def away(device):
    """Game không ở trước màn hình. Đang mở game bản kia thì dừng hẳn, vì giả lập đó là của tool kia."""
    front = device.front()
    if front == OTHER:
        raise Stop(f"Giả lập này đang mở game bản {'Việt' if TRUNG else 'Trung'} nên tool dừng để khỏi bấm nhầm. Bấm Bắt đầu lại thì tool tự tìm đúng giả lập.")
    return front not in (GAME, None)   # None là app đang mở dở


def system_notice(tool, img):
    """Bảng "Thông Báo Hệ Thống" của game: xử lý rồi trả về True, không có bảng thì False.

    Tài khoản vừa được mở ở máy khác thì dừng để nhường, chỉ lúc vừa bấm Bắt đầu mới đăng nhập lại (bấm tối đa
    3 lần, vì bảng có khi tắt chậm hoặc game bỏ sót cú bấm). Bảng khác, như mất mạng, thì bấm nút của bảng.
    """
    title = Word(tool.reader.line(img[415:480, 200:700])[0], 0, 0)
    if not find([title], "Thông Báo Hệ Thống|System Notice"):
        return False
    text = plain("".join(w.text for w in tool.reader.read(img[480:1040])))
    if any(k in text for k in ("thietbikhac", "anotherdevice", *keys("may_khac"))):
        if not tool.starting:
            raise Stop("tài khoản vừa được mở ở máy khác, tool nhường cho bạn. Chơi xong thì bấm Bắt đầu lại.")
        tool.log("Tài khoản đang mở ở máy khác, tool đăng nhập lại ở đây.")
        tool.starting -= 1
    tool.go(RESTART)
    tool.wait(4)   # game nạp lại
    return True


def plan_text(goal):
    return {f"{r},{c}": f for (r, c), f in sorted(goal.items())}


def as_team(goal):
    """{ô: dòng thú} viết lại thành đội hình kiểu trên trang."""
    return {"level": None, "team": [[arrange.FORMS[f][0], 0, r + 1, c + 1] for (r, c), f in goal.items()]}


def as_goal(plan):
    """Ngược lại của plan_text."""
    return {tuple(map(int, cell.split(","))): f for cell, f in plan.items()}


class Climber:
    def __init__(self, device, reader, log=print, rounds=0, tries=4, relearn=False, link=2):
        self.device, self.reader, self.log = device, reader, log
        self.rounds, self.tries, self.relearn, self.link = rounds, tries, relearn, link
        self.hand = arrange.Arranger(device, reader, self.check)
        self.stopped, self.done, self.starting = False, 0, 3   # starting: vừa bấm Bắt đầu, còn được đăng nhập lại mấy lần
        self.cards, self.absent = {}, set()
        self.stage, self.expect = None, None              # ải đang đánh, các ải có thể hiện ra tiếp theo
        self.queue, self.team, self.turn = None, None, 0  # các đội hình còn lại, đội đang dùng, là đội thứ mấy
        self.learned = json.loads(LEARNED.read_text("utf-8")) if LEARNED.exists() else {}
        self.rival = None                                 # vừa thua: cấp thú của người đã thắng bằng đội đó
        self.fight, self.begun = None, 0                  # lời báo của trận đang đánh (None là không trong trận), lúc bắt đầu
        self.clock = []                                   # các số đọc được trên đồng hồ của trận đó
        self.boss = None                                  # ải trùm: lần cuối nhìn thì trùm còn bao nhiêu phần máu
        self.shown, self.since, self.seen = None, 0, 0    # số ải đang đọc được, từ lúc nào; lần cuối thấy màn quen
        self.missed = 0                                   # số đội liên tiếp sắp mãi không khớp
        self.peek, self.cross = 0, None                   # lúc nào xem lại game có còn mở không; thấy nút X từ lúc nào
        self.rally = None                                 # canh tổng tiến công trong lúc trận chạy ngầm (xem rally.py)
        self.looked = time.time()                         # lần cuối ở màn Pinball
        self.glance, self.glimpsed = None, 0              # ô nhỏ vừa đọc được gì; lần cuối đọc được trận đang đánh
        self.foot = None                                  # hình chữ "Trại" ở màn Pinball lần đọc trước
        self.last = None                                  # màn quen vừa thấy
        self.login = False                                # đã nhắc người dùng đăng nhập
        self.escape = Escape(self, None if TRUNG else self.reopen)   # tự gỡ kẹt và ghi nhớ, xem learn.py
        self.ticked, self.quick = 0, 0                    # lần cuối đồng hồ của trận nhích; mấy lần bấm nút X mà chưa về màn quen
        self.presses, self.odd = [], None                 # [(màn, chỗ, lúc)] vừa bấm; màn quen mà đang phải tìm lối khác để ra
        self.lively = time.time()                         # lần cuối đánh thêm được một trận
        self.stuck, self.resting = None, 0                # ải đánh hoài không qua; nghỉ đánh tới lúc nào

    def stop(self):
        self.stopped = True

    def check(self):
        if self.stopped:
            raise Stop("")

    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.check()
            time.sleep(0.1)

    def go(self, at, rest=1.2):
        self.device.tap(*at)
        now = time.time()
        self.presses = [p for p in self.presses if p[:2] == (self.last, at) and now - p[2] < 40] + [(self.last, at, now)]
        if len(self.presses) > 9:
            self.presses = []
            raise Trouble(f"bấm mãi không qua được màn '{self.last}'.")
        self.wait(rest)   # chờ game đổi màn, khỏi bấm lần hai

    def run(self):
        self.seen = self.since = self.lively = self.escape.opened = time.time()
        failed = 0
        try:
            while True:
                self.check()
                try:
                    self.step(self.device.screenshot())
                    failed = 0
                except arrange.Gone:   # trận đã bắt đầu hoặc game sang màn khác giữa chừng
                    self.forget()
                except Stop:
                    raise
                except Exception as e:   # trục trặc giữa chừng, kể cả lỗi chưa lường tới: tự chữa rồi chạy tiếp
                    failed += 1
                    self.forget()
                    self.escape.caught(e, failed, self.cures())
        except Stop as e:
            self.log("Đã dừng." if self.stopped else f"Dừng: {e}")
        self.log(self.summary())

    def summary(self):
        return (f"Lần này qua được {self.done} ải" + (f", {self.rally.total()}" if self.rally else "")
                + (f", tự gỡ {self.escape.solved} chỗ kẹt." if self.escape.solved else "."))

    def cures(self):
        """Các cách chữa khi đang làm thì trục trặc, cách nhẹ đứng trước."""
        return {"nhìn lại từ đầu": self.again, "thoát ra vào lại": self.leave_page, "ghi nhớ lại thẻ thú": self.relearn_cards
                } | ({} if TRUNG else {"tắt game mở lại": self.reopen})   # bản Trung mà tắt game thì phải gõ lại mật khẩu

    def again(self):
        self.hand.last, self.missed, self.shown = None, 0, None
        self.since = self.seen = self.lively = time.time()
        if not self.fight:
            self.stage = self.team = None

    def leave_page(self):
        self.again()
        self.odd, self.seen = self.last, self.seen - STRANGE

    def relearn_cards(self):
        self.again()
        self.cards, self.absent, self.relearn = {}, set(), True

    def reopen(self):
        """Tắt game, vòng sau thấy game chưa mở là tự mở lại. Mở lại từ đầu nên trận đang đánh không còn."""
        self.device.close(GAME)
        self.fight, self.expect, self.peek, self.odd = None, None, 0, None
        self.again()
        self.wait(3)

    def forget(self):
        """Đang làm dở thì hỏng: không tin bàn đang nhớ nữa, nhìn lại từ đầu."""
        self.hand.last = None
        if not self.team:
            self.stage = None

    # ---- nhìn ----
    def where(self, img):
        """Tên màn hình đang mở, None là đang đánh, đang chuyển cảnh hoặc màn lạ."""
        if img.shape[:2] != SIZE:
            return None
        if self.last == "nhà" and glow(img) > 150:   # đứng canh loa thì nhìn hoài màn này: khỏi đọc các chỗ khác, chữ còn y nguyên thì khỏi đọc lại luôn
            foot = img[1535:1582, 735:880]
            if self.foot is not None and cv2.absdiff(foot, self.foot).mean() < 2:
                return "nhà"
            if self.label(foot, "Trại"):
                self.foot = foot.copy()
                return "nhà"
        if self.hand.count(img) is not None:
            return "xếp"
        if green(img, 1450, 1530) > 0.5 and self.headed(img[390:560], "Chiến Thắng"):
            return "thắng"
        if green(img, 1350, 1420) > 0.35 and self.headed(img[250:520], "Thất Bại"):
            return "thua"
        if self.label(img[1265:1312, 715:870], "Bản Đồ"):
            return "bản đồ"
        if self.label(img[1535:1582, 735:880], "Pinball"):
            return "màn chính"
        if self.label(img[1490:1546, 410:600], "Quay lại"):
            return "đánh"
        for name in FOOT:
            if self.footed(img, name):
                return name
        return "tổng xong" if self.ended(img) else None

    def ended(self, img):
        """Bảng kết quả tổng tiến công: (chỗ nút Xác Nhận, tên bảng), None nếu không phải. Ô đất không đánh được nữa thì bảng ngắn hơn, nút nằm cao hơn."""
        if green(img, 1290, 1375, 280, 620) > 0.6 and self.label(img[1300:1365, 290:610], "Xác Nhận"):
            return DONE, self.reader.line(img[165:250, 200:800])[0]
        for y in bars(img[560:1290], ((295, 330), (570, 605)), 130):
            y += 560
            if self.label(img[y - 33:y + 33, 290:610], "Xác Nhận"):
                words = self.reader.read(img[max(0, y - 700):y - 45, 120:780])
                if name := next((w.text for w in words if any(k in plain(w.text) for k in NAMES)), None):
                    return (450, y), name
        return None

    def agree(self, img):
        """Bảng kết quả tổng tiến công: ghi lại kết quả rồi bấm Xác Nhận."""
        at, name = self.ended(img) or (DONE, "tổng tiến công")
        if self.rally:
            self.rally.result(img, at, name)
        else:
            self.log(f"   Bấm Xác Nhận ở bảng '{name}'.")
        self.go(at, 0.6)

    def footed(self, img, screen):
        """Hàng nút dưới đáy có phải của màn đó không. Thường chỉ cần đọc một nút; hơn một giây chưa ra màn nào thì đọc cả các nút khác,
        vì pháo hoa, thông báo hay bong bóng chat có khi che mất nút kia."""
        y0, y1, names = FOOT[screen]
        return any(self.label(img[y0:y1, x0:x1], text) for text, x0, x1 in names[:None if time.time() - self.seen > 1 else 1])

    def label(self, area, text):
        return find([Word(self.reader.line(area)[0], 0, 0)], text) is not None

    def headed(self, area, text):
        """Tên màn viết chữ thật to: máy đọc có khi tách nó ra làm hai khúc."""
        words = self.reader.read(area)
        return find([*words, Word(" ".join(w.text for w in words), 0, 0)], text) is not None

    def sure_stage(self, img):
        """Số ải. Đúng ải đang chờ thì tin ngay, ải khác phải giống nhau 4 giây, lúc mới mở tool thì hai lần nhìn."""
        stage = self.hand.stage(img)
        if stage and stage in (self.expect or ()):
            return stage
        if stage != self.shown:
            self.shown, self.since = stage, time.time()
            return None
        lasted = time.time() - self.since
        if stage is None and lasted > 20:
            raise Trouble("không đọc được số ải.")
        return stage if stage and (not self.expect or lasted > 4) else None

    # ---- làm ----
    def familiar(self, screen):
        """Thấy màn quen: hết kẹt, cách vừa gỡ được thì ghi nhớ."""
        now = time.time()
        if now - self.seen > 60:   # vừa xem hết một trận, hay vừa kẹt ở đâu ra: tính giờ lại từ đây
            self.lively = now
        if screen != self.last:
            self.shown, self.since = None, now
        self.last, self.seen, self.starting, self.login, self.quick, self.odd = screen, now, 0, False, 0, None
        self.escape.home()
        if now - self.lively > IDLE:
            self.lively = now
            raise Trouble("mãi không đánh được trận nào.")

    def well(self):
        """Vừa đánh thêm được một trận: mọi thứ đang ổn."""
        self.lively = time.time()
        self.escape.well()

    def known(self, img):
        """Màn quen đang mở. None nếu là màn lạ, hoặc màn quen mà cách thường không ra được nên phải tìm lối khác."""
        screen = self.where(img)
        if not screen or screen == self.odd and not self.escape.naps:   # tìm hết lối rồi thì lại làm như thường
            return None
        self.familiar(screen)
        return screen

    def step(self, img):
        if time.time() < self.resting:
            return self.watch(img)
        screen = self.known(img)
        if screen in ("thắng", "bản đồ", "màn chính"):
            self.hand.fresh = True   # màn xếp đội hình sắp mở ra, danh sách thẻ sẽ đứng ở đầu
        if screen == "xếp":
            self.play(img)
        elif screen == "thắng":
            if self.fight:
                self.win()
            self.expect = self.stage and after(self.stage)
            self.go(NEXT)
        elif screen == "thua":
            if self.fight:
                self.lose()
            self.go(CLOSE if self.overdue() else RETRY)
        elif screen == "đánh":
            if self.rally:
                self.glimpsed, self.glance = time.time(), None
                self.go(HIDE)
            else:
                self.unknown(img)
        elif screen == "tổng xong":
            self.agree(img)
        elif screen == "bản đồ vàng":
            self.go(CLOSE)
        elif screen == "nhà" and self.rally:
            self.outside(img)
        elif screen and self.overdue():
            self.go(CLOSE if screen == "bản đồ" else PINBALL)
        elif screen:
            self.go(MAP if screen == "bản đồ" else HOME)
        else:
            self.unknown(img)

    def watch(self, img):
        """Không đánh ải, đứng ở màn Pinball canh tổng tiến công."""
        screen = self.known(img)
        if not screen:
            return self.unknown(img)
        if screen == "tổng xong":
            return self.agree(img)
        if screen != "nhà":
            return self.go(OUT[screen])
        if not self.rally.turn(img):
            self.rally.guard(2)
        self.well()

    def overdue(self):
        return self.rally and time.time() - self.looked > AWAY

    def outside(self, img):
        """Ở màn Pinball, trận chạy ngầm: canh tổng tiến công và nhìn ô nhỏ, thua thì vào xếp đội khác."""
        self.hand.fresh, self.looked = True, time.time()
        state = self.rally.mini(img)
        sure, self.glance = state == self.glance, state   # hai lần nhìn giống nhau mới tin
        enter = state in ("thua", "trùm")
        if state and not enter:
            self.glimpsed = time.time()
            if state == self.stage:
                self.boss = foe_health(img) or self.boss
            if sure and self.fight and passed(self.stage, state):
                self.advance(state)
        if self.rally.turn(img):
            self.glance = None
        elif enter and not sure:
            self.wait(1)
        elif not enter and time.time() - self.glimpsed < BLIND:
            self.rally.guard(2 if sure else 1)
        else:
            self.go(HOME)   # thắng hay thua thì xem số ải ở màn xếp đội hình là biết

    def advance(self, stage):
        """Trận ngầm đã thắng và game tự đánh tiếp ải sau bằng chính đội đó."""
        team, self.done = self.team, self.done + passed(self.stage, stage) - 1
        self.win()
        self.stage, self.expect, self.team, self.turn, self.queue = stage, (stage,), team, 0, self.choices(stage)
        self.fight, self.begun, self.clock = f"{stage} đánh ngầm tiếp bằng {team[0]['name']}", time.time(), []
        self.boss = None
        self.well()

    def unknown(self, img):
        """Không phải màn quen: đang đánh, đang chuyển cảnh thì chờ, kẹt thì gỡ."""
        if not self.unstick(img):
            self.wait(1 if self.fight and time.time() - self.seen < 15 else 0.4)   # trận nào cũng hơn 15 giây, nhìn thưa cho nhẹ máy

    def unstick(self, img):
        """Trả về True nếu vừa làm gì đó để thoát màn đang kẹt."""
        now, upright = time.time(), img.shape[:2] == SIZE
        quiet = now - self.seen
        if (quiet > STRANGE or not upright) and now > self.peek:
            self.peek = now + 10
            if away(self.device):
                self.log("Game chưa mở, tool tự mở.")
                if not self.device.open(GAME):   # mở lại từ đầu nên trận đang đánh không còn
                    self.fight, self.expect, self.hand.last = None, None, None
                self.peek += self.escape.opening()
                self.wait(5)
                return True
        if not upright:
            if now - max(self.seen, self.escape.opened) > (PATIENCE if self.last else 60):   # từng thấy màn quen thì màn hình đúng rồi, chỉ là máy khởi động lại
                raise Stop("Chạy ải cần giả lập để màn hình dọc 900x1600.")
            return False
        if TRUNG and self.label(img[615:680, 370:530], "密码登录"):
            if not self.login:
                self.log("Game đang đòi mật khẩu. Bạn đăng nhập giúp, vào được game là tool tự chạy tiếp.")
            self.login, self.seen = True, now
            self.fight, self.expect, self.hand.last = None, None, None
            self.wait(10)
            return True
        if system_notice(self, img):
            return True
        fighting = False
        if self.fight and self.last in ("xếp", "đánh", None):   # đang nhìn vào trận, không phải trận chạy ngầm
            numbers = [int(n) for n in re.findall(r"\d+", self.reader.line(img[CLOCK])[0])]
            if numbers and numbers[-1:] != self.clock[-1:]:
                self.ticked = now
            self.clock += numbers
            fighting = now - max(self.ticked, self.begun) < STILL and quiet < LONGEST
            if (self.stage or "").endswith("0"):
                self.boss = boss_health(img) or self.boss
        cross = cv2.matchTemplate(img[1480:1600, 380:520], CROSS, cv2.TM_CCOEFF_NORMED).max() > 0.8
        self.cross = (self.cross or now) if cross else None
        at = CLOSE if cross and now - self.cross > 2 else corner(img) if quiet > 3 else None   # bảng phần thưởng, bảng tin, bảng bán gói quà: đóng lại
        if at and self.quick < 5:
            self.quick += 1
            self.go(at)
            return True
        return not fighting and self.escape.turn(img, self.seen)

    def win(self):
        left = self.left()
        self.log(f"{self.fight}, THẮNG" + (f" lúc đồng hồ còn {left} giây" if left < 999 else ""))
        self.remember("thắng")
        formation.forget(self.stage)
        self.fight, self.team, self.done = None, None, self.done + 1
        if self.rounds and self.done >= self.rounds:
            raise Stop("đủ số ải đã đặt.")

    def left(self):
        """Lúc trận dừng thì đồng hồ còn mấy giây, 999 nếu không đọc được. Tin ba lần đọc cuối, lỡ sai một lần cũng không sao."""
        if len(self.clock) < 3:
            return 999
        end, low = sorted(self.clock[-3:])[1], sorted(self.clock)[2]
        return end if end <= low else end % 10   # còn một chữ số thì hình đồng hồ lọt vào khung, số 8 đọc ra 58

    def timeout(self):
        """Hết giờ mà trùm chưa chết."""
        return self.boss is not None and self.left() <= 5

    def hidden(self):
        """Trận chạy ngầm: không có đồng hồ, chỉ thấy máu của địch ở ô nhỏ."""
        return self.boss is not None and not (self.stage or "0").endswith("0")

    def short(self):
        """Thua cách trận thắng chừng mấy giây: theo đồng hồ, hay theo máu trùm nếu máu cho thấy gần thắng hơn.
        Hết giờ hay chạy ngầm thì đồng hồ không nói lên gì, chỉ tính theo máu của địch."""
        near = self.left() if self.boss is None else round(guess.WIN + 50 * self.boss)
        return near if self.timeout() or self.hidden() else min(near, self.left())

    def lose(self):
        left = self.left()
        self.log(f"{self.fight}, thua" + (f" khi địch còn {self.boss:.0%} máu" if self.hidden() else
                                          f" vì hết giờ, trùm còn {self.boss:.0%} máu" if self.timeout() else
                                          f" lúc đồng hồ còn {left} giây" + (f", trùm còn {self.boss:.0%} máu" if self.boss else "") if left < 999 else ""))
        self.remember("thua")
        self.rival = self.team[0]["level"]
        self.fight, self.team, self.expect = None, None, (self.stage,)

    def grown(self, stage, img):
        """Ghi cấp thú lúc thua. Thú đã mạnh hơn hồi đó thì các trận thua cũ không còn đúng: quên đi, đánh lại từ đội của link."""
        book, level = self.learned[stage], self.read_level(img)
        if not level:
            return
        if level > (old := book.get("cấp", level)) * GROWN:
            self.log(f"   Thú đã từ cấp {old} lên {level}: quên các trận thua cũ ở ải {stage}, đánh lại từ đội của link.")
            for key in ("thua", "còn"):
                book.pop(key, None)
            self.stuck = None
        book["cấp"] = level
        save(LEARNED, self.learned)

    def compare(self, img):
        """Vừa thua: so cấp thú của mình với người đã thắng bằng đội đó."""
        mine, rival, self.rival = self.read_level(img), self.rival, None
        if mine and mine < rival:
            self.log(f"   Thú của bạn cấp {mine}, người thắng bằng đội đó cấp {rival}.")

    def play(self, img):
        """Sắp đội hình của ải đang mở rồi bấm Chiến Đấu."""
        stage = self.sure_stage(img)
        if not stage:
            return self.wait(0.2)
        if self.fight and time.time() - self.begun > 10:   # trận xong mà không kịp thấy màn kết quả
            self.lose() if stage == self.stage else self.win()
            self.done += max(0, passed(self.stage, stage) - 1)   # trận ngầm có thể đã qua liền mấy ải
        if stage != self.stage:
            self.stage, self.expect, self.team, self.turn, self.queue = stage, (stage,), None, 0, self.choices(stage)
        if self.rival:
            self.compare(img)
        if self.turn < 2 and self.learned.get(stage, {}).get("thua"):
            self.grown(stage, img)
        if not self.team and self.turn >= (min(self.tries, RETRIES) if stage == self.stuck else self.tries):
            if not self.rally:
                raise Stop(f"đánh {self.turn} trận chưa qua được ải {stage}. Nâng cấp thú rồi chạy lại.")
            self.log(f"   Đánh {self.turn} trận chưa qua được ải {stage}: nghỉ đánh {REST // 60} phút, vẫn canh tổng tiến công. Nâng cấp thú thì dễ qua hơn.")
            self.stuck, self.stage, self.resting = stage, None, time.time() + REST
            return self.go(BACK)
        if not self.cards:
            self.prepare(img)
        self.team = self.team or self.next_team()
        team, goal, swaps = self.team
        begin = time.time()
        if not self.deploy(goal):
            self.team, self.missed = None, self.missed + 1
            if self.missed > 1:
                raise Trouble("sắp mãi không khớp đội hình nên không đánh.")
            return self.log(f"   Sắp mãi không khớp {team['name']}, đổi đội khác.")
        self.missed = 0
        right = len(goal) - len(swaps) - len(self.hand.unsure)
        self.fight = (f"{stage} trận {self.turn}: {team['name']}, đúng {right}/{len(team['team'])} con, "
                      f"sắp {time.time() - begin:.0f} giây"
                      + (f", tự sửa {self.hand.fixed} con" if self.hand.fixed else "")
                      + "".join(f", bạn chưa có {a} nên dùng {b}" for a, b in swaps)
                      + "".join(f", không nhìn rõ mặt {self.cards[f][4].capitalize()}" for f in self.hand.unsure))
        self.set_auto()
        self.begun, self.clock = time.time(), []
        self.boss = None
        self.begin_fight()
        self.well()
        self.look_ahead()

    def set_auto(self):
        """Có canh tổng tiến công thì bật nút A để trận chạy ngầm được, không thì tắt để tool tự xếp đội từng ải."""
        boss = self.stage.endswith("0")   # ải trùm thì nút A bị khóa
        for _ in range(0 if boss else 2):
            if auto_on(self.device.screenshot()) == bool(self.rally):
                return
            self.go(AUTO)

    def begin_fight(self):
        for _ in range(4):
            self.device.tap(*FIGHT)
            for _ in range(5):   # máy ì thì lâu mới chuyển cảnh, chờ rời hẳn màn xếp đội hình
                self.wait(0.7)
                img = self.device.screenshot()
                yes = find(self.reader.read(img[850:1000]), "Xác Nhận")
                if yes:   # chưa đủ 15 con thì game hỏi lại
                    self.device.tap(yes.x, yes.y + 850)
                elif self.hand.count(img) is None:
                    return
        raise Trouble("bấm Chiến Đấu mà trận không bắt đầu.")

    # ---- đội hình ----
    def next_team(self):
        team = next(self.queue, None)
        if not team:
            raise Trouble(f"chưa trang nào có đội hình cho ải {self.stage}.")
        self.turn += 1
        return team

    def choices(self, stage):
        """(đội, {ô: dòng thú}, [(con thiếu, con thay)]) theo thứ tự nên đánh. Đội của link trước, mỗi đội mấy trận, rồi các đội
        vừa thắng. Vẫn không qua thì trận nào cũng học lại từ các trận đã thua để chọn đội dễ thắng nhất."""
        tried, skip = [], []   # các đội đã biết; các đội sắp mãi không khớp

        def unseen(teams):
            for source, team in teams:
                goal, swaps = self.solve(team["team"])
                if goal not in [g for _, g, _ in tried]:
                    tried.append((team | {"name": f"đội {len(tried) + 1} ({source})"}, goal, swaps))
                    yield tried[-1]

        link = list(unseen(self.linked(stage)))
        for turn in range(self.link):
            for option in list(link):
                if len(self.times(stage, option[1])) <= turn:
                    yield option
                    if len(self.times(stage, option[1])) <= turn:   # sắp mãi không khớp nên chưa đánh: bỏ đội này
                        link.remove(option)
                        skip.append(option[1])
        for option in unseen(self.recent()):
            if not self.times(stage, option[1]):
                yield option
                if not self.times(stage, option[1]):
                    skip.append(option[1])

        list(unseen(self.wiki(stage)))
        people = [goal for _, goal, _ in tried]
        old = [as_goal(plan) for plan in self.learned.get(stage, {}).get("thua", [])]
        list(unseen(("đã đánh trước đây", as_team(goal)) for goal in old if set(goal.values()) <= set(self.cards)))
        while True:
            lost = {id(o): self.times(stage, o[1]) for o in tried}
            think = guess.Guess([(o[1], lost[id(o)]) for o in tried if lost[id(o)]], people)
            chance, hope = {}, {}   # hope: chưa trừ gì vì đã thua, để biết nên sửa đội nào

            def rate(options):
                """Đội tự xếp chưa đánh lần nào thì chỉ tin một nửa. Đội thua càng nhiều trận, càng y như nhau thì càng bớt tin."""
                for o, c in zip(options, think.chances([o[1] for o in options])):
                    new, hope[id(o)] = not lost.get(id(o)), c
                    if not new:
                        c = min(c, guess.again(lost[id(o)]))
                    chance[id(o)] = max(c, FRESH) if new and o[1] in people else c / 2 if new else c / (1 + (len(lost[id(o)]) / TIRED) ** 2)

            rate(able := [o for o in tried if o[1] not in skip])
            if not able:
                return
            best = sorted(able, key=lambda o: hope[id(o)], reverse=True)[:3]
            same = {guess.spots(o[1]) for o in tried}   # chỉ khác thứ tự trong cột thì coi như đội cũ
            ideas = [goal for goal in map(think.improve, [o[1] for o in best]) if guess.spots(goal) not in same]
            rate(own := list(unseen(("tự xếp", as_team(goal)) for goal in ideas)))
            option = max(able + own, key=lambda o: chance[id(o)])
            yield option
            if self.times(stage, option[1]) == lost.get(id(option), []):
                skip.append(option[1])

    def times(self, stage, goal):
        """Các lần đội này thua ở ải này thì đồng hồ còn mấy giây."""
        book, plan = self.learned.get(stage, {}), plan_text(goal)
        found = book.get("còn", {}).get(str(book["thua"].index(plan)), []) if plan in book.get("thua", []) else []
        return [t if t < 999 else 60 for t in found]   # không đọc được đồng hồ thì coi như thua sớm

    def look_ahead(self):
        """Trong lúc đang đánh thì tải sẵn đội hình chương sau, tới nơi khỏi chờ."""
        chapter, number = map(int, self.stage.split("-"))
        if number > 70:
            try:
                formation.chapter(chapter + 1)
            except (OSError, ValueError):
                pass

    def linked(self, stage):
        """Các đội của ải này trên critterformations.com."""
        try:
            return [("link", team) for team in formation.chapter(int(stage.split("-")[0])).get(stage, [])]
        except (OSError, ValueError):
            self.log("   Không tải được đội hình trên link, kiểm tra mạng.")
            return []

    def recent(self):
        """Ba đội vừa thắng gần đây: đội vừa thắng ải trước đem đánh ải sau thì qua 87 trong 93 lần."""
        won = []
        for book in reversed(self.learned.values()):
            won += [plan for plan in book.get("thắng", [])[-1:] if plan not in won]
        return [("vừa thắng gần đây", as_team(as_goal(plan))) for plan in won[:3]]

    def wiki(self, stage):
        """Các đội trên tatariwiki.com, đủ thú và cấp thấp trước."""
        try:
            more = formation.others(stage)
        except (OSError, ValueError):
            self.log("   Không tải được đội hình trên tatariwiki, kiểm tra mạng.")
            return []
        lack = {id(t): len(arrange.solve(t["team"], self.cards)[1]) for t in more}
        more = sorted((t for t in more if lack[id(t)] <= LACK), key=lambda t: (lack[id(t)], t["level"] or 999))
        return [("tatariwiki", team) for team in more]

    def solve(self, team):
        """Con nào chưa có trong trí nhớ thì tìm lại trong thẻ của hệ nó, không có thật mới thay con khác."""
        lost = {f for f in arrange.families(team) if f in arrange.ROLE} - set(self.cards) - self.absent
        if lost:
            codes = {arrange.ROLE[f][0] for f in lost}
            self.cards |= self.hand.scan([e for e, (_, code) in enumerate(arrange.ELEMENTS) if code in codes])
            self.absent |= lost - set(self.cards)
            self.save_cards()
        return arrange.solve(team, self.cards)

    def deploy(self, goal):
        """Sắp bàn thành goal, trả về True khi đúng hết các ô."""
        for turn in range(3):
            self.hand.arrange(goal, self.cards)
            left = self.hand.fix(goal, self.cards)
            if self.hand.fixed:
                self.save_cards()   # lúc kéo lại có thể đã nhớ thêm chỗ mới của thẻ
            if left == 0:
                return True
            self.hand.last = None   # bàn không như tool nhớ, lần sau xếp lại từ đầu
            if turn == 1:
                self.learn()        # vẫn lệch: thứ tự thẻ đã đổi do thú lên cấp
        return False

    # ---- trí nhớ ----
    def prepare(self, img):
        """Lấy trí nhớ về thẻ thú và bàn đang có."""
        if arrange.MEMORY.exists() and not self.relearn:
            self.cards = json.loads(arrange.MEMORY.read_text("utf-8"))
            if not self.hand.same(self.cards):
                self.log("Thẻ thú khác lần trước, chắc là bạn đổi acc.")
                self.cards = {}   # học lại từ đầu, kẻo tưởng acc này cũng có thú của acc kia
        if not self.cards:
            return self.learn()   # ghi nhớ xong thì bàn đã trống
        self.hand.look(img, self.cards)

    def learn(self):
        self.log("Đang ghi nhớ thẻ thú của bạn, chờ một chút.")
        self.cards |= self.hand.learn()   # con nào lần này nhìn sót thì vẫn giữ chỗ cũ
        self.save_cards()
        self.log(f"Đã nhớ {len(self.cards)} dòng thú.")

    def remember(self, result):
        """Tự học: ghi lại đội vừa thắng hay thua ở ải này, thua thì ghi cả lúc đó đồng hồ còn mấy giây."""
        book, plan = self.learned.setdefault(self.stage, {}), plan_text(self.team[1])
        teams = book.setdefault(result, [])
        if plan not in teams:
            teams.append(plan)
        if result == "thua":
            book.setdefault("còn", {}).setdefault(str(teams.index(plan)), []).append(self.short())
        save(LEARNED, self.learned)

    def save_cards(self):
        save(arrange.MEMORY, self.cards)

    def read_level(self, img):
        """Cấp thú ghi trên thẻ, None nếu trang thẻ đang mở không ghi."""
        found = [int(n) for w in self.reader.read(img[985:1330])
                 for n in re.findall(r"\d{2,4}", w.text) if any(k in plain(w.text) for k in ("ap", *keys("cap")))]
        return max(set(found), key=found.count) if found else None
