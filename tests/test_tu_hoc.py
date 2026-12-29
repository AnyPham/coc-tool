"""Tự gỡ kẹt và ghi nhớ: gặp màn lạ thì thoát được, lần sau nhanh hơn, và không bao giờ bấm nút tốn tiền hay nút hệ trọng."""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from coc import learn
from coc.device import DeviceError
from coc.engine import Stop
from coc.learn import BLANK, EDGE, Escape, Trouble, ways
from coc.vision import Reader, Word, picture

REAL = Path(__file__).parent / "anh-that"
HUY, XANH = (250, 1000), (650, 1000)


class May:
    """Vừa là game giả vừa là tool: mỗi màn có chữ, có đường đi, đồng hồ chỉ chạy khi tool nhìn hoặc bấm."""
    def __init__(self, at, **pages):
        self.at, self.pages, self.t, self.taps, self.lines = at, pages, 1000.0, [], []
        self.device = self.reader = self
        self.escape = Escape(self, self.reopen, lambda: self.t)

    def screenshot(self):
        self.t += 0.3
        img = np.full((1600, 900, 3), 20 + 9 * sorted(self.pages).index(self.at), np.uint8)
        if any(w.x == XANH[0] for w in self.read(None)):
            cv2.rectangle(img, (520, 940), (780, 1060), (45, 210, 120), -1)
        return img

    def read(self, img):
        words = self.pages[self.at][0]
        return words(self.t) if callable(words) else words

    def tap(self, x, y):
        self.taps.append((x, y))
        self.at = next((to for (a, b), to in self.pages[self.at][1].items() if abs(a - x) < 60 and abs(b - y) < 40), self.at)

    def go(self, at):
        self.tap(*at)
        self.wait(1.2)

    def wait(self, seconds):
        self.t += seconds

    def log(self, text):
        self.lines.append(text)

    def reopen(self):
        self.taps.append("mở lại")
        self.escape.opening()
        self.at = "nhà"

    def play(self, seconds=600):
        """Chạy tới khi về nhà, trả về mấy giây."""
        begin = self.t
        while self.at != "nhà" and self.t - begin < seconds:
            self.escape.turn(self.screenshot(), begin)
            self.t = max(self.t + 0.4, self.escape.rest)
        if self.at == "nhà":
            self.escape.home()
        return self.t - begin


def text(*lines, **at):
    """Các dòng chữ của một màn, dòng nào có chỗ bấm thì ghi huy= hay xanh=."""
    spots = {"huy": HUY, "xanh": XANH}
    return [Word(t, 450, 300 + 60 * i) for i, t in enumerate(lines)] + [Word(t, *spots[k]) for k, t in at.items()]


HOME = (text("Săn Vàng"), {})


@pytest.fixture(autouse=True)
def fast(request, monkeypatch):
    """Màn giả chỉ có một màu nên khỏi dò nút X, thử cho nhanh."""
    if "anh_that" not in request.node.name:
        monkeypatch.setattr(learn, "spot", lambda *a: None)


# ---- nhìn ảnh thật ----
@pytest.fixture(scope="module")
def reader():
    return Reader()


@pytest.mark.parametrize("name, first", [("trung-goi-qua.png", ("nút X góc trên", 848, 193)), ("ai-mo-khoa.png", ("nút X dưới", 450, 1542)), ("ai-mo-rong.png", ("gập bảng lọc", 825, 1290)),
                                         ("viet-tin-ngay.jpg", ("nút X dưới", 450, 1542)), ("viet-bao-cao.jpg", ("nút X dưới", 450, 1542)),
                                         ("viet-tong-bang-da-xin.jpg", ("mũi tên quay ra", 70, 1505)), ("bua.png", ("nút xanh đi tiếp", 450, 1480)),
                                         ("viet-goi-che-nut-x.jpg", ("nút X góc trên", 849, 150)), ("viet-cua-hang.jpg", ("mũi tên quay ra", 70, 1505))])
def test_anh_that_tim_dung_loi_thoat(name, first, reader):
    img = picture(REAL / name)
    (way, at), *_ = ways(img, reader.read(img)).items()
    assert way == first[0] and np.hypot(at[0] - first[1], at[1] - first[2]) < 45, (way, at)
    assert "nút xanh đi tiếp" not in ways(img, reader.read(img)) or "viet-" not in name   # cửa hàng có nút "Nhận", bấm vào là ra bảng mua gói


def test_anh_that_man_dang_tai_thi_chi_cho(reader):
    img = picture(REAL / "viet-dang-tai.jpg")
    words = reader.read(img)
    assert learn.waiting(ways(img, words), words)
    img = picture(REAL / "viet-cua-hang.jpg")
    words = reader.read(img)
    assert not learn.waiting(ways(img, words), words)
    assert any("goinoibat" in t for t in learn.marks(words)) and not any("anhhuong" in t for t in learn.marks(words))   # nhãn 18+ thì bỏ qua


