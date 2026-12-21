"""
gui.py — Nexus Optimizer v2.5 modern dark Fluent-style desktop UI.
Built with stdlib tkinter/ttk + custom Canvas ring gauges & live sparkline charts
(zero mandatory third-party GUI dependencies).
"""

import collections
import datetime
import json
import platform
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from nexus_optimizer.core.bindings import IS_WINDOWS
from nexus_optimizer.core.config import (
    ACCENT_THEMES,
    APP_NAME,
    APP_VERSION,
    DEFAULT_CONFIG,
    load_config,
    save_config,
)
from nexus_optimizer.core.privileges import is_admin
from nexus_optimizer.core.system_info import get_system_snapshot, list_top_processes
from nexus_optimizer.engine import OptimizationEngine
from nexus_optimizer.managers.maintenance_manager import MaintenanceManager, format_bytes
from nexus_optimizer.managers.scheduler_manager import SYSTEM_CRITICAL
from nexus_optimizer.managers.startup_manager import list_startup_items

try:
    import psutil
except ImportError:
    psutil = None

# Surface tokens
BG = "#0d0f15"
SIDEBAR = "#131620"
CARD = "#191d29"
CARD_ALT = "#212636"
BORDER = "#2a3044"
TEXT = "#f1f3f9"
MUTED = "#8f98b2"
GREEN = "#22c55e"
CYAN = "#06b6d4"
AMBER = "#f59e0b"
RED = "#ef4444"


class RingGauge(tk.Canvas):
    """Smooth Canvas circular progress ring for KPI metrics."""
    def __init__(self, parent, title: str, color: str, size: int = 88, **kw):
        super().__init__(parent, width=size, height=size, bg=CARD, highlightthickness=0, **kw)
        self.title = title
        self.color = color
        self.size = size
        self.value = 0.0
        self.label_text = "—"
        self.draw()

    def set_value(self, pct: float, label_text: str | None = None, color: str | None = None):
        self.value = max(0.0, min(100.0, float(pct)))
        self.label_text = label_text if label_text is not None else f"{self.value:.0f}%"
        if color:
            self.color = color
        self.draw()

    def draw(self):
        self.delete("all")
        pad = 9
        s = self.size
        # Track ring
        self.create_oval(pad, pad, s - pad, s - pad, outline="#272c3d", width=7)
        # Value arc
        extent = -3.6 * self.value
        if abs(extent) > 0.5:
            self.create_arc(
                pad, pad, s - pad, s - pad,
                start=90, extent=extent,
                style="arc", outline=self.color, width=7,
            )
        self.create_text(
            s / 2, s / 2 - 2, text=self.label_text,
            fill=TEXT, font=("Segoe UI", 13, "bold"),
        )


class SparklineChart(tk.Canvas):
    """Lightweight rolling dual-line chart for CPU & RAM history."""
    def __init__(self, parent, max_points: int = 40, **kw):
        super().__init__(parent, height=120, bg="#12151f", highlightthickness=0, **kw)
        self.max_points = max_points
        self.cpu_hist = collections.deque([0.0] * max_points, maxlen=max_points)
        self.ram_hist = collections.deque([0.0] * max_points, maxlen=max_points)
        self.accent = "#7c5cff"
        self.bind("<Configure>", lambda e: self.draw())

    def push(self, cpu: float, ram: float, accent: str | None = None):
        self.cpu_hist.append(max(0.0, min(100.0, cpu)))
        self.ram_hist.append(max(0.0, min(100.0, ram)))
        if accent:
            self.accent = accent
        self.draw()

    def draw(self):
        self.delete("all")
        w = max(120, self.winfo_width())
        h = max(80, self.winfo_height())
        pad_x, pad_y = 10, 14
        plot_w = w - pad_x * 2
        plot_h = h - pad_y * 2

        # Gridlines
        for frac in (0.25, 0.5, 0.75):
            y = pad_y + plot_h * frac
            self.create_line(pad_x, y, w - pad_x, y, fill="#1e2333", dash=(3, 4))

        def to_pts(vals):
            n = len(vals)
            step = plot_w / max(1, n - 1)
            pts = []
            for i, v in enumerate(vals):
                pts.append(pad_x + i * step)
                pts.append(pad_y + plot_h * (1.0 - v / 100.0))
            return pts

        ram_pts = to_pts(self.ram_hist)
        cpu_pts = to_pts(self.cpu_hist)
        if len(ram_pts) >= 4:
            self.create_line(*ram_pts, fill=GREEN, width=2, smooth=True)
        if len(cpu_pts) >= 4:
            self.create_line(*cpu_pts, fill=self.accent, width=2.2, smooth=True)

        # Legend
        self.create_text(pad_x + 4, 8, anchor="w", text="● CPU", fill=self.accent, font=("Segoe UI", 8, "bold"))
        self.create_text(pad_x + 56, 8, anchor="w", text="● RAM", fill=GREEN, font=("Segoe UI", 8, "bold"))
        self.create_text(w - pad_x, 8, anchor="e", text="100%", fill=MUTED, font=("Segoe UI", 8))


class NexusApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry("1120x720")
        self.root.minsize(920, 620)
        self.root.configure(bg=BG)

        self.cfg = load_config()
        self.accent_info = ACCENT_THEMES.get(self.cfg.get("accent_theme", "violet"), ACCENT_THEMES["violet"])
        self.accent = self.accent_info["primary"]
        self.accent_hover = self.accent_info["hover"]

        self.maint = MaintenanceManager()
        self.engine = OptimizationEngine(
            self.cfg,
            on_log=lambda m: self.root.after(0, self.append_log, m),
            on_state=lambda s: self.root.after(0, self.on_engine_state, s),
        )
        self.scan_cancel = False
        self.current_page = "dashboard"
        self.proc_sort = "ram"
        self.last_snap = get_system_snapshot()

        self._setup_styles()
        self._build_layout()
        self.show_page("dashboard")
        self._schedule_metrics()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure(
            "Treeview",
            background=CARD,
            foreground=TEXT,
            fieldbackground=CARD,
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=CARD_ALT,
            foreground=TEXT,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", self.accent)])

    def _mk_btn(self, parent, text, cmd, bg=None, fg="#fff", padx=14, pady=8, font_size=9):
        color = bg if bg is not None else self.accent
        active = self.accent_hover if color == self.accent else "#2d3348"
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=color,
            fg=fg,
            activebackground=active,
            activeforeground=fg,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI", font_size, "bold"),
            padx=padx,
            pady=pady,
        )

    def _build_layout(self):
        self.statusbar = tk.Frame(self.root, bg=SIDEBAR, height=28, padx=16)
        self.statusbar.pack(side="bottom", fill="x")
        self.status_left = tk.Label(self.statusbar, text="Ready", bg=SIDEBAR, fg=MUTED, font=("Segoe UI", 8))
        self.status_left.pack(side="left", pady=5)
        self.status_right = tk.Label(self.statusbar, text="Uptime: — · Procs: —", bg=SIDEBAR, fg=MUTED, font=("Segoe UI", 8))
        self.status_right.pack(side="right", pady=5)

        body = tk.Frame(self.root, bg=BG)
        body.pack(side="top", fill="both", expand=True)

        # Left Sidebar
        self.sidebar = tk.Frame(body, bg=SIDEBAR, width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=SIDEBAR, pady=22, padx=20)
        brand.pack(fill="x")
        self.brand_title = tk.Label(brand, text="NEXUS", bg=SIDEBAR, fg=self.accent, font=("Segoe UI", 18, "bold"))
        self.brand_title.pack(anchor="w")
        tk.Label(
            brand,
            text=f"Optimizer v{APP_VERSION}",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        self.nav_buttons = {}
        nav_items = [
            ("dashboard", "Dashboard"),
            ("booster", "Game Booster"),
            ("processes", "Processes"),
            ("cleaner", "Smart Cleaner"),
            ("startup", "Startup & Net"),
            ("diagnostics", "Diagnostics"),
            ("settings", "Settings"),
        ]
        for key, label in nav_items:
            b = tk.Button(
                self.sidebar,
                text=f"  {label}",
                anchor="w",
                command=lambda k=key: self.show_page(k),
                bg=SIDEBAR,
                fg=MUTED,
                activebackground=CARD,
                activeforeground=TEXT,
                relief="flat",
                bd=0,
                cursor="hand2",
                font=("Segoe UI", 10, "bold"),
                padx=16,
                pady=10,
            )
            b.pack(fill="x", padx=12, pady=2)
            self.nav_buttons[key] = b

        # Sidebar bottom badge
        admin_frame = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=16)
        admin_frame.pack(side="bottom", fill="x")
        adm_ok = is_admin()
        adm_color = GREEN if adm_ok else AMBER
        adm_txt = "● Admin Active" if adm_ok else ("● Non-Windows" if not IS_WINDOWS else "● Standard User")
        tk.Label(admin_frame, text=adm_txt, bg=SIDEBAR, fg=adm_color, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.plan_badge = tk.Label(
            admin_frame,
            text=f"Plan: {self.engine.power.get_active_plan_name()}",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 8),
        )
        self.plan_badge.pack(anchor="w", pady=(4, 0))

        # Main Content
        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="right", fill="both", expand=True)

        self.pages = {
            "dashboard": self._build_dashboard(),
            "booster": self._build_booster(),
            "processes": self._build_processes(),
            "cleaner": self._build_cleaner(),
            "startup": self._build_startup(),
            "diagnostics": self._build_diagnostics(),
            "settings": self._build_settings(),
        }

    def show_page(self, key: str):
        for frame in self.pages.values():
            frame.pack_forget()
        self.pages[key].pack(fill="both", expand=True, padx=24, pady=18)
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(bg=CARD_ALT, fg=TEXT)
            else:
                btn.configure(bg=SIDEBAR, fg=MUTED)
        self.current_page = key
        if key == "startup":
            self._refresh_startup()
        elif key == "processes":
            self._refresh_processes()

    def _page_header(self, parent, title: str, subtitle: str, right_btn=None):
        hdr = tk.Frame(parent, bg=BG)
        hdr.pack(fill="x", pady=(0, 14))
        left = tk.Frame(hdr, bg=BG)
        left.pack(side="left")
        tk.Label(left, text=title, bg=BG, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(left, text=subtitle, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))
        if right_btn:
            right_btn(hdr).pack(side="right", pady=6)

    # ---------------- DASHBOARD ----------------
    def _build_dashboard(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(
            p,
            "Dashboard",
            f"{platform.system()} {platform.release()} · Live telemetry, health score & reversible boost",
            lambda h: self._mk_btn(h, "Export Report", self._export_report, bg=CARD_ALT, padx=12, pady=6),
        )

        # Ring Gauge Row
        gauges = tk.Frame(p, bg=BG)
        gauges.pack(fill="x", pady=(0, 12))
        for i in range(4):
            gauges.columnconfigure(i, weight=1)

        self.g_cpu, self.g_cpu_sub = self._mk_gauge_card(gauges, 0, "CPU Load", self.accent)
        self.g_ram, self.g_ram_sub = self._mk_gauge_card(gauges, 1, "Memory", GREEN)
        self.g_disk, self.g_disk_sub = self._mk_gauge_card(gauges, 2, "System Drive", AMBER)
        self.g_health, self.g_health_sub = self._mk_gauge_card(gauges, 3, "Health Score", CYAN)

        # Middle row: Sparkline + Quick Actions
        mid = tk.Frame(p, bg=BG)
        mid.pack(fill="x", pady=(0, 12))
        mid.columnconfigure(0, weight=3)
        mid.columnconfigure(1, weight=2)

        chart_card = tk.Frame(mid, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(chart_card, text="Live CPU & RAM Activity", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        self.spark = SparklineChart(chart_card)
        self.spark.accent = self.accent
        self.spark.pack(fill="both", expand=True)

        act_card = tk.Frame(mid, bg=CARD, padx=16, pady=12, highlightbackground=BORDER, highlightthickness=1)
        act_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(act_card, text="Quick Actions", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))

        self.btn_watch = self._mk_btn(act_card, "Start Game Watcher", self._toggle_watcher)
        self.btn_watch.pack(fill="x", pady=3)
        row2 = tk.Frame(act_card, bg=CARD)
        row2.pack(fill="x", pady=3)
        self._mk_btn(row2, "Instant Boost", self._instant_boost, bg=CARD_ALT).pack(side="left", fill="x", expand=True, padx=(0, 3))
        self._mk_btn(row2, "Restore", self._restore_now, bg=CARD_ALT).pack(side="left", fill="x", expand=True, padx=(3, 0))

        row3 = tk.Frame(act_card, bg=CARD)
        row3.pack(fill="x", pady=3)
        self._mk_btn(row3, "Trim RAM", self._trim_ram_now, bg=CARD_ALT).pack(side="left", fill="x", expand=True, padx=(0, 3))
        self._mk_btn(row3, "Readiness Check", self._readiness_check, bg=CARD_ALT).pack(side="left", fill="x", expand=True, padx=(3, 0))

        self.boost_chip = tk.Label(act_card, text="● Boost Idle", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold"))
        self.boost_chip.pack(anchor="w", pady=(8, 0))

        # Activity Log
        log_card = tk.Frame(p, bg=CARD, padx=14, pady=10, highlightbackground=BORDER, highlightthickness=1)
        log_card.pack(fill="both", expand=True)
        top_l = tk.Frame(log_card, bg=CARD)
        top_l.pack(fill="x", pady=(0, 4))
        tk.Label(top_l, text="Activity Log", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(side="left")
        self._mk_btn(top_l, "Clear", lambda: self.log_box.delete("1.0", "end"), bg=CARD_ALT, padx=10, pady=3, font_size=8).pack(side="right")

        self.log_box = scrolledtext.ScrolledText(
            log_card, bg="#12151f", fg="#cdd6f4", insertbackground=TEXT,
            relief="flat", font=("Consolas", 9), height=8,
        )
        self.log_box.pack(fill="both", expand=True)
        self.append_log(f"{APP_NAME} v{APP_VERSION} ready. All priority & power-plan tweaks can be undone with Restore.")
        return p

    def _mk_gauge_card(self, parent, col, title, color):
        card = tk.Frame(parent, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 8, 0))
        top = tk.Frame(card, bg=CARD)
        top.pack(fill="x")
        gauge = RingGauge(top, title, color, size=76)
        gauge.pack(side="left")
        meta = tk.Frame(top, bg=CARD, padx=10)
        meta.pack(side="left", fill="both", expand=True)
        tk.Label(meta, text=title, bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(14, 2))
        sub = tk.Label(meta, text="—", bg=CARD, fg=MUTED, font=("Segoe UI", 8), wraplength=120, justify="left")
        sub.pack(anchor="w")
        return gauge, sub

    # ---------------- GAME BOOSTER ----------------
    def _build_booster(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(
            p,
            "Game Booster",
            "Auto-detects games, elevates priority safely, and restores everything on exit.",
        )

        tcard = tk.Frame(p, bg=CARD, padx=18, pady=14, highlightbackground=BORDER, highlightthickness=1)
        tcard.pack(fill="x", pady=(0, 14))
        self.var_power = tk.BooleanVar(value=self.cfg.get("switch_power_plan", True))
        self.var_throttle = tk.BooleanVar(value=self.cfg.get("throttle_background", True))
        self.var_trim = tk.BooleanVar(value=self.cfg.get("trim_ram_on_boost", True))
        self.var_restore = tk.BooleanVar(value=self.cfg.get("auto_restore_on_exit", True))

        for txt, var in [
            ("Switch to Ultimate / High Performance power plan while gaming", self.var_power),
            ("Softly lower background apps to Below Normal (safe for voice chat)", self.var_throttle),
            ("Trim idle RAM working sets & standby cache on boost", self.var_trim),
            ("Automatically restore original priorities & power plan on exit", self.var_restore),
        ]:
            tk.Checkbutton(
                tcard, text=txt, variable=var, command=self._save_boost_toggles,
                bg=CARD, fg=TEXT, selectcolor=CARD_ALT, activebackground=CARD,
                activeforeground=TEXT, font=("Segoe UI", 9),
            ).pack(anchor="w", pady=2)

        lists = tk.Frame(p, bg=BG)
        lists.pack(fill="both", expand=True)
        lists.columnconfigure(0, weight=1)
        lists.columnconfigure(1, weight=1)
        lists.rowconfigure(0, weight=1)

        gcard = tk.Frame(lists, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        gcard.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(gcard, text="Game Watchlist (.exe)", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        self.game_list = tk.Listbox(gcard, bg="#12151f", fg=TEXT, relief="flat", selectbackground=self.accent, font=("Consolas", 9))
        self.game_list.pack(fill="both", expand=True)
        gbtn = tk.Frame(gcard, bg=CARD)
        gbtn.pack(fill="x", pady=(8, 0))
        self._mk_btn(gbtn, "+ Browse .exe", self._add_game_exe, padx=10, pady=5).pack(side="left", padx=(0, 6))
        self._mk_btn(gbtn, "Remove", self._remove_game_exe, bg=CARD_ALT, padx=10, pady=5).pack(side="left")

        bcard = tk.Frame(lists, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        bcard.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(bcard, text="Soft-Throttle Background Apps", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        self.throttle_list = tk.Listbox(bcard, bg="#12151f", fg=TEXT, relief="flat", selectbackground=self.accent, font=("Consolas", 9))
        self.throttle_list.pack(fill="both", expand=True)
        bbtn = tk.Frame(bcard, bg=CARD)
        bbtn.pack(fill="x", pady=(8, 0))
        self.throttle_entry = tk.Entry(bbtn, bg="#12151f", fg=TEXT, insertbackground=TEXT, relief="flat", font=("Consolas", 9))
        self.throttle_entry.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=5)
        self._mk_btn(bbtn, "Add", self._add_throttle_app, padx=10, pady=5).pack(side="left", padx=(0, 6))
        self._mk_btn(bbtn, "Remove", self._remove_throttle_app, bg=CARD_ALT, padx=10, pady=5).pack(side="left")

        self._refresh_lists()
        return p

    # ---------------- PROCESS MANAGER ----------------
    def _build_processes(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(
            p,
            "Process Manager",
            "Inspect top memory/CPU processes and safely boost, throttle, or trim them.",
        )
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=(0, 10))
        self.proc_search = tk.Entry(bar, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 9), width=28)
        self.proc_search.pack(side="left", ipady=6, padx=(0, 8))
        self.proc_search.bind("<KeyRelease>", lambda e: self._refresh_processes())
        self._mk_btn(bar, "Sort: RAM", lambda: self._set_proc_sort("ram"), bg=CARD_ALT, padx=10, pady=5).pack(side="left", padx=(0, 4))
        self._mk_btn(bar, "Sort: CPU", lambda: self._set_proc_sort("cpu"), bg=CARD_ALT, padx=10, pady=5).pack(side="left", padx=(0, 8))
        self._mk_btn(bar, "Refresh", self._refresh_processes, bg=CARD_ALT, padx=10, pady=5).pack(side="left")

        tframe = tk.Frame(p, bg=CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        tframe.pack(fill="both", expand=True)
        self.proc_tree = ttk.Treeview(tframe, columns=("pid", "name", "ram", "cpu"), show="headings")
        self.proc_tree.heading("pid", text="PID")
        self.proc_tree.heading("name", text="Process Name")
        self.proc_tree.heading("ram", text="Memory (MB)")
        self.proc_tree.heading("cpu", text="CPU %")
        self.proc_tree.column("pid", width=90, anchor="e")
        self.proc_tree.column("name", width=340)
        self.proc_tree.column("ram", width=130, anchor="e")
        self.proc_tree.column("cpu", width=110, anchor="e")
        self.proc_tree.pack(fill="both", expand=True)

        actions = tk.Frame(p, bg=BG)
        actions.pack(fill="x", pady=(10, 0))
        self._mk_btn(actions, "Boost (High)", lambda: self._proc_action("boost"), padx=12, pady=6).pack(side="left", padx=(0, 6))
        self._mk_btn(actions, "Lower (Below Normal)", lambda: self._proc_action("lower"), bg=CARD_ALT, padx=12, pady=6).pack(side="left", padx=(0, 6))
        self._mk_btn(actions, "Trim Working Set", lambda: self._proc_action("trim"), bg=CARD_ALT, padx=12, pady=6).pack(side="left", padx=(0, 6))
        self._mk_btn(actions, "End Task", lambda: self._proc_action("kill"), bg=RED, padx=12, pady=6).pack(side="right")
        return p

    # ---------------- SMART CLEANER ----------------
    def _build_cleaner(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(p, "Smart Cleaner", "Preview exact reclaimable space before deleting anything.")

        ccard = tk.Frame(p, bg=CARD, padx=18, pady=14, highlightbackground=BORDER, highlightthickness=1)
        ccard.pack(fill="x", pady=(0, 14))

        self.var_c_utemp = tk.BooleanVar(value=self.cfg.get("clean_user_temp", True))
        self.var_c_stemp = tk.BooleanVar(value=self.cfg.get("clean_system_temp", True))
        self.var_c_shader = tk.BooleanVar(value=self.cfg.get("clean_shader_cache", False))
        self.var_c_recycle = tk.BooleanVar(value=self.cfg.get("clean_recycle_bin", False))
        self.var_c_prefetch = tk.BooleanVar(value=self.cfg.get("clean_prefetch", False))

        for txt, var in [
            ("User Temp files (%TEMP%)", self.var_c_utemp),
            ("Windows System Temp (C:\\Windows\\Temp)", self.var_c_stemp),
            ("GPU Shader Cache (rebuilds automatically on next game launch)", self.var_c_shader),
            ("Empty Recycle Bin", self.var_c_recycle),
            ("Windows Prefetch (Optional — OFF by default; speeds up app launches)", self.var_c_prefetch),
        ]:
            tk.Checkbutton(
                ccard, text=txt, variable=var, command=self._save_clean_toggles,
                bg=CARD, fg=TEXT, selectcolor=CARD_ALT, activebackground=CARD,
                activeforeground=TEXT, font=("Segoe UI", 9),
            ).pack(anchor="w", pady=2)

        btn_row = tk.Frame(ccard, bg=CARD)
        btn_row.pack(fill="x", pady=(10, 0))
        self._mk_btn(btn_row, "1. Scan (Dry Run)", self._scan_junk, bg=CARD_ALT).pack(side="left", padx=(0, 8))
        self._mk_btn(btn_row, "2. Clean Selected", self._clean_junk).pack(side="left")
        self.scan_summary = tk.Label(btn_row, text="", bg=CARD, fg=GREEN, font=("Segoe UI", 9, "bold"))
        self.scan_summary.pack(side="right")

        tframe = tk.Frame(p, bg=CARD, padx=12, pady=12, highlightbackground=BORDER, highlightthickness=1)
        tframe.pack(fill="both", expand=True)
        self.clean_tree = ttk.Treeview(tframe, columns=("cat", "files", "size"), show="headings")
        self.clean_tree.heading("cat", text="Category")
        self.clean_tree.heading("files", text="Files")
        self.clean_tree.heading("size", text="Estimated Space")
        self.clean_tree.column("cat", width=380)
        self.clean_tree.column("files", width=110, anchor="e")
        self.clean_tree.column("size", width=140, anchor="e")
        self.clean_tree.pack(fill="both", expand=True)
        return p

    # ---------------- STARTUP & NET ----------------
    def _build_startup(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(p, "Startup & Network", "Inspect startup entries safely and refresh network DNS cache.")
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=(0, 12))
        self._mk_btn(bar, "Refresh Startup List", self._refresh_startup, bg=CARD_ALT).pack(side="left", padx=(0, 8))
        self._mk_btn(bar, "Flush DNS Cache", self._flush_dns).pack(side="left")

        tframe = tk.Frame(p, bg=CARD, padx=12, pady=12, highlightbackground=BORDER, highlightthickness=1)
        tframe.pack(fill="both", expand=True)
        self.startup_tree = ttk.Treeview(tframe, columns=("name", "source", "cmd"), show="headings")
        self.startup_tree.heading("name", text="App Name")
        self.startup_tree.heading("source", text="Source")
        self.startup_tree.heading("cmd", text="Command / Path")
        self.startup_tree.column("name", width=190)
        self.startup_tree.column("source", width=130)
        self.startup_tree.column("cmd", width=460)
        self.startup_tree.pack(fill="both", expand=True)
        return p

    # ---------------- DIAGNOSTICS ----------------
    def _build_diagnostics(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(p, "System Diagnostics", "Stream DISM, SFC, and CheckDisk output live without freezing.")
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=(0, 12))
        self._mk_btn(bar, "Run SFC /scannow", lambda: self._run_diag(["sfc.exe", "/scannow"])).pack(side="left", padx=(0, 8))
        self._mk_btn(bar, "Run DISM RestoreHealth", lambda: self._run_diag(["dism.exe", "/Online", "/Cleanup-Image", "/RestoreHealth"]), bg=CARD_ALT).pack(side="left", padx=(0, 8))
        self._mk_btn(bar, "CheckDisk C: (Read-only)", lambda: self._run_diag(["chkdsk.exe", "C:"]), bg=CARD_ALT).pack(side="left", padx=(0, 8))
        self._mk_btn(bar, "Cancel", self._cancel_diag, bg=RED).pack(side="right")

        card = tk.Frame(p, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.diag_box = scrolledtext.ScrolledText(card, bg="#12151f", fg="#cdd6f4", relief="flat", font=("Consolas", 9))
        self.diag_box.pack(fill="both", expand=True)
        return p

    # ---------------- SETTINGS ----------------
    def _build_settings(self):
        p = tk.Frame(self.content, bg=BG)
        self._page_header(p, "Settings", "Customize accent color, polling speed, and defaults.")

        card = tk.Frame(p, bg=CARD, padx=20, pady=18, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x")

        tk.Label(card, text="Accent Theme (restarts apply everywhere)", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        sw = tk.Frame(card, bg=CARD)
        sw.pack(anchor="w", pady=(8, 16))
        self.theme_var = tk.StringVar(value=self.cfg.get("accent_theme", "violet"))
        for key, info in ACCENT_THEMES.items():
            tk.Radiobutton(
                sw, text=key.title(), variable=self.theme_var, value=key,
                bg=CARD, fg=info["primary"], selectcolor=CARD_ALT,
                activebackground=CARD, activeforeground=info["primary"],
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left", padx=(0, 14))

        tk.Label(card, text="Watcher Poll Interval (seconds)", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.poll_var = tk.StringVar(value=str(self.cfg.get("poll_interval_sec", 2.0)))
        tk.Entry(card, textvariable=self.poll_var, bg="#12151f", fg=TEXT, insertbackground=TEXT, relief="flat", width=12).pack(anchor="w", pady=(6, 16), ipady=5)

        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self._mk_btn(row, "Save Settings", self._save_settings).pack(side="left", padx=(0, 8))
        self._mk_btn(row, "Reset Defaults", self._reset_defaults, bg=CARD_ALT).pack(side="left")
        return p

    # ---------------- HANDLERS ----------------
    def append_log(self, msg: str):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")
        if hasattr(self, "status_left"):
            self.status_left.configure(text=msg[:90])

    def on_engine_state(self, st: dict):
        if st.get("boost_active"):
            games = ", ".join(st.get("active_games", [])) or "Manual"
            self.boost_chip.configure(text=f"● Boost Active ({games[:20]})", fg=GREEN)
            self.btn_watch.configure(text="Stop & Restore", bg=RED)
        elif st.get("running"):
            self.boost_chip.configure(text="● Watching for games…", fg=self.accent)
            self.btn_watch.configure(text="Stop Watcher", bg=RED)
        else:
            self.boost_chip.configure(text="● Boost Idle", fg=MUTED)
            self.btn_watch.configure(text="Start Game Watcher", bg=self.accent)
        self.plan_badge.configure(text=f"Plan: {st.get('plan', '—')}")

    def _schedule_metrics(self):
        snap = get_system_snapshot()
        self.last_snap = snap
        self.g_cpu.set_value(snap["cpu"], color=RED if snap["cpu"] > 85 else (AMBER if snap["cpu"] > 65 else self.accent))
        self.g_cpu_sub.configure(text=f"{snap['procs']} active procs")

        self.g_ram.set_value(snap["ram"], color=RED if snap["ram"] > 85 else (AMBER if snap["ram"] > 70 else GREEN))
        self.g_ram_sub.configure(text=f"{snap['ram_used_gb']:.1f} / {snap['ram_total_gb']:.1f} GB")

        self.g_disk.set_value(snap["disk"], color=RED if snap["disk"] > 90 else (AMBER if snap["disk"] > 78 else CYAN))
        self.g_disk_sub.configure(text=f"{snap['disk_free_gb']:.1f} GB free")

        h_col = GREEN if snap["health"] >= 80 else (AMBER if snap["health"] >= 55 else RED)
        self.g_health.set_value(snap["health"], f"{snap['health']}", color=h_col)
        self.g_health_sub.configure(text=snap["tip"][:48])

        self.spark.push(snap["cpu"], snap["ram"], self.accent)
        mod = self.engine.scheduler.modified_count
        self.status_right.configure(text=f"Uptime: {snap['uptime']} · Procs: {snap['procs']} · Rollback items: {mod}")
        self.root.after(2000, self._schedule_metrics)

    def _readiness_check(self):
        s = self.last_snap
        adm = "OK (Admin)" if is_admin() else "Limited (Not Admin)"
        rows = self.maint.scan_targets({"clean_user_temp": True, "clean_system_temp": True})
        junk = sum(max(0, r["bytes"]) for r in rows)
        msg = (
            f"Gaming Readiness Check:\n"
            f"  • Privileges: {adm}\n"
            f"  • Power Plan: {self.engine.power.get_active_plan_name()}\n"
            f"  • RAM Used: {s['ram']:.0f}% ({s['ram_used_gb']:.1f}/{s['ram_total_gb']:.1f} GB)\n"
            f"  • Disk Free: {s['disk_free_gb']:.1f} GB\n"
            f"  • Reclaimable Temp Junk: {format_bytes(junk)}\n"
            f"  • Health Score: {s['health']}/100"
        )
        self.append_log(f"Readiness check — Health {s['health']}/100, Temp junk {format_bytes(junk)}.")
        messagebox.showinfo("Gaming Readiness Check", msg)

    def _export_report(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Report", "*.txt"), ("JSON Report", "*.json")],
            initialfile=f"nexus-report-{datetime.date.today()}.txt",
        )
        if not path:
            return
        data = {
            "app": f"{APP_NAME} v{APP_VERSION}",
            "timestamp": datetime.datetime.now().isoformat(),
            "os": f"{platform.system()} {platform.release()}",
            "admin": is_admin(),
            "power_plan": self.engine.power.get_active_plan_name(),
            "snapshot": self.last_snap,
            "modified_pids": self.engine.scheduler.snapshot_summary(),
        }
        try:
            if path.endswith(".json"):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
            else:
                lines = [
                    f"{APP_NAME} v{APP_VERSION} — Diagnostic Report",
                    f"Generated: {data['timestamp']}",
                    f"OS: {data['os']} | Admin: {data['admin']}",
                    f"Power Plan: {data['power_plan']}",
                    f"Health Score: {self.last_snap['health']}/100",
                    f"CPU: {self.last_snap['cpu']:.1f}% | RAM: {self.last_snap['ram']:.1f}% | Disk Free: {self.last_snap['disk_free_gb']:.1f} GB",
                    f"Tip: {self.last_snap['tip']}",
                    "",
                    "Recent Activity Log:",
                    self.log_box.get("1.0", "end").strip(),
                ]
                with open(path, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines))
            self.append_log(f"Report exported to {path}")
        except Exception as e:
            messagebox.showerror("Export Failed", str(e))

    def _toggle_watcher(self):
        if self.engine.is_running:
            self.engine.stop()
        else:
            self.engine.start_background()

    def _instant_boost(self):
        threading.Thread(target=self.engine.boost_now_once, daemon=True).start()

    def _restore_now(self):
        threading.Thread(target=self.engine.restore_system, daemon=True).start()

    def _trim_ram_now(self):
        def task():
            res = self.engine.memory.smart_trim()
            self.root.after(0, self.append_log, f"Manual RAM trim: {res['trimmed']} procs, ~{res['freed_mb']} MB freed.")
        threading.Thread(target=task, daemon=True).start()

    def _set_proc_sort(self, col: str):
        self.proc_sort = col
        self._refresh_processes()

    def _refresh_processes(self):
        q = self.proc_search.get() if hasattr(self, "proc_search") else ""
        rows = list_top_processes(search=q, sort_by=self.proc_sort, limit=80)
        for i in self.proc_tree.get_children():
            self.proc_tree.delete(i)
        for r in rows:
            self.proc_tree.insert("", "end", values=(r["pid"], r["name"], f"{r['ram_mb']:.1f}", f"{r['cpu']:.1f}"))

    def _proc_action(self, action: str):
        sel = self.proc_tree.selection()
        if not sel:
            messagebox.showinfo("Select a process", "Select a process row first.")
            return
        vals = self.proc_tree.item(sel[0], "values")
        pid, name = int(vals[0]), str(vals[1])
        if name.lower() in SYSTEM_CRITICAL and action in ("lower", "kill"):
            messagebox.showwarning("Protected Process", f"{name} is a Windows system-critical process and cannot be modified.")
            return

        if action == "boost":
            ok = self.engine.scheduler.boost_game(pid, name)
            self.append_log(f"Boosted {name} (PID {pid}) to High." if ok else f"Could not boost {name} (needs Admin?).")
        elif action == "lower":
            ok = self.engine.scheduler.throttle_app(pid, name)
            self.append_log(f"Lowered {name} (PID {pid}) to Below Normal." if ok else f"Could not lower {name}.")
        elif action == "trim":
            ok = self.engine.memory.empty_process_working_set(pid)
            self.append_log(f"Trimmed working set for {name}." if ok else f"Could not trim {name}.")
        elif action == "kill":
            if not messagebox.askyesno("End Task", f"Terminate {name} (PID {pid})? Unsaved work inside it may be lost."):
                return
            try:
                if psutil:
                    psutil.Process(pid).terminate()
                    self.append_log(f"Terminated {name} (PID {pid}).")
                    self.root.after(400, self._refresh_processes)
            except Exception as e:
                messagebox.showerror("End Task Failed", str(e))

    def _save_boost_toggles(self):
        self.cfg["switch_power_plan"] = self.var_power.get()
        self.cfg["throttle_background"] = self.var_throttle.get()
        self.cfg["trim_ram_on_boost"] = self.var_trim.get()
        self.cfg["auto_restore_on_exit"] = self.var_restore.get()
        save_config(self.cfg)

    def _refresh_lists(self):
        self.game_list.delete(0, "end")
        for g in self.cfg.get("games", []):
            self.game_list.insert("end", g)
        self.throttle_list.delete(0, "end")
        for a in self.cfg.get("throttle_apps", []):
            self.throttle_list.insert("end", a)

    def _add_game_exe(self):
        path = filedialog.askopenfilename(title="Select game executable", filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
        if not path:
            return
        name = path.replace("\\", "/").split("/")[-1]
        if name and name not in self.cfg["games"]:
            self.cfg["games"].append(name)
            save_config(self.cfg)
            self._refresh_lists()
            self.append_log(f"Added {name} to Game Watchlist.")

    def _remove_game_exe(self):
        sel = self.game_list.curselection()
        if not sel:
            return
        name = self.game_list.get(sel[0])
        self.cfg["games"] = [g for g in self.cfg["games"] if g != name]
        save_config(self.cfg)
        self._refresh_lists()

    def _add_throttle_app(self):
        name = self.throttle_entry.get().strip()
        if not name:
            return
        if not name.lower().endswith(".exe"):
            name += ".exe"
        if name not in self.cfg["throttle_apps"]:
            self.cfg["throttle_apps"].append(name)
            save_config(self.cfg)
            self._refresh_lists()
        self.throttle_entry.delete(0, "end")

    def _remove_throttle_app(self):
        sel = self.throttle_list.curselection()
        if not sel:
            return
        name = self.throttle_list.get(sel[0])
        self.cfg["throttle_apps"] = [a for a in self.cfg["throttle_apps"] if a != name]
        save_config(self.cfg)
        self._refresh_lists()

    def _save_clean_toggles(self):
        self.cfg["clean_user_temp"] = self.var_c_utemp.get()
        self.cfg["clean_system_temp"] = self.var_c_stemp.get()
        self.cfg["clean_shader_cache"] = self.var_c_shader.get()
        self.cfg["clean_recycle_bin"] = self.var_c_recycle.get()
        self.cfg["clean_prefetch"] = self.var_c_prefetch.get()
        save_config(self.cfg)

    def _scan_junk(self):
        self._save_clean_toggles()
        self.scan_summary.configure(text="Scanning…", fg=MUTED)

        def task():
            rows = self.maint.scan_targets(self.cfg)
            total = sum(max(0, r["bytes"]) for r in rows)

            def done():
                for i in self.clean_tree.get_children():
                    self.clean_tree.delete(i)
                for r in rows:
                    fc = "—" if r["files"] < 0 else str(r["files"])
                    sz = "Empties bin" if r["files"] < 0 else format_bytes(r["bytes"])
                    self.clean_tree.insert("", "end", values=(r["label"], fc, sz))
                self.scan_summary.configure(text=f"Reclaimable: {format_bytes(total)}", fg=GREEN)

            self.root.after(0, done)

        threading.Thread(target=task, daemon=True).start()

    def _clean_junk(self):
        self._save_clean_toggles()
        if not messagebox.askyesno("Confirm Cleanup", "Delete selected temporary/cache files? In-use files will be skipped safely."):
            return
        self.scan_summary.configure(text="Cleaning…", fg=AMBER)

        def task():
            res = self.maint.clean_selected(self.cfg, log=lambda m: self.root.after(0, self.append_log, m))
            self.root.after(0, lambda: self.scan_summary.configure(text=f"Freed {format_bytes(res['freed_bytes'])}", fg=GREEN))

        threading.Thread(target=task, daemon=True).start()

    def _refresh_startup(self):
        for i in self.startup_tree.get_children():
            self.startup_tree.delete(i)
        for item in list_startup_items():
            self.startup_tree.insert("", "end", values=(item["name"], item["source"], item["command"]))

    def _flush_dns(self):
        threading.Thread(
            target=lambda: self.maint.flush_dns(lambda m: self.root.after(0, self.append_log, m)),
            daemon=True,
        ).start()

    def _run_diag(self, args: list[str]):
        self.scan_cancel = False
        self.diag_box.insert("end", f"\n$ {' '.join(args)}\n")
        self.diag_box.see("end")

        def emit(line: str):
            self.root.after(0, lambda l=line: (self.diag_box.insert("end", l + "\n"), self.diag_box.see("end")))

        def task():
            code = self.maint.run_command_stream(args, emit, stop_check=lambda: self.scan_cancel)
            emit(f"[Finished with exit code {code}]")

        threading.Thread(target=task, daemon=True).start()

    def _cancel_diag(self):
        self.scan_cancel = True

    def _save_settings(self):
        try:
            val = float(self.poll_var.get())
            self.cfg["poll_interval_sec"] = max(1.0, min(15.0, val))
        except ValueError:
            messagebox.showerror("Invalid value", "Poll interval must be a number between 1 and 15.")
            return
        self.cfg["accent_theme"] = self.theme_var.get()
        save_config(self.cfg)
        info = ACCENT_THEMES.get(self.cfg["accent_theme"], ACCENT_THEMES["violet"])
        self.accent = info["primary"]
        self.accent_hover = info["hover"]
        self.brand_title.configure(fg=self.accent)
        self.spark.accent = self.accent
        self.append_log(f"Settings saved (theme: {self.cfg['accent_theme']}). Restart for full accent refresh.")

    def _reset_defaults(self):
        if not messagebox.askyesno("Reset Defaults", "Reset watchlist and preferences to safe defaults?"):
            return
        self.cfg.clear()
        self.cfg.update(json.loads(json.dumps(DEFAULT_CONFIG)))
        save_config(self.cfg)
        self.poll_var.set(str(self.cfg["poll_interval_sec"]))
        self.theme_var.set(self.cfg["accent_theme"])
        self._refresh_lists()
        self.append_log("Preferences reset to safe defaults.")

    def _on_close(self):
        if self.engine.boost_active and self.cfg.get("auto_restore_on_exit", True):
            self.engine.restore_system()
        self.engine.stop()
        self.root.destroy()


def launch_gui():
    root = tk.Tk()
    NexusApp(root)
    root.mainloop()
