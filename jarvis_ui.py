import ctypes
from datetime import datetime
import math
import os
import threading
import tkinter as tk
import keyboard
from PIL import Image, ImageDraw
import pystray
import jarvis

ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "jarvis.ico")

BG_COLOR = "#06090e"
PANEL_COLOR = "#0d131c"
BORDER_COLOR = "#1f3a4d"
TEXT_PRIMARY = "#e6f1ff"
TEXT_MUTED = "#6e8499"
PLACEHOLDER_TEXT = "Type a command..."

STATUS_THEME = {
    "Listening": "#00d4ff",
    "Processing": "#f5a623",
    "Speaking": "#00f5b8",
    "Sleeping (Gaming Mode)": "#3b4b5c",
    "Stopped": "#3b4b5c",
}


class JarvisHUD:
    def __init__(self, root):
        self.root = root
        self.root.title("Echo")
        self.root.configure(bg=BG_COLOR)
        self.root.geometry("460x640")
        self.root.resizable(False, False)
        if os.path.exists(ICON_PATH):
            try:
                self.root.iconbitmap(ICON_PATH)
            except Exception:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", self.on_barge_in)

        self.tray_icon = None
        self.hotkey_handle = None
        self.current_status = "Stopped"
        self.status_var = tk.StringVar(value="STARTING")
        self.you_var = tk.StringVar(value="YOU: -")
        self.jarvis_var = tk.StringVar(value="ECHO: Ready")
        self.stats_var = tk.StringVar(value="Whisper: - | Ollama: - | TTS: -")
        self.always_on_top = False
        self.has_placeholder = True
        self.last_logged_command = None
        self.last_logged_reply = None
        self.history = []
        self.log_window = None
        self.log_text = None

        self.drag_x = 0
        self.drag_y = 0
        self.angle_y = 0.0
        self.angle_x = 0.28
        self.ring_angle_1 = 0.0
        self.ring_angle_2 = 0.0
        self.pulse_phase = 0.0

        self.sphere_points = []
        self.dot_items = []
        self.ring1_items = []
        self.ring2_items = []
        self.inner_ring_item = None
        self.tick_items = []

        self._build_ui()
        self._apply_dark_title_bar()
        self._init_sphere()
        self._animate_hud()
        self._start_tray()
        self._register_hotkey()
        self._start_worker()

    def _build_ui(self):
        outer = tk.Frame(
            self.root,
            bg=BG_COLOR,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=16,
            pady=12,
        )
        outer.pack(fill=tk.BOTH, expand=True)

        top_bar = tk.Frame(outer, bg=BG_COLOR)
        top_bar.pack(fill=tk.X, pady=(0, 6))
        self._bind_drag(top_bar)

        title_lbl = tk.Label(
            top_bar,
            text="E.C.H.O",
            bg=BG_COLOR,
            fg="#00d4ff",
            font=("Consolas", 12, "bold"),
        )
        title_lbl.pack(side=tk.LEFT)
        self._bind_drag(title_lbl)

        win_controls = tk.Frame(top_bar, bg=BG_COLOR)
        win_controls.pack(side=tk.RIGHT)

        self.lang_btn = self._make_pill(win_controls, "EN", self.toggle_language)
        self.lang_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.log_btn = self._make_pill(win_controls, "Log", self.toggle_log)
        self.log_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.pin_btn = self._make_pill(win_controls, "Pin", self.toggle_always_on_top)
        self.pin_btn.pack(side=tk.LEFT, padx=(0, 6))

        self._make_pill(win_controls, "_", self.on_minimize).pack(side=tk.LEFT, padx=(0, 6))
        self._make_pill(win_controls, "×", self.on_close, fg="#ff6b6b").pack(side=tk.LEFT)

        self.canvas = tk.Canvas(
            outer,
            width=340,
            height=320,
            bg=BG_COLOR,
            highlightthickness=0,
        )
        self.canvas.pack(pady=(2, 4))
        self._bind_drag(self.canvas)

        status_frame = tk.Frame(outer, bg=BG_COLOR)
        status_frame.pack(fill=tk.X, pady=(0, 8))

        self.status_lbl = tk.Label(
            status_frame,
            textvariable=self.status_var,
            bg=BG_COLOR,
            fg="#00d4ff",
            font=("Consolas", 10, "bold"),
        )
        self.status_lbl.pack()

        preview_frame = tk.Frame(
            outer,
            bg=PANEL_COLOR,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        preview_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            preview_frame,
            textvariable=self.you_var,
            bg=PANEL_COLOR,
            fg=TEXT_MUTED,
            font=("Consolas", 9),
            anchor="center",
            justify=tk.CENTER,
            wraplength=400,
        ).pack(fill=tk.X, pady=(0, 3))

        tk.Label(
            preview_frame,
            textvariable=self.jarvis_var,
            bg=PANEL_COLOR,
            fg=TEXT_PRIMARY,
            font=("Consolas", 9),
            anchor="center",
            justify=tk.CENTER,
            wraplength=400,
        ).pack(fill=tk.X)

        input_row = tk.Frame(outer, bg=BG_COLOR)
        input_row.pack(fill=tk.X, pady=(0, 10))

        self.input_entry = tk.Entry(
            input_row,
            bg=PANEL_COLOR,
            fg=TEXT_MUTED,
            insertbackground=TEXT_PRIMARY,
            highlightbackground=BORDER_COLOR,
            highlightcolor="#00d4ff",
            highlightthickness=1,
            relief=tk.FLAT,
            font=("Consolas", 10),
        )
        self.input_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, ipady=7, padx=(0, 8))
        self.input_entry.insert(0, PLACEHOLDER_TEXT)
        self.input_entry.bind("<FocusIn>", self._on_entry_focus_in)
        self.input_entry.bind("<FocusOut>", self._on_entry_focus_out)
        self.input_entry.bind("<Return>", self.on_send)

        self._make_action_btn(input_row, "Send", "#0d3b52", "#00d4ff", self.on_send).pack(
            side=tk.RIGHT
        )

        controls = tk.Frame(outer, bg=BG_COLOR)
        controls.pack(fill=tk.X, pady=(0, 8))

        self._make_action_btn(
            controls, "Start / Wake", "#0b2e26", "#00f5b8", self.on_start
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 6))
        self._make_action_btn(
            controls, "Stop / Pause", PANEL_COLOR, TEXT_PRIMARY, self.on_stop
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=3)
        self._make_action_btn(
            controls, "Gaming Mode", "#10253b", "#58a6ff", self.on_gaming_mode
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(6, 0))

        tk.Label(
            outer,
            textvariable=self.stats_var,
            bg=BG_COLOR,
            fg=TEXT_MUTED,
            font=("Consolas", 8),
            anchor="center",
        ).pack(fill=tk.X, pady=(2, 0))

    def _make_pill(self, parent, text, command, fg=TEXT_MUTED):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=PANEL_COLOR,
            fg=fg,
            activebackground=BORDER_COLOR,
            activeforeground=TEXT_PRIMARY,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=2,
            font=("Consolas", 8, "bold"),
            cursor="hand2",
        )

    def _make_action_btn(self, parent, text, bg, fg, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=BORDER_COLOR,
            activeforeground=TEXT_PRIMARY,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            relief=tk.FLAT,
            bd=0,
            padx=10,
            pady=7,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )

    def _bind_drag(self, widget):
        widget.bind("<ButtonPress-1>", self._start_drag)
        widget.bind("<B1-Motion>", self._on_drag)

    def _start_drag(self, event):
        self.drag_x = event.x_root - self.root.winfo_x()
        self.drag_y = event.y_root - self.root.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self.drag_x
        y = event.y_root - self.drag_y
        self.root.geometry(f"+{x}+{y}")

    def _init_sphere(self):
        cx, cy = 170, 160
        self.canvas.create_oval(
            cx - 140, cy - 140, cx + 140, cy + 140, outline="#132230", width=1
        )
        for i in range(24):
            angle = (2 * math.pi * i) / 24
            is_cardinal = i % 6 == 0
            r_in = 131 if is_cardinal else 137
            r_out = 146 if is_cardinal else 142
            self.canvas.create_line(
                cx + r_in * math.cos(angle),
                cy + r_in * math.sin(angle),
                cx + r_out * math.cos(angle),
                cy + r_out * math.sin(angle),
                fill="#27475e" if is_cardinal else "#162a3a",
                width=1,
            )

        self.lat_steps = 7
        self.lon_steps = 14
        self.sphere_points = []
        for i in range(1, self.lat_steps):
            phi = (math.pi * i) / self.lat_steps - math.pi / 2
            for j in range(self.lon_steps):
                theta = (2 * math.pi * j) / self.lon_steps
                x = math.cos(phi) * math.cos(theta)
                y = math.sin(phi)
                z = math.cos(phi) * math.sin(theta)
                self.sphere_points.append((x, y, z))

    def _lerp_color(self, c1, c2, t):
        t = max(0.0, min(1.0, t))
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _draw_segmented_ring(self, radius, tilt_x, tilt_z, spin, cx, cy, color):
        segments = 36
        cos_tx, sin_tx = math.cos(tilt_x), math.sin(tilt_x)
        cos_tz, sin_tz = math.cos(tilt_z), math.sin(tilt_z)
        pts = []
        for i in range(segments):
            a = (2 * math.pi * i) / segments + spin
            x = radius * math.cos(a)
            z = radius * math.sin(a)
            y1 = -z * sin_tx
            z1 = z * cos_tx
            x2 = x * cos_tz - y1 * sin_tz
            y2 = x * sin_tz + y1 * cos_tz
            scale = 340.0 / (340.0 + z1)
            pts.append((cx + x2 * scale, cy + y2 * scale, z1))
        for i in range(segments):
            if i % 3 == 2:
                continue
            x0, y0, z0 = pts[i]
            x1, y1, _ = pts[(i + 1) % segments]
            t = max(0.0, min(1.0, (radius - z0) / (2.0 * radius)))
            seg_color = self._lerp_color("#12202e", color, 0.35 + 0.65 * t)
            self.canvas.create_line(x0, y0, x1, y1, fill=seg_color, width=1, tags="dyn")
        for marker_idx in (0, segments // 2):
            mx, my, _ = pts[marker_idx]
            self.canvas.create_oval(
                mx - 2.2, my - 2.2, mx + 2.2, my + 2.2, fill=color, outline="", tags="dyn"
            )

    def _animate_hud(self):
        if self.root.state() in ("withdrawn", "iconic"):
            self.root.after(200, self._animate_hud)
            return
        status = self.current_status
        color = STATUS_THEME.get(status, "#3b4b5c")
        cx, cy = 170, 160

        if status == "Listening":
            self.angle_y += 0.022
            self.ring_angle_1 += 0.014
            self.ring_angle_2 -= 0.011
            self.pulse_phase += 0.07
            sphere_r = 74.0
            ring_scale = 1.0
            inner_r = 96 + 3 * math.sin(self.pulse_phase)
            ripple_r = None
        elif status == "Processing":
            self.angle_y += 0.068
            self.ring_angle_1 += 0.052
            self.ring_angle_2 -= 0.044
            self.pulse_phase += 0.22
            sphere_r = 74.0
            ring_scale = 1.02 + 0.03 * math.sin(self.pulse_phase)
            inner_r = 90 + 11 * (0.5 + 0.5 * math.sin(self.pulse_phase))
            ripple_r = None
        elif status == "Speaking":
            self.angle_y += 0.045
            self.ring_angle_1 += 0.038
            self.ring_angle_2 -= 0.032
            self.pulse_phase += 0.28
            wave = 0.5 + 0.5 * math.sin(self.pulse_phase)
            sphere_r = 76.0 + 5.0 * wave
            ring_scale = 1.05 + 0.07 * wave
            inner_r = 96 + 10 * wave
            ripple_r = 104 + 22 * ((self.pulse_phase / (2 * math.pi)) % 1.0)
        else:
            self.angle_y += 0.004
            self.ring_angle_1 += 0.003
            self.ring_angle_2 -= 0.003
            self.pulse_phase = 0.0
            sphere_r = 72.0
            ring_scale = 1.0
            inner_r = 94
            ripple_r = None

        self.canvas.delete("dyn")

        cos_y, sin_y = math.cos(self.angle_y), math.sin(self.angle_y)
        cos_x, sin_x = math.cos(self.angle_x), math.sin(self.angle_x)

        projected = []
        for ux, uy, uz in self.sphere_points:
            rx = ux * cos_y + uz * sin_y
            rz = -ux * sin_y + uz * cos_y
            ry = uy * cos_x - rz * sin_x
            rz2 = uy * sin_x + rz * cos_x
            scale = 320.0 / (320.0 + rz2 * sphere_r)
            px = cx + rx * sphere_r * scale
            py = cy + ry * sphere_r * scale
            projected.append((px, py, rz2))

        edges = []
        rows = self.lat_steps - 1
        cols = self.lon_steps
        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                next_col = r * cols + (c + 1) % cols
                p0 = projected[idx]
                p1 = projected[next_col]
                edges.append(((p0[2] + p1[2]) * 0.5, p0, p1))
                if r + 1 < rows:
                    p2 = projected[(r + 1) * cols + c]
                    edges.append(((p0[2] + p2[2]) * 0.5, p0, p2))

        edges.sort(key=lambda item: item[0], reverse=True)
        for z_avg, p0, p1 in edges:
            t = max(0.0, min(1.0, (1.0 - z_avg) * 0.5))
            if z_avg > 0.25:
                t *= 0.45
            edge_color = self._lerp_color("#0c1622", color, t * 0.55)
            self.canvas.create_line(
                p0[0], p0[1], p1[0], p1[1], fill=edge_color, width=1, tags="dyn"
            )

        sorted_nodes = sorted(projected, key=lambda p: p[2], reverse=True)
        for px, py, rz2 in sorted_nodes:
            t = max(0.0, min(1.0, (1.0 - rz2) * 0.5))
            dot_r = 1.0 + 1.5 * t
            dot_color = self._lerp_color("#12202e", color, t)
            self.canvas.create_oval(
                px - dot_r, py - dot_r, px + dot_r, py + dot_r, fill=dot_color, outline="", tags="dyn"
            )

        self.canvas.create_oval(
            cx - inner_r,
            cy - inner_r,
            cx + inner_r,
            cy + inner_r,
            outline=self._lerp_color("#12202e", color, 0.7),
            width=1,
            tags="dyn",
        )
        if ripple_r is not None:
            ripple_fade = max(0.0, 1.0 - (ripple_r - 104.0) / 22.0)
            self.canvas.create_oval(
                cx - ripple_r,
                cy - ripple_r,
                cx + ripple_r,
                cy + ripple_r,
                outline=self._lerp_color("#06090e", color, ripple_fade),
                width=1,
                tags="dyn",
            )

        self._draw_segmented_ring(
            116 * ring_scale, 0.48, 0.35, self.ring_angle_1, cx, cy, color
        )
        self._draw_segmented_ring(
            126 * ring_scale,
            -0.52,
            -0.42,
            self.ring_angle_2,
            cx,
            cy,
            "#2a3a4a" if status in ("Stopped", "Sleeping (Gaming Mode)") else color,
        )

        self.root.after(30, self._animate_hud)

    def _on_entry_focus_in(self, event=None):
        if self.has_placeholder:
            self.input_entry.delete(0, tk.END)
            self.input_entry.configure(fg=TEXT_PRIMARY)
            self.has_placeholder = False

    def _on_entry_focus_out(self, event=None):
        if not self.input_entry.get().strip():
            self.input_entry.delete(0, tk.END)
            self.input_entry.insert(0, PLACEHOLDER_TEXT)
            self.input_entry.configure(fg=TEXT_MUTED)
            self.has_placeholder = True

    def _append_history(self, speaker, message):
        timestamp = datetime.now().strftime("%H:%M")
        self.history.append((timestamp, speaker, message))
        if len(self.history) > 100:
            self.history = self.history[-100:]
        if self.log_text is not None and self.log_window is not None:
            try:
                self._insert_log_line(timestamp, speaker, message)
            except tk.TclError:
                self.log_window = None
                self.log_text = None

    def _insert_log_line(self, timestamp, speaker, message):
        tag = "you" if speaker == "YOU" else "jarvis"
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{timestamp}] ", "time")
        self.log_text.insert(tk.END, f"{speaker}: ", tag)
        self.log_text.insert(tk.END, f"{message}\n", "body")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def toggle_log(self):
        if self.log_window is not None:
            try:
                self.log_window.destroy()
            except tk.TclError:
                pass
            self.log_window = None
            self.log_text = None
            self.log_btn.configure(fg=TEXT_MUTED, highlightbackground=BORDER_COLOR)
            return

        self.log_window = tk.Toplevel(self.root)
        self.log_window.title("Echo Log")
        self.log_window.configure(bg=BG_COLOR)
        self.log_window.overrideredirect(True)
        x = self.root.winfo_x() + self.root.winfo_width() + 8
        y = self.root.winfo_y()
        self.log_window.geometry(f"340x420+{x}+{y}")
        if self.always_on_top:
            self.log_window.attributes("-topmost", True)

        frame = tk.Frame(
            self.log_window,
            bg=PANEL_COLOR,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=10,
            pady=10,
        )
        frame.pack(fill=tk.BOTH, expand=True)

        header = tk.Frame(frame, bg=PANEL_COLOR)
        header.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            header,
            text="SESSION LOG",
            bg=PANEL_COLOR,
            fg="#00d4ff",
            font=("Consolas", 9, "bold"),
        ).pack(side=tk.LEFT)
        self._make_pill(header, "×", self.toggle_log, fg="#ff6b6b").pack(side=tk.RIGHT)

        text_wrap = tk.Frame(frame, bg=PANEL_COLOR)
        text_wrap.pack(fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(
            text_wrap,
            bg=PANEL_COLOR,
            troughcolor=BG_COLOR,
            relief=tk.FLAT,
            bd=0,
            width=8,
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.log_text = tk.Text(
            text_wrap,
            bg=PANEL_COLOR,
            fg=TEXT_PRIMARY,
            relief=tk.FLAT,
            bd=0,
            wrap=tk.WORD,
            font=("Consolas", 9),
            state=tk.DISABLED,
            yscrollcommand=scrollbar.set,
        )
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.configure(command=self.log_text.yview)

        self.log_text.tag_configure("time", foreground=TEXT_MUTED, font=("Consolas", 8))
        self.log_text.tag_configure("you", foreground="#58a6ff", font=("Consolas", 9, "bold"))
        self.log_text.tag_configure("jarvis", foreground="#00f5b8", font=("Consolas", 9, "bold"))
        self.log_text.tag_configure("body", foreground=TEXT_PRIMARY, font=("Consolas", 9))

        for ts, spk, msg in self.history:
            self._insert_log_line(ts, spk, msg)

        self.log_btn.configure(fg="#00d4ff", highlightbackground="#00d4ff")

    def toggle_language(self):
        next_lang = "hi" if jarvis.get_language() == "en" else "en"
        jarvis.set_language(next_lang)
        self._sync_language_pill()
        threading.Thread(target=jarvis.get_voice, args=(next_lang,), daemon=True).start()

    def _sync_language_pill(self):
        lang = jarvis.get_language()
        if lang == "hi":
            self.lang_btn.configure(text="HI", fg="#00f5b8", highlightbackground="#00f5b8")
        else:
            self.lang_btn.configure(text="EN", fg=TEXT_MUTED, highlightbackground=BORDER_COLOR)

    def toggle_always_on_top(self):
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        if self.log_window is not None:
            try:
                self.log_window.attributes("-topmost", self.always_on_top)
            except tk.TclError:
                pass
        if self.always_on_top:
            self.pin_btn.configure(fg="#00d4ff", highlightbackground="#00d4ff")
        else:
            self.pin_btn.configure(fg=TEXT_MUTED, highlightbackground=BORDER_COLOR)

    def _apply_dark_title_bar(self):
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            value = ctypes.c_int(1)
            dwmwa_use_immutable_dark_mode = 20
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                dwmwa_use_immutable_dark_mode,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
        except Exception:
            pass

    def _load_tray_image(self):
        if os.path.exists(ICON_PATH):
            try:
                return Image.open(ICON_PATH)
            except Exception:
                pass
        img = Image.new("RGBA", (64, 64), (6, 9, 14, 255))
        draw = ImageDraw.Draw(img)
        draw.ellipse((8, 8, 56, 56), outline=(0, 212, 255, 255), width=4)
        draw.ellipse((20, 20, 44, 44), outline=(0, 245, 184, 255), width=2)
        return img

    def _start_tray(self):
        if self.tray_icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Show / Hide", self._on_tray_toggle, default=True),
            pystray.MenuItem("Gaming Mode", self._on_tray_gaming),
            pystray.MenuItem("Exit", self._on_tray_exit),
        )
        self.tray_icon = pystray.Icon("echo", self._load_tray_image(), "Echo", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _on_tray_toggle(self, icon=None, item=None):
        self.root.after(0, self.toggle_visibility)

    def _on_tray_gaming(self, icon=None, item=None):
        self.root.after(0, self.on_gaming_mode)

    def _on_tray_exit(self, icon=None, item=None):
        self.root.after(0, self.on_close)

    def _register_hotkey(self):
        try:
            self.hotkey_handle = keyboard.add_hotkey(
                "ctrl+alt+j",
                lambda: self.root.after(0, self._on_global_hotkey),
            )
        except Exception:
            self.hotkey_handle = None

    def _on_global_hotkey(self):
        self._show_window()
        self.on_start()

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def toggle_visibility(self):
        if self.root.state() in ("withdrawn", "iconic"):
            self._show_window()
        else:
            self.root.withdraw()

    def on_minimize(self):
        self.root.iconify()

    def _start_worker(self):
        jarvis.stop_event.clear()
        jarvis.gaming_mode_event.clear()
        jarvis.start_event.set()
        self.worker = threading.Thread(
            target=jarvis.run_jarvis,
            args=(
                jarvis.start_event,
                jarvis.stop_event,
                jarvis.gaming_mode_event,
                self.on_status_update,
            ),
            daemon=True,
        )
        self.worker.start()

    def _run_text_command(self, text):
        cleaned = text.strip()
        if not cleaned:
            return
        threading.Thread(
            target=jarvis.process_text_command,
            args=(cleaned, self.on_status_update),
            daemon=True,
        ).start()

    def on_status_update(self, status, command=None, reply=None, stats=None):
        self.root.after(0, self._apply_status, status, command, reply, stats)

    def _apply_status(self, status, command, reply, stats):
        self.current_status = status
        color = STATUS_THEME.get(status, "#3b4b5c")
        self.status_var.set(status.upper())
        self.status_lbl.configure(fg=color)
        self._sync_language_pill()

        if command is not None:
            self.you_var.set(f"YOU: {command}")
            if command != self.last_logged_command:
                self._append_history("YOU", command)
                self.last_logged_command = command
        if reply is not None:
            self.jarvis_var.set(f"ECHO: {reply}")
            if reply != self.last_logged_reply:
                self._append_history("ECHO", reply)
                self.last_logged_reply = reply
        if command is not None and reply is not None:
            self.last_logged_command = None
            self.last_logged_reply = None
        elif command is None and reply is None and status in ("Listening", "Stopped", "Sleeping (Gaming Mode)"):
            self.last_logged_command = None
            self.last_logged_reply = None

        if stats is not None:
            self.stats_var.set(stats)

    def on_send(self, event=None):
        if self.has_placeholder:
            return
        text = self.input_entry.get().strip()
        if not text:
            return
        self.input_entry.delete(0, tk.END)
        self._run_text_command(text)

    def on_start(self):
        jarvis.gaming_mode_event.clear()
        jarvis.start_event.set()

    def on_barge_in(self, event=None):
        jarvis.interrupt_speaking()
        jarvis.gaming_mode_event.clear()
        jarvis.start_event.set()
        self._apply_status("Listening", None, None, None)

    def on_stop(self):
        if self.current_status in ("Speaking", "Processing"):
            self.on_barge_in()
            return
        jarvis.interrupt_speaking()
        jarvis.gaming_mode_event.clear()
        jarvis.start_event.clear()

    def on_gaming_mode(self):
        jarvis.start_event.clear()
        jarvis.gaming_mode_event.set()
        threading.Thread(target=jarvis.unload_ollama, daemon=True).start()
        self._apply_status("Sleeping (Gaming Mode)", None, None, None)

    def on_close(self):
        jarvis.stop_event.set()
        jarvis.gaming_mode_event.clear()
        jarvis.start_event.clear()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        if self.hotkey_handle is not None:
            try:
                keyboard.remove_hotkey(self.hotkey_handle)
            except Exception:
                pass
        if self.log_window is not None:
            try:
                self.log_window.destroy()
            except tk.TclError:
                pass
        if hasattr(self, "worker") and self.worker.is_alive():
            self.worker.join(timeout=1.5)
        self.root.destroy()


def main():
    root = tk.Tk()
    JarvisHUD(root)
    root.mainloop()


if __name__ == "__main__":
    main()
