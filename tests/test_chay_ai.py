"""Tool chạy ải: đọc màn hình thật, xếp thú đúng ô, thua thì đổi đội hình."""
import random
import time
import urllib.error
from pathlib import Path

import cv2
import numpy as np
import pytest

from coc import arrange, climb, formation, guess, learn
from coc.device import DeviceError
from coc.vision import Reader, Word, picture

REAL = Path(__file__).parent / "anh-that"
CARDS = {f: [i % 5, i // 5 % 2, 80 + 150 * (i // 10 % 5), (1070, 1235)[i // 50], names[0]]
         for i, (f, names) in enumerate(arrange.FORMS.items())}   # mỗi con một chỗ riêng trong danh sách thẻ
BOARD_22_5 = {(1, 2): "pyrohound", (1, 3): "blitzmane", (1, 4): "swaystroll", (2, 0): "kitjitsu",
              (2, 1): "sparkit-non-hoa", (2, 2): "trippet", (2, 3): "cheerspring", (2, 4): "ospisces",
              (3, 1): "embertail", (3, 2): "frugagon", (3, 3): "rockwu", (4, 0): "azurion",
              (4, 1): "waveflutter", (4, 2): "tideon", (4, 3): "sparkdoe"}


def real(name):
    return cv2.imread(str(REAL / f"ai-{name}.png"))


class Taps:
    """Máy giả chỉ ghi lại các cú bấm và đưa ra một ảnh."""
    def __init__(self, img=None):
        self.img, self.at = img, []

    def tap(self, x, y):
        self.at.append((x, y))

    def screenshot(self):
        return self.img

    def front(self):
        return climb.GAME


class Game:
    """Màn xếp đội hình giả: hiểu lệnh bấm và kéo như game."""
    def __init__(self, board=()):
        self.board, self.element, self.side = dict(board), None, None

    def cell(self, x, y):
        return next(c for c in arrange.CELLS if (arrange.COLS[c[1]], arrange.FEET[c[0]] - 30) == (x, y))

    def shell(self, steps):
        for step in steps:
            word = step.split()
            if word[0] == "sleep":
                continue
            if word[1] == "motionevent":   # kéo theo đường gấp khúc: chỉ cần chỗ nhấn xuống và chỗ nhả ra
                if word[2] == "DOWN":
                    down = word[3:]
                if word[2] != "UP":
                    continue
                word = ["input", "swipe", *down, *word[3:], "100"]
            v = [int(n) for n in word[2:]]
            if word[1] == "tap" and v[1] == 1388:
                self.element = [x for x, _ in arrange.ELEMENTS].index(v[0])
            elif word[1] == "tap":
                self.board.pop(self.cell(*v), None)
            elif v[3] == 1150:
                self.side = 0 if v[2] > v[0] else 1
            elif v[1] > 975:
                f = next(f for f, c in CARDS.items() if c[:4] == [self.element, self.side, v[0], v[1]])
                assert self.cell(*v[2:4]) not in self.board and f not in self.board.values()
                self.board[self.cell(*v[2:4])] = f
            else:
                a, b = self.cell(*v[:2]), self.cell(*v[2:4])
                moved, other = self.board.pop(a), self.board.pop(b, None)
                self.board[b] = moved
                if other:
                    self.board[a] = other


@pytest.fixture(scope="module")
def reader():
    return Reader()


# ---- đọc màn hình ----
@pytest.mark.parametrize("name, screen, count", [
    ("thang", "thắng", None), ("thua", "thua", None), ("ban-do", "bản đồ", None), ("man-chinh", "màn chính", None),
    ("dang-danh", None, None), ("it-thu", None, None), ("mo-rong", None, None), ("mo-khoa", None, None), ("21-73", "xếp", 15), ("21-80", "xếp", 15), ("22-5", "xếp", 15)])
def test_nhan_ra_man_hinh(name, screen, count, reader):
    c, img = climb.Climber(None, reader), real(name)
    assert (c.where(img), c.hand.count(img)) == (screen, count)


@pytest.mark.parametrize("stage", ["21-73", "21-80", "22-5"])
def test_doc_dung_so_ai(stage, reader):
    assert arrange.Arranger(None, reader).stage(real(stage)) == stage


def test_nhan_mat_du_15_con():
    decoys = {"sparkit", "flametail", "polarpaw", "tikowl", "rizzler", "rocker", "frostique", "jarachnid"}
    want = {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    assert arrange.read_board(real("22-5"), set(BOARD_22_5.values()) | decoys) == want


def test_con_khac_dung_nham_cho_thi_biet_la_sai(reader):
    """Cú đen thế chỗ Ospisces từng bị coi là xong; giờ phải bị bắt lỗi."""
    cards = {arrange.FAMILY[n]: [0, 0, 0, 0, n] for n in [*BOARD_22_5.values(), "tikowl"]}
    goal = {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    hand = arrange.Arranger(None, reader)
    assert hand.wrong(real("22-5"), goal, cards)[0] == {}
    goal[2, 4] = arrange.FAMILY["tikowl"]
    assert hand.wrong(real("22-5"), goal, cards)[0] == {(2, 4): arrange.FAMILY["tikowl"]}


@pytest.mark.parametrize("known", [True, False])
def test_thu_mac_trang_phuc_khong_bi_xep_lai_mai(known, reader, monkeypatch):
    """Con cáo đội nón hoa: có hình đội nón thì nhận ra, chưa có hình thì vẫn không coi là sai."""
    fox = arrange.FAMILY["sparkit"]
    if not known:
        monkeypatch.setitem(arrange.FORMS, fox, ["sparkit", "flametail", "flarevix", "phantifox"])
    cards = {arrange.FAMILY[n]: [0, 0, 0, 0, "flarevix" if n == "sparkit-non-hoa" else n] for n in BOARD_22_5.values()}
    hand = arrange.Arranger(None, reader)
    bad, _ = hand.wrong(real("22-5"), {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}, cards)
    assert bad == {} and hand.unsure == ([] if known else [fox])


def test_con_vua_dat_con_dang_nhun_thi_nhin_lai(reader):
    goal = {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    clear, moving = real("22-5"), real("22-5")
    x, y = arrange.COLS[3], arrange.FEET[3]
    face = slice(y - 100, y + 5), slice(x - 45, x + 45)
    moving[face] = cv2.GaussianBlur(moving[face], (0, 0), 9)
    hand = arrange.Arranger(Taps(), reader)
    cards = {arrange.FAMILY[n]: [0, 0, 0, 0, n] for n in BOARD_22_5.values()}
    assert hand.wrong(moving, goal, cards)[0] == {} and hand.unsure == [goal[3, 3]]
    hand.device.screenshot = iter([moving, clear]).__next__
    assert hand.fix(goal, cards) == 0 and hand.unsure == [] and hand.fixed == 0


def test_game_ve_chua_xong_thi_cho_dung_keo_vay(reader, monkeypatch):
    """23-72: máy bận nên bàn mới hiện vài con, tool tưởng rớt 10 con rồi bỏ ra kéo lại mất 20 giây."""
    goal = {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    cards = {arrange.FAMILY[n]: [0, 0, 0, 0, n] for n in BOARD_22_5.values()}
    full, half = real("22-5"), real("22-5")
    half[arrange.FEET[1] - 100:arrange.FEET[3], 170:740] = 200   # ba hàng thú chưa hiện ra
    device, sent = Taps(), []
    device.screenshot, device.shell = iter([half, half, full]).__next__, sent.append
    monkeypatch.setattr(arrange.time, "sleep", lambda s: None)
    hand = arrange.Arranger(device, reader)
    assert len(hand.wrong(half, goal, cards)[0]) > 5
    assert hand.fix(goal, cards) == 0 and sent == [] and hand.fixed == 0


def test_mo_tool_len_thi_doc_ban_dang_co_khoi_xep_lai_tu_dau(reader):
    cards = {f: [0, 0, 0, 0, names[-1]] for f, names in arrange.FORMS.items()}
    cards |= {arrange.FAMILY[n]: [0, 0, 0, 0, n] for n in BOARD_22_5.values()}
    hand = arrange.Arranger(None, reader)
    hand.look(real("22-5"), cards)
    assert hand.last == {c: arrange.FAMILY[n] for c, n in BOARD_22_5.items()}
    del cards[arrange.FAMILY["tideon"]]   # có con không nhận ra thì không đoán bừa
    hand.look(real("22-5"), cards)
    assert hand.last is None


# ---- xếp ----
def some_board(rng):
    return dict(zip(rng.sample(arrange.CELLS, 15), rng.sample(list(CARDS), 15)))


def test_tu_ban_dang_nho_xep_toi_dung_link():
    rng = random.Random(1)
    for _ in range(300):
        game, goal = Game(some_board(rng)), some_board(rng)
        hand = arrange.Arranger(game, None)
        hand.last = dict(game.board)
        hand.arrange(goal, CARDS)
        assert game.board == goal == hand.last


def test_duong_keo_gan_nam_ngang_thi_keo_len_truoc():
    """24-3: thẻ sát mép trái kéo thẳng vào góc phải dưới thì game tưởng là cuộn danh sách, con thú không vào ô."""
    hand, bent = arrange.Arranger(None, None), 0
    for x, y in ((74, 1070), (74, 1235), (829, 1070), (827, 1235)):
        for cell in arrange.CELLS:
            steps = [s.split() for s in hand.pull(x, y, *hand.at(cell)) if s.startswith("input")]
            spots = [tuple(map(int, s[3:])) for s in steps] if len(steps) > 1 else \
                [tuple(map(int, steps[0][2:4])), tuple(map(int, steps[0][4:6]))]
            (x1, y1), (x2, y2) = spots[:2]
            assert (x1, y1) == (x, y) and spots[-1] == hand.at(cell) and abs(y2 - y1) > 0.7 * abs(x2 - x1)
            bent += len(steps) > 1
    assert 0 < bent < 30   # đường dốc thì vẫn kéo thẳng cho nhanh


def test_ldplayer_9_khong_keo_gap_khuc_duoc_thi_ghe_qua_o_trong():
    """29/12: LDPlayer đời Android 9 không có lệnh motionevent. Thẻ nào kéo thẳng thì gần nằm ngang phải thả xuống một ô trống rồi kéo tiếp."""
    rng, stops = random.Random(3), 0
    for turn in range(300):
        game, goal, sent = Game(some_board(rng)), some_board(rng), []
        game.bends, act = False, game.shell
        game.shell = lambda steps: sent.extend(s.split() for s in steps) or act(steps)
        hand = arrange.Arranger(game, None)
        hand.last = dict(game.board) if turn % 3 else {} if turn % 2 else None
        if hand.last == {}:
            game.board = {}
        hand.arrange(goal, CARDS)
        assert game.board == goal == hand.last
        pulls = [list(map(int, s[2:6])) for s in sent if s[1] == "swipe" and int(s[3]) > 975 and s[3] != "1150"]
        assert len(pulls) and all(abs(y2 - y1) > 0.75 * abs(x2 - x1) for x1, y1, x2, y2 in pulls)
        stops += len(pulls) and sum(s[1] == "swipe" and int(s[3]) < 975 for s in sent)
    assert stops


def test_khong_nho_ban_thi_xep_lai_tu_dau():
    rng = random.Random(2)
    game, goal = Game(some_board(rng)), some_board(rng)
    arrange.Arranger(game, None).arrange(goal, CARDS)
    assert game.board == goal


# ---- danh sách thẻ ----
ROCK = {n for n, f in arrange.FAMILY.items() if arrange.ROLE[f][0] == 6}   # ảnh màn 22-5 đang mở hệ đá


def scrolled(by, last=False):
    """Màn 22-5 với danh sách thẻ bị cuộn đi by điểm; last là sau thẻ cuối chỉ còn nền trống."""
    img = real("22-5")
    img[975:1325] = np.roll(img[975:1325], -by, 1)
    if last:
        img[975:1325, 836:] = 235
    return img


def test_biet_danh_sach_the_dung_o_dau_o_cuoi_hay_giua_chung():
    assert arrange.at_edge(real("22-5"), 0) and not arrange.at_edge(real("22-5"), 1)
    assert arrange.at_edge(scrolled(65, last=True), 1) and not arrange.at_edge(scrolled(65, last=True), 0)
    assert not any(arrange.at_edge(scrolled(by), side) for by in (30, 65, 93, 120) for side in (0, 1))


def test_game_giat_vuot_hut_thi_vuot_lai_cham_hon(reader):
    """23-70: game giật nên không thấy cú vuốt, danh sách dừng giữa chừng mà tool tưởng đã tới cuối."""
    device, shots, sent = Taps(), [scrolled(30), scrolled(93), real("22-5")], []
    device.shell = sent.append
    hand = arrange.Arranger(device, reader)
    hand.still = lambda: shots[len(sent) - 1]
    assert hand.open_page(0, 0) is shots[2]
    assert [int(steps[2].split()[-1]) for steps in sent] == [90, 140, 190]


def fix_one(reader, monkeypatch, cards, face):
    """Bàn thiếu một con, thẻ của nó ở đâu thì tool phải tự nhìn ra. Trả về các cú kéo thẻ."""
    device, sent = Taps(real("22-5")), []
    device.shell = sent.extend
    hand = arrange.Arranger(device, reader)
    hand.still = device.screenshot
    monkeypatch.setattr(arrange.time, "sleep", lambda s: None)
    monkeypatch.setattr(hand, "scan", lambda elements: {face: [1, 1, 321, 1070, cards[face][4]]})
    assert hand.fix({(0, 0): face}, cards) == 1   # ảnh giả đứng yên nên bàn vẫn thiếu
    return [step.split()[2:4] for step in sent if "swipe" in step and "1150" not in step]


def test_the_nam_lech_cho_da_nho_thi_keo_dung_cho_that(reader, monkeypatch):
    """23-70: thẻ Capypapa lệch 93 điểm nên tool cứ kéo nhầm con bạch tuộc bên cạnh."""
    face, (x, y, name) = next(iter(arrange.read_cards(real("22-5"), ROCK).items()))
    cards = {face: [0, 0, x - 93, y, name]}
    assert set(map(tuple, fix_one(reader, monkeypatch, cards, face))) == {(str(x), str(y))}
    assert cards[face] == [0, 0, x, y, name]


def test_the_sang_trang_khac_thi_tim_lai(reader, monkeypatch):
    face = arrange.FAMILY["tikowl"]   # con cú hệ cỏ, không có trong trang này
    cards = {face: [0, 0, 80, 1070, arrange.FORMS[face][0]]}
    assert fix_one(reader, monkeypatch, cards, face) == [] and cards[face][:3] == [1, 1, 321]


def test_ghi_nho_lai_ma_nhin_sot_thi_giu_cho_cu(tmp_path, monkeypatch):
    monkeypatch.setattr(arrange, "MEMORY", tmp_path / "nho-the.json")
    c = climb.Climber(Taps(), None, log=[].append)
    c.cards, c.hand.learn = {"a": [0, 0, 1, 1, "a"], "b": [0, 0, 2, 2, "b"]}, lambda: {"a": [0, 0, 9, 9, "a"]}
    c.learn()
    assert c.cards == {"a": [0, 0, 9, 9, "a"], "b": [0, 0, 2, 2, "b"]}


def test_the_khac_cho_da_nho_thi_biet_la_doi_acc(monkeypatch):
    hand, first = arrange.Arranger(None, None), {f: c for f, c in CARDS.items() if c[:2] == [0, 0]}
    hand.open_page = lambda element, side: None
    monkeypatch.setattr(arrange, "read_cards", lambda img, only: {f: (x + 5, y, n) for f, (_, _, x, y, n) in first.items()})
    assert len(first) > 5 and hand.same(CARDS)
    assert not hand.same(CARDS | {f: [0, 0, x + 148, y, n] for f, (_, _, x, y, n) in first.items()})
    assert not hand.same({f: c for f, c in CARDS.items() if f not in first})


@pytest.mark.parametrize("same", [True, False])
def test_doi_acc_thi_hoc_the_lai_tu_dau(same, tmp_path, monkeypatch):
    """Giữ lại thẻ của acc cũ là tưởng acc mới cũng có con đó, kéo nhầm con khác."""
    monkeypatch.setattr(arrange, "MEMORY", tmp_path / "nho-the.json")
    climb.save(arrange.MEMORY, {"cũ": [0, 0, 1, 1, "cũ"]})
    c = climb.Climber(Taps(), None, log=(lines := []).append)
    c.hand.same, c.hand.look = lambda cards: same, lambda img, cards: None
    c.hand.learn = lambda: {"mới": [0, 0, 2, 2, "mới"]}
    c.prepare(None)
    assert list(c.cards) == (["cũ"] if same else ["mới"]) and any("đổi acc" in s for s in lines) != same


def test_khong_co_con_do_thi_thay_con_cung_vai():
    cards = {f: c for f, c in CARDS.items() if f != arrange.FAMILY["tideon"]}
    goal, swaps = arrange.solve([["Tideon", 3, 5, 2], ["Rockwu", 3, 4, 4]], cards)
    assert goal[3, 3] == arrange.FAMILY["rockwu"] and swaps[0][0] == "Tideon"
    assert arrange.ROLE[goal[4, 1]][1] == arrange.ROLE[arrange.FAMILY["tideon"]][1]


def test_ten_la_tren_trang_khong_lam_hong_tool():
    goal, swaps = arrange.solve([["Con Mới Ra", 1, 1, 1], ["Rockwu", 3, 4, 4]], CARDS)
    assert len(set(goal.values())) == 2 and swaps[0][0] == "Con mới ra"


# ---- lấy đội hình trên trang ----
def test_mot_doi_hinh_dung_cho_nhieu_ai():
    page = ('<article class="stage" data-chapter="21" data-stages="74,75"><b>Lv.364</b>'
            '<i title="Rockwu · T3 · hàng 4, cột 4"></i><i title="Tideon · T3 · hàng 5, cột 2"></i></article>'
            '<article class="stage" data-chapter="21" data-stages="76"><i title="Rockwu · T3 · hàng 1, cột 1"></i></article>')
    got = formation.parse(page)
    assert got["21-74"] == got["21-75"] == [{"level": 364, "team": [["Rockwu", 3, 4, 4], ["Tideon", 3, 5, 2]]}]
    assert got["21-76"][0]["team"] == [["Rockwu", 3, 1, 1]]


@pytest.mark.parametrize("front, want", [(climb.GAME, False), (None, False), ("com.android.launcher3", True)])
def test_game_khong_o_truoc_man_hinh(front, want):
    assert climb.away(type("", (), {"front": lambda self: front})()) == want


def test_gia_lap_dang_mo_game_ban_kia_thi_dung():
    with pytest.raises(climb.Stop, match="game bản Trung"):
        climb.away(type("", (), {"front": lambda self: climb.OTHER})())


def test_qua_ai_thi_xoa_doi_hinh_khong_con_dung():
    trung = {"chuong-21-trung", "khac-21-5-trung"}   # bản Trung có thể đang chạy cùng lúc ở ải khác
    for name in ("chuong-21", "chuong-22", "chuong-23", "khac-21-79", "khac-22-1", "khac-22-2", "da-hoc", *trung):
        (formation.HERE / f"{name}.json").write_text("{}")
    formation.forget("22-1")
    assert {f.stem for f in formation.HERE.glob("*.json")} == {"chuong-22", "chuong-23", "khac-22-2", "da-hoc"} | trung


# ---- đánh ----
@pytest.fixture(autouse=True)
def learned(tmp_path, monkeypatch):
    monkeypatch.setattr(climb, "LEARNED", tmp_path / "da-hoc.json")
    monkeypatch.setattr(formation, "HERE", tmp_path)   # thắng một ải là tool xóa đội hình cũ, đừng đụng tệp thật


class Play(Taps):
    """Game giả có đủ các màn. Ảnh chụp chỉ là tên màn."""
    def __init__(self, results, stage="21-79", screen="xếp"):
        super().__init__(screen)
        self.results, self.stage = list(results), stage

    def tap(self, x, y):
        super().tap(x, y)
        chapter, number = map(int, self.stage.split("-"))
        now = self.img
        if (now, (x, y)) == ("thắng", climb.NEXT):
            self.stage = f"{chapter}-{number + 1}" if number < 80 else f"{chapter + 1}-1"
        self.img = {("màn chính", climb.HOME): "bản đồ", ("bản đồ", climb.MAP): "xếp", ("thắng", climb.NEXT): "xếp",
                    ("thua", climb.RETRY): "xếp"}.get((now, (x, y)), now)
        if (now, (x, y)) == ("xếp", climb.FIGHT):
            self.img = self.results.pop(0)


class Stuck:
    """Game giả bị kẹt, vừa là máy vừa là máy đọc chữ. Tắt game mở lại thì về nhà."""
    def __init__(self, at="lạ", pages={"lạ": ([Word("Màn hình trắng", 450, 700), Word("Không có gì", 450, 800)], {})}):
        self.at, self.pages, self.taps, self.running, self.closed, self.opened = at, pages, [], True, 0, 0

    def screenshot(self):
        return np.full((1600, 900, 3), 40, np.uint8)

    def read(self, img):
        return self.pages.get(self.at, ([], {}))[0]

    def line(self, img):
        return "", 0

    def front(self):
        return climb.GAME if self.running else "com.android.launcher3"

    def tap(self, x, y):
        self.taps.append((x, y))
        self.at = self.pages.get(self.at, ([], {}))[1].get((x, y), self.at)

    def close(self, package):
        self.running, self.closed = False, self.closed + 1

    def open(self, package):
        self.running, self.opened, self.at = True, self.opened + 1, "nhà"


@pytest.fixture
def clock(monkeypatch):
    """Thời gian giả: chỉ trôi khi tool chờ."""
    c = type("", (), {"t": 1e9})()
    c.sleep = lambda seconds: setattr(c, "t", c.t + seconds)
    now = type("", (), {"time": staticmethod(lambda: c.t), "sleep": staticmethod(c.sleep), "strftime": staticmethod(time.strftime)})
    monkeypatch.setattr(climb, "time", now)
    monkeypatch.setattr(learn, "spot", lambda *a: None)   # màn giả không có hình nút X
    monkeypatch.setattr(learn.Escape.__init__, "__defaults__", (None, lambda: c.t))
    return c


def fake(game, **kw):
    """Climber chơi với game giả; played ghi lại (ải, các cột đặt thú) của từng trận."""
    c = climb.Climber(game, None, log=(lines := []).append, **{"link": 1} | kw)
    c.lines, c.cards, c.played = lines, CARDS, []
    c.wait = lambda seconds: c.check()
    c.where = lambda img: img
    c.hand.stage = lambda img: game.stage
    c.deploy = lambda goal: c.played.append((game.stage, [col for _, col in goal])) or True
    c.begin_fight = lambda: game.tap(*climb.FIGHT)
    c.set_auto = lambda: None   # ảnh giả chỉ là tên màn, nút A thử bằng ảnh thật ở test_tong_tien_cong
    c.read_level = lambda img: 250
    teams = [{"level": 300, "team": [["Rockwu", 3, 1, col]]} for col in (1, 2, 2, 3, 4, 5)]
    c.linked = lambda stage: [("link", team) for team in teams[:1]]
    c.recent = lambda: []
    c.wiki = lambda stage: [("tatariwiki", team) for team in teams[1:]]
    return c


@pytest.mark.parametrize("code", [0, 6])
def test_windows_moi_cai_thieu_chung_chi_thi_tai_doi_hinh_bang_curl(monkeypatch, code):
    """Python báo CERTIFICATE_VERIFY_FAILED trên Windows mới cài, còn curl có sẵn của Windows thì tự lấy chứng chỉ."""
    def urlopen(*a, **k):
        raise urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")
    monkeypatch.setattr(formation.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(formation.subprocess, "run", lambda cmd, **k: type("", (), {"returncode": code, "stdout": cmd[-1].encode()}))
    if code:   # mất mạng thật
        with pytest.raises(OSError, match="CERTIFICATE"):
            formation._get("https://trang")
    else:
        assert formation._get("https://trang") == b"https://trang"


def test_tu_man_chinh_vao_ai_roi_qua_ai_lien_tuc_sang_ca_chuong_moi():
    c = fake(Play(["thắng"] * 3, screen="màn chính"), rounds=3)
    c.run()
    assert [stage for stage, _ in c.played] == ["21-79", "21-80", "22-1"]
    assert c.done == 3 and "đủ số ải" in c.lines[-2]


def test_song_song_ma_khong_qua_duoc_ai_thi_van_canh_tong_tien_cong(clock):
    """Đánh hết số trận vẫn thua thì đừng dừng cả tool: nghỉ đánh nửa tiếng, vẫn canh loa, rồi thử lại."""
    c, watched = fake(Play(["thua"] * 99), tries=3), []
    tap = c.device.tap
    def press(x, y):   # thêm đường ra màn Pinball rồi vào lại ải
        now = c.device.img
        tap(x, y)
        c.device.img = {("xếp", climb.BACK): "nhà", ("nhà", climb.HOME): "bản đồ"}.get((now, (x, y)), c.device.img)
    def turn(img):
        watched.append((len(c.played), clock.t))
        if len(c.played) > 3 and clock.t > c.resting - 60:
            c.stop()
    c.device.tap, c.wait = press, lambda seconds: c.check() or clock.sleep(seconds)
    c.rally = type("", (), {"turn": lambda self, img: turn(img), "mini": lambda self, img: "thua", "guard": lambda self, seconds: c.wait(4), "total": lambda self: "xin vào 0 tổng tiến công"})()
    c.run()
    calm = [t for fights, t in watched if fights == 3]
    assert len(c.played) == 6 and calm[-1] - calm[0] > climb.REST - 60 and max(b - a for a, b in zip(calm, calm[1:])) < 20
    assert sum("nghỉ đánh 30 phút" in line for line in c.lines) == 2 and not any("Trục trặc" in line for line in c.lines), c.lines


def test_thua_thi_doi_doi_hinh_khac_roi_danh_lai():
    c = fake(Play(["thua", "thua", "thắng"]), rounds=1)
    c.run()
    assert c.played == [("21-79", [0]), ("21-79", [1]), ("21-79", [2])]   # đội trùng nhau không đánh lại
    assert c.done == 1 and "21-79 trận 2: đội 2 (tatariwiki), đúng 1/1 con" in c.lines[2]
    assert "Thú của bạn cấp 250, người thắng bằng đội đó cấp 300" in c.lines[1]


@pytest.mark.parametrize("before, first, noted", [(200, 0, True), (249, 1, False), (None, 1, False)])
def test_thu_len_cap_thi_quen_cac_tran_thua_cu(before, first, noted):
    """33-13 ngày 28/12: acc từ cấp 644 lên 695 mà tool vẫn bỏ qua đội của link vì đã thua hồi còn yếu."""
    c = fake(Play(["thua", "thắng"]), rounds=1)
    link = c.linked("21-79")[0][1]["team"]
    c.learned = {"21-79": {"thua": [climb.plan_text(c.solve(link)[0])], "còn": {"0": [40, 41]}} | ({"cấp": before} if before else {})}
    c.run()
    assert c.played[0] == ("21-79", [first]) and any("quên các trận thua cũ" in line for line in c.lines) == noted
    assert climb.LEARNED.exists() and __import__("json").loads(climb.LEARNED.read_text(encoding="utf-8"))["21-79"]["cấp"] == 250


def clocks(c, left):
    """Trận nào thua cũng để lại đồng hồ: left là {cột: các giây còn lại của từng trận, hết thì lặp lại số cuối}."""
    def begin_fight():
        c.device.tap(*climb.FIGHT)
        mine = left[c.played[-1][1][0]]
        c.clock = [mine.pop(0) if len(mine) > 1 else mine[0]] * 3
    c.begin_fight = begin_fight
    return c


def test_het_doi_moi_thi_danh_lai_doi_suyt_thang():
    """32-60: đội nào cũng thua, đánh lại đội suýt thắng thì qua."""
    c = clocks(fake(Play(["thua"] * 9), tries=9), {0: [63], 1: [50], 2: [9, 12, 11, 10, 10], 3: [80], 4: [48]})
    c.run()
    order = [col for _, [col] in c.played]
    assert sorted(order[:5]) == [0, 1, 2, 3, 4] and order[5:] == [2] * 4   # đội chưa đánh trước, rồi mới đánh lại
    assert c.learned["21-79"]["còn"][str(c.learned["21-79"]["thua"].index({"0,2": arrange.FAMILY["rockwu"]}))] == [9, 12, 11, 10, 10]
    assert "đồng hồ còn 9 giây" in "".join(c.lines) and "đánh 9 trận chưa qua được ải 21-79" in c.lines[-2]


def test_doi_cua_link_danh_bon_tran_roi_moi_toi_doi_khac():
    one = clocks(fake(Play(["thua"] * 6), tries=6, link=4), {0: [63] * 4, 1: [90], 2: [90]})
    one.run()
    assert [col for _, [col] in one.played] == [0, 0, 0, 0, 1, 2]
    assert "trận 4: đội 1 (link)" in "".join(one.lines) and "trận 5: đội 2 (tatariwiki)" in "".join(one.lines)


def test_link_co_hai_doi_thi_danh_xen_ke_moi_doi_bon_tran(learned):
    climb.save(climb.LEARNED, {"21-79": {"thua": [{"0,0": arrange.FAMILY["rockwu"]}], "còn": {"0": [5, 5]}}})   # đã thua hai trận
    c = clocks(fake(Play(["thua"] * 7), tries=7, link=4), {0: [60] * 2, 4: [60] * 4, 1: [90]})
    c.linked = lambda stage: [("link", {"level": 300, "team": [["Rockwu", 3, 1, col]]}) for col in (1, 5)]
    c.run()
    assert [col for _, [col] in c.played] == [4, 4, 0, 4, 0, 4, 1]


# ---- tự xếp ----
def test_dua_mot_con_vao_o():
    team = {(0, 0): "a", (0, 1): "b"}
    assert guess.put(team, (0, 1), "a") == {(0, 1): "a", (0, 0): "b"}   # đang ở ô khác: đổi chỗ
    assert guess.put(team, (0, 1), "c") == {(0, 0): "a", (0, 1): "c"}   # chưa có trên bàn: thay con đang đứng
    assert guess.put(team, (2, 2), "a") == {(2, 2): "a", (0, 1): "b"}   # ô trống: dời tới
    assert guess.put(team, (2, 2), "c") == guess.put(team, (0, 0), "a") == team
    assert team == {(0, 0): "a", (0, 1): "b"}


def test_khong_qua_thi_tu_xep_doi_moi_khong_trung(monkeypatch):
    """Đội tự xếp luôn đủ 15 con khác nhau, không lặp lại đội đã đánh, chỉ dùng con người khác hay dùng."""
    rng, pets = random.Random(3), sorted(CARDS)[:20]
    c = climb.Climber(None, None, link=1)
    c.cards, c.log, c.stage = {f: CARDS[f] for f in pets}, lambda line: None, "21-79"
    found = [dict(zip(rng.sample(arrange.CELLS, 15), rng.sample(pets, 15))) for _ in range(6)]
    monkeypatch.setattr(formation, "chapter", lambda n: {"21-79": [climb.as_team(found[0])]})
    monkeypatch.setattr(formation, "others", lambda stage: [climb.as_team(goal) for goal in found[1:]])
    queue, made = c.choices("21-79"), []
    for _ in range(30):
        c.team = next(queue)
        made.append((c.team[0]["name"], c.team[1]))
        c.clock = [rng.choice([30, 40, 50, 70])] * 3
        c.remember("thua")
    own = [goal for name, goal in made if "tự xếp" in name]
    assert made[0][1] == found[0] and all(goal in [g for _, g in made] for goal in found) and len(own) > 10
    assert all(len(goal) == 15 == len(set(goal.values())) for goal in own)
    assert len({str(climb.plan_text(goal)) for _, goal in made}) == len({name for name, _ in made})   # mỗi đội một tên


def test_mo_lai_tool_thi_van_nho_cac_doi_tu_xep_da_danh(monkeypatch):
    c, wiki = climb.Climber(None, None, link=1), some_board(random.Random(6))
    old = guess.put(wiki, min(wiki), next(f for f in CARDS if f not in wiki.values()))
    c.cards, c.stage = CARDS, "21-79"
    c.learned = {"21-79": {"thua": [climb.plan_text(goal) for goal in (old, wiki)], "còn": {"0": [1], "1": [70]}}}
    monkeypatch.setattr(formation, "chapter", lambda n: {})
    monkeypatch.setattr(formation, "others", lambda stage: [climb.as_team(wiki)])
    team, goal, _ = next(c.choices("21-79"))
    assert goal == old and "đã đánh trước đây" in team["name"]


# ---- đoán đội dễ thắng (guess.py) ----
def test_doan_doi_giong_doi_tru_lau_thi_de_thang_hon():
    rng = random.Random(1)
    good, bad = some_board(rng), some_board(rng)
    think = guess.Guess([(good, [12, 14]), (bad, [70, 66])], [good, bad])
    near_good, near_bad = guess.put(good, min(good), max(CARDS)), guess.put(bad, min(bad), max(CARDS))
    mean, var = think.seconds([good, near_good, bad, near_bad])
    assert mean[0] < mean[1] < mean[3] and think.chances([good])[0] > think.chances([bad])[0]
    assert var[0] < var[1]   # đội đã đánh thì đoán chắc hơn
    assert guess.Guess([], [good]).chances([good])[0] > 0 and think.chances([]) == []


def test_hoc_ra_con_nao_nen_dung_cot_nao():
    """Giả sử game: cứ có con A đứng đầu cột 1 thì thua muộn hẳn 30 giây. Đánh vài trận là tool phải tự tìm ra."""
    rng, pets = random.Random(2), sorted(CARDS)[:18]
    cells = [(r, c) for r in range(3) for c in range(5)]
    star, rest = pets[0], pets[1:]
    teams = [dict(zip(cells, rng.sample(rest, 15))) for _ in range(12)]
    teams = [goal | {(0, 0): star} if i % 2 else goal for i, goal in enumerate(teams)]
    lasted = lambda goal: 20 if goal.get((0, 0)) == star else 50
    think = guess.Guess([(goal, [lasted(goal)]) for goal in teams], teams)
    for worst in teams[::2]:
        better = think.improve(worst, steps=6)
        assert lasted(better) == 20 and len(better) == 15 == len(set(better.values()))
        assert think.chances([better])[0] > think.chances([worst])[0]


def test_doi_khong_dat_con_vao_cho_chua_ai_dat():
    rng = random.Random(5)
    team = some_board(rng)
    think = guess.Guess([(team, [40])], [team])
    strange = guess.put(guess.put(team, min(team), max(CARDS)), max(team), min(CARDS))
    mean, _ = think.seconds([team, strange])
    assert mean[1] > mean[0]


def test_khong_bo_roi_doi_tot_nhat_du_thua_nhieu_lan(monkeypatch):
    """33-13: đội trụ lâu nhất vẫn dễ thắng nhất, thua mấy lần liền cũng phải được đánh lại chứ không nhường cho đội dở."""
    c, rng = climb.Climber(None, None, link=1), random.Random(8)
    good, bad = some_board(rng), some_board(rng)
    c.cards, c.stage = CARDS, "21-79"
    c.learned = {"21-79": {"thua": [climb.plan_text(goal) for goal in (good, bad)], "còn": {"0": [20] * 6, "1": [60]}}}
    monkeypatch.setattr(formation, "chapter", lambda n: {})
    monkeypatch.setattr(formation, "others", lambda stage: [climb.as_team(goal) for goal in (bad, good)])
    monkeypatch.setattr(guess.Guess, "improve", lambda self, goal: goal)
    assert next(c.choices("21-79"))[1] == good


def test_doi_khac_la_doi_vua_thang_roi_toi_tatariwiki(monkeypatch):
    c = climb.Climber(None, None)
    c.cards, rng = CARDS, random.Random(4)
    a, b, d, e, wiki = (some_board(rng) for _ in range(5))
    c.learned = {s: {"thắng": [climb.plan_text(goal)]} for s, goal in
                 [("21-1", e), ("21-2", a), ("21-3", b), ("21-4", b), ("21-5", d)]} | {"21-6": {"thua": [climb.plan_text(a)]}}
    monkeypatch.setattr(formation, "chapter", lambda n: {})
    monkeypatch.setattr(formation, "others", lambda stage: [climb.as_team(wiki)])
    assert [c.solve(team["team"])[0] for _, team in c.recent()] == [d, b, a]   # đội vừa thắng sau cùng đánh trước
    queue, c.stage, got = c.choices("21-6"), "21-6", []
    for _ in range(4):
        c.team, c.clock = next(queue), [50] * 3
        got.append(c.team[1])
        c.remember("thua")
    assert got == [d, b, a, wiki]


def test_mat_mang_thi_van_danh_bang_doi_da_biet(monkeypatch):
    def offline(_):
        raise OSError
    monkeypatch.setattr(formation, "chapter", offline)
    monkeypatch.setattr(formation, "others", offline)
    c, goal = climb.Climber(None, None, log=(lines := []).append), some_board(random.Random(5))
    c.cards, c.learned = CARDS, {"21-5": {"thắng": [climb.plan_text(goal)]}}
    assert next(c.choices("21-6"))[1] == goal and "kiểm tra mạng" in lines[0]


@pytest.mark.parametrize("seen, left", [
    ([120, 119, 117, 46, 44, 43, 43, 43, 45], 43),            # lúc chuyển cảnh đọc sai một lần
    ([120, 12, 117, 115, 50, 48, 46, 46, 46], 46),            # đầu trận đọc sót một chữ số
    ([19, 17, 15, 13, 10, 10, 58, 56, 54, 54, 54], 4),        # còn một chữ số thì đọc dính hình đồng hồ
    ([100, 98], 999), ([], 999)])
def test_biet_luc_thua_dong_ho_con_may_giay(seen, left):
    c = climb.Climber(None, None)
    c.clock = seen
    assert c.left() == left


def test_het_gio_o_ai_trum_thi_tinh_theo_mau_trum():
    """43-20 bản Trung: đội dọn sạch quái mà hết giờ, trùm còn 28% máu; đừng tưởng còn 0 giây là suýt thắng."""
    img = cv2.imread(str(REAL / "trung-trum-het-gio.png"))
    assert 0.25 < climb.boss_health(img) < 0.31 and climb.boss_health(np.zeros_like(img)) is None
    c = climb.Climber(None, None)
    c.clock, c.boss = [3, 0, 0, 0], 0.28
    assert c.timeout() and c.short() == 24
    c.clock = [50] * 3   # chết hết trước khi hết giờ mà trùm sắp chết thì cũng là suýt thắng
    assert not c.timeout() and c.short() == 24
    c.boss = 1.0         # trùm còn nguyên máu thì đội nào trụ được lâu hơn là khá hơn
    assert c.short() == 50
    c.boss = None
    assert c.short() == 50


def test_la_cay_mau_cam_khong_phai_thanh_mau_trum():
    """25-60 (29/12/2026): cảnh mùa thu đầy lá cam, tool ghi "trùm còn 10% máu" trong khi trùm còn nguyên."""
    img = np.full((1600, 900, 3), (110, 175, 215), np.uint8)
    cv2.rectangle(img, (410, 432), (489, 446), (20, 20, 25), -1)     # khung đen của thanh máu
    cv2.rectangle(img, (414, 435), (414 + 35, 444), (30, 80, 236), -1)
    for x, y, w, h in ((865, 902, 7, 10), (0, 840, 9, 10), (528, 300, 10, 11)):
        cv2.rectangle(img, (x, y), (x + w - 1, y + h - 1), (30, 80, 236), -1)
    assert climb.boss_health(img) == pytest.approx(0.5, abs=0.02)
    cv2.rectangle(img, (410, 432), (489, 446), (110, 175, 215), -1)
    assert climb.boss_health(img) is None
    assert climb.boss_health(picture(REAL / "viet-tran-trum.jpg")) == pytest.approx(0.98, abs=0.04)   # ảnh nén nên thanh ngắn đi một chút
    for path in REAL.glob("*.*"):   # màn nào không có trùm thì đừng thấy trùm
        if "-trum" not in path.name and (other := picture(path)).shape[:2] == (1600, 900):
            assert climb.boss_health(other) is None, path.name


def test_doi_thua_hoai_o_ai_trum_thi_nhuong_doi_khac(monkeypatch):
    """43-20 bản Trung: một đội thua 28 trận y như nhau, phải thử đội khác."""
    c, rng = climb.Climber(None, None, link=1), random.Random(8)
    same, other = some_board(rng), some_board(rng)
    c.cards, c.stage = CARDS, "21-80"
    c.learned = {"21-80": {"thua": [climb.plan_text(goal) for goal in (same, other)], "còn": {"0": [21] * 28, "1": [40]}}}
    monkeypatch.setattr(formation, "chapter", lambda n: {})
    monkeypatch.setattr(formation, "others", lambda stage: [climb.as_team(goal) for goal in (same, other)])
    assert next(c.choices("21-80"))[1] != same


def test_doi_lan_nao_cung_thua_y_nhu_nhau_thi_thoi():
    """51-70 bản Trung: một đội thua 11 trận đều lúc còn 18 giây; đội lúc cao lúc thấp thì vẫn đáng đánh lại."""
    assert guess.again([16] + [18] * 10) < 0.001 < 0.02 < guess.again([18, 18]) < guess.again([18, 42, 9])
    assert guess.again([12, 13]) > 0.2


def test_dang_danh_thi_doc_dong_ho(reader):
    c = climb.Climber(Taps(), reader)
    c.fight, c.seen, c.wait = "21-79", time.time(), lambda seconds: None
    c.unknown(real("dang-danh"))
    assert c.clock == [88]


@pytest.mark.parametrize("stage, line", [("21-79", "thua"), ("21-80", "THẮNG")])
def test_khong_kip_thay_man_ket_qua_thi_nhin_so_ai_ma_biet(stage, line):
    game = Play(["xếp", "thắng"])   # trận đầu xong là đã về lại màn xếp đội hình
    c = fake(game, rounds=2 if line == "THẮNG" else 1)

    def begin_fight():
        game.tap(*climb.FIGHT)
        c.begun, game.stage = time.time() - 30, stage
    c.begin_fight = begin_fight
    c.run()
    assert line in c.lines[0] and [s for s, _ in c.played] == ["21-79", stage]


def test_hoc_tu_lan_truoc():
    clocks(fake(Play(["thua", "thua"]), tries=2), {0: [70], 1: [20]}).run()
    c = clocks(fake(Play(["thua"] * 5), tries=5), {1: [37, 60], 2: [90], 3: [65, 66], 4: [80]})
    c.run()   # đội mới trước, rồi tới đội suýt thắng của lần chạy trước
    assert [col for _, [col] in c.played] == [2, 3, 4, 1, 1]


def test_thua_du_so_lan_thi_dung():
    c = fake(Play(["thua"] * 9), tries=3)
    c.run()
    assert len(c.played) == 3 and c.done == 0 and "đánh 3 trận chưa qua được ải 21-79" in c.lines[-2]


@pytest.mark.parametrize("bad, played", [([0], [1]), ([0, 1], [0])])
def test_doi_sap_mai_khong_khop_thi_doi_doi_khac(bad, played):
    """23-70: một đội sắp không được là tool dừng hẳn. Giờ thử đội khác, hai đội liền đều hỏng thì tự chữa."""
    c = fake(Play(["thắng"]), rounds=1)
    real_deploy, c.learn = c.deploy, lambda: c.cards.update(CARDS) or bad.clear()   # ghi nhớ lại thẻ thì sắp được
    bad, c.leave_page = list(bad), c.again   # game giả không có màn nào để thoát ra
    c.deploy = lambda goal: next(iter(goal))[1] not in bad and real_deploy(goal)
    c.run()
    assert [cols for _, cols in c.played] == [[col] for col in played]
    assert "đổi đội khác" in c.lines[0] and "đủ số ải" in c.lines[-2]
    assert any("Đã chạy lại được nhờ ghi nhớ lại thẻ thú" in t for t in c.lines) == (len(played) > 1 or played == [0]), c.lines


def test_tran_tu_bat_dau_khi_chua_xep_xong_thi_van_di_tiep():
    game = Play(["thắng"])
    c = fake(game, rounds=1)
    real_deploy, first = c.deploy, [1]

    def deploy(goal):
        if first:
            first.clear()
            game.img = "thắng"   # ai đó đã bấm Chiến Đấu và trận xong rồi
            raise arrange.Gone
        return real_deploy(goal)
    c.deploy = deploy
    c.run()
    assert c.played == [("21-80", [0])] and c.done == 1


def test_so_ai_doc_nham_thoang_qua_thi_khong_xep():
    c = fake(Play(["thắng"] * 2, "21-74"), rounds=2)
    wrong = iter(["21-74"] * 2 + ["21-1"] * 9)   # chữ đang chạy hiệu ứng, 21-75 đọc ra 21-1
    c.hand.stage = lambda img: next(wrong, c.device.stage)
    c.run()
    assert [stage for stage, _ in c.played] == ["21-74", "21-75"]


def test_ket_o_man_la_thi_thu_cach_nhe_roi_moi_tat_game_mo_lai(clock):
    game = Stuck()
    c = climb.Climber(game, game, log=(lines := []).append)
    c.wait, c.where = clock.sleep, lambda img: game.at if game.at == "nhà" else None
    c.rally = type("", (), {"turn": lambda self, img: c.stop(), "mini": lambda self, img: None, "guard": lambda self, seconds: c.wait(4), "total": lambda self: "xin vào 0 tổng tiến công"})()
    begin = clock.t
    c.run()
    assert set(game.taps) - {climb.HOME} == {learn.BLANK, learn.EDGE} and game.closed == game.opened == 1, (game.taps, lines)
    assert "tự gỡ 1 chỗ kẹt" in lines[-1] and clock.t - begin < 60 + learn.LOADING


def test_nut_quen_ma_bam_mai_khong_an_thi_tim_loi_khac(clock):
    """Màn Thất Bại mà nút Thử Lại đổi chỗ: bấm chục lần không ăn thì tìm nút khác, lần sau nhớ luôn."""
    game = Stuck("thua", {"thua": ([Word("Thất Bại", 450, 380), Word("Thống Kê Trận", 450, 500), Word("Đóng", 450, 1300)], {(450, 1300): "nhà"})})
    c = climb.Climber(game, game, log=(lines := []).append)
    c.wait, c.where = clock.sleep, lambda img: game.at
    c.rally = type("", (), {"turn": lambda self, img: c.stop(), "mini": lambda self, img: None, "guard": lambda self, seconds: c.wait(4), "total": lambda self: "xin vào 0 tổng tiến công"})()
    c.run()
    assert game.at == "nhà" and game.taps[:21] == [climb.RETRY] * 20 + [(450, 1300)], (game.taps, lines)


def test_mo_lai_game_thi_man_tung_ket_lai_la_man_quen():
    """Kẹt ở màn chính, tắt game mở lại rồi thì phải bấm như thường, không được tìm lối khác mãi."""
    c = climb.Climber(type("", (), {"close": lambda self, package: None})(), None)
    c.wait, c.where, c.last = lambda seconds: None, lambda img: "nhà", "nhà"
    c.leave_page()
    assert c.known(None) is None
    c.escape.naps = 1   # tìm hết lối, nghỉ một lúc rồi: làm lại như thường
    assert c.known(None) == "nhà" and c.odd is None
    c.leave_page()
    c.reopen()
    assert c.known(None) == "nhà"


def test_chay_vong_vong_khong_danh_duoc_tran_nao_thi_tu_chua(clock, monkeypatch):
    """Màn nào cũng quen, bấm cũng ăn, mà cứ quay vòng: mười phút không đánh được trận nào thì chữa, chữa mãi không được mới dừng."""
    monkeypatch.setattr(learn, "NAPS", learn.NAPS[:12])
    game = Stuck("màn chính")
    c = climb.Climber(game, game, log=(lines := []).append)
    c.wait, c.where = clock.sleep, lambda img: game.at
    c.go = lambda at, rest=1.2: (setattr(game, "at", "bản đồ" if game.at == "màn chính" else "màn chính"), clock.sleep(5))
    begin = clock.t
    c.run()
    assert "mãi không đánh được trận nào" in lines[0] and "nhìn lại từ đầu" in lines[0] and game.closed > 1, lines[:3]
    assert "Dừng: mãi không đánh được trận nào." in lines[-2] and clock.t - begin > 2 * 3600


@pytest.mark.parametrize("fault, cure", [(ValueError("hỏng"), "nhìn lại từ đầu"), (learn.Trouble("không đọc được số ải."), "nhìn lại từ đầu")])
def test_loi_giua_chung_thi_tu_chua_roi_danh_tiep(fault, cure):
    c, left = fake(Play(["thắng"] * 2), rounds=2), [1]
    solve = c.solve

    def broken(team):
        if left:
            left.clear()
            raise fault
        return solve(team)
    c.solve = broken
    c.run()
    assert c.done == 2 and any(f"Đã chạy lại được nhờ {cure}" in t for t in c.lines) and "tự gỡ 1 chỗ kẹt" in c.lines[-1], c.lines


def test_tai_khoan_mo_o_may_khac(reader):
    """Bạn mở game trên điện thoại: vừa bấm Bắt đầu thì đăng nhập lại ở đây, đang chạy thì dừng nhường."""
    img = cv2.imread(str(REAL / "may-khac.jpg"))
    c = climb.Climber(Taps(img), reader, log=(lines := []).append)
    c.wait, c.seen = lambda seconds: None, time.time()
    for n in (1, 2, 3):   # bảng tắt chậm hoặc game bỏ sót cú bấm thì bấm lại
        c.step(img)
        assert c.device.at == [climb.RESTART] * n and "đăng nhập lại" in lines[-1]
    with pytest.raises(climb.Stop, match="máy khác"):
        c.step(img)
    c = climb.Climber(Taps(img), reader, log=[].append)
    c.wait, c.seen = lambda seconds: None, time.time()
    c.step(real("man-chinh"))
    with pytest.raises(climb.Stop, match="máy khác"):
        c.step(img)
    assert c.device.at == [climb.HOME]


def test_bam_dung_la_dung_ngay():
    c = climb.Climber(Taps(), None, log=(lines := []).append)
    c.stop()
    c.run()
    assert lines == ["Đã dừng.", "Lần này qua được 0 ải."]


@pytest.mark.parametrize("counts, taps, known", [([0], 0, True), ([15, 0], 25, True), ([15, 3, 0], 50, True), ([15] * 3, 75, False)])
def test_ghi_nho_the_thi_don_ban_truoc_ban_trong_roi_thi_thoi(monkeypatch, counts, taps, known):
    device, sent = Taps(), []
    device.shell = sent.extend
    hand = arrange.Arranger(device, None)
    monkeypatch.setattr(hand, "count", lambda img, left=iter(counts): next(left))
    monkeypatch.setattr(hand, "scan", lambda elements: CARDS)
    assert hand.learn() == CARDS and sum("tap" in s for s in sent) == taps and hand.last == ({} if known else None)


def test_khong_ghi_nho_the_khi_game_dang_o_man_khac(reader):
    """Từng ghi nhớ ngay lúc màn Chiến Thắng hiện ra và xóa sạch trí nhớ cũ."""
    device, sent = Taps(real("thang")), []
    device.shell = sent.append
    with pytest.raises(arrange.Gone):
        arrange.Arranger(device, reader).learn()
    assert not sent


def test_it_hon_15_con_thi_bam_xac_nhan_roi_cho_vao_tran(reader):
    """24-2: máy ì, màn xếp đội hình còn nằm đó vài nhịp sau khi xác nhận; đừng xếp lại hay bấm thêm."""
    c = climb.Climber(Taps(), reader)
    ask, setup, fight = real("it-thu"), real("22-5"), np.zeros((1600, 900, 3), np.uint8)
    c.device.screenshot = iter([ask, setup, setup, fight]).__next__
    c.wait = lambda seconds: None
    c.begin_fight()
    (first, (x, y)) = c.device.at
    assert first == climb.FIGHT and 560 < x < 760 and 890 < y < 970


@pytest.mark.parametrize("times, done", [(3, 1), (99, 1), (4000, 0)])   # 30/12: đứng hình cả tiếng vẫn đánh tiếp, chừng một ngày mới dừng
@pytest.mark.parametrize("fault", [DeviceError, MemoryError, lambda text: RuntimeError(f"{text} Failed to allocate memory for requested buffer")])
def test_gia_lap_dung_hinh_hay_het_bo_nho_thi_thu_lai(fault, times, done):
    game = Play(["thắng"])
    c, left = fake(game, rounds=1), [times]

    def screenshot():
        left[0] -= 1
        if left[0] >= 0:
            raise fault("Giả lập không phản hồi.")
        return game.img
    game.screenshot = game.front = screenshot   # đứng hình thì hỏi gì cũng không trả lời
    c.run()
    assert c.done == done and (done or "Giả lập không phản hồi" in c.lines[-2])


@pytest.mark.parametrize("text, press", [("Nhận", True), ("Tiếp Tục", True), ("Mở Thêm", False), ("Mở Tiếp", False), ("Nâng Cấp", False)])
def test_man_la_thi_khong_mo_hop_hay_nang_cap(text, press):
    """Người dùng dặn để dành hộp và pin, tool chỉ vượt ải."""
    img = np.zeros((1600, 900, 3), np.uint8)
    img[1350:1450, 300:600] = (40, 200, 90)
    words = type("", (), {"read": lambda self, img: [Word(text, 450, 1400)], "line": lambda self, img: ("", 0)})()
    c = climb.Climber(Taps(img), words, log=[].append)
    c.wait, c.seen = lambda seconds: None, time.time() - 20
    c.unknown(img)
    assert c.device.at == [(450, 1400) if press else learn.BLANK]


def test_game_bi_tat_thi_tu_mo_lai(reader):
    c = climb.Climber(Taps(np.zeros((900, 1600, 3), np.uint8)), reader, log=(lines := []).append)   # màn hình ngang của giả lập
    c.wait, c.seen = lambda seconds: None, time.time()
    c.device.front, c.device.open = lambda: "com.android.launcher3", c.device.at.append
    c.step(c.device.img)
    c.step(c.device.img)   # đang chờ game mở, chưa mở lần nữa
    assert c.device.at == [climb.GAME] and lines == ["Game chưa mở, tool tự mở."]


@pytest.mark.parametrize("name, button", [("thang", climb.NEXT), ("thua", climb.RETRY), ("ban-do", climb.MAP),
                                          ("man-chinh", climb.HOME), ("mo-rong", learn.FOLD), ("mo-khoa", climb.CLOSE)])
def test_mo_tool_giua_chung_thi_tu_di_tiep(name, button, reader):
    c = climb.Climber(Taps(real(name)), reader)
    c.wait, c.seen, c.cross = lambda seconds: None, time.time() - 20, time.time() - 3
    c.step(real(name))
    assert c.device.at == [button]
