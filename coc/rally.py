"""Tự tham gia tổng tiến công (bản Trung là 总攻) ở bản đồ Săn Vàng.

Có tổng tiến công mới mà mình chưa xin vào thì nút Săn Vàng ở màn Pinball hiện cái loa xanh. Tool chỉ nhìn
cái loa đó, có loa mới vào bản đồ. Trong lúc đang đánh ải thì cho trận chạy ngầm, ô nhỏ góc trái dưới báo ải đang đánh hay đã thua.
"""
import re
import time
from itertools import cycle

import cv2

from . import formation
from .ban import keys
from .climb import CLOSE, DONE, HIDE, NEXT, PINBALL, RETRY, SIZE, Climber, green
from .engine import is_money
from .fish import dark
from .learn import CROSS
from .vision import picture, plain

GOLD, ZOOM, BACK = (450, 1510), (60, 1230), (70, 1505)   # nút Săn Vàng, kính lúp, mũi tên quay ra
JOIN, EMPTY = (515, 1505), (620, 42)                     # nút Tham Gia; chỗ trống trên cùng, chạm để đóng bảng tin
APPLIED = ["dangch", "dathamgia", *keys("da_xin")]       # chữ trên thẻ mình đã xin vào: "Đang chờ" hay đọc ra "Đang chd"
BOSS = ["boss", *keys("trum")]                           # chữ ở ô nhỏ khi tới ải trùm
HORNS = [cv2.resize(picture(formation.HERE / "loa.png"), None, fx=s / 100, fy=s / 100) for s in range(85, 141, 5)]
AGAIN = 40      # vừa vào ngó xong mà loa vẫn còn thì chờ chừng này giây mới vào lại
GIVE_UP, REST = 3, 1800   # mấy lần liền không vào được bản đồ thì nghỉ chừng này giây rồi mới canh tiếp
LATE = 35       # thẻ còn ít giây hơn thế thì thôi: 28/12 còn 29 giây bấm mãi không ra bảng, mà người mở cũng không kịp duyệt


def horn(img):
    """Loa xanh phập phồng to nhỏ nên phải so với nhiều cỡ."""
    area = img[1370:1510, 270:450]
    return any(cv2.matchTemplate(area, h, cv2.TM_CCOEFF_NORMED).max() > 0.8 for h in HORNS)


def cards(words):
    """Các thẻ tổng tiến công đang đếm lùi trên bản đồ mà mình chưa xin vào: [(x, y của ảnh đại diện, còn mấy giây)]."""
    out = []
    for w in words:
        m = re.fullmatch(r"(\d\d)[:：](\d\d)", w.text.strip())
        near = [v for v in words if m and abs(v.x - w.x) < 60 and -150 < v.y - w.y < 0]
        if m and not any(k in plain(v.text) for v in near for k in APPLIED):
            out.append((w.x, w.y - 48, int(m[1]) * 60 + int(m[2])))
    return out


def covered(x, y):
    """Chỗ này bị bảng xếp hạng hay các nút của bản đồ che, bấm vào là trúng nút đó."""
    return y < 230 or y > 1290 or x < 270 and y < 375 or x > 720 and y < 525 or x < 125 and y > 920 or x > 775 and y > 1170


def hidden(words, img):
    """Thẻ bị thẻ khác đè lên, chỉ còn thấy mấy số giây trong ô đen: [(x, y của mấy số đó)]. Số mạng hạ gục trên bản đồ không có ô đen."""
    out = []
    for w in words:
        if re.fullmatch(r"\d{4}|[:：]?\d{1,2}", w.text.strip()) and not covered(w.x, w.y):
            x, y = int(w.x), int(w.y)
            if (img[y - 13:y + 13, x - 18:x + 18].max(axis=2) < 45).mean() > 0.55:   # ô giờ đo được từ 0,60, các số khác dưới 0,35
                out.append((w.x, w.y))
    return out


