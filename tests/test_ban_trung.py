"""Bản Trung: cùng mã với bản Việt, chỉ khác chữ, tên gói và tệp trí nhớ. Chạy ải thử bằng màn thật, các tool khác bằng chữ tự vẽ."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent.parent
CODE = r'''
import sys
sys.argv = ["app.py", "--trung"]
import app
import cv2, numpy as np, pytest
from PIL import Image, ImageDraw, ImageFont
from coc import arrange, ban, climb, codex, engine, fish
from coc.tools import TOOLS
from coc.vision import Reader, Word, find, plain

W = lambda *t: [Word(x, 100, 100 * i) for i, x in enumerate(t)]
assert climb.GAME == fish.GAME == "com.lilithgame.pgame.android.cn"
assert {p.name for p in (arrange.MEMORY, climb.LEARNED, app.LOG)} == {"nho-the-trung.json", "da-hoc-trung.json", "nhat-ky-trung.txt"}
import tempfile, pathlib; box = tempfile.TemporaryDirectory(); app.LOG = pathlib.Path(box.name) / "nhat-ky.txt"   # đừng ghi vào nhật ký thật
assert find(W("请点击任意位置继续"), "Chạm điểm bất kì để tiếp tục")
assert find(W("开始"), "Bắt Đầu|Start") and not find(W("开始时间"), "Bắt Đầu|Start")
assert find(W("Tiến Lên"), "Tiến Lên")
assert engine.is_money("购买") and engine.is_money("¥6") and not engine.is_money("领取")
assert fish.record("个人新纪录") == "cá nhân" and codex.name_of("奖励") is None

# chữ Hán vẽ ra ảnh, máy đọc rồi luật của kịch bản phải khớp đúng
font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 44)
def draw(*rows, button=None):
    im = Image.new("RGB", (900, 1600), "white"); d = ImageDraw.Draw(im)
    if button:
        d.rectangle((250, 1150, 650, 1250), fill=(60, 200, 40)); d.text((450, 1200), button, "white", font, anchor="mm")
    for y, t in rows:
        d.text((450, y), t, "black", font, anchor="mm")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
reader = Reader()
rules = engine.load("kich-ban/co-vat.json")["rules"]
for rows, name in (([(300, "神器冒险"), (900, "收藏"), (1200, "开始")], "Bắt đầu lượt"), ([(300, "冒险阶段 12"), (1200, "前进")], "Đi tiếp"),
                   ([(300, "撤退"), (800, "胜率 80%")], "Gặp Zobo"), ([(300, "总收益"), (1200, "接受")], "Kết thúc lượt")):
    words = reader.read(draw(*rows))
    assert engine.match(rules, words)["name"] == name, (name, words)
for text, ok in (("继续", True), ("购买", False)):
    img = draw(button=text)
    assert bool(engine.green_button(img, reader.read(img))) == ok, text

# thanh nút dưới của màn Pinball, cắt từ ảnh thật (điện thoại, 27/12/2026)
words = reader.read(cv2.imread("tests/anh-that/trung-thanh-duoi.png"))
assert find(words, "Chiến Đấu").x < 200 and find(words, "Trại|Camp").x > 950

# các màn thật của Chạy ải, chụp trên MuMu 27/12/2026
from coc.climb import Climber
class May:
    pass
nhin = Climber(May(), reader, print)
for name, where in (("chinh", "màn chính"), ("ban-do", "bản đồ"), ("xep", "xếp"), ("thang", "thắng"), ("thua", "thua"), ("danh", None)):
    assert nhin.where(cv2.imread(f"tests/anh-that/trung-{name}.png")) == where, name
xep = cv2.imread("tests/anh-that/trung-xep.png")
assert nhin.hand.stage(xep) == "40-23" and nhin.hand.count(xep) == 15 and nhin.read_level(xep) == 1089
assert len(arrange.read_board(xep, set(arrange.FAMILY))) == 15

assert find(reader.read(cv2.imread("tests/anh-that/trung-hoi-thieu.png")[850:1000]), "Xác Nhận")

# tool chưa đối chiếu với game thật thì không được bấm
assert ban.CHECKED == ["Chạy ải", "Tổng tiến công", "Câu cá"]
for tool in TOOLS:
    if tool.name in ban.CHECKED:
        continue
    v = {k: n for k, _, n, *_ in tool.numbers} | {k: False for k, *_ in tool.switches}
    with pytest.raises(ValueError, match="bản Trung còn khóa"):
        tool.make(None, None, print, v)
watch = {k: n for k, _, n, *_ in TOOLS[0].numbers} | {"watch": True, "protect": True}
assert not TOOLS[0].make(None, None, print, watch).live

# hai giả lập cùng mở, máy nào cũng cài game Trung: lấy MuMu, vì trên LDPlayer game Trung bị sập. Đang mở game rồi thì máy nào cũng được
D = app.Device
D._run = lambda self, *a: f"package:{ban.OTHER}\npackage:{ban.GAME}\n".encode()
fit = lambda front: (setattr(D, "front", lambda self: front), [D(s, "adb").fit() for s in ("127.0.0.1:16384", "emulator-5554")])[1]
assert ban.OTHER == "com.farlightgames.pgame.gp.vn" and [fit(f) for f in ("com.android.launcher3", ban.GAME, ban.OTHER)] == [[1, 0], [2, 2], [0, 0]]

# tự học: màn chữ Trung chưa gặp bao giờ thì tự thoát được, nhớ vào sổ riêng, lần sau làm ngay; không bấm nút mua, nút thoát game
import tempfile
from pathlib import Path
from coc import learn
assert learn.BOOK.name == "kinh-nghiem-trung.json" and learn.STUCK.name == "man-la-trung.png" and learn.ERRORS.name == "loi-trung.txt"
assert Climber(May(), reader, print).escape.reopen is None   # tắt game mở lại là phải gõ mật khẩu
learn.BOOK, learn.STUCK = (Path(tempfile.mkdtemp()) / f for f in ("so.json", "man.png"))
class Man:
    def __init__(self, img, way_out):
        self.img, self.way_out, self.t, self.taps, self.lines = img, way_out, 1000.0, [], []
        self.device, self.reader, self.log = self, reader, self.lines.append
        self.escape = learn.Escape(self, None, lambda: self.t)
    def screenshot(self): return self.img
    def go(self, at): self.taps.append(at); self.t += 1.2
    def play(self):
        begin = self.t
        while not any(abs(x - self.way_out[0]) < 60 and abs(y - self.way_out[1]) < 40 for x, y in self.taps) and self.t - begin < 300:
            self.escape.turn(self.img, begin); self.t = max(self.t + 0.7, self.escape.rest)
        self.escape.home()
        return self.t - begin
for rows, button, out in (([(300, "活动公告"), (700, "新的赛季已经开始"), (1400, "关闭")], None, (450, 1400)),
                          ([(300, "温馨提示"), (800, "是否退出游戏"), (1400, "取消")], "确定", (450, 1400)),
                          ([(300, "超值礼包"), (800, "限时特惠 ¥6"), (1400, "返回")], "购买", (450, 1400)),
                          ([(300, "恭喜获得"), (800, "通关奖励")], "领取", (450, 1200))):
    first = Man(draw(*rows, button=button), out); slow = first.play()
    again = Man(draw(*rows, button=button), out); quick = again.play()   # mở lại tool thì sổ vẫn còn
    assert first.taps == again.taps == [first.taps[0]] and quick < 6 < slow < 15, (rows, first.taps, again.taps, slow, quick)
    assert "Lần sau gặp là tool làm ngay" in first.lines[-1] and again.lines[0].startswith("Gặp lại màn"), (first.lines, again.lines)
assert len(learn.Book().pages) == 4

# mở lên là đứng sẵn ở tool chạy được
D.list = staticmethod(lambda adb=None: [])
w = app.App(); w.update()
assert w.tool.name == "Chạy ải" and w.title() == "COC Tool - bản Trung"
w.destroy()
print("XONG")
'''


def test_ban_trung():
    env = {k: v for k, v in os.environ.items() if k != "COC_BAN"} | {"PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-c", CODE], cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert "XONG" in r.stdout, r.stderr


def test_ban_viet_khong_dinh_chu_trung():
    from coc import ban, climb, vision
    assert not ban.TRUNG and climb.GAME == "com.farlightgames.pgame.gp.vn" and not ban.TEXT
    assert vision.plain("Tiến 前 Lên") == "tienlen" and climb.LEARNED.name == "da-hoc.json"
