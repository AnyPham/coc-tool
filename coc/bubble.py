"""Nút nổi trên game của app điện thoại: kéo đi chỗ nào cũng được, bấm vào thì mở cửa sổ nhỏ để dừng hay đổi qua tool khác, khỏi rời game.

App (Bar.kt) vẽ nút và lời báo, tệp này gắn thêm việc cho chúng từ bên Python: sửa gì ở đây là tới điện thoại bằng bản vá, khỏi gỡ app ra cài lại.
Vì vậy chỗ nào Kotlin để riêng thì phải mở ra bằng inner(). Trang lịch sử trong app cũng được thêm nút xóa theo cách này.

Nút nằm trên game thì trong suốt một phần. Tool biết hình của nút nên trừ được nó ra khỏi ảnh, thấy lại game nằm bên dưới (xem peel).
"""
import sys
import threading
import time
import traceback
from contextlib import suppress
from pathlib import Path

import cv2
import numpy as np
from java import cast, dynamic_proxy, jarray, jclass, jint

KEEP = 20            # giữ lịch sử của chừng này lần chạy gần nhất
FADE = 0.6           # nút nằm trên game thì đậm chừng này phần
SIZE, SLOP = 38, 8   # nút to ít nhất chừng này dp; ngón tay xê dịch quá chừng này dp mới là kéo
OPEN = 20            # cửa sổ nhỏ để đó chừng này giây thì tự đóng, kẻo tool đứng chờ mãi
WRONG = 5            # trừ hình nút mà chừng này lần liền ra màu vô lý thì máy này vẽ nút khác thường
LOGS = "Lịch sử các lần chạy"

View, ViewGroup, Rect = jclass("android.view.View"), jclass("android.view.ViewGroup"), jclass("android.graphics.Rect")
Params, WindowManager = jclass("android.view.WindowManager$LayoutParams"), jclass("android.view.WindowManager")
Look, Color = jclass("vn.coctool.LookKt"), jclass("vn.coctool.Look").INSTANCE
Run, Tools, Saved = jclass("vn.coctool.Run").INSTANCE, jclass("vn.coctool.Tools").INSTANCE, jclass("vn.coctool.Saved")


