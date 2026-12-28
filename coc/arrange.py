"""Đọc và sắp bàn 5x5 ở màn xếp đội hình. Tọa độ theo màn hình dọc 900x1600."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import cv2

from . import faces, formation
from .ban import MARK, keys
from .vision import plain

COLS, FEET = [268, 357, 446, 535, 632], [490, 585, 672, 756, 855]   # chân thú ở từng cột, từng hàng
CELLS = [(r, c) for r in range(5) for c in range(5)]
BOARD, CARDS = (340, 900, 170, 740), (975, 1325)
ELEMENTS = [(200, 2), (300, 3), (400, 4), (500, 6), (600, 5)]   # x của nút lọc hệ, mã hệ trong vai-thu.json
MEMORY = formation.HERE / f"nho-the{MARK}.json"
DRAG, REST = 100, "sleep 0.05"   # kéo một con mất ít nhất 100 ms, nghỉ một nhịp rồi kéo con khác (đã đo trên game thật)
TO_START, TO_END = "input swipe 130 1150 830 1150", "input swipe 830 1150 130 1150"   # cuộn danh sách thẻ
GAPS = (166, 101)   # khe trống đầu tiên giữa hai thẻ khi danh sách đứng ở đầu, ở cuối; các khe cách nhau 148,5 điểm
FORMS = json.loads((formation.HERE / "dong-thu.json").read_text("utf-8"))   # dòng thú: các dạng tiến hóa
ROLE = json.loads((formation.HERE / "vai-thu.json").read_text("utf-8"))     # dòng thú: [mã hệ, vai trò]
FAMILY = {name: f for f, names in FORMS.items() for name in names}
FAMILY |= {"cheerlet-glitter": FAMILY["cheerlet"], "firefox": FAMILY["flametail"]}   # tên khác của cùng một con


class Gone(Exception):
    """Game không còn ở màn xếp đội hình."""


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def near(value, marks):
    return min(range(5), key=lambda i: abs(marks[i] - value))


def names_of(element):
    """Tên các hình của mọi thú thuộc một hệ, theo thứ tự nút lọc."""
    return {n for n, f in FAMILY.items() if ROLE[f][0] == ELEMENTS[element][1]}


def read_board(img, only):
    """{(hàng, cột): dòng thú}, đếm từ 0. only là tên các hình cần tìm."""
    y1, y2, x1, x2 = BOARD
    out = {}
    for name, x, y, _ in faces.find(img[y1:y2, x1:x2], only, 1.5):
        out.setdefault((near(y + y1, FEET), near(x + x1, COLS)), FAMILY[name])
    return out


def read_cards(img, only):
    """{dòng thú: (x, y, tên hình)} của các thẻ thấy trọn trong danh sách."""
    y1, y2 = CARDS
    out = {}
    for name, x, y, _ in faces.find(img[y1:y2], only, 2):
        if 70 < x < 830:
            out.setdefault(FAMILY[name], (x, 1070 if y < 245 else 1235, name))
    return out


def at_edge(img, side):
    """Danh sách thẻ có đang đứng đúng ở đầu (0) hay ở cuối (1) không."""
    dark = (cv2.cvtColor(img[1000:1140], cv2.COLOR_BGR2GRAY) < 70).mean(0)   # phần điểm tối của từng cột ảnh
    if any(dark[x - 3:x + 4].max() > 0.1 for x in (int(GAPS[side] + 148.5 * i) for i in range(5))):
        return False
    return bool(dark[22:33].max() > 0.6 if side == 0 else dark[842:873].max() < 0.1)   # viền thẻ đầu, khoảng trống sau thẻ cuối


def looks(families, cards):
    """Các hình để nhận mặt những dòng thú này: hình đã thấy trên thẻ và hình mặc trang phục."""
    return {cards[f][4] for f in families} | {n for f in families for n in FORMS[f] if "-non-" in n}


def families(team):
    """Dòng thú của từng con trong đội hình trên trang."""
    return [FAMILY.get(slug(name), slug(name)) for name, *_ in team]


def solve(team, cards):
    """Đổi đội hình trên trang thành {ô: dòng thú} bằng thú mình có. Kèm [(con thiếu, con thay)]."""
    want = {(r - 1, c - 1): (name, f) for (name, _, r, c), f in zip(team, families(team))}
    goal, swaps = {}, []
    for cell, (_, f) in want.items():
        if f in cards and f not in goal.values():
            goal[cell] = f
    for cell, (name, f) in want.items():
        if cell in goal:
            continue
        spare = [g for g in cards if g not in goal.values()]
        same = [g for g in spare if ROLE[g][1] == ROLE.get(f, [0, 0])[1]] or spare
        if same:   # thẻ xếp từ mạnh tới yếu, lấy con mạnh nhất cùng vai trò
            goal[cell] = min(same, key=lambda g: cards[g][1:3])
            swaps.append((name.capitalize(), cards[goal[cell]][4].capitalize()))
    return goal, swaps


class Arranger:
    def __init__(self, device, reader, check=lambda: None):
        self.device, self.reader, self.check = device, reader, check
        self.last = None   # bàn đang có theo trí nhớ, None là không biết
        self.unsure = []   # các con đã đặt nhưng không nhận ra mặt
        self.drag = DRAG   # tự học: đặt hụt là máy đang ì, kéo và chờ lâu hơn; đặt trúng thì nhanh dần lên
        self.fixed = 0     # số con phải kéo lại ở lần sắp vừa rồi
        self.fresh = False   # danh sách thẻ đang đứng ở đầu, khỏi cuộn
        self.busy = set()    # các ô đang có thú, để biết ghé qua ô nào được

    # ---- nhìn ----
    def stage(self, img):
        """Số ải như "21-73", None nếu không có hai cách đọc giống nhau. Số ngắn như 44-1 có khi bị đọc sót còn 4-1."""
        read = []
        for y1, y2, x1, x2 in ((22, 75, 320, 460), (25, 72, 330, 450), (28, 70, 330, 455)):
            text = self.reader.line(cv2.resize(img[y1:y2, x1:x2], None, fx=2, fy=2))[0].replace(" ", "")
            if text in read:
                return text if re.fullmatch(r"\d+-\d+", text) else None
            read.append(text)
        return None

    def count(self, img):
        """Số thú đã triển khai, None nếu không phải màn xếp đội hình."""
        text = self.reader.line(img[928:974, 80:420])[0]
        m = re.search(r"(\d+)\s*/\s*\d+", text)
        return int(m[1]) if m and any(k in plain(text) for k in ("trien", *keys("trien_khai"))) else None

    def wrong(self, img, goal, cards):
        """({ô: dòng thú} chưa đúng, bàn đọc được)."""
        board = read_board(img, looks(goal.values(), cards))
        bad = {c: f for c, f in goal.items() if board.get(c) != f}
        self.unsure = []
        if 0 < len(bad) <= 2 and not any(c in board or f in board.values() for c, f in bad.items()) \
                and self.count(img) == len(goal):
            # Đủ số thú mà có ô không nhận ra mặt: soi lại bằng mọi con đang có. Ra con khác là sắp sai,
            # không ra con nào là thú mặc trang phục khác hình trên trang.
            board |= {c: f for c, f in read_board(img, looks(cards, cards)).items() if c in bad}
            self.unsure = [f for c, f in bad.items() if c not in board]
            bad = {c: f for c, f in bad.items() if c in board and board[c] != f}
        return bad, board

    def look(self, img, cards):
        """Nhìn bàn đang có để khỏi xếp lại từ đầu. Có con không nhận ra thì coi như không biết."""
        board = read_board(img, looks(cards, cards))
        self.last = board if len(board) == self.count(img) else None

    # ---- làm ----
    def at(self, cell):
        return COLS[cell[1]], FEET[cell[0]] - 30

    def do(self, chunks):
        for steps in chunks:
            self.check()
            if steps:
                self.device.shell(steps)

    def tap_cells(self, cells):
        return [f"input tap {x} {y}" for x, y in map(self.at, cells)]

    def rest(self, seconds):
        return f"sleep {seconds * self.drag / DRAG:.2f}"

    def page(self, element, side):
        """Mở trang đầu (0) hoặc cuối (1) của danh sách thú một hệ. Vuốt hai lần vì game đang giật thì sót một lần.
        Máy ì thì vuốt chậm lại: vuốt nhanh hơn một khung hình là game không thấy."""
        fling = f"{(TO_START, TO_END)[side]} {self.drag - 10}"
        return [f"input tap {ELEMENTS[element][0]} 1388", "sleep 0.12", fling, "sleep 0.1", fling, self.rest(0.35)]

    def still(self, seconds=4):
        """Ảnh chụp khi danh sách thẻ đã đứng yên. Chụp lúc còn đang cuộn là nhớ sai chỗ và sót con."""
        end, before = time.time() + seconds, None
        while True:
            time.sleep(0.2)
            img = self.device.screenshot()
            cards = img[CARDS[0]:CARDS[1]:4, ::4]
            if time.time() > end or before is not None and cv2.absdiff(cards, before).mean() < 1.5:
                return img
            before = cards

    def open_page(self, element, side):
        """Mở trang thẻ và nhìn cho chắc là danh sách đã tới đầu hay cuối, chưa tới thì vuốt lại chậm hơn. Trả về ảnh."""
        for _ in range(5):
            self.do([self.page(element, side)])
            img = self.still()
            if self.count(img) is None:
                raise Gone
            if at_edge(img, side):
                break
            self.drag = min(300, self.drag + 50)
        return img

    def same(self, cards):
        """Trang thẻ đầu tiên có còn như đã nhớ không. Khác nhiều là đã đổi acc hoặc thẻ đã đổi thứ tự."""
        seen = read_cards(self.open_page(0, 0), names_of(0))
        kept = [f for f, (x, y, _) in seen.items() if f in cards
                and cards[f][:2] == [0, 0] and abs(cards[f][2] - x) < 40 and cards[f][3] == y]
        return len(kept) >= 0.7 * len(seen)

    def learn(self):
        """Ghi nhớ mọi thẻ thú, để lần sau kéo thẳng không cần tìm."""
        self.last = None
        for _ in range(3):   # dọn bàn trước, vì thẻ đang dùng bị tối đi, khó nhận mặt
            count = self.count(self.device.screenshot())
            if count is None:
                raise Gone
            if not count:
                self.last = {}
                break
            self.do([self.tap_cells(CELLS) + ["sleep 1"]])
        return self.scan(range(5))

    def scan(self, elements):
        """{dòng thú: [hệ, trang, x, y, tên hình]} trong danh sách thẻ của các hệ."""
        shots = [(e, side, self.open_page(e, side)) for e in elements for side in (0, 1)]
        self.fresh = False
        with ThreadPoolExecutor(3) as pool:
            pages = list(pool.map(lambda s: read_cards(s[2], names_of(s[0])), shots))
        cards = {}
        for (e, side, _), seen in zip(shots, pages):
            for f, (x, y, name) in seen.items():
                cards.setdefault(f, [e, side, x, y, name])
        return cards

    def arrange(self, goal, cards):
        self.busy = set()
        chunks = self.plan(self.last, goal, cards) if self.last is not None else \
            [self.tap_cells(CELLS) + [self.rest(0.6)], *(a + b for a, b in self.place(goal, cards))]
        self.last = None   # dừng giữa chừng thì không còn biết bàn ra sao
        self.do(chunks)
        self.last = dict(goal)

    def plan(self, board, goal, cards):
        """Các bước đi từ bàn đang nhớ tới goal, tính sẵn, không cần nhìn màn hình."""
        extra = [c for c, f in board.items() if f not in goal.values()]
        board = {c: f for c, f in board.items() if c not in extra}
        first = self.tap_cells(extra) + (["sleep 0.15"] if extra else []) + self.shift(board, goal)
        self.busy = {*board}
        return [first, *(a + b for a, b in self.place({c: f for c, f in goal.items() if f not in board.values()}, cards))]

    def shift(self, board, goal):
        """Dời các con đang ở trên bàn về đúng ô; sửa luôn board."""
        steps = []
        for cell, f in goal.items():
            src = next((c for c, g in board.items() if g == f), None)
            if src is None or src == cell:
                continue
            (x1, y1), (x2, y2) = self.at(src), self.at(cell)
            steps += [f"input swipe {x1} {y1} {x2} {y2} {self.drag}", REST]
            other = board.pop(cell, None)   # kéo vào ô có con khác thì hai con đổi chỗ
            del board[src]
            board[cell] = f
            if other:
                board[src] = other
        return steps

    def pages(self, goal, cards):
        """[((trang, hệ), {ô: dòng thú})]. Trang đầu của mọi hệ trước, vì đổi hệ thì danh sách vẫn đứng yên chỗ cũ,
        khỏi cuộn lại."""
        out = {}
        for cell, f in goal.items():
            out.setdefault((cards[f][1], cards[f][0]), {})[cell] = f
        return sorted(out.items())

    def pull(self, x1, y1, x2, y2, free=()):
        """Kéo một thẻ vào ô. Đường kéo gần nằm ngang thì game tưởng là cuộn danh sách, nên kéo thẳng lên trước rồi mới rẽ.
        LDPlayer 9 không có lệnh để rẽ: thả xuống một ô trống trong free, rồi kéo từ ô đó sang."""
        def steep(p):
            return abs(p[1] - y1) > 0.75 * abs(p[0] - x1)

        def swipe(a, b):
            return [f"input swipe {a[0]} {a[1]} {b[0]} {b[1]} {self.drag}", REST]
        start, end = (x1, y1), (x2, y2)
        if steep(end):
            return swipe(start, end)
        if not getattr(self.device, "bends", True):
            stop = min(filter(steep, map(self.at, free)), key=lambda p: abs(p[0] - x2) + abs(p[1] - y2), default=None)
            return swipe(start, stop) + [self.rest(0.15)] + swipe(stop, end) if stop else swipe(start, end)
        path = ("DOWN", x1, y1), ("MOVE", x1, y2 + 60), ("MOVE", x1, y2), ("MOVE", (x1 + x2) // 2, y2), ("MOVE", x2, y2), ("UP", x2, y2)
        return [step for do, x, y in path for step in (f"input motionevent {do} {x} {y}", self.rest(0.02))]

    def drags(self, goal, spots):
        """Các bước kéo thẻ vào ô. spots là chỗ của từng thẻ."""
        steps = []
        for cell, f in goal.items():
            steps += self.pull(*spots[f][:2], *self.at(cell), [c for c in CELLS if c not in self.busy and c != cell])
            self.busy.add(cell)
        return steps

    def place(self, goal, cards):
        """[(các bước mở trang thẻ, các bước kéo thẻ trong trang đó vào ô)]."""
        out = []
        for (side, element), part in self.pages(goal, cards):
            ready = side == 0 and self.fresh
            out.append(([f"input tap {ELEMENTS[element][0]} 1388", self.rest(0.25)] if ready else self.page(element, side),
                        self.drags(part, {f: cards[f][2:4] for f in part.values()})))
            self.fresh = side == 0
        return out

    def fix(self, goal, cards):
        """So bàn với goal, kéo lại con bị rớt. Trả về số con còn lệch."""
        self.fixed = 0
        for turn in range(3):
            for look in range(4):
                time.sleep(0.5)
                img = self.device.screenshot()
                count = self.count(img)
                if count is None:
                    raise Gone
                bad, board = self.wrong(img, goal, cards)
                # Đủ số thú mà có ô chưa thấy con nào: game đang vẽ dở, con vừa đặt còn nhún. Nhìn lại đã, đừng kéo vội.
                blank = count == len(goal) and all(c not in board and f not in board.values() for c, f in bad.items())
                if not (self.unsure and look == 0 and turn == 0 or bad and blank):
                    break
            self.drag = min(300, self.drag + 100) if bad else max(DRAG, self.drag - 20)
            if not bad or turn == 2:
                return len(bad)
            self.fixed += len(bad)
            # Ô nào không thấy đúng thú thì bỏ con đang đứng đó, rồi nhìn tận mắt thẻ nằm đâu mới kéo.
            self.fresh = False
            self.do([self.tap_cells([c for c in CELLS if c not in board]) + ["sleep 0.3"] + self.shift(board, goal)])
            self.busy = {*board}
            for (side, element), part in self.pages({c: f for c, f in goal.items() if f not in board.values()}, cards):
                img = self.open_page(element, side)
                spots = read_cards(img, looks(part.values(), cards))
                if at_edge(img, side):   # thẻ nằm chỗ khác chỗ đã nhớ thì nhớ lại
                    cards.update({f: [element, side, *at] for f, at in spots.items()})
                self.do([self.drags({c: f for c, f in part.items() if f in spots}, spots)])
                if any(f not in spots for f in part.values()):   # thẻ đã sang trang khác: tìm lại, lượt sau kéo
                    cards.update(self.scan([element]))
