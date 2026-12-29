"""Tự tham gia tổng tiến công (bản Trung là 总攻) ở bản đồ Săn Vàng.

Có tổng tiến công mới mà mình chưa xin vào thì nút Săn Vàng ở màn Pinball hiện cái loa xanh. Tool chỉ nhìn
cái loa đó, có loa mới vào bản đồ. Vào rồi thì loa tắt, dù chưa xin được, nên mỗi lần vào phải tìm cho hết cách:
bản đồ không hiện thẻ mới, thẻ bị che hay bấm không ra bảng thì tìm trong chat liên minh, ở đó mỗi trận là một thẻ có nút xanh Tham Gia.
Nhiều trận cùng một ô đất thì trên bản đồ chồng lên nhau, bấm vào ra bảng danh sách, mỗi dòng một nút Tham Gia.
Xin rồi còn phải chờ người mở trận duyệt. Trận nào mình được vào đánh thì đánh xong game hiện bảng kết quả có hạng và phần thưởng,
nhưng chỉ hiện ở bản đồ Săn Vàng, chưa vào thì nó để dành đó: hết loa thì tool ghé vào một lần để đọc và đếm.
Trong lúc đang đánh ải thì cho trận chạy ngầm, ô nhỏ góc trái dưới báo ải đang đánh hay đã thua.
"""
import re
import time
from collections import Counter
from difflib import SequenceMatcher
from itertools import cycle, islice

import cv2
import numpy as np

from . import formation
from .ban import TRUNG, keys
from .climb import BACK, CLOSE, DONE, NAMES, SIZE, Climber, bars, green
from .device import spread
from .engine import is_money
from .fish import dark
from .learn import ARROW, CROSS
from .vision import picture, plain

GOLD, ZOOM = (450, 1510), (60, 1230)   # nút Săn Vàng, kính lúp
CHAT, NO = (836, 1230), (240, 1008)                      # nút chat ở bản đồ Săn Vàng; nút Hủy ở bảng "Kiểm tra ô này?"
JOIN, EMPTY = (515, 1505), (620, 42)                     # nút Tham Gia; chỗ trống trên cùng, chạm để đóng bảng tin
APPLIED = ["dangch", "dathamgia", *keys("da_xin")]       # chữ trên thẻ mình đã xin vào: "Đang chờ" hay đọc ra "Đang chd"
CARD, ROW = ((335, 400), (640, 730)), ((595, 630), (775, 808))   # hai bên nút Tham Gia ở thẻ trong chat, ở một dòng của bảng danh sách
HEAD = slice(480, 700)   # chỗ ghi giờ ở đầu mỗi dòng của bảng danh sách, tên đội dài ngắn thì giờ xê dịch
SHIELD = picture(formation.HERE / "khien.png", cv2.IMREAD_GRAYSCALE)   # hình kênh liên minh trong chat; màu đổi theo phe nên so ảnh xám
BOSS = ["boss", *keys("trum")]                           # chữ ở ô nhỏ khi tới ải trùm
HORNS = [cv2.resize(picture(formation.HERE / "loa.png"), None, fx=s / 100, fy=s / 100) for s in range(85, 141, 5)]
SMALL = [cv2.resize(h, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) for h in HORNS]
PEEK = 0.3             # đứng canh thì mấy giây liếc cái loa một lần: có trận chỉ 4 chỗ, chậm chân là hết
AGAIN, SOON = 15, 3    # vừa vào ngó xong mà loa lại kêu thì chờ chừng này giây mới vào lại: không xin được trận nào, vừa xin được
FOUGHT = 150           # trận bắt đầu đánh được chừng này giây thì chắc đã xong
RANK, MEDALS = (slice(722, 768), slice(78, 560)), (slice(1158, 1212), slice(370, 530))   # ở bảng kết quả: hạng của mình, số huy hiệu được thưởng
GIVE_UP, REST = 3, 300   # mấy lần liền không vào được bản đồ thì nghỉ chừng này giây rồi mới canh tiếp
OVER = 330      # trận nào cũng đánh sau 5 phút: quá chừng này giây thì quên thẻ đã bấm trong chat
PILL = np.zeros((29, 97), np.float32)   # ô giờ ở chân thẻ: viên đen dài 85x26 trên nền vàng của thẻ, giữa viên là số nên không so chỗ đó
cv2.line(PILL, (19, 12), (77, 12), 1, 25)
EDGE = 1 - cv2.rectangle(np.zeros_like(PILL), (15, 4), (81, 21), 1, -1)
STACK, LINES = np.zeros((60, 18), np.float32), np.zeros((60, 18), np.float32)   # chồng thẻ: bên trái thẻ trên cùng còn vạch đen của thẻ nằm dưới
STACK[:, [0, 1, 2, 3, 9, 10, 11]] = 1
LINES[:, [0, 1, 2, 3, 5, 6, 9, 10, 11, 14, 15, 16, 17]] = 1   # chỉ so mấy cột này, chỗ khác xê dịch một hai điểm ảnh
CLOUDS = np.int16([(232, 250, 250), (238, 242, 222)])   # hai màu của đám mây che màn hình lúc chuyển cảnh
SIDE = 24       # thẻ ở sát mép bị màn hình cắt mất một ít: coi như còn thêm chừng này điểm ngoài mép
LATE = 35       # thẻ còn ít giây hơn thế thì thôi: 28/12 còn 29 giây bấm mãi không ra bảng, mà người mở cũng không kịp duyệt


