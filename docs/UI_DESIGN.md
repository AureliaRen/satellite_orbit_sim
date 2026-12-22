# UI 视觉重构说明

日期：2026-11-04

## 起因

原界面配色为深紫底 + 洋红标题（`#1a1a2e` / `#e94560`），配色分散在 60 余处字面量里，
图表全部沿用 matplotlib 默认浅灰，3D 视图的 pane 是系统灰，与整体深色割裂。
另外存在两处功能性缺陷（见下）。

## 改法

### 1. 新增 `theme.py`：设计令牌唯一来源

配色、字体、间距、数据系列色全部集中到 `theme.py`，`gui.py` 与 `visualization.py`
不再出现任何颜色字面量（唯一例外是 `utils.py` 里的预设轨道配色，那是业务数据）。

设计取向采用 ui-ux-pro-max 的 **Data-Dense Dashboard** 风格档：
深色背景分层、紧凑行高、表头下沉一档明度。

配色表（全部经 WCAG 对比度实测）：

| 令牌 | 色值 | 用途 | 对比度 |
|---|---|---|---|
| `BG_BASE` | `#0B0F14` | 窗口底 | — |
| `BG_PANEL` | `#121922` | 左侧面板 | — |
| `BG_CARD` | `#18202B` | 卡片 / 输入 / 表格 | — |
| `FG_PRIMARY` | `#E6EDF3` | 主文本 | 16.3:1 |
| `FG_SECONDARY` | `#8B99A8` | 次要说明 | 6.1:1 |
| `ACCENT` | `#4FC3F7` | 主操作 | 8.8:1 |
| `SUCCESS` | `#3FB950` | 安全 | 7.0:1 |
| `WARNING` | `#F0883E` | 预警 | 7.0:1 |
| `DANGER` | `#F85149` | 碰撞风险 | 5.3:1 |

原方案的标题色 `#e94560` 对比度只有 **4.46:1**，未达 4.5:1 的正文标准，已替换。

### 2. 数据系列色改为色盲安全 + 线型双编码

`SERIES` 取 Okabe-Ito 色盲友好盘的深色提亮版，同时配 `SERIES_DASHES` 线型循环。
多条轨道曲线除颜色外还用实线 / 短划 / 点线 / 点划区分，不再单靠颜色识别。

### 3. 字体

- 界面：MiSans → Noto Sans SC → 微软雅黑 逐级降级
- 数值：Cascadia Mono → Consolas 降级

⚠️ 实现要点：Tk 的字体表和 matplotlib 的字体表**不是同一份**。
`theme._resolve()` 在无 root 时会临时建隐藏 root 查询，否则字体静默退化为
Courier New；`theme.mpl_font_ui()` / `mpl_font_mono()` 单独按 matplotlib 自己的
`fontManager.ttflist` 校验，否则图表会刷 `findfont` 警告并退回 DejaVu（中文变方框）。

### 4. 图表

- 统一 `plt.rcParams`：深色 facecolor、去顶 / 右边框、网格降到 `BG_OUTLINE` 弱化
- 3D 视图：`axis.pane` 改深色，`_axinfo["grid"]` 与 `axisline` 一并改，
  这是原版最刺眼的一处断裂
- 参数信息从纯文本改为 **颜色交替的表格**，列宽按内容权重分配
- 图例、阈值线、最近点标记全部套用语义色

## 顺带修掉的两个真实缺陷

### 缺陷 1：地面轨迹在 ±180° 处横穿全图

`visualization.plot_ground_track` 原实现：

```python
for i in range(1, len(lons_fixed)):
    if abs(diff) > 180:
        lons_fixed[i:] -= np.sign(diff) * 360   # 展开为单调序列
lons_fixed = ((lons_fixed + 180) % 360) - 180   # 又折回 ±180
```

展开后立刻折回，等于把刚修好的连续性**重新打断**，跨越点变成一条横贯全图的直线。
改为：保留展开序列用于定位跨越点，在跨越处插入 `NaN` 让折线断开。

验证：构造 `[170, 175, 179, -178, -172, -160]`，断言折线中存在 1 个断点，
实际输出 `[170, 175, 179, NaN, -178, -172, -160]`，通过。

### 缺陷 2：下拉框在 clam 主题下退回白底

`ttk.Combobox` 设置 `fieldbackground` 不够，readonly 状态由系统绘制。
需 `style.map` 显式接管 `readonly` 的 fieldbackground / foreground / background，
并改 `option_add` 配置 `*TCombobox*Listbox.*`（下拉列表是 tk.Listbox，不走 ttk 样式表）。

## 验证

