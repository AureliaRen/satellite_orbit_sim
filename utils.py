"""工具函数模块：物理常数、坐标转换、TLE解析、预设轨道参数"""

import numpy as np
from datetime import datetime, timedelta, timezone

# ========== 物理常数 ==========
MU_EARTH = 3.986004418e14          # 地球引力常数 (m^3/s^2)
R_EARTH = 6378137.0                # 地球赤道半径 (m)
J2 = 1.08262668e-3                 # J2摄动系数
OMEGA_EARTH = 7.2921159e-5         # 地球自转角速度 (rad/s)
F_EARTH = 1.0 / 298.257223563      # 地球扁率

# ========== 预设轨道参数 ==========
# 格式: [半长轴a(km), 偏心率e, 倾角i(deg), 升交点赤经Ω(deg), 近地点幅角ω(deg), 真近点角θ(deg)]

ORBIT_PRESETS = {
    "国际空间站 ISS (~400km LEO)": {
        "a": R_EARTH / 1000 + 408, "e": 0.0003, "i": 51.64,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#2196F3", "desc": "国际空间站轨道，约408km高度近圆轨道"
    },
    "天宫空间站 (~390km LEO)": {
        "a": R_EARTH / 1000 + 390, "e": 0.0005, "i": 41.5,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#F44336", "desc": "中国天宫空间站，约390km高度"
    },
    "北斗MEO (~21528km)": {
        "a": 27906.0, "e": 0.002, "i": 55.0,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#FF9800", "desc": "北斗三号MEO卫星，~21528km高度"
    },
    "地球静止轨道 GEO": {
        "a": 42164.0, "e": 0.0001, "i": 0.0,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#4CAF50", "desc": "地球静止轨道，35786km高度，倾角0°"
    },
    "闪电轨道 Molniya": {
        "a": 26562.0, "e": 0.74, "i": 63.4,
        "raan": 0.0, "argp": 270.0, "nu": 0.0,
        "color": "#9C27B0", "desc": "大椭圆轨道，远地点~39300km，临界倾角63.4°"
    },
    "太阳同步轨道 SSO (~800km)": {
        "a": R_EARTH / 1000 + 800, "e": 0.0, "i": 98.6,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#00BCD4", "desc": "太阳同步轨道，倾角~98.6°，适合遥感卫星"
    },
    "星链 Starlink (~550km)": {
        "a": R_EARTH / 1000 + 550, "e": 0.0001, "i": 53.0,
        "raan": 0.0, "argp": 0.0, "nu": 0.0,
        "color": "#607D8B", "desc": "SpaceX星链低轨星座，~550km高度"
    },
}

# ========== 坐标转换函数 ==========

def eci_to_ecef(r_eci, gmst):
    """ECI(地心惯性坐标系) → ECEF(地心地固坐标系)"""
    cos_t, sin_t = np.cos(gmst), np.sin(gmst)
    R = np.array([
        [cos_t,  sin_t, 0],
        [-sin_t, cos_t, 0],
        [0,      0,     1]
    ])
    return R @ r_eci


def ecef_to_geodetic(r_ecef):
    """ECEF坐标 → 地理经纬度+高度 (迭代法)

    ⚠️ 原实现在极区退化：r_xy≈0 时 lat=±90°、cos(lat)=0，
       h=r_xy/cos(lat)-N 变 ±inf，lat_new 随即 nan。
       实测极点上方 400 km 被算成 lat=180°、h=-6378137 km 且不报错。
       现对近极点与近地心显式特判。（orbit_core.ecef_to_geodetic_local
       是同一算法的另一份副本，两处必须保持同步。）
    """
    x, y, z = float(r_ecef[0]), float(r_ecef[1]), float(r_ecef[2])
    r_xy = np.sqrt(x**2 + y**2)
    r_norm = np.sqrt(x**2 + y**2 + z**2)

    # 退化 1：位于自转轴附近
    if r_xy < 1e-9:
        lat = 90.0 if z >= 0 else -90.0
        h = abs(z) - R_EARTH * (1 - F_EARTH)
        return lat, 0.0, h

    # 退化 2：球心附近
    if r_norm < 1e-9:
        return 0.0, 0.0, -R_EARTH

    lon = np.arctan2(y, x)
    lat = np.arctan2(z, r_xy)
    e2 = 2 * F_EARTH - F_EARTH**2
    h = 0.0
    for _ in range(10):
        N = R_EARTH / np.sqrt(1 - e2 * np.sin(lat)**2)
        h = r_xy / np.cos(lat) - N
        lat_new = np.arctan2(z * (N + h), r_xy * (N * (1 - e2) + h))
        if abs(lat_new - lat) < 1e-12:
            lat = lat_new
            break
        lat = lat_new

    lat = float(np.clip(lat, np.radians(-90.0), np.radians(90.0)))

    # 收敛后用最终纬度重算高程（原实现在 break 时用的是旧 lat）
    if abs(abs(lat) - np.pi / 2) < 1e-9:
        h = abs(z) - R_EARTH * (1 - F_EARTH)
    else:
        N = R_EARTH / np.sqrt(1 - e2 * np.sin(lat)**2)
        h = r_xy / np.cos(lat) - N

    return np.degrees(lat), np.degrees(lon), float(h)


