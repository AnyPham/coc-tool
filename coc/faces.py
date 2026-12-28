"""Nhận mặt thú trong ảnh game bằng cách so điểm đặc trưng với hình trong doi-hinh/thu."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .vision import picture

FACES = Path(__file__).parent.parent / "doi-hinh" / "thu"
SIFT = cv2.SIFT_create(contrastThreshold=0.02)
MATCH = cv2.BFMatcher()


@lru_cache(maxsize=None)
def known(name):
    """Điểm đặc trưng và vị trí chân của một hình mẫu, None nếu chưa có hình."""
    f = FACES / f"{name}.png"
    if not f.exists():
        return None
    img = picture(f, cv2.IMREAD_UNCHANGED)
    mask = (img[..., 3] > 128).astype(np.uint8) * 255
    k, d = SIFT.detectAndCompute(cv2.cvtColor(img[..., :3], cv2.COLOR_BGR2GRAY), mask)
    ys, xs = np.where(mask)
    return [p.pt for p in k], d, (float(xs.mean()), float(ys.max()))


def find(img, only, scale=1.0, need=6):
    """[(tên, x, y, số điểm khớp)] của các hình mẫu trong only, với (x, y) là chân thú trong img."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if scale != 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    k, d = SIFT.detectAndCompute(gray, None)
    if d is None or len(k) < 2:
        return []
    found = []
    for name in sorted(only):
        if not known(name):
            continue
        pts, desc, foot = known(name)
        good = [a for a, b in MATCH.knnMatch(desc, d, k=2) if a.distance < 0.75 * b.distance]
        if len(good) < need:
            continue
        M, inside = cv2.estimateAffinePartial2D(np.float32([pts[g.queryIdx] for g in good]),
                                                np.float32([k[g.trainIdx].pt for g in good]),
                                                ransacReprojThreshold=5)
        if M is None or inside.sum() < need or not 0.2 < np.hypot(M[0, 0], M[1, 0]) / scale < 1.5:
            continue
        x, y = M @ [*foot, 1] / scale
        found.append((name, int(x), int(y), int(inside.sum())))
    return sorted(found, key=lambda f: -f[3])
