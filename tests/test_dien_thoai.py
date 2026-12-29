"""Bản điện thoại: ghép màn hình dài về khuôn 900x1600, đổi chỗ bấm, vẽ nét, và máy đọc chữ riêng."""
import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import chat_gia
import ho_gia
from coc import arrange, climb, fish, learn, phone, rally
from coc.device import DeviceError
from coc.long import GROW, Long
from coc.vision import Reader, picture, plain
from test_chay_ai import BOARD_22_5, CARDS, REAL, Game

SHAPES = [(1600, 0), (1800, 0), (1950, 88), (2000, 96), (2100, 110)]   # cao, chừa cho tai thỏ
# Từng loại màn: khúc nào của ảnh 900x1600 bám vào đâu (trên, giữa, dưới, sân đấu) trên máy dài.
KINDS = {"bảng": [(0, 1150, "giữa"), (1150, 1600, "dưới")], "nút giữa": [(0, 1450, "giữa"), (1450, 1600, "dưới")],
         "xếp": [(0, 340, "trên"), (340, 920, "sân"), (920, 1600, "dưới")], "đánh": [(0, 130, "trên"), (130, 1000, "sân"), (1000, 1600, "dưới")],
         "câu": [(0, 200, "trên"), (200, 900, "giữa"), (900, 1600, "dưới")], "thường": [(0, 900, "trên"), (900, 1600, "dưới")],
         "mép dưới": [(0, 1600, "dưới")]}


