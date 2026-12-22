"""可视化模块：2D/3D轨道图、地面轨迹、动画功能"""

import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from mpl_toolkits.mplot3d import Axes3D
from matplotlib.patches import FancyArrowPatch
from mpl_toolkits.mplot3d import proj3d


import theme as T

# 只在本模块内保证负号与中文可显示；字体族由 gui._apply_mpl_theme 统一设定，
# 此处不再覆盖 font.sans-serif，避免两处 rcParams 互相打架。
plt.rcParams["axes.unicode_minus"] = False


class OrbitVisualizer:
    """轨道可视化器"""

    def __init__(self):
        self.colors = plt.cm.tab10.colors

    def plot_2d_orbit(self, ax, positions_list, labels=None, colors=None, view="XY"):
        """绘制2D轨道投影

        ax: matplotlib axes
        positions_list: [(N,3), ...] 各卫星位置数组(km)
        view: "XY", "XZ", or "YZ"
        """
        view_map = {"XY": (0, 1), "XZ": (0, 2), "YZ": (1, 2)}
        idx_x, idx_y = view_map[view]

        axis_labels = {
            "XY": ("X (km)", "Y (km)"),
            "XZ": ("X (km)", "Z (km)"),
            "YZ": ("Y (km)", "Z (km)"),
        }
        xlabel, ylabel = axis_labels[view]

        for i, positions in enumerate(positions_list):
            color = colors[i] if colors else self.colors[i % len(self.colors)]
            label = labels[i] if labels else f"Satellite {i+1}"

            ax.plot(positions[:, idx_x], positions[:, idx_y],
                    color=color, linewidth=1.2, label=label)

            # 标记起点
            ax.scatter(positions[0, idx_x], positions[0, idx_y],
                       color=color, marker="o", s=40, zorder=5, edgecolors="white", linewidth=0.5)

        # 绘制地球圆
        earth = plt.Circle((0, 0), 6378.137, color=T.ACCENT, alpha=0.22, zorder=0)
        ax.add_patch(earth)

        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_aspect("equal")
        ax.grid(True, color=T.BG_OUTLINE, alpha=0.4, linewidth=0.5)
        if labels:
            ax.legend(loc="upper right", fontsize=T.FONT_SIZE_CHART_LABEL)

    def plot_3d_orbit(self, ax, positions_list, labels=None, colors=None, draw_earth=True):
        """绘制3D轨道图"""
        for i, positions in enumerate(positions_list):
            color = colors[i] if colors else self.colors[i % len(self.colors)]
            label = labels[i] if labels else f"Satellite {i+1}"

            ax.plot(positions[:, 0], positions[:, 1], positions[:, 2],
                    color=color, linewidth=1.2, label=label)
            ax.scatter(positions[0, 0], positions[0, 1], positions[0, 2],
                       color=color, marker="o", s=40, zorder=5)

        if draw_earth:
            self._draw_earth_sphere(ax)

        # 等比例缩放
        # ⚠️ 原实现取 ax.get_xlim() 做参照，但 3D autoscale 在 draw 时才 apply，
        #    此时拿到的还是上一次的范围（首帧甚至是默认 0.05 安培级）；
        #    更关键的是：三个 set_*lim 相等**并不等于视觉等比例**，
        #    mplot3d 的盒子形状由 set_box_aspect 控制，默认 [1.19,1.19,0.893]
        #    会把 51.6° 倾角画成别的角度。
        #    现改为直接用数据算范围，并显式设 set_box_aspect((1,1,1))。
        allp = np.concatenate([np.asarray(p, dtype=float) for p in positions_list], axis=0)
        m = float(np.max(np.abs(allp))) if allp.size else 7000.0
        m = max(m, 6378.137) * 1.05
        ax.set_xlim(-m, m)
        ax.set_ylim(-m, m)
        ax.set_zlim(-m, m)
        ax.set_box_aspect((1, 1, 1))

        ax.set_xlabel("X (km)")
        ax.set_ylabel("Y (km)")
        ax.set_zlabel("Z (km)")
        if labels:
            ax.legend(loc="upper right", fontsize=T.FONT_SIZE_CHART_LABEL,
                      framealpha=0.92, facecolor=T.BG_CARD,
                      edgecolor=T.BG_OUTLINE, labelcolor=T.FG_PRIMARY)

    def _draw_earth_sphere(self, ax):
        """在3D坐标系中绘制地球球体"""
        u = np.linspace(0, 2 * np.pi, 60)
        v = np.linspace(0, np.pi, 30)
        Re = 6378.137
        x = Re * np.outer(np.cos(u), np.sin(v))
        y = Re * np.outer(np.sin(u), np.sin(v))
        z = Re * np.outer(np.ones_like(u), np.cos(v))
        ax.plot_surface(x, y, z, color=T.ACCENT, alpha=0.28, linewidth=0, antialiased=True, shade=True)

    def plot_ground_track(self, ax, lats, lons, label=None, color=None):
        """绘制地面轨迹 (经纬度)

        经度环绕处理说明（原实现在此处确有缺陷）：
        旧代码先用累积偏移把经度拉成单调序列，随后又做 ((lon+180)%360)-180 折回，
        这一步恰好把刚修好的连续性重新打断；结果轨迹在 ±180 处不是断开，
        而是被一条横贯全图的直线连起来。
        正确做法：保留展开后的单调经度用于定位跨越点，在跨越处插入 NaN 断开折线。
        """
        color = color or T.series_color(0)

        lats = np.asarray(lats, dtype=float)
        lons = np.asarray(lons, dtype=float)
        if lons.size < 2:
            return

        # 1) 展开成单调经度
        lon_unwrap = lons.copy()
        for i in range(1, lon_unwrap.size):
            diff = lon_unwrap[i] - lon_unwrap[i - 1]
            if diff > 180:
                lon_unwrap[i:] -= 360
            elif diff < -180:
                lon_unwrap[i:] += 360

        # 2) 找出跨越 ±180 的相邻点对
        wrap_idx = np.where(np.abs(np.diff(lons)) > 180)[0]

        # 3) 折回显示区间，并在跨越处插入 NaN 断点
        lon_plot = ((lon_unwrap + 180.0) % 360.0) - 180.0
        lat_plot = lats.copy()
        if wrap_idx.size:
            ins = wrap_idx + 1
            lon_plot = np.insert(lon_plot, ins, np.nan)
            lat_plot = np.insert(lat_plot, ins, np.nan)

        ax.plot(lon_plot, lat_plot, color=color, linewidth=1.3,
                label=label, solid_capstyle="round")
        ax.scatter(lons[0], lats[0], color=color, marker="o", s=32, zorder=5,
                   edgecolors=T.FG_PRIMARY, linewidths=0.5)
        ax.scatter(lons[-1], lats[-1], color=color, marker="s", s=32, zorder=5,
                   edgecolors=T.FG_PRIMARY, linewidths=0.5)

        ax.set_xlim(-180, 180)
        ax.set_ylim(-90, 90)
        ax.set_xticks(np.arange(-180, 181, 60))
        ax.set_yticks(np.arange(-90, 91, 30))
        ax.set_xlabel("经度 (°)", color=T.FG_SECONDARY)
        ax.set_ylabel("纬度 (°)", color=T.FG_SECONDARY)
        ax.grid(True, color=T.BG_OUTLINE, alpha=0.4, linewidth=0.5)

        # 绘制简化海岸线
        self._draw_coastline(ax)

    def _draw_coastline(self, ax):
        """绘制简化的大陆轮廓示意"""
        ax.axhline(y=0, color=T.BG_OUTLINE, alpha=0.6, linestyle="--", linewidth=0.6)
        ax.axvline(x=0, color=T.BG_OUTLINE, alpha=0.6, linestyle="--", linewidth=0.6)

    def plot_distance_over_time(self, ax, t_array_minutes, distances_km, threshold_km=None):
        """绘制两星距离随时间变化"""
        ax.plot(t_array_minutes, distances_km, color=T.WARNING, linewidth=1.3)
        if threshold_km:
            ax.axhline(y=threshold_km, color=T.DANGER, linestyle="--", alpha=0.7,
                       label=f"Threshold={threshold_km}km")
        ax.fill_between(t_array_minutes, 0, distances_km, alpha=0.10, color=T.WARNING)
        ax.set_xlabel("Time (minutes)")
        ax.set_ylabel("Distance (km)")
        ax.set_title("Inter-satellite Distance")
        ax.grid(True, color=T.BG_OUTLINE, alpha=0.4, linewidth=0.5)
        if threshold_km:
            ax.legend(fontsize=T.FONT_SIZE_CHART_LABEL, framealpha=0.92, facecolor=T.BG_CARD, edgecolor=T.BG_OUTLINE, labelcolor=T.FG_PRIMARY)

    def create_animation(self, positions_list, labels=None, colors=None,
                          interval=50, figsize=(10, 8)):
        """创建轨道动画"""
        fig = plt.figure(figsize=figsize)
        ax = fig.add_subplot(111, projection="3d")

        n_sats = len(positions_list)
        n_frames = min(len(p) for p in positions_list)

        lines = []
        points = []
        trails = []
        trail_length = 50

        for i in range(n_sats):
            color = colors[i] if colors else self.colors[i % len(self.colors)]
            label = labels[i] if labels else f"Sat {i+1}"

            line, = ax.plot([], [], [], color=color, alpha=0.3, linewidth=0.8)
            trail, = ax.plot([], [], [], color=color, alpha=0.6, linewidth=1.5)
            point, = ax.plot([], [], [], "o", color=color, markersize=8)

            lines.append(line)
            points.append(point)
            trails.append(trail)

        self._draw_earth_sphere(ax)

        all_pos = np.concatenate(positions_list, axis=0)
        max_range = np.max(np.abs(all_pos)) * 1.1
        ax.set_xlim(-max_range, max_range)
        ax.set_ylim(-max_range, max_range)
        ax.set_zlim(-max_range, max_range)
        ax.set_xlabel("X (km)")
        ax.set_ylabel("Y (km)")
        ax.set_zlabel("Z (km)")

        def init():
            for line, point, trail in zip(lines, points, trails):
                line.set_data([], [])
                line.set_3d_properties([])
                point.set_data([], [])
                point.set_3d_properties([])
                trail.set_data([], [])
                trail.set_3d_properties([])
            return lines + points + trails

        def update(frame):
            for i, positions in enumerate(positions_list):
                lines[i].set_data(positions[:frame+1, 0], positions[:frame+1, 1])
                lines[i].set_3d_properties(positions[:frame+1, 2])

                t_start = max(0, frame - trail_length)
                trails[i].set_data(positions[t_start:frame+1, 0],
                                    positions[t_start:frame+1, 1])
                trails[i].set_3d_properties(positions[t_start:frame+1, 2])

                points[i].set_data([positions[frame, 0]], [positions[frame, 1]])
                points[i].set_3d_properties([positions[frame, 2]])

            ax.set_title(f"Orbit Animation - Frame {frame+1}/{n_frames}", fontsize=12)
            return lines + points + trails

        anim = FuncAnimation(fig, update, frames=n_frames,
                              init_func=init, interval=interval,
                              blit=True, repeat=True)
        return fig, ax, anim

    def create_summary_figure(self, positions_list, labels, colors,
                                ground_lats=None, ground_lons=None,
                                distance_data=None):
        """创建包含2D/3D/地面轨迹的综合图表"""
        fig = plt.figure(figsize=(16, 12))

        # 3D主视图
        ax3d = fig.add_subplot(2, 3, (1, 4), projection="3d")
        self.plot_3d_orbit(ax3d, positions_list, labels, colors)

        # 2D投影
        views = [("XY", 2), ("XZ", 3), ("YZ", 5)]
        for view, pos in views:
            ax2d = fig.add_subplot(2, 3, pos)
            self.plot_2d_orbit(ax2d, positions_list, labels, colors, view=view)

        # 地面轨迹
        if ground_lats is not None and ground_lons is not None:
            ax_gt = fig.add_subplot(2, 3, 6)
            for i, (lats, lons) in enumerate(zip(ground_lats, ground_lons)):
                c = colors[i] if colors else self.colors[i % len(self.colors)]
                self.plot_ground_track(ax_gt, lats, lons, labels[i] if labels else None, c)

        plt.tight_layout()
        return fig