def horn(img):
    """Loa xanh phập phồng to nhỏ nên phải so với nhiều cỡ. So trên ảnh thu nhỏ trước, vì đứng canh thì nhìn liên tục."""
    area = img[1370:1510, 270:450]
    small = cv2.resize(area, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    return any(cv2.matchTemplate(small, s, cv2.TM_CCOEFF_NORMED).max() > 0.7 and cv2.matchTemplate(area, h, cv2.TM_CCOEFF_NORMED).max() > 0.8
               for s, h in zip(SMALL, HORNS))


def blacks(img):
    """Chỗ gần như đen là 1, chỗ khác là 0."""
    return cv2.inRange(img, (0, 0, 0), (44, 44, 44)).astype(np.float32) / 255


def misses(black, shape, mask):
    """Đặt khuôn vào từng chỗ thì mấy điểm không khớp, chỉ tính các điểm của mask. Toàn số 0 với 1 nên gộp được thành một phép so, nhanh gấp bốn."""
    return np.rint(cv2.matchTemplate(black, mask * (1 - 2 * shape), cv2.TM_CCORR)) + (mask * shape).sum()


def cards(words):
    """Các thẻ tổng tiến công đang đếm lùi trên bản đồ mà mình chưa xin vào: [(x, y của ảnh đại diện, còn mấy giây)]."""
    out = []
    for w in words:
        m = re.fullmatch(r"(\d\d)[:：](\d\d)", w.text.strip())
        near = [v for v in words if m and abs(v.x - w.x) < 60 and -75 < v.y - w.y < 0]   # xa hơn là chữ của thẻ khác nằm đè phía trên
        if m and not any(k in plain(v.text) for v in near for k in APPLIED):
            out.append((w.x, w.y - 48, int(m[1]) * 60 + int(m[2])))
    return out


def pills(img, worst):
    """Các ô giờ màu đen trên bản đồ, từ rõ nhất tới lệch khuôn worst phần: (lệch bao nhiêu, x, y giữa ô)."""
    miss = misses(cv2.copyMakeBorder(blacks(img), 0, 0, SIDE, SIDE, cv2.BORDER_CONSTANT, value=0), PILL, EDGE) / EDGE.sum()
    while True:
        low, _, (x, y), _ = cv2.minMaxLoc(miss)
        if low > worst:
            return
        miss[max(0, y - 20):y + 20, max(0, x - 50):x + 50] = 9
        yield low, x + 48 - SIDE, y + 12


def clocks(img, reader):
    """Như cards() mà nhanh gấp mười: tìm mấy ô giờ màu đen rồi chỉ đọc ở đó, khỏi đọc chữ cả bản đồ. Thẻ bị thẻ khác đè thì xem halves()."""
    out = []
    for _, x, y in islice(pills(img, 0.15), 12):
        m = re.search(r"(\d\d)[:：](\d\d)", reader.line(img[max(0, y - 14):y + 15, max(0, x - 44):x + 45])[0])
        if m and not any(k in plain(reader.line(img[max(0, y - 58):max(1, y - 27), max(0, x - 55):x + 55])[0]) for k in APPLIED):
            out.append((x, y - 48, int(m[1]) * 60 + int(m[2])))
    return out


def halves(img, reader):
    """Thẻ bị thẻ khác đè mất một bên ô giờ, chỉ còn đọc được số phút hay số giây: [(x, y chỗ còn thấy, "phút" hay "giây", số)]."""
    out = []
    for low, x, y in islice(pills(img, 0.26), 20):
        box = img[y - 9:y + 10, max(0, x - 40):x + 41].max(axis=2) < 45
        sides = box[:, :26].mean(), box[:, -26:].mean()
        m = low > 0.15 and max(sides) > 0.55 > min(sides) and re.fullmatch(r"(\d\d)[:：]?|[:：]?(\d\d)", reader.line(img[max(0, y - 14):y + 15, max(0, x - 44):x + 45])[0].strip())
        if m:
            left = sides[0] > sides[1]
            out.append((x - 25 if left else x + 25, y, "phút" if left else "giây", int(m[1] or m[2])))
    return out


def covered(x, y, top=0, low=0):
    """Chỗ này bị bảng xếp hạng hay các nút của bản đồ che, bấm vào là trúng nút đó. top, low: trên điện thoại màn dài thì
    những thứ bám mép trên, bám mép dưới tụt xuống bao nhiêu điểm."""
    return (y < 230 + top or y > 1290 + low or x < 270 and y < 375 + top or x > 720 and y < 525 + top or x < 125 and y > 920 + low
            or x > 775 and y > 1170 + low)


def pile(img, top=0, low=0):
    """Chỗ bấm của chồng thẻ trên bản đồ, None nếu không có. Thẻ trên cùng đã xin rồi hay đang đánh thì trận mới nằm bên dưới."""
    off, _, (x, y), _ = cv2.minMaxLoc(misses(blacks(img), STACK, LINES))
    return (x + 70, y + 30) if off < LINES.sum() * 0.05 and not covered(x + 70, y + 30, top, low) else None   # chồng thật lệch 0, các hình khác trên bản đồ từ 0,14


def hidden(words, img, top=0, low=0):
    """Thẻ bị thẻ khác đè lên hay ló một nửa ở mép màn hình, chỉ còn thấy mấy số của giờ trong ô đen: [(x, y của mấy số đó)]. Số mạng hạ gục trên bản đồ không có ô đen."""
    out = []
    for w in words:
        if re.fullmatch(r"\d{4}|[:：]?\d{1,2}", w.text.strip()) and not covered(w.x, w.y, top, low):
            x, y = int(w.x), int(w.y)
            if (img[y - 13:y + 13, x - 18:x + 18].max(axis=2) < 45).mean() > 0.55:   # ô giờ đo được từ 0,60, các số khác dưới 0,35
                out.append((w.x, w.y))
    return out


def clouded(img):
    """Mây chuyển cảnh còn che bản đồ: hàng nút dưới đáy lộ ra trước, gần một giây sau mây mới tan và thẻ mới hiện."""
    part = img[100:1450:8, ::8].astype(np.int16)
    return sum((np.abs(part - c).max(axis=2) < 8).mean() for c in CLOUDS) > 0.05


def chatting(img):
    """Màn chat: cột kênh xanh đen bên trái, nền tin nhắn trắng, dưới cùng là ô gõ chữ tím nhạt và nút gửi xanh lá."""
    edge = slice(846, 864) if TRUNG else slice(876, 894)   # khung chat bản Trung có viền tối, không ra tới mép màn hình
    box, column, page = np.median(img[1366:1388, 200:560], axis=(0, 1)), np.median(img[500:1300, 2:10].max(axis=2)), np.median(img[300:1300, edge].min(axis=2))
    return bool(abs(box - (229, 205, 207)).max() < 16 and column < 75 and page > 220 and green(img, 1350, 1466, 760, 880) > 0.3)


def asking(img):
    """Bảng xin vào một trận: góc trái dưới là mũi tên quay ra, bên cạnh là một nút dài hai đầu cùng màu, xanh lá là còn xin được, xám là xin rồi hay đủ người."""
    a, b = (np.median(img[1475:1535, x0:x1], axis=(0, 1)) for x0, x1 in ((175, 230), (800, 860)))
    return bool(abs(a - b).max() < 15 and a.max() > 100 and cv2.matchTemplate(img[1440:1570, :160], ARROW, cv2.TM_CCOEFF_NORMED).max() > 0.9)


def board(img):
    """Bảng danh sách có nền tím kín tới mép: trả về hàng trên cùng của nền tím, None nếu không phải."""
    edge = cv2.inRange(cv2.cvtColor(img[:1480, 6:30], cv2.COLOR_BGR2HSV), (118, 80, 90), (134, 155, 145)).mean(axis=1) > 150
    edge = cv2.morphologyEx(edge.astype(np.uint8), cv2.MORPH_CLOSE, np.ones(15, np.uint8)).ravel() > 0   # hoa văn chìm có vài hàng lệch màu
    top = int(np.flatnonzero(np.r_[True, ~edge])[-1])
    return top if 70 < top < 1100 else None


def shield(img):
    """Kênh liên minh ở hàng nào của cột kênh trong chat, None nếu không thấy."""
    column, found = cv2.cvtColor(img[:1345, :143], cv2.COLOR_BGR2GRAY), []
    for scale in (0.8, 0.9, 1, 1.1):
        m = cv2.resize(SHIELD, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        _, score, _, (_, y) = cv2.minMaxLoc(cv2.matchTemplate(column, m, cv2.TM_CCOEFF_NORMED))
        found.append((score, y + m.shape[0] // 2))
    score, y = max(found)
    return y if score > 0.8 else None   # khiên phe khác màu vẫn 0,94, các kênh khác cao nhất 0,61


def invites(img, reader):
    """Lần lượt từ dưới lên, các thẻ tổng tiến công còn nút xanh trong chat: (y của nút, toạ độ ô đất, người mở). Thư mời vào nhóm cũng có nút xanh nên phải đọc chữ trên thẻ."""
    for y in reversed(bars(img, CARD)):
        top = max(0, y - 285)   # chỉ đọc quanh thẻ, đọc cả màn hình lâu gấp đôi; hàng của mỗi chữ thì tính từ giữa nút
        words = [(w.text, w.x + 280, w.y + top - y) for w in reader.read(img[top:y + 45, 280:800])]
        text = " ".join(t for t, x, row in words if x > 440 and -218 < row < -35)
        at = re.search(r"(\d+)\s*[,，.]\s*(\d+)\s*[)）]", text)
        join = any("thamgia" in plain(t) for t, x, row in words if abs(row) < 35)
        if any(k in plain(text) for k in NAMES) or at and (join or re.search(r"\d\s*/\s*\d", text)):   # dòng tên có khi bị ô "Tin nhắn chưa đọc" che
            who = "".join(plain(t) for t, x, row in words if x > 290 and row < -218)
            yield y, at and f"({at[1]}, {at[2]})", who


class Rally:
    """tool là Climber đang chạy: mượn máy, máy đọc chữ, lời báo và cách chờ của nó."""

    def __init__(self, tool):
        self.tool = tool
        self.next, self.known = 0, []   # trước lúc này thì thấy loa cũng chưa vào; giờ kết thúc của các thẻ đã xử lý
        self.failed = 0
        self.joined, self.pending = 0, []   # đã xin vào mấy trận; giờ đánh của các trận đã xin mà chưa có dịp xem kết quả
        self.fought, self.medals, self.boards = 0, 0, 0   # được vào đánh mấy trận, nhận mấy huy hiệu; đã gặp mấy bảng kết quả
        self.shown = None   # bảng kết quả vừa đọc, tới khi thấy màn khác: cú bấm Xác Nhận có khi không ăn, đừng đếm hai lần
        self.shy = []   # giờ kết thúc của các thẻ bấm một lần mà bảng không mở
        self.at = None  # màn vừa thấy
        self.took = 0   # một lần chụp màn hình mất mấy giây
        self.tried, self.idle = [], 0   # [(quên lúc nào, toạ độ, người mở)] các thẻ đã bấm trong chat; mấy lần liền vào mà không xin được

    def turn(self, img):
        """Đang ở màn Pinball. Có loa thì vào xin tham gia rồi quay ra. Hết loa mà các trận đã xin đều đánh xong thì ghé vào xem kết quả.
        Có vào thì trả về True."""
        now, self.shown = time.time(), None
        called = now > self.next and horn(img)
        if not called and not (self.pending and now > max(self.next, max(self.pending) + FOUGHT)):
            return False
        self.tool.log("Có loa tổng tiến công, vào bản đồ Săn Vàng." if called else "Các trận đã xin chắc đã đánh xong, vào bản đồ xem kết quả.")
        before, boards, self.at, ok = self.joined, self.boards, "nhà", False
        try:
            ok = self.visit(called)
            if ok and not called and (self.joined, self.boards) == (before, boards):
                self.tool.log("   Không có bảng kết quả nào mới: các trận vừa rồi người mở chưa duyệt cho mình vào.")
        finally:
            self.idle = 0 if self.joined > before else self.idle + called
            self.next = time.time() + (AGAIN * min(4, max(1, self.idle - 1)) if self.idle else SOON)
            if ok:   # trận nào tới giờ này mà không có bảng kết quả là mình không được duyệt vào
                self.pending = [t for t in self.pending if t + FOUGHT > now]
            self.leave()
        self.failed = 0 if ok else self.failed + 1
        if self.failed >= GIVE_UP:
            self.failed, self.next = 0, time.time() + REST
            self.tool.log(f"{GIVE_UP} lần liền không vào được bản đồ Săn Vàng. {REST // 60} phút nữa tool thử lại.")
        return True

    def guard(self, seconds):
        """Đứng chờ chừng này giây mà mắt vẫn liếc cái loa: nó kêu là thôi chờ ngay. Máy phải chụp bằng lệnh của Android thì chờ suông:
        chụp nhiều là LDPlayer hết bộ nhớ."""
        end, self.took = time.time() + seconds, self.took * 0.9   # lâu lâu đo lại một lần
        while (left := end - time.time()) > 0:
            self.tool.wait(min(PEEK, left) if self.took < 0.2 else left)
            begin = time.time()
            if self.took < 0.2 and begin > self.next:
                img = self.tool.device.screenshot()
                self.took = time.time() - begin
                if img.shape[:2] == SIZE and horn(img):
                    return

    def press(self, at):
        """Bấm ngay, khỏi hỏi lại app nào đang mở: vừa nhìn ra màn của game xong."""
        self.tool.device.hit(*at)

    # ---- kết quả ----
    def result(self, img, at, name):
        """Bảng kết quả của một trận mình được vào đánh: ghi hạng và số huy hiệu được thưởng, cộng dồn từ lúc bấm Bắt đầu."""
        rank, seen = None, Counter()
        for _ in range(4 if at == DONE else 0):   # pháo giấy bay ngang có khi che mất số: nhìn lại, hai lần giống nhau mới tin
            if m := re.search(r"(\d+)\D*$", self.tool.reader.line(img[RANK])[0]):
                rank = rank or int(m[1])
            if n := re.sub(r"\D", "", self.tool.reader.line(img[MEDALS])[0]):
                seen[int(n)] += 1
            if max(seen.values(), default=0) > 1:
                break
            self.tool.wait(0.15)
            img = self.tool.device.screenshot()
            if img.shape[:2] != SIZE or not self.tool.ended(img):
                break
        medals = max(seen, key=lambda n: (seen[n], n), default=0)
        again, self.shown = self.shown, (at, medals)
        if again and again[0] == at and medals in (again[1], 0):
            return
        self.boards += 1
        if over := [t for t in self.pending if t < time.time()]:
            self.pending.remove(min(over))
        if at != DONE:   # bảng ngắn: ô đất không đánh được nữa
            return self.tool.log(f"Một trận đã xin không đánh được, game báo '{name}'.")
        self.fought, self.medals = self.fought + 1, self.medals + medals
        self.tool.log("ĐÃ ĐÁNH XONG MỘT TRẬN" + (f", hạng {rank}" if rank else "") + (f", được thưởng {medals} huy hiệu" if medals else ", không đọc được số huy hiệu")
                      + f". Tính tới giờ: {self.total()}.")

    def total(self):
        """Xin mấy trận, được vào đánh mấy trận, thưởng bao nhiêu: cho nhật ký và cho câu kết quả lúc dừng."""
        waiting = sum(t > time.time() for t in self.pending)
        return (f"xin vào {self.joined} tổng tiến công, được vào đánh và nhận thưởng {self.fought} trận" + (f", tổng cộng {self.medals} huy hiệu" if self.medals else "")
                + (f", còn {waiting} trận chưa tới giờ đánh" if waiting else ""))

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
        """(ảnh, đang ở đâu): "bản đồ vàng", "bảng" (xin vào một trận), "danh sách" (nhiều trận), "chat", "nhà" hoặc None."""
        self.tool.check()
        img = self.tool.device.screenshot()
        now = self.at = self.place(img)
        if now:
            self.shown = None
            self.tool.familiar(now)
        elif img.shape[:2] == SIZE and self.tool.ended(img):
            self.tool.familiar("tổng xong")
            self.tool.agree(img)
        elif img.shape[:2] == SIZE and time.time() - self.tool.seen < 1:   # vừa rời màn quen, đang chuyển cảnh: khỏi đọc chữ khắp nơi
            pass
        elif self.tool.label(img[712:766, 250:650], "Kiểm tra ô"):   # lỡ bấm trúng thẻ chia sẻ ô đất trong chat
            self.tool.go(NO)
        elif self.loading(img):
            self.tool.familiar("đang tải bản đồ")
        elif time.time() - self.tool.seen < 10 and (dark(img) or self.tool.label(img[1455:1510, 250:650], "Chạm để tiếp tục")):
            self.tool.go(EMPTY)   # báo cáo và tin của mùa giải, hiện ra lần đầu vào bản đồ mỗi ngày
        else:
            self.tool.unstick(img)
        return img, now

    def steady(self):
        """Như look(), nhưng lỡ có một ảnh nhìn không ra thì nhìn lại, đừng vội bỏ cuộc."""
        for _ in range(3):
            img, now = self.look()
            if now:
                break
            self.tool.wait(0.4)
        return img, now

    def place(self, img):
        if img.shape[:2] != SIZE:
            return None
        if chatting(img):
            return "chat"
        if self.listed(img):
            return "danh sách"
        if asking(img):
            return "bảng"
        if self.tool.footed(img, "bản đồ vàng"):
            return None if self.loading(img) else "bản đồ vàng"
        return "bảng" if self.button(img) is not None else "nhà" if self.tool.footed(img, "nhà") else None

    def words(self):
        """Mấy chữ đang có trên màn hình, để ghi vào nhật ký cho biết lúc hỏng đang ở màn nào."""
        words = [w.text.strip() for w in self.tool.reader.read(self.tool.device.screenshot()) if len(plain(w.text)) > 3]
        return ", ".join(words[:6]) or "không có chữ nào"

    def loading(self, img):
        """Bản đồ mới mở, trên rương Phần Thưởng còn ghi giờ mẫu #12:12:12: game chưa tải xong, chưa hiện thẻ, bấm gì cũng không ăn."""
        return "121212" in plain(self.tool.reader.line(img[1375:1407, 575:705])[0])

    def left(self, img, area=(slice(740, 792), slice(395, 545))):
        """Còn mấy giây nữa đánh, ghi trên bảng tham gia. None nếu không phải bảng đó."""
        m = re.search(r"(\d\d)[:：](\d\d)[:：](\d\d)", self.tool.reader.line(img[area])[0])
        return m and int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])

    def listed(self, img):
        """Bảng danh sách: nền tím, mép trên có tên bảng, mỗi trận một khung, đầu khung ghi giờ."""
        top = board(img)
        return top is not None and (any(k in plain(self.tool.reader.line(img[top - 62:top - 8, 125:480])[0]) for k in NAMES)
                                    or self.left(img, (slice(top + 12, top + 66), HEAD)) is not None)

    def button(self, img):
        """Chữ trên nút dưới của bảng tham gia, None nếu không phải bảng đó."""
        return self.tool.reader.line(img[1475:1535, 330:700])[0] if asking(img) or self.left(img) is not None else None

    def ready(self, img):
        """Còn xin vào được: nút dưới xanh lá, không ghi giá tiền. Xin rồi hay đủ người thì nút xám."""
        return green(img, 1465, 1545, 170, 870) > 0.5 and not is_money(self.button(img) or "")

    def until(self, where, seconds, *spots, sure=None, but=None):
        """Chờ tới khi thấy màn where (hoặc một trong các màn đó), giữa chừng cứ 3 giây lại bấm một chỗ trong spots nếu còn ở màn lúc đầu.
        Chờ bản đồ mà bị game đẩy về màn Pinball (tải hỏng vì mạng hay máy yếu) thì vào lại. sure: vừa nhìn thấy mình đang ở màn đó thì bấm luôn rồi mới nhìn.
        but: còn ở màn lúc đầu mà but(ảnh) đúng thì thôi chờ, trả về ảnh đó.

        Trả về ảnh hoặc None, còn self.at là màn đang thấy.
        """
        where = (where,) if isinstance(where, str) else where
        end, start, last, pressed, spots = time.time() + seconds, None, 0, False, cycle(spots or [None])
        if sure and self.at == sure:
            self.press(next(spots))
            start, last, pressed = sure, time.time(), True
            self.tool.wait(0.1)
        while time.time() < end or pressed:   # vừa bấm xong thì nhìn thêm một lần: máy ì thì riêng lệnh bấm có khi treo 20 giây
            boards = self.boards
            img, now = self.look()
            if now in where:
                return img
            if but and now == start and but(img):
                return img
            start, pressed = start or now, False   # lần đầu nhìn không ra thì lấy lần sau, đừng đứng chờ mãi
            if self.boards > boards:   # bảng kết quả hiện đè lên: cú bấm trước coi như chưa ăn, bấm lại ngay
                last = 0
            again = GOLD if now == "nhà" and "bản đồ vàng" in where else None
            if now and time.time() < end and time.time() > last + 3 and (at := again or now == start and next(spots)):
                self.press(at)
                last, pressed = time.time(), True
            self.tool.wait(0.1 if time.time() < last + 2 else 0.4)   # vừa bấm thì nhìn dày để màn mới hiện là làm tiếp ngay
        return None

    # ---- làm ----
    def visit(self, called=True):
        """Vào bản đồ xin hết các trận mới. called: có loa gọi vào; không thì chỉ ghé xem kết quả, có thẻ mới thì xin luôn chứ khỏi lục chat."""
        img = self.until("bản đồ vàng", 40, GOLD, sure="nhà")   # vào lần đầu trong ngày còn phải đóng mấy bảng tin
        if img is None:
            self.tool.log(f"   Không vào được bản đồ, đang thấy: {self.words()}.")
            return False
        img = self.clear(img)
        done, empty, small, peeked, asked, opened = 0, 0, False, False, TRUNG or not called, False   # bản Trung không có kênh liên minh trong chat để mà tìm
        for turn in range(10):
            if turn and (img := self.until("bản đồ vàng", 40)) is None:
                return True
            stack, begin, boards = None, time.time(), self.boards
            while True:   # bản đồ mới mở, thẻ hiện sau một nhịp: nhìn liền mấy lần, có trận chỉ 4 chỗ
                now, (page, *edge, pin) = time.time(), spread(self.tool.device, img)
                new = self.fresh(clocks(page, self.tool.reader), now)
                if any(not covered(*c[:2], *edge) for c in new):
                    break
                stack = None if opened else pile(page, *edge) or stack
                if self.boards > boards:   # vừa đọc xong một bảng kết quả, có khi còn bảng nữa
                    begin, boards = now, self.boards
                if turn or now - begin > (4 if not called else 1 if stack else 2):
                    break
                self.tool.wait(0.2)
                img = self.until("bản đồ vàng", 40)
                if img is None:
                    return True
            half = [] if new or peeked > 2 else self.half(page, now, *edge)
            if not new and not half and (done or not called):
                return True
            if stack and not new:   # trận mới nằm dưới thẻ đã xin hay đang đánh: bấm vào chồng thẻ là ra bảng danh sách
                opened, before = True, self.joined
                self.join(None, (*stack, *pin))
                done += self.joined > before
                continue
            if half:   # thẻ khác đè mất một bên ô giờ: bấm đúng chỗ còn thấy
                before = self.joined
                peeked = peeked + 1 if self.join(None, (*half[0], *pin)) else 9   # bấm không ra bảng thì thôi, đừng dò nữa
                done += self.joined > before
                continue
            if not (new or asked):   # loa chỉ kêu khi có trận mới: bản đồ không thấy thì nó ở trong chat liên minh
                asked = True
                if self.chat():
                    return True
                continue
            words = [] if new else self.tool.reader.read(page)
            new = new or self.fresh(cards(words), now)
            late = [c for c in new if c[2] < LATE]
            if late:
                self.tool.log(f"   Có tổng tiến công nhưng chỉ còn {late[0][2]} giây, không kịp xin.")
                self.known += [now + c[2] for c in late]
                new, done = [c for c in new if c not in late], done + 1
            free = [c for c in new if not covered(*c[:2], *edge)]
            peek = [] if new or peeked else hidden(words, page, *edge)
            if free:
                x, y, left = free[0]
                if self.join(now + left, (x, y + 48, *pin), (x, y, *pin)) or asked:   # chỗ ghi giờ thì đang nhìn thấy, còn ảnh đại diện có khi bị thẻ khác đè
                    done += 1
                    continue
            elif not new and not peek:
                if not done and empty == 2:
                    self.tool.log("   Không có trận nào mới để xin, quay ra.")
                if done or empty == 2:
                    return True
                empty += 1   # bản đồ mới mở, thẻ chưa hiện kịp
            if new and not asked:
                asked = True
                if self.chat([now + c[2] for c in new]):
                    return True
                continue   # nãy giờ bản đồ đã khác: nhìn lại
            if peek:
                self.join(None, (*peek[0], *pin))
                peeked, done = 9, done + 1
                continue
            if new and small:   # kéo bản đồ cho thẻ ra giữa rồi nhìn lại
                x, y, _ = new[0]
                dx, dy = max(-300, min(300, 450 - x)), max(-300, min(300, 750 + sum(edge) // 2 - y))
                self.tool.device.swipe(450 - dx / 2, 1000 - dy / 2, 450 + dx / 2, 1000 + dy / 2, 500)
            elif new or empty == 1:   # thu nhỏ: căn cứ của mình về giữa màn, thẻ không bị bảng xếp hạng che, máy ì mà bản đồ chưa vẽ thẻ thì cũng vẽ lại. Nhưng các thẻ lại đè lên nhau nên nhìn trước đã
                self.tool.go(ZOOM)
                small = True
            self.tool.wait(1.5)
        return True

    def clear(self, img):
        """Chờ mây chuyển cảnh tan hết rồi mới nhìn thẻ. Mùa nào bản đồ trùng màu mây thì cũng chỉ chờ 3 giây."""
        end = time.time() + 3
        while clouded(img) and time.time() < end:
            self.tool.wait(0.1)
            img = self.tool.device.screenshot()
        return img

    def half(self, page, now, *edge):
        """Chỗ bấm của các thẻ bị che một bên ô giờ mà mình chưa xem: số còn thấy không khớp giờ của thẻ nào đã biết."""
        def same(kind, n):
            left = [t - now for t in self.known]
            return any(n in (int(s - 2) // 60, int(s + 2) // 60) if kind == "phút" else min((s - n) % 60, (n - s) % 60) < 4 for s in left)
        return [(x, y) for x, y, kind, n in halves(page, self.tool.reader) if not covered(x, y, *edge) and not same(kind, n)]

    def fresh(self, found, now):
        """Bỏ các thẻ đã xử lý rồi."""
        self.known = [t for t in self.known if t > now - 10]
        return [c for c in found if all(abs(now + c[2] - t) > 8 for t in self.known)]

    def join(self, end, *spots):
        """Mở thẻ rồi bấm Tham Gia. Trả về False nếu bảng không mở. end là giờ đánh, None nếu thẻ bị che không đọc được."""
        img = self.until(("bảng", "danh sách"), 5, *spots, sure="bản đồ vàng")
        if img is None and end is None:
            self.tool.log("   Có thẻ tổng tiến công bị che, bấm không mở được.")
        elif img is None and not any(abs(end - t) < 8 for t in self.shy):   # bản đồ còn trôi nên bấm trượt: lát nữa nhìn lại xem thẻ ở đâu rồi bấm lần nữa
            self.shy.append(end)
        elif img is None:
            self.known.append(end)
            self.tool.log("   Bấm vào thẻ tổng tiến công mà bảng không mở, bỏ qua.")
        elif self.at == "danh sách":   # nhiều trận cùng một ô thì thẻ chồng lên nhau, bấm vào ra bảng danh sách
            self.sign()
            self.known += [end] if end else []
            self.leave("bản đồ vàng")
        else:
            self.ask(img, end)
        return img is not None

    def ask(self, img, end=None):
        """Đang ở bảng xin vào một trận: bấm Tham Gia rồi quay ra bản đồ. end là giờ đánh, None thì đọc trên bảng."""
        left, asked = self.left(img) if end is None else max(0, round(end - time.time())), False
        end = end or time.time() + (left or OVER)
        if any(k in plain(self.button(img) or "") for k in (*APPLIED, "chochap")):   # trận này xin rồi
            self.known.append(end)
            self.until("bản đồ vàng", 8, BACK, sure="bảng")
            return
        for _ in range(4):
            if not self.ready(img):
                break
            self.press(JOIN)
            asked, off, until = True, 0, time.time() + 2
            while off < 2 and time.time() < until:   # nhìn liền mấy lần, nút hết xanh hai lần liền là game đã nhận, khỏi chờ cho hết giờ
                self.tool.wait(0.15)
                img, _ = self.look()
                off = 0 if self.ready(img) else off + 1
        self.known.append(end)
        if asked and self.button(img) is not None and not self.ready(img):   # nút hết xanh là game đã nhận
            self.got(left)
        else:
            self.tool.log(f"   Tổng tiến công này không xin vào được (nút ghi '{self.button(img) or '?'}').")
        self.until("bản đồ vàng", 8, BACK, sure="bảng")

    def got(self, left):
        self.joined += 1
        self.pending.append(time.time() + (OVER if left is None else left))
        self.tool.log(f"Đã xin vào tổng tiến công thứ {self.joined}" + ("." if left is None else f", {left // 60} phút {left % 60:02d} giây nữa đánh."))

    def sign(self):
        """Đang ở bảng danh sách: bấm Tham Gia ở mọi dòng còn xanh. Bấm được thì nút của dòng đó thành xám tại chỗ.
        Trả về True nếu đã xem tới cuối bảng, False nếu bảng đóng giữa chừng (bấm lệch nút thì game mở bảng của riêng trận đó)."""
        skip, sure, before, last, end = 0, False, self.joined, None, time.time() + 90
        img, now = self.calm()
        while now == "danh sách" and time.time() < end:
            rows = bars(img, ROW)[skip:]
            rows = [y for y in (rows if sure else rows[:1]) if not is_money(self.tool.reader.line(img[y - 36:y + 36, 590:812])[0])]   # dòng đầu bấm được rồi thì các dòng sau bấm liền tay
            if rows:
                for y in rows:
                    self.press((700, y))
                    self.tool.wait(0.2)
                old, until = img, time.time() + 1.2
                while True:   # nút của các dòng đó đều xám rồi thì khỏi chờ hết giờ
                    self.tool.wait(0.2)
                    img, now = self.steady()
                    if now != "danh sách" or time.time() > until or all(abs(y - s) > 30 for y in rows for s in bars(img, ROW)):
                        break
                if now == "bảng":
                    self.ask(img)
                    return False
                still = bars(img, ROW) if now == "danh sách" else rows
                won = [y for y in rows if all(abs(y - s) > 30 for s in still)]
                for y in won:
                    self.got(self.left(old, (slice(y - 248, y - 192), HEAD)))
                skip, sure = skip + (not won), sure or bool(won)
            elif last is not None and cv2.absdiff(img[1100:1480], last).mean() < 8:   # kéo mà bảng không nhích nữa là hết
                break
            else:
                last, skip = img[1100:1480], 0
                self.tool.device.swipe(450, 1250, 450, 650, 500)
                self.tool.wait(0.4)
                img, now = self.calm()
        if self.joined == before:
            self.tool.log("   Bảng danh sách không còn trận nào xin được.")
        return now == "danh sách"

    def calm(self):
        """Như steady(), nhưng bảng danh sách còn đang trôi thì chờ nó đứng yên: bấm lúc đang trôi là lệch nút."""
        img, now = self.steady()
        for _ in range(8):
            if now != "danh sách":
                break
            old, (img, now) = img, self.steady()
            if cv2.absdiff(img[1100:1480], old[1100:1480]).mean() < 8:   # đứng yên lệch 3, đang trôi từ 50
                break
        return img, now

    def appeared(self, img, seen):
        """Đang chờ khung chat mở mà trên bản đồ vừa hiện thẻ mới bấm được: khỏi cần chat nữa. seen: giờ đánh của các thẻ đã thấy mà bấm không được."""
        page, *edge, _ = spread(self.tool.device, img)
        now = time.time()
        return any(not covered(*c[:2], *edge) and all(abs(now + c[2] - t) > 8 for t in seen) for c in self.fresh(clocks(page, self.tool.reader), now))

    def chat(self, seen=()):
        """Không vào được từ bản đồ: tìm trong chat liên minh rồi về lại bản đồ. Trả về True nếu xin được trận nào."""
        self.tool.log("   Bản đồ không có thẻ nào mới bấm được, tìm trong chat liên minh.")
        before, spots, missed, told = self.joined, set(), 0, None   # spots: các ô đất đã xem xong, thẻ khác cùng ô thì cũng ra bảng đó
        for _ in range(8):
            img = self.until("chat", 10, CHAT, sure="bản đồ vàng", but=lambda img: self.appeared(img, seen))
            if img is None or self.at != "chat":
                self.tool.log("   Bấm nút chat mà khung chat không mở." if img is None else "   Thẻ mới vừa hiện trên bản đồ, khỏi vào chat.")
                break
            card = self.invite(1 if self.joined > before else 3, spots)
            if not card:
                if self.joined == before:
                    self.tool.log("   Chat liên minh cũng không có trận nào xin được.")
                break
            y, at, who = card
            if told != (at, who):
                told = at, who
                self.tool.log(f"   Trong chat có tổng tiến công{f' ở ô {at}' if at else ''}, bấm Tham Gia.")
            self.press((524, y))
            self.tool.wait(0.2)
            img = self.until(("danh sách", "bảng"), 2.5)
            if img is None and self.at == "chat" and not missed:   # có tin mới thì khung chat trôi lên nên bấm trượt: nhìn lại rồi bấm lại
                missed = 1
                continue
            missed, had = 0, self.joined
            img = self.until(("danh sách", "bảng"), 4) if img is None else img
            if img is None and self.at == "bản đồ vàng":   # game chỉ đưa tới ô đất đó: bấm thẻ trên bản đồ
                page, *edge, pin = spread(self.tool.device, self.look()[0])
                for x, y, left in [c for c in clocks(page, self.tool.reader) or cards(self.tool.reader.read(page)) if not covered(*c[:2], *edge)][:1]:
                    self.join(time.time() + left, (x, y + 48, *pin), (x, y, *pin))
            elif self.at == "danh sách":
                if not self.sign() and self.joined > had:   # bảng đóng giữa chừng: mở lại, còn mấy trận nữa
                    self.leave("bản đồ vàng")
                    continue
                spots |= {at} - {None}
            elif self.at == "bảng":
                self.ask(img)
            self.tried.append((time.time() + OVER, at, who))
            self.leave("bản đồ vàng")
        self.leave("bản đồ vàng")
        return self.joined > before

    def channel(self):
        """Đang ở màn chat: sang kênh liên minh. Trả về ảnh, None nếu không thấy kênh đó."""
        for drag in (0, 600, 600, -600, -600, -600, -600):   # cột kênh dài hơn màn hình: kéo lên đầu cột rồi lần xuống
            if drag:
                self.tool.device.swipe(72, 700 - drag / 2, 72, 700 + drag / 2, 500)
            self.tool.wait(1 if drag else 0.2)
            img, now = self.steady()
            if now != "chat":
                return None
            y = shield(img)
            if y and np.median(img[max(0, y - 25):y + 25, 6:16].max(axis=2)) > 90:   # kênh đang mở thì nền sáng hơn
                return img
            if y:
                self.press((72, y))
                until = time.time() + 1.5
                while True:   # kênh mở ra thì ô của nó sáng lên
                    self.tool.wait(0.2)
                    img, now = self.steady()
                    if now != "chat":
                        return None
                    if time.time() > until or np.median(img[max(0, y - 25):y + 25, 6:16].max(axis=2)) > 90:
                        return img
        self.tool.log("   Không thấy kênh liên minh trong chat.")
        return None

    def invite(self, turns, spots=()):
        """Đang ở màn chat: thẻ tổng tiến công mới nhất còn xin được trong kênh liên minh, None nếu không có.
        turns: xem mấy màn tin. spots: các ô đất vừa xem xong, thẻ ở đó thì bỏ qua."""
        img = self.channel()
        for turn in range(turns + 1):
            if img is None:
                break
            self.tried = [t for t in self.tried if t[0] > time.time()]
            for y, at, who in invites(img, self.tool.reader):
                if at not in spots and not any(at == a and SequenceMatcher(None, w, who).ratio() > 0.6 for _, a, w in self.tried):
                    return self.drift(img, y), at, who
            if turn < turns:
                if turn:   # xem tin cũ hơn; lần đầu thì chỉ nhìn lại, vì tin nhắn hiện sau khung chat một nhịp
                    self.tool.device.swipe(520, 500, 520, 1150, 500)
                self.tool.wait(1.2 if turn else 0.8)
                img, now = self.steady()
                img = img if now == "chat" else None
        return None

    def drift(self, img, y):
        """Đọc chữ mất một hai giây, trong lúc đó có tin mới là khung chat trôi lên: chụp lại xem nút của thẻ giờ ở hàng nào."""
        top = max(0, y - 120)
        now = self.tool.device.screenshot()
        _, score, _, (_, at) = cv2.minMaxLoc(cv2.matchTemplate(now[:1480, 290:760], img[top:y + 40, 290:760], cv2.TM_CCOEFF_NORMED))
        return at + y - top if score > 0.9 else y

    def leave(self, home="nhà"):
        """Quay về màn Pinball, hay chỉ về tới bản đồ. Nút X của bản đồ nằm đúng chỗ nút 夺金 nên phải nhìn rõ đang ở đâu mới bấm,
        bấm rồi thì chờ màn đổi hẳn mới bấm tiếp."""
        end, last, was = time.time() + 25, 0, None
        while time.time() < end and not self.tool.stopped:
            img, now = self.look()
            if now in (home, "nhà"):
                return
            if time.time() > last + 1.5 or now and now != was:
                cross = img.shape[:2] == SIZE and not dark(img) and cv2.matchTemplate(img[1480:1600, 380:520], CROSS, cv2.TM_CCOEFF_NORMED).max() > 0.8   # màn tối là có bảng khác đè lên, bấm X không ăn
                at = BACK if now == "bảng" else CLOSE if now in ("bản đồ vàng", "chat", "danh sách") or cross else None
                if at:
                    self.tool.go(at, 0.2)
                    last, was = time.time(), now
            self.tool.wait(0.2)


class Watcher(Climber):
    """Chỉ canh tổng tiến công, không đánh ải."""

    def __init__(self, device, reader, log=print):
        super().__init__(device, reader, log)
        self.rally, self.told = Rally(self), False

    def cures(self):
        return {name: do for name, do in super().cures().items() if "thẻ thú" not in name}

    def step(self, img):
        if not self.told and self.where(img) == "nhà":
            self.log("Đang canh loa ở màn chính. Có người mở tổng tiến công là tool vào xin.")
            self.told = True
        self.watch(img)

    def summary(self):
        return f"Lần này {self.rally.total()}" + (f", tự gỡ {self.escape.solved} chỗ kẹt." if self.escape.solved else ".")