def spot(kind, x, y, tall, top):
    """Điểm (x, y) của ảnh 900x1600 nằm ở đâu trên máy dài."""
    low, zoom = tall - 1600, 1 + (tall - 1600) / GROW
    to = next(to for y0, y1, to in KINDS[kind] if y0 <= y < y1)
    if to == "sân":
        at, down = (920, low) if kind == "xếp" else (130, top)
        return 450 + zoom * (x - 450), at + down + zoom * (y - at)
    return x, y + {"trên": top, "giữa": (top + low) // 2, "dưới": low}[to]


def stretch(img, kind, tall, top):
    """Màn hình của máy dài, dựng từ ảnh 900x1600. Phần dôi ra để đen, trừ nền sát mép dưới của khúc trên."""
    if tall == 1600:
        return img
    out, label = np.zeros((tall, 900, 3), np.uint8), img[86:170, 636:860]
    img = img.copy()
    img[86:170, 636:860] = cv2.blur(label, (61, 61))
    for y0, y1, to in KINDS[kind]:
        (left, a), (right, b) = spot(kind, 0, y0, tall, top), spot(kind, 900, y1 - 1, tall, top)
        piece = cv2.resize(img[y0:y1], (round(right - left), round(b - a) + 1), interpolation=cv2.INTER_CUBIC)
        a, cut = round(a), max(0, -round(left))
        piece = piece[max(0, -a):tall - a, cut:cut + 900]
        out[max(0, a):max(0, a) + len(piece)] = piece
    out[86 + top:170 + top, 636:860] = label   # nhãn 18+ bám mép trên ở mọi màn
    return out


class Hands:
    """Dịch vụ Trợ năng giả: đưa ảnh của máy rộng wide điểm, ghi lại các nét. film: ảnh lấy từ luồng quay thì đã thu về rộng chừng này điểm."""

    def __init__(self, img=None, wide=1080, app=climb.GAME, film=0):
        self.film = film
        self.img, self.wide, self.app, self.strokes, self.fail, self.busy = img, wide, app, [], False, 0
        self.extra, self.tall = [], 0

    def shot(self, live):
        h, w = self.img.shape[:2]
        to = live and self.film or self.wide
        img = self.img if self.app in (climb.GAME, "android", None) else np.full_like(self.img, 240)
        img = cv2.cvtColor(cv2.resize(img, (to, round(h * to / w))), cv2.COLOR_BGR2RGBA)
        pad = np.zeros((len(img), 8, 4), np.uint8)   # Android có khi đệm thêm vào cuối mỗi hàng
        row = np.hstack([img, pad])
        return SimpleNamespace(data=row.tobytes(), wide=img.shape[1], tall=len(img), stride=4 * row.shape[1], screen=self.wide)

    def touch(self, flat):
        n, i = flat[0], 1
        for _ in range(n):
            start, last, points = flat[i:i + 3]
            at = flat[i + 3:i + 3 + 2 * points]
            self.strokes.append((start, last, [(x * 900 / self.wide, y * 900 / self.wide) for x, y in zip(at[::2], at[1::2])]))
            i += 3 + 2 * points
        assert i == len(flat) and n <= 20
        return SimpleNamespace(over=lambda: True, rest=lambda ms: not self.fail)

    def open(self, package): self.app = package
    def close(self, package): self.app = None
    def notch(self): return 0
    def say(self, text): pass
    def done(self, text): self.result = text
    def fresh(self): pass
    def threads(self, count): self.count = count
    def home(self): return "com.miui.home"

    def scene(self):
        """Các cửa sổ như Android đưa: thanh nổi của tool, rồi app đang mở. extra là các cửa sổ khác nằm trên: (loại, trái, trên, phải, dưới, tên gói)."""
        h, w = self.tall or round(self.img.shape[0] * self.wide / self.img.shape[1]), self.wide
        self.names = {abs(hash(one)) % 10 ** 6: one for one in [(4, 20, 20, 300, 90, "vn.coctool"), *self.extra, (1, 0, 0, w, h, self.app)]}
        return "\n".join([f"{w} {h}", *(f"{i} {' '.join(map(str, one[:5]))}" for i, one in self.names.items())])

    def owner(self, number): return self.names[number][5]

    def calling(self):
        self.busy -= 1
        return self.busy >= 0


@pytest.fixture(scope="module")
def reader():
    return Reader()


def shown(name, kind, tall, top, **more):
    hands = Hands(stretch(picture(next(REAL.glob(name + ".*"))), kind, tall, top), **more)
    return hands, phone.Phone(hands)


# ---- ghép màn hình ----
@pytest.mark.parametrize("tall, top", SHAPES)
@pytest.mark.parametrize("name, kind, screen", [
    ("ai-21-80", "xếp", "xếp"), ("viet-xep-auto-bat", "xếp", "xếp"), ("ai-thang", "bảng", "thắng"), ("ai-thua", "bảng", "thua"),
    ("ai-ban-do", "thường", "bản đồ"), ("ai-man-chinh", "thường", "màn chính"), ("viet-tong-xong", "nút giữa", "tổng xong"),
    ("viet-tran-auto", "đánh", "đánh"), ("viet-nha", "thường", "nhà"), ("viet-ban-do-vang", "thường", "bản đồ vàng")])
def test_may_dai_van_nhan_ra_man_hinh(name, kind, screen, tall, top, reader):
    _, p = shown(name, kind, tall, top)
    assert climb.Climber(p, reader).where(p.screenshot()) == screen
    assert p.long.top == top


@pytest.mark.parametrize("tall, top", SHAPES)
@pytest.mark.parametrize("kind, points", [
    ("xếp", [(268, 460), (632, 825), (446, 642), (827, 1070), (80, 1235), (200, 1388), climb.FIGHT, climb.AUTO]),
    ("đánh", [climb.HIDE]), ("bảng", [climb.NEXT, climb.RETRY, climb.CLOSE, climb.RESTART]), ("nút giữa", [climb.DONE, climb.CLOSE]),
    ("câu", [fish.CAST, fish.TIMES, fish.GIFT])])
def test_bam_dung_cho_tren_may_dai(kind, points, tall, top):
    name = {"xếp": "ai-21-80", "đánh": "viet-tran-auto", "bảng": "ai-thua", "nút giữa": "viet-tong-xong", "câu": "ca-ranh"}[kind]
    hands, p = shown(name, kind, tall, top)
    p.screenshot()
    for x, y in points:
        p.tap(x, y)
        # nút A bám mép dưới dù nằm ngang hàng với bàn
        want = (x, y + tall - 1600) if (x, y) == climb.AUTO else spot(kind, x, y, tall, top)
        assert hands.strokes[-1][2][0] == pytest.approx(want, abs=2)


@pytest.mark.parametrize("wide, tall", [(1080, 2000), (720, 2000), (1440, 2000), (1080, 1600)])
def test_doc_du_ban_tren_may_dai(wide, tall, reader):
    top = 90 if tall > 1600 else 0
    _, p = shown("ai-22-5", "xếp", tall, top, wide=wide)
    img, hand = p.screenshot(), arrange.Arranger(p, reader)
    assert (hand.stage(img), hand.count(img)) == ("22-5", 15)
    assert arrange.read_board(img, set(BOARD_22_5.values())) == {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    everyone = {n for names in arrange.FORMS.values() for n in names}
    want, got = (arrange.read_cards(i, everyone) for i in (picture(REAL / "ai-22-5.png"), img))
    assert len(want) > 3 and all(f in got and abs(got[f][0] - x) < 4 and got[f][1] == y for f, (x, y, _) in want.items())


@pytest.mark.parametrize("tall, top", SHAPES[1:])
def test_mau_trum_va_cau_ca_tren_may_dai(tall, top):
    for wide in (720, 1080, 1440):
        hands, p = shown("viet-tran-trum", "đánh", tall, top, wide=wide)
        assert not top or climb.boss_health(p.screenshot()) == pytest.approx(0.98, abs=0.04)
    _, p = shown("ca-can", "câu", tall, top)
    img = p.screenshot()
    assert fish.button(img) == "tím" and fish.bar(img) == pytest.approx(fish.bar(picture(REAL / "ca-can.jpg")), abs=3) if fish.bar(img) else fish.biting(img)
    again = p.rows(np.zeros_like(img), fish.BAR)
    assert np.abs(again[950:1560].astype(int) - img[950:1560]).mean() < 6 and not again[:900].any()
    idle = picture(REAL / "ca-ranh.jpg")   # người chơi mở bảng xả mồi, rồi đồng hồ mồi hiện dưới cỏ bốn lá
    for img, asking in ((idle, False), (ho_gia.offer(idle), True), (ho_gia.baited(idle, 595, 6), False)):
        view = Long(top).look(stretch(img, "câu", tall, top))
        assert fish.button(view) == "xanh" and fish.offered(view) == asking and bool(fish.timer(view)) == (not asking and img is not idle)


@pytest.mark.parametrize("down", [0, 60, 130])
def test_bang_xin_tong_tien_cong_nam_dau_cung_doc_duoc(down, reader):
    """Chưa đo được bảng này trên máy dài, nên ô giờ nằm lệch chỗ nào cũng phải đọc ra."""
    img = picture(REAL / "viet-tong-bang-da-xin.jpg")
    long = np.vstack([np.full((down, 900, 3), 90, np.uint8), img[:850], np.full((400 - down, 900, 3), 200, np.uint8), img[850:]])
    p = phone.Phone(Hands(long))
    r = rally.Rally(climb.Climber(p, reader))
    assert r.left(p.screenshot()) == r.left(img) > 0


@pytest.mark.parametrize("tall, top", SHAPES)
def test_chat_va_bang_danh_sach_tong_tien_cong(tall, top, reader):
    """Hai khung này bám mép dưới, riêng cột kênh của chat bám mép trên: thẻ và nút phải đọc ra đúng chỗ, bấm vào phải trúng nút trên màn hình thật."""
    cards = [(744, "Cồn Cát(9, 21)", "Tham Gia", "BeTi"), (1192, "Cồn Cát(9, 21)", "Tham Gia", "Mochi")]
    rows = [("(9, 21)", "1/12", "Tham Gia", "BeTi"), ("(9, 21)", "1/30", "Tham Gia", "Mochi")]
    for img, screen, sides, x, ys in ((chat_gia.chat(cards), "chat", rally.CARD, 524, [743, 1191]), (chat_gia.board(rows), "danh sách", rally.ROW, 700, [544, 888])):
        long = stretch(img, "mép dưới", tall, top).copy()
        if screen == "chat":
            long[top:top + 1345, :143] = img[:1345, :143]
        hands = Hands(long)
        hands.notch = lambda: 1.2 * top   # ảnh giả không có nhãn 18+ thì tin số đo tai thỏ của Android
        p = phone.Phone(hands)
        seen, r = p.screenshot(), rally.Rally(climb.Climber(p, reader))
        assert r.place(seen) == screen and rally.bars(seen, sides) == pytest.approx(ys, abs=2)
        assert screen != "chat" or len([*rally.invites(seen, reader)]) == 2 and rally.shield(seen) == pytest.approx(220, abs=2)
        for at in [(x, ys[0]), climb.CLOSE]:
            p.tap(*at)
            assert hands.strokes[-1][2][0] == pytest.approx((at[0], at[1] + tall - 1600), abs=2)
        if screen == "chat":
            p.tap(72, 220)
            assert hands.strokes[-1][2][0] == pytest.approx((72, 220 + top), abs=2)


@pytest.mark.parametrize("name, tool, place, top", [
    ("xep", "xếp", None, 41), ("thua", "thua", None, 110), ("danh", "đánh", None, 110), ("ban-do", "bản đồ", None, 110),
    ("chinh", "màn chính", "nhà", 41), ("nha", "nhà", "nhà", 110), ("thang", "thắng", None, 110), ("vang", "bản đồ vàng", "bản đồ vàng", 41), ("chat", None, "chat", 41)])
def test_anh_that_cua_may_dai(name, tool, place, top, reader):
    """Ảnh chụp game thật trên màn 1080x2400, thu về ngang 900."""
    p = phone.Phone(Hands(picture(REAL / f"dai-{name}.jpg")))
    img = p.screenshot()
    c = climb.Climber(p, reader)
    c.rally = rally.Rally(c)
    assert (c.where(img), place and c.rally.place(img), p.long.top) == (tool, place, top)
    if name == "chat":   # kênh liên minh đang mở, ba thẻ đều đã hết hạn; tô nút xanh lại thì phải đọc ra đủ
        assert rally.shield(img) == pytest.approx(387, abs=2) and not [*rally.invites(img, reader)]
        for y in (662, 1110, 1558):
            for x1, x2 in rally.CARD:
                p.hands.img[y - 28:y + 28, x1 - 10:x2 + 10] = (60, 200, 110)
        img = p.screenshot()
        assert [at for _, at, _ in rally.invites(img, reader)] == ["(28, 21)", "(31, 21)", "(21, 11)"]


@pytest.mark.parametrize("name, x, y, down", [("viet-tong-moi", 472, 694, 48), ("viet-tong-chong-dang-danh", 472, 695, 0)])   # thẻ thì bấm vào ô giờ, thấp hơn ảnh đại diện 48 điểm
@pytest.mark.parametrize("at", [430, 950, 1480])
def test_the_o_khuc_nao_cua_ban_do_dai_cung_bam_trung(at, name, x, y, down, reader):
    """Màn dài thì mỗi lần tool chỉ nhìn một khúc bản đồ: thẻ hay chồng thẻ nằm ở khúc nào thì lúc bấm cũng phải tính theo khúc đó."""
    class Once(Hands):
        def touch(self, flat):
            super().touch(flat)
            raise climb.Stop("")
    img = picture(REAL / "dai-vang.jpg")
    img[at - 60:at + 90, 360:540] = picture(next(REAL.glob(name + ".*")))[y - 60:y + 90, x - 90:x + 90]
    hands = Once(img)
    c = climb.Climber(phone.Phone(hands), reader)
    c.wait = lambda seconds: None
    with pytest.raises(climb.Stop):
        rally.Rally(c).visit()
    assert hands.strokes[0][2][0] == pytest.approx((450, at + down), abs=8)


def test_man_la_thi_nhin_tron_man_hinh():
    """Màn lạ: thu cả màn vào khuôn, bấm chỗ nào trong ảnh thu nhỏ cũng trúng đúng chỗ đó; chỗ quen thì vẫn theo khuôn thường."""
    hands, p = shown("viet-cua-hang", "bảng", 2000, 96)
    img = p.screenshot()
    small = p.whole(img)
    assert small.shape == img.shape and not small[:, :80].any() and small[:, 100:800].any()
    p.tap(450 + 0.8 * 100, 800)
    assert hands.strokes[-1][2][0] == pytest.approx((550, 1000), abs=2)
    p.tap(*p.long.seat(*climb.CLOSE))
    assert hands.strokes[-1][2][0] == pytest.approx((450, 1942), abs=2)
    assert p.long.seat(*climb.CLOSE) != climb.CLOSE
    p.screenshot()
    assert p.long.seat(*climb.CLOSE) == climb.CLOSE


def test_may_16_9_thi_nhu_gia_lap():
    img = picture(REAL / "ai-21-80.png")
    p = phone.Phone(Hands(img, wide=900))
    assert np.array_equal(p.screenshot(), img) and p.whole(img) is img


@pytest.mark.parametrize("wide", [900, 1080, 1220, 1440])
def test_anh_tu_luong_quay_da_thu_nho_thi_van_bam_dung_cho(wide):
    """Android thu ảnh về rộng 900 sẵn cho nhanh, còn chỗ bấm và bong bóng chat thì tính theo màn hình thật."""
    img, k = stretch(picture(REAL / "viet-nha.jpg"), "thường", 2000, 96), wide / 900
    hands = Hands(img, wide=wide, film=900)
    hands.extra = [(3, *(round(v * k) for v in (430, 1890, 560, 2000)), ORCA)]
    p = phone.Phone(hands, live=True)
    seen = p.screenshot()
    assert np.array_equal(p.long.img, img) and seen.shape == (1600, 900, 3) and p.long.top == 96
    p.tap(300, 700)
    assert hands.strokes[-1][2][0] == pytest.approx((300, 700 + 152), abs=2) or hands.strokes[-1][2][0] == pytest.approx((300, 700 + 248), abs=2)
    p.tap(450, 1510)   # bong bóng che từ hàng 1890: nhích ra khỏi nó
    x, y = hands.strokes[-1][2][0]
    assert len(hands.strokes) == 2 and abs(x - 450) + abs(y - 1910) < phone.NUDGE and not (430 <= x < 560 and 1890 <= y < 2000)
    _, p = shown("ca-can", "câu", 2000, 96, wide=wide, film=900)
    p.live = True
    img = p.screenshot()
    assert np.abs(p.rows(np.zeros_like(img), fish.BAR)[950:1560].astype(int) - img[950:1560]).mean() < 6


def test_may_gap_ngang_hon_16_9_thi_lay_khuc_giua():
    img = picture(REAL / "ai-21-80.png")
    wide = cv2.copyMakeBorder(img, 0, 0, 200, 200, cv2.BORDER_CONSTANT)
    hands = Hands(wide, wide=1300)
    p = phone.Phone(hands)
    assert np.array_equal(p.screenshot(), img)
    p.tap(100, 700)
    assert hands.strokes[-1][2][0] == pytest.approx((300 * 900 / 1300, 700 * 900 / 1300), abs=1)


def test_co_vat_thi_giu_nguyen_anh_dai():
    img = picture(REAL.parent / "anh-mau" / "vi-advance.png")
    hands = Hands(img)
    p = phone.Phone(hands, fold=False)
    seen = p.screenshot()
    assert seen.shape == (1999, 900, 3) and p.long.top == 96
    p.tap(300, 1700)
    assert hands.strokes[-1][2][0] == pytest.approx((300, 1700), abs=1)


# ---- tay ----
class Board(Hands):
    """Màn xếp đội hình giả trên máy dài: đổi các nét ngược lại thành lệnh cho Game của bài thử chạy ải."""

    def __init__(self, game, tall, top):
        super().__init__(stretch(picture(REAL / "ai-21-80.png"), "xếp", tall, top))
        self.game, self.low, self.zoom = game, tall - 1600, 1 + (tall - 1600) / GROW

    def back(self, x, y):
        if y >= 920 + self.low:
            return x, y - self.low
        return (x - 450) / self.zoom + 450, (y - 920 - self.low) / self.zoom + 920

    def touch(self, flat):
        first = len(self.strokes)
        done = super().touch(flat)
        for start, last, points in self.strokes[first:]:
            (x0, y0), (x1, y1) = (self.nearest(*self.back(*p)) for p in (points[0], points[-1]))
            self.game.shell([f"input tap {x0} {y0}" if len(points) == 1 else f"input swipe {x0} {y0} {x1} {y1} {last}"])
        return done

    @staticmethod
    def nearest(x, y):
        """Lệch một hai điểm vì làm tròn là chuyện thường."""
        known = [(c[2], c[3]) for c in CARDS.values()] + [(arrange.COLS[c], f - 30) for f in arrange.FEET for c in range(5)] \
            + [(e, 1388) for e, _ in arrange.ELEMENTS] + [(130, 1150), (830, 1150)]
        near = min(known, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
        assert abs(near[0] - x) + abs(near[1] - y) < 5, (x, y)
        return near


@pytest.mark.parametrize("tall, top", [(1600, 0), (2000, 96), (2100, 110)])
def test_xep_du_doi_tren_may_dai(tall, top, monkeypatch):
    monkeypatch.setattr(phone.time, "sleep", lambda s: None)
    want = {c: f for c, f in zip([(r, c) for r in (0, 1, 4) for c in range(5)], CARDS)}
    game = Game({(0, 0): list(CARDS)[4], (3, 3): list(CARDS)[40]})
    p = phone.Phone(Board(game, tall, top))
    p.screenshot()
    hand = arrange.Arranger(p, None)
    hand.last = dict(game.board)
    hand.arrange(want, CARDS)
    assert game.board == want


def test_cac_net_khong_de_len_nhau(monkeypatch):
    """Hai nét chồng giờ nhau thì Android hiểu là hai ngón tay. Quá 20 nét thì phải chia ra nhiều lượt."""
    monkeypatch.setattr(phone.time, "sleep", lambda s: None)
    hands, p = shown("ai-21-80", "xếp", 2000, 96)
    p.screenshot()
    batches, touch = [], hands.touch
    monkeypatch.setattr(hands, "touch", lambda flat: batches.append(flat[0]) or touch(flat))
    steps = [f"input tap 268 {y}" for y in (460, 555, 642, 726, 825)] * 5 + ["sleep 0.1", "input swipe 130 1150 830 1150 90", "sleep 0.1"]
    p.shell(steps + ["input motionevent DOWN 80 1070", "sleep 0.02", "input motionevent MOVE 80 700", "sleep 0.02", "input motionevent UP 632 640"])
    assert batches == [18, 9] and len(hands.strokes) == 27
    for part in (hands.strokes[:18], hands.strokes[18:]):
        assert all(a[0] + a[1] < b[0] for a, b in zip(part, part[1:]))
    assert len(hands.strokes[-1][2]) == 3 and hands.strokes[-1][1] >= 200


def test_nguoi_dung_mo_app_khac_thi_dung_cho(monkeypatch):
    """Không bấm gì, không lôi người dùng về game. Họ về lại game thì tool nhìn lại từ đầu rồi làm tiếp, không coi là trục trặc."""
    hands, p = shown("ai-21-80", "xếp", 2000, 96)
    p.screenshot()
    now, said, back, hands.say = [0], [], [40], lambda text: said.append(text)

    def sleep(seconds):
        now[0] += seconds
        if now[0] > back[0]:
            hands.app = climb.GAME
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=sleep))
    for app, name in (("com.zing.zalo", "Zalo"), ("com.android.systemui", "thanh thông báo hoặc màn hình khóa"), ("vn.app.la", "vn.app.la")):
        for do in (lambda: p.tap(450, 1000), lambda: p.shell(["input tap 1 1"]), lambda: p.swipe(1, 1, 2, 2), p.screenshot):
            now[0], hands.app = 0, app
            said.clear()
            with pytest.raises(learn.Paused):
                do()
            assert not hands.strokes and said == [f"Bạn đang mở {name}, tool đứng chờ."]
    said.clear()
    c = climb.Climber(p, None, said.append)
    c.escape.caught(learn.Paused(), 1, c.cures())
    assert not said and climb.time.time() - c.seen < 5
    back[0] = 900
    for app, least in (("com.miui.home", 15), ("com.google.android.gms", 60)):
        # ra màn hình chính, hay có bảng đè lên game: chờ một lát rồi tự đưa game lên lại, vì có khi là game văng, hay không có ai ở đó mà tắt bảng
        now[0], hands.app, p.left = 0, app, None
        said.clear()
        p.screenshot()
        assert least <= now[0] < least + 6 and len(said) == 1 and "mở lại" in said[0]
        opened = []
        hands.open = opened.append
        with pytest.raises(DeviceError, match="trước màn hình"):
            p.tap(450, 1000)
        assert opened == [climb.GAME] and not hands.strokes
    for _ in range(3):   # máy chặn tool mở game (Xiaomi khi chưa bật quyền): nhắc bật quyền
        with pytest.raises(DeviceError) as why:
            p.tap(450, 1000)
    assert "Xem lại các quyền" in str(why.value)
    p.close(climb.GAME)   # tự tool tắt game thì khỏi chờ
    now[0], hands.app = 100, "com.miui.home"
    p.screenshot()
    assert now[0] == 100 and len(said) == 1
    hands.app = "android"   # bảng hỏi của Android: vẫn trong game
    p.tap(450, 1000)
    assert len(hands.strokes) == 1 and p.front() is None


def test_dang_o_app_khac_ma_app_do_hien_bang_hoi_thi_van_cho(monkeypatch):
    """29/12: đang mở COC Tool, bảng "Đã có bản mới" hiện lên thì tool tưởng có bảng đè lên game. Bấm dừng lúc đó thì dừng ngay, đừng coi màn hình của app là màn lạ."""
    now, said = [0], []
    hands, p = shown("viet-nha", "thường", 2000, 96, app="vn.coctool")
    hands.extra, hands.say = [(1, 60, 800, 1020, 1300, "vn.coctool")], said.append

    def sleep(seconds):
        now[0] += seconds
        if now[0] > 200:
            p.stop()
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=sleep))
    with pytest.raises(DeviceError, match="đã dừng"):
        p.screenshot()
    assert said == ["Bạn đang mở COC Tool, tool đứng chờ."] and now[0] < 200.5 and not hands.strokes


