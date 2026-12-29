"""Màn hình dài của điện thoại: ghép về khuôn 900x1600 mà các tool quen nhìn, rồi đổi chỗ bấm ngược lại màn hình thật.

Game vẽ theo bề ngang, nên thu về ngang 900 thì điện thoại nào cũng như nhau, chỉ khác bề cao. Đo trên ảnh thật cao từ 1950 tới 2033:
  - thứ bám mép trên (số ải, tên sự kiện) tụt xuống một khúc là phần game chừa cho tai thỏ
  - thứ bám mép dưới (nút bấm, thẻ thú) tụt xuống đúng phần dôi ra so với 1600
  - bảng nổi nằm giữa hai khúc đó, riêng bảng danh sách tổng tiến công thì bám trọn mép dưới
  - khung chat thì cột kênh bám mép trên, tin nhắn bám mép dưới
  - sân đấu (bàn 5x5, thú, trùm) thì phóng to ra
"""
import cv2
import numpy as np

from .ban import HERE
from .device import BADGE
from .fish import button
from .learn import glow
from .rally import bars, board, chatting
from .vision import picture

WIDE, TALL = 900, 1600
GROW = 1372   # màn dôi ra chừng này điểm thì sân đấu to gấp đôi
LABEL = picture(HERE / "doi-hinh" / "nhan-18.png", cv2.IMREAD_GRAYSCALE)   # nét chữ của nhãn 18+, có ở mọi màn
# Các nút tròn (x, y, sắc màu từ, đến): vòng khắc hệ ở góc trái trên của sân đấu, hàng nút lọc hệ ở màn xếp đội hình.
WHEEL = (102, 40, 98, 118), (52, 80, 12, 27), (71, 137, 5, 22)
FILTERS = (200, 1388, 98, 118), (300, 1388, 168, 180), (400, 1388, 35, 65), (500, 1388, 5, 22), (600, 1388, 14, 30)


def notch(img):
    """Game chừa mép trên bao nhiêu điểm, tính theo chỗ của nhãn 18+. None nếu không thấy nhãn."""
    area = cv2.cvtColor(img[60:330, 610:740], cv2.COLOR_BGR2GRAY)
    thin = cv2.subtract(area, cv2.morphologyEx(area, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)))
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(thin, LABEL, cv2.TM_CCOEFF_NORMED))
    return max(0, y - 35) if score > 0.5 and abs(x - 26) < 5 else None


def bare(img):
    """Nhãn 18+ của game đang hiện sáng nguyên: game nằm trên cùng. Có bảng của app khác trùm lên thì nhãn tối đi hay mất hẳn."""
    down = notch(img)
    return down is not None and np.percentile(img[95 + down:165 + down, 636:705], 97) > 215


def lit(img, spots, down):
    """Các nút tròn có đang sáng ở đúng chỗ, tụt xuống down điểm, không. Có bảng nổi đè lên thì chúng bị tối đi."""
    for x, y, low, high in spots:
        h, s, v = cv2.cvtColor(img[y + down - 20:y + down + 20, x - 20:x + 20], cv2.COLOR_BGR2HSV).reshape(-1, 3).T
        if ((h >= low) & (h <= high) & (s > 100) & (v > 120)).mean() < 0.2:
            return False
    return True


def pill(img):
    """Hàng trên cùng của ô đen ghi giờ ở bảng xin tham gia tổng tiến công, None nếu không có. Bảng này chưa đo được trên màn dài."""
    light = img[600:1400].max(2)
    row = (np.c_[light[:, 349:361], light[:, 541:551]].max(1) < 40) & (np.c_[light[:, 322:336], light[:, 566:580]].min(1) > 32)
    edge = np.flatnonzero(np.diff(np.r_[False, row, False]))
    return next((600 + int(a) for a, b in zip(edge[::2], edge[1::2]) if 34 <= b - a <= 60), None)