| 项 | 结果 |
|---|---|
| `compileall` | 0 错误 |
| 全模块导入 | 通过 |
| GUI 构造 | 通过，字体正确解析为 MiSans / Cascadia Mono |
| 模拟 + 四标签页渲染 | 通过 |
| 碰撞检测 | 通过，距离图 1 个 axes 正常出图 |
| 经度跨越断言 | 通过（1 个 NaN 断点） |
| 硬编码颜色残留 | `gui.py` / `visualization.py` / `collision.py` 均为 0 处 |

该轮截图已随去品牌化清理移除（原 `screenshots/UI_refactor_*.png`，4 张）。

---

# 第二轮改版（同日）：布局与交互层

## 起因

第一轮只把**配色与字体**收进了令牌，但用户实机反馈"还是很丑"。回看截图，问题不在色板，
而在**结构与控件**：matplotlib 自带工具条是一条浅色白胶布；分区用的 LabelFrame 在深色下
完全不可见，四块功能糊成一片；六个输入框竖排导致左栏必须滚动；三个按钮同样是高饱和
accent 实底，视线没有落点；图表与列表在没有数据时是一整块空白。

## 改法（逐条对应截图里肉眼可见的问题）

| # | 问题 | 改法 |
|---|---|---|
| 1 | 图表工具条是浅灰底 + 大号彩色位图，与深色界面割裂 | 新增 `ChartToolbar`：**复用** `NavigationToolbar2Tk` 的功能实现（复位/框选缩放/平移/保存都转调它），但把它隐藏，自绘一条 28px 高的深色窄条；缩放/平移激活时按钮变 accent 底并显示模式提示 |
| 2 | 四块功能区不可见，全靠猜 | 新增 `_card()`：BG_CARD 卡片底 + 标题左侧 3px accent 竖条，靠明度分层而非描边 |
| 3 | 六个输入框竖排，左栏要滚动才看得全 | 六根数改 **3 行 × 2 列** grid，配一行符号释义；面板高度约减半 |
| 4 | 三个按钮都是同款高饱和实底，无层级 | 建四档按钮层级：**Primary**（accent 实底，全局唯一，给"运行模拟"）/ **Secondary**（卡片底 + 1px 描边）/ **DangerGhost**（danger 字色，悬停染 `DANGER_DIM` 底纹，给"清除所有""移除选中"）/ **Tool**（图表工具条） |
| 5 | 图表、列表没有数据时是空白屏 | 四张图 + 卫星列表全部加**空状态引导**（"① 选预设 ② 添加卫星 ③ 运行模拟"），有数据后自动收起 |
| 6 | 表格行挤、表头看不清、无行分隔 | 行高 22→26，表头提亮一档并加 padding，斑马纹按行号交替 |
| 7 | 状态栏只有两行灰字 | 左：色点 + 状态文本（idle/running/done/error/alert 五态）；右：卫星数量 chip |
| 8 | 滚动条是默认浅灰、内容不溢出时也挂着 | 自定义深色滚动条；`_sync_scrollbar()` 在内容放得下时自动收起 |
| 9 | 键盘焦点不可见 | `TEntry`/`TCombobox`/按钮全部补 `focus` 态描边（`BORDER_FOCUS`），不允许关闭 |
| 10 | 窗口开的 1400×900 缩在角落 | `_center_window()` 按屏幕取 1520×980（上限 94%/92%）并居中 |
| 11 | 标题用 accent 色，喧哗 | 标题改 `FG_PRIMARY`，accent 只留给竖条与选中态 |

## 顺带修掉的一个真实交互缺陷

**鼠标滚轮被全局绑定抢走**：原实现 `canvas.bind_all("<MouseWheel>", ...)` 是全局绑定，
会覆盖/叠加到所有 widget，包括 matplotlib 的图表滚轮缩放。改为
`<Enter>` 绑定 / `<Leave>` 解绑，滚轮只在该面板内生效。

## 新增令牌

| 令牌 | 色值 | 用途 |
|---|---|---|
| `BG_HOVER` | `#222E3D` | 指针悬停（比 `BG_ELEVATED` 再亮一档，否则 hover 看不见） |
| `ACCENT_PRESSED` | `#3AA8DC` | accent 按下态 |
| `ACCENT_DIM` | `#1D4E68` | 选中底纹 / 工具条激活底（accent 的深色同相，不刺眼） |
| `DANGER_DIM` | `#4A2226` | 危险按钮悬停底 |
| `BORDER_SUBTLE` | `#243040` | 卡片内分隔线与按钮描边 |
| `BORDER_FOCUS` | = `ACCENT` | 键盘焦点环 |

字号整体上调一档（正文 9→10、标题 15→17、图表刻度 7→8）：在 2560×1440 / 125% 缩放下
原字号偏小。