ORCA = "com.facebook.orca"


class Chat(Hands):
    """Có bong bóng Messenger nổi trên game. Kéo thì nó chạy theo rồi dính vào mép, chạm vào thì nó mở khung chat."""

    def __init__(self, img, x, y, size=165, stuck=False, **more):
        super().__init__(img, **more)
        self.stuck, self.opened, self.extra = stuck, 0, [(3, x, y, x + size, y + size, ORCA)]

    def touch(self, flat):
        done = super().touch(flat)
        for i, x0, y0, x1, y1, name in [e for e in self.extra if e[0] == 3]:
            k, size, points = self.wide / 900, x1 - x0, self.strokes[-1][2]
            (x, y), (to, down) = ((px * k, py * k) for px, py in (points[0], points[-1]))
            if x0 <= x < x1 and y0 <= y < y1 and not self.stuck:
                self.opened += len(points) == 1
                self.extra = [(3, 0 if to < self.wide / 2 else self.wide - size, *(round(v) for v in (down - size / 2, size if to < self.wide / 2 else self.wide, down + size / 2)), ORCA)]
        return done


@pytest.mark.parametrize("x, y, how", [(900, 300, "yên"), (505, 2215, "nhích"), (460, 2215, "kéo"), (460, 2215, "kẹt")])
def test_bong_bong_chat_thi_van_choi_va_khong_bam_trung_no(x, y, how, monkeypatch):
    """29/12: có bong bóng chat Messenger thì tool tưởng đang mở app khác nên đứng chờ, tắt bong bóng rồi nó vẫn đứng."""
    now = [0]
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)))
    hands = Chat(stretch(picture(REAL / "viet-nha.jpg"), "thường", 2000, 96), x, y, stuck=how == "kẹt")
    p = phone.Phone(hands)
    p.screenshot()
    assert now[0] == 0 and p.bubbles == [(x, y, x + 165, y + 165)] and p.front() == climb.GAME
    k, want = 1.2, (450, 1510 + 400)   # nút Săn Vàng, bám mép dưới
    if how == "kẹt":
        with pytest.raises(DeviceError, match="bong bóng"):
            p.tap(450, 1510)
        assert not hands.opened and now[0] < 20
        return
    p.tap(450, 1510)
    at = hands.strokes[-1][2]
    assert len(at) == 1 and not hands.opened and abs(at[0][0] - want[0]) + abs(at[0][1] - want[1]) <= (phone.NUDGE + 1 if how == "nhích" else 2)
    assert len(hands.strokes) == (2 if how == "kéo" else 1)
    assert not [b for b in p.bubbles if b[0] / k <= at[0][0] < b[2] / k and b[1] / k <= at[0][1] < b[3] / k]