# ---- tính toán ----
def peel(raw, zoom, left, top, ink):
    """(ảnh raw (RGBA) sau khi trừ hình ink của nút nổi, mấy phần của chỗ đó ra màu vô lý). Nút có góc trái trên ở (left, top) của màn hình thật.

    ink đã nhân sẵn độ đậm: màu thấy được = màu của ink + (1 - độ đậm) * màu của game. zoom: một điểm của ảnh là mấy điểm của màn hình thật.
    """
    h, w = ink.shape[:2]
    x0, y0 = max(0, int(left / zoom) - 1), max(0, int(top / zoom) - 1)
    x1, y1 = min(raw.shape[1], int((left + w) / zoom) + 2), min(raw.shape[0], int((top + h) / zoom) + 2)
    if x1 <= x0 or y1 <= y0:
        return raw, 0
    move = np.float32([[zoom, 0, (x0 + 0.5) * zoom - 0.5 - left], [0, zoom, (y0 + 0.5) * zoom - 0.5 - top]])
    small = cv2.warpAffine(ink, move, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    out = raw.copy()
    part = out[y0:y1, x0:x1, :3]
    game = (part - small[..., :3]) / (1 - small[..., 3:] / 255)
    part[:] = np.clip(game + 0.5, 0, 255)
    return out, np.mean(np.abs(game - 127.5) > 140)


def berth(x, wide, room, holes, edge):
    """Chỗ gần x nhất ở hàng trên cùng: còn room điểm cho nút với lời báo, không đè lên lỗ camera nào. holes: [(trái, phải)]. None nếu không có chỗ."""
    low, high = edge, wide - edge - room
    spots = [min(max(x, low), high), *(a - room for a, _ in holes), *(b for _, b in holes)]
    free = [s for s in spots if low <= s <= high and all(s + room <= a or s >= b for a, b in holes)]
    return min(free, key=lambda s: abs(s - x), default=None)


def trim(folder, keep=KEEP, but=None):
    """Xóa nhật ký các lần chạy cũ, chừa lại keep lần gần nhất và lần đang chạy (but). Trả về số tệp đã xóa."""
    old = [f for f in sorted(Path(folder).glob("*.txt"), reverse=True)[keep:] if str(f) != but]
    for f in old:
        f.unlink(missing_ok=True)
    return len(old)


# ---- nối với Android ----
def inner(thing, name, *value):
    """Đọc một ô mà Kotlin để riêng, có value thì ghi vào."""
    field = thing.getClass().getDeclaredField(name)
    field.setAccessible(True)
    return field.set(thing, *value) if value else field.get(thing)


def safe(do, *args):
    """Android gọi vào đây ở luồng vẽ: để lỗi lọt ra ngoài là sập cả app."""
    try:
        return do(*args)
    except Exception:
        traceback.print_exc()


class Job(dynamic_proxy(jclass("java.lang.Runnable"))):
    def __init__(self, do):
        super().__init__()
        self.do = do

    def run(self):
        safe(self.do)


class Click(dynamic_proxy(jclass("android.view.View$OnClickListener"), jclass("android.content.DialogInterface$OnClickListener"))):
    """Bấm vào một nút, trong cửa sổ hay trong bảng hỏi."""

    def __init__(self, do):
        super().__init__()
        self.do = do

    def onClick(self, *_):
        safe(self.do)


class Finger(dynamic_proxy(jclass("android.view.View$OnTouchListener"))):
    def __init__(self, do):
        super().__init__()
        self.do = do

    def onTouch(self, view, event):
        return bool(safe(self.do, event.getActionMasked(), event.getRawX(), event.getRawY()))


class Change(dynamic_proxy(jclass("android.view.View$OnLayoutChangeListener"), jclass("android.view.View$OnAttachStateChangeListener"))):
    """Nút nổi vừa được xếp lại chỗ, vừa hiện ra hay vừa bị cất đi."""

    def __init__(self, laid, gone):
        super().__init__()
        self.laid, self.gone = laid, gone

    def onLayoutChange(self, *_):
        safe(self.laid)

    def onViewAttachedToWindow(self, view):
        pass

    def onViewDetachedFromWindow(self, view):
        safe(self.gone)


class Bubble:
    def __init__(self, hands):
        self.hands = hands
        self.main = jclass("android.os.Handler")(jclass("android.os.Looper").getMainLooper())
        self.windows = cast(WindowManager, hands.getSystemService("window"))
        self.bar = inner(hands, "bar")
        self.view, self.button, self.text, self.at, self.tall = (inner(self.bar, n) for n in ("view", "button", "text", "at", "tall"))
        self.scale = hands.getResources().getDisplayMetrics().density
        self.size = max(self.tall, self.dp(SIZE))
        self.strip = self.text.getMaxWidth() > 0   # máy có tai thỏ: hàng trên cùng game chừa trống, để được cả lời báo
        self.kept = hands.getSharedPreferences("nut-noi", 0)
        self.up = True         # đang ở hàng trên cùng, nơi app đặt nó
        self.held, self.moved, self.start = False, False, (0, 0)   # ngón tay đang ở trên nút; đang kéo; chạm xuống ở đâu
        self.quiet = 0         # trước lúc này thì nút còn đang vẽ lại, tool khoan nhìn
        self.thin = 0          # tới lúc này thì cú bấm của tool còn lọt qua nút
        self.ink, self.wrong = None, 0   # nút đang nằm trên game: (trái, trên, hình); mấy lần liền trừ nó ra màu vô lý
        self.box = None        # cửa sổ nhỏ đang mở
        self.phone, self.next = None, None   # điện thoại đang được bấm; tool vừa chọn, chạy ngay khi tool này dừng
        self.change, self.pages = Change(self.laid, self.gone), Pages()
        self.do(self.hang)

    def dp(self, v):
        return round(v * self.scale)

    def do(self, act, after=0):
        """Làm ở luồng vẽ của app."""
        self.main.postDelayed(Job(act), after)

    def hang(self):
        self.home = self.at.x, self.at.y
        self.high = self.at.y + self.tall + self.dp(18)   # thả tay cao hơn đây thì nút về hàng trên cùng
        finger = Finger(self.touched)
        self.button.setOnTouchListener(finger)
        self.text.setOnTouchListener(finger)
        self.view.addOnLayoutChangeListener(self.change)
        self.view.addOnAttachStateChangeListener(self.change)
        if hasattr(self.at, "setCanPlayMoveAnimation"):   # từ Android 14: kéo thì nút theo ngay ngón tay, đừng trôi từ từ
            self.at.setCanPlayMoveAnimation(False)
        if self.kept.contains("x"):
            self.rest(self.kept.getInt("x", 0), self.kept.getInt("y", 0))

    def drop(self):
        """Trả nút lại như app làm ra, để phần mới gắn vào."""
        def act():
            self.close()
            self.button.setOnTouchListener(None)
            self.text.setOnTouchListener(None)
            self.view.removeOnLayoutChangeListener(self.change)
            self.view.removeOnAttachStateChangeListener(self.change)
            self.put(*self.home, True)
        self.do(act)
        self.pages.drop(self.hands)

    # ---- chỗ nằm ----
    def screen(self):
        area = self.windows.getMaximumWindowMetrics().getBounds()
        return area.width(), area.height()

    def put(self, x, y, up):
        """Đặt nút ở (x, y). up: nằm hàng trên cùng, kèm lời báo; không thì chỉ còn cái nút, trong suốt một phần."""
        size = self.tall if up else self.size
        if up != self.up or self.at.height != size:
            self.up, self.at.height = up, size
            self.text.setVisibility(0 if up and self.strip else 8)
            box = self.button.getLayoutParams()
            box.width = box.height = size
            self.button.setLayoutParams(box)
            self.view.setAlpha(1.0 if up else FADE)
        self.at.x, self.at.y = int(x), int(y)
        self.ink = None
        if self.view.isAttachedToWindow():
            self.windows.updateViewLayout(self.view, self.at)

    def rest(self, x, y):
        """Thả nút với tâm ở (x, y): gần hàng trên cùng thì về đó, không thì nằm ngay chỗ thả."""
        wide, tall = self.screen()
        if self.strip and y < self.high:
            holes = [(r.left - self.dp(4), r.right + self.dp(4)) for r in self.hands.getCutout().getBoundingRects().toArray()]
            spot = berth(x - self.tall / 2, wide, self.tall + self.text.getMaxWidth(), holes, self.dp(10))
            self.put(self.home[0] if spot is None else spot, self.home[1], True)
        else:
            half, edge = self.size / 2, self.dp(4)
            self.put(min(max(x - half, edge), wide - self.size - edge), min(max(y - half, edge), tall - self.size - edge), False)
        self.quiet = time.time() + 0.4
        self.do(self.laid, 150)   # Android dời nút xong
        self.do(self.laid, 1000)

    def laid(self):
        """Nút vừa nằm yên. Ở hàng trên cùng thì app tô đen chỗ đó trong ảnh như cũ; nằm trên game thì ghi lại hình của nó để trừ ra."""
        w, h, at = self.view.getWidth(), self.view.getHeight(), jarray(jint)(2)
        if self.held or not w or not self.view.isAttachedToWindow():
            return
        self.view.getLocationOnScreen(at)
        if self.up:
            return inner(self.bar, "place", Rect(at[0], at[1], at[0] + w, at[1] + h))
        bitmap = jclass("android.graphics.Bitmap").createBitmap(w, h, jclass("android.graphics.Bitmap$Config").ARGB_8888)
        self.view.draw(jclass("android.graphics.Canvas")(bitmap))
        data = jclass("java.nio.ByteBuffer").allocate(4 * w * h)
        bitmap.copyPixelsToBuffer(data)
        self.ink = at[0], at[1], np.frombuffer(data.array(), np.uint8).reshape(h, w, 4).astype(np.float32) * FADE
        inner(self.bar, "place", Rect())
        # Nút sát mép màn hình: kéo nó thì đừng thành cử chỉ quay lại của Android.
        self.view.setSystemGestureExclusionRects(jclass("java.util.Collections").singletonList(Rect(0, 0, w, h)))

    def gone(self):
        """App vừa cất nút đi."""
        self.held = False
        self.close()

    # ---- ngón tay ----
    def touched(self, act, x, y):
        if self.thin:   # cú bấm của tool, lẽ ra phải lọt qua nút
            return True
        if act == 0:
            self.held, self.moved, self.start = True, False, (x, y)
        elif act == 2 and (self.moved or abs(x - self.start[0]) + abs(y - self.start[1]) > self.dp(SLOP)):
            self.moved = True
            self.put(x - self.size / 2, y - self.size / 2, False)
        elif act in (1, 3):   # nhấc tay; bị Android cắt ngang
            try:
                if self.moved:
                    self.rest(x, y)
                    self.kept.edit().putInt("x", int(x)).putInt("y", int(y)).apply()
                elif act == 1 and not self.box:
                    self.open()
            finally:
                self.held = False
        return True

    # ---- cửa sổ nhỏ ----
    def open(self):
        on, wide, tall = Run.getTool(), *self.screen()
        width = min(self.dp(290), wide - self.dp(24))
        views = [self.words(f"{on} đang tạm nghỉ" if on else "Chọn tool để chạy", 17, Color.getYELLOW(), True)]
        if on:
            for text, color, most in ((self.tally(), Color.getYELLOW(), 5), (Run.getLast(), Color.getSOFT(), 3)):
                if text:
                    views.append(Look.at(line := self.words(text, 13.5, color), -1, -2, 0.0, 4, 0, 0))
                    line.setMaxLines(most)
            views += [Look.at(self.row(
                Look.at(self.press("Dừng", Color.getRED(), Color.getTEXT(), self.stop), 0, -2, 1.0, 0, 0, 5),
                Look.at(self.press("Chạy tiếp", Color.getYELLOW(), Color.getDARK(), self.close), 0, -2, 1.0, 0, 5, 0)), -1, -2, 0.0, 10, 0, 0),
                Look.at(self.words("Hoặc đổi qua tool khác:", 13.5, Color.getSOFT()), -1, -2, 0.0, 12, 0, 0)]
        for tool in Tools.all(self.hands).toArray():
            views.append(Look.at(self.line(tool.getName(), tool.getIcon(), tool.getName() == on), -1, -2, 0.0, 8, 0, 0))
        more = self.words("Mở COC Tool", 14, Color.getSOFT())
        more.setGravity(17)
        more.setPadding(0, self.dp(12), 0, self.dp(2))
        more.setOnClickListener(Click(self.app))
        card = Look.card(self.hands, jarray(View)([*views, Look.at(more, -1, -2, 0.0, 0, 0, 0)]), Color.getYELLOW())
        card.setClickable(True)
        spec = jclass("android.view.View$MeasureSpec")
        card.measure(spec.makeMeasureSpec(width, spec.EXACTLY), spec.makeMeasureSpec(0, spec.UNSPECIFIED))
        high, gap = card.getMeasuredHeight(), self.dp(6)
        below, place = self.at.y + self.view.getHeight() + gap, jclass("android.widget.FrameLayout$LayoutParams")(width, high)
        place.leftMargin = min(max(self.at.x, gap), wide - width - gap)
        place.topMargin = below if below + high < tall - gap else max(gap, self.at.y - high - gap)
        # Tấm nền mờ phủ cả màn hình: chạm ra ngoài cửa sổ là đóng nó, cú chạm không lọt xuống game.
        box = jclass("android.widget.FrameLayout")(self.hands)
        box.setBackgroundColor(0x66000000)
        box.setOnTouchListener(Finger(lambda act, *_: act == 0 or self.close() or True))
        box.addView(card, place)
        at = Params(-1, -1, Params.TYPE_ACCESSIBILITY_OVERLAY, Params.FLAG_NOT_FOCUSABLE | Params.FLAG_LAYOUT_IN_SCREEN | Params.FLAG_LAYOUT_NO_LIMITS, -3)
        at.layoutInDisplayCutoutMode = self.at.layoutInDisplayCutoutMode
        at.setFitInsetsTypes(0)
        self.windows.addView(box, at)
        self.box = box
        self.do(lambda: self.box == box and self.close(), 1000 * OPEN)

    def tally(self):
        """Từ lúc bấm Bắt đầu tới giờ tool làm được những gì, như câu kết quả lúc dừng."""
        with suppress(Exception):   # tool còn đang nạp, hay đúng lúc nó đang đổi số
            return self.phone.job.summary()

    def close(self):
        box, self.box = self.box, None
        if box:
            self.windows.removeView(box)

    def words(self, text, size, color, bold=False):
        return Look.words(self.hands, text, float(size), color, bold)

    def row(self, *views):
        return Look.row(self.hands, jarray(View)(views))

    def press(self, text, color, ink, act):
        """Một nút bấm."""
        round_ = float(self.dp(12))
        out = self.words(text, 16, ink, True)
        out.setGravity(17)
        out.setMinHeight(self.dp(44))
        out.setBackground(Look.press(Look.shape(color, round_, None, 0), round_))
        out.setOnClickListener(Click(act))
        return out

    def line(self, name, icon, on):
        """Một tool trong danh sách."""
        round_ = float(self.dp(12))
        out = self.row(Look.icon(self.hands, icon, 24, None), Look.at(self.words(name, 16, Color.getTEXT(), True), 0, -2, 1.0, 0, 12, 8),
                       self.words("Đang chạy" if on else "Bật", 13.5, Color.getYELLOW() if on else Color.getSOFT()))
        out.setPadding(self.dp(12), self.dp(10), self.dp(12), self.dp(10))
        out.setBackground(Look.press(Look.shape(Color.getBG(), round_, Color.getLINE(), self.dp(1)), round_))
        out.setOnClickListener(Click(lambda: self.pick(name)))
        return out

    def app(self):
        self.close()
        go = jclass("android.content.Intent")(self.hands, jclass("vn.coctool.MainActivity"))
        self.hands.startActivity(go.addFlags(0x10000000))   # FLAG_ACTIVITY_NEW_TASK

    def stop(self):
        self.close()
        Run.stop()

    # ---- đổi tool ----
    def pick(self, name):
        """Bấm một tool trong cửa sổ nhỏ."""
        self.close()
        on = Run.getTool()
        if name == on:
            return
        if on and self.phone and self.filming():   # đang quay màn hình rồi thì đổi luôn, khỏi hỏi lại
            self.next = name
            self.hands.say(f"Đang đổi qua {name}…")
            self.phone.stop()
            return

        def start():
            for _ in range(150):   # chờ tool đang chạy dừng hẳn
                if not Run.getTool():
                    Saved(self.hands).setRecent(name)
                    return self.do(lambda: Run.again(self.hands))
                time.sleep(0.2)
        if on:
            Run.stop()
        threading.Thread(target=safe, args=(start,), daemon=True).start()

    def filming(self):
        field = self.hands.getClass().getClassLoader().loadClass("vn.coctool.Eye").getDeclaredField("camera")
        field.setAccessible(True)
        return field.get(None) is not None

    def turn(self):
        """Tool vừa dừng để đổi qua tool khác: mở nhật ký mới, trả về (tên, các ô cài đặt) của tool đó, (None, None) nếu là dừng thật."""
        name, self.next = self.next, None
        tool = next((t for t in Tools.all(self.hands).toArray() if t.getName() == name), None)
        if not tool:
            return None, None
        saved, old = Saved(self.hands), Run.getTool()
        saved.setRecent(name)
        begin = jclass("vn.coctool.Past").Companion.getFORM().format(jclass("java.util.Date")())
        file = Path(self.folder(), f"{begin}.txt")
        file.write_text(name + "\n", "utf-8")
        for field, value in (("log", jclass("java.io.File")(str(file))), ("result", ""), ("unread", False), ("tool", name)):
            inner(Run, field, value)
        self.hands.say(f"Bản {jclass('vn.coctool.Brain').INSTANCE.version(self.hands)}, đổi từ {old} qua.")
        self.trim()
        return name, saved.values(tool)

    def folder(self):
        return Path(str(self.hands.getFilesDir().getPath()), "lich-su")

    def trim(self):
        log = Run.getLog()
        trim(self.folder(), but=log and str(log.getPath()))

    # ---- tool đang chạy hỏi ----
    def taken(self):
        """Người dùng đang cầm nút hay đang mở cửa sổ nhỏ: tool khoan nhìn, khoan bấm."""
        return bool(self.held or self.box or time.time() < self.quiet)

    def through(self, raw, zoom):
        """Ảnh vừa chụp, đã trừ hình của nút nổi."""
        ink = self.ink
        if ink is None:
            return raw
        out, share = peel(raw, zoom, *ink)
        self.wrong = self.wrong + 1 if share > 0.1 else 0
        if self.wrong == WRONG:
            self.hands.say("Điện thoại này vẽ nút nổi khác thường, che mất game nên tool đưa nút về góc trên.")
            self.do(lambda: self.put(*self.home, True))
            self.do(self.laid, 150)
        return out

    def under(self, strokes):
        """Tool sắp vẽ các nét này. Có nét nào trúng nút nổi thì cho nó lọt qua nút xuống game, một lát sau nút mới nhận ngón tay lại."""
        x0, y0, near = self.at.x, self.at.y, self.dp(4)
        x1, y1 = x0 + self.view.getWidth(), y0 + self.view.getHeight()
        if not any(x0 - near < x < x1 + near and y0 - near < y < y1 + near for _, _, *spots in strokes for x, y in zip(spots[::2], spots[1::2])):
            return
        long = (strokes[-1][0] - strokes[0][0] + strokes[-1][1]) / 1000
        fresh, self.thin, done = not self.thin, time.time() + long + 1, threading.Event()

        def flag(on):
            self.at.flags = self.at.flags | 16 if on else self.at.flags & ~16   # FLAG_NOT_TOUCHABLE
            if self.view.isAttachedToWindow():
                self.windows.updateViewLayout(self.view, self.at)
            done.set()

        def back():
            left = self.thin - time.time()
            if left > 0:
                return self.do(back, int(1000 * left) + 50)
            self.thin = 0
            flag(False)
        if fresh:
            self.do(lambda: flag(True))
            self.do(back, 1000)
            done.wait(1)
            time.sleep(0.1)   # Android cần vài khung hình mới đổi xong


# ---- trang lịch sử trong app ----
class Pages(dynamic_proxy(jclass("android.app.Application$ActivityLifecycleCallbacks"), jclass("android.view.ViewGroup$OnHierarchyChangeListener"))):
    """App mở trang nào thì Android báo vào đây. Trang lịch sử thì thêm nút xóa."""
    locals().update({f"onActivity{when}{what}": lambda self, *_: None for when in ("", "Pre", "Post")   # Android báo đủ các chuyện, chỉ cần một
                     for what in ("Created", "Started", "Resumed", "Paused", "Stopped", "SaveInstanceState", "Destroyed")})

    def onActivityResumed(self, activity):
        safe(self.watch, activity)

    def watch(self, activity):
        activity.findViewById(jclass("android.R$id").content).getChildAt(0).setOnHierarchyChangeListener(self)

    def onChildViewAdded(self, room, scroll):
        safe(self.look, scroll)

    def onChildViewRemoved(self, room, scroll):
        pass

    def drop(self, hands):
        hands.getApplication().unregisterActivityLifecycleCallbacks(self)

    def look(self, scroll):
        page, activity = scroll.getChildAt(0), scroll.getContext()
        title = page.getChildAt(0)
        if not isinstance(title, ViewGroup) or str(title.getChildAt(1).getText()) != LOGS:
            return
        page.getChildAt(1).setText(f"Lần mới nhất nằm trên cùng, bấm vào để xem lại. App giữ {KEEP} lần gần nhất, cũ hơn thì tự xóa.")
        if Run.past(activity).isEmpty():
            return
        scale = activity.getResources().getDisplayMetrics().density
        clear = Look.words(activity, "Xóa hết lịch sử", 16.0, Color.getTEXT(), True)
        clear.setGravity(17)
        clear.setMinHeight(round(46 * scale))
        clear.setBackground(Look.press(Look.shape(Color.getCARD(), 12 * scale, Color.getLINE(), round(scale)), 12 * scale))
        clear.setOnClickListener(Click(lambda: self.ask(activity)))
        page.addView(Look.at(clear, -1, -2, 0.0, 14, 0, 0), 2)

    def ask(self, activity):
        style = jclass("android.R$style").Theme_DeviceDefault_Dialog_Alert
        jclass("android.app.AlertDialog$Builder")(activity, style).setTitle("Xóa hết lịch sử?") \
            .setMessage("Nhật ký của mọi lần chạy sẽ mất, không lấy lại được. Những gì tool đã học vẫn còn.") \
            .setPositiveButton("Xóa hết", Click(lambda: self.clear(activity))).setNegativeButton("Thôi", None).show()

    def clear(self, activity):
        log = Run.getTool() and Run.getLog()   # lần đang chạy thì chừa lại
        trim(Path(str(activity.getFilesDir().getPath()), "lich-su"), 0, log and str(log.getPath()))
        draw = activity.getClass().getDeclaredMethod("draw")
        draw.setAccessible(True)
        draw.invoke(activity)


def attach(hands):
    """Nút nổi của dịch vụ hands. Gọi lúc bắt đầu mỗi lần chạy; vừa vá xong thì gỡ phần cũ ra rồi gắn phần mới."""
    old = getattr(sys, "coc_bubble", None)   # để ở sys thì vá xong, nạp lại tệp này vẫn còn thấy
    if not (type(old) is Bubble and old.hands == hands):
        if old:
            safe(old.drop)
        old = sys.coc_bubble = Bubble(hands)
        hands.getApplication().registerActivityLifecycleCallbacks(old.pages)
    old.next, old.held = None, False
    old.trim()
    old.do(old.laid)   # app vừa đổi nút vàng thành nút đỏ
    return old
