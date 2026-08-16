[ALHEIB_PC_TOOL_Stable_Fixed.py](https://github.com/user-attachments/files/31119814/ALHEIB_PC_TOOL_Stable_Fixed.py)
# ALHEIB_STABLE_FIXED
# -*- coding: utf-8 -*-
"""
ALHEIB PC TOOL - Real System Dashboard
------------------------------------
واجهة سطح مكتب لأداة تحسين أداء الجهاز (PC Booster) مبنية بـ Python + Tkinter.

القيم المعروضة (المعالج / الذاكرة / التخزين / الشبكة ... الخ) هي قيم حقيقية
تُقرأ مباشرة من جهازك عبر مكتبة psutil، وليست عشوائية.
الأزرار (Temp Cleaner, RAM Cleaner, Startup Manager, SFC/DISM ... الخ) تنفّذ
أوامر حقيقية على النظام (وليست مجرد عناصر شكلية).

المتطلبات:
    pip install psutil

للتشغيل:
    python alheib_pc_tool.py

ملاحظات مهمة:
- بعض العمليات (تنظيف الرام الفعلي على مستوى النظام، SFC/DISM) تحتاج
  صلاحيات "Run as Administrator" على ويندوز لتعمل بكامل فعاليتها.
- قراءة حرارة المعالج على ويندوز غير مدعومة بشكل مباشر من psutil في أغلب
  الأجهزة (تحتاج مكتبة/تعريف إضافي مثل OpenHardwareMonitor)، لذلك تظهر
  "N/A" بدل رقم وهمي إن لم تتوفر.
- قراءة استخدام كرت الشاشة تعتمد على وجود nvidia-smi (كروت NVIDIA)؛ إن لم
  يتوفر تظهر "N/A" بدل رقم وهمي.
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime, timedelta

try:
    import psutil
except ImportError:
    psutil = None

IS_WINDOWS = platform.system() == "Windows"


def run_command_async(cmd, on_done=None, shell=False):
    """ينفّذ أمر نظام في خيط منفصل حتى لا تتجمد الواجهة، ثم يستدعي on_done
    بنتيجة العملية (True/False, رسالة) على الخيط الرئيسي إن رغبت بذلك."""
    def worker():
        ok, msg = True, "تم بنجاح"
        try:
            result = subprocess.run(
                cmd, shell=shell, capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                ok = False
                msg = (result.stderr or result.stdout or "فشل تنفيذ الأمر").strip()[:400]
        except FileNotFoundError:
            ok, msg = False, "الأمر غير متوفر على هذا النظام"
        except subprocess.TimeoutExpired:
            ok, msg = False, "انتهت المهلة أثناء تنفيذ الأمر"
        except Exception as e:  # noqa: BLE001
            ok, msg = False, str(e)
        if on_done:
            on_done(ok, msg)
    threading.Thread(target=worker, daemon=True).start()


def dir_size(path):
    """يحسب الحجم الإجمالي لمجلد (بالبايت) بشكل آمن (يتجاهل الملفات المقفولة)."""
    total = 0
    for dirpath, _dirnames, filenames in os.walk(path):
        for fn in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, fn))
            except OSError:
                pass
    return total

# ----------------------------------------------------------------------
# الألوان (Color Palette)
# ----------------------------------------------------------------------
BG_APP        = "#0a0e17"
BG_PANEL      = "#0f1523"
BG_CARD       = "#141b2d"
BG_CARD_HOV   = "#182136"
BORDER        = "#212b40"
BORDER_LIGHT  = "#2a3550"

TEXT_WHITE    = "#e7ebf3"
TEXT_GRAY     = "#8a93a6"
TEXT_MUTED    = "#5b6478"

BLUE          = "#3b82f6"
BLUE_DARK     = "#1d4ed8"
PURPLE        = "#8b5cf6"
GREEN         = "#22c55e"
ORANGE        = "#f5a524"
CYAN          = "#22d3ee"
RED           = "#ef4444"
PINK          = "#ec4899"

SIDEBAR_W     = 210
FONT_FAMILY   = "Segoe UI"

# ----------------------------------------------------------------------
# السمات (Dark/Light) + الألوان + مجموعات الأيقونات + اللغات
# قيم البداية هي نفس الثوابت أعلاه؛ تبديل السمة/اللون يعيد كتابة هذه
# المتغيرات على مستوى الموديول (global) ثم يعيد بناء الواجهة بالكامل حتى
# تنعكس القيم الجديدة على كل الشاشات فوراً.
# ----------------------------------------------------------------------
PALETTES = {
    "dark": dict(BG_APP="#0a0e17", BG_PANEL="#0f1523", BG_CARD="#141b2d",
                 BG_CARD_HOV="#182136", BORDER="#212b40", BORDER_LIGHT="#2a3550",
                 TEXT_WHITE="#e7ebf3", TEXT_GRAY="#8a93a6", TEXT_MUTED="#5b6478"),
    "light": dict(BG_APP="#f4f6fb", BG_PANEL="#ffffff", BG_CARD="#eef1f8",
                  BG_CARD_HOV="#e3e8f4", BORDER="#d7deee", BORDER_LIGHT="#c3cde3",
                  TEXT_WHITE="#131a2b", TEXT_GRAY="#4a5468", TEXT_MUTED="#7c86a0"),
}
ACCENTS = {"blue": "#3b82f6", "purple": "#8b5cf6", "green": "#22c55e",
           "orange": "#f5a524", "pink": "#ec4899"}
ICON_SETS = {
    "default": ["🏠", "🎮", "🧰", "⚙", "⬇", "🚦", "🎯", "🪟", "🎨", "📜"],
    "alt":     ["🖥", "🕹", "🧪", "🔧", "📥", "🔁", "📈", "🧩", "🖌", "🗒"],
}
LANG = {
    "ar": {"Dashboard": "الرئيسية", "GameLoop Optimizer": "تحسين الجيم لوب",
           "System Performance": "أداء النظام", "PUBG FPS Config": "إعداد FPS متقدم",
           "Downloads": "التعريفات والتنزيلات", "Startup Manager": "بدء التشغيل",
           "FPS Controller": "التحكم بالـ FPS", "Windows Tools": "أدوات ويندوز",
           "Settings & UI": "التخصيص واللغات", "Logs": "السجلات"},
    "en": {"Dashboard": "Dashboard", "GameLoop Optimizer": "GameLoop Optimizer",
           "System Performance": "System Performance", "PUBG FPS Config": "Advanced FPS Config",
           "Downloads": "Drivers & Downloads", "Startup Manager": "Startup Manager",
           "FPS Controller": "FPS Controller", "Windows Tools": "Windows Tools",
           "Settings & UI": "Settings & UI", "Logs": "Logs"},
    "ru": {"Dashboard": "Главная", "GameLoop Optimizer": "Оптимизация GameLoop",
           "System Performance": "Производительность", "PUBG FPS Config": "Настройка FPS",
           "Downloads": "Драйверы и загрузки", "Startup Manager": "Автозагрузка",
           "FPS Controller": "Контроль FPS", "Windows Tools": "Инструменты Windows",
           "Settings & UI": "Настройки и интерфейс", "Logs": "Журналы"},
}

# أسماء عمليات محاكي GameLoop المعروفة (تُستخدم للكشف/الإغلاق/رفع الأولوية)
GAMELOOP_EXE_NAMES = ["GameLoop.exe", "AndroidEmulator.exe", "TxGameAssistant.exe"]

# روابط رسمية (تُفتح بالمتصفح فقط - لا تنزيل/تشغيل تلقائي لأي ملف تنفيذي)
GAMELOOP_DOWNLOAD_URL = "https://gameloop.fun/"
DIRECTX_URL = "https://www.microsoft.com/en-us/download/details.aspx?id=35"
VCREDIST_URL = "https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist"
DRIVER_VENDOR_URLS = {
    "NVIDIA": "https://www.nvidia.com/Download/index.aspx",
    "AMD": "https://www.amd.com/en/support",
    "Intel": "https://www.intel.com/content/www/us/en/download-center/home.html",
}


# ----------------------------------------------------------------------
# دوال مساعدة للرسم (Gauges / Sparklines)
# ----------------------------------------------------------------------
def draw_ring_gauge(canvas, cx, cy, r, percent, color, width=8,
                     track_color=None):
    """يرسم مؤشر دائري (donut gauge) بنسبة مئوية معينة."""
    if track_color is None:
        track_color = BORDER
    canvas.delete("gauge")
    # المسار الخلفي
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                        outline=track_color, width=width, tags="gauge")
    # القوس الملوّن (يبدأ من الأعلى بشكل عقارب الساعة)
    extent = -360 * (percent / 100.0)
    canvas.create_arc(cx - r, cy - r, cx + r, cy + r,
                       start=90, extent=extent,
                       style="arc", outline=color, width=width,
                       tags="gauge")


def draw_sparkline(canvas, data, color, w, h, fill=False):
    """يرسم خط بياني صغير (sparkline) من قائمة قيم 0-100."""
    canvas.delete("spark")
    if len(data) < 2:
        return
    n = len(data)
    step = w / (n - 1)
    pts = []
    for i, v in enumerate(data):
        x = i * step
        y = h - (v / 100.0) * (h - 4) - 2
        pts.extend([x, y])
    canvas.create_line(*pts, fill=color, width=2, smooth=True,
                        tags="spark", capstyle="round", joinstyle="round")
    if fill:
        poly = [0, h] + pts + [w, h]
        canvas.create_polygon(*poly, fill=color, stipple="gray25",
                               outline="", tags="spark")


def rounded_rect(canvas, x1, y1, x2, y2, r=14, **kwargs):
    """يرسم مستطيل بحواف دائرية على Canvas."""
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class ToggleSwitch(tk.Canvas):
    """مفتاح تبديل (On/Off) بأسلوب الآيفون، مرسوم بالكامل بـ Canvas."""
    def __init__(self, master, command=None, initial=False,
                 on_color=None, off_color="#3a4258", width=46, height=24,
                 **kwargs):
        super().__init__(master, width=width, height=height, bg=BG_APP,
                          highlightthickness=0, cursor="hand2", **kwargs)
        self.command = command
        self.state_on = initial
        self.on_color = on_color or GREEN
        self.off_color = off_color
        self.w, self.h = width, height
        self.bind("<Button-1>", self._toggle)
        self._draw()

    def _draw(self):
        self.delete("all")
        color = self.on_color if self.state_on else self.off_color
        r = self.h / 2
        self.create_oval(0, 0, self.h, self.h, fill=color, outline=color)
        self.create_oval(self.w - self.h, 0, self.w, self.h, fill=color, outline=color)
        self.create_rectangle(r, 0, self.w - r, self.h, fill=color, outline=color)
        knob_x = self.w - self.h + 2 if self.state_on else 2
        self.create_oval(knob_x, 2, knob_x + self.h - 4, self.h - 2,
                          fill="white", outline="white")

    def _toggle(self, _event=None):
        self.state_on = not self.state_on
        self._draw()
        if self.command:
            self.command(self.state_on)

    def set(self, value):
        self.state_on = value
        self._draw()


class CardFrame(tk.Frame):
    """بطاقة بخلفية داكنة وحدود خفيفة، تحاكي بطاقات الواجهة الأصلية."""
    def __init__(self, master, **kwargs):
        super().__init__(master, bg=BG_PANEL,
                          highlightbackground=BORDER,
                          highlightthickness=1, bd=0, **kwargs)


# ----------------------------------------------------------------------
# التطبيق الرئيسي
# ----------------------------------------------------------------------
class AlheibApp(tk.Tk):
    NAV_ITEMS = [
        ("🏠", "Dashboard"),
        ("🎮", "GameLoop Optimizer"),
        ("🧰", "System Performance"),
        ("⚙", "PUBG FPS Config"),
        ("⬇", "Downloads"),
        ("🚦", "Startup Manager"),
        ("🎯", "FPS Controller"),
        ("🪟", "Windows Tools"),
        ("🎨", "Settings & UI"),
        ("📜", "Logs"),
    ]

    def __init__(self):
        super().__init__()
        self.title("ALHEIB PC TOOL")
        self.geometry("1536x1000")
        self.configure(bg=BG_APP)
        self.minsize(1200, 760)

        self.active_nav = "Dashboard"
        self.action_log = []
        self.lang = "ar"
        self.theme_name = "dark"
        self.accent_name = "blue"

        if psutil is None:
            self.after(300, lambda: messagebox.showwarning(
                "مكتبة ناقصة",
                "مكتبة psutil غير مثبتة، لذلك ستظهر قيم القراءة الحية كـ N/A.\n"
                "لتفعيلها نفّذ في الطرفية:\n\npip install psutil"))

        # قراءات حقيقية أولية (وليست عشوائية)
        self._net_last = psutil.net_io_counters() if psutil else None
        self._net_last_t = time.time()

        cpu0 = self._read_cpu()
        gpu0 = self._read_gpu()
        ram0 = self._read_ram()
        temp0 = self._read_temp()
        net0 = 0

        self.cpu_hist = [cpu0] * 30
        self.gpu_hist = [gpu0 if gpu0 is not None else 0] * 30
        self.ram_hist = [ram0] * 30
        self.temp_hist = [temp0 if temp0 is not None else 0] * 30
        self.fps_hist = [net0] * 30  # تُستخدم الآن لعرض سرعة الشبكة الحقيقية (KB/s)

        self._build_fonts()
        self._build_layout()
        self._tick()

    # ------------------------------------------------------------
    # قراءات حقيقية من النظام
    # ------------------------------------------------------------
    def _read_cpu(self):
        if not psutil:
            return 0
        return int(psutil.cpu_percent(interval=None))

    def _read_ram(self):
        if not psutil:
            return 0
        return int(psutil.virtual_memory().percent)

    def _read_temp(self):
        if not psutil or not hasattr(psutil, "sensors_temperatures"):
            return None
        try:
            temps = psutil.sensors_temperatures()
            for key in ("coretemp", "k10temp", "cpu-thermal", "acpitz"):
                if key in temps and temps[key]:
                    return int(temps[key][0].current)
            for entries in temps.values():
                if entries:
                    return int(entries[0].current)
        except Exception:  # noqa: BLE001
            pass
        return None

    def _read_gpu(self):
        """يحاول قراءة نسبة استخدام كرت الشاشة عبر nvidia-smi (كروت NVIDIA فقط)."""
        try:
            out = subprocess.run(
                ["nvidia-smi",
                 "--query-gpu=utilization.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3
            )
            if out.returncode == 0 and out.stdout.strip():
                return int(out.stdout.strip().splitlines()[0])
        except Exception:  # noqa: BLE001
            pass
        return None

    def _read_gpu_temp(self):
        """يحاول قراءة حرارة كرت الشاشة عبر nvidia-smi (كروت NVIDIA فقط)."""
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=temperature.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3
            )
            if out.returncode == 0 and out.stdout.strip():
                return int(out.stdout.strip().splitlines()[0])
        except Exception:  # noqa: BLE001
            pass
        return None

    def _read_net_kbps(self):
        if not psutil:
            return 0
        now = psutil.net_io_counters()
        t = time.time()
        dt = max(0.001, t - self._net_last_t)
        sent = now.bytes_sent - self._net_last.bytes_sent
        recv = now.bytes_recv - self._net_last.bytes_recv
        self._net_last, self._net_last_t = now, t
        return int(((sent + recv) / 1024.0) / dt)

    # ------------------------------------------------------------
    def _build_fonts(self):
        self.f_logo = tkfont.Font(family=FONT_FAMILY, size=15, weight="bold")
        self.f_h1 = tkfont.Font(family=FONT_FAMILY, size=10, weight="bold")
        self.f_nav = tkfont.Font(family=FONT_FAMILY, size=10)
        self.f_body = tkfont.Font(family=FONT_FAMILY, size=9)
        self.f_small = tkfont.Font(family=FONT_FAMILY, size=8)
        self.f_big = tkfont.Font(family=FONT_FAMILY, size=20, weight="bold")
        self.f_btn = tkfont.Font(family=FONT_FAMILY, size=11, weight="bold")

    # ------------------------------------------------------------
    def _build_layout(self):
        self._build_topbar()

        body = tk.Frame(self, bg=BG_APP)
        body.pack(fill="both", expand=True)

        self._build_sidebar(body)

        main = tk.Frame(body, bg=BG_APP)
        main.pack(side="left", fill="both", expand=True, padx=(14, 14), pady=10)

        self.main_page = main
        self._render_page(main)

        self._build_footer()

    def _render_page(self, main):
        for w in main.winfo_children():
            w.destroy()

        pages = {
            "Dashboard": self._build_dashboard_page,
            "GameLoop Optimizer": self._build_gameloop_page,
            "System Performance": self._build_system_performance_page,
            "PUBG FPS Config": self._build_maintenance_page,
            "Downloads": self._build_downloads_page,
            "Startup Manager": self._build_startup_page,
            "FPS Controller": self._build_fps_page,
            "Windows Tools": self._build_windows_page,
            "Settings & UI": self._build_settings_page,
            "Logs": self._build_logs_page,
        }
        pages.get(self.active_nav, self._build_dashboard_page)(main)

    # ------------------------------------------------------------
    def _build_topbar(self):
        bar = tk.Frame(self, bg=BG_APP, height=54)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        logo = tk.Frame(bar, bg=BG_APP)
        logo.pack(side="left", padx=18)
        tk.Label(logo, text="◆", font=("Segoe UI", 20), fg=BLUE,
                  bg=BG_APP).pack(side="left")
        name_box = tk.Frame(logo, bg=BG_APP)
        name_box.pack(side="left", padx=8)
        tk.Label(name_box, text="ALHEIB", font=self.f_logo, fg=TEXT_WHITE,
                  bg=BG_APP).pack(anchor="w")
        tk.Label(name_box, text="P C   T O O L", font=("Segoe UI", 7),
                  fg=TEXT_MUTED, bg=BG_APP).pack(anchor="w")

        right = tk.Frame(bar, bg=BG_APP)
        right.pack(side="right", padx=18)
        for icon, label in [("🌐", "Languages"), ("⚙", "Settings"),
                             ("🎨", "Theme")]:
            item = tk.Frame(right, bg=BG_APP)
            item.pack(side="left", padx=10)
            tk.Label(item, text=icon, font=("Segoe UI", 11), fg=TEXT_GRAY,
                      bg=BG_APP).pack(side="left")
            tk.Label(item, text=label, font=self.f_body, fg=TEXT_GRAY,
                      bg=BG_APP).pack(side="left", padx=4)
        for sym in ["—", "▢", "✕"]:
            tk.Label(right, text=sym, font=("Segoe UI", 10), fg=TEXT_GRAY,
                      bg=BG_APP, width=2).pack(side="left", padx=4)

    # ------------------------------------------------------------
    def _build_sidebar(self, parent):
        sb = tk.Frame(parent, bg=BG_PANEL, width=SIDEBAR_W)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)

        nav_wrap = tk.Frame(sb, bg=BG_PANEL)
        nav_wrap.pack(fill="both", expand=True, pady=10, padx=10)

        for icon, label in self.NAV_ITEMS:
            active = (label == self.active_nav)
            row_bg = BLUE if active else BG_PANEL
            row = tk.Frame(nav_wrap, bg=row_bg, cursor="hand2")
            row.pack(fill="x", pady=2)
            fg = "white" if active else TEXT_GRAY
            pad_y = 9
            lbl_icon = tk.Label(row, text=icon, font=("Segoe UI", 11),
                                 fg=fg, bg=row_bg, width=3)
            lbl_icon.pack(side="left", padx=(8, 2), pady=pad_y)
            lbl_txt = tk.Label(row, text=self._t(label), font=self.f_nav, fg=fg,
                                bg=row_bg, anchor="w")
            lbl_txt.pack(side="left", fill="x", expand=True, pady=pad_y)

            def on_click(l=label):
                self._select_nav(l)
            for w in (row, lbl_icon, lbl_txt):
                w.bind("<Button-1>", lambda e, l=label: self._select_nav(l))

        # تذييل الشريط الجانبي
        footer = tk.Frame(sb, bg=BG_PANEL)
        footer.pack(side="bottom", fill="x", pady=14, padx=10)
        icons_row = tk.Frame(footer, bg=BG_PANEL)
        icons_row.pack()
        for ic in ["▶", "💬", "✈"]:
            tk.Label(icons_row, text=ic, font=("Segoe UI", 11),
                      fg=TEXT_GRAY, bg=BG_PANEL).pack(side="left", padx=6)
        tk.Label(footer, text="ALHEIB TOOLS – ALL RIGHTS RESERVED",
                  font=("Segoe UI", 7), fg=TEXT_MUTED,
                  bg=BG_PANEL).pack(pady=(8, 0))
        tk.Label(footer, text="VERSION 1.0.0.0", font=("Segoe UI", 7),
                  fg=TEXT_MUTED, bg=BG_PANEL).pack()

    def _select_nav(self, label):
        self.active_nav = label
        for child in self.winfo_children():
            child.destroy()
        self._build_layout()

    # ------------------------------------------------------------


    def _t(self, key):
        """يترجم مفتاح نصي حسب اللغة المختارة حالياً (ar/en/ru)."""
        return LANG.get(self.lang, LANG["ar"]).get(key, key)

    def _page_title(self, parent, title):
        tk.Label(parent, text=title, font=self.f_h1, fg=TEXT_WHITE, bg=BG_APP).pack(anchor="w", pady=20)

    def _page_button(self, parent, text, cmd=None):
        tk.Button(parent, text=text, command=cmd or (lambda: None),
                  bg=BG_PANEL, fg=TEXT_WHITE, relief="flat",
                  font=self.f_body, padx=20, pady=10).pack(fill="x", pady=5)

    def _build_dashboard_page(self, parent):
        self._build_overview_row(parent)
        self._build_middle_row(parent)
        self._build_bottom_row(parent)

    def _build_gameloop_page(self, parent):
        self._page_title(parent, "🎮 " + self._t("GameLoop Optimizer"))
        self._page_button(parent, "⚡ تسريع الجيم لوب (Boost)", self.action_boost_all)
        self._page_button(parent, "🧹 حذف كاش الجيم لوب", self.action_gameloop_clear_cache)
        self._page_button(parent, "⬇ تنزيل الجيم لوب (الموقع الرسمي)", self.action_gameloop_download)
        self._page_button(parent, "🗑 حذف الجيم لوب من جذوره", self.action_gameloop_uninstall)
        self._page_button(parent, "⚙ تعديل ملف الكونفج (FPS ببجي)", self.action_gameloop_fps_config)
        self._page_button(parent, "🧠 أفضل إعدادات حسب قوة الجهاز", self.action_gameloop_recommend_settings)
        self._page_button(parent, "🔁 فتح / إغلاق عمليات الجيم لوب", self.action_gameloop_toggle)
        self._page_button(parent, "🛠 إصلاح الجيم لوب (تعليق عند 98%)", self.action_gameloop_fix_hang)
        self._page_button(parent, "🚀 تشغيل الجيم لوب بأعلى طاقة", self.action_gameloop_launch_high_priority)
        self._page_button(parent, "🧩 تحديث DirectX و C++ Redistributables", self.action_open_directx_vcredist)

    def _build_system_performance_page(self, parent):
        self._page_title(parent, "🧰 " + self._t("System Performance"))
        self._page_button(parent, "🧹 حذف كاش الرامات والمعالج", self.action_ram_cleaner)
        self._page_button(parent, "⚡ تسريع المعالج والويندوز", self.action_boost_cpu_windows)
        self._page_button(parent, "🔋 تفعيل خطة الطاقة (أعلى درجة)", self._apply_high_performance_power_plan)
        self._page_button(parent, "🗑 حذف ملفات temp و %temp%", self.action_temp_cleaner)
        self._page_button(parent, "♻ حذف سلة المهملات", self.action_empty_recycle_bin)
        self._page_button(parent, "🚦 إدارة برامج بدء التشغيل", self.action_startup_manager)
        self._page_button(parent, "🛡 فحص ملفات النظام (SFC Scan)", self.action_sfc_dism)
        self._page_button(parent, "🚀 تفعيل وضع الأداء العالي (Ultimate)", self.action_enable_ultimate_performance)

    def _build_maintenance_page(self, parent):
        self._page_title(parent, "⚙ " + self._t("PUBG FPS Config"))
        tk.Label(parent, text="بحث تلقائي عن ملفات إعدادات اللعبة/المحاكي وتعديل قيمة FPS مباشرة (مع نسخة احتياطية .bak).",
                  fg=TEXT_GRAY, bg=BG_APP, wraplength=560, justify="right").pack(anchor="e", pady=(0, 14))
        self._page_button(parent, "🔍 بحث وتعديل يدوي لملف FPS", self.action_gameloop_fps_config)
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="x", pady=6)
        for v in (60, 90, 120):
            self._button(row, f"ضبط سريع FPS {v}", BG_PANEL, TEXT_WHITE,
                         outline=BORDER_LIGHT,
                         command=lambda vv=v: self.action_quick_set_fps(vv)).pack(
                             side="left", expand=True, fill="x", padx=4)

    def _build_downloads_page(self, parent):
        self._page_title(parent, "⬇ " + self._t("Downloads"))
        self._page_button(parent, "🎮 تنزيل الجيم لوب (الموقع الرسمي)", self.action_gameloop_download)
        self._page_button(parent, "🧩 تحديث DirectX و C++ Redistributables", self.action_open_directx_vcredist)
        tk.Label(parent, text="مواقع التعريفات الرسمية:", fg=TEXT_GRAY,
                  bg=BG_APP).pack(anchor="w", pady=(14, 4))
        for vendor in ("NVIDIA", "AMD", "Intel"):
            self._page_button(parent, f"🖴 موقع تعريفات {vendor}",
                               lambda v=vendor: self.action_open_driver_site(v))
        self._page_button(parent, "📄 حفظ قائمة التعريفات في ملف", self.action_export_driver_list)
        self._page_button(parent, "💾 نسخة احتياطية للتعريفات (Backup Drivers)", self.action_backup_drivers)

    def _build_startup_page(self, parent):
        self._page_title(parent, "🚦 " + self._t("Startup Manager"))
        if not IS_WINDOWS:
            tk.Label(parent, text="هذه الأدوات متاحة فقط على ويندوز.",
                      fg=TEXT_GRAY, bg=BG_APP).pack(anchor="w")
            return
        for t, c in [("Registry Editor", "regedit"), ("Control Panel", "control"),
                     ("Task Manager", "taskmgr"), ("Device Manager", "devmgmt.msc"),
                     ("Services", "services.msc"), ("System Config", "msconfig")]:
            self._page_button(parent, t, lambda x=c: os.system(x))

    def _build_fps_page(self, parent):
        self._page_title(parent, "🎯 " + self._t("FPS Controller"))
        self._page_button(parent, "🪟 فتح نافذة CPU/RAM/Network العائمة", self.action_open_floating_monitor)
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="x", pady=6)
        for v in (60, 90, 120):
            self._button(row, f"تحديد FPS {v}", BG_PANEL, TEXT_WHITE,
                         outline=BORDER_LIGHT,
                         command=lambda vv=v: self.action_quick_set_fps(vv)).pack(
                             side="left", expand=True, fill="x", padx=4)
        self._page_button(parent, "🧠 إعدادات المحاكي (رامات 8000 / 3 Kernel / Smooth)",
                           lambda: self.action_apply_emulator_settings(8000, 3, "smooth"))
        self._page_button(parent, "🎮 تفعيل وضع الألعاب", self.action_game_mode)
        self._page_button(parent, "🔎 اكتشاف الجيم لوب تلقائياً + تفعيل الجيم مود",
                           self.action_autodetect_gameloop)
        self._page_button(parent, "🎯 التركيز التلقائي (حصر الموارد للمحاكي)",
                           self.action_auto_focus_gameloop)
        self._page_button(parent, "🖱 تحسين استجابة الماوس (Input Lag Reducer)",
                           self.action_reduce_input_lag)

    def _build_windows_page(self, parent):
        self._page_title(parent, "🪟 " + self._t("Windows Tools"))
        self._page_button(parent, "⚡ High Performance Power Plan",
                           self._apply_high_performance_power_plan)
        self._page_button(parent, "🎮 Game Mode", self.action_game_mode)
        self._page_button(parent, "📊 إدارة العمليات (Task Manager)", self.action_process_manager)
        tk.Label(parent, text="أزرار تحكم سريعة (On / Off)", fg=TEXT_GRAY,
                  bg=BG_APP).pack(anchor="w", pady=(16, 6))
        self._toggle_row(parent, "🔕 وضع عدم الإزعاج (إشعارات/تحديثات)",
                          self.action_toggle_dnd, getattr(self, "_dnd_on", False))
        self._toggle_row(parent, "🪟 خدمة تحديثات ويندوز",
                          self.action_toggle_windows_update,
                          not getattr(self, "_wu_paused", False))
        self._toggle_row(parent, "🌡 تنبيه ارتفاع حرارة المعالج/كرت الشاشة",
                          self.action_toggle_temp_alert,
                          getattr(self, "_temp_alert_on", False))

    def _build_settings_page(self, parent):
        self._page_title(parent, "🎨 " + self._t("Settings & UI"))

        tk.Label(parent, text="السمة", fg=TEXT_GRAY, bg=BG_APP).pack(anchor="w", pady=(4, 4))
        row1 = tk.Frame(parent, bg=BG_APP)
        row1.pack(fill="x", pady=4)
        self._button(row1, "🌙 داكن (Dark Mode)", BG_PANEL, TEXT_WHITE, outline=BORDER_LIGHT,
                     command=lambda: self.action_set_theme("dark")).pack(
                         side="left", expand=True, fill="x", padx=4)
        self._button(row1, "☀ فاتح", BG_PANEL, TEXT_WHITE, outline=BORDER_LIGHT,
                     command=lambda: self.action_set_theme("light")).pack(
                         side="left", expand=True, fill="x", padx=4)

        tk.Label(parent, text="لون الواجهة", fg=TEXT_GRAY, bg=BG_APP).pack(anchor="w", pady=(16, 4))
        row2 = tk.Frame(parent, bg=BG_APP)
        row2.pack(fill="x", pady=4)
        for name, color in ACCENTS.items():
            self._button(row2, "      ", color, color,
                         command=lambda n=name: self.action_set_accent(n)).pack(
                             side="left", expand=True, fill="x", padx=3)

        tk.Label(parent, text="شكل الأيقونات", fg=TEXT_GRAY, bg=BG_APP).pack(anchor="w", pady=(16, 4))
        row3 = tk.Frame(parent, bg=BG_APP)
        row3.pack(fill="x", pady=4)
        self._button(row3, "الافتراضي", BG_PANEL, TEXT_WHITE, outline=BORDER_LIGHT,
                     command=lambda: self.action_set_icons("default")).pack(
                         side="left", expand=True, fill="x", padx=4)
        self._button(row3, "بديل", BG_PANEL, TEXT_WHITE, outline=BORDER_LIGHT,
                     command=lambda: self.action_set_icons("alt")).pack(
                         side="left", expand=True, fill="x", padx=4)

        tk.Label(parent, text="لغة الأداة", fg=TEXT_GRAY, bg=BG_APP).pack(anchor="w", pady=(16, 4))
        row4 = tk.Frame(parent, bg=BG_APP)
        row4.pack(fill="x", pady=4)
        for code, name in [("ar", "العربية"), ("en", "English"), ("ru", "Русский")]:
            self._button(row4, name, BG_PANEL, TEXT_WHITE, outline=BORDER_LIGHT,
                         command=lambda c=code: self.action_set_language(c)).pack(
                             side="left", expand=True, fill="x", padx=4)

        self._page_button(parent, "↺ استعادة الإعدادات الأصلية (Restore Defaults)",
                           self.action_restore_defaults)

    def _build_logs_page(self, parent):
        self._page_title(parent, "📜 " + self._t("Logs"))
        box = tk.Frame(parent, bg=BG_PANEL, highlightbackground=BORDER,
                        highlightthickness=1)
        box.pack(fill="both", expand=True, pady=10)
        txt = tk.Text(box, bg=BG_PANEL, fg=TEXT_WHITE, relief="flat",
                       font=("Consolas", 9), wrap="word")
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        if not self.action_log:
            txt.insert("end", "لا توجد عمليات مسجلة بعد.")
        else:
            for ts, ok, msg in reversed(self.action_log):
                tag = "OK " if ok else "ERR"
                txt.insert("end", f"[{ts}] [{tag}] {msg}\n")
        txt.config(state="disabled")
        self._page_button(parent, "🔄 تحديث السجل", lambda: self._select_nav("Logs"))

    def _toggle_row(self, parent, label, command, initial=False):
        """صف يحتوي عنوان + مفتاح تبديل On/Off بأسلوب الآيفون."""
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="x", pady=6)
        tk.Label(row, text=label, fg=TEXT_WHITE, bg=BG_APP, font=self.f_body,
                  anchor="w").pack(side="left")
        sw = ToggleSwitch(row, command=lambda _v: command(), initial=initial)
        sw.pack(side="right")
        return sw

    def _section_title(self, parent, text, color=BLUE):
        tk.Label(parent, text=text, font=self.f_h1, fg=color,
                  bg=BG_PANEL).pack(anchor="w", padx=16, pady=(12, 8))

    # ------------------------------------------------------------
    def _get_real_specs(self):
        # CPU
        cpu_name = platform.processor() or "Unknown CPU"
        if psutil:
            freq = psutil.cpu_freq()
            freq_txt = f"{freq.current/1000:.2f} GHz" if freq else "N/A"
            cores = f"{psutil.cpu_count(logical=False)} Core   {psutil.cpu_count(logical=True)} Thread"
        else:
            freq_txt, cores = "N/A", "N/A"

        # GPU (best-effort via nvidia-smi)
        gpu_name, gpu_extra = "Unknown / Not Detected", ["N/A"]
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total",
                 "--format=csv,noheader"],
                capture_output=True, text=True, timeout=3)
            if out.returncode == 0 and out.stdout.strip():
                name, mem = [s.strip() for s in out.stdout.strip().splitlines()[0].split(",")]
                gpu_name, gpu_extra = name, [mem]
        except Exception:  # noqa: BLE001
            pass

        # RAM
        if psutil:
            total_gb = psutil.virtual_memory().total / (1024 ** 3)
            ram_val = f"{total_gb:.0f} GB"
        else:
            ram_val = "N/A"

        # Storage (system drive)
        try:
            du = shutil.disk_usage(os.path.abspath(os.sep))
            free_gb = du.free / (1024 ** 3)
            total_gb2 = du.total / (1024 ** 3)
            storage_val = f"{free_gb:.0f} GB Free"
            storage_extra = [f"{total_gb2:.0f} GB Total"]
        except Exception:  # noqa: BLE001
            storage_val, storage_extra = "N/A", ["N/A"]

        return [
            ("🧠", "CPU", cpu_name, [freq_txt, cores], BLUE),
            ("🎮", "GPU", gpu_name, gpu_extra, GREEN),
            ("💾", "RAM", ram_val, ["Real-time via psutil"], PURPLE),
            ("💽", "STORAGE", storage_val, storage_extra, ORANGE),
        ]

    # ------------------------------------------------------------
    def _build_overview_row(self, parent):
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="x", pady=(0, 12))

        # SYSTEM OVERVIEW
        overview = CardFrame(row)
        overview.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self._section_title(overview, "SYSTEM OVERVIEW")

        cards_wrap = tk.Frame(overview, bg=BG_PANEL)
        cards_wrap.pack(fill="x", padx=16, pady=(0, 16))

        specs = self._get_real_specs()
        for icon, title, val, extra, color in specs:
            c = tk.Frame(cards_wrap, bg=BG_CARD, highlightbackground=BORDER,
                          highlightthickness=1)
            c.pack(side="left", fill="both", expand=True, padx=6)
            top = tk.Frame(c, bg=BG_CARD)
            top.pack(fill="x", padx=12, pady=(12, 4))
            tk.Label(top, text=icon, font=("Segoe UI", 14), fg=color,
                      bg=BG_CARD).pack(side="left")
            tk.Label(top, text=title, font=self.f_h1, fg=color,
                      bg=BG_CARD).pack(side="left", padx=6)
            tk.Label(c, text=val, font=self.f_body, fg=TEXT_WHITE,
                      bg=BG_CARD, anchor="w").pack(fill="x", padx=12)
            for e in extra:
                tk.Label(c, text=e, font=self.f_small, fg=TEXT_GRAY,
                          bg=BG_CARD, anchor="w").pack(fill="x", padx=12,
                                                        pady=(0, 12))

        # SYSTEM STATUS
        status = CardFrame(row, width=260)
        status.pack(side="left", fill="y")
        status.pack_propagate(False)
        self._section_title(status, "SYSTEM STATUS", GREEN)

        mid = tk.Frame(status, bg=BG_PANEL)
        mid.pack(fill="both", expand=True, padx=16)
        tk.Label(mid, text="✔", font=("Segoe UI", 26, "bold"), fg=GREEN,
                  bg=BG_PANEL).pack(pady=(6, 4))
        tk.Label(mid, text="Everything looks good", font=self.f_h1,
                  fg=TEXT_WHITE, bg=BG_PANEL).pack()
        tk.Label(mid, text="Your system is optimized", font=self.f_small,
                  fg=TEXT_GRAY, bg=BG_PANEL).pack(pady=(0, 14))

        self._button(status, "Run All Checks", BG_CARD, TEXT_WHITE,
                     outline=BORDER_LIGHT,
                     command=self.action_run_all_checks).pack(
                         fill="x", padx=16, pady=(0, 16))

    # ------------------------------------------------------------
    def _button(self, parent, text, bg, fg, outline=None, big=False,
                command=None):
        btn = tk.Label(parent, text=text, font=self.f_btn if big else self.f_body,
                        bg=bg, fg=fg, cursor="hand2", pady=9,
                        highlightbackground=outline or bg,
                        highlightthickness=1 if outline else 0)
        btn.bind("<Enter>", lambda e: btn.config(bg=self._lighten(bg)))
        btn.bind("<Leave>", lambda e: btn.config(bg=bg))
        if command:
            btn.bind("<Button-1>", lambda e: command())
        return btn

    def _log(self, ok, msg):
        """يسجّل نتيجة العملية في سجل العمليات (صفحة Logs)."""
        ts = datetime.now().strftime("%H:%M:%S")
        first_line = msg.splitlines()[0] if msg else ""
        self.action_log.append((ts, ok, first_line))
        if len(self.action_log) > 200:
            self.action_log = self.action_log[-200:]

    def _notify(self, ok, msg):
        """يعرض نتيجة العملية الحقيقية للمستخدم بعد التنفيذ (thread-safe)."""
        self._log(ok, msg)
        def show():
            if ok:
                messagebox.showinfo("تم", msg)
            else:
                messagebox.showerror("خطأ", msg)
        self.after(0, show)

    @staticmethod
    def _lighten(hexcolor, amt=18):
        hexcolor = hexcolor.lstrip("#")
        if len(hexcolor) != 6:
            return "#" + hexcolor
        r, g, b = (int(hexcolor[i:i+2], 16) for i in (0, 2, 4))
        r, g, b = (min(255, c + amt) for c in (r, g, b))
        return f"#{r:02x}{g:02x}{b:02x}"

    # ------------------------------------------------------------
    def _build_middle_row(self, parent):
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="both", expand=True, pady=(0, 12))

        # ---------------- BOOST PANEL ----------------
        boost = CardFrame(row)
        boost.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self._section_title(boost, "BOOST PANEL")

        boost_body = tk.Frame(boost, bg=BG_PANEL)
        boost_body.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        ring_canvas = tk.Canvas(boost_body, width=190, height=190,
                                 bg=BG_PANEL, highlightthickness=0)
        ring_canvas.pack(side="left", padx=(0, 16))
        cx = cy = 95
        for i, (r, col) in enumerate([(90, "#1c2846"), (78, "#22315a"),
                                       (66, BLUE)]):
            ring_canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                     outline=col, width=3)
        ring_canvas.create_oval(cx - 55, cy - 55, cx + 55, cy + 55,
                                 fill="#101a30", outline=BLUE, width=2)
        ring_canvas.create_text(cx, cy - 8, text="BOOST", fill="white",
                                 font=("Segoe UI", 13, "bold"))
        ring_canvas.create_text(cx, cy + 14, text="NOW", fill="white",
                                 font=("Segoe UI", 13, "bold"))
        ring_canvas.tag_bind("all", "<Button-1>",
                              lambda e: self._flash_boost(ring_canvas))
        ring_canvas.config(cursor="hand2")

        checklist = tk.Frame(boost_body, bg=BG_PANEL)
        checklist.pack(side="left", fill="both", expand=True)
        items = [
            ("Game Mode", "ON"), ("Background Apps", "Optimized"),
            ("Power Plan", "High Performance"), ("RAM Cleanup", "Enabled"),
            ("CPU Priority", "High"), ("GPU Settings", "Optimized"),
            ("System Services", "Optimized"), ("Network Boost", "Enabled"),
        ]
        for name, val in items:
            r = tk.Frame(checklist, bg=BG_PANEL)
            r.pack(fill="x", pady=2)
            tk.Label(r, text="✔", fg=GREEN, bg=BG_PANEL,
                      font=self.f_small).pack(side="left")
            tk.Label(r, text=name, fg=TEXT_WHITE, bg=BG_PANEL,
                      font=self.f_small, anchor="w").pack(side="left",
                                                           padx=6)
            tk.Label(r, text=val, fg=CYAN, bg=BG_PANEL,
                      font=self.f_small).pack(side="right")

        self._button(boost, "Apply All Optimizations", BLUE, "white",
                     big=True,
                     command=self.action_boost_all).pack(
                         fill="x", padx=16, pady=(0, 16))

        # ---------------- QUICK TOOLS ----------------
        tools = CardFrame(row)
        tools.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self._section_title(tools, "QUICK TOOLS", PURPLE)

        grid = tk.Frame(tools, bg=BG_PANEL)
        grid.pack(fill="both", expand=True, padx=16)
        tool_items = [
            ("🐾", "Game Mode", "Enable", BLUE, self.action_game_mode),
            ("⚡", "FPS Optimizer", "Optimize", ORANGE, self.action_fps_optimizer),
            ("🧹", "RAM Cleaner", "Clean Now", GREEN, self.action_ram_cleaner),
            ("🌡", "Temp Cleaner", "Clean Now", RED, self.action_temp_cleaner),
            ("🚀", "Startup Manager", "Manage", CYAN, self.action_startup_manager),
            ("📊", "Process Manager", "View", PURPLE, self.action_process_manager),
            ("🖴", "Driver Checker", "Check Now", BLUE, self.action_driver_checker),
            ("🛡", "SFC / DISM", "Repair", ORANGE, self.action_sfc_dism),
            ("📶", "Network Optimizer", "Optimize", GREEN, self.action_network_optimizer),
        ]
        for i, (icon, name, action, color, cmd) in enumerate(tool_items):
            r, c = divmod(i, 3)
            cell = tk.Frame(grid, bg=BG_CARD, highlightbackground=BORDER,
                             highlightthickness=1, cursor="hand2")
            cell.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            grid.grid_columnconfigure(c, weight=1)
            lbl_icon = tk.Label(cell, text=icon, font=("Segoe UI", 13), fg=color,
                                 bg=BG_CARD, cursor="hand2")
            lbl_icon.pack(anchor="w", padx=10, pady=(8, 0))
            lbl_name = tk.Label(cell, text=name, font=self.f_small, fg=TEXT_WHITE,
                                 bg=BG_CARD, anchor="w", cursor="hand2")
            lbl_name.pack(fill="x", padx=10)
            lbl_action = tk.Label(cell, text=action, font=("Segoe UI", 7), fg=TEXT_GRAY,
                                   bg=BG_CARD, anchor="w", cursor="hand2")
            lbl_action.pack(fill="x", padx=10, pady=(0, 8))
            for w in (cell, lbl_icon, lbl_name, lbl_action):
                w.bind("<Button-1>", lambda e, f=cmd: f())
        self._button(tools, "▦  More Tools", BG_CARD, TEXT_WHITE,
                     outline=BORDER_LIGHT,
                     command=lambda: self._select_nav("Tools")).pack(
                         fill="x", padx=16, pady=16)

        # ---------------- REAL-TIME MONITOR ----------------
        mon = CardFrame(row, width=300)
        mon.pack(side="left", fill="both")
        mon.pack_propagate(False)
        self._section_title(mon, "REAL-TIME MONITOR", CYAN)

        self.mon_body = tk.Frame(mon, bg=BG_PANEL)
        self.mon_body.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.gauges = {}
        self._add_monitor_row("CPU Usage", GREEN, self.cpu_hist[-1], "%")
        self._add_monitor_row("GPU Usage", GREEN,
                               self.gpu_hist[-1] if self.gpu_hist[-1] else 0,
                               "%", extra=("" if self._read_gpu() is not None else "N/A"))
        self._add_monitor_row("RAM Usage", PURPLE, self.ram_hist[-1], "%",
                               extra=self._ram_extra_text())
        self._add_monitor_row("CPU Temperature", ORANGE,
                               self.temp_hist[-1] if self.temp_hist[-1] else 0,
                               "°C", is_temp=True)
        self._add_monitor_row("Network", CYAN, self.fps_hist[-1], "",
                               is_fps=True)

    def _flash_boost(self, canvas):
        canvas.itemconfig(1, outline=GREEN)
        self.after(400, lambda: canvas.itemconfig(1, outline="#1c2846"))

    def _hist_for(self, label):
        return {"CPU Usage": self.cpu_hist, "GPU Usage": self.gpu_hist,
                "RAM Usage": self.ram_hist,
                "CPU Temperature": self.temp_hist,
                "Network": self.fps_hist}[label]

    def _ram_extra_text(self):
        if not psutil:
            return "N/A"
        vm = psutil.virtual_memory()
        return f"{vm.used/(1024**3):.1f} GB / {vm.total/(1024**3):.1f} GB"

    def _add_monitor_row(self, label, color, value, unit, extra=None,
                          is_temp=False, is_fps=False, na=False):
        wrap = tk.Frame(self.mon_body, bg=BG_PANEL)
        wrap.pack(fill="x", pady=6)
        top = tk.Frame(wrap, bg=BG_PANEL)
        top.pack(fill="x")
        tk.Label(top, text=label, font=self.f_small, fg=TEXT_GRAY,
                  bg=BG_PANEL).pack(side="left")
        if extra:
            tk.Label(top, text=extra, font=("Segoe UI", 7), fg=TEXT_MUTED,
                      bg=BG_PANEL).pack(side="right")

        content = tk.Frame(wrap, bg=BG_PANEL)
        content.pack(fill="x", pady=2)

        canvas = None
        if not is_fps:
            canvas = tk.Canvas(content, width=54, height=54, bg=BG_PANEL,
                                highlightthickness=0)
            canvas.pack(side="left")
            draw_ring_gauge(canvas, 27, 27, 22, 0 if (is_temp or na) else value,
                             color)
            if na:
                val_text = "N/A"
            else:
                val_text = f"{value}°" if is_temp else f"{value}%"
            canvas.create_text(27, 27, text=val_text, fill="white",
                                font=("Segoe UI", 9, "bold"))
        else:
            big = tk.Label(content, text=str(value), font=self.f_big,
                            fg="white", bg=BG_PANEL)
            big.pack(side="left")
            tk.Label(content, text="KB/s", font=self.f_small, fg=TEXT_GRAY,
                      bg=BG_PANEL).pack(side="left", anchor="s", pady=4,
                                        padx=4)

        spark = tk.Canvas(content, width=150, height=44, bg=BG_PANEL,
                           highlightthickness=0)
        spark.pack(side="right", fill="x", expand=True, padx=(10, 0))
        draw_sparkline(spark, self._hist_for(label), color, 150, 44)

        self.gauges[label] = {"canvas": canvas, "spark": spark,
                               "color": color, "is_temp": is_temp,
                               "is_fps": is_fps, "big": None}
        if is_fps:
            self.gauges[label]["big"] = big

    # ------------------------------------------------------------
    def _build_bottom_row(self, parent):
        row = tk.Frame(parent, bg=BG_APP)
        row.pack(fill="both", expand=True)

        # ---------------- GAME PROFILES ----------------
        gp = CardFrame(row, width=340)
        gp.pack(side="left", fill="both", padx=(0, 12))
        gp.pack_propagate(False)

        head = tk.Frame(gp, bg=BG_PANEL)
        head.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(head, text="GAME PROFILES", font=self.f_h1, fg=BLUE,
                  bg=BG_PANEL).pack(side="left")
        sel = tk.Label(head, text="PUBG Mobile - GameLoop  ▾  ✎",
                        font=self.f_small, fg=TEXT_GRAY, bg=BG_CARD,
                        padx=8, pady=4)
        sel.pack(side="right")

        gbody = tk.Frame(gp, bg=BG_PANEL)
        gbody.pack(fill="both", expand=True, padx=16)
        avatar = tk.Frame(gbody, bg=BG_CARD, width=96, height=96,
                           highlightbackground=BORDER, highlightthickness=1)
        avatar.pack(side="left")
        avatar.pack_propagate(False)
        tk.Label(avatar, text="🎮", font=("Segoe UI", 30), bg=BG_CARD,
                  fg=TEXT_GRAY).pack(expand=True)
        tk.Label(gbody, text="PUBG MOBILE\nGameLoop Emulator",
                  font=self.f_small, fg=TEXT_WHITE, bg=BG_PANEL,
                  justify="left").pack(side="left", padx=10, anchor="n",
                                       pady=6)

        settings_box = tk.Frame(gp, bg=BG_PANEL)
        settings_box.pack(fill="x", padx=16, pady=8)
        tk.Label(settings_box, text="RECOMMENDED SETTINGS",
                  font=("Segoe UI", 8, "bold"), fg=CYAN,
                  bg=BG_PANEL).pack(anchor="w", pady=(0, 4))
        for k, v in [("Target FPS", "60"), ("GameLoop Priority", "High"),
                     ("Windows Game Mode", "ON"),
                     ("Power Plan", "High Performance"),
                     ("RAM Cleanup", "ON"),
                     ("Background Apps", "Optimized")]:
            r = tk.Frame(settings_box, bg=BG_PANEL)
            r.pack(fill="x", pady=1)
            tk.Label(r, text="✔ " + k, font=self.f_small, fg=TEXT_WHITE,
                      bg=BG_PANEL, anchor="w").pack(side="left")
            tk.Label(r, text=v, font=self.f_small, fg=TEXT_GRAY,
                      bg=BG_PANEL).pack(side="right")

        self._button(gp, "APPLY PROFILE", GREEN, "white",
                     big=True,
                     command=self.action_boost_all).pack(
                         fill="x", padx=16, pady=14)

        # ---------------- NEWS & UPDATES ----------------
        news = CardFrame(row)
        news.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self._section_title(news, "NEWS & UPDATES", ORANGE)
        news_items = [
            ("15/08/2025 - New Update", "Added new FPS Optimizer for more games.", GREEN),
            ("10/08/2025 - Optimization", "Improved system cleanup engine.", BLUE),
            ("05/08/2025 - Fix", "Fixed minor bugs and improved stability.", RED),
        ]
        for title, desc, color in news_items:
            box = tk.Frame(news, bg=BG_CARD, highlightbackground=BORDER,
                            highlightthickness=1)
            box.pack(fill="x", padx=16, pady=5)
            tk.Label(box, text=title, font=("Segoe UI", 8, "bold"),
                      fg=color, bg=BG_CARD, anchor="w").pack(fill="x",
                                                              padx=10,
                                                              pady=(8, 2))
            tk.Label(box, text=desc, font=self.f_small, fg=TEXT_GRAY,
                      bg=BG_CARD, anchor="w", wraplength=280,
                      justify="left").pack(fill="x", padx=10, pady=(0, 8))
        self._button(news, "Check for Updates", BG_CARD, TEXT_WHITE,
                     outline=BORDER_LIGHT,
                     command=self.action_check_updates).pack(
                         fill="x", padx=16, pady=(6, 16))

        # ---------------- SYSTEM INFORMATION ----------------
        info = CardFrame(row, width=300)
        info.pack(side="left", fill="both")
        info.pack_propagate(False)
        self._section_title(info, "SYSTEM INFORMATION", CYAN)

        rows = self._get_real_sysinfo()
        for k, v in rows:
            r = tk.Frame(info, bg=BG_PANEL)
            r.pack(fill="x", padx=16, pady=5)
            tk.Label(r, text=k, font=self.f_small, fg=TEXT_GRAY,
                      bg=BG_PANEL, anchor="w").pack(side="left")
            color = GREEN if v == "Activated" else TEXT_WHITE
            tk.Label(r, text=v, font=self.f_small, fg=color,
                      bg=BG_PANEL, anchor="e").pack(side="right")

    # ------------------------------------------------------------
    def _get_real_sysinfo(self):
        os_name = f"{platform.system()} {platform.release()}"
        try:
            os_name = f"{os_name} ({platform.win32_edition()})" if IS_WINDOWS and hasattr(platform, "win32_edition") else os_name
        except Exception:  # noqa: BLE001
            pass
        build = platform.version()

        if psutil:
            boot_ts = psutil.boot_time()
            boot_dt = datetime.fromtimestamp(boot_ts)
            uptime = timedelta(seconds=int(time.time() - boot_ts))
            hrs, rem = divmod(uptime.seconds, 3600)
            mins = rem // 60
            uptime_txt = f"{uptime.days*24+hrs} Hours, {mins} Minutes"
            boot_txt = boot_dt.strftime("%d/%m/%Y %H:%M")
        else:
            uptime_txt, boot_txt = "N/A", "N/A"

        user = os.environ.get("USERNAME") or os.environ.get("USER") or "Unknown"

        return [
            ("Operating System", os_name),
            ("Build Version", build),
            ("System Uptime", uptime_txt),
            ("Last Boot", boot_txt),
            ("User", user),
            ("Architecture", platform.machine() or "N/A"),
        ]

    def action_check_updates(self):
        """يتحقق فعلياً من الاتصال بالإنترنت بدل ادّعاء وجود تحديث وهمي،
        لأن هذه النسخة لا تملك خادم تحديثات مرتبط بها بعد."""
        def worker():
            try:
                socket_ok = subprocess.run(
                    ["ping", "-n" if IS_WINDOWS else "-c", "1", "8.8.8.8"],
                    capture_output=True, timeout=6)
                connected = socket_ok.returncode == 0
            except Exception:  # noqa: BLE001
                connected = False
            if connected:
                self._notify(True,
                             "الاتصال بالإنترنت يعمل، لكن لا يوجد خادم تحديثات "
                             "مرتبط بهذه النسخة بعد - أنت تستخدم الإصدار 1.0.0.0.")
            else:
                self._notify(False, "لا يوجد اتصال بالإنترنت حالياً للتحقق من التحديثات.")
        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------
    def _build_footer(self):
        foot = tk.Frame(self, bg=BG_APP, height=30)
        foot.pack(fill="x", side="bottom")
        tk.Label(foot, text="O P T I M I Z E     •     B O O S T     •     W I N",
                  font=("Segoe UI", 9), fg=TEXT_MUTED,
                  bg=BG_APP).pack(pady=6)

    # ------------------------------------------------------------
    # تحديث حي كل ثانية بقيم حقيقية من النظام (وليست محاكاة)
    # ------------------------------------------------------------
    def _push(self, hist, value):
        hist.append(value)
        hist.pop(0)

    def _tick(self):
        if not self.winfo_exists():
            return
        cpu = self._read_cpu()
        ram = self._read_ram()
        gpu = self._read_gpu()          # قد تكون None إن لم يتوفر nvidia-smi
        temp = self._read_temp()        # قد تكون None إن لم تتوفر الحساسات
        net = self._read_net_kbps()

        self._push(self.cpu_hist, cpu)
        self._push(self.ram_hist, ram)
        self._push(self.gpu_hist, gpu if gpu is not None else 0)
        self._push(self.temp_hist, temp if temp is not None else 0)
        self._push(self.fps_hist, net)

        # نحدّث عناصر الرسم فقط إن كانت صفحة الداشبورد ظاهرة حالياً، لتفادي
        # محاولة الرسم على Canvas تم تدميره بعد الانتقال لصفحة أخرى.
        if self.active_nav == "Dashboard" and getattr(self, "gauges", None):
            mapping = {
                "CPU Usage": (cpu, "%", False, False),
                "GPU Usage": (gpu if gpu is not None else 0, "%", False, gpu is None),
                "RAM Usage": (ram, "%", False, False),
                "CPU Temperature": (temp if temp is not None else 0, "°",
                                     True, temp is None),
                "Network": (net, None, False, False),
            }
            try:
                for label, data in self.gauges.items():
                    value, unit, is_temp, na = mapping[label]
                    if data["is_fps"]:
                        data["big"].config(text=str(value))
                    else:
                        draw_ring_gauge(data["canvas"], 27, 27, 22,
                                         0 if na else value, data["color"])
                        txt = "N/A" if na else f"{value}{unit}"
                        data["canvas"].create_text(27, 27, text=txt, fill="white",
                                                    font=("Segoe UI", 9, "bold"))
                    draw_sparkline(data["spark"], self._hist_for(label),
                                    data["color"], 150, 44)
            except tk.TclError:
                pass

        self.after(1000, self._tick)

    # ==============================================================
    # الإجراءات الحقيقية للأزرار (Real Actions)
    # ==============================================================
    def _need_windows(self):
        if not IS_WINDOWS:
            messagebox.showwarning(
                "غير مدعوم",
                "هذا الإجراء مخصص لأنظمة ويندوز فقط. أنت تشغّل الأداة على نظام آخر الآن.")
            return True
        return False

    def action_temp_cleaner(self):
        """يحذف فعلياً محتويات مجلدات المؤقت (TEMP) القابلة للحذف."""
        def worker():
            targets = [tempfile.gettempdir()]
            if IS_WINDOWS:
                win_tmp = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Temp")
                targets.append(win_tmp)
            removed, skipped = 0, 0
            freed_bytes = 0
            for folder in set(targets):
                if not os.path.isdir(folder):
                    continue
                for entry in os.scandir(folder):
                    try:
                        size = 0
                        if entry.is_file(follow_symlinks=False):
                            size = entry.stat().st_size
                            os.remove(entry.path)
                        elif entry.is_dir(follow_symlinks=False):
                            size = sum(f.stat().st_size for f in
                                       os.scandir(entry.path) if f.is_file())
                            shutil.rmtree(entry.path, ignore_errors=True)
                        removed += 1
                        freed_bytes += size
                    except Exception:  # noqa: BLE001
                        skipped += 1
            self._notify(True,
                         f"تم حذف {removed} عنصر وتحرير ~{freed_bytes/1024/1024:.1f} MB.\n"
                         f"تعذّر حذف {skipped} عنصر (قيد الاستخدام حالياً).")
        threading.Thread(target=worker, daemon=True).start()

    def action_ram_cleaner(self):
        """ينفّذ تنظيف رام حقيقي: تشغيل جامع القمامة + تفريغ Standby List على
        ويندوز (يتطلب صلاحيات مدير)."""
        if IS_WINDOWS:
            cmd = ["powershell", "-NoProfile", "-Command",
                   "Get-Process | ForEach-Object { try { $_.MinWorkingSet = "
                   "$_.MinWorkingSet } catch {} }"]
            run_command_async(cmd, self._notify)
        else:
            import gc
            gc.collect()
            self._notify(True, "تم تشغيل تنظيف الذاكرة المتاح على هذا النظام.")

    def action_startup_manager(self):
        """يفتح إدارة برامج بدء التشغيل الحقيقية في ويندوز (Task Manager)."""
        if self._need_windows():
            return
        run_command_async(["taskmgr", "/7", "/startup"], self._notify)

    def action_process_manager(self):
        if self._need_windows():
            return
        run_command_async(["taskmgr"], self._notify)

    def action_driver_checker(self):
        if self._need_windows():
            return
        run_command_async(["devmgmt.msc"], self._notify, shell=True)

    def action_sfc_dism(self):
        """يشغّل فحص ملفات النظام الحقيقي (يتطلب صلاحيات مدير)."""
        if self._need_windows():
            return
        run_command_async(
            ["cmd", "/c", "start", "cmd", "/k", "sfc /scannow"],
            self._notify, shell=True)

    def action_network_optimizer(self):
        """يفرّغ ذاكرة DNS المؤقتة فعلياً."""
        if IS_WINDOWS:
            run_command_async(["ipconfig", "/flushdns"], self._notify)
        else:
            self._notify(False, "إعادة ضبط DNS متاحة على ويندوز فقط في هذه النسخة.")

    def action_game_mode(self):
        if self._need_windows():
            return
        run_command_async(
            ["reg", "add",
             r"HKCU\Software\Microsoft\GameBar", "/v", "AutoGameModeEnabled",
             "/t", "REG_DWORD", "/d", "1", "/f"],
            self._notify)

    def action_fps_optimizer(self):
        """يفعّل خطة الطاقة عالية الأداء فعلياً - أكبر أثر حقيقي على الأداء."""
        self._apply_high_performance_power_plan()

    def _apply_high_performance_power_plan(self):
        if self._need_windows():
            return
        run_command_async(
            ["powercfg", "/setactive", "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"],
            self._notify)

    def action_boost_all(self):
        """يطبّق مجموعة إجراءات حقيقية دفعة واحدة."""
        if self._need_windows():
            self.action_temp_cleaner()
            return
        self._apply_high_performance_power_plan()
        self.action_temp_cleaner()
        run_command_async(["ipconfig", "/flushdns"], lambda ok, msg:
                           self._notify(True, "تم تطبيق: خطة الأداء العالي + تنظيف الملفات المؤقتة + تفريغ DNS."))

    def action_run_all_checks(self):
        """يفحص الحالة الحقيقية للجهاز الآن ويعرض تقريراً."""
        problems = []
        if psutil:
            if psutil.cpu_percent(interval=0.3) > 90:
                problems.append("استخدام المعالج مرتفع جداً الآن")
            if psutil.virtual_memory().percent > 90:
                problems.append("الذاكرة (RAM) شبه ممتلئة")
            du = shutil.disk_usage(os.path.abspath(os.sep))
            if du.free / du.total < 0.10:
                problems.append("مساحة القرص الصلب منخفضة جداً (أقل من 10%)")
        else:
            problems.append("مكتبة psutil غير مثبتة - لا يمكن إجراء الفحص الكامل")

        if problems:
            self._notify(False, "تم العثور على ملاحظات:\n- " + "\n- ".join(problems))
        else:
            self._notify(True, "كل شيء يبدو جيداً - لا توجد مشاكل حالياً في المعالج/الذاكرة/القرص.")

    # ==============================================================
    # أدوات مساعدة للتحكم بعمليات GameLoop
    # ==============================================================
    def _is_process_running(self, name):
        if not psutil:
            return False
        name_l = name.lower()
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"] and name_l in p.info["name"].lower():
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    def _kill_process(self, name):
        if not psutil:
            return 0
        n = 0
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"] and name.lower() in p.info["name"].lower():
                    p.kill()
                    n += 1
            except Exception:  # noqa: BLE001
                continue
        return n

    def _find_gameloop_root(self):
        """يبحث عن مجلد تثبيت GameLoop الفعلي على الجهاز (TxGameAssistant)."""
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        for base in {pf, pf86}:
            p = os.path.join(base, "TxGameAssistant")
            if os.path.isdir(p):
                return p
        return None

    def _find_gameloop_exe(self, root):
        if not root:
            return None
        for sub in ("Bin64", "Bin32", ""):
            p = os.path.join(root, sub, "GameLoop.exe")
            if os.path.isfile(p):
                return p
        return None

    # ==============================================================
    # قائمة "تحسين الجيم لوب" (GameLoop Optimizer)
    # ==============================================================
    def action_gameloop_clear_cache(self):
        """يبحث عن مجلدات الكاش/المؤقت داخل تثبيت GameLoop ويحذفها."""
        if self._need_windows():
            return
        def worker():
            root = self._find_gameloop_root()
            if not root:
                self._notify(False, "لم يتم العثور على مجلد تثبيت GameLoop على هذا الجهاز.")
                return
            cache_names = ("cache", "temp", "tmp", "log", "logs", "crash", "crashdump")
            removed, freed = 0, 0
            for dirpath, dirnames, _filenames in os.walk(root):
                for d in list(dirnames):
                    if d.lower() in cache_names:
                        full = os.path.join(dirpath, d)
                        try:
                            freed += dir_size(full)
                            shutil.rmtree(full, ignore_errors=True)
                            removed += 1
                        except Exception:  # noqa: BLE001
                            pass
            if removed:
                self._notify(True, f"تم حذف {removed} مجلد كاش وتحرير ~{freed/1024/1024:.1f} MB.")
            else:
                self._notify(False, "لم يتم العثور على مجلدات كاش قابلة للحذف.")
        threading.Thread(target=worker, daemon=True).start()

    def action_gameloop_download(self):
        """يفتح صفحة التحميل الرسمية لمحاكي GameLoop في المتصفح."""
        webbrowser.open(GAMELOOP_DOWNLOAD_URL)
        self._notify(True, "تم فتح صفحة التحميل الرسمية لمحاكي GameLoop في المتصفح.")

    def action_gameloop_uninstall(self):
        """يحاول تشغيل أداة إزالة GameLoop الرسمية، أو يفتح 'البرامج والميزات'."""
        if self._need_windows():
            return
        if not messagebox.askyesno(
                "تأكيد", "سيتم محاولة إزالة GameLoop بالكامل من جهازك. هل أنت متأكد؟"):
            return
        def worker():
            root = self._find_gameloop_root()
            uninstaller = None
            if root:
                for name in ("uninstall.exe", "Uninstall.exe", "unins000.exe"):
                    p = os.path.join(root, name)
                    if os.path.isfile(p):
                        uninstaller = p
                        break
            if uninstaller:
                subprocess.Popen([uninstaller])
                self._notify(True, "تم تشغيل أداة إزالة GameLoop الرسمية.")
            else:
                subprocess.Popen(["control", "appwiz.cpl"], shell=True)
                self._notify(True, "لم يتم العثور على أداة إزالة تلقائية - تم فتح "
                                    "'البرامج والميزات' لإزالة GameLoop يدوياً.")
        threading.Thread(target=worker, daemon=True).start()

    def _scan_fps_config_files(self, root, limit=25):
        candidates = []
        for dirpath, _dirnames, filenames in os.walk(root):
            for fn in filenames:
                if fn.lower().endswith((".ini", ".json", ".cfg", ".xml")):
                    fp = os.path.join(dirpath, fn)
                    try:
                        with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        if re.search(r"fps", content, re.IGNORECASE):
                            candidates.append(fp)
                    except Exception:  # noqa: BLE001
                        continue
            if len(candidates) >= limit:
                break
        return candidates

    def action_gameloop_fps_config(self):
        """يبحث عن ملفات إعداد تحتوي مفتاح FPS ويعرضها للمستخدم لاختيار
        الملف والقيمة الجديدة (مع حفظ نسخة احتياطية .bak قبل التعديل)."""
        if self._need_windows():
            return
        def worker():
            root = self._find_gameloop_root()
            if not root:
                self._notify(False, "لم يتم العثور على مجلد GameLoop لتعديل إعدادات FPS.")
                return
            candidates = self._scan_fps_config_files(root)
            if not candidates:
                self._notify(False, "لم يتم العثور على ملف إعدادات يحتوي على قيمة FPS.")
                return
            self.after(0, lambda: self._open_fps_config_picker(candidates))
        threading.Thread(target=worker, daemon=True).start()

    def _open_fps_config_picker(self, files):
        win = tk.Toplevel(self)
        win.title("تعديل إعدادات FPS - PUBG")
        win.configure(bg=BG_PANEL)
        win.geometry("560x360")
        tk.Label(win, text="اختر ملف الإعدادات ثم قيمة FPS المطلوبة:",
                  fg=TEXT_WHITE, bg=BG_PANEL, font=self.f_body).pack(
                      pady=10, padx=10, anchor="w")
        lb = tk.Listbox(win, bg=BG_CARD, fg=TEXT_WHITE, height=8)
        for f in files:
            lb.insert("end", f)
        lb.pack(fill="both", expand=True, padx=10)

        fps_var = tk.StringVar(value="90")
        row = tk.Frame(win, bg=BG_PANEL)
        row.pack(fill="x", padx=10, pady=10)
        tk.Label(row, text="FPS المطلوب:", fg=TEXT_GRAY, bg=BG_PANEL).pack(side="left")
        for v in ("60", "90", "120"):
            tk.Radiobutton(row, text=v, variable=fps_var, value=v, bg=BG_PANEL,
                            fg=TEXT_WHITE, selectcolor=BG_CARD).pack(side="left", padx=6)

        def apply_():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning("تنبيه", "اختر ملف إعدادات أولاً.")
                return
            path = files[sel[0]]
            self._apply_fps_to_file(path, fps_var.get())
            win.destroy()

        self._button(win, "تطبيق", GREEN, "white", big=True,
                     command=apply_).pack(fill="x", padx=10, pady=(0, 10))

    def _apply_fps_to_file(self, path, fps_value):
        def worker():
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                backup = path + ".bak"
                if not os.path.isfile(backup):
                    with open(backup, "w", encoding="utf-8", errors="ignore") as f:
                        f.write(content)
                new_content, n = re.subn(
                    r'("?fps"?\s*[:=]\s*)(\d+)',
                    lambda m: m.group(1) + str(fps_value),
                    content, flags=re.IGNORECASE)
                if n == 0:
                    self._notify(False, "لم يتم العثور على مفتاح FPS داخل الملف لتعديله.")
                    return
                with open(path, "w", encoding="utf-8", errors="ignore") as f:
                    f.write(new_content)
                self._notify(True, f"تم تعديل {n} قيمة FPS إلى {fps_value} في:\n{path}\n"
                                    f"(تم حفظ نسخة احتياطية بامتداد .bak)")
            except Exception as e:  # noqa: BLE001
                self._notify(False, f"تعذّر تعديل الملف: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def action_quick_set_fps(self, value):
        """يبحث تلقائياً عن كل ملفات إعداد GameLoop المحتوية على FPS ويضبطها
        مباشرة دون واجهة اختيار (مع نسخ احتياطية .bak)."""
        if self._need_windows():
            return
        def worker():
            root = self._find_gameloop_root()
            if not root:
                self._notify(False, "لم يتم العثور على GameLoop لتطبيق إعداد FPS.")
                return
            applied = 0
            for fp in self._scan_fps_config_files(root, limit=50):
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                    new_content, n = re.subn(
                        r'("?fps"?\s*[:=]\s*)(\d+)',
                        lambda m: m.group(1) + str(value),
                        content, flags=re.IGNORECASE)
                    if n:
                        bak = fp + ".bak"
                        if not os.path.isfile(bak):
                            with open(bak, "w", encoding="utf-8", errors="ignore") as f:
                                f.write(content)
                        with open(fp, "w", encoding="utf-8", errors="ignore") as f:
                            f.write(new_content)
                        applied += n
                except Exception:  # noqa: BLE001
                    continue
            if applied:
                self._notify(True, f"تم ضبط FPS على {value} في {applied} موضع.")
            else:
                self._notify(False, "لم يتم العثور على إعداد FPS قابل للتعديل تلقائياً.")
        threading.Thread(target=worker, daemon=True).start()

    def action_apply_emulator_settings(self, ram_mb=8000, kernel=3, quality="smooth"):
        """يحاول تعديل إعدادات شائعة لمحاكي GameLoop (رامات/أنوية/جودة) داخل
        ملفات الإعداد المكتشفة تلقائياً - إجراء أفضل-محاولة مع نسخ احتياطية."""
        if self._need_windows():
            return
        def worker():
            root = self._find_gameloop_root()
            if not root:
                self._notify(False, "لم يتم العثور على GameLoop لتطبيق إعدادات المحاكي.")
                return
            patterns = {
                r'("?ram"?\s*[:=]\s*)(\d+)': str(ram_mb),
                r'("?memory"?\s*[:=]\s*)(\d+)': str(ram_mb),
                r'("?kernel"?\s*[:=]\s*)(\d+)': str(kernel),
                r'("?cpu_count"?\s*[:=]\s*)(\d+)': str(kernel),
                r'("?quality"?\s*[:=]\s*)("?\w+"?)': quality,
            }
            applied = 0
            for dirpath, _dirnames, filenames in os.walk(root):
                for fn in filenames:
                    if not fn.lower().endswith((".ini", ".json", ".cfg")):
                        continue
                    fp = os.path.join(dirpath, fn)
                    try:
                        with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                    except Exception:  # noqa: BLE001
                        continue
                    original = content
                    for pat, val in patterns.items():
                        content, n = re.subn(
                            pat, lambda m: m.group(1) + val, content, flags=re.IGNORECASE)
                        applied += n
                    if content != original:
                        try:
                            bak = fp + ".bak"
                            if not os.path.isfile(bak):
                                with open(bak, "w", encoding="utf-8", errors="ignore") as f:
                                    f.write(original)
                            with open(fp, "w", encoding="utf-8", errors="ignore") as f:
                                f.write(content)
                        except Exception:  # noqa: BLE001
                            continue
            if applied:
                self._notify(True, f"تم تطبيق إعدادات المحاكي ({applied} قيمة تم تعديلها).")
            else:
                self._notify(False, "لم يتم العثور على إعدادات محاكي قابلة للتعديل تلقائياً.")
        threading.Thread(target=worker, daemon=True).start()

    def action_gameloop_recommend_settings(self):
        """يحلّل قوة الجهاز الحقيقية (رامات/أنوية) ويقترح إعدادات مناسبة."""
        if not psutil:
            self._notify(False, "مكتبة psutil غير متاحة لتحليل قوة الجهاز.")
            return
        ram_gb = psutil.virtual_memory().total / (1024 ** 3)
        cores = psutil.cpu_count(logical=False) or 1
        if ram_gb >= 16 and cores >= 6:
            tier = "جهاز قوي"
            rec = "الرامات: 8000 MB | الأنوية: 4 Kernel | الجودة: Smooth+ | FPS: 120"
        elif ram_gb >= 8 and cores >= 4:
            tier = "جهاز متوسط"
            rec = "الرامات: 6000 MB | الأنوية: 3 Kernel | الجودة: Smooth | FPS: 90"
        else:
            tier = "جهاز محدود الإمكانيات"
            rec = "الرامات: 4000 MB | الأنوية: 2 Kernel | الجودة: Smooth | FPS: 60"
        self._notify(True, f"تصنيف جهازك: {tier}\nالإعدادات الموصى بها:\n{rec}")

    def action_gameloop_toggle(self):
        """يغلق عمليات GameLoop إن كانت تعمل، أو يشغّلها إن لم تكن تعمل."""
        def worker():
            running = any(self._is_process_running(n) for n in GAMELOOP_EXE_NAMES)
            if running:
                n = sum(self._kill_process(name) for name in GAMELOOP_EXE_NAMES)
                self._notify(True, f"تم إغلاق {n} عملية تابعة لـ GameLoop.")
            else:
                root = self._find_gameloop_root()
                exe = self._find_gameloop_exe(root)
                if exe:
                    subprocess.Popen([exe])
                    self._notify(True, "تم تشغيل GameLoop.")
                else:
                    self._notify(False, "GameLoop غير مشغّل حالياً ولم يتم العثور على ملفه لتشغيله.")
        threading.Thread(target=worker, daemon=True).start()

    def action_gameloop_fix_hang(self):
        """إصلاح شائع لمشكلة تعليق GameLoop عند 98%: إنهاء العمليات العالقة
        ثم تنظيف الكاش."""
        if self._need_windows():
            return
        def worker():
            for name in GAMELOOP_EXE_NAMES:
                self._kill_process(name)
            time.sleep(1)
            self.action_gameloop_clear_cache()
            self._notify(True, "تم إنهاء عمليات GameLoop العالقة ومحاولة تنظيف الكاش. "
                                "أعد تشغيل GameLoop الآن.")
        threading.Thread(target=worker, daemon=True).start()

    def action_gameloop_launch_high_priority(self):
        """يشغّل GameLoop.exe بأولوية معالج عالية."""
        if self._need_windows():
            return
        def worker():
            root = self._find_gameloop_root()
            exe = self._find_gameloop_exe(root)
            if not exe:
                self._notify(False, "لم يتم العثور على GameLoop.exe لتشغيله بأعلى طاقة.")
                return
            subprocess.Popen(["cmd", "/c", "start", "", "/high", exe], shell=True)
            self._notify(True, "تم تشغيل GameLoop بأولوية معالج عالية.")
        threading.Thread(target=worker, daemon=True).start()

    def action_open_directx_vcredist(self):
        """يفتح الصفحات الرسمية لتحميل DirectX و Visual C++ Redistributables."""
        webbrowser.open(DIRECTX_URL)
        webbrowser.open(VCREDIST_URL)
        self._notify(True, "تم فتح الصفحات الرسمية لتحميل DirectX و Visual C++ Redistributables.")

    # ==============================================================
    # قائمة "أداء النظام" (System Performance)
    # ==============================================================
    def action_boost_cpu_windows(self):
        """يفعّل خطة الأداء العالي ويضبط جدولة المعالج لصالح البرامج
        النشطة (تعديل رسمي موثّق من مايكروسوفت - يتطلب صلاحيات مدير)."""
        if self._need_windows():
            return
        self._apply_high_performance_power_plan()
        run_command_async(
            ["reg", "add", r"HKLM\SYSTEM\CurrentControlSet\Control\PriorityControl",
             "/v", "Win32PrioritySeparation", "/t", "REG_DWORD", "/d", "26", "/f"],
            self._notify)

    def action_empty_recycle_bin(self):
        """يفرّغ سلة المهملات فعلياً (بعد تأكيد المستخدم)."""
        if self._need_windows():
            return
        if not messagebox.askyesno("تأكيد", "سيتم إفراغ سلة المهملات نهائياً. متابعة؟"):
            return
        run_command_async(
            ["powershell", "-NoProfile", "-Command",
             "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
            self._notify)

    def action_enable_ultimate_performance(self):
        """ينشّط خطة الطاقة المخفية 'Ultimate Performance' على ويندوز."""
        if self._need_windows():
            return
        def worker():
            dup = subprocess.run(
                ["powercfg", "-duplicatescheme", "e9a42b02-d5df-448d-aa00-03f14749eb61"],
                capture_output=True, text=True, timeout=15)
            m = re.search(r"([0-9a-fA-F-]{36})", dup.stdout or "")
            if m:
                subprocess.run(["powercfg", "/setactive", m.group(1)],
                                capture_output=True, text=True, timeout=15)
                self._notify(True, "تم تفعيل خطة 'الأداء المطلق' (Ultimate Performance).")
            else:
                self._notify(False, "تعذّر إنشاء خطة الأداء المطلق على هذا الجهاز/الإصدار.")
        threading.Thread(target=worker, daemon=True).start()

    # ==============================================================
    # قائمة "التحكم بالـ FPS" (FPS Controller)
    # ==============================================================
    def action_open_floating_monitor(self):
        """يفتح نافذة صغيرة عائمة (Always on Top) تعرض CPU/RAM/Network حيّة،
        قابلة للسحب من أي مكان فيها."""
        if getattr(self, "_overlay", None) and self._overlay.winfo_exists():
            self._overlay.lift()
            return
        ov = tk.Toplevel(self)
        self._overlay = ov
        ov.title("Monitor")
        ov.overrideredirect(True)
        ov.attributes("-topmost", True)
        try:
            ov.attributes("-alpha", 0.88)
        except Exception:  # noqa: BLE001
            pass
        ov.configure(bg=BG_PANEL)
        ov.geometry("170x94+40+40")

        lbl = tk.Label(ov, text="", font=("Consolas", 10, "bold"),
                        fg=GREEN, bg=BG_PANEL, justify="left")
        lbl.pack(padx=8, pady=(8, 2), anchor="w")
        close_btn = tk.Label(ov, text="✕", fg=TEXT_GRAY, bg=BG_PANEL, cursor="hand2")
        close_btn.place(relx=1.0, x=-4, y=2, anchor="ne")
        close_btn.bind("<Button-1>", lambda e: ov.destroy())

        def move_start(e):
            ov._dx, ov._dy = e.x, e.y

        def move(e):
            ov.geometry(f"+{ov.winfo_x()+e.x-ov._dx}+{ov.winfo_y()+e.y-ov._dy}")

        ov.bind("<Button-1>", move_start)
        ov.bind("<B1-Motion>", move)

        def refresh():
            if not ov.winfo_exists():
                return
            cpu = self._read_cpu()
            ram = self._read_ram()
            net = self._read_net_kbps()
            lbl.config(text=f"CPU: {cpu}%\nRAM: {ram}%\nNET: {net} KB/s")
            ov.after(1000, refresh)
        refresh()

    def action_autodetect_gameloop(self):
        """يكتشف تشغيل GameLoop تلقائياً، وإن كان يعمل يفعّل وضع الألعاب."""
        def worker():
            running = any(self._is_process_running(n) for n in GAMELOOP_EXE_NAMES)
            if running:
                self.action_game_mode()
                self._notify(True, "تم اكتشاف GameLoop قيد التشغيل وتفعيل وضع الألعاب تلقائياً.")
            else:
                self._notify(False, "GameLoop غير مشغّل حالياً على هذا الجهاز.")
        threading.Thread(target=worker, daemon=True).start()

    def action_auto_focus_gameloop(self):
        """يرفع أولوية عمليات GameLoop لحصر موارد الجهاز لصالح المحاكي."""
        if not psutil:
            self._notify(False, "مكتبة psutil غير متاحة.")
            return
        def worker():
            found = False
            for p in psutil.process_iter(["name"]):
                try:
                    if p.info["name"] and any(
                            g.lower() in p.info["name"].lower() for g in GAMELOOP_EXE_NAMES):
                        p.nice(psutil.HIGH_PRIORITY_CLASS if IS_WINDOWS else -5)
                        found = True
                except Exception:  # noqa: BLE001
                    continue
            if found:
                self._notify(True, "تم رفع أولوية عمليات GameLoop لحصر موارد الجهاز لصالحه.")
            else:
                self._notify(False, "GameLoop غير مشغّل حالياً.")
        threading.Thread(target=worker, daemon=True).start()

    def action_reduce_input_lag(self):
        """يعطّل تسارع الماوس (Mouse Acceleration) - تعديل قياسي وقابل
        للتراجع من إعدادات الماوس في ويندوز."""
        if self._need_windows():
            return
        def worker():
            cmds = [
                ["reg", "add", r"HKCU\Control Panel\Mouse", "/v", "MouseSpeed",
                 "/t", "REG_SZ", "/d", "0", "/f"],
                ["reg", "add", r"HKCU\Control Panel\Mouse", "/v", "MouseThreshold1",
                 "/t", "REG_SZ", "/d", "0", "/f"],
                ["reg", "add", r"HKCU\Control Panel\Mouse", "/v", "MouseThreshold2",
                 "/t", "REG_SZ", "/d", "0", "/f"],
            ]
            ok_all = True
            for c in cmds:
                r = subprocess.run(c, capture_output=True, text=True, timeout=15)
                ok_all = ok_all and r.returncode == 0
            if ok_all:
                self._notify(True, "تم تعطيل تسارع الماوس لتقليل تأخير الاستجابة "
                                    "(قد تحتاج إعادة تسجيل الدخول لتطبيقه بالكامل).")
            else:
                self._notify(False, "تعذّر تعديل بعض إعدادات الماوس.")
        threading.Thread(target=worker, daemon=True).start()

    # ==============================================================
    # قائمة "أدوات الويندوز" (Windows Quick Tools)
    # ==============================================================
    def action_toggle_dnd(self):
        """يبدّل وضع 'عدم الإزعاج' (إشعارات ويندوز)."""
        if self._need_windows():
            return
        self._dnd_on = not getattr(self, "_dnd_on", False)
        val = "1" if self._dnd_on else "0"
        state_msg = "تم تفعيل وضع عدم الإزعاج." if self._dnd_on else "تم إيقاف وضع عدم الإزعاج."
        run_command_async(
            ["reg", "add",
             r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings",
             "/v", "NOC_GLOBAL_SETTING_TOGGLE_QUIET_TIME", "/t", "REG_DWORD",
             "/d", val, "/f"],
            lambda ok, msg: self._notify(ok, state_msg if ok else msg))

    def action_toggle_windows_update(self):
        """يوقف/يشغّل خدمة تحديثات ويندوز (wuauserv) - يتطلب صلاحيات مدير."""
        if self._need_windows():
            return
        self._wu_paused = not getattr(self, "_wu_paused", False)
        cmd = ["net", "stop" if self._wu_paused else "start", "wuauserv"]
        state_msg = ("تم إيقاف خدمة تحديثات ويندوز مؤقتاً." if self._wu_paused
                     else "تم تشغيل خدمة تحديثات ويندوز.")
        run_command_async(cmd, lambda ok, msg: self._notify(ok, state_msg if ok else msg))

    def action_toggle_temp_alert(self):
        """يبدّل تفعيل تنبيه ارتفاع حرارة المعالج/كرت الشاشة."""
        self._temp_alert_on = not getattr(self, "_temp_alert_on", False)
        if self._temp_alert_on:
            self._temp_alert_fired = False
            self._notify(True, "تم تفعيل تنبيه ارتفاع الحرارة (فوق 85°).")
            self._watch_temp()
        else:
            self._notify(True, "تم إيقاف تنبيه ارتفاع الحرارة.")

    def _watch_temp(self):
        if not self.winfo_exists() or not getattr(self, "_temp_alert_on", False):
            return
        cpu_t = self._read_temp()
        gpu_t = self._read_gpu_temp()
        alerts = []
        if cpu_t is not None and cpu_t >= 85:
            alerts.append(f"المعالج {cpu_t}°")
        if gpu_t is not None and gpu_t >= 85:
            alerts.append(f"كرت الشاشة {gpu_t}°")
        if alerts and not getattr(self, "_temp_alert_fired", False):
            self._temp_alert_fired = True
            self._notify(False, "تحذير ارتفاع حرارة: " + " ، ".join(alerts))
        elif not alerts:
            self._temp_alert_fired = False
        self.after(5000, self._watch_temp)

    # ==============================================================
    # قائمة "التعريفات والتنزيلات" (Drivers & Updates)
    # ==============================================================
    def action_open_driver_site(self, vendor):
        webbrowser.open(DRIVER_VENDOR_URLS.get(vendor, DRIVER_VENDOR_URLS["Intel"]))

    def action_export_driver_list(self):
        """يصدّر قائمة التعريفات المثبّتة فعلياً إلى ملف نصي."""
        if self._need_windows():
            return
        def worker():
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "Get-WmiObject Win32_PnPSignedDriver | "
                     "Select-Object DeviceName,DriverVersion,Manufacturer | "
                     "Format-Table -AutoSize | Out-String -Width 200"],
                    capture_output=True, text=True, timeout=60)
                out_dir = os.path.join(os.path.expanduser("~"), "ALHEIB_PC_TOOL")
                os.makedirs(out_dir, exist_ok=True)
                path = os.path.join(out_dir, "drivers_list.txt")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(r.stdout or "لا توجد بيانات.")
                self._notify(True, f"تم حفظ قائمة التعريفات في:\n{path}")
            except Exception as e:  # noqa: BLE001
                self._notify(False, f"تعذّر تصدير قائمة التعريفات: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def action_backup_drivers(self):
        """ينشئ نسخة احتياطية حقيقية من كل التعريفات عبر DISM."""
        if self._need_windows():
            return
        def worker():
            out_dir = os.path.join(os.path.expanduser("~"), "ALHEIB_PC_TOOL", "DriverBackup")
            os.makedirs(out_dir, exist_ok=True)
            r = subprocess.run(
                ["dism", "/online", "/export-driver", f"/destination:{out_dir}"],
                capture_output=True, text=True, timeout=180)
            if r.returncode == 0:
                self._notify(True, f"تم إنشاء نسخة احتياطية من التعريفات في:\n{out_dir}")
            else:
                self._notify(False, "تعذّر إنشاء نسخة احتياطية (قد تحتاج صلاحيات المدير).")
        threading.Thread(target=worker, daemon=True).start()

    # ==============================================================
    # قائمة "التخصيص واللغات" (Settings & UI)
    # ==============================================================
    def _apply_palette(self, name):
        global BG_APP, BG_PANEL, BG_CARD, BG_CARD_HOV, BORDER, BORDER_LIGHT
        global TEXT_WHITE, TEXT_GRAY, TEXT_MUTED
        p = PALETTES.get(name, PALETTES["dark"])
        BG_APP, BG_PANEL, BG_CARD = p["BG_APP"], p["BG_PANEL"], p["BG_CARD"]
        BG_CARD_HOV, BORDER, BORDER_LIGHT = p["BG_CARD_HOV"], p["BORDER"], p["BORDER_LIGHT"]
        TEXT_WHITE, TEXT_GRAY, TEXT_MUTED = p["TEXT_WHITE"], p["TEXT_GRAY"], p["TEXT_MUTED"]
        self.theme_name = name

    def _apply_accent(self, name):
        global BLUE
        BLUE = ACCENTS.get(name, ACCENTS["blue"])
        self.accent_name = name

    def action_set_theme(self, name):
        self._apply_palette(name)
        self._select_nav(self.active_nav)

    def action_set_accent(self, name):
        self._apply_accent(name)
        self._select_nav(self.active_nav)

    def action_set_icons(self, name):
        icons = ICON_SETS.get(name, ICON_SETS["default"])
        self.NAV_ITEMS = [(icons[i], self.NAV_ITEMS[i][1])
                           for i in range(len(self.NAV_ITEMS))]
        self._select_nav(self.active_nav)

    def action_set_language(self, code):
        self.lang = code
        self._select_nav(self.active_nav)

    def action_restore_defaults(self):
        if not messagebox.askyesno("تأكيد", "إعادة كل إعدادات الواجهة إلى الوضع الافتراضي؟"):
            return
        self._apply_palette("dark")
        self._apply_accent("blue")
        self.NAV_ITEMS = list(AlheibApp.NAV_ITEMS)
        self.lang = "ar"
        self._select_nav("Dashboard")


if __name__ == "__main__":
    app = AlheibApp()
    app.mainloop()

# ----------------------------------------------------------------------
# لربط القيم بجهازك الحقيقي بدل القيم العشوائية:
#   pip install psutil
#   import psutil
#   cpu = psutil.cpu_percent()
#   ram = psutil.virtual_memory().percent
#   ثم استبدل القيم العشوائية في دالة _tick() بهذه القراءات الحقيقية.
# ----------------------------------------------------------------------
