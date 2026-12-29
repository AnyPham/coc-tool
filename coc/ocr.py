"""Đọc chữ trên điện thoại: cùng hai mô hình và cùng cách làm với RapidOCR ở máy tính, nhưng chỉ cần numpy và OpenCV
vì các thư viện khác của RapidOCR không chạy được trên Android.

spot và name là hai hàm chạy mô hình (dò chỗ có chữ, đọc một dòng chữ): nhận mảng số (mấy ảnh, 3, cao, rộng), trả về mảng số.
letters là các chữ mà mô hình đọc được, theo thứ tự.
"""
import math

import cv2
import numpy as np

SIDE, LESS, STEP = 736, 0.8, 32   # ảnh có cạnh ngắn từ chừng này trở lên thì thu nhỏ lại rồi mới dò cho nhanh; hai cạnh phải chia hết cho 32
TALL, WIDE, BATCH = 48, 192, 6   # một dòng chữ đưa về cao 48, rộng ít nhất 192 (RapidOCR để 320, chậm gấp rưỡi mà chữ ra vẫn vậy), mỗi lần đọc 6 dòng
LIKELY, SURE = 0.3, 0.5     # từng điểm ảnh, rồi cả khung, phải chắc chừng này mới coi là chữ; đọc ra chữ cũng vậy
GROW = 1.6                  # mô hình chỉ khoanh phần lõi của dòng chữ, phải nới khung ra


def whole(size):
    """Cỡ ảnh gần nhất mà hai cạnh chia hết cho 32."""
    return tuple(int(round(int(v) / STEP) * STEP) for v in size)


def numbers(img):
    return (img.astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)


def corners(rect):
    """Bốn góc của khung chữ nhật: trên trái, trên phải, dưới phải, dưới trái."""
    a, b, c, d = sorted(cv2.boxPoints(rect), key=lambda p: p[0])
    (a, b), (c, d) = sorted((a, b), key=lambda p: p[1]), sorted((c, d), key=lambda p: p[1])
    return np.array([a, c, d, b])


def sure(heat, box):
    """Trung bình của bản đồ heat trong khung."""
    h, w = heat.shape
    x0, y0 = np.clip(np.floor(box.min(0)).astype(int), 0, (w - 1, h - 1))
    x1, y1 = np.clip(np.ceil(box.max(0)).astype(int), 0, (w - 1, h - 1))
    mask = np.zeros((y1 - y0 + 1, x1 - x0 + 1), np.uint8)
    cv2.fillPoly(mask, [(box - (x0, y0)).astype(np.int32)], 1)
    return cv2.mean(heat[y0:y1 + 1, x0:x1 + 1], mask)[0]


def frames(heat, height, width):
    """Khung của từng dòng chữ trên bản đồ heat, đổi ra tọa độ của ảnh height x width, xếp từ trên xuống, trái sang phải."""
    h, w = heat.shape
    mask = cv2.dilate((heat > LIKELY).astype(np.uint8), np.ones((2, 2), np.uint8))
    out = []
    for contour in cv2.findContours(mask * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[-2][:1000]:
        rect = cv2.minAreaRect(contour)
        if min(rect[1]) < 3 or sure(heat, corners(rect)) < SURE:
            continue
        more = rect[1][0] * rect[1][1] * GROW / (rect[1][0] + rect[1][1])   # mỗi phía nới diện tích * GROW / chu vi
        at, (a, b), turn = cv2.minAreaRect(corners(rect).astype(np.int32))
        box = corners((at, (a + more, b + more), turn))
        if min(a, b) + more < 5:
            continue
        box = np.clip(np.round(box / (w, h) * (width, height)), 0, (width - 1, height - 1)).astype(np.float32)
        if min(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[0] - box[3])) >= 4:
            out.append(box)
    out.sort(key=lambda p: (p[0][1], p[0][0]))
    for i in range(1, len(out)):   # cùng một hàng thì xếp theo chiều ngang
        for j in range(i, 0, -1):
            if abs(out[j][0][1] - out[j - 1][0][1]) >= 10 or out[j][0][0] >= out[j - 1][0][0]:
                break
            out[j - 1], out[j] = out[j], out[j - 1]
    return out


def cut(img, box):
    """Cắt một dòng chữ ra cho thẳng."""
    w = int(max(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[2] - box[3])))
    h = int(max(np.linalg.norm(box[0] - box[3]), np.linalg.norm(box[1] - box[2])))
    turn = cv2.getPerspectiveTransform(box, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    line = cv2.warpPerspective(img, turn, (w, h), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    return np.rot90(line) if h >= 1.5 * w else line


class Ocr:
    def __init__(self, spot, name, letters):
        self.spot, self.name, self.letters = spot, name, ["", *letters, " "]

    def __call__(self, img, use_det=True, use_cls=False):
        """Như RapidOCR: ([[khung, chữ, độ chắc]], None), hoặc ([[chữ, độ chắc]], None) khi ảnh chỉ là một dòng chữ."""
        h, w = img.shape[:2]
        if max(h, w) > 2000 or min(h, w) < 30:   # quá to hay quá nhỏ thì đưa về cỡ vừa
            k = 2000 / max(h, w) if max(h, w) > 2000 else 30 / min(h, w)
            img = cv2.resize(img, whole((w * k, h * k)))
        if not use_det:
            return [list(r) for r in self.read([img])], None
        boxes = self.find(img)
        lines = self.read([cut(img, box) for box in boxes])
        back = np.float32([w / img.shape[1], h / img.shape[0]])
        return [[(box * back).tolist(), *line] for box, line in zip(boxes, lines) if line[1] >= SURE] or None, None

    def find(self, img):
        h, w = img.shape[:2]
        k = LESS if min(h, w) >= SIDE else 1   # dải hẹp thì để nguyên cỡ: chữ trong game đủ to, không cần phóng lên như RapidOCR
        size = tuple(max(STEP, v) for v in whole((w * k, h * k)))
        heat = self.spot(numbers(cv2.resize(img, size, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR))[None])
        return frames(heat[0, 0], h, w)

    def read(self, lines):
        """[(chữ, độ chắc)] của từng ảnh, mỗi ảnh là một dòng chữ."""
        out = [None] * len(lines)
        order = sorted(range(len(lines)), key=lambda i: lines[i].shape[1] / lines[i].shape[0])   # dài gần bằng nhau thì đọc chung
        for part in (order[i:i + BATCH] for i in range(0, len(order), BATCH)):
            wide = int(TALL * max(WIDE / TALL, *(lines[i].shape[1] / lines[i].shape[0] for i in part)))
            batch = np.zeros((len(part), 3, TALL, wide), np.float32)
            for row, i in zip(batch, part):
                h, w = lines[i].shape[:2]
                w = min(wide, math.ceil(TALL * w / h))
                row[:, :, :w] = numbers(cv2.resize(lines[i], (w, TALL)))
            for i, guess in zip(part, self.name(batch)):
                best, chance = guess.argmax(1), guess.max(1)
                keep = (best > 0) & np.r_[True, best[1:] != best[:-1]]
                out[i] = "".join(self.letters[c] for c in best[keep]), float(chance[keep].mean()) if keep.any() else 0.0
        return out
