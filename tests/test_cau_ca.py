"""Tool câu cá: nhìn đúng khung hình thật, câu hết cần trong hồ giả, gặp chuyện lạ thì không bấm bậy."""
import random
import subprocess
import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import ho_gia
from coc import climb, fish, learn
from coc.vision import Reader, Word
from ho_gia import READ, REAL, Clock, Lake, real

HURT = ("mất cá", "trượt", "thoát", "thoát nhầm", "bấm vào bảng mua", "chạm mặt nước", "xả mồi")   # những chuyện không được xảy ra


@pytest.fixture(scope="module")
def reader():
    return Reader()


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(fish, "time", c)
    return c


@pytest.fixture
def play(clock, reader):
    """Thả tool vào hồ giả, chạy tới khi nó tự dừng. Trả về (hồ, tool, nhật ký)."""
    def run(tool=None, **lake):
        lake, log = Lake(clock, **lake), []
        f = fish.Fisher(lake, reader, log.append, **(tool or {}))
        f.run()
        return lake, f, log
    return run


def clean(lake):
    return not any(lake.tally[k] for k in HURT)


# ---- nhìn ----
LOOKS = {"ranh": "xanh", "ranh-cham-do": "xanh", "ranh-loi-nhac": "xanh", "ranh-ho-xanh": "xanh", "ranh-x5": "xanh", "doi": "xám", "can": "tím",
         "thanh-1": "tím", "thanh-2": "tím", "bay": "tím"}


@pytest.mark.parametrize("name", [*LOOKS, *READ, "moc", "moc-het", "bo-suu-tap", "pinball", "pinball-2", "ai-man-chinh", "ai-ban-do", "ai-21-73", "ai-thang"])
def test_nhan_ra_tung_khuc(name):
    img = real(name)
    assert fish.button(img) == LOOKS.get(name)
    assert fish.dark(img) == (name in READ or name == "ai-thang")
    if name in LOOKS:
        assert fish.biting(img) == (name == "can")
        assert bool(fish.bar(img)) == name.startswith("thanh")
        assert fish.has_gift(img) == (name in ("ranh-cham-do", "ranh-loi-nhac"))
        assert fish.cross(img)
    if name in ("moc", "moc-het", "bo-suu-tap"):
        assert (fish.prize(img) is not None) == (name == "moc")
    assert fish.dark(real("may-khac"))


def test_nut_x_khong_nham_voi_nut_khac():
    assert all(fish.cross(real(n)) for n in ("moc", "bo-suu-tap", "ai-ban-do", "ai-thua"))
    assert not any(fish.cross(real(n)) for n in ("pinball", "pinball-2", "ai-man-chinh", "ai-21-73", "ai-dang-danh"))


def test_doc_vi_tri_con_truot():
    rng = random.Random(1)
    for _ in range(60):
        w = rng.choice(ho_gia.WIDTHS)
        lo = rng.randrange(fish.LEFT, fish.RIGHT - w)
        x = rng.uniform(fish.LEFT, fish.RIGHT)
        got = fish.bar(ho_gia.pulling(x, lo, lo + w))
        assert abs(got[0] - x) < 3
        if min(abs(x - lo), abs(x - lo - w)) > 35:   # con trượt không che mép
            assert abs(got[1] - lo) < 3 and abs(got[2] - lo - w) < 3


def test_doc_so_can_va_he_so_nhan(reader):
    f = fish.Fisher(None, reader)
    for name, rods, times in (("ranh", 532, 20), ("ranh-cham-do", 1332, 20), ("ranh-ho-xanh", 4870, 10), ("ranh-x5", 1548, 5)):
        assert f.number(real(name)[fish.RODS]) == rods
        assert f.multiplier(real(name)) == times
    assert f.multiplier(real("ranh-loi-nhac")) is None   # lời nhắc che mất
    assert f.number(real("doi")[fish.RODS]) is None      # đang chờ cá thì không hiện số cần
    rng, unsure = random.Random(2), 0
    numbers = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 17, 20, 99, 100, 111, 1000] + [rng.randrange(10, 10000) for _ in range(50)]
    for n in numbers:
        got = f.number(ho_gia.idle(n, 1)[fish.RODS])
        assert got in (n, None), (n, got)   # thà nói chưa chắc chứ không đọc nhầm
        unsure += got is None
    assert unsure <= len(numbers) * 0.1
    assert [f.multiplier(ho_gia.idle(9, n)) for n in ho_gia.STEPS] == ho_gia.STEPS


@pytest.mark.parametrize("name", READ)
def test_doc_ket_qua(reader, name):
    assert fish.Fisher(None, reader).read(real(name)) == READ[name]


def test_khong_phai_man_ket_qua(reader):
    f = fish.Fisher(None, reader)
    assert f.read(real("qua-khac")) == READ["qua-khac"]
    assert [f.read(img)[3] for img in (ho_gia.shop(), real("ai-thang"), real("may-khac"))] == ["", "", ""]