class Rally:
    """tool là Climber đang chạy: mượn máy, máy đọc chữ, lời báo và cách chờ của nó."""
    CALM = 4   # đứng ở màn Pinball thì mấy giây nhìn một lần, nhìn dày chỉ nặng máy

    def __init__(self, tool):
        self.tool = tool
        self.next, self.known = 0, []   # trước lúc này thì thấy loa cũng chưa vào; giờ kết thúc của các thẻ đã xử lý
        self.failed, self.joined = 0, 0
        self.shy = []   # giờ kết thúc của các thẻ bấm một lần mà bảng không mở

    def turn(self, img):
        """Đang ở màn Pinball. Có loa thì vào xin tham gia rồi quay ra, trả về True."""
        if time.time() < self.next or not horn(img):
            return False
        self.tool.log("Có loa tổng tiến công, vào bản đồ Săn Vàng.")
        try:
            ok = self.visit()
        finally:
            self.next = time.time() + AGAIN
            self.leave()
        self.failed = 0 if ok else self.failed + 1
        if self.failed >= GIVE_UP:
            self.failed, self.next = 0, time.time() + REST
            self.tool.log(f"{GIVE_UP} lần liền không vào được bản đồ Săn Vàng, chắc mùa giải đang nghỉ. {REST // 60} phút nữa tool canh tiếp.")
        return True

    # ---- nhìn ----
    def mini(self, img):
        """Ô nhỏ ở màn Pinball: số ải đang đánh ngầm, "thua", "trùm" (phải vào xếp đội), None nếu không đọc được."""
        stage = re.fullmatch(r"\D*(\d+-\d+)\D*", self.tool.reader.line(img[1366:1404, 60:200])[0])
        if stage:
            return stage[1]
        if self.tool.label(img[1310:1356, 20:240], "Thất Bại"):
            return "thua"
        text = plain(self.tool.reader.line(img[1325:1392, 10:250])[0])
        return "trùm" if any(k in text for k in BOSS) else None

    def look(self):
        """(ảnh, đang ở đâu): "bản đồ vàng", "bảng", "nhà" hoặc None."""
        self.tool.check()
        img = self.tool.device.screenshot()
        now = self.place(img)
        if now:
            self.tool.familiar(now)
        elif self.tool.where(img) == "tổng xong":
            self.tool.step(img)
        elif time.time() - self.tool.seen < 10 and (dark(img) or self.tool.label(img[1455:1510, 250:650], "Chạm để tiếp tục")):
            self.tool.go(EMPTY)   # báo cáo và tin của mùa giải, hiện ra lần đầu vào bản đồ mỗi ngày
        else:
            self.tool.unstick(img)
        return img, now

    def place(self, img):
        if img.shape[:2] != SIZE:
            return None
        if self.tool.label(img[1410:1456, 740:870], "Liên Minh"):
            return "bản đồ vàng"
        if self.button(img) is not None:
            return "bảng"
        if self.tool.label(img[1535:1586, 385:515], "Săn Vàng"):
            return "nhà"
        return None

    def left(self, img):
        """Còn mấy giây nữa đánh, ghi trên bảng tham gia. None nếu không phải bảng đó."""
        m = re.search(r"(\d\d):(\d\d):(\d\d)", self.tool.reader.line(img[740:792, 395:545])[0])
        return m and int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])

    def button(self, img):
        """Chữ trên nút dưới của bảng tham gia, None nếu không phải bảng đó."""
        return None if self.left(img) is None else self.tool.reader.line(img[1475:1535, 330:700])[0]

    def ready(self, img):
        """Còn xin vào được: nút dưới xanh lá, không ghi giá tiền. Xin rồi hay đủ người thì nút xám."""
        return green(img, 1465, 1545, 170, 870) > 0.5 and not is_money(self.button(img) or "")

    def until(self, where, seconds, *spots):
        """Chờ tới khi thấy màn where, giữa chừng cứ 3 giây lại bấm một chỗ trong spots nếu màn chưa đổi. Trả về ảnh hoặc None."""
        begin, start, last, spots = time.time(), None, 0, cycle(spots or [None])
        while time.time() < begin + seconds:
            img, now = self.look()
            if now == where:
                return img
            start = start or now or "?"
            if now == start and time.time() > last + 3 and (at := next(spots)):
                self.tool.device.tap(*at)
                last = time.time()
            self.tool.wait(0.4)
        return None

    # ---- làm ----
    def visit(self):
        if self.until("bản đồ vàng", 40, GOLD) is None:   # vào lần đầu trong ngày còn phải đóng mấy bảng tin
            return False
        done, empty, small, peeked = 0, 0, False, False
        for _ in range(10):
            img = self.until("bản đồ vàng", 15)
            if img is None:
                return True
            words = self.tool.reader.read(img)
            now = time.time()
            self.known = [t for t in self.known if t > now - 10]
            new = [c for c in cards(words) if all(abs(now + c[2] - t) > 8 for t in self.known)]
            late = [c for c in new if c[2] < LATE]
            if late:
                self.tool.log(f"   Có tổng tiến công nhưng chỉ còn {late[0][2]} giây, không kịp xin.")
                self.known += [now + c[2] for c in late]
                new, done = [c for c in new if c not in late], done + 1
            free = [c for c in new if not covered(*c[:2])]
            peek = [] if new or peeked else hidden(words, img)
            if free or peek:
                if free:
                    x, y, left = free[0]
                    self.join(now + left, (x, y), (x, y + 48))   # ảnh đại diện có khi bị thẻ khác đè, còn chỗ ghi giờ thì đang nhìn thấy
                else:
                    peeked = True
                    self.join(None, peek[0])
                done += 1
                continue
            if not new:
                if not done and empty == 3:
                    self.tool.log("   Không có trận nào mới để xin, quay ra.")
                if done or empty == 3:
                    return True
                empty += 1   # bản đồ mới mở, thẻ chưa hiện kịp
            if new and small:   # kéo bản đồ cho thẻ ra giữa rồi nhìn lại
                x, y, _ = new[0]
                dx, dy = max(-300, min(300, 450 - x)), max(-300, min(300, 750 - y))
                self.tool.device.swipe(450 - dx / 2, 1000 - dy / 2, 450 + dx / 2, 1000 + dy / 2, 500)
            elif new or empty == 2:   # thu nhỏ: căn cứ của mình về giữa màn, thẻ không bị bảng xếp hạng che. Nhưng các thẻ lại đè lên nhau nên nhìn trước đã
                self.tool.go(ZOOM)
                small = True
            self.tool.wait(1.5)
        return True

    def join(self, end, *spots):
        """Mở thẻ rồi bấm Tham Gia. Dù được hay không thì cũng nhớ là đã xử lý thẻ này. end là giờ đánh, None nếu thẻ bị che không đọc được."""
        img = self.until("bảng", 8, *spots)
        if img is None and end is None:
            return self.tool.log("   Có thẻ tổng tiến công bị thẻ khác che, bấm không mở được.")
        end = end or time.time() + self.left(img)
        if img is None and not any(abs(end - t) < 8 for t in self.shy):   # bản đồ còn trôi nên bấm trượt: nhìn lại xem thẻ ở đâu rồi bấm lần nữa
            return self.shy.append(end)
        if img is None:
            self.known.append(end)
            return self.tool.log("   Bấm vào thẻ tổng tiến công mà bảng không mở, bỏ qua.")
        left = max(0, round(end - time.time()))
        asked = False
        for _ in range(4):
            if not self.ready(img):
                break
            self.tool.device.tap(*JOIN)
            self.tool.wait(1.5)
            asked, (img, _) = True, self.look()
        self.known.append(end)
        if asked and self.button(img) is not None and not self.ready(img):   # nút hết xanh là game đã nhận
            self.joined += 1
            self.tool.log(f"Đã xin vào tổng tiến công thứ {self.joined}, {left // 60} phút {left % 60:02d} giây nữa đánh.")
        else:
            self.tool.log(f"   Tổng tiến công này không xin vào được (nút ghi '{self.button(img) or '?'}').")
        self.until("bản đồ vàng", 8, BACK)

    def leave(self):
        """Quay về màn Pinball. Nút X của bản đồ nằm đúng chỗ nút 夺金 nên phải nhìn rõ đang ở đâu mới bấm."""
        end = time.time() + 25
        while time.time() < end and not self.tool.stopped:
            img, now = self.look()
            if now == "nhà":
                return
            cross = cv2.matchTemplate(img[1480:1600, 380:520], CROSS, cv2.TM_CCOEFF_NORMED).max() > 0.8
            if now == "bảng":
                self.tool.go(BACK)
            elif now == "bản đồ vàng" or cross:
                self.tool.go(CLOSE)
            self.tool.wait(0.6)


class Watcher(Climber):
    """Chỉ canh tổng tiến công, không đánh ải."""

    HOME = {"màn chính": PINBALL, "bản đồ": CLOSE, "bản đồ vàng": CLOSE, "xếp": BACK, "thắng": NEXT, "thua": RETRY, "đánh": HIDE,
            "tổng xong": DONE}

    def __init__(self, device, reader, log=print):
        super().__init__(device, reader, log)
        self.rally, self.told = Rally(self), False

    def cures(self):
        return {name: do for name, do in super().cures().items() if "thẻ thú" not in name}

    def step(self, img):
        screen = self.known(img)
        if not screen:
            return self.unknown(img)
        if screen != "nhà":
            return self.go(self.HOME[screen])
        if not self.told:
            self.log("Đang canh loa ở màn chính. Có người mở tổng tiến công là tool vào xin.")
        self.told = True
        if not self.rally.turn(img):
            self.wait(self.rally.CALM)
        self.well()

    def summary(self):
        return f"Lần này xin vào {self.rally.joined} tổng tiến công" + (f", tự gỡ {self.escape.solved} chỗ kẹt." if self.escape.solved else ".")
