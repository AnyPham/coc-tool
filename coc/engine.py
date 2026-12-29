"""Chạy một kịch bản: nhìn màn hình, tìm luật khớp, làm đúng một việc rồi nhìn lại.

Luật trong kịch bản (JSON):
  see / not : chữ phải có / không được có trên màn hình
  do        : tap (bấm chữ target) | wait | stop | battle (so tỷ lệ thắng)
              codex (đọc bộ sưu tập) | loot (đọc món vừa nhặt rồi bấm target)
  open_codex: nút mở bộ sưu tập, bấm trước mỗi lượt vì đồng đội có thể vừa lập kỷ lục mới
  count     : true nếu luật này tính là xong một lượt
  progress  : dòng chữ đổi nghĩa là đã đi tiếp (ví dụ số ải), để không nhầm là bị kẹt
  fuel      : "under" (số đuốc dưới nút) hoặc tiêu đề có số đuốc bên trái; chạm mức giữ lại thì dừng
  shift     : bấm lệch khỏi chữ, tính theo bề rộng màn hình. Nút Tiến Lên phải bấm lệch trái: màn Zobo
              hiện ra đúng lúc bấm thì cú bấm rơi vào thẻ Rút Lui chứ không trúng Chiến Đấu
  check_mult: true để chỉ bấm khi hệ số nhân không vượt mức cho phép
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path

import cv2

from . import codex
from .ban import keys
from .device import DeviceError
from .vision import find, multiplier, number_left, number_under, plain, win_rate

# Có chữ này trên nút thì không bao giờ bấm, kể cả khi kịch bản bảo bấm.
MONEY = ["mua", "nap", "thanhtoan", "vnd", "usd", "kimcuong", *keys("tien")]
# Nút xanh lá ngoài kịch bản chỉ được bấm khi chữ bắt đầu bằng một trong các từ này.
GO_ON = ["nhan", "mothem", "mthem", "themnhom", "motiep", "mtiep", "tieptuc", "tieptyc", "xacnhan", "chapnhan", "dongy", "hoanthanh", *keys("di_tiep")]
MAX_SAME = 24
RETAP = 3  # bấm rồi mà màn hình chưa đổi thì chờ ba lần nhìn mới bấm lại
MAX_UNKNOWN = 15   # có phần tự gỡ kẹt (xem learn.py) thì gấp 4
MAX_SCROLL = 10  # nửa đầu cuộn xuống, nửa sau cuộn lên
CLOSE_X = (0.5, 0.97)  # nút X ở đáy màn Bộ sưu tập, tính theo tỷ lệ màn hình


class Stop(Exception):
    pass


def shaky(e):
    """Lỗi do máy: giả lập đứng hình, vừa bị tắt, hay hết bộ nhớ. Không phải lỗi của tool, chờ là qua."""
    return isinstance(e, (DeviceError, MemoryError)) or any(k in str(e).lower() for k in ("memory", "alloc"))


def hold_on(e, failed, log, wait):
    """Lỗi do máy thì chờ rồi thử lại, chừng một ngày vẫn vậy mới dừng."""
    if failed > 1500:
        raise Stop(str(e))
    if failed == 3:
        log(f"   Máy trả lời lỗi, tool đang thử lại: {str(e)[:200]}")
    if failed == 10:
        log("Máy không phản hồi, tool chờ nó chạy lại.")
    wait(3 if failed < 10 else 10 if failed < 70 else 60)


def load(path):
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    for r in s["rules"]:
        if r["do"] not in ("tap", "wait", "stop", "battle", "codex", "loot"):
            raise ValueError(f"Luật '{r['name']}' có việc lạ: {r['do']}")
        if not r.get("see"):
            raise ValueError(f"Luật '{r['name']}' thiếu 'see'.")
    return s


def match(rules, words):
    for r in rules:
        if all(find(words, t) for t in r["see"]) and not any(find(words, t) for t in r.get("not", [])):
            return r
    return None


def is_money(text):
    p = plain(text)
    return any(m in p for m in MONEY) or any(c in text for c in "₫$¥￥")


def green_button(img, words, allowed=GO_ON):
    """Nút xanh lá kiểu Nhận Ngay, Nhận Quà, Mở Thêm Nhóm. Có giá tiền hay chữ lạ thì bỏ qua."""
    h, w = img.shape[:2]
    for word in words:
        p = plain(word.text)
        if not any(p.startswith(k) for k in allowed) or is_money(word.text) or re.search(r"\d", word.text):
            continue
        x, y = int(word.x), int(word.y)
        area = img[max(0, y - int(0.045 * w)):y + int(0.045 * w), max(0, x - int(0.17 * w)):x + int(0.17 * w)]
        hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
        green = cv2.inRange(hsv, (35, 120, 120), (75, 255, 255)).mean() / 255
        price = any(v is not word and re.search(r"\d", v.text) and abs(v.y - y) < 0.05 * w and abs(v.x - x) < 0.25 * w
                    for v in words)
        if green > 0.4 and not price:
            return word
    return None


class Runner:
    def __init__(self, device, reader, scenario, log=print, live=False, rounds=1,
                 min_win=0, keep=0, max_mult=1, protect=False, pause=0.5, shots="anh-dung", sleep=time.sleep):
        if live and not scenario.get("ready"):
            raise ValueError("Kịch bản này chưa kiểm thử trên game thật, chỉ chạy được chế độ chỉ xem.")
        self.device, self.reader, self.scenario = device, reader, scenario
        self.log, self.live, self.rounds = log, live, rounds
        self.min_win, self.pause, self.shots, self.sleep = min_win, pause, Path(shots), sleep
        self.keep, self.max_mult = keep, max_mult
        self.stopped = False
        self.done = 0
        self.last, self.same, self.unknown, self.tapped = None, 0, 0, None
        self.img = None
        self.escape, self.lost = None, 0   # phần tự gỡ kẹt, lúc bắt đầu gặp màn lạ
        # Bảo vệ kỷ lục: records là điểm cao nhất đã có, bag là món phá kỷ lục trong lượt này.
        self.protect = protect
        self.records, self.fresh, self.reading, self.scrolls = None, False, {}, 0
        self.bag, self.seen, self.taken, self.tries = {}, None, None, 0
        self.broken = {}   # mọi món phá kỷ lục đã nhặt được từ lúc bấm Bắt đầu
        self.guard = "chạy giữa chừng, không biết trong túi có gì" if protect else None

    def stop(self):
        self.stopped = True

    def go(self, at):
        self.device.tap(*at)
        self.sleep(1.2)

    def wait(self, seconds):
        """Chờ, bấm Dừng thì thôi chờ ngay."""
        for _ in range(round(seconds * 5)):
            if not self.stopped:
                self.sleep(0.2)

    def run(self):
        failed = 0
        try:
            while not self.stopped:
                try:
                    self.img = self.device.screenshot()
                    self.step(self.reader.read(self.img))
                    failed = 0
                except Exception as e:
                    failed += 1
                    if isinstance(e, Stop) or not (self.escape or shaky(e)):
                        raise
                    if self.escape:
                        self.escape.caught(e, failed, {"nhìn lại từ đầu": lambda: None})
                    else:
                        hold_on(e, failed, self.log, self.wait)
                self.sleep(self.pause)
            self.log("Đã dừng.")
        except Stop as e:
            self.log(f"Dừng: {e}")
            if self.img is not None:
                self.log(f"Ảnh lúc dừng: {self.save_shot('dung')}")
        self.log(self.summary())

    def summary(self):
        new = ", ".join(f"{name} {value}" for name, value in self.broken.items())
        return f"Lần này đi xong {self.done} lượt, " + (f"nhặt được {len(self.broken)} cổ vật phá kỷ lục: {new}." if new else "chưa có cổ vật nào phá kỷ lục.")

    def save_shot(self, name):
        """Lưu ảnh đang xem. Chỉ giữ ảnh mới nhất, ảnh cũ xóa luôn cho khỏi tốn chỗ."""
        self.shots.mkdir(parents=True, exist_ok=True)
        self.clear_shots()
        path = self.shots / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{name}.png"
        cv2.imencode(".png", self.img)[1].tofile(str(path))
        return path

    def clear_shots(self):
        """Chỉ xóa tệp do save_shot đặt tên, không đụng tệp khác."""
        for path in self.shots.glob("*"):
            if re.fullmatch(r"\d{8}-\d{6}-\d{6}-[a-z-]+\.(png|json)", path.name):
                try:
                    path.unlink()
                except OSError:
                    pass  # đang mở ở chỗ khác, lượt sau xóa

    def step(self, words):
        rule = match(self.scenario["rules"], words)
        if rule is None:
            button = green_button(self.img, words) if self.img is not None else None
            if button:
                rule = {"name": f"Nút xanh '{button.text}'", "do": "tap", "target": button.text}
        if rule is None:
            self.unknown += 1
            if self.unknown == 1:
                self.lost = time.time()
            if self.unknown == 2:
                self.last = None  # đã qua màn khác, nút cũ hiện lại thì tính là màn mới
            if self.unknown == 3:
                self.log(f"Màn hình lạ, đang chờ. Ảnh: {self.save_shot('man-la')}")
            if self.unknown >= MAX_UNKNOWN * (4 if self.escape else 1):
                raise Stop("gặp màn hình lạ, chưa biết xử lý.")
            return self.escape and self.escape.turn(self.img, self.lost, words)
        self.unknown = 0
        if self.escape:
            self.escape.home()
        mark = find(words, rule["progress"]) if "progress" in rule else None
        now = (rule["name"], plain(mark.text) if mark else "")
        new = now != self.last
        self.same = 1 if new else self.same + 1
        self.last = now
        if new:
            self.tapped = None

        if rule["do"] != "loot":
            self.seen, self.taken, self.tries = None, None, 0
        if rule["do"] != "codex" and "open_codex" not in rule:
            self.fresh, self.reading, self.scrolls = False, {}, 0
        if rule["do"] == "codex":
            return self.read_codex(words)
        if rule["do"] == "loot" and self.protect and not self.read_loot(words):
            return
        new = self.same == 1
        if rule["do"] == "stop":
            raise Stop(rule.get("reason", rule["name"]))
        if rule["do"] == "wait":
            if new:
                self.log(f"{rule['name']}: chờ")
            return
        if rule["do"] == "battle":
            rate = win_rate(words, rule["rate"])
            fight = self.min_win == 0 or (rate is not None and rate >= self.min_win)
            shown = "không đọc được" if rate is None else f"{rate}%"
            target = rule["fight"] if fight else rule["retreat"]
            note = f"tỷ lệ thắng {shown}, {'đánh' if fight else 'rút lui'}"
            if self.guard:
                fight, target = False, rule["retreat"]
                note = f"gặp Zobo, rút lui ngay để giữ đồ: {self.guard}"
        else:
            target, note = rule["target"], rule["name"]
        if "open_codex" in rule and self.protect:
            if not self.fresh:
                return self.press(words, rule["open_codex"], "xem bộ sưu tập trước khi chạy", new)
            self.bag, self.guard = {}, None
        if rule.get("check_mult") and not self.mult_ok(words):
            return
        if rule.get("fuel"):
            button = find(words, target)
            if rule["fuel"] == "under":
                left = number_under(words, button) if button else None
            else:
                title = find(words, rule["fuel"])
                left = number_left(words, title) if title else None
            if left is not None and left <= self.keep:
                raise Stop(f"còn {left} đuốc, đã chạm mức giữ lại.")
            if left is not None:
                note += f" (còn {left} đuốc)"
        self.press(words, target, note, new, rule.get("shift", (0, 0)))
        if rule.get("count") and new:
            self.done += 1
            if self.escape:
                self.escape.well()
            self.clear_shots()
            self.log(f"Xong lượt {self.done}" + (f"/{self.rounds}" if self.rounds else ""))
            if self.rounds and self.done >= self.rounds:
                raise Stop("đủ số lượt đã đặt.")

    def read_codex(self, words):
        h, w = self.img.shape[:2]
        if not self.fresh:
            self.reading.update({k: v for k, v in codex.items(words, w).items() if v is not None})
            want, got = codex.total(words, w), sum(self.reading.values())
            if want is not None and want == got:
                self.records, self.fresh = dict(self.reading), True
                path = self.save_shot("bo-suu-tap")
                path.with_suffix(".json").write_text(
                    json.dumps(self.records, ensure_ascii=False, indent=1), encoding="utf-8")
                self.log(f"Đã ghi nhớ {len(self.records)} cổ vật, tổng {want} khớp với game.")
            else:
                self.scrolls += 1
                if self.scrolls > MAX_SCROLL and self.live:
                    raise Stop(f"đọc bộ sưu tập ra tổng {got}, game ghi {want}. Không khớp nên không chạy.")
                if self.live:
                    low, high = h * 0.72, h * 0.42
                    down = self.scrolls <= MAX_SCROLL // 2
                    self.device.swipe(w * 0.5, low if down else high, w * 0.5, high if down else low)
                return
        if self.live:
            if self.same > MAX_SAME + MAX_SCROLL:
                raise Stop("không đóng được bộ sưu tập.")
            self.device.tap(w * CLOSE_X[0], h * CLOSE_X[1])

    def read_loot(self, words):
        """Trả về True khi đã đọc xong món đồ và có thể bấm tiếp."""
        name, value = codex.loot(words, self.img.shape)
        item = (name, value) if name else None
        if self.taken is not None and (item is None or item == self.taken):
            return True
        if item is None or item[1] is None:
            self.tries += 1
            if self.tries < 3:
                return False
            self.taken, self.same, self.tapped = ("?", 0), 1, None
            shot = self.save_shot("khong-doc-duoc")
            if item is None and not codex.has_score(words, self.img.shape):
                self.log(f"Ô đặc biệt (bùa, rương), đi tiếp. Ảnh: {shot}")
            else:
                self.guard = self.guard or "có món không đọc được"
                self.log(f"Không đọc được món vừa nhặt, sẽ rút lui khi gặp Zobo. Ảnh: {shot}")
            return True
        if item != self.seen:  # số điểm có thể đang chạy, đọc hai lần giống nhau mới tin
            self.seen = item
            return False
        name, value = item
        old = (self.records or {}).get(name, 0)
        if value > old and getattr(self.reader, "was_fast", False):
            self.reader.force_full = True  # sắp báo kỷ lục thì đọc lại cả màn hình cho chắc
            return False
        self.taken, self.same, self.tapped = item, 1, None
        if self.records is None:
            self.log(f"Nhặt {name} {value} (chưa có bộ sưu tập để so)")
        elif value > max(old, self.bag.get(name, 0)):
            self.bag[name] = self.broken[name] = value
            self.guard = ", ".join(f"{n} {v} (cũ {self.records.get(n, 0)})" for n, v in self.bag.items())
            self.log(f"Kỷ lục mới: {name} {value}, cũ {old}. Gặp Zobo sẽ rút lui.")
        else:
            self.log(f"Nhặt {name} {value}, không hơn {old}")
        return True

    def mult_ok(self, words):
        mult = multiplier(words)
        if mult is not None and mult > self.max_mult:
            raise Stop(f"hệ số nhân đang là {mult}x, cao hơn mức {self.max_mult}x.")
        if mult is None and self.same >= MAX_SAME:
            raise Stop("không đọc được hệ số nhân nên không bắt đầu.")
        return mult is not None

    def moved(self, word):
        """Đọc chữ mất hơn một giây. Nếu trong lúc đó màn hình đã đổi thì cú bấm sẽ trúng màn khác."""
        now, w = self.device.screenshot(), self.img.shape[1]
        if now.shape != self.img.shape:
            return True
        x, y, dx, dy = int(word.x), int(word.y), int(0.08 * w), int(0.03 * w)
        area = (slice(max(0, y - dy), y + dy), slice(max(0, x - dx), x + dx))
        whole = (slice(None, None, 8), slice(None, None, 8))
        return any(cv2.absdiff(now[a], self.img[a]).mean() > limit for a, limit in ((area, 30), (whole, 20)))

    def press(self, words, target, note, new, shift=(0, 0)):
        word = find(words, target)
        if word is None:
            if self.same >= MAX_SAME:
                raise Stop(f"không thấy nút '{target}'.")
            return
        if is_money(word.text):
            raise Stop(f"nút '{word.text}' có thể tốn tiền, không bấm.")
        if not self.live:
            if new:
                self.log(f"[Chỉ xem] {note}: sẽ bấm '{word.text}' tại ({word.x:.0f}, {word.y:.0f})")
            return
        if self.same > MAX_SAME:
            raise Stop(f"bấm '{target}' nhiều lần mà màn hình không đổi.")
        if self.tapped is not None and self.same - self.tapped < RETAP:
            return
        if self.moved(word):
            return
        self.tapped = self.same
        self.log(f"{note}: bấm '{word.text}'")
        w = self.img.shape[1]
        self.device.tap(word.x + shift[0] * w, word.y + shift[1] * w)
