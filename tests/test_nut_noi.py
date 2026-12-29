"""Nút nổi của app điện thoại: kéo đi được, bấm vào thì mở cửa sổ nhỏ. Phần của Android thay bằng đồ giả, trên máy thật thì thử với game giả."""
import importlib
import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

from coc import climb, learn, phone
from coc.vision import Reader, find, picture
from test_chay_ai import REAL
from test_dien_thoai import Hands

SIZE = 128   # nút trên máy ngang 1220 điểm


@pytest.fixture
def bubble(monkeypatch):
    java = MagicMock(dynamic_proxy=lambda *_: object, cast=lambda kind, v: v, jclass=lambda name: MagicMock(name=name), jint=int,
                     jarray=lambda kind: lambda v: [0] * v if isinstance(v, int) else [*v])
    monkeypatch.setitem(sys.modules, "java", java)
    yield importlib.import_module("coc.bubble")
    sys.modules.pop("coc.bubble", None)


@pytest.fixture(scope="module")
def reader():
    return Reader()


def disc(fade):
    """Hình nút như Android vẽ: đĩa đỏ có ô vuông trắng, viền mịn, đã nhân độ đậm."""
    big = np.zeros((4 * SIZE, 4 * SIZE, 4), np.uint8)
    cv2.circle(big, (2 * SIZE, 2 * SIZE), 2 * SIZE - 2, (217, 83, 79, 255), -1)
    cv2.rectangle(big, (int(1.6 * SIZE),) * 2, (int(2.4 * SIZE),) * 2, (255, 255, 255, 255), -1)
    return cv2.resize(big, (SIZE, SIZE), interpolation=cv2.INTER_AREA).astype(np.float32) * fade


def covered(img, left, top, ink):
    """Màn hình thật (ngang 1220) có nút nằm đè lên."""
    big = cv2.resize(img, (1220, round(img.shape[0] * 1220 / 900)), interpolation=cv2.INTER_CUBIC)
    part = big[top:top + SIZE, left:left + SIZE]
    part[:] = np.round(part * (1 - ink[..., 3:] / 255) + ink[..., 2::-1])
    return big


# ---- nhìn xuyên qua nút ----
@pytest.mark.parametrize("name, word, screen", [
    ("xep", "Đã triển khai", "xếp"), ("nha", "Trại", "nhà"), ("chinh", "Pinball", "màn chính"), ("ban-do", "Bản Đồ", "bản đồ"),
    ("thang", "Chiến Thắng", "thắng"), ("thua", "Thất Bại", "thua"), ("danh", "Quay lại", "đánh")])
def test_nut_nam_de_len_chu_ma_tool_van_doc_duoc(name, word, screen, bubble, reader):
    """Bạn kéo nút tới đâu cũng được: tool trừ hình của nút ra khỏi ảnh, thấy lại chữ nằm dưới nó."""
    img, ink = picture(REAL / f"dai-{name}.jpg"), disc(bubble.FADE)
    at = find(reader.read(img), word)
    left, top = round(at.x * 1220 / 900 - SIZE / 2), min(round(at.y * 1220 / 900 - SIZE / 2), 2711 - SIZE)
    p = phone.Phone(Hands(covered(img, left, top, ink), wide=1220, film=900), live=True)
    p.bar = SimpleNamespace(taken=lambda: False, through=lambda raw, zoom: bubble.peel(raw, zoom, left, top, ink)[0])
    seen, clean = p.screenshot(), phone.Phone(Hands(covered(img, left, top, 0 * ink), wide=1220, film=900), live=True)
    c = climb.Climber(p, reader)
    c.seen = 0
    assert c.where(seen) == screen
    if screen == "xếp":
        want = clean.screenshot()
        assert (c.hand.stage(seen), c.hand.count(seen)) == (c.hand.stage(want), c.hand.count(want)) != (None, None)


def test_tru_nut_sach_va_biet_khi_nao_tru_sai(bubble):
    img, ink = picture(REAL / "dai-xep.jpg"), disc(bubble.FADE)
    frame = lambda left, top, ink: cv2.cvtColor(cv2.resize(covered(img, left, top, ink), (900, 2000)), cv2.COLOR_BGR2RGBA)
    for left, top in ((400, 60), (0, 1500), (1092, 2580), (700, 1301)):
        want, raw = frame(left, top, 0 * ink), frame(left, top, ink)
        out, wrong = bubble.peel(raw, 1220 / 900, left, top, ink)
        x, y = round(left * 900 / 1220), round(top * 900 / 1220)
        part = np.s_[y:y + 94, x:x + 94, :3]
        assert np.abs(out[part].astype(int) - want[part]).mean() < 3 < 25 < np.abs(raw[part].astype(int) - want[part]).mean() and wrong < 0.05
        assert np.array_equal(np.delete(out, np.s_[max(0, y - 2):y + 97], 0), np.delete(raw, np.s_[max(0, y - 2):y + 97], 0))
        assert bubble.peel(want, 1220 / 900, left, top, ink)[1] > 0.1   # máy không vẽ nút ở đó, hay vẽ nhạt hơn
    assert bubble.peel(want, 1, 5000, 60, ink)[0] is want


