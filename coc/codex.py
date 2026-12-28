"""Điểm cao nhất của từng cổ vật: đọc từ màn Bộ sưu tập và so với món vừa nhặt."""
import difflib
import json
import re
from pathlib import Path

from .ban import _book
from .vision import find, plain

NAMES = json.loads((Path(__file__).parent.parent / "kich-ban" / "ten-co-vat.json").read_text(encoding="utf-8"))
CN = _book.get("co_vat", {})   # tên tiếng Trung của cổ vật, bản Việt thì rỗng
TOTAL = "Tổng Giá Trị|Total Value"


def name_of(text):
    p, best, best_score = plain(text), None, 0.78
    for vi, en in NAMES:
        for n in filter(None, (plain(vi), plain(en), plain(CN.get(vi, "")))):
            score = 0.99 if n in p else difflib.SequenceMatcher(None, n, p).ratio()
            if score > best_score:
                best, best_score = vi, score
    return best


def number(text):
    digits = re.sub(r"\D", "", text)
    return int(digits) if 2 <= len(digits) <= 7 and not re.search(r"[A-Za-z]{2,}", text) else None


def items(words, width):
    """Các cặp (tên, điểm). Điểm nằm ngay dưới tên; không đọc được điểm thì là None."""
    out = {}
    for w in words:
        name = name_of(w.text)
        if not name:
            continue
        below = [(v.y - w.y, number(v.text)) for v in words
                 if 0.02 * width < v.y - w.y < 0.13 * width and abs(v.x - w.x) < 0.09 * width]
        below = sorted((d, n) for d, n in below if n is not None)
        out[name] = below[0][1] if below else None
    return out


def has_score(words, shape):
    """Giữa màn hình có một số đứng riêng, tức là cổ vật có điểm chứ không phải bùa."""
    h, w = shape[:2]
    return any(re.fullmatch(r"\W*\d{3,5}", v.text) and abs(v.x - w / 2) < 0.15 * w and 0.5 * h < v.y < 0.7 * h
               for v in words)


def loot(words, shape):
    """Món vừa nhặt: (tên, điểm), thiếu gì thì None. Món thường có điểm ngay dưới tên;
    món hiếm có tên ở trên cùng, điểm ở giữa màn hình, nên tìm hai thứ riêng."""
    h, w = shape[:2]
    names = {n for n in (name_of(v.text) for v in words if v.y > 0.12 * h) if n}
    scores = {int(re.sub(r"\D", "", v.text)) for v in words
              if re.fullmatch(r"\W*\d[\d.,]{2,6}", v.text) and len(re.sub(r"\D", "", v.text)) in (3, 4, 5)
              and abs(v.x - w / 2) < 0.15 * w and 0.5 * h < v.y < 0.7 * h}
    return (names.pop() if len(names) == 1 else None), (scores.pop() if len(scores) == 1 else None)


def total(words, width):
    label = find(words, TOTAL)
    if not label:
        return None
    inline = number(label.text.split(":")[-1]) if ":" in label.text else None
    right = [number(v.text) for v in words if v.x > label.x and abs(v.y - label.y) < 0.05 * width]
    right = [n for n in right if n is not None]
    return inline or (max(right) if right else None)
