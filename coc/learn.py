"""Tự xử lý chuyện lạ rồi ghi nhớ, để lần sau gặp lại là qua ngay.

Màn chưa biết: thử từng cách thoát an toàn (nút X, chữ "Chạm để tiếp tục", nút từ chối...), cách nào đưa về được màn quen thì nhớ.
Trục trặc giữa chừng (không đọc được số ải, sắp mãi không khớp...): thử từng cách chữa, cũng nhớ cách nào được việc.

Sổ kinh nghiệm là doi-hinh/kinh-nghiem.json, mỗi mục gồm:
  tên  : để người đọc biết là chuyện gì
  chữ  : các chữ để nhận ra màn đó, trục trặc thì để trống
  cách : {cách làm: [mấy lần được, mấy lần không]}
Dạy bằng tay cũng được: thêm cách "bấm x,y" với số lần được lớn, như "bấm 450,1200": [5, 0].
"""
import difflib
import json
import re
import time
import traceback
from collections import Counter
from contextlib import suppress
from pathlib import Path

import cv2
import numpy as np

from . import formation
from .ban import MARK, TRUNG, keys
from .device import DeviceError, on_badge
from .engine import Stop, green_button, hold_on, is_money, shaky
from .vision import find, picture, plain

HERE = Path(__file__).parent.parent
BOOK = formation.HERE / f"kinh-nghiem{MARK}.json"
STUCK, ERRORS = HERE / f"man-la{MARK}.png", HERE / f"loi{MARK}.txt"   # ảnh màn đang kẹt; lỗi chưa lường tới
CROSS = picture(formation.HERE / "nut-x.png")          # nút X dưới đáy các bảng
CORNER = picture(formation.HERE / "nut-x-goc.png")     # nút X góc trên bên phải của bảng quảng cáo gói quà
ARROW = picture(formation.HERE / "mui-ten.png")        # mũi tên quay ra ở góc trái dưới
FOLD = (825, 1290)                    # nút gập bảng lọc ở màn xếp đội hình
BLANK, EDGE = (620, 42), (25, 1000)   # hai chỗ thường trống, chạm để đóng bảng nổi mà không trúng nút nào
BLANKS = {"chạm chỗ trống bên trên": BLANK, "chạm sát mép trái": EDGE}
# Màn lạ thì chỉ được bấm các nút xanh này. Không có "Mở thêm": người dùng dặn để dành hộp, tool chỉ vượt ải.
GO_ON = ["nhan", "tieptuc", "tieptyc", "xacnhan", "chapnhan", "dongy", "hoanthanh", *keys("di_tiep")]
AGREE = ["xacnhan", "chapnhan", "dongy", *keys("chap_nhan")]   # nút gật đầu: bảng hỏi chuyện hệ trọng thì không bấm
GRAVE = ["xoa", "dangxuat", "dieukhoan", "chinhsach", "taikhoan", "sudung", "tieuhao", "tieuton", "roikhoi", "giaitan", "rutlui", "bocuoc", "thoat",
         *keys("hoi_ky")]
BAIT = ["moicau", "xamoi", "thamoi", "racmoi", "dungmoi", "bichmoi", "tuimoi", "goimoi", "felicia", "fishbait",
        *keys("moi_cau")]   # mồi câu là của để dành: thấy nhắc tới thì chỉ được thoát ra
LEAVE = {plain(t): t for t in ["Đóng", "Hủy", "Hủy bỏ", "Bỏ qua", "Để sau", "Lần sau", "Không", "Từ chối", "Quay lại", "Trở lại", "Đã hiểu",
                               "Tôi đã hiểu", "Chờ", "Thử lại", "Kết nối lại", "Khởi động lại", *keys("thoat")]}