# ---- câu ----
def test_cau_het_can(play):
    lake, f, log = play(dict(times=1), rods=8, times=20, seed=3, mix={"xanh": 3, "quà": 1, "tím": 3, "vàng": 1})
    assert lake.rods == 0 and lake.casts == [1] * 8   # hồ đang để x20, tool tự hạ về x1
    assert log[-2] == "Dừng: hết cần câu." and clean(lake)
    assert f.done == 8 and f.lost == 0 and f.misses == 0 and f.hits == lake.tally["trúng"]
    pages = [READ[p] for _, p in lake.catch]
    assert f.catch[fish.BAIT] == f.baited == f.bags == sum(p[0] == fish.BAIT for p in pages) > 0
    assert {k: n for k, n in f.records.items() if k} == {k: n for k in ("đội", "cá nhân", "máy chủ") if (n := sum(p[2] == k for p in pages))}
    assert f.best[0] == max(p[1] for p in pages if p[0] != fish.BAIT)


@pytest.mark.parametrize("kind", ["tím", "vàng", "đỏ"])
def test_keo_ca_hiem(play, kind):
    lake, f, _ = play(rods=2, mix={kind: 1}, seed=5)
    assert [k for k, p in lake.catch if p] == [kind] * 2 and clean(lake)
    assert f.hits == lake.tally["trúng"] >= 2 * ho_gia.ROUNDS[kind][0] and f.catch[kind] == 2


def test_de_he_so_nhan_nhu_trong_game(play):
    """Mặc định: câu tới hết cần, không đụng vào hệ số nhân bạn đặt trong game, gần hết mới tự hạ cho vừa số cần."""
    lake, _, log = play(rods=58, times=20, mix={"xanh": 1})
    assert lake.casts == [20, 20, 10, 5, 3] and lake.rods == 0 and clean(lake)
    assert "Hệ số nhân x20, còn 58 cần." in log and log[-2] == "Dừng: hết cần câu."


def test_bang_ca_nho_tu_dong_truoc_khi_doc_kip(play):
    """Máy yếu đọc chữ chậm: bảng cá nhỏ đóng mất rồi thì vẫn là câu được, không phải mất cá."""
    lake, f, log = play(rods=12, mix={"xanh": 3, "quà": 1}, brief=0.6)
    assert lake.rods == 0 and f.done == 12 and not f.lost and clean(lake), log
    assert f.catch["chưa kịp đọc"]


def test_qua_tu_dong_van_ghi_la_qua(play, monkeypatch):
    """Bảng quà ngoài đời hiện hơn một giây rồi tự đóng: vẫn phải ghi là được quà, không phải cá chưa kịp đọc."""
    monkeypatch.setitem(ho_gia.PAGES, "quà", [("qua-khac", "")])
    lake, f, log = play(rods=6, mix={"quà": 1}, brief=1.4)
    assert f.catch == {"quà": 6} and lake.rods == 0 and clean(lake), log


def test_mang_dung_mot_luc_roi_cau_tiep(play):
    lake, f, log = play(rods=5, mix={"xanh": 1}, stall=((10, 55),))
    assert lake.tally["mạng đứng"] and lake.rods == 0 and f.done == 5 and clean(lake), log


def test_khong_du_can_thi_nut_xam(play):
    lake, f, log = play(rods=24, times=20, mix={"xanh": 1}, dull=True)
    assert lake.casts == [20, 1, 1, 1, 1] and lake.rods == 0 and f.done == 5 and clean(lake), (lake.casts, log)
    lake, f, log = play(rods=0, times=5, dull=True)
    assert not lake.casts and log[-2] == "Dừng: hết cần câu."


def test_cho_ca_ma_van_hien_so_can(play):
    lake, f, log = play(rods=4, mix={"xanh": 1, "tím": 1}, label=True)
    assert lake.rods == 0 and f.done == 4 and not f.lost and clean(lake), log


def test_loi_nhac_che_he_so_nhan_thi_nhan_qua(play):
    """Đặt hệ số nhân mà lời nhắc "Bạn có thể nhận được Cần Câu Cá tốt hơn!" che mất số đó: nhận quà thì nó mới tắt."""
    lake, _, log = play(dict(times=1), rods=3, times=20, gift=True, remind=True, mix={"xanh": 1})
    assert lake.tally["nhận quà"] == 1 and lake.casts == [1, 1, 1] and clean(lake), log
    lake, _, log = play(rods=40, times=20, gift=True, remind=True, mix={"xanh": 1})   # để như trong game thì khỏi cần đọc
    assert not lake.tally["nhận quà"] and lake.casts == [20, 20] and clean(lake), log


def test_he_so_nhan_tu_giam_khi_gan_het(play):
    lake, _, _ = play(dict(times=10), rods=27, mix={"xanh": 1})
    assert lake.casts == [10, 10, 5, 2] and lake.rods == 0 and clean(lake)