## 只有跑起来才暴露的三个 clam 默认值坑

这三处肉眼只会看到"怎么还是一块白的"，看不出是哪个元素，**靠像素采样定位**
（`PIL.ImageGrab` 抓窗口后按色带扫描，直接读 RGB）：

| 现象 | 真因 | 修法 |
|---|---|---|
| 下拉框字段是一块浅灰白 | **`TEntry` 默认 map 里带 `background: (readonly, #dcdad5)`**，而下拉框的输入区正是 readonly 的 TEntry —— 只改 `TCombobox` 不管用 | 覆盖 `TEntry` map 的 readonly `background`/`foreground` |
| 深色字段外仍有一圈浅色"白框" | clam 的 `Combobox` 用 `-lightcolor`/`-darkcolor` 画 1~2px 立体边框，默认取系统浅灰 | 把 `TCombobox` 的 `bordercolor`/`lightcolor`/`darkcolor` 压到 `BORDER_SUBTLE` |
| 复选框是两个小白块 | `indicatorbackground` 默认 `#ffffff` | 设 `indicatorbackground=BG_ELEVATED` 并补状态 map |

实测值（修复前 → 修复后）：下拉框下边框 `(198,194,188)` → `(36,48,64)`；
字段内部本来就是 `#18202B`（深色），**白的是边框不是底**——所以靠肉眼判断会修错地方。

## 另补两处

- 碰撞检测结果弹窗原用 Toplevel 默认位置，在居中窗口里会开到屏幕左上角并越出窗口边界；
  改为按主窗口几何居中，并设 `transient`。
- 键盘可达性：视图菜单加 `Ctrl+1~4` 切页签、`F5` 运行模拟、`F6` 碰撞检测、`F1` 帮助，
  菜单项同步标 `accelerator`。

## 无障碍自查（对照 ui-ux-pro-max 的 pre-delivery checklist）

| 检查项 | 状态 |
|---|---|
| 对比度 ≥ 4.5:1 | 沿用第一轮实测色板（最低 DANGER 5.3:1），新增色仅用于底纹/描边 |
| 键盘焦点可见 | 已补 `focus` 态描边 |
| 悬停反馈 | 所有按钮 / 表格行 / 表头 / 标签页均有 `active` 态 |
| 不靠颜色单独承载语义 | 风险等级有文字等级 + 色点 + 文本状态三路冗余 |
| 空状态不空白 | 四图 + 列表均已覆盖 |
| 图标不用 emoji | 工具条用文字标签（复位/框选缩放/平移/保存 PNG），无 emoji、无位图图标 |
| 最小点击尺寸 | 按钮 padding 竖向 6px、行高 26px |

## 验证

| 项 | 结果 |
|---|---|
| `compileall` | 0 错误 |
| GUI 构造 + 四标签页空状态渲染 | 通过 |
| 模拟 → 四图出图 | 通过 |
| 碰撞检测弹窗 | 通过（深色表格 + 风险行字色） |
| 硬编码颜色残留 | `gui.py` / `visualization.py` / `collision.py` 均为 0 处 |

复现：`python main.py`。

### 截图

第二轮界面截图：`screenshots/UI_redesign_*.png`（4 张，对应四个页签，1920×1298，
用 `PIL.ImageGrab` 按窗口 DPI 换算后抓取——进程不感知 DPI 时 `GetDpiForWindow`
恒返回 96，需用 `shcore.GetScaleFactorForDevice` 取真实缩放再换算物理像素）。

第一轮的 `screenshots/UI_refactor_*.png` 因界面尚带机构署名，已随去品牌化清理一并移除。

### 其他按作者要求的调整

- 标题栏右上角的「项目标识」行（学院名 · 课程名）已按要求移除，标题区只保留
  accent 竖条 + 主标题 + 一行功能副标题；窗口标题、使用说明、关于对话框里的
  学校名一并去掉，关于对话框的版权行改为 GitHub 昵称。
- `LICENSE` 版权署名用 GitHub 昵称 `AureliaRen`，不用真实姓名。
- `generate_report.js` 的截图目录与输出路径改为相对 `__dirname`（可被环境变量覆盖），
  不再写入本机绝对路径。
- 报告生成脚本（`generate_report.js` / `merge_report.py`）与 README 中的机构署名也已去掉，
  只保留项目名称与课程作业性质说明。

## 回滚

重构前完整副本：另存于仓库外的备份目录（41 个文件，含当时的 `gui.py` / `visualization.py` / `collision.py`）。
回滚方式：把该目录下 `gui.py` / `visualization.py` / `collision.py` 覆盖回来，
并删除 `theme.py`。