LOGIN = ["google", "facebook", "apple", "matkhau", "password", *keys("dang_nhap")]
WAITS = ["dangtai", "dangnap", "dangketnoi", "dangcapnhat", "vuilongcho", "vuilongdoi", "loading", *keys("dang_nap")]
CALM, EXPLORE, RESTLESS = 3, 8, 12   # màn đứng yên mấy giây thì mở sổ ra xem; chưa có trong sổ thì chờ tới đây mới tự thử; màn cứ động đậy thì chờ thêm
LOADING = 150         # game vừa mở, hoặc còn đang tải, thì chưa được tắt đi mở lại; chữ "Đang tải" cũng chỉ chờ chừng này
PATIENCE = 24 * 3600   # kẹt một chỗ lâu chừng này mới chịu dừng: treo cả đêm thì chẳng có ai bấm Bắt đầu lại
SAME = 0.6            # chừng này phần chữ giống nhau là cùng một màn
FULL = 100            # sổ giữ nhiều nhất mấy mục, mục lâu không gặp bỏ trước
REOPEN = "tắt game mở lại"
NAPS = [0.5, 3, 10, 60] + [300] * 280   # chữa lần thứ mấy thì nghỉ mấy giây trước, hết danh sách (chừng một ngày) mới dừng


class Paused(Exception):
    """Trên điện thoại: người dùng vừa mở app khác hay nghe điện thoại xong. Nhìn lại từ đầu rồi làm tiếp, không phải trục trặc."""


class Trouble(Exception):
    """Trục trặc tool tự chữa được. Khác với Stop là phải dừng thật."""


# ---- nhìn ----
def glow(img):
    """Độ sáng ở chỗ nút X dưới đáy."""
    return np.median(img[1525:1557, 436:468].max(2))


def cross(img):
    """Nút X dưới đáy đang bấm được."""
    return glow(img) > 200 and cv2.matchTemplate(img[1480:1600, 380:520], CROSS, cv2.TM_CCOEFF_NORMED).max() > 0.7