@pytest.mark.parametrize("dark, waits", [(1, False), (0.6, True)])
def test_android_bao_sai_app_thi_tin_vao_nhan_18(dark, waits, monkeypatch):
    """Cửa sổ của Messenger phủ cả màn hình mà game vẫn sáng nguyên thì nó trong suốt, cứ chơi. Game bị làm tối là khung chat đang mở: chờ, đóng lại thì chơi tiếp."""
    now, said = [0], []
    hands, p = shown("viet-nha", "thường", 2000, 96)

    def sleep(seconds):
        now[0] += seconds
        if now[0] > 100:
            hands.extra = []
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=sleep))
    p.screenshot()
    hands.say, hands.img = said.append, (hands.img * dark).astype(np.uint8)
    hands.extra = [(3, 0, 0, 1080, 2400, ORCA)]
    if waits:
        with pytest.raises(learn.Paused):
            p.tap(450, 1000)
        assert said == ["Bạn đang mở Messenger, tool đứng chờ."] and now[0] < 105 and not hands.strokes
        p.screenshot()
        p.tap(450, 1000)
    else:
        p.screenshot()
        p.tap(450, 1000)
        assert not said and now[0] == 0
    assert len(hands.strokes) == 1


def test_thong_bao_o_mep_tren_thi_cho_no_het_roi_bam(monkeypatch):
    now = [0]
    hands, p = shown("viet-nha", "thường", 2000, 96)

    def sleep(seconds):
        now[0] += seconds
        hands.extra = [] if now[0] > 4 else hands.extra
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=sleep))
    hands.extra = [(3, 30, 60, 1050, 330, "com.android.systemui")]
    p.screenshot()
    assert now[0] == 0
    p.tap(300, 60)
    assert 4 < now[0] < 7 and len(hands.strokes) == 1
    hands.extra = [(3, 0, 0, 1080, 90, "com.android.systemui"), (3, 0, 2270, 1080, 2400, "com.android.systemui")]   # thanh trạng thái, thanh điều hướng
    p.screenshot()
    p.tap(450, 1590)
    assert now[0] < 7 and len(hands.strokes) == 2


