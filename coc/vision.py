"""Đọc chữ trên màn hình. So chữ không dấu vì OCR hay đọc sai dấu tiếng Việt."""
import difflib
import re
import unicodedata
from dataclasses import dataclass

import cv2
import numpy as np

from .ban import TEXT, TRUNG

KEEP = "[^a-z0-9%" + ("\u4e00-\u9fff]" if TRUNG else "]")   # bản Việt bỏ chữ Hán, vì đó là máy đọc nhầm


def picture(path, how=cv2.IMREAD_COLOR):
    """Đọc ảnh từ tệp. cv2.imread không mở được thư mục tên có dấu, như C:\\Users\\Tuấn."""
    return cv2.imdecode(np.fromfile(path, np.uint8), how)


def plain(text):
    text = text.replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return re.sub(KEEP, "", text.lower())


@dataclass
class Word:
    text: str
    x: float
    y: float
    score: float = 1.0


class Reader:
    def __init__(self, ocr=None):
        """ocr là máy đọc của điện thoại (xem ocr.py), không có thì dùng RapidOCR."""
        if not ocr:
            from rapidocr_onnxruntime import RapidOCR
            ocr = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)   # dùng hết nhân cũng không nhanh hơn, chỉ nặng máy
            self.pad = True
        self.ocr = ocr
        self.known = {}   # các ô đã đọc: màn hình đứng yên thì chữ trên nút vẫn y nguyên từng điểm ảnh, khỏi đọc lại

    pad = False

    def read(self, img):
        # RapidOCR tự phóng cạnh ngắn lên 736 nên một dải hẹp lại đọc lâu hơn cả màn hình: đệm đen cho đủ cạnh.
        h, w = img.shape[:2]
        if self.pad and min(h, w) < 400:
            img = cv2.copyMakeBorder(img, 0, max(0, 736 - h), 0, max(0, 736 - w), cv2.BORDER_CONSTANT)
        result, _ = self.ocr(img, use_cls=False)  # chữ trong game luôn thẳng, khỏi dò xoay
        words = []
        for box, text, score in result or []:
            words.append(Word(text, sum(p[0] for p in box) / 4, sum(p[1] for p in box) / 4, float(score)))
        return words

    def line(self, img):
        """Đọc thẳng một ô chỉ có một dòng chữ, khỏi dò chữ."""
        key = img.shape, img.tobytes()
        if (line := self.known.get(key)) is None:
            result, _ = self.ocr(img, use_det=False, use_cls=False)
            line = (result[0][0], float(result[0][1])) if result else ("", 0.0)
            if len(self.known) > 300:
                self.known.clear()
            self.known[key] = line
        return line


def find(words, wanted, ratio=0.82):
    """Tìm chữ trên màn hình. "A|B" nghĩa là A, không có thì B."""
    options = wanted.split("|")
    for option in options + [t for o in options for t in TEXT.get(o, "").split("|") if t]:
        word = _find_one(words, option, ratio)
        if word:
            return word
    return None


def _find_one(words, wanted, ratio):
    """Dòng chữ khớp nhất. Chữ ngắn phải khớp hẳn để khỏi bấm nhầm."""
    w = plain(wanted)
    enough, close = (3, 6) if re.search("[\u4e00-\u9fff]", w) else (5, 5)   # chữ Hán ngắn hơn: từ mấy chữ thì được nằm trong câu dài, được sai
    best, best_score = None, 0
    for word in words:
        p = plain(word.text)
        if not p:
            continue
        if p == w:
            score = 1.0
        elif len(w) >= enough and w in p:
            score = 0.95
        elif len(w) >= close:
            score = difflib.SequenceMatcher(None, w, p).ratio()
        else:
            score = 0
        if score >= ratio and score > best_score:
            best, best_score = word, score
    return best


def multiplier(words):
    """Hệ số nhân như 1x, 20x. OCR hay đọc số 1 thành chữ L. Không đọc được thì None."""
    found = set()
    for word in words:
        m = re.fullmatch(r"[xX×]?\s*([\dlLI]{1,3})\s*[xX×]?", word.text.strip())
        if m and re.search("[xX×]", word.text):
            found.add(int(re.sub("[lLI]", "1", m.group(1))))
    return found.pop() if len(found) == 1 else None


def number_under(words, near):
    """Số nằm ngay dưới một nút, ví dụ số đuốc dưới nút Đi tiếp."""
    for word in words:
        if abs(word.x - near.x) < 60 and 0 < word.y - near.y < 90 and re.fullmatch(r"[\d.,]+", word.text):
            return int(re.sub(r"\D", "", word.text) or 0)
    return None


def number_left(words, title):
    """Số nằm bên trái tiêu đề, ví dụ số đuốc ở màn chính sự kiện."""
    for word in words:
        if word.x < title.x and abs(word.y - title.y) < 25 and re.fullmatch(r"[\d.,]+", word.text):
            return int(re.sub(r"\D", "", word.text) or 0)
    return None


def percents(words):
    out = []
    for word in words:
        for m in re.findall(r"(?<![\d.,])(\d{1,3})(?:[.,]\d+)?\s*%", word.text):
            if int(m) <= 100:
                out.append((int(m), word))
    return out


def win_rate(words, label):
    """Tỷ lệ thắng cùng dòng hoặc ngay cạnh nhãn, "80% + 5%" thì cộng lại. Không chắc thì trả None."""
    near = find(words, label)
    if near is None:
        return None
    found = [(v, w) for v, w in percents(words) if w is near]
    if not found:
        found = [(v, w) for v, w in percents(words) if abs(w.y - near.y) < 60 and abs(w.x - near.x) < 300]
    values = [v for v, _ in found]
    if len(values) == 1:
        return values[0]
    if len(values) == 2 and any("+" in w.text for w in words if abs(w.y - near.y) < 60):
        return min(100, sum(values))
    return None
