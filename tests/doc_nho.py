"""Máy đọc chữ cho bài thử: game giả cứ đưa đi đưa lại mấy ảnh, ảnh nào đọc rồi thì nhớ, khỏi đọc lại."""
import hashlib

from coc.vision import Reader


class Memo:
    def __init__(self, ocr):
        self.ocr, self.known = ocr, {}

    def __call__(self, img, **how):
        key = hashlib.md5(img.tobytes()).digest(), img.shape, *sorted(how.items())
        if key not in self.known:
            self.known[key] = self.ocr(img, **how)
        return self.known[key]


def quick_reader():
    reader = Reader()
    reader.ocr = Memo(reader.ocr)
    return reader