def test_he_so_game_khong_co_thi_lay_so_nho_hon(play):
    lake, _, _ = play(dict(times=30, limit=40), rods=500, mix={"xanh": 1})
    assert lake.casts == [20, 20]


def test_chua_lai_can(play):
    lake, _, log = play(dict(keep=3), rods=6, mix={"xanh": 1})
    assert lake.rods == 3 and "giữ lại" in log[-2]


def test_cau_du_so_can_thi_dung(play):
    """30/12: ô cài đặt đếm theo cần chứ không theo lần câu. Hệ số nhân 10 mà đặt 25 cần thì lần cuối tự hạ xuống 5."""
    lake, f, log = play(dict(limit=2), rods=9, mix={"quà": 1})
    assert lake.rods == 7 and f.catch == {fish.BAIT: 2} and log[-2] == "Dừng: đã câu 2 cần, đủ số đã đặt." and log[-1].startswith("Đã câu 2 lần, tốn 2 cần")
    lake, f, log = play(dict(limit=25, times=10), rods=500, mix={"xanh": 1})
    assert lake.casts == [10, 10, 5] and f.used == 25 and clean(lake), log
    lake, f, _ = play(dict(limit=100, times=10, keep=480), rods=500, mix={"xanh": 1})   # chạm mức chừa lại trước
    assert lake.casts == [10, 10] and lake.rods == 480


# ---- chỉ câu lúc mồi còn tác dụng ----
def feast(play, tool=None, **lake):
    """Câu ở chế độ chỉ câu trong 10 phút xả mồi. Trả về (hồ, tool, nhật ký, các lần thả cần cách lúc bấm Bắt đầu mấy giây, chạy hết mấy giây)."""
    lake, f, log = play(dict(bait=True) | (tool or {}), mix={"xanh": 1}, seed=4, **lake)
    begin = lake.beats[0]
    assert not lake.tally["phá bảng xả mồi"] and clean(lake), (lake.tally, log)
    return lake, f, log, [t - begin for t in lake.when], lake.c.t - begin


def test_cho_xa_moi_roi_cau_dung_10_phut(play):
    """30/12: "khi mà phát động xả mồi là sẽ có 10 phút, tool chỉ câu đúng 10 phút xong nó dừng". Chưa xả thì đứng chờ, xả mấy bịch liền thì đợi xả xong."""
    lake, f, log, when, took = feast(play, rods=900, bags=8, baits=(40, 44, 48, 52))
    assert 52 < when[0] < 62 and 635 < when[-1] < 652 and took < 675 and len(when) > 35, (when, took, log)
    assert lake.bags == 4 and lake.rods == 900 - len(when) and log[-2] == "Dừng: hết giờ xả mồi."
    assert sum("Đang chờ xả mồi" in line for line in log) == 1 and sum(line.startswith("Mồi đang có tác dụng, còn 9 phút") for line in log) == 1, log
    assert any("mồi còn 5:" in line for line in log)


def test_cho_mai_moi_co_nguoi_xa_moi(play):
    """Bấm Bắt đầu sớm hơn lúc xả hai chục phút: vẫn đứng chờ, không tưởng là kẹt mà tắt game."""
    lake, f, log, when, took = feast(play, dict(limit=3), rods=900, bags=1, baits=(1200,))
    assert 1200 < when[0] < 1212 and len(when) == 3 and not f.rescued and len(log) < 12, (when, log)


def test_xa_moi_truoc_roi_moi_bam_bat_dau(play):
    lake, f, log, when, took = feast(play, rods=900, bags=3, baits=(-61, -60))
    assert when[0] < 2 and 520 < when[-1] < 540 and took < 562 and not any("Đang chờ" in line for line in log), (when, took, log)
    assert any(line.startswith("Mồi đang có tác dụng, còn 8 phút 5") for line in log)


def test_xa_them_giua_chung_thi_cau_tiep(play):
    """Đang câu mà xả thêm bịch nữa: tool nhường cho xả, rồi câu tới khi bịch sau cùng hết giờ."""
    lake, f, log, when, took = feast(play, rods=900, bags=3, baits=(-300, 200))
    assert 780 < when[-1] < 800 and took < 822 and "Bạn vừa xả mồi, còn 1 bịch." in log, (when[-1], took, log)


def test_khong_thay_dong_ho_thi_nhin_so_may_man(play):
    """Phòng khi máy khác vẽ đồng hồ khác đi: số trên cỏ bốn lá quá 4 là đang có mồi."""
    lake, f, log, when, took = feast(play, rods=900, bags=1, baits=(-200,), ticking=False)
    assert when[0] < 2 and when[-1] < 400 and took < 422 and log[-2] == "Dừng: hết giờ xả mồi.", (when, took, log)


