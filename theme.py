"""设计令牌（Design Tokens）—— 全项目唯一配色/字体/间距来源。

设计取向：Data-Dense Dashboard（数据密集仪表盘），深色主题。
参考 ui-ux-pro-max 的 data-dense-dashboard 风格档与 "Dashboard Data" 字体配对，
但字体按本机实际可用字体降级（Fira/JetBrains 未安装，改用 Cascadia / MiSans / Noto Sans SC）。

所有前景/背景组合的 WCAG 对比度均已实测 >= 4.5:1（见 docs/UI_DESIGN.md）。
修改此文件即可整体换肤，禁止在 gui.py / visualization.py 里再写死颜色字面量。
"""

# ── 背景层次（由暗到亮，靠明度分层而非描边）──────────────────────────
BG_BASE = "#0B0F14"      # 窗口底：接近 IEEE 深空灰
BG_PANEL = "#121922"     # 左侧控制面板
BG_CARD = "#18202B"      # 卡片 / 输入框 / 表格行
BG_ELEVATED = "#1F2937"  # 悬停 / 选中行
BG_OUTLINE = "#2D3A4B"   # 分隔线、坐标轴脊线
BG_HOVER = "#222E3D"     # 指针悬停（比 ELEVATED 再亮一档，hover 才看得见）

# ── 前景层次 ──────────────────────────────────────────────────────
FG_PRIMARY = "#E6EDF3"   # 主文本      16.3:1 on BG_BASE
FG_SECONDARY = "#8B99A8" # 次要说明     6.1:1 on BG_PANEL
FG_TERCIARY = "#5C6B7A"  # 极弱提示（空状态提示、非信息性装饰）

# ── 语义色（状态一律"色 + 图标 + 文字"，不单靠颜色）────────────────
ACCENT = "#4FC3F7"       # 主操作 / 当前项   8.8:1
ACCENT_HOVER = "#7FD4FA"
ACCENT_PRESSED = "#3AA8DC"
ACCENT_DIM = "#1D4E68"   # 选中底纹 / 进度底：accent 的深色同相，不刺眼
SUCCESS = "#3FB950"      # 成功 / 安全      7.0:1
WARNING = "#F0883E"      # 预警 / 接近阈值  7.0:1
DANGER = "#F85149"       # 碰撞风险 / 危险  5.3:1
DANGER_DIM = "#4A2226"   # 危险态悬停底

# ── 边框 / 描边 ────────────────────────────────────────────────────
BORDER_SUBTLE = "#243040"  # 卡片内分隔
BORDER_FOCUS = ACCENT      # 键盘焦点环

# ── 焦点可见性（无障碍要求，不允许去掉）────────────────────────────
FOCUS_WIDTH = 1


# ── 数据系列色（轨道线，色盲安全，配合线型区分）──────────────────
# 参照 Okabe-Ito 色盲友好盘，深色底上提亮
SERIES = [
    "#4FC3F7",  # 天蓝
    "#F0883E",  # 橙
    "#3FB950",  # 绿
    "#D2A8FF",  # 紫
    "#F85149",  # 红
    "#E3B341",  # 琥珀
    "#56D4DD",  # 青
    "#FF9EC4",  # 粉
    "#A5D6FF",  # 浅蓝
    "#9BE9A8",  # 浅绿
]

# 线型循环：色盲用户的第二重编码（不靠颜色也能区分系列）
SERIES_DASHES = [
    (0, ()),           # 实线
    (0, (5, 2)),       # 短划
    (0, (1, 1.5)),     # 点线
    (0, (5, 2, 1, 2)), # 点划
    (0, (8, 3)),       # 长划
]

# ── 字体（按本机实测可用性排序，缺失自动降级）────────────────────
# 数据/数值用等宽，界面标签用无衬线；中文回落到 Noto Sans SC / 微软雅黑
FONT_UI = ("MiSans", "Noto Sans SC", "Microsoft YaHei UI", "微软雅黑", "Segoe UI")
FONT_MONO = ("Cascadia Mono", "Consolas", "Cascadia Code", "Courier New")