# ---- màn lạ ----
def test_gap_lan_dau_thi_tu_mo_lan_sau_lam_ngay(book):
    pages = {"lạ": (text("Sự Kiện Trồng Cây", "Tham gia ngay hôm nay", huy="Để sau"), {HUY: "nhà"}), "nhà": HOME}
    may = May("lạ", **pages)
    first = may.play()
    assert may.taps == [HUY] and "Đã qua nhờ nút Để sau" in may.lines[-1], may.lines
    (page,) = json.loads(book.read_text("utf-8"))
    assert page["cách"] == {"nút Để sau": [1, 0]} and page["tên"] == "Sự Kiện Trồng Cây, Tham gia ngay hôm nay"
    may = May("lạ", **pages)   # mở lại tool vẫn nhớ
    assert may.play() < 7 < 9 < first and may.taps == [HUY] and "Gặp lại màn" in may.lines[0], (first, may.lines)


def test_cach_hong_thi_doi_cach_khac_va_nho_la_hong(book):
    pages = {"lạ": (text("Bảng Xếp Hạng", "Phần thưởng tuần", huy="Đóng"), {EDGE: "nhà"}), "nhà": HOME}   # nút Đóng không ăn, phải chạm mép
    for n in range(4):
        may = May("lạ", **pages)
        may.play()
        assert may.taps == ([HUY, BLANK, EDGE] if n == 0 else [EDGE])
    (page,) = json.loads(book.read_text("utf-8"))
    assert page["cách"] == {"nút Đóng": [0, 1], "chạm chỗ trống bên trên": [0, 1], "chạm sát mép trái": [4, 0]}


@pytest.mark.parametrize("lines, button, press", [(["Phần Thưởng", "Chúc mừng bạn"], "Nhận", True), (["Mùa giải mới", "Bắt đầu rồi"], "Xác nhận", True),
                                                  (["Gói ưu đãi", "Mua ngay hôm nay"], "Xác nhận", False), (["Xóa tài khoản", "Không lấy lại được"], "Xác nhận", False),
                                                  (["Điều khoản dịch vụ", "Chính sách bảo mật"], "Đồng ý", False), (["Rời khỏi liên minh", "Bạn chắc chứ"], "Xác nhận", False),
                                                  (["Kho hộp thú", "Có hộp mới"], "Mở thêm", False), (["Gói ưu đãi", "Chỉ hôm nay"], "Mua 99k", False),
                                                  (["Gói nổi bật", "410% Giá trị", "50.000"], "Nhận", False), (["Gói nổi bật", "Nạp tiền"], "Nhận", False)])
def test_khong_bam_nut_ton_tien_hay_he_trong(lines, button, press):
    may = May("lạ", lạ=(text(*lines, xanh=button), {XANH: "nhà"}), nhà=HOME)
    may.play(60)
    assert (XANH in may.taps) == press, may.taps


def test_qua_hai_man_lien_thi_nho_ca_hai(book):
    may = May("một", một=(text("Tin tức mùa giải", "Săn vàng ngày 6", huy="Bỏ qua"), {HUY: "hai"}), hai=(text("Thành tựu mới", "Nhà vô địch", huy="Đóng"), {HUY: "nhà"}), nhà=HOME)
    may.play()
    assert may.taps == [HUY, HUY] and "nút Bỏ qua, rồi nút Đóng" in may.lines[-1]
    assert [p["cách"] for p in json.loads(book.read_text("utf-8"))] == [{"nút Bỏ qua": [1, 0]}, {"nút Đóng": [1, 0]}]


def test_di_mot_vong_lai_ve_cho_cu_thi_doi_cach():
    may = May("một", một=(text("Nhiệm vụ ngày", "Hoàn thành hết", huy="Quay lại"), {HUY: "hai", EDGE: "nhà"}), hai=(text("Cửa hàng", "Vật phẩm mới", huy="Đóng"), {HUY: "một"}), nhà=HOME)
    may.play()
    assert may.at == "nhà" and may.taps.count(HUY) == 2, may.taps


def test_may_bang_qua_noi_nhau_thi_cu_bam_tiep():
    gift = lambda n, to: (text("Phần Thưởng", "Chúc mừng bạn", f"Vật phẩm x{n}", "Chạm để tiếp tục"), {(450, 480): to})
    may = May("a", a=gift(5, "b"), b=gift(20, "c"), c=gift(300, "nhà"), nhà=HOME)
    may.play()
    assert may.taps == [(450, 480)] * 3, may.taps