def test_che_do_xa_moi_van_theo_cac_muc_da_dat(play):
    lake, f, log, when, took = feast(play, dict(limit=7), rods=900, bags=1, baits=(-1,))
    assert len(when) == 7 and "đủ số đã đặt" in log[-2]
    lake, f, log, when, took = feast(play, dict(keep=895), rods=900, bags=1, baits=(-1,))
    assert lake.rods == 895


def test_dong_ho_xa_moi_nhin_o_ho_that(reader):
    """Hồ thật lúc không xả mồi thì không có đồng hồ, cả lúc hình dưới đáy nhấp nhô 12 điểm."""
    f = fish.Fisher(None, reader)
    for name in ("ranh", "ranh-cham-do", "ranh-loi-nhac", "ranh-ho-xanh", "ranh-x5", "trung-ca-ranh"):
        img = real(name)
        assert not fish.offered(img) and fish.offered(ho_gia.offer(img))
        for up in (-12, 0, 12):
            moved = np.roll(img, up, axis=0)
            assert fish.timer(moved) is None and not f.lucky(moved), (name, up)
            for left in (600, 595, 61, 7):
                assert f.feed(np.roll(ho_gia.baited(img, left, 5), up, axis=0)) == left, (name, up, left)


def test_nguoi_choi_mo_bang_xa_moi_roi_bo_do(play):
    """Câu bình thường mà người chơi mở bảng xả mồi: chờ họ, nhưng bỏ quên đó thì hơn chục giây là câu tiếp."""
    lake, f, log = play(rods=12, bags=2, mix={"xanh": 1}, left_open=30)
    gaps = np.diff(lake.when)
    assert lake.rods == 0 and lake.bags == 2 and 20 < max(gaps) < 32 and clean(lake), (gaps, log)


# ---- bịch mồi ----
def test_dem_bich_moi(reader):
    f = fish.Fisher(None, reader)
    assert [f.shelf(real(n)) for n in ("ranh", "ranh-ho-xanh", "ranh-x5", "ranh-cham-do")] == [3, 1, 0, 0]
    assert f.shelf(real("ranh-loi-nhac")) is None   # lời nhắc đè lên thì chưa biết, đừng tưởng là hết
    numbers = [*range(1, 25), 48, 99, 100, 137]
    got = [f.shelf(ho_gia.idle(9, 1, bags=n)) for n in numbers]
    assert all(g in (n, None) for g, n in zip(got, numbers)) and got.count(None) <= 3, got


def test_cau_duoc_bich_moi_thi_bao_chu_khong_xa(play):
    """29/12: "tuyệt đối là không được xả mồi khi chưa cho phép", chỉ báo cho người chơi biết đang có bao nhiêu bịch."""
    lake, f, log = play(rods=9, bags=2, seed=2, mix={"quà": 1, "xanh": 2})
    new = sum(page == "qua" for _, page in lake.catch)
    assert new and lake.bags == f.bags == 2 + new and f.baited == new and lake.rods == 0 and clean(lake), log
    told = [line for line in log if line.startswith("Bạn đang có")]
    assert [int(line.split()[3]) for line in told] == [*range(2, 3 + new)] and all("Tool không tự xả" in line for line in told)
    assert sum("CÂU ĐƯỢC 1 BỊCH MỒI" in line for line in log) == new and any("kg" in line and "bịch mồi" in line for line in log)
    assert f"Bịch mồi: câu được {new}, đang có {2 + new}, tool không xả bịch nào." in log[-1]


def test_ban_tu_xa_moi_thi_tool_dem_lai(play, clock, reader):
    lake, log = Lake(clock, rods=6, bags=5, mix={"xanh": 1}), []
    f = fish.Fisher(lake, reader, log.append)
    note = f.note
    f.note = lambda *a: (note(*a), f.done == 2 and setattr(lake, "bags", 1))
    f.run()
    assert f.bags == 1 and sum(line.startswith("Bạn đang có") for line in log) == 1 and "có 1 bịch mồi" in log[-3], log


@pytest.mark.parametrize("lasts", [20, 90])
def test_ban_dang_mo_bang_moi_thi_tool_dung_cho(play, clock, reader, lasts):
    """Người chơi tự bấm vào ô mồi lúc tool đang câu: để yên cho họ xả. Bỏ quên đó hơn một phút thì đóng lại rồi câu tiếp."""
    lake, log = Lake(clock, rods=4, bags=3, mix={"xanh": 1}), []
    f = fish.Fisher(lake, reader, log.append)
    settle = lake.over
    lake.over = lambda: (settle(), lake.phase == "rảnh" and len(lake.casts) == 2 and not lake.tally["mở"] and (lake.tally.update(["mở"]), lake.go("bảng mồi", lasts)))
    f.run()
    assert lake.tally["mở"] == 1 and log.count("Bạn đang mở bảng mồi câu, tool đứng chờ bạn làm xong.") == 1, log
    assert lake.tally["đóng bảng mồi"] == (lasts > 60) and lake.rods == 0 and f.done == 4 and clean(lake), (lake.tally, log)