def compute_gmst(jd_ut1):
    """计算格林尼治平恒星时 (GMST)，返回弧度。

    采用 IAU 1982 展开式：
        GMST(秒) = 67310.54841
                 + (876600*3600 + 8640184.812866) * Tu
                 + 0.093104 * Tu**2
                 - 6.2e-6   * Tu**3
    其中 Tu 为自 J2000.0 起的儒略世纪数。

    ⚠️ 原实现有两个致命错误（已修正，勿回退）：
      1) 常数项写成 24110.54841，标准值是 67310.54841 —— 差 43200 秒 = 正好 180°；
      2) 一次项漏掉 876600*3600 = 3155760000 秒这一整项。
         该项折算后正是「每恒星日 360.9856°」的日进率；
         漏掉后只剩 8640184.812866 折算出的 0.9856°/天，比正确值慢了 360°/天。
      症状：同一颗星在 UTC 06:00 与 18:00 跑，地面轨迹水平平移约 ±90°，
            正午差 180°，且曲线形状正确、只有经度整体偏移，极难肉眼发现。
    """
    Tu = (jd_ut1 - 2451545.0) / 36525.0
    gmst_sec = (67310.54841
                + 3164400184.812866 * Tu
                + 0.093104 * Tu ** 2
                - 6.2e-6 * Tu ** 3)
    gmst_deg = (gmst_sec % 86400.0) / 86400.0 * 360.0
    return np.radians(gmst_deg)


def datetime_to_jd(dt):
    """datetime → 儒略日 (JD)"""
    a = (14 - dt.month) // 12
    y = dt.year + 4800 - a
    m = dt.month + 12 * a - 3
    jdn = (dt.day
           + (153 * m + 2) // 5
           + 365 * y
           + y // 4 - y // 100 + y // 400
           - 32045)
    frac = (dt.hour - 12 + dt.minute / 60.0
            + dt.second / 3600.0
            + dt.microsecond / 1e6) / 24.0
    return jdn + frac


# ========== 开普勒方程求解 ==========

def solve_kepler(M, e, tol=1e-14, max_iter=100):
    """牛顿迭代法求解开普勒方程 M = E - e*sin(E)，返回偏近点角 E (rad)

    仅接受标量；迭代不收敛时抛 RuntimeError，而不是静默返回错误的 E。
    （原实现位于 orbit_core 且无发散保护；现移到 utils 作为唯一实现，
      orbit_core 自此导入，避免两份拷贝各自漂移。）
    """
    M = float(M)
    e = float(e)
    E = M + 0.85 * e * (1.0 if np.sin(M) > 0 else (-1.0 if np.sin(M) < 0 else 0.0))
    for _ in range(max_iter):
        f = E - e * np.sin(E) - M
        fp = 1.0 - e * np.cos(E)
        if fp == 0.0:                    # 切线水平，兜底防除零
            fp = 1e-15
        dE = -f / fp
        E += dE
        if abs(dE) < tol:
            return E
    raise RuntimeError(f"solve_kepler 未收敛: M={M}, e={e}")


# ========== TLE数据解析 ==========

def parse_tle(line1, line2, name="Unknown"):
    """解析TLE双行轨道根数，返回轨道六根数字典

    1. 行不足 69 列时右侧补空格——行尾空格常被编辑器 strip 掉，
       固定列切片在短行上会切出空串使 float() 抛错。
    2. 平近点角 M0 经开普勒方程换算为真近点角 nu：
       e=0.001 的近圆轨道两者差约 0.1°；Molniya e=0.74 时相差 100°+，
       原实现直接拿 M0 当 nu 用，导入大偏心率 TLE 位置偏差可达 3.5 万 km。
    """
    line1 = line1.ljust(69)
    line2 = line2.ljust(69)
    # 卫星编号
    norad_id = line1[2:7].strip()
    # 倾角 (度)
    inc = float(line2[8:16].strip())
    # 升交点赤经 (度)
    raan = float(line2[17:25].strip())
    # 偏心率 (需要加小数点)
    e = float("0." + line2[26:33].strip())
    # 近地点幅角 (度)
    argp = float(line2[34:42].strip())
    # 平近点角 (度)
    M0 = float(line2[43:51].strip())
    # 平均运动 (圈/天)
    n_rev = float(line2[52:63].strip())
    n_rad = n_rev * 2 * np.pi / 86400.0  # rad/s
    a = (MU_EARTH / n_rad**2) ** (1/3) / 1000.0  # km

    # M0 → E0 → nu：真近点角换算（偏心率越大差得越多）
    M0_rad = np.radians(M0)
    E0 = solve_kepler(M0_rad, e)
    nu = float(np.degrees(
        2 * np.arctan2(np.sqrt(1 + e) * np.sin(E0 / 2),
                       np.sqrt(1 - e) * np.cos(E0 / 2))
    ) % 360.0)

    return {
        "name": name.strip(),
        "norad_id": norad_id,
        "a": a,
        "e": e,
        "i": inc,
        "raan": raan,
        "argp": argp,
        "nu": nu,  # 由平近点角 M0 经开普勒方程换算的真近点角
        "color": "#E91E63",
        "desc": f"TLE导入: {name.strip()} (NORAD {norad_id})"
    }


# ========== 常用轨道计算辅助函数 ==========

def compute_period(a_km):
    """根据半长轴(km)计算轨道周期(秒)"""
    a_m = a_km * 1000.0
    return 2 * np.pi * np.sqrt(a_m**3 / MU_EARTH)


def compute_orbital_velocity(r_m, a_m):
    """计算轨道速度大小 (vis-viva方程)"""
    return np.sqrt(MU_EARTH * (2.0 / r_m - 1.0 / a_m))


def compute_apoapsis_periapsis(a_km, e):
    """计算远地点和近地点高度(km)"""
    a_m = a_km * 1000.0
    rp = a_m * (1 - e) / 1000.0 - R_EARTH / 1000.0   # 近地点高度
    ra = a_m * (1 + e) / 1000.0 - R_EARTH / 1000.0   # 远地点高度
    return rp, ra