def test_bai_ban_vai_chu_doi_van_nhan_ra(book):
    """Bảng xếp hạng mỗi ngày một tên người: lần sau vẫn nhận ra, và chỉ giữ lại chữ lần nào cũng có."""
    page = lambda *names: (text("Bảng Xếp Hạng Liên Minh", "Phần thưởng tuần này", "Xem chi tiết", *names, huy="Đóng"), {HUY: "nhà"})
    May("lạ", lạ=page("Hoàng Hôn", "Mưa Rào"), nhà=HOME).play()
    may = May("lạ", lạ=page("Gió Biển", "Trăng Khuya"), nhà=HOME)
    assert may.play() < 7
    (saved,) = json.loads(book.read_text("utf-8"))
    assert sorted(saved["chữ"]) == ["bangxephanglienminh", "dong", "phanthuongtuannay", "xemchitiet"]


def test_day_bang_tay(book):
    book.write_text(json.dumps([{"tên": "Sự kiện X", "chữ": ["nhiemvuthuthach", "diemtichluy"], "cách": {"bấm 450,1200": [5, 0]}}]), "utf-8")
    may = May("lạ", lạ=(text("Nhiệm vụ thử thách", "Điểm tích lũy", huy="Đóng"), {(450, 1200): "nhà"}), nhà=HOME)
    assert may.play() < 7 and may.taps == [(450, 1200)]


def test_so_bi_hong_thi_cat_qua_mot_ben(book):
    book.write_text('[{"tên": "sửa tay thiếu dấu"', "utf-8")
    may = May("lạ", lạ=(text("Tin tức mùa giải", "Săn vàng ngày 6", huy="Bỏ qua"), {HUY: "nhà"}), nhà=HOME)
    may.play()
    assert len(json.loads(book.read_text("utf-8"))) == 1 and book.with_suffix(".hong").exists()


def test_khong_tu_rut_lui_giua_luot():
    """Đang săn cổ vật mà gặp bảng hỏi rút lui: chỉ được bấm Hủy, kể cả khi Hủy không ăn."""
    may = May("lạ", lạ=(text("Rút lui", "Bạn muốn rút lui khỏi lượt này không", huy="Hủy", xanh="Xác nhận"), {XANH: "nhà"}), nhà=HOME)
    may.play(60)
    assert HUY in may.taps and XANH not in may.taps


# ---- mở lại game ----
def test_het_cach_thi_mo_lai_game():
    may = May("lạ", lạ=(text("Màn hình trắng", "Không có gì"), {}), nhà=HOME)
    assert may.play() < 60 and may.taps == [BLANK, EDGE, "mở lại"]


def test_game_dang_tai_thi_khong_tat_di():
    """Số phần trăm còn nhích là game đang tải: tắt đi mở lại thì không bao giờ tải xong."""
    may = May("tải", tải=(lambda t: text("Đang tải tài nguyên", "Vui lòng chờ", f"{(t - 1000) / 9:.0f}%"), {}), nhà=HOME)
    may.play(800)
    assert "mở lại" not in may.taps and len(may.taps) < 3, may.taps


def test_so_phan_tram_tren_trang_ban_hang_khong_phai_dang_tai():
    """28/12: cửa hàng ghi "410% giá trị", bảng kế tiếp ghi "420%", tool tưởng game đang tải nên đứng chờ cả phút."""
    may = May("một", một=(text("Gói nổi bật", "Ưu đãi siêu khủng", "410% Giá trị", huy="Đóng"), {HUY: "hai"}),
              hai=(text("Thành phố vàng", "Kết thúc sau 2 ngày", "420% Giá trị", huy="Hủy"), {HUY: "nhà"}), nhà=HOME)
    assert may.play() < 30 and may.taps == [HUY, HUY], may.taps


def test_tai_ban_moi_ma_khong_ghi_chu_dang_tai_van_nhan_ra():
    may = May("tải", tải=(lambda t: text("Tài nguyên", "Bản mới 34.2", f"{(t - 1000) / 3:.0f} MB / 900 MB"), {}), nhà=HOME)
    may.play(900)
    assert "mở lại" not in may.taps and len(may.taps) < 3, may.taps


def test_nut_co_hinh_dong_de_len_van_bam(monkeypatch):
    """Chỗ nút cứ lấp lánh thì chờ hai lần rồi bấm luôn, đừng chờ mãi."""
    may = May("lạ", lạ=(text("Quà lấp lánh", "Sự kiện mới", huy="Đóng"), {HUY: "nhà"}), nhà=HOME)
    monkeypatch.setattr(may.escape, "moved", lambda img, at: True)
    assert may.play() < 30 and may.taps == [HUY]


def test_vua_mo_game_thi_cho_no_nap():
    may = May("nạp", nạp=(text("Đang kết nối máy chủ", "Vui lòng chờ"), {}), nhà=HOME)
    may.escape.opening()
    assert may.play() > learn.LOADING and may.taps[-1] == "mở lại"


