"""Chạy kịch bản Tìm cổ vật trên game giả dựng từ ảnh game thật (tiếng Anh).
Ảnh lấy từ github.com/LaiAnTan/clash-of-critters-bots, chỉ dùng để thử trên máy này."""
from pathlib import Path

import cv2
import pytest

from coc.engine import Runner, load
from coc.vision import Reader, Word, multiplier

HERE = Path(__file__).parent
SCENARIO = load(HERE.parent / "kich-ban" / "co-vat.json")
LIVE = {**SCENARIO, "ready": True}
# màn hình -> [(tâm nút, bán kính, màn tiếp theo)] ở cỡ 600x1340
GAME = {"start": [((325, 1185), 60, "advance")], "advance": [((302, 1150), 80, "artifact")],
        "artifact": [((300, 1261), 90, "backpack")], "backpack": [((302, 1150), 80, "zobo")],
        "zobo": [((156, 1101), 90, "ended"), ((439, 1101), 90, "backpack")],
        "ended": [((300, 1258), 60, "start")]}


@pytest.fixture(scope="module")
def reader():
    class Cached(Reader):
        cache = {}

        def read(self, img):
            key = hash(img.tobytes())
            if key not in self.cache:
                self.cache[key] = super().read(img)
            return self.cache[key]
    return Cached()


class Game:
    def __init__(self, at="start"):
        self.at, self.path, self.missed = at, [at], 0
        self.img = {n: cv2.imread(str(HERE / "anh-mau" / f"{n}.png")) for n in GAME}

    def screenshot(self):
        return self.img[self.at]

    def tap(self, x, y):
        for (cx, cy), r, to in GAME[self.at]:
            if abs(x - cx) <= r and abs(y - cy) <= r:
                self.at = to
                self.path.append(to)
                return
        self.missed += 1


def play(reader, tmp_path, game, scenario=LIVE, **kw):
    logs = []
    kw.setdefault("live", True)
    steps = iter(range(80))
    r = Runner(game, reader, scenario, log=logs.append, shots=tmp_path, **kw)
    r.sleep = lambda _: next(steps, None) is None and pytest.fail("chạy quá 80 bước")
    if not kw["live"]:
        r.sleep = lambda _: r.stop()
    r.run()
    return "\n".join(logs)


def test_tron_hai_luot_rut_lui_khi_70(reader, tmp_path):
    g = Game()
    logs = play(reader, tmp_path, g, rounds=2, min_win=90)
    one = ["start", "advance", "artifact", "backpack", "zobo", "ended"]
    assert g.path == one + one + ["start"] and g.missed == 0
    assert "tỷ lệ thắng 70%, rút lui" in logs and "đủ số lượt" in logs


def test_danh_khi_dat_nguong_70(reader, tmp_path):
    g = Game("zobo")
    logs = play(reader, tmp_path, g, min_win=70, keep=2326)
    assert g.path == ["zobo", "backpack"] and "tỷ lệ thắng 70%, đánh" in logs
    assert "còn 2326 đuốc, đã chạm mức giữ lại" in logs


@pytest.mark.parametrize("at", list(GAME))
def test_chi_xem_moi_man_hinh(at, reader, tmp_path):
    g = Game(at)
    logs = play(reader, tmp_path, g, scenario=SCENARIO, live=False, rounds=9)
    assert g.path == [at] and g.missed == 0 and "[Chỉ xem]" in logs


def test_he_so_nhan():
    assert [multiplier([Word(t, 0, 0)]) for t in ("1×", "×L", "20x", "10")] == [1, 1, 20, None]


def test_he_so_cao_thi_khong_bat_dau(tmp_path):
    class Fake:
        def read(self, _):
            return [Word("20x", 1, 1), Word("Collections", 2, 2), Word("Start", 3, 3)]
    g = Game()
    assert "20x" in play(Fake(), tmp_path, g) and g.path == ["start"]


# ---- bảo vệ cổ vật phá kỷ lục ----
TOTAL = 56975


class CodexGame(Game):
    """Thêm màn Bộ sưu tập (ảnh thật tiếng Việt) phải cuộn mới thấy hết, và món đồ tùy chọn điểm."""

    def __init__(self, at="start", value=None):
        super().__init__(at)
        self.sheet = cv2.imread(str(HERE / "anh-mau" / "bo-suu-tap.png"))
        self.offset, self.swipes = 0, 0
        if value:
            img = self.img["artifact"]
            cv2.rectangle(img, (285, 790), (375, 830), (0, 0, 0), -1)
            cv2.putText(img, str(value), (295, 821), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)

    def screenshot(self):
        if self.at != "codex":
            return super().screenshot()
        top, rows, bottom = self.sheet[:143], self.sheet[143:1253], self.sheet[1253:]
        return cv2.vconcat([top, rows[self.offset:self.offset + 830], bottom])

    def swipe(self, x1, y1, x2, y2, ms=0):
        assert self.at == "codex"
        self.swipes += 1
        self.offset = max(0, min(280, self.offset + int(y1 - y2)))

    def tap(self, x, y):
        if self.at == "start" and abs(x - 62) < 40 and abs(y - 1223) < 40:
            self.at = "codex"
            self.path.append("codex")
        elif self.at == "codex":
            h = self.screenshot().shape[0]
            assert abs(x - 300) < 30 and abs(y - h * 0.97) < 25
            self.at = "start"
            self.path.append("start")
        else:
            super().tap(x, y)