FONT_SIZE_TITLE = 17
FONT_SIZE_SECTION = 11
FONT_SIZE_BODY = 10
FONT_SIZE_CAPTION = 9
FONT_SIZE_DATA = 10
FONT_SIZE_CHART_LABEL = 9
FONT_SIZE_CHART_TICK = 8

# ── 间距（8px 基准栅格，密集界面取小值）───────────────────────────
SPACE_XS = 2
SPACE_SM = 4
SPACE_MD = 8
SPACE_LG = 12
SPACE_XL = 16

PANEL_WIDTH = 372
ROW_HEIGHT = 26          # 表格行高：小于 24 在高分屏上点不准也看不清
INPUT_PAD_Y = 4          # 输入框内边距（竖向）
CARD_PAD = 10            # 卡片内边距
SECTION_BAR_W = 3        # 分区标题左侧 accent 竖条宽度
BUTTON_PAD_Y = 6



def _installed_families():
    """返回本机已安装字体族名集合。

    Tk 的字体枚举需要存在一个 root；若调用时尚无 root（例如模块导入期
    为 matplotlib 预置样式），临时建一个隐藏 root 再查，查完即销毁。
    这一点很关键：早期版本直接 try/except 回落到最后一个候选，
    结果字体静默退化成 Courier New / Segoe UI。
    """
    import tkinter as tk
    import tkinter.font as tkfont
    try:
        return set(tkfont.families())
    except Exception:
        pass
    tmp_root = None
    try:
        tmp_root = tk.Tk()
        tmp_root.withdraw()
        return set(tkfont.families())
    except Exception:
        return set()
    finally:
        if tmp_root is not None:
            try:
                tmp_root.destroy()
            except Exception:
                pass


_families_cache = None


def _resolve(candidates):
    """在本机已安装字体中挑第一个可用的，全部缺失则返回 Tk 默认族名。"""
    global _families_cache
    if _families_cache is None:
        _families_cache = _installed_families()
    for name in candidates:
        if name in _families_cache:
            return name
    return "TkDefaultFont"


_resolved = {}


def font_ui(size, weight="normal"):
    """返回界面字体元组，供 ttk style 与 matplotlib 共用。"""
    key = ("ui", size, weight)
    if key not in _resolved:
        _resolved[key] = (_resolve(FONT_UI), size, weight)
    return _resolved[key]


def font_mono(size, weight="normal"):
    """返回等宽字体元组，用于坐标、数值、表格。"""
    key = ("mono", size, weight)
    if key not in _resolved:
        _resolved[key] = (_resolve(FONT_MONO), size, weight)
    return _resolved[key]


def _resolve_mpl(candidates, fallback="DejaVu Sans"):
    """matplotlib 的字体表和 Tk 的字体表不是同一份（mpl 只扫 ttf/otf，
    不含可变字体和部分系统字体）。所以图表字体要单独做一次可用性检测，
    否则会刷屏 findfont warning 并静默退回 DejaVu（中文变方框）。"""
    try:
        import matplotlib.font_manager as fm
        available = {f.name for f in fm.fontManager.ttflist}
    except Exception:
        return fallback
    for name in candidates:
        if name in available:
            return name
    return fallback


_mpl_resolved = {}


def mpl_font_ui():
    """matplotlib 排版用无衬线族名（已按 mpl 自身字体表校验）。"""
    if "ui" not in _mpl_resolved:
        _mpl_resolved["ui"] = _resolve_mpl(
            ("MiSans", "Noto Sans SC", "Microsoft YaHei", "微软雅黑", "Segoe UI"),
            "Microsoft YaHei")
    return _mpl_resolved["ui"]


def mpl_font_mono():
    """matplotlib 数值/坐标用等宽族名（已按 mpl 自身字体表校验）。"""
    if "mono" not in _mpl_resolved:
        _mpl_resolved["mono"] = _resolve_mpl(
            ("Cascadia Mono", "Consolas", "Cascadia Code", "Courier New"),
            "DejaVu Sans Mono")
    return _mpl_resolved["mono"]


def series_color(index):
    return SERIES[index % len(SERIES)]


def series_dash(index):
    return SERIES_DASHES[index % len(SERIES_DASHES)]
