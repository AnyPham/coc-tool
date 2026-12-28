"""Vẽ giả khung chat liên minh và bảng danh sách tổng tiến công: chỗ đứng, cỡ và màu đo từ hình thật của game, tên người thì bịa."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
GREEN, GREY, PURPLE = (36, 220, 144), (163, 161, 161), (117, 67, 77)
RED = (100, 80, 235)
TABS = ["Thế Giới", "Hội Lá Xanh", "Nhóm Đổi Thú", "Nhóm Ngôi Sao", "Đội"]


@lru_cache(maxsize=None)
def font(size):
    return ImageFont.truetype("segoeuib.ttf", size)


def write(img, texts):
    """texts: [(chữ, x giữa, y giữa, cỡ, màu, có viền đen không)]."""
    page = Image.fromarray(img)
    draw = ImageDraw.Draw(page)
    for text, x, y, size, color, edge in texts:
        draw.text((x, y), text, color, font(size), "mm", stroke_width=3 * edge, stroke_fill=(20, 15, 15))
    return np.array(page)


def box(img, x0, y0, x1, y1, color, line=4):
    cv2.rectangle(img, (x0, y0), (x1, y1), (20, 15, 15), -1)
    cv2.rectangle(img, (x0 + line, y0 + line), (x1 - line, y1 - line), color, -1)


def bottom(img):
    """Nút X dưới đáy, chung cho mọi bảng."""
    img[1492:] = (37, 27, 27)
    cross = cv2.imread(str(HERE.parent / "doi-hinh" / "nut-x.png"))
    h, w = cross.shape[:2]
    img[1540 - h // 2:1540 - h // 2 + h, 449 - w // 2:449 - w // 2 + w] = cross


def chat(cards=(), tab=1, tabs=TABS, top=64, invites=()):
    """Khung chat đang mở kênh thứ tab; kênh số 1 là liên minh, có hình cái khiên. top là hàng của hình kênh đầu tiên.

    cards: [(y của nút, ô đất, số người, chữ trên nút, người mở)], chữ khác "Tham Gia" thì nút xám. invites: thư mời vào nhóm, [(y của nút)].
    """
    img = np.full((1600, 900, 3), (244, 241, 244), np.uint8)
    img[:, :143] = (46, 20, 14)
    texts = []
    for i, name in enumerate(tabs):
        y = top + 156 * i
        if not -60 < y < 1300:
            continue
        if i == tab:
            img[max(0, y - 62):y + 92, :140] = (144, 91, 86)
        if name == TABS[1]:
            mark = cv2.cvtColor(cv2.imread(str(HERE.parent / "doi-hinh" / "khien.png"), cv2.IMREAD_GRAYSCALE), cv2.COLOR_GRAY2BGR)
            part = (mark * (1, 0.75, 0.85)).astype(np.uint8)[max(0, 40 - y):]   # phe khác thì khiên màu khác
            img[max(0, y - 40):max(0, y - 40) + len(part), 32:112] = part
        else:
            cv2.circle(img, (72, y), 52, (200 - 40 * i, 90 + 30 * i, 60 + 35 * i), -1)
        texts.append((name[:10], 72, y + 61, 22, (255, 255, 255), True))
    img[:, 139:143] = (20, 15, 15)
    for y, at, count, text, who in cards:
        box(img, 290, y - 208, 756, y + 35, (250, 250, 250))
        img[y - 203:y - 40, 294:447] = RED
        box(img, 332, y - 162, 410, y - 84, (60, 120, 205), 6)
        img[y - 40:y - 34, 290:756] = (20, 15, 15)
        img[y - 33:y + 31, 295:751] = GREEN if text == "Tham Gia" else GREY
        texts += [("Mình mở Tổng Tấn Công!", 585, y - 179, 19, (125, 80, 90), False), (at, 560, y - 132, 24, (20, 20, 20), False),
                  (count, 520, y - 98, 24, (20, 20, 20), False), (text, 522, y, 30, (255, 255, 255), True), (who, 465, y - 241, 28, (20, 20, 20), False)]
    for y in invites:
        box(img, 290, y - 208, 756, y + 35, (250, 250, 250))
        img[y - 33:y + 31, 295:751] = GREEN
        texts += [("Mời bạn vào nhóm Đổi Thú", 522, y - 130, 26, (20, 20, 20), False), ("Tham Gia", 522, y, 30, (255, 255, 255), True)]
    img[1336:1492, 143:] = (110, 75, 80)
    box(img, 156, 1358, 660, 1466, (229, 205, 207))
    cv2.circle(img, (682, 1410), 54, (20, 15, 15), -1)
    cv2.circle(img, (682, 1410), 48, (230, 70, 150), -1)
    cv2.circle(img, (821, 1408), 66, (20, 15, 15), -1)
    cv2.circle(img, (821, 1408), 61, (30, 205, 110), -1)
    cv2.fillPoly(img, [np.array([(775, 1412), (858, 1378), (830, 1445), (812, 1425)])], (250, 250, 250))
    texts += [("Chạm để nhập...", 320, 1412, 32, (130, 105, 110), False), ("Tìm Kiếm", 70, 1461, 22, (255, 255, 255), True)]
    img = write(img, texts)
    bottom(img)
    return img


def board(rows, top=284, seconds=294):
    """Bảng danh sách tổng tiến công. rows: [(ô đất, số người, chữ trên nút, người mở)], chữ khác "Tham Gia" thì nút xám."""
    img = np.full((1600, 900, 3), (70, 50, 40), np.uint8)
    img[top - 66:top - 4, :320] = (35, 25, 25)
    img[top - 4:top] = (20, 15, 15)
    img[top:1492] = PURPLE
    texts = [("Tổng Tấn Công", 232, top - 35, 26, (255, 255, 255), True)]
    for i, (at, count, text, who) in enumerate(rows):
        y = top + 38 + 344 * i   # hàng ghi tên đội và giờ
        if y > 1500:
            break
        cv2.rectangle(img, (266, y - 28), (700, y + 30), (15, 12, 12), -1)
        box(img, 42, y + 22, 858, y + 298, RED)
        img[y + 26:y + 294, 46:240] = (240, 250, 250)
        img[y + 160:y + 280, 266:836] = (60, 45, 140)
        box(img, 578, y + 181, 822, y + 262, GREEN if text == "Tham Gia" else GREY, 5)
        left = seconds + 2 * i
        texts += [("Đơn Vị Tiêu Chuẩn", 400, y, 30, (255, 255, 255), False), (f"00:{left // 60:02d}:{left % 60:02d}", 632, y, 24, (255, 255, 255), False),
                  ("Ảo Ảnh", 149, y + 204, 28, (20, 20, 20), False), (at, 148, y + 246, 28, (20, 20, 20), False),
                  (who, 456, y + 70, 30, (255, 255, 255), True), (count, 350, y + 123, 30, (255, 255, 255), True),
                  (text, 700, y + 222, 30, (255, 255, 255), True)]
    img = write(img, texts)
    bottom(img)
    return img