def test_ban_trung_khong_duoc_tat_game_thi_cho_roi_thu_lai(monkeypatch):
    assert learn.PATIENCE == 24 * 3600   # 30/12: treo cả ngày thì hai tiếng đã bỏ cuộc là quá sớm
    monkeypatch.setattr(learn, "PATIENCE", 3600)
    may = May("lạ", lạ=(text("Màn hình trắng", "Không có gì"), {}), nhà=HOME)
    may.escape.reopen = None
    may.play(900)
    assert len(may.taps) < 20 and "tool chờ rồi thử lại" in may.lines[-1] and learn.STUCK.exists()
    with pytest.raises(Stop, match="màn hình lạ"):
        may.play(4000)


def test_mat_mang_may_tieng_thi_van_tu_vao_lai():
    """Mất mạng hay game bảo trì: mở lại bao nhiêu lần cũng ra đúng bảng đó. Có mạng lại là phải tự vào được, không cần ai bấm Bắt đầu."""
    may = May("rớt", rớt=(text("Mất kết nối mạng", xanh="Thử lại"), {}), nhà=HOME)
    begin, tap = may.t, may.tap
    up = lambda: may.t - begin > 3 * 3600
    def press(x, y):
        tap(x, y)
        may.at = "nhà" if up() and abs(x - XANH[0]) < 60 and abs(y - XANH[1]) < 40 else may.at
    def reopen():
        may.escape.opening()
        may.at = "nhà" if up() else "rớt"
    may.tap, may.escape.reopen = press, reopen
    assert 3 * 3600 < may.play(4 * 3600) < 3 * 3600 + 700 and may.at == "nhà", (may.t - begin, may.lines[-5:])


def test_doi_dang_nhap_thi_nhac_mot_lan_roi_cho():
    may = May("vào", vào=(text("Đăng nhập bằng Google", "Đăng nhập bằng Facebook", huy="Quay lại"), {}), nhà=HOME)
    may.play(9000)
    assert may.taps == [] and may.lines == ["Game đang đòi đăng nhập. Bạn đăng nhập giúp, vào được game là tool tự chạy tiếp."]


# ---- trục trặc ----
def test_truc_trac_thi_thu_tung_cach_roi_nho_cach_duoc(book):
    may, done = May("nhà", nhà=HOME), []
    cures = {name: lambda name=name: done.append(name) for name in ("nhẹ", "vừa", "nặng")}
    for _ in range(2):
        may.escape.heal(Trouble("không đọc được số ải 21-79."), cures)
    may.escape.well()
    assert done == ["nhẹ", "vừa"] and "Đã chạy lại được nhờ vừa" in may.lines[-1]
    may.escape.heal(Trouble("không đọc được số ải 34-5."), cures)
    assert done[-1] == "vừa"   # lần sau làm ngay cách đã được
    (page,) = json.loads(book.read_text("utf-8"))
    assert page["cách"] == {"nhẹ": [0, 1], "vừa": [1, 0]}
    may.escape.well()
    with pytest.raises(Stop, match="hỏng nặng"):
        for _ in range(len(learn.NAPS) + 9):
            may.escape.heal(Trouble("hỏng nặng."), cures)
    assert set(done[3:]) == {"nhẹ", "vừa", "nặng"} and len(done) == 3 + len(learn.NAPS)


@pytest.mark.parametrize("alive", [True, False])
def test_mot_lenh_cu_hong_hoai_ma_gia_lap_van_song_thi_ghi_lai_va_doi_cach(alive):
    """29/12: lệnh hỏng nào cũng coi là giả lập đơ nên cứ chờ rồi làm lại y vậy, nhật ký không ghi hỏng vì sao."""
    may, done = May("nhà", nhà=HOME), []
    may.front = lambda: "game" if alive else (_ for _ in ()).throw(DeviceError("Giả lập không phản hồi."))
    for failed in range(1, 11):
        may.escape.caught(DeviceError("lệnh này hỏng"), failed, {"đổi cách": lambda: done.append(1)})
    assert len(done) == (2 if alive else 0) and sum("lệnh này hỏng" in line for line in may.lines) == (3 if alive else 1)
    assert learn.ERRORS.exists() == alive and any("không phản hồi" in line for line in may.lines) == (not alive)


def test_loi_chua_luong_toi_thi_ghi_lai():
    may = May("nhà", nhà=HOME)
    try:
        {}["không có"]
    except KeyError as e:
        may.escape.heal(e, {"nhìn lại": lambda: None})
    assert "lỗi KeyError" in may.lines[0] and "test_tu_hoc.py" in learn.ERRORS.read_text("utf-8")
