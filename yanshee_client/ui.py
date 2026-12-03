# -*- coding: utf-8 -*-
"""Giao diện Tkinter. Mọi hàm ở đây chỉ chạy trên main thread và chỉ đọc AppState.snapshot()."""
import tkinter as tk
from tkinter import font as tkfont

from .state import guidance

BACKGROUND, PANEL, TEXT, MUTED = "#0b1729", "#14263d", "#f4f8ff", "#a9bdd4"
GOOD, WARNING = "#4ee0ba", "#ffc65c"
REFRESH_MS = 100
FONTS = ("DejaVu Sans", "Noto Sans", "Liberation Sans", "FreeSans", "Segoe UI", "Arial")  # có dấu tiếng Việt
PLACEHOLDER = "Đưa tay vào khung hình và ký"
NOTICE = "Bản thử nghiệm · có thể nhận sai · không dùng cho cấp cứu hay khám chữa bệnh"


MISSING = "Chưa nhận đủ, có thể thiếu ký hiệu"


def join_words(words):
    return " · ".join(word["text"] for word in words)


def describe_history(item):
    """Một dòng lịch sử; câu Gemini vẫn kèm từ gốc và câu thiếu vẫn được báo."""
    line = "{}  {}".format(item["time"], item["text"])
    if item["event"]["source"] in ("gemini", "template"):
        line += "  (từ: {})".format(" · ".join(item["event"]["words"]))
    if item["event"].get("incomplete"):
        line += "  (chưa nhận đủ)"
    return line


def describe_source(item):
    """Cho biết câu đến từ đâu; câu của Gemini luôn kèm các từ gốc."""
    if item["source"] == "gemini":
        return "Từ nhận được: {}  |  Câu do Gemini viết, có thể sai".format(" · ".join(item["words"]))
    if item["source"] == "template":
        return "Từ nhận được: {}  |  Câu theo mẫu, có thể sai".format(" · ".join(item["words"]))
    if item["source"] == "interrupted":
        return "Bị gián đoạn, có thể thiếu từ · chưa ghép thành câu"
    if item.get("incomplete"):
        return MISSING + " · giữ nguyên các từ đã nhận"
    if item["source"] == "words":
        return "Các từ nhận được, chưa ghép thành câu"
    return ""


