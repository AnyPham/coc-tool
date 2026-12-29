"""App điện thoại: phần gom vào app và bản vá phải khớp nhau, để người dùng bấm Cập nhật là chỉ tải đúng những tệp vừa đổi."""
import hashlib
import json
import re
import sys
import zipfile

import pytest

from coc.tools import TOOLS

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent.parent / "android"))
import gom  # noqa: E402
import va  # noqa: E402


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    out = tmp_path_factory.mktemp("gom")
    gom.main(out, "game.gia")
    return out


@pytest.fixture(scope="module")
def zipped(box):
    with zipfile.ZipFile(box / "tool.zip") as z:
        return {name: z.read(name) for name in z.namelist()}


def test_danh_sach_cac_ban():
    all_ = gom.versions()
    numbers = [v["so"] for v in all_]
    code = int(re.search(r"versionCode = (\d+)", (gom.ROOT / "android/app/build.gradle.kts").read_text("utf-8"))[1])
    assert numbers == sorted(set(numbers), reverse=True) and all(v["app"] <= v["so"] and v["moi"] and re.fullmatch(r"\d\d/\d\d/20\d\d", v["ngay"]) for v in all_)
    assert all_[0]["app"] <= code <= all_[0]["so"]   # app vừa dựng phải chạy được bản mới nhất, và không mang số lớn hơn bản đó
    assert all("gỡ app" in " ".join(v["moi"]) for v in all_ if v["app"] == v["so"] >= 16)   # máy Xiaomi không cho cài đè: bản nào bắt tải app mới thì phải nhắc


def test_trang_tai_ghi_dung_so_ban_dang_co():
    new = gom.versions()[0]
    assert (gom.ROOT / "README.md").read_text("utf-8").count(f"**Đang là bản {new['so']}, ngày {new['ngay']}.**") == 2


def test_trong_app_co_du_tep_va_khong_lot_tri_nho_cua_may_nay(box, zipped):
    kept = gom.blobs()
    assert {"coc/phone.py", "coc/cac-ban.json", "coc/tools.py", "doi-hinh/da-hoc.json"} <= {*zipped} and not any(n.endswith("kinh-nghiem.json") for n in zipped)
    assert all(zipped[name] == kept[name] for name in gom.LEARNED)   # tool đang chạy ghi vào đây suốt, app lấy bản đã cất
    assert b'"game.gia"' in zipped["coc/ban.py"] and all(re.fullmatch(r"[\w./-]+", name, re.A) for name in zipped)   # tên tệp đưa thẳng vào đường dẫn tải
    number, sign = (box / "tool.txt").read_text().split()
    assert int(number) == gom.versions()[0]["so"] and len(sign) == 40
    assert [t["name"] for t in json.loads((box / "tools.json").read_text("utf-8"))] == [t.name for t in TOOLS]


def test_tep_khong_doi_thi_ban_va_khong_bat_tai_lai(zipped):
    plan = va.plan()
    changed = {*gom.names("diff", "--name-only", "HEAD", "--")}
    same = {name for name in plan["tep"] if name not in changed and name != "coc/ban.py"}   # ban.py đã đổi sang game giả ở trên
    assert len(same) > 200 and all(hashlib.sha256(zipped[name]).hexdigest() == plan["tep"][name] for name in same)
    assert {*plan} == {"ma", "cac-ban", "tool", "tep"} and re.fullmatch(r"[0-9a-f]{40}", plan["ma"])