def test_chup_bo_suu_tap_truoc_roi_moi_choi(reader, tmp_path):
    g = CodexGame()
    logs = play(reader, tmp_path, g, protect=True, rounds=1, min_win=90)
    assert g.path[:4] == ["start", "codex", "start", "advance"] and g.swipes >= 1
    assert f"20 cổ vật, tổng {TOTAL} khớp" in logs
    assert [p.name.split("-", 3)[3] for p in tmp_path.iterdir()] == ["dung.png"]  # xong lượt là xóa ảnh cũ


def test_co_ky_luc_thi_rut_lui_du_ty_le_du(reader, tmp_path):
    g = CodexGame(value=913)  # Bát Đất Nung đang có 465
    logs = play(reader, tmp_path, g, protect=True, rounds=1, min_win=50)
    assert g.path[-4:] == ["backpack", "zobo", "ended", "start"]
    assert "Kỷ lục mới: Bát Đất Nung 913, cũ 465" in logs and "rút lui ngay để giữ đồ" in logs


def test_khong_ky_luc_thi_van_danh(reader, tmp_path):
    g = CodexGame()  # nhặt Bát Đất Nung 413, thấp hơn 465
    logs = []
    r = Runner(g, reader, LIVE, log=logs.append, live=True, protect=True, min_win=50, shots=tmp_path)
    r.sleep = lambda _: r.stop() if g.path[-3:] == ["backpack", "zobo", "backpack"] else None
    r.run()
    logs = "\n".join(logs)
    assert g.path[-3:] == ["backpack", "zobo", "backpack"] and "tỷ lệ thắng 70%, đánh" in logs
    assert "Nhặt Bát Đất Nung 413, không hơn 465" in logs and "Kỷ lục mới" not in logs


def make(protect=True):
    logs = []
    r = Runner(None, None, LIVE, log=logs.append, live=True, protect=protect)
    r.img = __import__("numpy").zeros((1340, 600, 3), "uint8")
    r.records, r.guard = {"Bát Đất Nung": 465}, None
    r.press = lambda words, target, note, new, shift=(0, 0): logs.append(f"BAM {target} | {note}")
    return r, logs


def popup(name, value):
    return [Word(name, 300, 760), Word(str(value), 310, 810), Word("Tap anywhere to continue", 300, 1260)]


ZOBO = [Word("Win chance 95%", 430, 1199), Word("Fight", 439, 1101), Word("Retreat", 156, 1101)]


def test_khong_ky_luc_ty_le_cao_thi_danh():
    r, logs = make()
    for w in (popup("Clay Bowl", 465), popup("Clay Bowl", 465), ZOBO):
        r.step(w)
    assert logs[-1].startswith("BAM Chiến Đấu")


def test_diem_dang_chay_thi_doi_doc_on_dinh():
    r, logs = make()
    r.step(popup("Clay Bowl", 12))
    r.step(popup("Clay Bowl", 480))
    assert logs == []
    r.step(popup("Clay Bowl", 480))
    assert "Kỷ lục mới" in logs[0]


def test_khong_doc_duoc_mon_do_thi_giu_an_toan(tmp_path):
    r, logs = make()
    r.shots = tmp_path
    for _ in range(3):
        r.step(popup("???", "750"))
    r.step(ZOBO)
    assert "BAM Rút Lui" in logs[-1] and "không đọc được" in logs[-1]


def test_chay_giua_chung_thi_giu_an_toan():
    r = Runner(None, None, LIVE, live=True, protect=True)
    assert r.guard


def test_tong_khong_khop_thi_khong_chay(tmp_path):
    class Fake:
        def read(self, _):
            return [Word("Tổng Giá Trị:", 200, 100), Word("999", 400, 100),
                    Word("Bát Đất Nung", 300, 300), Word("465", 300, 350)]
    g = CodexGame("codex")
    assert "Không khớp nên không chạy" in play(Fake(), tmp_path, g, protect=True)
    assert g.path == ["codex"]


def test_nhat_nhieu_mon_lien_tiep_khong_bi_tinh_la_ket():
    r, logs = make()
    for v in range(300, 310):
        r.step(popup("Clay Bowl", v))
        r.step(popup("Clay Bowl", v))
    assert sum(l.startswith("BAM") for l in logs) == 10 and r.same <= 2


