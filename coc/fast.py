"""Đọc nhanh hai màn gặp nhiều nhất: Tiến Lên và nhặt đồ.

Lần đầu gặp thì đọc cả màn hình và nhớ vị trí các dòng chữ. Từ lần sau chỉ đọc đúng mấy dòng đó.
Thiếu hoặc nghi ngờ dòng nào là quay về đọc cả màn hình.
"""
import re

import cv2

from . import codex
from .vision import Word, find

STAGE, GO = "Chặng Phiêu Lưu|Adventure Stage", "Tiến Lên|Advance"
TOUCH = "Chạm điểm bất kì để tiếp tục|Tap anywhere to continue"
SCORE = re.compile(r"\W*\d[\d.,]{2,6}")
SURE = 0.8


def gray(img, box):
    x0, y0, x1, y1 = box
    return cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)


class FastReader:
    def __init__(self, reader):
        self.full, self.go, self.loots, self.shape = reader, None, [], None
        self.was_fast, self.force_full = False, False

    def read(self, img):
        if img.shape != self.shape:
            self.shape, self.go, self.loots = img.shape, None, []
        words = None if self.force_full else (self.read_loot(img) or self.read_go(img))
        self.was_fast, self.force_full = words is not None, False
        if words is None:
            words = self.full.read(img)
            self.learn(img, words)
        return words

    def box(self, x0, y, x1, height):
        h, w = self.shape[:2]
        return max(0, int(x0)), max(0, int(y - height / 2)), min(w, int(x1)), min(h, int(y + height / 2))

    def line(self, img, box):
        """Một dòng chữ trong ô, None nếu máy đọc không chắc."""
        text, score = self.full.line(img[box[1]:box[3], box[0]:box[2]])
        text = text.strip()
        return Word(text, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, score) if text and score >= SURE else None

    # ---- nhặt đồ ----
    def read_loot(self, img):
        for touch, name, score in self.loots:
            t = self.line(img, touch)
            if not t or not find([t], TOUCH):
                continue
            n, s = self.line(img, name), self.line(img, score)
            if n and s and codex.name_of(n.text) and SCORE.fullmatch(s.text):
                return [t, n, s]
        return None

    # ---- Tiến Lên ----
    def read_go(self, img):
        if not self.go:
            return None
        title, button, fuel, look = self.go
        now = gray(img, button)
        # Bảng nhặt đồ đang hiện lên thì nút bị mờ và tối đi: không coi là màn Tiến Lên.
        if abs(now.mean() - look.mean()) > 0.2 * look.mean() \
                or cv2.matchTemplate(now, look, cv2.TM_CCOEFF_NORMED).max() < 0.85:
            return None
        t, b, f = (self.line(img, x) for x in (title, button, fuel))
        if t and b and f and find([t], STAGE) and re.search(r"\d+$", t.text) and find([b], GO) \
                and re.fullmatch(r"\D*\d{1,5}", f.text):
            return [t, b, f]
        return None

    def learn(self, img, words):
        w = self.shape[1]
        touch = find(words, TOUCH)
        if touch:
            name, value = codex.loot(words, self.shape)
            if name and value:
                n = next(v for v in words if codex.name_of(v.text) == name)
                s = next(v for v in words if SCORE.fullmatch(v.text) and codex.number(v.text) == value)
                if not any(abs((b[1] + b[3]) / 2 - n.y) < 0.02 * w for _, b, _ in self.loots):
                    # Ô điểm để rộng cho số dài hơn; ô tên trải gần hết bề ngang.
                    self.loots.append((self.box(0.2 * w, touch.y, 0.8 * w, 0.05 * w),
                                       self.box(0.14 * w, n.y, 0.9 * w, 0.075 * w),
                                       self.box(0.42 * w, s.y, 0.65 * w, 0.06 * w)))
            return
        title, go = find(words, STAGE), find(words, GO)
        if self.go or not title or not go:
            return
        fuel = next((v for v in words if abs(v.x - go.x) < 0.1 * w and 0 < v.y - go.y < 0.1 * w
                     and re.search(r"\d", v.text)), None)
        if fuel:
            button = self.box(go.x - 0.11 * w, go.y, go.x + 0.11 * w, 0.055 * w)
            self.go = (self.box(title.x - 0.36 * w, title.y, title.x + 0.36 * w, 0.07 * w), button,
                       self.box(fuel.x - 0.055 * w, fuel.y, fuel.x + 0.07 * w, 0.05 * w), gray(img, button))
