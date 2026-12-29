"""Cửa sổ chính: chọn tool bên trái, cài đặt và chạy bên phải. Mở bằng chay.bat."""
import ctypes
import msvcrt
import os
import queue
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

if "--trung" in sys.argv:   # chay-trung.bat, phải đặt trước khi nạp coc
    os.environ["COC_BAN"] = "trung"

from coc.ban import CHECKED, MARK, TRUNG
from coc.device import WAKING, Device, DeviceError, asleep, ld_index, mumu_index, set_up_ld, why_none
from coc.tools import TOOLS
from coc.vision import Reader

ctk.set_appearance_mode("dark")   # không thì máy để Windows giao diện sáng sẽ ra chữ đen trên nền xanh sẫm
BG, CARD, LINE, YELLOW, RED = "#12291f", "#1b382d", "#3d6b57", "#f5bd2f", "#d9534f"
DARK = "#2b2100"   # chữ trên nền vàng
NO_DEVICE = "Chưa thấy giả lập"
LOCKS = Path(tempfile.gettempdir())
LOG = Path(__file__).parent / f"nhat-ky{MARK}.txt"   # chép lại những gì hiện trong ô nhật ký, mỗi lần bấm Bắt đầu là ghi mới
PAST = Path(__file__).parent / f"lich-su{MARK}"      # nhật ký của các lần chạy trước, mỗi lần một tệp, để xem lại lỗi xảy ra lúc nào
KEEP, NOW = 20, "Lần này"