def test_co_cuoc_goi_thi_cho(monkeypatch):
    naps = []
    monkeypatch.setattr(phone.time, "sleep", naps.append)
    hands, p = shown("ai-21-80", "xếp", 2000, 96)
    hands.busy = 3
    p.screenshot()
    assert sum(naps) == pytest.approx(3)   # chuông reo một chút rồi thôi: chụp tiếp như thường
    said, hands.say = [], lambda text: said.append(text)
    monkeypatch.setattr(phone.time, "time", lambda: len(naps))
    hands.busy = 60
    with pytest.raises(learn.Paused):
        p.tap(450, 1000)
    assert not hands.strokes and said == ["Đang có cuộc gọi, tool đứng chờ."]


def test_nguoi_dung_cham_vao_man_hinh_thi_bao_loi_de_lam_lai():
    hands, p = shown("ai-21-80", "xếp", 2000, 96)
    p.screenshot()
    hands.fail = True
    with pytest.raises(DeviceError):
        p.tap(450, 1000)


def test_tranh_nhan_18_tren_may_dai():
    hands, p = shown("ai-thua", "bảng", 2000, 96)
    p.screenshot()
    p.tap(740, 200)   # trên máy dài rơi vào ngay dưới nhãn hay trên nhãn đều phải né
    x, y = hands.strokes[-1][2][0]
    assert not (636 < x < 860 and 86 + 96 < y < 170 + 96)


