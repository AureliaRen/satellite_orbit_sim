"""GUI界面模块：tkinter界面、参数输入面板、图表嵌入、交互控制

配色 / 字体 / 间距一律从 theme.py 取，本文件不再出现颜色字面量。
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import json
import csv
import os
from datetime import datetime, timedelta, timezone

import theme as T


def _apply_mpl_theme():
    """把 matplotlib 的全局样式对齐到 theme 令牌。

    只在本模块内生效，不影响用户在别处的 plt 用法；导入本模块时调用一次。
    """
    ui_family = T.mpl_font_ui()
    mono_family = T.mpl_font_mono()
    plt.rcParams.update({
        "figure.facecolor": T.BG_BASE,
        "axes.facecolor": T.BG_PANEL,
        "savefig.facecolor": T.BG_BASE,
        "axes.edgecolor": T.BG_OUTLINE,
        "axes.linewidth": 0.8,
        "axes.labelcolor": T.FG_SECONDARY,
        "axes.titlecolor": T.FG_PRIMARY,
        "axes.titlesize": T.FONT_SIZE_SECTION,
        "axes.titleweight": "semibold",
        "axes.titlepad": 8,
        "axes.labelsize": T.FONT_SIZE_CHART_LABEL,
        "xtick.color": T.FG_SECONDARY,
        "ytick.color": T.FG_SECONDARY,
        "xtick.labelsize": T.FONT_SIZE_CHART_TICK,
        "ytick.labelsize": T.FONT_SIZE_CHART_TICK,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.minor.visible": False,
        "ytick.minor.visible": False,
        "grid.color": T.BG_OUTLINE,
        "grid.linewidth": 0.5,
        "grid.alpha": 0.45,
        "legend.facecolor": T.BG_CARD,
        "legend.edgecolor": T.BG_OUTLINE,
        "legend.labelcolor": T.FG_PRIMARY,
        "legend.fontsize": T.FONT_SIZE_CHART_LABEL,
        "legend.framealpha": 0.92,
        "lines.linewidth": 1.4,
        "font.family": [ui_family, mono_family, "sans-serif"],
        "font.sans-serif": [ui_family, mono_family, "DejaVu Sans"],
        "font.size": T.FONT_SIZE_CHART_LABEL,
        "figure.autolayout": False,
    })


_apply_mpl_theme()

from orbit_core import (
    coe_to_rv, kepler_propagate, propagate_numerical,
    rv_to_coe, compute_ground_track
)
from visualization import OrbitVisualizer
from collision import compute_closest_approach, compute_min_distance, detect_conjunctions
from utils import (
    ORBIT_PRESETS, R_EARTH, MU_EARTH,
    compute_period, compute_apoapsis_periapsis,
    parse_tle, datetime_to_jd, compute_gmst
)


def draw_empty_state(ax, message, sub=""):
    """空状态引导：图表在无数据时不能是一块空白。

    2D 轴用 text + transAxes；Axes3D 必须走 text2D（它自己带 transAxes 变换，
    再传 transform 会重复传参报错）。
    """
    y_main = 0.56 if sub else 0.5
    if hasattr(ax, "text2D"):
        ax.text2D(0.5, y_main, message, ha="center", va="center",
                  color=T.FG_SECONDARY, fontsize=T.FONT_SIZE_BODY, fontweight="bold")
        if sub:
            ax.text2D(0.5, 0.44, sub, ha="center", va="center",
                      color=T.FG_TERCIARY, fontsize=T.FONT_SIZE_CAPTION)
    else:
        ax.text(0.5, y_main, message, transform=ax.transAxes, ha="center",
                va="center", color=T.FG_SECONDARY,
                fontsize=T.FONT_SIZE_BODY, fontweight="bold")
        if sub:
            ax.text(0.5, 0.44, sub, transform=ax.transAxes, ha="center",
                    va="center", color=T.FG_TERCIARY,
                    fontsize=T.FONT_SIZE_CAPTION)


class ChartToolbar:
    """深色紧凑图表工具条（约 28px 高）。

    matplotlib 自带的 NavigationToolbar2Tk 是浅灰底 + 大号彩色位图图标，在深色
    界面上等于横着贴一条白胶布——这是原版最刺眼的一处断裂；而它的图标是内嵌
    位图，无法用 ttk 样式表改。

    这里仍然复用它的**功能实现**（home / zoom / pan / save 全部转调），只把控件
    本身隐藏，自己用 ttk 按钮画一条窄条，并按当前模式高亮对应按钮。
    """

    def __init__(self, canvas, parent, hint=""):
        self.canvas = canvas
        self._impl = NavigationToolbar2Tk(canvas, parent, pack_toolbar=False)
        self._impl.update()

        bar = ttk.Frame(parent, style="Toolbar.TFrame")
        bar.pack(fill="x", side="top")
        self.bar = bar

        self._mode_var = tk.StringVar(value="")
        self._buttons = {}

        def add(label, command, key=None):
            pad = (T.SPACE_SM if self._buttons else T.SPACE_MD, 0)
            btn = ttk.Button(bar, text=label, command=command, style="Tool.TButton")
            btn.pack(side="left", padx=pad, pady=T.SPACE_XS)
            if key:
                self._buttons[key] = btn
            return btn

        add("复位", self._home)
        add("框选缩放", self._zoom, key="zoom")
        add("平移", self._pan, key="pan")
        add("保存 PNG", self._save)

        ttk.Label(bar, textvariable=self._mode_var,
                  style="ToolHint.TLabel").pack(side="right", padx=T.SPACE_MD)
        if hint:
            ttk.Label(bar, text=hint, style="ToolHint.TLabel").pack(
                side="right", padx=T.SPACE_MD)

    # 模式高亮：让用户知道现在处于缩放/平移态，并能看出怎么退出
    def _sync(self):
        mode = getattr(self._impl, "mode", "") or ""
        for key, btn in self._buttons.items():
            btn.configure(style="ToolActive.TButton" if mode == key else "Tool.TButton")
        if mode == "zoom":
            self._mode_var.set("缩放模式 · 再次点击可退出")
        elif mode == "pan":
            self._mode_var.set("平移模式 · 再次点击可退出")
        else:
            self._mode_var.set("")

    def _home(self):
        try:
            self._impl.home()
        except Exception:
            pass
        self.canvas.draw_idle()
        self._sync()

    def _zoom(self):
        self._impl.zoom()
        self._sync()

    def _pan(self):
        self._impl.pan()
        self._sync()

    def _save(self):
        self._impl.save_figure()


class OrbitSimulatorApp:
    """卫星轨道模拟与碰撞预警系统 - 主GUI应用"""

    def __init__(self, root):
        self.root = root
        self.root.title("卫星轨道模拟与碰撞预警系统 — Satellite Orbit Simulation & Collision Warning System")
        self.root.minsize(1240, 760)
        self.root.configure(bg=T.BG_BASE)
        self._center_window(1520, 980)

        # 应用状态
        self.satellites = []       # [{name, coe, color, positions, velocities, lats, lons}, ...]
        self.sim_time = 0.0        # 当前模拟时间(秒)
        self.max_sim_time = 86400  # 默认模拟1天
        self.is_simulated = False
        self.visualizer = OrbitVisualizer()
        self.current_anim = None

        # 颜色取自 theme 的色盲安全系列盘
        self.color_cycle = T.SERIES
        self.color_idx = 0

        self._setup_styles()
        self._setup_menu()
        self._setup_ui()

    def _center_window(self, w, h):
        """按屏幕实际尺寸取初值并居中：不让窗口缩在一角留一圈黑边。"""
        try:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
        except Exception:
            sw, sh = 1920, 1080
        w = min(w, int(sw * 0.94))
        h = min(h, int(sh * 0.92))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 24)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _set_state(self, kind):
        """状态点：颜色只是辅助，语义仍由文本承载。"""
        colors = {
            "idle": T.FG_TERCIARY,
            "running": T.WARNING,
            "done": T.SUCCESS,
            "error": T.DANGER,
            "alert": T.DANGER,
        }
        try:
            self.state_dot.configure(bg=colors.get(kind, T.FG_TERCIARY))
        except Exception:
            pass

    def _setup_styles(self):
        """配置 ttk 样式 —— 全部走 theme 令牌"""
        style = ttk.Style()
        style.theme_use("clam")

        # 容器分层：窗口底 < 面板 < 卡片 < 悬停态
        style.configure("Dark.TFrame", background=T.BG_BASE)
        style.configure("Panel.TFrame", background=T.BG_PANEL)
        style.configure("Card.TFrame", background=T.BG_CARD)
        style.configure("Input.TFrame", background=T.BG_CARD)

        # 文本层级：标题 / 分区 / 正文 / 数值 / 说明
        style.configure("Title.TLabel",
                        background=T.BG_BASE, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_TITLE, "bold"))
        style.configure("Subtitle.TLabel",
                        background=T.BG_BASE, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION))
        style.configure("Section.TLabel",
                        background=T.BG_PANEL, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_SECTION, "bold"))
        style.configure("Body.TLabel",
                        background=T.BG_PANEL, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_BODY))
        style.configure("Param.TLabel",
                        background=T.BG_PANEL, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_BODY))
        style.configure("Value.TLabel",
                        background=T.BG_PANEL, foreground=T.FG_PRIMARY,
                        font=T.font_mono(T.FONT_SIZE_DATA))
        style.configure("Info.TLabel",
                        background=T.BG_PANEL, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION))

        # 按钮样式在下方按「主 / 次 / 危险 / 工具」层级统一定义

        # 表格：紧凑行高，表头下沉一档明度
        style.configure("SatList.Treeview",
                        background=T.BG_CARD, foreground=T.FG_PRIMARY,
                        fieldbackground=T.BG_CARD,
                        font=T.font_mono(T.FONT_SIZE_DATA),
                        rowheight=T.ROW_HEIGHT, borderwidth=0)
        style.configure("SatList.Treeview.Heading",
                        background=T.BG_PANEL, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION, "bold"),
                        relief="flat", borderwidth=0)
        style.map("SatList.Treeview",
                  background=[("selected", T.BG_ELEVATED)],
                  foreground=[("selected", T.ACCENT)])

        # Notebook 标签页：当前页 accent 下划线
        style.configure("TNotebook", background=T.BG_BASE, borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab",
                        background=T.BG_PANEL, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_BODY),
                        padding=(T.SPACE_XL, T.SPACE_MD), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", T.BG_CARD), ("active", T.BG_HOVER)],
                  foreground=[("selected", T.ACCENT), ("active", T.FG_PRIMARY)])

        # 输入控件
        style.configure("TEntry",
                        fieldbackground=T.BG_CARD, foreground=T.FG_PRIMARY,
                        insertcolor=T.ACCENT, borderwidth=0, padding=T.SPACE_SM)
        style.configure("TCombobox",
                        fieldbackground=T.BG_CARD, foreground=T.FG_PRIMARY,
                        background=T.BG_CARD, arrowcolor=T.FG_SECONDARY,
                        borderwidth=0, padding=T.SPACE_XS)
        # clam 主题下 readonly 状态会退回系统白底，必须显式接管四个状态
        style.map("TCombobox",
                  fieldbackground=[("readonly", T.BG_CARD), ("disabled", T.BG_PANEL)],
                  foreground=[("readonly", T.FG_PRIMARY), ("disabled", T.FG_TERCIARY)],
                  background=[("readonly", T.BG_CARD), ("active", T.BG_ELEVATED)],
                  selectbackground=[("readonly", T.BG_CARD)],
                  selectforeground=[("readonly", T.FG_PRIMARY)],
                  arrowcolor=[("readonly", T.FG_SECONDARY), ("active", T.ACCENT)])
        # 下拉列表是 tk.Listbox，不走 ttk 样式表，只能改选项数据库
        self.root.option_add("*TCombobox*Listbox.background", T.BG_CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", T.FG_PRIMARY)
        self.root.option_add("*TCombobox*Listbox.selectBackground", T.BG_ELEVATED)
        self.root.option_add("*TCombobox*Listbox.selectForeground", T.ACCENT)
        self.root.option_add("*TCombobox*Listbox.font", T.font_ui(T.FONT_SIZE_BODY))
        style.configure("TCheckbutton",
                        background=T.BG_PANEL, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION))
        style.map("TCheckbutton",
                  background=[("active", T.BG_PANEL)],
                  foreground=[("active", T.FG_PRIMARY)])

        # 分区标题框：去掉默认浮雕，只留左侧 accent 细线感（用 flat + 前景色区分）
        style.configure("Section.TLabelframe",
                        background=T.BG_PANEL, borderwidth=0, relief="flat")
        style.configure("Section.TLabelframe.Label",
                        background=T.BG_PANEL, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_SECTION, "bold"))

        # ── 卡片式分区（替代不显形的 LabelFrame）─────────────────────
        # 面板内每块功能是一个 BG_CARD 卡片 + 标题左侧 accent 竖条，
        # 靠明度差分层，不用描边（描边在深色下容易糊成脏线）
        style.configure("Card.TFrame", background=T.BG_CARD)
        style.configure("CardSection.TLabel",
                        background=T.BG_CARD, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_SECTION, "bold"))
        style.configure("CardParam.TLabel",
                        background=T.BG_CARD, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_BODY))
        style.configure("CardInfo.TLabel",
                        background=T.BG_CARD, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION))
        style.configure("CardValue.TLabel",
                        background=T.BG_CARD, foreground=T.FG_PRIMARY,
                        font=T.font_mono(T.FONT_SIZE_DATA))
        style.configure("CardDanger.TLabel",
                        background=T.BG_CARD, foreground=T.DANGER,
                        font=T.font_ui(T.FONT_SIZE_CAPTION, "bold"))

        # ── 按钮层级：全局面板只留一个 accent 实底主操作 ──────────────
        # 主操作（运行模拟）：accent 实底 + 深色字
        style.configure("Primary.TButton",
                        background=T.ACCENT, foreground=T.BG_BASE,
                        font=T.font_ui(T.FONT_SIZE_BODY, "bold"),
                        padding=(T.SPACE_MD, T.BUTTON_PAD_Y), borderwidth=0)
        style.map("Primary.TButton",
                  background=[("pressed", T.ACCENT_PRESSED),
                              ("active", T.ACCENT_HOVER),
                              ("disabled", T.BG_OUTLINE)],
                  foreground=[("disabled", T.FG_SECONDARY)])
        # 次要操作：卡片底 + 1px 描边，悬停提亮
        style.configure("Secondary.TButton",
                        background=T.BG_ELEVATED, foreground=T.FG_PRIMARY,
                        font=T.font_ui(T.FONT_SIZE_BODY),
                        padding=(T.SPACE_MD, T.BUTTON_PAD_Y), borderwidth=1,
                        bordercolor=T.BORDER_SUBTLE, lightcolor=T.BG_ELEVATED,
                        darkcolor=T.BG_ELEVATED)
        style.map("Secondary.TButton",
                  background=[("pressed", T.BG_CARD), ("active", T.BG_HOVER)],
                  bordercolor=[("active", T.ACCENT), ("focus", T.BORDER_FOCUS)],
                  lightcolor=[("active", T.BG_HOVER)],
                  darkcolor=[("active", T.BG_HOVER)],
                  foreground=[("disabled", T.FG_TERCIARY)])
        # 危险操作：不实底，用 danger 字色 + 悬停染红底纹（不靠颜色吓人）
        style.configure("DangerGhost.TButton",
                        background=T.BG_CARD, foreground=T.DANGER,
                        font=T.font_ui(T.FONT_SIZE_BODY),
                        padding=(T.SPACE_MD, T.BUTTON_PAD_Y), borderwidth=1,
                        bordercolor=T.BORDER_SUBTLE, lightcolor=T.BG_CARD,
                        darkcolor=T.BG_CARD)
        style.map("DangerGhost.TButton",
                  background=[("pressed", T.DANGER_DIM), ("active", T.DANGER_DIM)],
                  bordercolor=[("active", T.DANGER)],
                  lightcolor=[("active", T.DANGER_DIM)],
                  darkcolor=[("active", T.DANGER_DIM)],
                  foreground=[("disabled", T.FG_TERCIARY)])
        # ── 图表工具条：自建深色紧凑条，替代 matplotlib 默认的浅色大图标条 ──
        style.configure("Toolbar.TFrame", background=T.BG_CARD)
        style.configure("Tool.TButton",
                        background=T.BG_CARD, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION),
                        padding=(T.SPACE_MD, T.SPACE_XS), borderwidth=1,
                        bordercolor=T.BORDER_SUBTLE, lightcolor=T.BG_CARD,
                        darkcolor=T.BG_CARD)
        style.map("Tool.TButton",
                  background=[("pressed", T.BG_ELEVATED), ("active", T.BG_HOVER)],
                  bordercolor=[("active", T.ACCENT)],
                  lightcolor=[("active", T.BG_HOVER)],
                  darkcolor=[("active", T.BG_HOVER)],
                  foreground=[("active", T.FG_PRIMARY)])
        style.configure("ToolActive.TButton",
                        background=T.ACCENT_DIM, foreground=T.ACCENT,
                        font=T.font_ui(T.FONT_SIZE_CAPTION, "bold"),
                        padding=(T.SPACE_MD, T.SPACE_XS), borderwidth=1,
                        bordercolor=T.ACCENT, lightcolor=T.ACCENT_DIM,
                        darkcolor=T.ACCENT_DIM)
        style.configure("ToolHint.TLabel",
                        background=T.BG_CARD, foreground=T.FG_TERCIARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION))

        # ── 输入控件焦点可见（键盘导航无障碍要求，不允许关掉）─────────
        # ⚠️ clam 的 TEntry 默认 map 里有 `background: (readonly, #dcdad5)`，
        #    而下拉框的输入区就是 readonly 的 TEntry —— 不覆盖这一条，
        #    下拉框字段会被染成浅灰白（本轮就踩到过）。
        style.map("TEntry",
                  bordercolor=[("focus", T.BORDER_FOCUS)],
                  lightcolor=[("focus", T.BORDER_FOCUS)],
                  darkcolor=[("focus", T.BORDER_FOCUS)],
                  background=[("readonly", T.BG_CARD)],
                  foreground=[("readonly", T.FG_PRIMARY)],
                  fieldbackground=[("disabled", T.BG_PANEL)])
        style.configure("TEntry",
                        fieldbackground=T.BG_CARD, foreground=T.FG_PRIMARY,
                        background=T.BG_CARD,
                        insertcolor=T.ACCENT, borderwidth=1,
                        bordercolor=T.BORDER_SUBTLE, lightcolor=T.BORDER_SUBTLE,
                        darkcolor=T.BORDER_SUBTLE, padding=T.INPUT_PAD_Y)
        # 下拉框：字段底、立体边框（light/darkcolor）、箭头一并压深。
        # clam 的 Combobox 用 lightcolor/darkcolor 画 1~2px 立体边框，
        # 不改这两项就会在深色字段外留一圈浅灰"白框"。
        style.configure("TCombobox",
                        fieldbackground=T.BG_CARD, foreground=T.FG_PRIMARY,
                        background=T.BG_CARD, arrowcolor=T.FG_SECONDARY,
                        bordercolor=T.BORDER_SUBTLE,
                        lightcolor=T.BORDER_SUBTLE, darkcolor=T.BORDER_SUBTLE,
                        borderwidth=1, padding=(T.SPACE_SM, T.INPUT_PAD_Y))
        style.map("TCombobox",
                  bordercolor=[("focus", T.BORDER_FOCUS), ("active", T.ACCENT)],
                  lightcolor=[("focus", T.BORDER_FOCUS), ("active", T.BORDER_SUBTLE)],
                  darkcolor=[("focus", T.BORDER_FOCUS), ("active", T.BORDER_SUBTLE)])
        style.configure("TCheckbutton",
                        background=T.BG_CARD, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_BODY), padding=(0, T.SPACE_XS),
                        # 默认 indicatorbackground 是纯白，深色面板上像两个小白块
                        indicatorbackground=T.BG_ELEVATED,
                        indicatorforeground=T.ACCENT)
        style.map("TCheckbutton",
                  background=[("active", T.BG_CARD)],
                  foreground=[("active", T.FG_PRIMARY), ("selected", T.FG_PRIMARY)],
                  indicatorcolor=[("selected", T.ACCENT), ("!selected", T.BG_ELEVATED)],
                  indicatorbackground=[("selected", T.BG_ELEVATED),
                                       ("!selected", T.BG_ELEVATED),
                                       ("pressed", T.BG_CARD),
                                       ("disabled", T.BG_CARD)])

        # ── 滚动条：默认 ttk 是浅灰，深色面板上像贴了块白胶布 ──────────
        style.configure("Vertical.TScrollbar",
                        background=T.BG_ELEVATED, troughcolor=T.BG_PANEL,
                        bordercolor=T.BG_PANEL, arrowcolor=T.FG_SECONDARY,
                        lightcolor=T.BG_ELEVATED, darkcolor=T.BG_ELEVATED,
                        borderwidth=0, width=10)
        style.map("Vertical.TScrollbar",
                  background=[("pressed", T.ACCENT), ("active", T.BG_HOVER)],
                  arrowcolor=[("active", T.ACCENT)])

        # ── 表格：行高加大、斑马行、选中用 accent 底纹 ────────────────
        style.configure("SatList.Treeview",
                        background=T.BG_CARD, foreground=T.FG_PRIMARY,
                        fieldbackground=T.BG_CARD,
                        font=T.font_mono(T.FONT_SIZE_DATA),
                        rowheight=T.ROW_HEIGHT, borderwidth=0)
        style.configure("SatList.Treeview.Heading",
                        background=T.BG_ELEVATED, foreground=T.FG_SECONDARY,
                        font=T.font_ui(T.FONT_SIZE_CAPTION, "bold"),
                        relief="flat", borderwidth=0, padding=(T.SPACE_SM, T.SPACE_SM))
        style.map("SatList.Treeview.Heading",
                  background=[("active", T.BG_HOVER)],
                  foreground=[("active", T.FG_PRIMARY)])
        style.map("SatList.Treeview",
                  background=[("selected", T.ACCENT_DIM)],
                  foreground=[("selected", T.FG_PRIMARY)])

    def _setup_menu(self):
        """设置菜单栏"""
        menubar = tk.Menu(self.root, bg=T.BG_PANEL, fg=T.FG_PRIMARY,
                          activebackground=T.BG_ELEVATED, activeforeground=T.ACCENT,
                          borderwidth=0, tearoff=0,
                          font=T.font_ui(T.FONT_SIZE_BODY))

        def _menu():
            return tk.Menu(menubar, tearoff=0, bg=T.BG_PANEL, fg=T.FG_PRIMARY,
                           activebackground=T.BG_ELEVATED, activeforeground=T.ACCENT,
                           borderwidth=0, font=T.font_ui(T.FONT_SIZE_BODY))

        file_menu = _menu()
        file_menu.add_command(label="导入TLE文件...", command=self._import_tle)
        file_menu.add_command(label="保存场景...", command=self._save_scenario)
        file_menu.add_command(label="加载场景...", command=self._load_scenario)
        file_menu.add_separator()
        file_menu.add_command(label="导出结果CSV...", command=self._export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.root.quit)
        menubar.add_cascade(label="文件", menu=file_menu)

        sim_menu = _menu()
        sim_menu.add_command(label="运行模拟", accelerator="F5", command=self._run_simulation)
        sim_menu.add_command(label="碰撞检测", accelerator="F6", command=self._run_collision_check)
        sim_menu.add_command(label="清除所有卫星", command=self._clear_all)
        menubar.add_cascade(label="模拟", menu=sim_menu)

        view_menu = _menu()
        view_menu.add_command(label="综合视图", accelerator="Ctrl+1",
                              command=lambda: self._switch_tab(0))
        view_menu.add_command(label="3D轨道视图", accelerator="Ctrl+2",
                              command=lambda: self._switch_tab(1))
        view_menu.add_command(label="地面轨迹", accelerator="Ctrl+3",
                              command=lambda: self._switch_tab(2))
        view_menu.add_command(label="距离分析", accelerator="Ctrl+4",
                              command=lambda: self._switch_tab(3))
        menubar.add_cascade(label="视图", menu=view_menu)

        help_menu = _menu()
        help_menu.add_command(label="使用说明", accelerator="F1", command=self._show_help)
        help_menu.add_command(label="关于", command=self._show_about)
        menubar.add_cascade(label="帮助", menu=help_menu)

        self.root.config(menu=menubar)

        # 快捷键：键盘可达性是无障碍要求（菜单项也标了 accelerator 提示）
        self.root.bind("<F5>", lambda e: self._run_simulation())
        self.root.bind("<F6>", lambda e: self._run_collision_check())
        self.root.bind("<F1>", lambda e: self._show_help())
        for idx in range(4):
            self.root.bind(f"<Control-Key-{idx + 1}>",
                           lambda e, i=idx: self._switch_tab(i))

    def _setup_ui(self):
        """搭建主界面"""
        # 主容器
        main_frame = ttk.Frame(self.root, style="Dark.TFrame")
        main_frame.pack(fill="both", expand=True)

        # 标题栏：左侧 accent 竖条 + 主标题/副标题两行
        # （右上角原有的项目标识行已按要求移除）
        title_bar = ttk.Frame(main_frame, style="Dark.TFrame")
        title_bar.pack(fill="x", padx=T.SPACE_XL, pady=(T.SPACE_LG, T.SPACE_MD))

        head_left = ttk.Frame(title_bar, style="Dark.TFrame")
        head_left.pack(side="left")
        tk.Frame(head_left, bg=T.ACCENT, width=4, height=38).pack(
            side="left", padx=(0, T.SPACE_MD))
        head_text = ttk.Frame(head_left, style="Dark.TFrame")
        head_text.pack(side="left")
        ttk.Label(head_text, text="卫星轨道模拟与碰撞预警系统",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head_text, text="轨道六根数 · J2 与大气阻力摄动 · 星间碰撞预警",
                  style="Subtitle.TLabel").pack(anchor="w")

        tk.Frame(main_frame, bg=T.BORDER_SUBTLE, height=1).pack(
            fill="x", padx=T.SPACE_XL)

        # 主体分为左右两部分
        content = ttk.Frame(main_frame, style="Dark.TFrame")
        content.pack(fill="both", expand=True, padx=T.SPACE_XL, pady=T.SPACE_MD)

        # 左侧控制面板
        left_panel = ttk.Frame(content, style="Panel.TFrame", width=T.PANEL_WIDTH)
        left_panel.pack(side="left", fill="y", padx=(0, T.SPACE_MD))
        left_panel.pack_propagate(False)
        self._setup_control_panel(left_panel)

        # 右侧显示区域（Notebook多标签）
        right_panel = ttk.Frame(content, style="Dark.TFrame")
        right_panel.pack(side="left", fill="both", expand=True)
        self._setup_display_area(right_panel)

        # 底部状态栏：左「状态点 + 文本」，右「卫星数量 chip」
        status_bar = ttk.Frame(main_frame, style="Panel.TFrame")
        status_bar.pack(fill="x", padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))

        self.status_var = tk.StringVar(value="就绪")
        self.sat_count_var = tk.StringVar(value="卫星 0")

        self.state_dot = tk.Frame(status_bar, bg=T.FG_TERCIARY, width=8, height=8)
        self.state_dot.pack(side="left", padx=(T.SPACE_MD, T.SPACE_SM))
        ttk.Label(status_bar, textvariable=self.status_var,
                  style="Info.TLabel").pack(side="left")

        chip = ttk.Frame(status_bar, style="Card.TFrame")
        chip.pack(side="right", padx=T.SPACE_SM)
        ttk.Label(chip, textvariable=self.sat_count_var,
                  style="CardValue.TLabel").pack(padx=T.SPACE_MD, pady=T.SPACE_XS)

    def _card(self, parent, title):
        """面板内的一张功能卡片：标题左侧 accent 竖条 + 卡片底，返回内容区。

        原来的 LabelFrame 在深色下（flat + 无边框）几乎不可见，分区边界全靠猜；
        改用明度分层 + 竖条，一眼能看出分组。
        """
        wrap = ttk.Frame(parent, style="Card.TFrame")
        wrap.pack(fill="x", padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

        head = ttk.Frame(wrap, style="Card.TFrame")
        head.pack(fill="x", padx=T.CARD_PAD, pady=(T.CARD_PAD, T.SPACE_SM))
        tk.Frame(head, bg=T.ACCENT, width=T.SECTION_BAR_W, height=14).pack(
            side="left", padx=(0, T.SPACE_SM))
        ttk.Label(head, text=title, style="CardSection.TLabel").pack(side="left")

        body = ttk.Frame(wrap, style="Card.TFrame")
        body.pack(fill="x", padx=T.CARD_PAD, pady=(0, T.CARD_PAD))
        return body

    def _setup_control_panel(self, parent):
        """左侧控制面板：垂直滚动 + 四张功能卡片"""
        canvas = tk.Canvas(parent, bg=T.BG_PANEL, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview,
                                  style="Vertical.TScrollbar")
        scroll_frame = ttk.Frame(canvas, style="Panel.TFrame")
        win_id = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")

        def _sync_scrollbar():
            """内容放得下就收起滚动条——空挂着一条滚动条像是没做完"""
            fits = scroll_frame.winfo_reqheight() <= canvas.winfo_height()
            if fits and scrollbar.winfo_ismapped():
                scrollbar.pack_forget()
            elif not fits and not scrollbar.winfo_ismapped():
                scrollbar.pack(side="right", fill="y")

        scroll_frame.bind(
            "<Configure>",
            lambda e: (canvas.configure(scrollregion=canvas.bbox("all")),
                       _sync_scrollbar()))
        # 让内容宽度跟随画布实际宽度，避免出现横向裁切
        canvas.bind(
            "<Configure>",
            lambda e: (canvas.itemconfigure(win_id, width=e.width),
                       _sync_scrollbar()))
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 滚轮只在该面板内生效：原实现用 bind_all 全局绑定，
        # 会连图表的滚轮缩放/平移一起抢掉（且重复绑定会叠加）。
        def _on_wheel(event):
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _on_wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        self._ctrl_canvas = canvas

        # 顶部留白（画布窗口从 y=0 开始，首张卡片需要自己让出边距）
        ttk.Frame(scroll_frame, style="Panel.TFrame", height=T.SPACE_MD).pack()

        # === 卡片 1：预设轨道 ===
        preset_body = self._card(scroll_frame, "预设轨道")

        self.preset_var = tk.StringVar()
        preset_combo = ttk.Combobox(preset_body, textvariable=self.preset_var,
                                     values=list(ORBIT_PRESETS.keys()), state="readonly",
                                     font=T.font_ui(T.FONT_SIZE_BODY))
        preset_combo.pack(fill="x")
        preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        self.preset_desc_var = tk.StringVar(value="")
        ttk.Label(preset_body, textvariable=self.preset_desc_var, style="CardInfo.TLabel",
                  wraplength=T.PANEL_WIDTH - 3 * T.SPACE_XL, justify="left").pack(
                      fill="x", pady=(T.SPACE_SM, T.SPACE_SM))

        ttk.Button(preset_body, text="添加预设卫星", command=self._add_preset,
                   style="Secondary.TButton").pack(fill="x")

        # === 卡片 2：自定义轨道参数（六根数，双列紧凑排布）===
        param_body = self._card(scroll_frame, "自定义轨道参数")

        ttk.Label(param_body,
                  text="a 半长轴 · e 偏心率 · i 倾角\nΩ 升交点赤经 · ω 近地点幅角 · θ 真近点角",
                  style="CardInfo.TLabel", justify="left").pack(fill="x", pady=(0, T.SPACE_MD))

        self.param_vars = {}
        # 两列排布把左栏高度砍半：原来六个输入框竖着排，1440p 下必须滚动才看得全
        params = [
            ("a_km", "a (km)", "7000.0", 0, 0),
            ("e", "e", "0.0", 0, 1),
            ("i_deg", "i (°)", "51.6", 1, 0),
            ("raan_deg", "Ω (°)", "0.0", 1, 1),
            ("argp_deg", "ω (°)", "0.0", 2, 0),
            ("nu_deg", "θ (°)", "0.0", 2, 1),
        ]
        grid = ttk.Frame(param_body, style="Card.TFrame")
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)
        for key, label, default, r, c in params:
            ttk.Label(grid, text=label, style="CardParam.TLabel").grid(
                row=r, column=c * 2, sticky="w", pady=(0, T.SPACE_SM),
                padx=(0 if c == 0 else T.SPACE_MD, T.SPACE_SM))
            var = tk.StringVar(value=default)
            self.param_vars[key] = var
            ttk.Entry(grid, textvariable=var, width=8,
                      font=T.font_mono(T.FONT_SIZE_DATA)).grid(
                          row=r, column=c * 2 + 1, sticky="ew", pady=(0, T.SPACE_SM))

        name_row = ttk.Frame(param_body, style="Card.TFrame")
        name_row.pack(fill="x", pady=(T.SPACE_XS, T.SPACE_SM))
        ttk.Label(name_row, text="名称", style="CardParam.TLabel").pack(
            side="left", padx=(0, T.SPACE_SM))
        self.param_name_var = tk.StringVar(value="CustomSat")
        ttk.Entry(name_row, textvariable=self.param_name_var,
                  font=T.font_mono(T.FONT_SIZE_DATA)).pack(
                      side="left", fill="x", expand=True)

        ttk.Button(param_body, text="添加自定义卫星", command=self._add_custom_satellite,
                   style="Secondary.TButton").pack(fill="x")

        # === 卡片 3：模拟控制 ===
        sim_body = self._card(scroll_frame, "模拟控制")

        sim_grid = ttk.Frame(sim_body, style="Card.TFrame")
        sim_grid.pack(fill="x")
        sim_grid.columnconfigure(1, weight=1)
        sim_grid.columnconfigure(3, weight=1)

        ttk.Label(sim_grid, text="时长 (小时)", style="CardParam.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, T.SPACE_MD), padx=(0, T.SPACE_SM))
        self.sim_hours_var = tk.StringVar(value="24")
        ttk.Entry(sim_grid, textvariable=self.sim_hours_var, width=7,
                  font=T.font_mono(T.FONT_SIZE_DATA)).grid(
                      row=0, column=1, sticky="ew", pady=(0, T.SPACE_MD))

        ttk.Label(sim_grid, text="步长 (秒)", style="CardParam.TLabel").grid(
            row=0, column=2, sticky="w", pady=(0, T.SPACE_MD),
            padx=(T.SPACE_MD, T.SPACE_SM))
        self.sim_dt_var = tk.StringVar(value="60")
        ttk.Entry(sim_grid, textvariable=self.sim_dt_var, width=7,
                  font=T.font_mono(T.FONT_SIZE_DATA)).grid(
                      row=0, column=3, sticky="ew", pady=(0, T.SPACE_MD))

        # 摄动开关
        pert_row = ttk.Frame(sim_body, style="Card.TFrame")
        pert_row.pack(fill="x", pady=(0, T.SPACE_SM))
        self.j2_var = tk.BooleanVar(value=True)
        self.drag_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(pert_row, text="J2 摄动", variable=self.j2_var).pack(
            side="left", padx=(0, T.SPACE_XL))
        ttk.Checkbutton(pert_row, text="大气阻力", variable=self.drag_var).pack(side="left")

        # 主操作：整块面板唯一一个 accent 实底按钮，视线自然落在这里
        self.sim_btn = ttk.Button(sim_body, text="▶ 运行模拟",
                                   command=self._run_simulation, style="Primary.TButton")
        self.sim_btn.pack(fill="x", pady=(T.SPACE_XS, T.SPACE_SM))

        col_btn_row = ttk.Frame(sim_body, style="Card.TFrame")
        col_btn_row.pack(fill="x")
        # 碰撞检测是分析动作、清除是破坏性动作：不再用同一种按钮长相
        ttk.Button(col_btn_row, text="碰撞检测", command=self._run_collision_check,
                   style="Secondary.TButton").pack(side="left", fill="x", expand=True,
                                                   padx=(0, T.SPACE_SM))
        ttk.Button(col_btn_row, text="清除所有", command=self._clear_all,
                   style="DangerGhost.TButton").pack(side="left", fill="x", expand=True)

        # === 卡片 4：已添加卫星 ===
        list_body = self._card(scroll_frame, "已添加卫星")

        columns = ("name", "a", "e", "i")
        self.sat_tree = ttk.Treeview(list_body, columns=columns, show="headings",
                                      height=6, style="SatList.Treeview")
        self.sat_tree.heading("name", text="名称")
        self.sat_tree.heading("a", text="a/km")
        self.sat_tree.heading("e", text="偏心率")
        self.sat_tree.heading("i", text="i/°")
        # 列宽按最坏内容定；stretch=False 防止 tk 自动重分配把数值列挤窄
        self.sat_tree.column("name", width=130, minwidth=110, anchor="w", stretch=False)
        self.sat_tree.column("a", width=66, minwidth=58, anchor="e", stretch=False)
        self.sat_tree.column("e", width=68, minwidth=58, anchor="e", stretch=False)
        self.sat_tree.column("i", width=58, minwidth=52, anchor="e", stretch=False)
        # 斑马纹：靠明度差分行，不画网格线
        self.sat_tree.tag_configure("odd", background=T.BG_PANEL)
        self.sat_tree.tag_configure("even", background=T.BG_CARD)
        self.sat_tree.pack(fill="x")

        # 空状态：列表为空时给引导，别留一个空表格让人猜
        self.tree_hint = ttk.Label(
            list_body, style="CardInfo.TLabel", justify="center",
            text="尚未添加卫星\n先选预设轨道，或直接填左侧六根数")
        self.tree_hint.pack(fill="x", pady=(T.SPACE_MD, T.SPACE_SM))

        ttk.Button(list_body, text="移除选中", command=self._remove_satellite,
                   style="DangerGhost.TButton").pack(fill="x")

    def _setup_display_area(self, parent):
        """右侧显示区域 - Notebook多标签"""
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)

        # Tab 0: 综合视图
        self.tab_summary = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_summary, text="综合视图")

        # Tab 1: 3D轨道
        self.tab_3d = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_3d, text="3D轨道视图")

        # Tab 2: 地面轨迹
        self.tab_ground = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_ground, text="地面轨迹")

        # Tab 3: 距离分析
        self.tab_distance = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_distance, text="距离分析")

        # 初始化各标签页的图表
        self._init_summary_tab()
        self._init_3d_tab()
        self._init_ground_track_tab()
        self._init_distance_tab()

    def _init_summary_tab(self):
        """初始化综合视图：自建深色工具条在上、画布在下，并先渲染空状态"""
        self.fig_summary = Figure(figsize=(10, 7), facecolor=T.BG_PANEL)
        self.canvas_summary = FigureCanvasTkAgg(self.fig_summary, self.tab_summary)
        # 工具条必须先 pack，tk 按 pack 顺序从上往下排列
        self.toolbar_summary = ChartToolbar(self.canvas_summary, self.tab_summary)
        self.canvas_summary.get_tk_widget().pack(fill="both", expand=True)
        self._update_summary_plot()

    def _init_3d_tab(self):
        """初始化3D轨道视图"""
        self.fig_3d = Figure(figsize=(9, 7), facecolor=T.BG_PANEL)
        self.ax_3d = self.fig_3d.add_subplot(111, projection="3d", facecolor=T.BG_PANEL)

        self.canvas_3d = FigureCanvasTkAgg(self.fig_3d, self.tab_3d)
        self.toolbar_3d = ChartToolbar(self.canvas_3d, self.tab_3d,
                                       hint="左键拖拽旋转 · 滚轮缩放")
        self.canvas_3d.get_tk_widget().pack(fill="both", expand=True)
        self._update_3d_plot()

    def _init_ground_track_tab(self):
        """初始化地面轨迹视图"""
        self.fig_ground = Figure(figsize=(10, 5), facecolor=T.BG_PANEL)
        self.ax_ground = self.fig_ground.add_subplot(111, facecolor=T.BG_PANEL)

        self.canvas_ground = FigureCanvasTkAgg(self.fig_ground, self.tab_ground)
        self.toolbar_ground = ChartToolbar(self.canvas_ground, self.tab_ground)
        self.canvas_ground.get_tk_widget().pack(fill="both", expand=True)
        self._update_ground_track_plot()

    def _init_distance_tab(self):
        """初始化距离分析视图"""
        self.fig_distance = Figure(figsize=(10, 5), facecolor=T.BG_PANEL)
        self.ax_distance = self.fig_distance.add_subplot(111, facecolor=T.BG_PANEL)

        self.canvas_distance = FigureCanvasTkAgg(self.fig_distance, self.tab_distance)
        self.toolbar_distance = ChartToolbar(self.canvas_distance, self.tab_distance)
        self.canvas_distance.get_tk_widget().pack(fill="both", expand=True)
        self._update_distance_plot([])

    # ========== 卫星管理 ==========

    def _on_preset_selected(self, event=None):
        """预设选择事件"""
        name = self.preset_var.get()
        if name in ORBIT_PRESETS:
            preset = ORBIT_PRESETS[name]
            self.preset_desc_var.set(preset.get("desc", ""))
            params = ["a_km", "e", "i_deg", "raan_deg", "argp_deg", "nu_deg"]
            keys = ["a", "e", "i", "raan", "argp", "nu"]
            for pk, k in zip(params, keys):
                self.param_vars[pk].set(str(preset[k]))
            self.param_name_var.set(name.split("(")[0].strip())

    def _add_preset(self):
        """添加预设轨道卫星"""
        name = self.preset_var.get()
        if not name or name not in ORBIT_PRESETS:
            messagebox.showwarning("提示", "请先在预设列表中选择一个轨道")
            return
        preset = ORBIT_PRESETS[name]
        coe = {
            "a": preset["a"], "e": preset["e"], "i": preset["i"],
            "raan": preset["raan"], "argp": preset["argp"], "nu": preset["nu"],
        }
        sat_name = name.split("(")[0].strip()
        self._add_satellite_to_list(sat_name, coe, preset["color"], preset.get("desc", ""))

    def _add_custom_satellite(self):
        """添加自定义轨道参数卫星"""
        try:
            coe = {
                "a": float(self.param_vars["a_km"].get()),
                "e": float(self.param_vars["e"].get()),
                "i": float(self.param_vars["i_deg"].get()),
                "raan": float(self.param_vars["raan_deg"].get()),
                "argp": float(self.param_vars["argp_deg"].get()),
                "nu": float(self.param_vars["nu_deg"].get()),
            }
        except ValueError:
            messagebox.showerror("参数错误", "请确保所有轨道参数为有效数值")
            return

        # 验证参数
        if coe["e"] < 0 or coe["e"] >= 1:
            messagebox.showerror("参数错误", "偏心率须满足 0 ≤ e < 1（椭圆轨道）")
            return
        if coe["a"] <= R_EARTH / 1000:
            messagebox.showerror("参数错误", f"半长轴须大于地球半径 ({R_EARTH/1000:.0f} km)")
            return

        name = self.param_name_var.get().strip() or "CustomSat"
        color = self.color_cycle[self.color_idx % len(self.color_cycle)]
        self.color_idx += 1

        self._add_satellite_to_list(name, coe, color)

    def _add_satellite_to_list(self, name, coe, color, desc=""):
        """将卫星添加到列表"""
        # 检查重名
        existing_names = [s["name"] for s in self.satellites]
        if name in existing_names:
            base = name.rstrip("0123456789")
            n = 1
            while f"{base}{n}" in existing_names:
                n += 1
            name = f"{base}{n}"

        rp, ra = compute_apoapsis_periapsis(coe["a"], coe["e"])
        period_h = compute_period(coe["a"]) / 3600.0

        sat = {
            "name": name,
            "coe": coe,
            "color": color,
            "desc": desc,
            "positions": None,
            "velocities": None,
            "lats": None,
            "lons": None,
            "rp_km": rp,
            "ra_km": ra,
            "period_h": period_h,
        }
        self.satellites.append(sat)

        # 更新Treeview（斑马纹按行号交替），并收起空状态提示
        n_sat = len(self.satellites)
        self.sat_tree.insert("", "end", iid=name,
                             tags=("even" if n_sat % 2 == 0 else "odd",),
                             values=(name, f"{coe['a']:.0f}", f"{coe['e']:.4f}",
                                     f"{coe['i']:.2f}"))
        self._restripe_tree()

        self.sat_count_var.set(f"卫星 {n_sat}")
        if self.tree_hint.winfo_ismapped():
            self.tree_hint.pack_forget()
        self.status_var.set(f"已添加 {name}｜{desc}" if desc else f"已添加 {name}")
        self._set_state("idle")
        self.is_simulated = False

    def _restripe_tree(self):
        """增删后行号会变，重刷斑马纹标签"""
        for idx, iid in enumerate(self.sat_tree.get_children()):
            self.sat_tree.item(iid, tags=("even" if idx % 2 == 0 else "odd",))

    def _sync_tree_empty_hint(self):
        """列表为空时显示引导，非空时隐藏"""
        want = not self.satellites
        shown = bool(self.tree_hint.winfo_ismapped())
        if want and not shown:
            self.tree_hint.pack(fill="x", pady=(T.SPACE_MD, T.SPACE_SM))
        elif not want and shown:
            self.tree_hint.pack_forget()

    def _remove_satellite(self):
        """移除选中的卫星"""
        selection = self.sat_tree.selection()
        if not selection:
            return
        name = selection[0]
        self.satellites = [s for s in self.satellites if s["name"] != name]
        self.sat_tree.delete(name)
        self._restripe_tree()
        self._sync_tree_empty_hint()
        self.sat_count_var.set(f"卫星 {len(self.satellites)}")
        self.status_var.set(f"已移除 {name}")
        self._set_state("idle")
        self.is_simulated = False

    def _clear_all(self):
        """清除所有卫星"""
        if not self.satellites:
            return
        if messagebox.askyesno("确认", "确定要清除所有卫星吗？"):
            self.satellites.clear()
            for item in self.sat_tree.get_children():
                self.sat_tree.delete(item)
            self.sat_count_var.set("卫星 0")
            self._sync_tree_empty_hint()
            self.status_var.set("已清除所有卫星")
            self._set_state("idle")
            self.is_simulated = False
            self._clear_plots()

    # ========== 模拟控制 ==========

    def _run_simulation(self):
        """运行轨道模拟"""
        if not self.satellites:
            messagebox.showwarning("提示", "请先添加至少一颗卫星")
            return

        try:
            sim_hours = float(self.sim_hours_var.get())
            dt = float(self.sim_dt_var.get())
        except ValueError:
            messagebox.showerror("参数错误", "模拟时长和时间步长须为有效数值")
            return
        if dt <= 0 or sim_hours <= 0:
            messagebox.showerror("参数错误", "模拟时长与时间步长都必须大于 0")
            return

        self.max_sim_time = sim_hours * 3600.0
        use_j2 = self.j2_var.get()
        use_drag = self.drag_var.get()

        # 时间轴由实际传播结果决定，并固化为状态。
        # ⚠️ 原实现每次用 StringVar 现算 t_array，且下游（碰撞检测 / 距离图）
        #    又各自重建一次，用户改了输入框就会出现「数据 3600s、时间轴 600s」
        #    的错位（时间标签错 6 倍、横轴整体压缩），已改为状态单源。
        self.sim_dt = dt
        self.t_array = None

        # GMST 只算一次（原实现放在 per-satellite 循环内，每颗星各取一次 now()，
        # 多星之间会有秒级漂移）
        gmst0 = compute_gmst(datetime_to_jd(datetime.now(timezone.utc)))

        self.status_var.set(f"模拟运行中... (J2={'On' if use_j2 else 'Off'}, Drag={'On' if use_drag else 'Off'})")
        self._set_state("running")
        self.sim_btn.configure(text="模拟中...", state="disabled")
        self.root.update()

        try:
            for sat in self.satellites:
                if use_j2 or use_drag:
                    t_out, pos, vel = propagate_numerical(
                        sat["coe"], (0, self.max_sim_time), dt,
                        j2_on=use_j2, drag_on=use_drag
                    )
                else:
                    t_out = np.arange(0.0, self.max_sim_time + 1e-9, dt)
                    t_out = t_out[t_out <= self.max_sim_time]
                    if t_out.size == 0 or t_out[-1] < self.max_sim_time - 1e-9:
                        t_out = np.append(t_out, self.max_sim_time)
                    pos, vel = kepler_propagate(sat["coe"], t_out)

                sat["positions"] = pos
                sat["velocities"] = vel
                sat["t"] = t_out

                # 地面轨迹必须用传播实际返回的时间轴，不能用外部自建数组
                from orbit_core import compute_ground_track as cgt
                lat, lon = cgt(pos, t_out, gmst0)
                sat["lats"] = lat
                sat["lons"] = lon

                if self.t_array is None:
                    self.t_array = t_out
                elif len(t_out) != len(self.t_array):
                    self.t_array = None  # 各星采样不一致时不做跨星对齐

            if self.t_array is None:
                # 各星点数不同：退化为取最短公共长度的时间轴
                self.t_array = min((s["t"] for s in self.satellites), key=len)

            self.sim_time = self.max_sim_time
            self.is_simulated = True
            self._update_all_plots()

            self.status_var.set(
                f"模拟完成 | {len(self.satellites)}颗卫星 | "
                f"{sim_hours}h共{len(self.t_array)}步 | J2={'On' if use_j2 else 'Off'}"
            )
            self._set_state("done")

        except Exception as e:
            messagebox.showerror("模拟错误", f"模拟过程中发生错误:\n{str(e)}")
            self.status_var.set(f"模拟失败: {str(e)}")
            self._set_state("error")
        finally:
            self.sim_btn.configure(text="▶ 运行模拟", state="normal")

    def _run_collision_check(self):
        """碰撞检测"""
        if len(self.satellites) < 2:
            messagebox.showwarning("提示", "碰撞检测需要至少两颗卫星")
            return

        if not self.is_simulated:
            if messagebox.askyesno("提示", "还未运行模拟，是否现在运行？"):
                self._run_simulation()
            else:
                return

        # 计算两两距离
        # ⚠️ 原实现用「当前输入框里的 dt」重建 t_array，与实际采样率脱钩：
        #    模拟时 dt=60（61 点覆盖 3600s），事后把输入框改成 10 再检测，
        #    t_array 末元素变成 600s，时间标签与距离曲线横轴整体压缩 6 倍。
        #    现改为读取模拟时固化的状态 self.t_array。
        t_state = getattr(self, "t_array", None)
        if t_state is None or len(t_state) == 0:
            messagebox.showinfo("提示", "请先运行一次模拟，再执行碰撞检测")
            return

        results = []
        for i in range(len(self.satellites)):
            for j in range(i + 1, len(self.satellites)):
                s1 = self.satellites[i]
                s2 = self.satellites[j]
                if s1["positions"] is None or s2["positions"] is None:
                    continue

                # 长度取二者与时间轴的公共最小值，保证三者一一对应
                min_len = min(len(s1["positions"]), len(s2["positions"]),
                              len(t_state))
                result = compute_closest_approach(
                    s1["positions"][:min_len],
                    s2["positions"][:min_len],
                    np.asarray(t_state, dtype=float)[:min_len]
                )
                result["sat1"] = s1["name"]
                result["sat2"] = s2["name"]
                results.append(result)

        # 显示结果
        self._show_collision_results(results)
        self._update_distance_plot(results)

        # 状态点：最近的一对 < 10 km 转危险色；语义同时写在文本里，不只靠颜色
        worst = min((r["min_distance_km"] for r in results), default=None)
        if worst is None:
            self.status_var.set("碰撞检测：暂无可比较的轨道数据")
            self._set_state("idle")
        else:
            self.status_var.set(f"碰撞检测完成｜最近距离 {worst:.2f} km")
            self._set_state("alert" if worst < 10.0 else "done")

    def _show_collision_results(self, results):
        """显示碰撞检测结果弹窗（沿用主界面的深色表格规范）"""
        dialog = tk.Toplevel(self.root)
        dialog.title("碰撞检测结果")
        dialog.configure(bg=T.BG_PANEL)
        dialog.transient(self.root)
        # 居中到主窗口上方，别开在屏幕左上角（原来 Toplevel 用默认位置，
        # 在居中显示的窗口上会明显错位）
        self.root.update_idletasks()
        w, h = 780, 460
        rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
        rw, rh = self.root.winfo_width(), self.root.winfo_height()
        dialog.geometry(f"{w}x{h}+{rx + max(0, (rw - w) // 2)}+{ry + max(0, (rh - h) // 3)}")

        head = ttk.Frame(dialog, style="Panel.TFrame")
        head.pack(fill="x", padx=T.SPACE_LG, pady=(T.SPACE_LG, T.SPACE_SM))
        ttk.Label(head, text="双星碰撞风险评估", style="Section.TLabel").pack(anchor="w")
        ttk.Label(head,
                  text="判据：<1 km 危险 · <10 km 警告 · <50 km 注意；"
                       "距离已按段内解析细化，非采样格点值",
                  style="Info.TLabel").pack(anchor="w")

        tree = ttk.Treeview(dialog, columns=("pair", "min_dist", "risk", "t_min"),
                            show="headings", height=min(len(results) + 1, 12),
                            style="SatList.Treeview")
        tree.heading("pair", text="卫星对")
        tree.heading("min_dist", text="最小距离 (km)")
        tree.heading("risk", text="风险等级")
        tree.heading("t_min", text="最近时刻 (s)")
        tree.column("pair", width=250, anchor="w")
        tree.column("min_dist", width=140, anchor="e")
        tree.column("risk", width=170, anchor="w")
        tree.column("t_min", width=130, anchor="e")
        tree.tag_configure("odd", background=T.BG_PANEL)
        tree.tag_configure("even", background=T.BG_CARD)
        # 风险只在整行字色上再强调一档，等级文字本身照常显示
        tree.tag_configure("risk_hi", foreground=T.DANGER)
        tree.tag_configure("risk_mid", foreground=T.WARNING)
        tree.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_SM)

        for idx, r in enumerate(results):
            dist = r["min_distance_km"]
            tags = ["even" if idx % 2 == 0 else "odd"]
            if dist < 1.0:
                tags.append("risk_hi")
            elif dist < 10.0:
                tags.append("risk_mid")
            tree.insert("", "end", tags=tuple(tags), values=(
                f"{r['sat1']} ↔ {r['sat2']}",
                f"{dist:.2f}",
                r["risk_level"],
                f"{r['time_of_min_s']:.0f}",
            ))

        ttk.Button(dialog, text="关闭", command=dialog.destroy,
                   style="Secondary.TButton").pack(pady=(T.SPACE_SM, T.SPACE_LG))

    # ========== 图表更新 ==========

    def _update_all_plots(self):
        """更新所有图表"""
        if not self.is_simulated:
            return

        self._update_summary_plot()
        self._update_3d_plot()
        self._update_ground_track_plot()
        self.status_var.set(self.status_var.get() + " | 图表已更新")

    def _update_summary_plot(self):
        """更新综合视图"""
        self.fig_summary.clear()

        pos_list = [s["positions"] for s in self.satellites if s["positions"] is not None]
        labels = [s["name"] for s in self.satellites if s["positions"] is not None]
        colors = [s["color"] for s in self.satellites if s["positions"] is not None]

        if not pos_list:
            # 空状态：给三步引导，而不是留一整块空白
            ax = self.fig_summary.add_subplot(111, facecolor=T.BG_PANEL)
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)
            draw_empty_state(ax, "还没有轨道数据",
                             "① 左侧选预设轨道　② 添加卫星　③ 运行模拟")
            self.canvas_summary.draw_idle()
            return

        # 2x2 子图布局
        views = [(0, 0, "XY"), (0, 1, "XZ"), (1, 0, "YZ")]
        for row, col, view in views:
            ax = self.fig_summary.add_subplot(2, 2, row * 2 + col + 1, facecolor=T.BG_PANEL)
            ax.tick_params(colors=T.FG_SECONDARY, labelsize=T.FONT_SIZE_CHART_TICK)
            ax.xaxis.label.set_color(T.FG_SECONDARY)
            ax.yaxis.label.set_color(T.FG_SECONDARY)
            ax.spines["bottom"].set_color(T.BG_OUTLINE)
            ax.spines["left"].set_color(T.BG_OUTLINE)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(True, color=T.BG_OUTLINE, linewidth=0.5, alpha=0.45)
            ax.set_aspect("equal", adjustable="datalim")
            self.visualizer.plot_2d_orbit(ax, pos_list, labels, colors, view=view)

        # 轨道参数信息（改为表格化排版，便于逐星对比）
        ax_info = self.fig_summary.add_subplot(2, 2, 4, facecolor=T.BG_PANEL)
        ax_info.axis("off")
        ax_info.set_facecolor(T.BG_PANEL)

        ax_info.text(0.0, 0.99, "参数速览", transform=ax_info.transAxes,
                     fontsize=T.FONT_SIZE_SECTION, fontweight="bold",
                     color=T.FG_PRIMARY, va="top")
        rows = []
        for sat in self.satellites:
            c = sat["coe"]
            rows.append((
                sat["name"],
                f"{c['a']:.1f}",
                f"{c['e']:.4f}",
                f"{c['i']:.1f}",
                f"{sat.get('rp_km', 0):.0f}",
                f"{sat.get('ra_km', 0):.0f}",
                f"{sat.get('period_h', 0):.2f}",
            ))
        if rows:
            cols = ("名称", "a/km", "e", "i/°", "近地km", "远地km", "T/h")
            tbl = ax_info.table(cellText=rows, colLabels=cols, loc="upper center",
                                cellLoc="center", bbox=[0.0, 0.30, 1.0, 0.62])
            tbl.auto_set_font_size(False)
            tbl.set_fontsize(T.FONT_SIZE_CHART_TICK)
            # 列宽按内容权重分配：名称列最宽，数值列等分
            widths = [0.26, 0.12, 0.12, 0.11, 0.13, 0.13, 0.13]
            total = sum(widths)
            for (r, cidx), cell in tbl.get_celld().items():
                cell.set_width(widths[cidx] / total)
                cell.set_height(0.62 / (len(rows) + 1))
            for (r, cidx), cell in tbl.get_celld().items():
                cell.set_edgecolor(T.BG_OUTLINE)
                cell.set_linewidth(0.5)
                if r == 0:
                    cell.set_facecolor(T.BG_CARD)
                    cell.set_text_props(color=T.ACCENT, fontweight="bold")
                elif r % 2 == 0:
                    cell.set_facecolor(T.BG_PANEL)
                    cell.set_text_props(color=T.FG_PRIMARY)
                else:
                    cell.set_facecolor(T.BG_BASE)
                    cell.set_text_props(color=T.FG_PRIMARY)

        self.fig_summary.tight_layout()
        self.canvas_summary.draw()

    def _update_3d_plot(self):
        """更新3D轨道视图"""
        self.ax_3d.clear()
        self.ax_3d.set_facecolor(T.BG_PANEL)

        pos_list = [s["positions"] for s in self.satellites if s["positions"] is not None]
        labels = [s["name"] for s in self.satellites if s["positions"] is not None]
        colors = [s["color"] for s in self.satellites if s["positions"] is not None]

        if pos_list:
            self.visualizer.plot_3d_orbit(self.ax_3d, pos_list, labels, colors)
        else:
            draw_empty_state(self.ax_3d, "等待模拟结果",
                             "① 添加卫星　② 运行模拟，此处显示 3D 轨道")

        # mplot3d 的 pane / grid / 边框默认是浅灰，必须逐个改到深色，
        # 否则整块 3D 图会和主题割裂（这是原版最明显的一处视觉断裂）
        for axis in (self.ax_3d.xaxis, self.ax_3d.yaxis, self.ax_3d.zaxis):
            axis.pane.set_facecolor(T.BG_CARD)
            axis.pane.set_edgecolor(T.BG_OUTLINE)
            axis.pane.set_alpha(0.55)
            axis._axinfo["grid"]["color"] = (0.18, 0.23, 0.30, 0.6)
            axis._axinfo["grid"]["linewidth"] = 0.5
            axis._axinfo["axisline"]["color"] = (0.18, 0.23, 0.30, 0.9)
            axis.label.set_color(T.FG_SECONDARY)
            axis.set_tick_params(colors=T.FG_SECONDARY, labelsize=T.FONT_SIZE_CHART_TICK)
        self.ax_3d.tick_params(colors=T.FG_SECONDARY, labelsize=T.FONT_SIZE_CHART_TICK)
        self.ax_3d.set_title("3D 轨道视图", color=T.FG_PRIMARY,
                             fontsize=T.FONT_SIZE_SECTION, fontweight="semibold",
                             pad=T.SPACE_MD)
        self.ax_3d.set_xlabel("X (km)", color=T.FG_SECONDARY)
        self.ax_3d.set_ylabel("Y (km)", color=T.FG_SECONDARY)
        self.ax_3d.set_zlabel("Z (km)", color=T.FG_SECONDARY)
        if pos_list:
            self.ax_3d.legend(loc="upper right", fontsize=T.FONT_SIZE_CHART_LABEL,
                              framealpha=0.92, facecolor=T.BG_CARD,
                              edgecolor=T.BG_OUTLINE, labelcolor=T.FG_PRIMARY)
        self.canvas_3d.draw()

    def _update_ground_track_plot(self):
        """更新地面轨迹图"""
        self.ax_ground.clear()
        self.ax_ground.set_facecolor(T.BG_PANEL)

        plotted = False
        for sat in self.satellites:
            if sat["lats"] is not None and sat["lons"] is not None:
                self.visualizer.plot_ground_track(
                    self.ax_ground, sat["lats"], sat["lons"],
                    sat["name"], sat["color"]
                )
                plotted = True

        self.ax_ground.axhline(y=0, color=T.BG_OUTLINE, alpha=0.5, linestyle="--", linewidth=0.5)
        self.ax_ground.axvline(x=0, color=T.BG_OUTLINE, alpha=0.5, linestyle="--", linewidth=0.5)
        self.ax_ground.set_xlim(-180, 180)
        self.ax_ground.set_ylim(-90, 90)
        self.ax_ground.set_xlabel("经度 (°)", color=T.FG_SECONDARY)
        self.ax_ground.set_ylabel("纬度 (°)", color=T.FG_SECONDARY)
        self.ax_ground.set_title("星下点地面轨迹", color=T.FG_PRIMARY, fontsize=T.FONT_SIZE_SECTION, fontweight="semibold", pad=T.SPACE_MD)
        if plotted:
            self.ax_ground.legend(loc="best", fontsize=T.FONT_SIZE_CHART_LABEL, framealpha=0.92, facecolor=T.BG_CARD, edgecolor=T.BG_OUTLINE, labelcolor=T.FG_PRIMARY)
        else:
            draw_empty_state(self.ax_ground, "等待模拟结果",
                             "① 添加卫星　② 运行模拟，此处显示星下点轨迹")
        self.ax_ground.grid(True, color=T.BG_OUTLINE, alpha=0.35, linewidth=0.5)
        self.ax_ground.tick_params(colors=T.FG_SECONDARY)

        self.canvas_ground.draw()

    def _update_distance_plot(self, results):
        """更新距离分析图"""
        self.ax_distance.clear()
        self.ax_distance.set_facecolor(T.BG_PANEL)

        if not results:
            self.ax_distance.set_xlabel("时间 (分钟)", color=T.FG_SECONDARY)
            self.ax_distance.set_ylabel("星间距离 (km)", color=T.FG_SECONDARY)
            self.ax_distance.set_title("星间距离分析", color=T.FG_PRIMARY,
                                       fontsize=T.FONT_SIZE_SECTION,
                                       fontweight="semibold", pad=T.SPACE_MD)
            self.ax_distance.grid(True, color=T.BG_OUTLINE, alpha=0.35, linewidth=0.5)
            self.ax_distance.tick_params(colors=T.FG_SECONDARY)
            draw_empty_state(self.ax_distance, "还没有距离数据",
                             "① 添加两颗以上卫星　② 运行模拟　③ 点「碰撞检测」")
            self.canvas_distance.draw_idle()
            return

        # 横轴用模拟时固化的真实时间轴（原实现按输入框 dt 线性外推，
        # 改了输入框后横轴会整体压缩，见 _run_collision_check 的说明）
        t_state = getattr(self, "t_array", None)
        t_ref = np.asarray(t_state, dtype=float) if t_state is not None else np.array([])
        for idx, r in enumerate(results):
            n_pts = len(r["all_distances"])
            if t_ref.size >= n_pts:
                t_minutes = t_ref[:n_pts] / 60.0
            else:
                dt = float(getattr(self, "sim_dt", 60.0))
                t_minutes = np.arange(n_pts) * dt / 60.0
            self.ax_distance.plot(t_minutes, r["all_distances"], linewidth=1.4,
                                  color=T.series_color(idx),
                                  dashes=T.series_dash(idx)[1],
                                  label=f"{r['sat1']} ↔ {r['sat2']}")

            # 标记最近点：用细化后的真实最近距离与时刻（不是格点值）
            t_min_s = float(r.get("time_of_min_s", 0.0))
            self.ax_distance.scatter(t_min_s / 60.0, r["min_distance_km"],
                                      color=T.DANGER, s=60, zorder=5,
                                      edgecolors=T.FG_PRIMARY, linewidths=0.5)

        self.ax_distance.axhline(y=50, color=T.WARNING, linestyle="--",
                                  alpha=0.5, linewidth=0.8, label="预警阈值 50 km")
        self.ax_distance.set_xlabel("时间 (分钟)", color=T.FG_SECONDARY)
        self.ax_distance.set_ylabel("星间距离 (km)", color=T.FG_SECONDARY)
        self.ax_distance.set_title("星间距离分析", color=T.FG_PRIMARY, fontsize=T.FONT_SIZE_SECTION, fontweight="semibold", pad=T.SPACE_MD)
        self.ax_distance.legend(loc="best", fontsize=T.FONT_SIZE_CHART_LABEL, framealpha=0.92, facecolor=T.BG_CARD, edgecolor=T.BG_OUTLINE, labelcolor=T.FG_PRIMARY)
        self.ax_distance.grid(True, color=T.BG_OUTLINE, alpha=0.35, linewidth=0.5)
        self.ax_distance.tick_params(colors=T.FG_SECONDARY)

        self.canvas_distance.draw()
        self.notebook.select(3)

    def _clear_plots(self):
        """清除所有图表

        ⚠️ 原实现对四个 figure 调 fig.clear()，这会把 Axes 从 figure 上摘掉；
          随后只重建 summary，而 ax_3d / ax_ground / ax_distance 变成游离对象
          （后续 plot 画进没人渲染的 axes），三个页签永久白屏；
          且每次重建 canvas + toolbar 都不销毁旧控件，实测子控件数 2→4→6 泄漏。
          现改为：三个常驻轴用 ax.clear()；summary 每次重建页面前先清空旧控件。
        """
        self.ax_3d.clear()
        self.ax_3d.set_facecolor(T.BG_PANEL)
        self.ax_ground.clear()
        self.ax_ground.set_facecolor(T.BG_PANEL)
        self.ax_distance.clear()
        self.ax_distance.set_facecolor(T.BG_PANEL)

        # summary 页包含 canvas + toolbar，重建前必须销毁旧控件
        for w in self.tab_summary.winfo_children():
            w.destroy()
        self._init_summary_tab()

        # 三个常驻页回到空状态（原来只清不画，留下无信息的空坐标系）
        self._update_3d_plot()
        self._update_ground_track_plot()
        self._update_distance_plot([])

    def _switch_tab(self, idx):
        """切换标签页"""
        self.notebook.select(idx)

    # ========== 文件操作 ==========

    def _import_tle(self):
        """导入TLE文件"""
        filepath = filedialog.askopenfilename(
            title="选择TLE文件",
            filetypes=[("TLE files", "*.tle *.txt"), ("All files", "*.*")]
        )
        if not filepath:
            return

        try:
            # 显式 UTF-8 + 容错解码：Windows 默认 GBK 解码 UTF-8 的 TLE
            # （卫星名含非 ASCII 时常见）会抛 UnicodeDecodeError
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()

            tle_count = 0
            pending_name = "Unknown"
            # 状态机解析：遇 "1 " 行取紧随的 "2 " 行，名称取之前最近的
            # 非 TLE 文本行（兼容 CelesTrak "0 NAME" 分发格式）。
            # 原实现按「名称+两行」三行组硬切，一颗星的名称行缺失
            # 会让后面全部错位、静默丢星。
            for idx, raw in enumerate(lines):
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("1 ") and idx + 1 < len(lines):
                    line2 = lines[idx + 1].strip()
                    if line2.startswith("2 "):
                        # 验证TLE格式
                        coe_data = parse_tle(line, line2, pending_name)
                        coe = {
                            "a": coe_data["a"], "e": coe_data["e"],
                            "i": coe_data["i"], "raan": coe_data["raan"],
                            "argp": coe_data["argp"], "nu": coe_data["nu"],
                        }
                        color = self.color_cycle[self.color_idx % len(self.color_cycle)]
                        self.color_idx += 1
                        self._add_satellite_to_list(pending_name, coe, color, coe_data.get("desc", ""))
                        tle_count += 1
                        pending_name = "Unknown"
                elif line.startswith("2 "):
                    continue  # 已随上一条 "1 " 行处理
                else:
                    pending_name = line[2:].strip() if line.startswith("0 ") else line
                    if not pending_name:
                        pending_name = "Unknown"

            if tle_count == 0:
                messagebox.showwarning("提示", "未找到有效的TLE数据")
            else:
                self.status_var.set(f"成功导入 {tle_count} 颗卫星TLE数据")
        except Exception as e:
            messagebox.showerror("导入错误", f"TLE文件解析失败:\n{str(e)}")

    def _save_scenario(self):
        """保存场景到JSON文件"""
        filepath = filedialog.asksaveasfilename(
            title="保存场景",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")]
        )
        if not filepath:
            return

        data = {
            "satellites": [],
            "sim_hours": self.sim_hours_var.get(),
            "sim_dt": self.sim_dt_var.get(),
            "j2_enabled": self.j2_var.get(),
            "drag_enabled": self.drag_var.get(),
        }
        for sat in self.satellites:
            data["satellites"].append({
                "name": sat["name"],
                "coe": {k: float(v) for k, v in sat["coe"].items()},
                "color": sat["color"],
                "desc": sat.get("desc", ""),
            })

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        self.status_var.set(f"场景已保存: {os.path.basename(filepath)}")

    def _load_scenario(self):
        """从JSON文件加载场景"""
        filepath = filedialog.askopenfilename(
            title="加载场景",
            filetypes=[("JSON files", "*.json")]
        )
        if not filepath:
            return

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            self._clear_all()

            for sat_data in data.get("satellites", []):
                coe = sat_data["coe"]
                self._add_satellite_to_list(
                    sat_data["name"], coe,
                    sat_data.get("color", self.color_cycle[self.color_idx % len(self.color_cycle)]),
                    sat_data.get("desc", "")
                )

            if "sim_hours" in data:
                self.sim_hours_var.set(str(data["sim_hours"]))
            if "sim_dt" in data:
                self.sim_dt_var.set(str(data["sim_dt"]))
            if "j2_enabled" in data:
                self.j2_var.set(data["j2_enabled"])
            if "drag_enabled" in data:
                self.drag_var.set(data["drag_enabled"])

            self.status_var.set(f"场景已加载: {len(data.get('satellites', []))}颗卫星")
        except Exception as e:
            messagebox.showerror("加载错误", f"场景文件解析失败:\n{str(e)}")

    def _export_csv(self):
        """导出模拟结果到CSV"""
        if not self.is_simulated:
            messagebox.showwarning("提示", "请先运行模拟")
            return

        filepath = filedialog.asksaveasfilename(
            title="导出CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")]
        )
        if not filepath:
            return

        try:
            dt = float(self.sim_dt_var.get())
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                header = ["Time(s)", "Time(min)"]
                for sat in self.satellites:
                    header += [f"{sat['name']}_X(km)", f"{sat['name']}_Y(km)",
                               f"{sat['name']}_Z(km)", f"{sat['name']}_Lat(°)",
                               f"{sat['name']}_Lon(°)"]
                writer.writerow(header)

                min_len = min(len(s["positions"]) for s in self.satellites
                              if s["positions"] is not None)
                for i in range(min_len):
                    t_sec = i * dt
                    row = [t_sec, t_sec / 60.0]
                    for sat in self.satellites:
                        if sat["positions"] is not None and i < len(sat["positions"]):
                            pos = sat["positions"][i]
                            lat = sat.get("lats", [0] * min_len)[i] if sat.get("lats") is not None else 0
                            lon = sat.get("lons", [0] * min_len)[i] if sat.get("lons") is not None else 0
                            row += [pos[0], pos[1], pos[2], lat, lon]
                        else:
                            row += [0, 0, 0, 0, 0]
                    writer.writerow(row)

            self.status_var.set(f"结果已导出: {os.path.basename(filepath)}")
        except Exception as e:
            messagebox.showerror("导出错误", str(e))

    def _show_help(self):
        """显示帮助信息"""
        help_text = (
            "卫星轨道模拟与碰撞预警系统 — 使用说明\n\n"
            "1. 选择预设轨道或输入自定义六根数参数\n"
            "2. 点击「添加」按钮将卫星加入模拟列表\n"
            "3. 设置模拟时长和时间步长\n"
            "4. 根据需要开启J2摄动或大气阻力\n"
            "5. 点击「运行模拟」开始计算\n"
            "6. 在右侧标签页查看不同可视化结果\n"
            "7. 当有两颗及以上卫星时可进行碰撞检测\n\n"
            "轨道根数说明:\n"
            "  a  - 半长轴 (km): 轨道椭圆半长轴\n"
            "  e  - 偏心率: 0=圆形, 0<E<1=椭圆\n"
            "  i  - 倾角 (°): 轨道面与赤道面夹角\n"
            "  Ω  - 升交点赤经 (°): 春分点到升交点角度\n"
            "  ω  - 近地点幅角 (°): 升交点到近地点角度\n"
            "  θ  - 真近点角 (°): 近地点到卫星当前位置角度"
        )
        messagebox.showinfo("使用说明", help_text)

    def _show_about(self):
        """关于对话框"""
        about_text = (
            "卫星轨道模拟与碰撞预警系统\n"
            "Satellite Orbit Simulation & Collision Warning System\n\n"
            "版本: 1.0.0\n"
            "开发背景: 课程实践项目\n"
            "技术栈: Python + tkinter + matplotlib + scipy\n\n"
            "功能:\n"
            "  · 开普勒轨道传播 (二体问题解析解)\n"
            "  · 数值轨道传播 (J2摄动 + 大气阻力)\n"
            "  · 2D/3D轨道可视化\n"
            "  · 地面轨迹投影\n"
            "  · 双星碰撞预警\n"
            "  · TLE真实卫星数据导入\n"
            "  · 场景保存/加载\n\n"
            "© 2026 AureliaRen"
        )
        messagebox.showinfo("关于", about_text)


def run_gui():
    """启动GUI应用"""
    root = tk.Tk()
    app = OrbitSimulatorApp(root)
    root.mainloop()
    return app