class MainWindow(object):
    def __init__(self, root, state, on_close, fullscreen=True):
        self._root = root
        self._state = state
        self._on_close = on_close
        self._shown = None  # event_id của câu mới nhất đã hiển thị
        self._shown_words = set()
        self._cache = {}
        self.fullscreen = False

        families = set(tkfont.families(root))
        family = next((name for name in FONTS if name in families), "TkDefaultFont")
        self._fonts = dict((name, tkfont.Font(root=root, family=family, weight=weight)) for name, weight in
                           (("sentence", "bold"), ("status", "bold"), ("history", "normal"), ("small", "normal")))

        root.title("Deaf Contact VietNam")
        root.configure(bg=BACKGROUND)
        root.bind("<F11>", lambda unused: self.set_fullscreen(not self.fullscreen))
        root.bind("<Escape>", lambda unused: self.set_fullscreen(False))
        root.protocol("WM_DELETE_WINDOW", on_close)

        # Thanh nút đặt trước để luôn còn chỗ trên màn hình nhỏ.
        buttons = tk.Frame(root, bg=BACKGROUND)
        buttons.pack(side="bottom", fill="x", padx=12, pady=8)
        self.audio_button = self._button(buttons, "", self._toggle_audio, "left")
        self.clear_button = self._button(buttons, "Xóa màn hình", self._clear, "left")
        self.exit_button = self._button(buttons, "Thoát", on_close, "right")
        self.fullscreen_button = self._button(
            buttons, "Toàn màn hình", lambda: self.set_fullscreen(not self.fullscreen), "right")

        self.banner = self._label(root, "small", WARNING, BACKGROUND)
        self.banner.pack(side="top", fill="x", padx=16, pady=(8, 0))
        self.status = self._label(root, "status", GOOD, BACKGROUND)
        self.status.pack(side="top", fill="x", padx=16, pady=(2, 6))
        self.detail = self._label(root, "small", MUTED, BACKGROUND)
        self.detail.pack(side="bottom", fill="x", padx=16)
        self.history = self._label(root, "history", MUTED, BACKGROUND)
        self.history.pack(side="bottom", fill="x", padx=16, pady=6)
        self.source = self._label(root, "small", WARNING, BACKGROUND)
        self.source.pack(side="bottom", fill="x", padx=16, pady=(4, 0))
        self.sentence = tk.Label(root, fg=TEXT, bg=PANEL, font=self._fonts["sentence"], justify="center")
        self.sentence.pack(side="top", fill="both", expand=True, padx=12)
        self.banner.configure(text=NOTICE)

        for label in (self.banner, self.sentence, self.source, self.status, self.history, self.detail):
            label.bind("<Configure>", self._wrap)
        width, height = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(width, 1024), min(height, 640)
        self._size = None
        self.layout_for(width, height)
        root.geometry("{}x{}".format(width, height))
        root.bind("<Configure>", self._resized)
        if fullscreen:
            self.set_fullscreen(True)
        self.refresh()

    def _label(self, parent, font, color, background):
        return tk.Label(parent, font=self._fonts[font], fg=color, bg=background, anchor="w", justify="left")

    def _button(self, parent, text, command, side):
        button = tk.Button(parent, text=text, command=command, font=self._fonts["small"], fg=TEXT, bg=PANEL,
                           activeforeground=TEXT, activebackground="#24415f", relief="flat", padx=12, pady=6)
        button.pack(side=side, padx=4)
        return button

    @staticmethod
    def _wrap(event):
        width = max(100, event.width - 20)
        if int(str(event.widget.cget("wraplength"))) != width:
            event.widget.configure(wraplength=width)

    def _resized(self, event):
        # Cửa sổ gốc cũng nhận <Configure> của mọi widget con.
        if event.widget is self._root and (event.width, event.height) != self._size:
            self._size = (event.width, event.height)
            self.layout_for(event.width, event.height)

    def layout_for(self, width, height):
        """Cỡ chữ tính bằng pixel (giá trị âm) theo cửa sổ, không phụ thuộc DPI mà HDMI báo về."""
        unit = min(height, width * 0.6)
        for name, share, smallest in (("sentence", 0.15, 40), ("status", 0.045, 18),
                                      ("history", 0.04, 16), ("small", 0.032, 14)):
            self._fonts[name].configure(size=-max(smallest, int(unit * share)))

    def set_fullscreen(self, enabled):
        self.fullscreen = enabled
        self._root.attributes("-fullscreen", enabled)
        self.fullscreen_button.configure(text="Thu nhỏ" if enabled else "Toàn màn hình")

    def _toggle_audio(self):
        self._state.set_audio_enabled(not self._state.audio_enabled)
        self.refresh()

    def _clear(self):
        self._state.clear_history()
        self.refresh()

    def _set(self, widget, **options):
        # Chỉ vẽ lại khi nội dung đổi, để giảm tải cho Raspberry Pi.
        if self._cache.get(widget) != options:
            self._cache[widget] = options
            widget.configure(**options)

    def refresh(self):
        snapshot = self._state.snapshot()
        items, phrases = snapshot["history"], snapshot["phrases"]
        healthy = snapshot["camera"] == "ok" and snapshot["connection"] == "ok"
        self._set(self.status, text=guidance(snapshot), fg=GOOD if healthy else WARNING)
        if phrases:
            current = phrases[-1]
            note = ("Đang ghép câu · dừng ký một lát để hoàn tất" if current["state"] == "receiving"
                    else "Đã nhận xong · đang chờ câu")
            self._set(self.sentence, text=join_words(current["words"]) + " …", fg=WARNING)
            self._set(self.source, text=(MISSING + " · " if current["incomplete"] else "") + note)
        else:
            self._set(self.sentence, text=items[-1]["text"] if items else PLACEHOLDER, fg=TEXT if items else MUTED)
            self._set(self.source, text=describe_source(items[-1]["event"]) if items else "")
        # Các cụm trước vẫn hiện bằng từ đã nhận cho tới khi có câu của chính cụm đó.
        waiting = [join_words(phrase["words"]) + " …  (" + ("chưa nhận đủ, " if phrase["incomplete"] else "")
                   + "đang chờ câu)" for phrase in phrases[:-1]][-2:]
        done = items[-(3 - len(waiting)):] if phrases else items[-4:-1]
        self._set(self.history, text="\n".join([describe_history(item) for item in done] + waiting))
        self._set(self.detail, text=self._detail(snapshot))
        self._set(self.audio_button, text="Đọc tiếng: {}".format("BẬT" if snapshot["audio_enabled"] else "TẮT"))
        self._record_first_display(items)
        words = [word for phrase in phrases for word in phrase["words"]]
        new_words = [word for word in words if word["event_id"] not in self._shown_words]
        self._shown_words = set(word["event_id"] for word in words)
        if new_words:
            self._root.update_idletasks()
            for item in new_words:
                self._state.record_latency("word", item)

    @staticmethod
    def _detail(snapshot):
        parts = [
            "Laptop: " + ("đã kết nối" if snapshot["connection"] == "ok" else "chưa kết nối"),
            "Camera: " + ("hoạt động" if snapshot["camera"] == "ok" else "chưa sẵn sàng"),
        ]
        if snapshot["connection"] == "ok" and snapshot["camera"] == "ok":
            parts.append("Đã thấy tay" if snapshot["hands_visible"] else "Chưa thấy tay trong khung")
        if snapshot["audio_note"]:
            parts.append(snapshot["audio_note"])
        return "  ·  ".join(parts)

    def _record_first_display(self, items):
        ids = [item["event"]["event_id"] for item in items]
        if not ids or ids[-1] == self._shown:
            return
        fresh = items[ids.index(self._shown) + 1:] if self._shown in ids else items
        self._shown = ids[-1]
        self._root.update_idletasks()  # chữ đã vẽ xong rồi mới lấy mốc thời gian
        for item in fresh:
            if not item["event"].get("local"):  # từ giữ lại khi mất phiên không phải câu từ server
                self._state.record_latency("text", item["event"])

    def run(self, stop):
        def tick():
            if stop.is_set():
                self._root.quit()
                return
            self.refresh()
            self._root.after(REFRESH_MS, tick)

        tick()
        self._root.mainloop()


def start_demo(root, window, state):
    """Chỉ để xem giao diện: không mở camera, mạng hay model."""
    window.banner.configure(text="MÔ PHỎNG GIAO DIỆN · không phải kết quả nhận diện")
    root.title("Deaf Contact VietNam - MÔ PHỎNG")
    state.update(connection="ok", phase="waiting_motion")
    script = (("word", ["Tôi"]), ("word", ["Tôi", "Đau bụng"]), ("sentence", ["Tôi", "Đau bụng"]), None)
    counter = [0]

    def step():
        number = counter[0]
        counter[0] += 1
        state.camera_frame()
        entry = script[number % len(script)]
        if entry:
            kind, words = entry
            final = kind == "sentence"
            state.accept([{"event_id": "demo:{}".format(number), "kind": kind, "phrase": number // len(script),
                           "text": "Tôi bị đau bụng." if final else words[-1], "words": words,
                           "source": "gemini" if final else "model", "audio": None,
                           "boundary_ms": 0, "ready_ms": 0}])
            state.take_latency()  # số liệu mô phỏng không được ghi lại
        root.after(1000, step)

    step()