# ---- chỗ nằm ----
def test_hang_tren_cung_tranh_lo_camera(bubble):
    middle, left = [(560, 660)], [(20, 130)]
    assert bubble.berth(30, 1220, 400, middle, 30) == 30 and bubble.berth(900, 1220, 400, middle, 30) == 790
    assert bubble.berth(300, 1220, 400, middle, 30) == 160 and bubble.berth(480, 1220, 400, middle, 30) == 660
    assert bubble.berth(0, 1220, 400, left, 30) == 130 and bubble.berth(700, 1220, 400, [], 30) == 700
    assert bubble.berth(300, 1220, 700, middle, 30) is None


@pytest.fixture
def button(bubble, monkeypatch):
    """Nút nổi trên máy 1080x2400 có lỗ camera ở giữa, chưa nối với Android. later: việc hẹn lại sau."""
    now, later = [100.0], []
    monkeypatch.setattr(bubble, "time", SimpleNamespace(time=lambda: now[0], sleep=lambda s: None))
    monkeypatch.setattr(bubble, "inner", MagicMock())
    b = object.__new__(bubble.Bubble)
    hole = SimpleNamespace(left=500, right=580)
    b.__dict__.update(
        hands=MagicMock(), windows=MagicMock(), view=MagicMock(), button=MagicMock(), text=MagicMock(), bar=None, kept=MagicMock(), scale=3,
        at=SimpleNamespace(x=30, y=20, height=90, flags=8, layoutInDisplayCutoutMode=3), tall=90, size=114, strip=True, home=(30, 20), high=164, up=True, held=False, moved=False,
        start=(0, 0), quiet=0, thin=0, ink=None, wrong=0, box=None, phone=None, next=None, now=now, later=later, opened=0)
    b.hands.getCutout().getBoundingRects().toArray.return_value = [hole]
    b.text.getMaxWidth.return_value = 240
    b.view.getWidth.return_value = b.view.getHeight.return_value = 114
    b.do, b.screen = lambda act, after=0: act() if not after else later.append(act), lambda: (1080, 2400)
    b.open = lambda: b.__dict__.update(box=MagicMock(), opened=b.opened + 1)
    return b


def drag(b, *spots):
    b.touched(0, *spots[0])
    for x, y in spots[1:]:
        b.touched(2, x, y)
    assert b.taken()
    b.touched(1, *spots[-1])
    b.now[0] += 1


def test_bam_thi_mo_cua_so_nho_keo_thi_di_theo_ngon_tay(button):
    b = button
    drag(b, (70, 60), (75, 66))   # tay run một chút vẫn là bấm
    assert b.opened == 1 and b.taken() and (b.at.x, b.at.y) == (30, 20)   # cửa sổ đang mở thì tool đứng chờ
    b.close()
    assert not b.taken() and b.box is None
    drag(b, (70, 60), (300, 700), (600, 1200))   # xuống giữa game: chỉ còn cái nút, mờ bớt
    assert (b.at.x, b.at.y, b.at.height, b.up) == (543, 1143, 114, False) and b.opened == 1 and not b.taken()
    b.text.setVisibility.assert_called_with(8)
    b.view.setAlpha.assert_called_with(0.6)
    drag(b, (600, 1200), (1079, 2399))   # sát góc thì vẫn nằm trọn trong màn hình
    assert (b.at.x, b.at.y) == (1080 - 114 - 12, 2400 - 114 - 12)
    drag(b, (1000, 2300), (480, 90))   # thả gần hàng trên cùng: về đó, tránh lỗ camera, lời báo hiện lại
    assert (b.at.x, b.at.y, b.at.height, b.up) == (580 + 12, 20, 90, True)
    drag(b, (650, 60), (300, 90))
    assert (b.at.x, b.at.y, b.up) == (500 - 12 - 330, 20, True)
    b.text.setVisibility.assert_called_with(0)
    b.touched(0, 200, 60)
    b.touched(3, 200, 60)   # Android cắt ngang: không phải bấm
    assert b.opened == 1 and not b.taken()