# ---- chạy ----
def test_chay_va_dung(reader, monkeypatch):
    """run() mở game, làm đúng tool được chọn; stop() bấm lúc nào cũng dừng."""
    monkeypatch.setattr(phone, "reader", reader)
    said, hands = [], Hands(stretch(picture(REAL / "viet-tin-ngay.jpg"), "bảng", 2000, 96), app="com.miui.home")
    hands.say = lambda text: (said.append(text), phone.stop())
    monkeypatch.setattr(climb.Climber, "step", lambda self, img: self.log(f"{img.shape} {self.tries}"))
    phone.run(hands, "Chạy ải", json.dumps({"rounds": 0, "link": 2, "tries": 7, "relearn": False, "rally": True}))
    assert hands.app == climb.GAME and said[0] == "(1600, 900, 3) 7" and said[1] == "Đã dừng."
    assert phone.now.job.rally and phone.now.job.escape.whole == phone.now.whole and hands.result == said[-2] == "Lần này qua được 0 ải, xin vào 0 tổng tiến công, được vào đánh và nhận thưởng 0 trận."
    assert said[-1].startswith("Tốc độ của máy: nhìn màn hình mất")
    said.clear()
    hands.app = "com.miui.home"
    monkeypatch.setattr(fish.Fisher, "step", lambda self, img: self.log(f"{self.keep} {self.limit} {self.bait}"))
    phone.run(hands, "Câu cá", json.dumps({"casts": 5, "keep": 30}))   # vừa vá xong, app còn đưa danh sách ô của bản trước
    assert "30 0 False" in said, said
    said.clear()
    phone.run(hands, "Tool lạ", "{}")
    assert said and said[0].startswith("Lỗi") and hands.result.startswith("Bị lỗi")
    said.clear()
    hands.app, hands.open = "com.miui.home", lambda package: phone.stop()   # bấm dừng lúc còn đang mở game
    phone.run(hands, "Tổng tiến công", "{}")
    assert said == ["Đã dừng."]