# ---- luật chơi của người dùng, trên ảnh tiếng Việt chụp từ điện thoại ----
class ViGame(CodexGame):
    """Bộ sưu tập đổi điểm giữa hai lượt để giả đồng đội vừa lập kỷ lục."""

    def __init__(self, value=None):
        super().__init__()
        for n in ("start", "advance", "artifact", "zobo", "lost", "ended"):
            self.img[n] = cv2.imread(str(HERE / "anh-mau" / f"vi-{n}.png"))
        self.img["backpack"] = self.img["advance"]
        self.fights = 0
        if value:
            cv2.rectangle(self.img["artifact"], (300, 785), (365, 822), (0, 0, 0), -1)
            cv2.putText(self.img["artifact"], str(value), (302, 813), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                        (255, 255, 255), 2, cv2.LINE_AA)

    def tap(self, x, y):
        near = lambda cx, cy, r=60: abs(x - cx) < r and abs(y - cy) < r
        if self.at == "start" and near(60, 1217, 40):
            self.offset = 0
            to = "codex"
        elif self.at == "codex":
            to = "start"
        elif self.at == "zobo" and near(438, 1094):
            self.fights += 1
            to = "lost"
        else:
            to = {"start": near(341, 1159) and "advance", "advance": near(301, 1185) and "artifact",
                  "artifact": "backpack", "backpack": near(301, 1185) and "zobo",
                  "zobo": near(155, 1093) and "ended", "lost": "ended", "ended": near(300, 1250) and "start"}[self.at]
        assert to, f"bấm trượt ở {self.at}: {x}, {y}"
        self.at = to
        self.path.append(to)


ROUND = ["codex", "start", "advance", "artifact", "backpack", "zobo", "ended", "start"]


def test_tieng_viet_khong_ky_luc_thi_cu_danh(reader, tmp_path):
    g = ViGame()  # nhặt Thảo Dược Huyền Bí 380, thấp hơn 702
    logs = play(reader, tmp_path, g, protect=True, rounds=2)
    lost = ROUND[:6] + ["lost"] + ROUND[6:]
    assert g.path == ["start"] + lost * 2 and g.fights == 2  # mỗi lượt đều xem lại bộ sưu tập
    assert "tỷ lệ thắng 85%, đánh" in logs and "Nhặt Thảo Dược Huyền Bí 380, không hơn 702" in logs


def test_tieng_viet_co_ky_luc_thi_rut_lui(reader, tmp_path):
    g = ViGame(value=750)
    logs = play(reader, tmp_path, g, protect=True, rounds=1)
    assert g.path == ["start"] + ROUND and g.fights == 0
    assert "Kỷ lục mới: Thảo Dược Huyền Bí 750, cũ 702" in logs


def test_het_duoc_thi_khong_bat_dau(reader, tmp_path):
    g = ViGame()
    logs = play(reader, tmp_path, g, protect=True, rounds=0, keep=681)
    assert "advance" not in g.path and "còn 681 đuốc" in logs


def test_xem_lai_bo_suu_tap_moi_luot():
    r, logs = make()
    r.fresh = True
    start = [Word("681", 89, 100), Word("Phiêu Lưu Cổ Vật", 300, 100), Word("1x", 443, 1099),
             Word("Bắt Đầu", 341, 1159), Word("Bộ Sưu Tập", 60, 1217)]
    r.step(start)
    r.step(popup("Clay Bowl", 1))
    r.step(start)
    assert "BAM Bắt Đầu" in logs[0] and "BAM Bộ Sưu Tập" in logs[-1]


def test_khong_doc_duoc_ty_le_van_danh_khi_dat_0():
    r, logs = make()
    r.step([Word("Tỷ lệ thắng", 430, 1190), Word("Chiến Đấu", 438, 1094), Word("Rút Lui", 155, 1093)])
    assert logs[-1].startswith("BAM Chiến Đấu")


def test_gap_bua_thi_van_di_tiep_va_van_danh(tmp_path):
    r, logs = make()
    r.shots = tmp_path
    for _ in range(3):
        r.step([Word("Bảo Hộ Thần Thánh", 300, 760), Word("Không gặp Zobo trong 3 chặng", 300, 810),
                Word("Chạm điểm bất kì để tiếp tục", 300, 1253)])
    assert "đi tiếp" in logs[0] and logs[1].startswith("BAM Chạm") and r.guard is None
    r.step(ZOBO)
    assert logs[-1].startswith("BAM Chiến Đấu")


def test_co_ky_luc_roi_gap_bua_van_giu_ky_luc(tmp_path):
    r, logs = make()
    r.shots = tmp_path
    for w in [popup("Bát Đất Nung", 466)] * 2 + [popup("Luật Ba", "x3")] * 3 + [ZOBO]:
        r.step(w)
    assert logs[-1].startswith("BAM Rút Lui") and "Bát Đất Nung 466" in logs[-1]