def test_cua_so_nho_cho_biet_da_lam_duoc_gi(button, bubble):
    """30/12: muốn biết đã vào đánh mấy trận, được thưởng bao nhiêu thì bấm nút nổi là thấy, khỏi vào app lục nhật ký."""
    total, last = "Lần này xin vào 3 tổng tiến công, được vào đánh và nhận thưởng 1 trận, tổng cộng 63 huy hiệu.", "Đã xin vào tổng tiến công thứ 3."
    bubble.Look.card.return_value.getMeasuredHeight.return_value = 700
    bubble.Run.getTool.return_value, bubble.Run.getLast.return_value = "Tổng tiến công", last
    said = lambda: [c.args[1] for c in bubble.Look.words.call_args_list]
    button.phone = SimpleNamespace(job=SimpleNamespace(summary=lambda: total))
    bubble.Bubble.open(button)
    assert button.box and said()[:3] == ["Tổng tiến công đang tạm nghỉ", total, last]
    bubble.Look.words.reset_mock()
    button.phone = None   # tool còn đang nạp, chưa có gì để kể
    bubble.Bubble.open(button)
    assert said()[:3] == ["Tổng tiến công đang tạm nghỉ", last, "Dừng"]


def test_may_khong_co_tai_tho_thi_dat_dau_cung_duoc(button):
    """Hàng trên cùng của máy này là của game: nút thả ở đó thì cũng trong suốt một phần, đừng che số ải."""
    button.strip = False
    drag(button, (70, 40), (540, 30))
    assert (button.at.x, button.at.y, button.up) == (483, 12, False)


def test_mo_cua_so_loi_hay_nut_bi_cat_di_thi_tool_khong_dung_cho_mai(button):
    button.open = lambda: 1 / 0
    with pytest.raises(ZeroDivisionError):
        drag(button, (70, 60))
    button.now[0] += 1
    assert not button.taken()
    button.touched(0, 70, 60)
    button.gone()
    assert not button.taken()


def test_cu_bam_cua_tool_lot_qua_nut(button):
    """Tool cần bấm đúng chỗ nút đang nằm: cho cú bấm lọt xuống game rồi mới nhận ngón tay lại, đừng để tool tự mở cửa sổ của mình."""
    b = button
    b.at.x, b.at.y = 500, 1500
    b.under([[0, 40, 100, 100], [70, 40, 450, 1550]])
    assert b.at.flags == 8 and not b.later
    b.under([[0, 40, 550, 1550]])
    assert b.at.flags == 8 | 16 and len(b.later) == 1
    b.touched(0, 550, 1550)
    b.touched(1, 550, 1550)   # máy chậm, chưa kịp đổi
    assert not b.opened and not b.held
    b.now[0] += 0.9
    b.under([[0, 700, 550, 1550, 100, 100]])   # đang kéo dở thì chờ thêm
    b.now[0] += 0.5
    b.later.pop(0)()
    assert b.at.flags == 8 | 16 and len(b.later) == 1
    b.now[0] += 2
    b.later.pop(0)()
    assert b.at.flags == 8 and not b.thin


def test_may_ve_nut_khac_thuong_thi_dua_nut_ve_goc(button, bubble):
    ink = disc(0.6)
    raw, b = np.zeros((2400, 1080, 4), np.uint8), button
    b.put(540, 1200, False)
    b.ink = 540, 1200, ink   # tool tưởng nút nằm ở đó, mà trên màn hình không có
    for _ in range(bubble.WRONG):
        assert not b.up
        b.through(raw, 1)
    assert b.up and (b.at.x, b.at.y) == b.home and b.ink is None and b.hands.say.call_count == 1
    assert b.through(raw, 1) is raw


# ---- đổi tool, lịch sử ----
def test_chi_giu_hai_muoi_lan_chay_gan_nhat(bubble, tmp_path):
    for i in range(30):
        (tmp_path / f"20261229-1000{i:02}.txt").write_text("Chạy ải\n", "utf-8")
    (tmp_path / "khac.dat").write_text("")
    assert bubble.trim(tmp_path) == 10
    left = sorted(f.name for f in tmp_path.glob("*.txt"))
    assert len(left) == 20 and left[0] == "20261229-100010.txt" and (tmp_path / "khac.dat").exists()
    assert bubble.trim(tmp_path, 0, str(tmp_path / "20261229-100029.txt")) == 19   # xóa hết thì vẫn chừa lần đang chạy
    assert [f.name for f in tmp_path.glob("*.txt")] == ["20261229-100029.txt"]
    assert bubble.trim(tmp_path, 0) == 1 and bubble.trim(tmp_path / "chưa có") == 0