def spot(img, mark, rows, least):
    """Chỗ có hình mark trong khoảng hàng rows, to nhỏ hơn một chút cũng nhận, None nếu không có.

    Đo trên 85 ảnh thật: nút X thật khớp từ 0,82 trở lên, kể cả khi nhãn 18+ đè lên một góc, chỗ không phải nút X cao nhất là 0,75.
    """
    found = []
    for scale in (0.8, 0.9, 1, 1.1, 1.25):
        m = cv2.resize(mark, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(img[rows], m, cv2.TM_CCOEFF_NORMED))
        found.append((score, x + m.shape[1] // 2, y + m.shape[0] // 2 + rows.start))
    score, *at = max(found)
    return tuple(at) if score > least else None


def corner(img):
    """Chỗ nút X của bảng quảng cáo gói quà, None nếu không có."""
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(img[80:450, 700:900], CORNER, cv2.TM_CCOEFF_NORMED))
    return (x + 730, y + 110) if score > 0.9 else None


def about_bait(words):
    return any(k in plain(w.text) for w in words for k in BAIT)


def go_on(img, words):
    """Nút xanh như Nhận, Tiếp tục mà bấm vào không mất gì. None nếu không có."""
    texts = [plain(w.text) for w in words]
    # Trang bán hàng cũng có nút "Nhận", bấm vào là lạc sang bảng mua gói: có giá tiền thì chỉ được thoát ra.
    if about_bait(words) or any(is_money(w.text.lower().replace("mùa", "")) or re.search(r"\d\d[.,]000", w.text) for w in words):
        return None
    grave = any(k in t for t in texts for k in GRAVE)
    return green_button(img, words, [k for k in GO_ON if not grave or k not in AGREE])


def ways(img, words, seat=lambda *at: at):
    """Các cách thoát an toàn thấy được ở màn này: {tên: chỗ bấm}, cách nên thử trước đứng trước."""
    texts = [plain(w.text) for w in words]
    leave = [(LEAVE[t], w) for name in LEAVE for t, w in zip(texts, words) if t == name]
    found = {"gập bảng lọc": find(words, "Đã triển khai") and seat(*FOLD),
             "nút X góc trên": spot(img, CORNER, slice(0, 1100), 0.8),
             "nút X dưới": spot(img, CROSS, slice(800, 1600), 0.8),
             "chữ chạm để tiếp tục": find(words, "Chạm điểm bất kì để tiếp tục|Chạm để tiếp tục|Chạm để đóng"),
             **{f"nút {name}": word for name, word in leave},
             "mũi tên quay ra": spot(img, ARROW, slice(1380, 1600), 0.9),
             "nút xanh đi tiếp": go_on(img, words),
             **{name: seat(*at) for name, at in BLANKS.items()}}
    return {name: at if isinstance(at, tuple) else (int(at.x), int(at.y)) for name, at in found.items() if at}


def waiting(options, words):
    """Game đang nạp: có chữ "Đang tải" và không có nút nào để thoát."""
    return options.keys() == BLANKS.keys() and any(k in plain(w.text) for w in words for k in WAITS)


def asks_login(words):
    texts = [plain(w.text) for w in words]
    return sum(any(k in t for t in texts) for k in LOGIN) > 1


# ---- sổ kinh nghiệm ----
def marks(words):
    """Các chữ để nhận ra một màn: bỏ chữ quá ngắn, chữ có số (hay đổi) và nhãn 18+."""
    texts = [plain(w.text) for w in words if not on_badge(w.x, w.y)]
    return [t for t in texts if len(t) > (1 if TRUNG else 3) and not re.search(r"\d", t)]


def shared(old, new):
    """Các chữ của màn cũ cũng có ở màn đang mở. Máy đọc mỗi lần sai một ít nên gần giống là được."""
    return [t for t in old if t in new or difflib.get_close_matches(t, new, 1, 0.8)]


def alike(old, new):
    both = len(shared(old, new))
    return both / len(old) if both > 1 else 0


class Book:
    def __init__(self):
        self.pages = []
        try:
            self.pages = json.loads(BOOK.read_text("utf-8"))
        except FileNotFoundError:
            pass
        except ValueError:   # sửa tay nhầm dấu phẩy, dấu ngoặc: cất tệp hỏng qua một bên, học lại từ đầu
            BOOK.replace(BOOK.with_suffix(".hong"))

    def find(self, seen):
        """Mục giống màn đang mở nhất, None nếu chưa gặp bao giờ."""
        score, _, _, page = max(((alike(p["chữ"], seen), len(p["chữ"]), i, p) for i, p in enumerate(self.pages)), default=(0, 0, 0, None))
        return page if score >= SAME else None

    def named(self, name):
        """Mục của một trục trặc."""
        return next((p for p in self.pages if p["tên"] == name and not p["chữ"]), None) or {"tên": name, "chữ": [], "cách": {}}

    def rank(self, page, options, every=False):
        """Cách từng được việc đứng trước, chưa thử đứng giữa, hay hỏng đứng sau. Hỏng 3 lần mà chưa được lần nào thì bỏ hẳn."""
        count = {n: page["cách"].get(n, (0, 0)) for n in options}
        return sorted((n for n in options if every or count[n][0] or count[n][1] < 3), key=lambda n: -(count[n][0] + 1) / (sum(count[n]) + 2))

    def note(self, page, way, ok):
        """Ghi lại cách đó được hay không. Mục vừa dùng nằm cuối, sổ đầy thì bỏ mục ở đầu."""
        page["cách"].setdefault(way, [0, 0])[not ok] += 1
        if not page["tên"]:   # màn không có chữ nào thì lần sau cũng không nhận ra được
            return
        self.pages = [p for p in self.pages if p is not page][1 - FULL:] + [page]
        tmp = BOOK.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.pages, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(BOOK)


# ---- gỡ kẹt ----
class Escape:
    """tool là tool đang chạy: mượn máy, máy đọc chữ, lời báo và cách bấm của nó.

    reopen là việc tắt game mở lại, None nếu không được làm (bản Trung mở lại là phải gõ mật khẩu).
    whole, seat: điện thoại màn dài thì nhìn trọn màn thu nhỏ, chỗ bấm quen cũng phải đổi theo (xem long.py).
    """
    whole, seat = staticmethod(lambda img: img), staticmethod(lambda *at: at)

    def __init__(self, tool, reopen=None, clock=time.time):
        self.tool, self.reopen, self.clock, self.book = tool, reopen, clock, Book()
        self.opened, self.hush = 0, 0    # lần cuối game được mở; trước lúc này thì game còn đang nạp, chưa làm gì
        self.sick, self.solved = [], 0   # các cách vừa chữa cho trục trặc đang có; đã tự gỡ được mấy lần
        self.reset()

    def reset(self):
        self.begin, self.acted, self.rest, self.small = None, 0, 0, None   # kẹt từ lúc nào, lần cuối bấm, nghỉ tới lúc nào, ảnh nhỏ lần nhìn trước
        self.trail, self.bad, self.times = [], set(), Counter()            # [(màn, cách, chữ thấy lúc đó)] đã đi qua; cách không được; bấm mấy lần
        self.texts, self.progress, self.alive = set(), [], 0               # chữ lần đọc trước; số đang tải, lần cuối thấy nó nhích
        self.shifty = 0                                                    # mấy lần liền chỗ sắp bấm cứ nhúc nhích
        self.naps, self.opens, self.launches, self.new = 0, 0, 0, False    # đã nghỉ, đã tắt game, đã mở game mấy lần; đang gặp màn chưa biết
        self.blank = {"tên": "", "chữ": [], "cách": {}}

    def opening(self):
        """Game vừa được mở: chờ nó nạp. Cứ mở lên là tắt thì trả về số giây nên chờ thêm trước lần mở sau."""
        self.begin = self.begin or self.clock()
        self.opened, self.hush, self.launches = self.clock(), self.clock() + 45, self.launches + 1
        if self.launches > 150:   # chừng một ngày
            raise Stop("mở game mãi không lên, có thể game cần cập nhật.")
        return min(600, 10 * 2 ** (self.launches - 3)) if self.launches > 3 else 0

    def home(self):
        """Đã về màn quen: những cách vừa làm là đúng, ghi nhớ."""
        if self.begin is None:
            return
        for page, way, seen in self.trail:
            both = shared(page["chữ"], seen)
            page["chữ"] = both if len(both) > 2 else page["chữ"]   # chỉ giữ chữ lần nào cũng có, bỏ tên người và tin tức
            self.book.note(page, way, True)
        if self.trail:
            self.solved += 1
            STUCK.unlink(missing_ok=True)
            if self.new:
                self.tool.log(f"   Đã qua nhờ {', rồi '.join(way for _, way, _ in self.trail)}. Lần sau gặp là tool làm ngay.")
        self.reset()

    def page(self, words):
        """Mục của màn đang mở: màn vừa đi qua, màn có trong sổ, hoặc mục mới."""
        seen = marks(words)
        if len(seen) < 2:
            return self.blank, seen
        near = next((p for p, _, _ in self.trail if alike(p["chữ"], seen) >= SAME), None)
        name = ", ".join({plain(w.text): w.text.strip() for w in words if plain(w.text) in list(dict.fromkeys(seen))[:2]}.values())
        return near or self.book.find(seen) or {"tên": name[:60], "chữ": sorted(seen, key=len, reverse=True)[:15], "cách": {}}, seen

    def turn(self, img, since, words=None):
        """Đang ở màn lạ từ lúc since. Màn đã đứng yên thì làm một cách rồi trả về True, chưa tới lúc thì trả về False."""
        now = self.clock()
        self.begin = self.begin or now
        small, last = cv2.resize(img, (45, 80), interpolation=cv2.INTER_AREA).astype(int), self.small
        self.small = small
        still, idle = last is not None and np.abs(small - last).mean() < 5, now - max(since, self.acted, self.hush)
        if now < self.rest or idle < (CALM if still else RESTLESS):
            return False
        if now - self.begin > PATIENCE:
            raise Stop(f"màn hình lạ, chưa biết xử lý (ảnh ở {STUCK.name}).")
        given, img = img, self.whole(img)
        words = words if words and img is given else self.tool.reader.read(img)
        page, seen = self.page(words)
        self.look_back(page, words, now)
        if self.alive and now - self.alive < 60:   # đang tải, còn nhích là còn tốt
            self.rest = now + 10
            return False
        options, login = ways(img, words, self.seat), asks_login(words)
        if login:
            options = {n: at for n, at in options.items() if n.startswith("nút X")}
        elif waiting(options, words) and now - max(self.begin, self.opened) < LOADING:
            self.rest = now + 3
            return False
        options |= {n: self.seat(*map(int, re.findall(r"\d+", n))) for n in page["cách"] if n.startswith("bấm ")}
        if self.reopen and not login and now - max(self.opened, self.alive) > LOADING * 2 ** self.opens:
            options[REOPEN] = None
        left = [n for n in self.book.rank(page, options, self.naps > 1) if (id(page), n) not in self.bad]
        if not left:
            return self.nap(img, page, login)
        way, known = left[0], page["cách"].get(left[0], (0, 0))[0] > 0
        least = EXPLORE if seen else 3 * EXPLORE   # có thể chỉ là chuyển cảnh hơi lâu, màn không có chữ nào thì càng chắc
        if not self.acted and not known and idle < least:
            self.rest = now + least - idle
            return False
        if options[way] and self.shifty < 2 and self.moved(img, options[way]):   # có hình động đè lên thì bấm luôn, chờ mãi cũng vậy
            self.shifty += 1
            return False
        self.shifty = 0
        if not self.acted:
            self.new = not known
            cv2.imencode(".png", img)[1].tofile(STUCK)
            self.tool.log(f"Gặp lại màn '{page['tên']}': {way}." if known else f"Màn lạ '{page['tên']}', tool tự tìm cách qua.")
        self.trail.append((page, way, seen))
        self.times[id(page), way] += 1
        if way == REOPEN:
            self.opens += 1
            self.tool.log("   Bấm gì cũng không qua, tool tắt game mở lại.")
            self.reopen()
        else:
            self.tool.go(options[way])
        self.acted = self.clock()
        return True

    def look_back(self, page, words, now):
        """Cách vừa làm có ăn thua không: vẫn ở màn cũ, hoặc đi một vòng lại về đó, là không."""
        texts = {plain(w.text) for w in words}
        progress = [float(n.replace(",", ".")) for w in words for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:%|MB|/\s*\d)", w.text)]
        old, new = ({re.sub(r"\d", "", t) for t in s} for s in (self.texts, texts))
        at = next((i for i, (p, _, _) in enumerate(self.trail) if p is page), None)
        if at is not None:
            way = self.trail[at][1]
            # Mấy bảng quà nối nhau thì cùng kiểu mà khác chữ: bấm vậy là đúng, cứ bấm tiếp.
            next_one = at == len(self.trail) - 1 and len(texts & self.texts) < 0.8 * len(texts | self.texts) and self.times[id(page), way] < 5
            if not next_one:
                self.book.note(page, way, False)
                self.bad.add((id(page), way))
            del self.trail[at:]
        # Vẫn màn đó mà số phần trăm, số MB lớn dần là game đang tải. Trang bán hàng cũng ghi "420% giá trị", nhưng số đứng yên.
        if len(progress) == len(self.progress) and any(b > a for a, b in zip(self.progress, progress)) and len(old & new) >= SAME * len(old | new):
            self.alive = now
        self.texts, self.progress = texts, progress

    def nap(self, img, page, login):
        """Hết cách: nghỉ một lúc rồi thử lại từ đầu, mỗi lần nghỉ lâu hơn."""
        now = self.clock()
        if self.naps == (0 if login else 1):   # nghỉ lần đầu mà qua thì chỉ là game nạp lâu, khỏi báo
            cv2.imencode(".png", img)[1].tofile(STUCK)
            self.tool.log("Game đang đòi đăng nhập. Bạn đăng nhập giúp, vào được game là tool tự chạy tiếp." if login else
                          f"Chưa qua được màn '{page['tên']}', tool chờ rồi thử lại.")
        if login:
            self.begin = now   # chờ người dùng bao lâu cũng được
        self.rest = now + min(300, 10 * 2 ** self.naps)
        self.naps += 1
        self.bad.clear()
        return False

    def moved(self, img, at):
        """Đọc cả màn hình mất vài giây. Trong lúc đó chỗ sắp bấm đã đổi thì không bấm nữa."""
        x, y = at
        area, now = (slice(max(0, y - 25), y + 25), slice(max(0, x - 70), x + 70)), self.whole(self.tool.device.screenshot())
        return now.shape != img.shape or cv2.absdiff(now[area], img[area]).mean() > 30

    # ---- chữa trục trặc ----
    def caught(self, e, failed, cures):
        """Đang chạy thì lỗi e, lần thứ failed liền nhau. Lỗi do máy thì chờ, lỗi khác thì tự chữa."""
        if isinstance(e, Paused):
            cures["nhìn lại từ đầu"]()
        elif shaky(e) and not (failed % 5 == 0 and self.awake(e)):
            hold_on(e, failed, self.tool.log, self.tool.wait)
        else:
            self.heal(e, cures)

    def awake(self, e):
        """Một lệnh cứ hỏng hoài mà giả lập vẫn trả lời: không phải nó đứng hình, phải ghi lại lỗi và đổi cách."""
        with suppress(DeviceError):
            return isinstance(e, DeviceError) and self.tool.device.front() is not None

    def heal(self, e, cures):
        """Trục trặc e: làm cách chữa từng được việc nhất mà lần này chưa thử. cures là {tên cách: việc phải làm}."""
        why = str(e)[:200] if isinstance(e, (Trouble, DeviceError)) else f"lỗi {type(e).__name__}."
        if not isinstance(e, Trouble):
            text = f"{time.strftime('%d/%m %H:%M')}\n{''.join(traceback.format_exception(e))}\n"
            ERRORS.write_text((ERRORS.read_text("utf-8")[-20000:] if ERRORS.exists() else "") + text, "utf-8")
        if self.sick:   # vẫn trục trặc: cách chữa vừa rồi không ăn thua
            self.book.note(*self.sick[-1], False)
        if len(self.sick) >= len(NAPS):
            raise Stop(why)
        page = self.book.named(re.sub(r"\s*\d+-\d+", "", why))
        done = Counter(way for _, way in self.sick)
        way = min(self.book.rank(page, cures, True), key=lambda n: done[n])   # thử đủ các cách rồi mới quay lại cách đầu
        self.tool.log(f"Trục trặc: {why} Tool tự chữa: {way}.")
        self.tool.wait(NAPS[len(self.sick)])
        self.sick.append((page, way))
        with suppress(DeviceError):   # giả lập khựng đúng lúc này thì vòng sau biết
            cures[way]()

    def well(self):
        """Đã chạy lại bình thường: cách chữa vừa rồi được việc."""
        if self.sick:
            self.book.note(*self.sick[-1], True)
            self.solved += 1
            self.tool.log(f"   Đã chạy lại được nhờ {self.sick[-1][1]}.")
            self.sick = []