@contextmanager
def only_one(serial):
    """Mỗi giả lập chỉ cho một cửa sổ điều khiển, hai cửa sổ cùng bấm là rối."""
    mumu = mumu_index(serial)
    name = f"ld-{ld_index(serial)}" if mumu is None else f"mumu-{mumu}"   # LDPlayer có khi được gọi bằng hai địa chỉ khác nhau
    with open(LOCKS / f"coc-tool-{name}.lock", "w") as f:
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)   # đóng tệp hay tắt app là tự mở khóa
        except OSError:
            raise RuntimeError("đang có cửa sổ COC Tool khác chạy trên giả lập này, bấm Dừng ở đó trước.") from None
        yield


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        number = Path(__file__).with_name("so-ban.txt")   # chỉ bản tải về mới có, để biết đang chạy bản số mấy
        self.title(("COC Tool - bản Trung" if TRUNG else "COC Tool") + (f" - số {number.read_text().strip()}" if number.exists() else ""))
        self.geometry(f"660x700+{self.winfo_screenwidth() // 2 if TRUNG else 60}+20")   # mở cả hai bản thì hai cửa sổ nằm cạnh nhau
        self.minsize(620, 540)
        self.logs, self.thread, self.runner, self.halt, self.reader = queue.Queue(), None, None, False, None
        self.gui = threading.get_native_id()
        self.found = None   # LDPlayer vừa được tự chỉnh xong, chờ ghi lên ô chọn
        self.file, self.past = None, {}   # tệp nhật ký của lần này; các lần trước: {tên hiện trên ô chọn: tệp}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0)
        side.grid(row=0, column=0, sticky="ns")
        ctk.CTkLabel(side, text="Chọn tool", text_color=YELLOW, font=ctk.CTkFont(size=16, weight="bold")).pack(
            anchor="w", padx=16, pady=(18, 8))
        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.grid(row=0, column=1, sticky="nsew", pady=8)

        top = self.card(self.main)
        top.pack(fill="x", padx=14, pady=6)
        self.device = ctk.CTkComboBox(top, values=[], state="readonly", width=270)
        self.device.pack(side="left", padx=12, pady=12)
        ctk.CTkButton(top, text="Làm mới", width=100, fg_color=LINE, command=self.look).pack(side="right", padx=12)

        place = ctk.CTkFrame(self.main, fg_color="transparent")   # chỗ hiện bảng cài đặt của tool đang chọn
        place.pack(fill="x", padx=14, pady=6)
        self.buttons, self.panels = {}, {}
        for tool in TOOLS:
            self.buttons[tool.name] = ctk.CTkButton(side, text=tool.name, anchor="w", width=140, height=42,
                                                    hover_color=LINE, command=lambda t=tool: self.choose(t))
            self.buttons[tool.name].pack(fill="x", padx=10, pady=3)
            self.panels[tool.name] = self.panel(place, tool)

        row = ctk.CTkFrame(self.main, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=6)
        self.start_btn = ctk.CTkButton(row, text="Bắt đầu", height=42, fg_color=YELLOW, hover_color="#d9a520",
                                       text_color=DARK, command=self.start)
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.stop_btn = ctk.CTkButton(row, text="Dừng", height=42, fg_color=RED, hover_color="#b94340",
                                      state="disabled", command=self.stop)
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(5, 0))

        self.sofar, self.counted = ctk.CTkLabel(self.main, text="", text_color=YELLOW, anchor="w", justify="left", wraplength=440), 0
        self.sofar.pack(fill="x", padx=16)
        row = ctk.CTkFrame(self.main, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 0))
        ctk.CTkLabel(row, text="Nhật ký").pack(side="left")
        self.wipe = ctk.CTkButton(row, text="Xóa lịch sử", width=96, height=26, fg_color=LINE, hover_color=RED, command=self.forget)
        self.wipe.pack(side="right", padx=(8, 0))
        self.pick = ctk.CTkOptionMenu(row, values=[NOW], width=250, height=26, fg_color=LINE, button_color=LINE, button_hover_color=LINE, command=self.show)
        self.pick.pack(side="right")
        self.out, self.old = (ctk.CTkTextbox(self.main, fg_color=CARD, border_color=LINE, border_width=1, wrap="word", state="disabled") for _ in range(2))
        self.out.pack(fill="both", expand=True, padx=14, pady=(4, 6))
        self.look_back()

        self.choose(next(t for t in TOOLS if not TRUNG or t.name in CHECKED))   # bản Trung có tool còn khóa, đừng mở sẵn tool đó
        self.look()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(150, self.poll)

    def card(self, parent):
        return ctk.CTkFrame(parent, fg_color=CARD, border_color=LINE, border_width=1)

    def panel(self, parent, tool):
        """Bảng cài đặt của một tool, dựng từ danh sách ô trong coc/tools.py."""
        box = self.card(parent)
        ctk.CTkLabel(box, text=tool.hint, anchor="w", justify="left", wraplength=410).pack(fill="x", padx=12, pady=(10, 4))
        box.numbers, box.switches = {}, {}
        for key, label, value, *_ in tool.numbers:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=3)
            ctk.CTkLabel(row, text=label).pack(side="left")
            box.numbers[key] = ctk.CTkEntry(row, width=70)
            box.numbers[key].insert(0, str(value))
            box.numbers[key].pack(side="right")
        for key, label, on in tool.switches:
            box.switches[key] = ctk.CTkSwitch(box, text=label, progress_color=YELLOW)
            if on:
                box.switches[key].select()
            box.switches[key].pack(anchor="w", padx=12, pady=(6, 0))
        box.winfo_children()[-1].pack_configure(pady=(6, 12))
        return box

    def choose(self, tool):
        self.tool = tool
        for name, panel in self.panels.items():
            chosen = name == tool.name
            self.buttons[name].configure(fg_color=YELLOW if chosen else "transparent",
                                         text_color=DARK if chosen else "white")
            if chosen:
                panel.pack(fill="x")
            else:
                panel.pack_forget()

    def values(self):
        """Các ô cài đặt của tool đang chọn. Ô nhập sai thì báo lỗi ValueError."""
        box, out = self.panels[self.tool.name], {}
        for key, label, _, low, high in self.tool.numbers:
            text = box.numbers[key].get().strip()
            if not text.isdigit() or not low <= int(text) <= high:
                raise ValueError(f"{label}: nhập số từ {low} đến {high}.")
            out[key] = int(text)
        return out | {key: bool(s.get()) for key, s in box.switches.items()}

    def note(self, text, mode="a"):
        """Ghi một dòng vào nhật ký, từ luồng nào cũng được. Ghi ra tệp ngay: cửa sổ có đứng thì tệp vẫn đủ và đúng giờ."""
        line = f"{time.strftime('%H:%M')} {text}\n"
        for path in filter(None, (LOG, self.file)):
            try:
                with path.open(mode, encoding="utf-8") as f:
                    f.write(line)
            except OSError:   # tệp đang bị chương trình khác giữ thì thôi
                pass
        self.logs.put(line)
        ctypes.windll.user32.PostThreadMessageW(self.gui, 0, 0, 0)   # đánh thức: cửa sổ có lần ngủ quên 9 phút, chờ ai động vào mới vẽ tiếp

    def draw(self):
        lines = ""
        while not self.logs.empty():
            lines += self.logs.get()
        if lines:
            self.out.configure(state="normal")
            self.out.insert("end", lines)
            if float(self.out.index("end")) > 3000:   # treo cả ngày thì ô này dài mãi ra, tệp nhật ký thì vẫn đủ
                self.out.delete("1.0", "1000.0")
            self.out.see("end")
            self.out.configure(state="disabled")

    def count(self):
        """Dòng chữ vàng trên ô nhật ký: từ lúc bấm Bắt đầu tới giờ làm được những gì, khỏi phải kéo nhật ký lên tìm."""
        self.counted = time.time()
        with suppress(Exception):   # tool đang chạy ở luồng khác, có khi đúng lúc nó đổi số: giây sau xem lại
            text = self.runner.summary()
            if text != self.sofar.cget("text"):
                self.sofar.configure(text=text)

    def say(self, text, mode="a"):
        self.note(text, mode)
        self.draw()

    def look_back(self, keep=KEEP):
        """Bày các lần chạy trước lên ô chọn, mới nhất đứng đầu. Chỉ giữ keep lần gần nhất tính cả lần này, cũ hơn thì xóa."""
        files = [p for p in sorted(PAST.glob("*.txt"), reverse=True) if p != self.file]
        left = max(0, keep - bool(self.file))
        for path in files[left:]:
            path.unlink(missing_ok=True)
        self.past = {f"{p.name[9:11]}:{p.name[11:13]}:{p.name[13:15]} {p.name[6:8]}/{p.name[4:6]}  {p.stem[16:]}": p for p in files[:left]}
        self.pick.configure(values=[NOW, *self.past])
        self.wipe.configure(state="normal" if self.past else "disabled")

    def forget(self):
        """Bấm Xóa lịch sử: chỉ còn lại lần này."""
        if messagebox.askyesno("Xóa lịch sử", "Nhật ký của các lần chạy trước sẽ mất, không lấy lại được. Những gì tool đã học vẫn còn. Xóa hết?", parent=self):
            self.look_back(0)
            self.pick.set(NOW)
            self.show(NOW)

    def show(self, name):
        """Xem nhật ký của lần chạy đã chọn. Lần này thì là ô đang chạy."""
        path = self.past.get(name)
        box, other = (self.old, self.out) if path else (self.out, self.old)
        if path:
            self.old.configure(state="normal")
            self.old.delete("1.0", "end")
            self.old.insert("end", path.read_text("utf-8", "replace") if path.exists() else "Không còn tệp này.")
            self.old.see("end")
            self.old.configure(state="disabled")
        other.pack_forget()
        box.pack(fill="both", expand=True, padx=14, pady=(4, 6))

    def refresh(self):
        """Chọn sẵn giả lập có game của bản này, vì có khi hai giả lập cùng mở, mỗi máy chơi một bản. Không có thì trả về lý do."""
        fit, why = {}, None
        try:
            fit = {serial: Device(serial).fit() for serial in Device.list()}
        except (DeviceError, OSError) as e:
            why = str(e)
        found = sorted(fit, key=fit.get, reverse=True)
        self.device.configure(values=found)
        best = fit[found[0]] if found else 0
        self.device.set(found[0] if best > 0 else NO_DEVICE)
        return None if best > 0 else why or (WAKING if best < 0 else why_none(found))

    def look(self):
        if why := self.refresh():
            self.say(why)

    def start(self):
        why = None
        if self.device.get() == NO_DEVICE or Device(self.device.get()).fit() < 1:   # giả lập tắt rồi, hay chỗ đó giờ là máy khác
            why = self.refresh()
        if why and not (asleep(self.device.cget("values")) or why == WAKING and not TRUNG):
            return self.say(why)
        try:
            values = self.values()
        except ValueError as e:
            return self.say(str(e))
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.runner, self.halt = None, False
        self.sofar.configure(text="")
        PAST.mkdir(exist_ok=True)
        self.file = PAST / f"{time.strftime('%Y%m%d-%H%M%S')} {self.tool.name}.txt"
        self.look_back()
        self.pick.set(NOW)
        self.show(NOW)
        self.say(f"--- {self.tool.name} ---", "w")
        self.thread = threading.Thread(target=self.work, args=(self.tool, None if why else self.device.get(), values), daemon=True)
        self.thread.start()

    def work(self, tool, serial, values):
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)   # tool còn chạy thì Windows không tự ngủ, xong việc là thôi
        try:
            if not TRUNG:   # MuMu thì không tự mở lại, vì vào lại game bản Trung là phải gõ mật khẩu
                old, serial = serial, set_up_ld(serial, self.note, lambda: self.halt)
                fit = Device(serial).fit() if serial and serial != old else bool(serial)
                if not self.halt and fit < 1:
                    return self.note(WAKING if fit < 0 else why_none([serial] if serial else []))
                if serial != old:
                    self.found = serial
            if self.halt:
                return self.note("Đã dừng.")
            with only_one(serial):
                self.reader = self.reader or Reader()
                self.runner = tool.make(Device(serial), self.reader, self.note, values)
                if not self.halt:
                    self.runner.run()
        except Exception as e:
            self.note(f"Lỗi: {e}")

    def stop(self):
        self.halt = True
        if self.runner:
            self.runner.stop()

    def poll(self):
        self.draw()
        if self.found:
            self.device.configure(values=[self.found])
            self.device.set(self.found)
            self.found = None
        ended = self.thread and not self.thread.is_alive() and self.logs.empty()
        if self.thread and self.runner and (ended or time.time() > self.counted + 1):
            self.count()
        if ended:
            self.thread = None
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
        self.after(150, self.poll)

    def close(self):
        self.stop()
        if self.thread:   # chờ một chút cho tool chốt kết quả vào nhật ký
            self.thread.join(3)
        self.destroy()


def main():
    for _ in range(3):   # máy đang bận thì có khi Windows đọc hụt một tệp của cửa sổ, mở lại là được
        try:
            return App().mainloop()
        except Exception as e:
            why = e
    ctypes.windll.user32.MessageBoxW(None, f"Tool không mở được: {why}", "COC Tool", 0x10)   # không có cửa sổ đen nên phải tự báo


if __name__ == "__main__":
    main()