def test_vua_bam_bat_dau_con_thay_trang_cua_app_thi_khong_cho(clock):
    """29/12: trang Câu cá của app điện thoại cũng nói về bịch mồi. Nó chưa tắt hẳn thì tool tưởng là bảng mồi câu, đứng chờ một phút."""
    lake, log, page = Lake(clock), [], np.zeros((1600, 900, 3), np.uint8)
    f = fish.Fisher(lake, SimpleNamespace(read=lambda img: [Word("Câu được bịch mồi thì tool báo", 0, 0)] if img is page else []), log.append)
    assert not f.player(page) and not log


def test_khong_bao_gio_bam_trung_o_bich_moi(clock):
    lake = Lake(clock, bags=3)
    f = fish.Fisher(lake, None, print)
    for name in ("ranh", "ranh-ho-xanh", "qua"):   # "qua": hồ đang bị bảng khác làm tối
        f.img = real(name)
        for at in ((804, 1230), (745, 1290), (870, 1160)):
            f.go(at)
    assert not lake.queue
    f.img = real("moc")   # bảng phần thưởng thì chỗ đó là nút Nhận
    f.go((853, 1230))
    assert len(lake.queue) == 1


@pytest.mark.parametrize("text", ["Thả Mồi Câu Độc Quyền Của Felicia", "Xả mồi cho cả đội?", "Dùng 1 mồi câu"])
def test_bang_hoi_xa_moi_thi_chi_duoc_thoat_ra(text):
    img = ho_gia.shop()   # nút xanh ở giữa bảng
    words = [fish.Word(text, 450, 560), fish.Word("Xác Nhận", 450, 1010), fish.Word("Hủy", 450, 1120)]
    assert learn.go_on(img, words) is None and "nút xanh đi tiếp" not in learn.ways(img, words) and "nút Hủy" in learn.ways(img, words)
    assert learn.go_on(img, words[1:]) is words[1]   # bảng không nhắc tới mồi thì vẫn bấm như thường


def test_nhan_qua_moc(play):
    lake, _, _ = play(dict(claim=True), rods=6, gift_every=2, mix={"xanh": 1})
    assert lake.tally["nhận quà"] == 3 and lake.rods == 0 and clean(lake)
    lake, _, _ = play(rods=4, gift_every=2, mix={"xanh": 1})   # không bật thì chỉ câu
    assert lake.tally["nhận quà"] == 0 and lake.rods == 0


@pytest.mark.parametrize("start", ["bản đồ", "chính", "đội hình", "pinball", "màn khác", "tắt", "kết quả", "chờ"])
def test_tu_tim_duong_vao(clock, reader, start):
    lake, log = Lake(clock, rods=2, phase="rảnh" if start in ("kết quả", "chờ") else start, mix={"xanh": 1}), []
    lake.kind = lake.page = "xanh"
    if start in ("kết quả", "chờ"):   # bấm Bắt đầu lúc đang câu dở
        lake.go(start, 3 if start == "chờ" else ho_gia.inf)
    lake.running = start != "tắt"
    fish.Fisher(lake, reader, log.append).run()
    assert lake.rods == 0 and len(lake.casts) == 2 and not lake.tally["thoát nhầm"], log


# ---- chuyện lạ ----
def test_su_kien_chua_mo_thi_cho(play):
    """Màn chính thật chiều 28/12: ô câu cá ghi "Lập Đội" và đếm ngược. Bấm Bắt đầu sớm thì tool chờ, tới giờ tự vào câu."""
    lake, f, log = play(rods=3, phase="chính", early=400, mix={"xanh": 1})
    assert "Sự kiện câu cá còn 15:11:19 nữa mới mở. Bạn cứ để đó, tới giờ tool tự vào câu." in log
    assert not lake.tally["vào sớm"] and not lake.tally["mở game"] and lake.casts == [1, 1, 1] and clean(lake), log


def test_toi_gio_ma_o_su_kien_van_ghi_lap_doi(reader, clock):
    """Hết giờ đếm ngược mà ô vẫn ghi "Lập Đội" (chưa có đội chẳng hạn): vào xem chứ không chờ hoài."""
    f, log = fish.Fisher(None, reader), []
    f.log = log.append
    near = lambda text: [fish.Word("Lập Đội", 90, 30), fish.Word(text, 90, 80)]
    assert f.early(near("01:02:03")) and f.opens - clock.t == pytest.approx(3723 + 30 - 20)
    assert f.early(near("59:00")) and f.opens - clock.t == pytest.approx(3540 + 30 - 20) and len(log) == 1
    clock.t = f.opens - 60
    assert f.early(near("71:59:59")) and f.opens - clock.t == pytest.approx(40)   # đồng hồ mới là lúc sự kiện hết
    clock.t += 41
    assert not f.early(near("71:59:00"))
    assert not fish.Fisher(None, reader).early(near("Kết thúc"))   # không đọc ra giờ thì cứ vào xem


