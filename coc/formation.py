"""Đội hình từng ải lấy từ critterformations.com, lưu lại để không tải nhiều lần."""
import html
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from .ban import MARK
from .device import NO_WINDOW

SITE = "https://critterformations.com"
HERE = Path(__file__).parent.parent / "doi-hinh"


def _get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            return r.read()
    except OSError:   # Windows mới cài chưa có đủ chứng chỉ cho Python: nhờ curl có sẵn của Windows, nó tự lấy chứng chỉ còn thiếu
        out = subprocess.run(["curl", "-sfL", "-m", "20", "-A", "Mozilla/5.0", url], capture_output=True, creationflags=NO_WINDOW)
        if out.returncode:
            raise
        return out.stdout


def parse(page):
    """{"21-73": [{"level", "team": [[tên, bậc, hàng, cột]]}]}, hàng và cột đếm từ 1."""
    out = {}
    for art in re.findall(r'<article class="stage".*?</article>', page, re.S):
        chapter = re.search(r'data-chapter="(\d+)"', art)[1]
        stages = re.search(r'data-stages="([\d,]+)"', art)[1].split(",")
        level = re.search(r"Lv\.(\d+)", art)
        team = [[html.unescape(n), int(t), int(r), int(c)] for n, t, r, c in
                re.findall(r'title="([^"]+?) · T(\d) · hàng (\d), cột (\d)"', art)]
        for s in stages:
            out.setdefault(f"{chapter}-{s}", []).append({"level": level and int(level[1]), "team": team})
    return out


def chapter(n, days=7):
    f = HERE / f"chuong-{n}{MARK}.json"
    if f.exists() and time.time() - f.stat().st_mtime < days * 86400:
        return json.loads(f.read_text("utf-8"))
    try:
        page = _get(f"{SITE}/vi/chapter/{n}/").decode("utf-8")
    except OSError:
        if f.exists():   # mất mạng thì dùng bản cũ
            return json.loads(f.read_text("utf-8"))
        raise
    data = parse(page)
    for src in sorted(set(re.findall(r'src="(/sprites/[\w-]+\.png)"', page))):
        img = HERE / "thu" / src.split("/")[-1]
        if not img.exists():
            img.write_bytes(_get(SITE + src))
            time.sleep(0.1)
    if data:
        f.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    return data


def forget(stage):
    """Qua ải rồi thì xóa đội hình đã tải của ải đó và các ải trước, chỉ giữ thứ còn dùng."""
    done = tuple(int(n) for n in stage.split("-"))
    for f in HERE.glob("*.json"):
        m = re.fullmatch(rf"(?:chuong|khac)-(\d+)-?(\d*){MARK}", f.stem)   # bản kia có thể đang chạy ở ải khác, đừng xóa tệp của nó
        if m and (int(m[1]), int(m[2] or 99)) <= done:   # tệp của cả chương thì tính là ải cuối chương
            f.unlink()


def others(stage):
    """Đội hình khác của ải trên tatariwiki.com, cùng kiểu với chapter()."""
    f = HERE / f"khac-{stage}{MARK}.json"
    if f.exists():
        return json.loads(f.read_text("utf-8"))
    page = _get("https://tatariwiki.com/campaign/" + stage.replace("-", "/")).decode("utf-8").replace('\\"', '"')
    start, teams = page.find('"lineups":['), []
    if start >= 0:
        for x in json.JSONDecoder().raw_decode(page[start + 10:])[0]:
            if not x.get("loss") and len(x["units"]) >= 12:
                teams.append({"level": x.get("player"), "team": [[u["slug"], 0, u["row"], u["col"]] for u in x["units"]]})
    f.write_text(json.dumps(teams), "utf-8")
    return teams