class View:
    """Ảnh 900x1600 ghép từ các mảnh của màn hình thật, mảnh sau đè mảnh trước.

    Mảnh là (trên, dưới, trái, phải, to, ngang, dọc): điểm (x, y) của khuôn nằm ở (to * x + ngang, to * y + dọc) trên màn hình thật.
    """

    def __init__(self, *parts):
        self.parts = parts

    def fold(self, img):
        out = np.zeros((TALL, WIDE, 3), np.uint8)
        for y0, y1, x0, x1, k, dx, dy in self.parts:
            small = img if k == 1 else cv2.resize(img, (round(WIDE / k), round(len(img) / k)), interpolation=cv2.INTER_AREA)
            dx, dy = round(dx / k), round(dy / k)
            y0, y1, x0, x1 = max(y0, -dy), min(y1, len(small) - dy), max(x0, -dx), min(x1, small.shape[1] - dx)
            out[y0:y1, x0:x1] = small[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        return out

    def part(self, x, y):
        return next((p for p in reversed(self.parts) if p[0] <= y < p[1] and p[2] <= x < p[3]), self.parts[0])

    def real(self, x, y, part=None):
        """Điểm (x, y) của khuôn nằm ở đâu trên màn hình thật."""
        *_, k, dx, dy = part or self.part(x, y)
        return k * x + dx, k * y + dy


FLAT = View((0, 10 ** 6, 0, WIDE, 1, 0, 0))   # không ghép gì


class Long:
    def __init__(self, top=0):
        self.top = top
        self.img = self.view = self.usual = None

    def look(self, img, fold=True):
        """Khuôn 900x1600 của ảnh img rộng 900. fold=False thì giữ nguyên ảnh dài, cho tool tự tìm chữ như Tìm cổ vật."""
        seen = notch(img)
        self.top = self.top if seen is None else seen
        self.img, self.usual = img, self.choose(img)
        self.view = self.usual if fold else FLAT
        return self.view.fold(img) if fold else img

    def choose(self, img):
        """Mỗi loại màn ghép một kiểu, vì cùng một hàng mà màn này bám mép dưới, màn kia lại nằm giữa."""
        top, low = self.top, len(img) - TALL
        mid, zoom = (top + low) // 2, 1 + low / GROW

        def part(y0, y1, down, x0=0, x1=WIDE):
            return y0, y1, x0, x1, 1, 0, down

        def field(y0, y1, y, down):   # sân đấu, có hàng y tụt xuống down điểm
            return y0, y1, 0, WIDE, zoom, (1 - zoom) * WIDE / 2, down + y - zoom * y
        if lit(img, WHEEL, top) and lit(img, FILTERS, low):   # xếp đội hình; mảnh cuối là nút A
            return View(part(0, 340, top), field(340, 920, 920, low), part(920, TALL, low), part(780, 900, low, 760))
        if lit(img, WHEEL, top):   # đang đánh
            return View(part(0, 130, top), field(130, 1000, 130, top), part(1000, TALL, low))
        if button(img[low:]):      # câu cá
            return View(part(0, 200, top), part(200, 900, mid), part(900, TALL, low))
        chat = View(part(0, TALL, low), part(0, 1345, top, 0, 143))
        if chatting(chat.fold(img)):
            return chat
        if 200 < (board(img[low:]) or 0) < 380:
            return View(part(0, TALL, low))
        # Bảng nổi cao, nút xanh ở giữa. Đất của bản đồ Săn Vàng cũng xanh lá, nhưng bản đồ thì nút X dưới đáy đang sáng.
        if glow(img[low:]) < 110 and bars(img[mid + 1250:mid + 1420], ((290, 330), (570, 610)), 130):
            return View(part(0, 80, top), part(80, 1480, mid), part(1480, TALL, low))
        time = pill(img)
        return View(part(0, 100, top), part(100, 1150, mid), part(1150, TALL, low),
                    *([] if time is None else [part(690, 840, time - 741)]))

    def flat(self):
        """Màn dài vừa nhìn, chưa ghép (xem device.spread). Bản đồ thì phóng to theo bề cao, còn thẻ, dấu và nút trên đó vẫn cỡ cũ."""
        return self.img, self.top, len(self.img) - TALL, (FLAT,)

    def whole(self):
        """Trọn màn hình vừa nhìn, thu nhỏ cho lọt khuôn: gặp màn lạ thì không biết ghép kiểu nào."""
        k = len(self.img) / TALL
        left, y0, right, y1 = BADGE
        img = self.img.copy()
        img[y0 + self.top:y1 + self.top, left:right] = 0   # nhãn 18+ màn nào cũng có, để lại là nhớ nhầm
        self.view = View((0, TALL, 0, WIDE, k, (1 - k) * WIDE / 2, 0))
        return self.view.fold(img)

    def seat(self, x, y):
        """Chỗ quen (x, y) của khuôn đang nằm ở đâu trong ảnh vừa ghép."""
        if self.view is self.usual:
            return x, y
        x, y = self.usual.real(x, y)
        *_, k, dx, dy = self.view.parts[0]
        return round((x - dx) / k), round((y - dy) / k)