@pytest.mark.parametrize("name, y", [("pinball", 668), ("pinball-2", 512)])
def test_tim_o_su_kien(reader, monkeypatch, name, y):
    f = fish.Fisher(None, reader)
    assert f.entrance(real(name)) == (818, y) and f.entrance(real(name)) is None   # mở nhầm rồi thì không mở lại
    monkeypatch.setattr(fish, "TILES", [np.random.default_rng(1).integers(0, 255, (40, 50, 3), np.uint8)])   # hồ mới, hình con cá khác
    assert abs(fish.Fisher(None, reader).entrance(real(name))[1] - y) < 25


def test_chua_co_su_kien(play):
    lake, _, log = play(phase="pinball", tile=False)
    assert "chưa vào được Cuộc Thi Câu Cá" in log[-2] and not lake.casts


@pytest.mark.parametrize("empty", ["im", "bảng"])
def test_doc_nham_so_can_van_dung_khi_het(play, monkeypatch, empty):
    """Máy đọc không ra số cần: câu tới khi game không cho nữa, hiện bảng mua thì đóng chứ không bấm vào."""
    monkeypatch.setattr(fish.Fisher, "count", lambda self, img: None)
    lake, _, log = play(rods=2, mix={"xanh": 1}, empty=empty)
    assert lake.rods == 0 and "hết cần" in log[-2]
    assert not lake.tally["bấm vào bảng mua"] and not lake.tally["thoát"]


def test_doc_nham_mot_lan_khong_sao(reader, monkeypatch):
    f = fish.Fisher(None, reader)
    f.now, seen = 1, iter([50, 349, 48, None, 46, 145, 144, 143, 0])
    monkeypatch.setattr(f, "number", lambda area: next(seen))
    got = []
    for _ in range(9):
        got.append(f.count(real("ranh")))
        f.open = False
        f.hooked()
    assert got == [50, 49, 48, 47, 46, 45, 144, 143, 142]   # 349 lạc lõng thì bỏ, 145-144 khớp nhau là vừa được thêm cần


def test_tai_khoan_mo_o_may_khac(play, clock, reader):
    """Đang câu mà bạn mở game trên điện thoại: tool dừng nhường. Vừa bấm Bắt đầu mà thấy bảng đó thì vào lại."""
    lake, log = Lake(clock, rods=9, mix={"xanh": 1}), []
    f = fish.Fisher(lake, reader, log.append)
    note = f.note
    f.note = lambda *a: (note(*a), f.done == 2 and lake.go("máy khác"))
    f.run()
    assert f.done == 2 and "máy khác" in log[-2] and not lake.tally["đăng nhập lại"] and not lake.tally["mở game"]
    lake, _, log = play(rods=2, phase="máy khác", mix={"xanh": 1})
    assert lake.tally["đăng nhập lại"] == 2 and lake.rods == 0


def test_mat_mang_thi_bam_nut_cua_bang(clock):
    """Bảng hệ thống khác, như mất mạng: bấm nút của bảng, mãi không tắt thì để phần gỡ kẹt lo."""
    img = real("may-khac")
    words = type("", (), {"line": lambda self, img: ("Thông Báo Hệ Thống", 1), "read": lambda self, img: [fish.Word("Mất kết nối mạng", 450, 700)]})()
    lake, log = Lake(clock, phase="máy khác"), []
    f = fish.Fisher(lake, words, log.append)
    f.open = f.starting = 0
    f.go = lambda at: log.append(at)
    for _ in range(20):
        f.other(img)
    assert log == [climb.RESTART] * 15


def test_game_bi_tat_giua_chung(play, clock, reader):
    lake, log = Lake(clock, rods=5, mix={"xanh": 1}), []
    f = fish.Fisher(lake, reader, log.append)
    note = f.note
    f.note = lambda *a: (note(*a), f.done == 2 and lake.close(None))
    f.run()
    assert lake.rods == 0 and lake.tally["mở game"] == 1 and "Game chưa mở, tool tự mở." in log


class Loading:
    """Máy đọc chữ giả: màn đang tải, số phần trăm nhích dần."""
    def __init__(self, clock):
        self.clock = clock

    def line(self, img):
        return "", 0

    def read(self, img):
        return [fish.Word("Đang tải tài nguyên", 450, 700), fish.Word("Vui lòng chờ", 450, 800), fish.Word(f"{self.clock.t / 3:.0f} MB/900 MB", 450, 900)]


def test_game_dang_tai_ban_moi_thi_khong_tat_di(clock):
    """Ngày mở sự kiện game hay phải tải thêm vài trăm MB: tắt đi mở lại thì không bao giờ tải xong."""
    lake, log = Lake(clock), []
    lake.go("vào", fish.LOST + 60)
    f = fish.Fisher(lake, Loading(clock), log.append)
    f.seen = f.escape.opened = clock.t
    while lake.phase == "vào":
        f.step(lake.screenshot())
    assert lake.running and not log, log