def test_chon_so_luong_doc_nhanh_nhat(monkeypatch):
    now, hands = [0], Hands()
    monkeypatch.setattr(phone, "time", SimpleNamespace(perf_counter=lambda: now[0]))
    loads = iter([1, 0, 0, 0, 0] * 2)   # lượt đầu của mỗi kiểu còn nạp mô hình
    ocr = SimpleNamespace(read=lambda lines: now.__setitem__(0, now[0] + {4: 0.09, 2: 0.05}[hands.count] + next(loads)))
    assert phone.quickest(hands, ocr) == (2, pytest.approx(0.05)) and hands.count == 2


# ---- đọc chữ ----
@pytest.fixture(scope="module")
def mine():
    """Máy đọc chữ của điện thoại."""
    ort = pytest.importorskip("onnxruntime")
    from pathlib import Path
    import rapidocr_onnxruntime
    from coc.ocr import Ocr
    home, runs = Path(rapidocr_onnxruntime.__file__).parent / "models", {}
    for name in ("det", "rec"):
        runs[name] = ort.InferenceSession(str(home / f"ch_PP-OCRv4_{name}_infer.onnx"), providers=["CPUExecutionProvider"])

    def model(name):
        return lambda batch: runs[name].run(None, {runs[name].get_inputs()[0].name: batch})[0]
    return Reader(Ocr(model("det"), model("rec"), runs["rec"].get_modelmeta().custom_metadata_map["character"].splitlines()))