def test_doi_tool_thi_mo_nhat_ky_moi(button, bubble, monkeypatch, tmp_path):
    b = button
    tools = {n: MagicMock(**{"getName.return_value": n}) for n in ("Chạy ải", "Câu cá")}
    monkeypatch.setattr(bubble, "Tools", MagicMock(**{"all.return_value.toArray.return_value": [*tools.values()]}))
    monkeypatch.setattr(bubble, "Saved", saved := MagicMock(**{"return_value.values": lambda tool: f"ô của {tool.getName()}"}))
    monkeypatch.setattr(bubble, "Run", MagicMock(**{"getTool.return_value": "Chạy ải", "getLog.return_value": None}))
    form = MagicMock(**{"Companion.getFORM.return_value.format.return_value": "20261229-230000"})
    monkeypatch.setattr(bubble, "jclass", lambda name: form if name == "vn.coctool.Past" else (lambda path: path) if name == "java.io.File" else MagicMock())
    b.folder = lambda: tmp_path
    assert b.turn() == (None, None) and not [*tmp_path.iterdir()]   # tool tự xong hay bấm Dừng
    b.phone, b.filming = MagicMock(), lambda: True
    b.pick("Chạy ải")   # đang chạy đúng tool đó thì thôi
    assert not b.phone.stop.called and b.next is None
    b.pick("Câu cá")
    assert b.phone.stop.called and b.next == "Câu cá"
    assert b.turn() == ("Câu cá", "ô của Câu cá") and b.next is None
    assert (tmp_path / "20261229-230000.txt").read_text("utf-8") == "Câu cá\n"
    kept = {c.args[1]: c.args[2] for c in bubble.inner.call_args_list if len(c.args) == 3}
    assert kept == {"log": str(tmp_path / "20261229-230000.txt"), "result": "", "unread": False, "tool": "Câu cá"}
    saved.return_value.setRecent.assert_called_with("Câu cá")


def test_run_chay_tiep_tool_vua_chon(reader, monkeypatch):
    """Chọn tool khác trong cửa sổ nhỏ: tool đang chạy dừng, chốt kết quả rồi tool kia chạy ngay. Bấm Dừng thì dừng hẳn."""
    monkeypatch.setattr(phone, "reader", reader)
    said, done, hands = [], [], Hands(picture(REAL / "dai-nha.jpg"))
    hands.say, hands.done = said.append, done.append
    bar = SimpleNamespace(taken=lambda: False, through=lambda raw, zoom: raw, next=None, phone=None)
    values = {"Chạy ải": {"rounds": 0, "link": 2, "tries": 7, "relearn": False, "rally": False}, "Tổng tiến công": {}}

    def turn():
        name, bar.next = bar.next, None
        return name, json.dumps(values.get(name, {}))
    bar.turn = turn
    monkeypatch.setattr(phone, "bubble", lambda hands: bar)

    def step(self, img):
        said.append(f"{type(self).__name__} {self.device is bar.phone}")
        if len(done) < 2:   # người dùng chọn tool khác
            bar.next = "Tổng tiến công" if not done else "Chạy ải"
            bar.phone.stop()
        else:   # người dùng chọn tool khác rồi đổi ý, bấm Dừng
            bar.next = "Tổng tiến công"
            phone.stop()
    monkeypatch.setattr(climb.Climber, "step", step)
    monkeypatch.setattr("coc.rally.Watcher.step", step, raising=False)
    phone.run(hands, "Chạy ải", json.dumps(values["Chạy ải"]))
    assert len(done) == 3 and [s for s in said if s.endswith("True")] and not [s for s in said if s.endswith("False")] and bar.next is None


def test_dang_mo_cua_so_nho_thi_tool_dung_cho(monkeypatch):
    now, said, until = [0], [], [2]
    monkeypatch.setattr(phone, "time", SimpleNamespace(time=lambda: now[0], perf_counter=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)))
    hands = Hands(picture(REAL / "dai-nha.jpg"))
    hands.say, p, pressed = said.append, phone.Phone(hands), []
    p.bar = SimpleNamespace(taken=lambda: now[0] < until[0], through=lambda raw, zoom: raw, under=pressed.append)
    p.screenshot()   # kéo nút một chút rồi thả: chờ rồi nhìn tiếp như thường
    assert 2 <= now[0] < 3.1 and not said
    p.tap(450, 1000)
    assert len(hands.strokes) == len(pressed) == 1
    until[0] = now[0] + 10
    with pytest.raises(learn.Paused):   # để cửa sổ mở lâu: nhìn lại từ đầu rồi mới bấm
        p.tap(450, 1000)
    assert said == ["Bạn đang dùng nút nổi, tool đứng chờ."] and len(hands.strokes) == 1
    until[0] = now[0] + 1
    with pytest.raises(learn.Paused):   # cửa sổ mở ra đúng lúc sắp bấm
        p.hit(450, 1000)
    assert len(hands.strokes) == 1


def test_may_tinh_khong_co_nut_noi():
    assert phone.bubble(None) is None