def test_man_dang_chuyen_thi_khong_bam_lung_tung(clock):
    lake, log = Lake(clock), []
    lake.go("vào", 6)
    f = fish.Fisher(lake, Loading(clock), log.append)
    f.seen, f.acted, f.peek = clock.t - 100, clock.t, clock.t + 100   # tìm đường vào sự kiện đã lâu, vừa bấm một nút
    while lake.phase == "vào":
        f.step(lake.screenshot())
    assert not lake.tally["bấm"] and not log, (lake.tally, log)


def test_gia_lap_loi(play):
    lake, f, _ = play(rods=3, errors=(5, 6, 40), mix={"xanh": 1})
    assert lake.rods == 0 and f.done == 3
    _, _, log = play(errors=(-1,))
    assert log[-2] == "Dừng: Giả lập không phản hồi."


def test_ket_mai_mot_khuc(play):
    lake, _, log = play(rods=3, phase="chờ")   # cá không bao giờ cắn: mở lại game một lần rồi câu tiếp
    assert lake.tally["mở game"] == 1 and "Bị kẹt, tool tắt game rồi mở lại." in log


def test_bam_dung_la_dung_ngay(play, clock, reader):
    lake = Lake(clock, rods=9)
    f = fish.Fisher(lake, reader, lambda s: None)
    f.log = lambda s: s.startswith("Lần 1") and f.stop()
    before = f.note
    f.note = lambda *a: (before(*a), setattr(lake, "stop_at", clock.t))
    f.run()
    assert f.done == 1 and clock.t - lake.stop_at < 1


def test_mat_ca_lien_tuc_thi_dung(play, monkeypatch):
    monkeypatch.setattr(fish, "bar", lambda img: None)   # game đổi hình thanh kéo, tool không nhận ra
    lake, _, log = play(rods=9, mix={"tím": 1})
    assert "8 lần liền" in log[-2] and lake.rods == 1


# ---- canh giờ ----
RARE = {"tím": 30, "vàng": 15, "đỏ": 5}


@pytest.mark.parametrize("machine,least", [
    ({}, 1), (dict(lag=(0.2, 0.02)), 0.99), (dict(lag=(0.4, 0.05)), 0.97), (dict(frame=0.12, age=0.06, lag=(0.25, 0.03)), 0.98),
    (dict(spike=0.1), 0.95), (dict(deaf=0.03), 0.99), (dict(speed=444), 0.99), (dict(speed=200), 0.99),
    (dict(quick=0.022, lag=(0.14, 0.015)), 0.99), (dict(quick=0.022, lag=(0.17, 0.03), spike=0.03, long=0.2), 0.97),
    (dict(quick=0.022, lag=(0.16, 0.03), frame=0.045, age=0.02, jerk=0.15), 0.97), (dict(quick=0.022, lag=(0.17, 0.03), frame=0.05, age=0.025, jerk=0.3), 0.97)],
    ids=["LDPlayer 14", "Android 9", "Android 9 máy yếu", "không chụp thẳng được", "hay khựng", "nuốt cú bấm", "chạy nhanh", "chạy chậm", "MuMu", "MuMu máy bận", "MuMu giật", "MuMu giật nhiều"])
def test_canh_vung_vang(clock, monkeypatch, machine, least):
    ho_gia.eyes_off(monkeypatch)
    hits = misses = lost = 0
    for seed in range(4):
        lake = Lake(clock, seed=seed, rods=100, drawn=False, mix=RARE, **machine)
        f = fish.Fisher(lake, None, lambda s: None)
        f.run()
        hits, misses, lost = hits + lake.tally["trúng"], misses + lake.tally["trượt"], lost + lake.tally["mất cá"]
        assert lake.rods == 0 and f.done == len(lake.casts) == 100
    assert lost <= 2 * (least < 0.96) and hits / (hits + misses) >= least, (hits, misses, lost)   # máy hay khựng thì cho mất 2 trên 400 con


REAL_PATH = [(0.0, 499), (0.034, 490), (0.073, 485), (0.121, 470), (0.169, 465), (0.215, 450), (0.258, 431), (0.301, 431), (0.354, 406), (0.407, 397),
             (0.453, 367), (0.508, 367), (0.562, 353), (0.609, 338), (0.652, 318), (0.698, 304), (0.751, 294), (0.807, 284), (0.854, 264), (0.9, 257),
             (0.952, 286), (1.001, 286), (1.056, 296), (1.111, 316), (1.16, 330), (1.213, 330), (1.265, 350), (1.311, 350), (1.43, 389), (1.715, 478),
             (1.76, 478), (1.813, 497), (1.865, 511), (1.918, 531), (1.973, 546), (2.029, 546), (2.09, 565), (2.142, 599), (2.191, 599), (2.234, 639),
             (2.269, 648), (2.32, 663), (2.385, 668), (2.444, 671), (2.502, 641), (2.566, 632), (2.634, 622), (2.693, 607), (2.743, 573), (2.797, 573),
             (2.844, 558)]   # con trượt ở game Trung thật trên MuMu lúc máy bận, 30/12: (giây, chỗ đứng)