@pytest.mark.parametrize("name, screen", [("nha", "nhà"), ("chinh", "màn chính"), ("ban-do", "bản đồ"), ("xep", "xếp"), ("danh", "đánh"),
                                          ("thang", "thắng"), ("thua", "thua"), ("vang", "bản đồ vàng")])
def test_may_doc_cua_dien_thoai_nhan_ra_cac_man_quen(name, screen, mine):
    """29/12: điện thoại đọc CHIENT với THANG! thành hai khúc nên không biết là đã thắng, đứng dò lối ra."""
    p = phone.Phone(Hands(picture(REAL / f"dai-{name}.jpg"), film=900), live=True)
    tool = climb.Climber(p, mine)
    tool.seen = 0
    assert tool.where(p.screenshot()) == screen


def test_may_doc_cua_dien_thoai_doc_nhu_may_tinh(reader, mine):
    img = picture(REAL / "ai-21-80.png")
    old, new = reader.read(img), mine.read(img)
    same = [w for w in old if any(plain(v.text) == plain(w.text) and abs(v.x - w.x) + abs(v.y - w.y) < 6 for v in new)]
    assert len(old) > 10 and len(same) >= 0.9 * len(old)
    for name, part, texts in (("ai-thang.png", slice(390, 560), ["chienthang"]), ("ai-thua.png", slice(250, 520), ["thatbai"]), ("viet-tong-xong.jpg", slice(1250, 1420), ["xacnhan"])):
        got = [plain(w.text) for w in mine.read(picture(REAL / name)[part])]   # dải hẹp: đọc thẳng, không đệm, không phóng to
        assert all(t in got for t in texts), (name, got)
    assert mine.line(img[1475:1535, 560:850]) == pytest.approx(reader.line(img[1475:1535, 560:850]), abs=0.01) or \
        mine.line(img[1475:1535, 560:850])[0] == reader.line(img[1475:1535, 560:850])[0]
    assert mine.read(np.zeros((300, 300, 3), np.uint8)) == []