def test_con_truot_that_luc_may_bi_giat():
    """Máy bận thì game rớt khung hình: con trượt lúc đứng lúc vọt, chạy chậm hơn mọi khi. Cách đoán theo mấy ảnh cuối bỏ qua nửa số ảnh, chỗ đoán lệch cả trăm điểm."""
    off, blind = [], 0
    for i in range(6, len(REAL_PATH) - 1):
        now, t = fish.glide(REAL_PATH[max(0, i - 20):i + 1]), REAL_PATH[i][0]
        blind += now is None
        for later, x in REAL_PATH[i + 1:] if now else ():
            if 0.1 < later - t < 0.25:   # cú bấm tới nơi vào chừng này
                at = (now[1] + now[0] * (later - t)) % fish.LOOP
                off.append(abs(x - fish.LEFT - min(at, fish.LOOP - at)))
    assert blind < 5 and np.mean(off) < 12 and np.mean(np.array(off) > 30) < 0.03, (blind, np.mean(off), max(off))


def test_khong_kip_thay_bang_thi_khong_bao_mat_ca(play):
    """30/12: lệnh bấm nghẽn 2 giây, bảng quà hiện rồi đóng trong lúc đó, tool báo mất cá. Chưa phải kéo cần thì làm sao mất được."""
    lake, f, log = play(rods=6, mix={"quà": 1}, brief=0.02)
    assert f.done == 6 and not f.lost and f.catch["chưa kịp đọc"], log


def test_con_truot_dung_yen_thi_khong_bam():
    f = fish.Fisher(None, None)
    assert f.due([(i * 0.02, 400) for i in range(9)], 350, 450) is None
    assert f.due([(i * 0.02, 400 + 6 * i) for i in range(9)], 440, 560) is not None


# ---- bản Trung ----
TRUNG = r'''
import os, sys
os.environ["COC_BAN"] = "trung"
import cv2
from coc import fish
from coc.ban import must_be_checked
from coc.learn import about_bait
from coc.vision import Word
sys.path.append("tests")
from doc_nho import quick_reader

anh = {n: cv2.imread(f"tests/anh-that/trung-{n}.jpg") for n in ("ca-ranh", "ca-ky-luc", "ca-khong-ky-luc", "ca-qua", "nha-cau-ca")}   # chụp ở game Trung thật 30/12/2026
class May:
    at = "ca-ranh"
    def screenshot(self): return anh[self.at]
f = fish.Fisher(May(), quick_reader())
must_be_checked("Câu cá")

# hồ: đọc được tên màn, số cần, hệ số nhân, nút xanh, và không có bịch mồi nào
ho = anh["ca-ranh"]
assert f.titled(ho) and fish.button(ho) == "xanh" and f.number(ho[fish.RODS]) == 8175 and f.multiplier(ho) == 1 and f.shelf(ho) == 0
assert not fish.has_gift(ho) and not f.titled(anh["nha-cau-ca"])

# bảng kết quả: có kỷ lục, không kỷ lục (không có tên, độ hiếm nhìn ở quầng sáng), và quà
assert [f.read(anh[n]) for n in ("ca-ky-luc", "ca-khong-ky-luc", "ca-qua")] == [("对虾", 0.05, "cá nhân", "tím"), ("", 0.05, "", "tím"), (None, None, "", "xanh")]
assert [fish.record(t) for t in ("刷新个人纪录！", "刷新团队纪录！", "刷新全服纪录！", "恭喜获得")] == ["cá nhân", "đội", "máy chủ", None]

assert [fish.fish_name(t) for t in ("一竹荚鱼", "竹荚鱼一", "鲢鱼")] == ["竹荚鱼", "竹荚鱼", "鲢鱼"]   # vạch trang trí cạnh tên bị đọc thành chữ 一

# đứng ở màn chính thì tự tìm ra ô sự kiện
May.at = "nha-cau-ca"
x, y = f.entrance(anh["nha-cau-ca"])
assert x == 818 and 600 < y < 720 and f.label(anh["nha-cau-ca"], (735, 1535, 880, 1582), "Trại|Camp")

# bảng mồi: đang mở thì đứng chờ người chơi, không bao giờ bấm
for chu in ("打窝", "通知队友打窝", "使用后可使全队幸运等级+1，持续10分钟"):
    assert about_bait([Word(chu, 700, 900)]), chu
assert not about_bait([Word(t, 0, 0) for t in ("钓鱼大赛", "图鉴", "奖励", "恭喜获得", "开心收下")])
print("ĐẠT")
'''


def test_cau_ca_ban_trung():
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", TRUNG], cwd=REAL.parent.parent, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0 and "ĐẠT" in out.stdout, out.stdout + out.stderr
