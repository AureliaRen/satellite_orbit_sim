"""验收测试：核对审查报告里的 8 条致命问题是否已修。

用法：python verify_fixes.py
"""
import sys
import os
import math
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import utils
import orbit_core
import collision

FAIL = []
PASS = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (("  " + detail) if detail else ""))


print("=" * 70)
print("1.1  compute_gmst 恒星时")
print("=" * 70)
v = math.degrees(utils.compute_gmst(2451545.0))
check("J2000 = 280.46061837°", abs(v - 280.46061837) < 1e-6, f"got {v:.6f}")

v0 = math.degrees(utils.compute_gmst(2451545.0))
v1 = math.degrees(utils.compute_gmst(2451546.0))
# GMST 是 0~360° 的模量，跨日后环绕属正常；改用「24h 内单调推进量」校验：
# 取 1 小时增量 × 24，避免模运算抹掉整圈
h0 = math.degrees(utils.compute_gmst(2451545.0)) % 360
h1 = math.degrees(utils.compute_gmst(2451545.0 + 1/24.0)) % 360
step = (h1 - h0) % 360
check("每小时推进 ≈ 15.04°（恒星时）", abs(step - 15.0410686) < 1e-3, f"got {step:.6f}")

worst = 0.0
for h in range(0, 24, 3):
    jd = 2451545.0 + h / 24.0
    code = math.degrees(utils.compute_gmst(jd)) % 360
    std = (280.46061837 + 360.98564736629 * (h / 24.0)) % 360
    worst = max(worst, abs((code - std + 180) % 360 - 180))
check("全天 24h 与标准一致", worst < 1e-5, f"最大误差 {worst:.2e}°")


print("=" * 70)
print("1.2  碰撞预警亚步长细化")
print("=" * 70)
a = 7000.0
w = math.sqrt(398600.4418 / a ** 3)

def circ_i0(t):
    th = w * t
    return np.stack([a * np.cos(th), a * np.sin(th), 0 * t], axis=1)

def circ_i90_off(t, off):
    th = w * t
    p = np.stack([a * np.cos(th), 0 * t, a * np.sin(th)], axis=1)
    p[:, 0] += off
    return p

t = np.arange(0, 3600 + 60, 60.0)
p1 = circ_i0(t)

# 交会时刻 t≈1000s 不落格点；真实最近距离 = offset
for off in (0.2, 0.5, 1.0, 5.0):
    p2 = circ_i90_off(t, off)
    r = collision.compute_closest_approach(p1, p2, t, threshold_km=50.0)
    got = r["min_distance_km"]
    grid = r["grid_min_km"]
    # 允许很小误差：段内线性化 + 轨道曲率
    ok = abs(got - off) < max(0.15, off * 0.35)
    check(f"真实 {off} km 报出 {got:.3f} km（格点 {grid:.1f}）", ok)
    if off < 1.0:
        check(f"  → 风险等级应为 CRITICAL", "CRITICAL" in r["risk_level"],
              r["risk_level"])


print("=" * 70)
print("1.5  propagate_numerical tf 不整除 dt")
print("=" * 70)
for hours, dt in ((0.03, 60), (1, 7)):
    try:
        coe_t = {"a": 7000.0, "e": 0.0, "i": 0.0, "raan": 0.0, "argp": 0.0, "nu": 0.0}
        t_out, pos_out, vel_out = orbit_core.propagate_numerical(coe_t, (0.0, hours * 3600), dt, j2_on=False)
        ok = True
        detail = f"{len(t_out)} 点, 末点 {t_out[-1]:.1f}s"
    except Exception as e:
        ok = False
        detail = f"{type(e).__name__}: {e}"
    check(f"hours={hours} dt={dt} 不抛异常", ok, detail)


print("=" * 70)
print("1.8  极区 ECI→大地坐标")
print("=" * 70)
lat, lon, h = utils.ecef_to_geodetic(np.array([0.0, 0.0, 6778137.0]))
check("极点纬度不超 90°", abs(lat) <= 90.0, f"lat={lat:.2f}")
check("极点高度不为负地心", h > 0, f"h={h:.1f}")
lat2, _, h2 = utils.ecef_to_geodetic(np.array([0.0, 0.0, -6778137.0]))
check("南极纬度 = -90", abs(lat2 + 90) < 1e-6, f"lat={lat2:.2f}")


print("=" * 70)
print("2.x  解析 vs 数值 24h 一致性")
print("=" * 70)
coe = {"a": 7000.0, "e": 0.001, "i": 51.6, "raan": 0.0, "argp": 0.0, "nu": 0.0}
pos_a, vel_a = orbit_core.coe_to_rv(coe)
t_num, pos_num, vel_num = orbit_core.propagate_numerical(coe, (0.0, 86400.0), 60.0, j2_on=False)
pos_k, _ = orbit_core.kepler_propagate(coe, t_num)
err = np.max(np.linalg.norm(pos_k - pos_num, axis=1))
check("解析 vs 数值 24h < 1 km", err < 1.0, f"最大偏差 {err:.4f} km")


print("=" * 70)
print("2.4  coe_to_rv ↔ rv_to_coe 往返")
print("=" * 70)
for label, c in [
    ("圆轨 e=0", {"a": 7000.0, "e": 0.0, "i": 30.0, "raan": 45.0, "argp": 0.0, "nu": 0.0}),
    ("椭圆 e=0.01", {"a": 7000.0, "e": 0.01, "i": 51.6, "raan": 120.0, "argp": 60.0, "nu": 30.0}),
]:
    p, v = orbit_core.coe_to_rv(c)
    back = orbit_core.rv_to_coe(p, v)
    p2, v2 = orbit_core.coe_to_rv(back)
    d = np.linalg.norm(p - p2)
    check(f"{label} 往返位置差 < 1 km", d < 1.0, f"偏差 {d:.4f} km")


print("=" * 70)
print("2.1b TLE 平近点角 → 真近点角换算")
print("=" * 70)
L1 = '1 25544U 98067A   24001.00000000  .00016717  00000+0  10270-3 0  9993'
L2 = '2 25544  51.6400 208.9163 0006317  69.9862  25.2906 15.72125391563537'
coe_iss = utils.parse_tle(L1, L2, 'ISS')
check("近圆 TLE (e=0.0006) nu ≈ M0", abs(coe_iss["nu"] - 25.2906) < 0.1,
      f"nu={coe_iss['nu']:.4f}")

# Molniya：同布局换 e=0.74 / argp=270 / n=2.0066（字段等宽替换，保证列位不变）
l2m = list(L2)
l2m[26:33] = '7400000'
l2m[34:42] = '270.0000'
l2m[52:63] = ' 2.0066458'
coe_mol = utils.parse_tle(L1, "".join(l2m), 'MOLNIYA')
check("Molniya e=0.74 时 nu 显著偏离 M0", abs(coe_mol["nu"] - 25.2906) > 5.0,
      f"nu={coe_mol['nu']:.4f}")
check("Molniya 半长轴 ≈ 26562 km", abs(coe_mol["a"] - 26562) < 200,
      f"a={coe_mol['a']:.1f}")

# 换算一致性：与 solve_kepler 手工换算一致
E_chk = utils.solve_kepler(math.radians(25.2906), coe_mol["e"])
nu_chk = math.degrees(2 * math.atan2(
    math.sqrt(1 + coe_mol["e"]) * math.sin(E_chk / 2),
    math.sqrt(1 - coe_mol["e"]) * math.cos(E_chk / 2))) % 360
check("nu 与 solve_kepler 手工换算一致", abs(coe_mol["nu"] - nu_chk) < 1e-9,
      f"diff={abs(coe_mol['nu'] - nu_chk):.2e}")

# 行尾空格被 strip 掉的短行（<69 列）不再抛错
try:
    coe_s = utils.parse_tle(L1, L2[:60], 'SHORT')
    ok, detail = coe_s["a"] > 6000, f"a={coe_s['a']:.1f}"
except Exception as e:
    ok, detail = False, f"{type(e).__name__}: {e}"
check("截断 TLE 行（<69 列）可解析", ok, detail)


print("=" * 70)
print("2.3  大气密度层边界连续性")
print("=" * 70)
for h_b in (100000, 200000, 300000, 500000, 800000):
    below = float(orbit_core.atmospheric_density_exponential(h_b - 1.0))
    above = float(orbit_core.atmospheric_density_exponential(h_b))
    ratio = above / below
    check(f"{h_b // 1000} km 边界密度连续（比值≈1）", 0.8 < ratio < 1.25,
          f"ratio={ratio:.5f}")
rho0 = float(orbit_core.atmospheric_density_exponential(0.0))
check("海平面密度 = 1.225 kg/m^3", abs(rho0 - 1.225) < 1e-9, f"rho={rho0}")


print("=" * 70)
print("2.8  detect_conjunctions 事件边界")
print("=" * 70)
# 距离序列 [100,10,100,5,100]，阈值 50 → 两个单格点事件
pos_a = np.zeros((5, 3))
pos_a[:, 0] = np.array([100.0, 10.0, 100.0, 5.0, 100.0])
pos_b = np.zeros((5, 3))
t5 = np.arange(5) * 60.0
evs = collision.detect_conjunctions(pos_a, pos_b, t5, threshold_km=50.0)
check("检出 2 个事件", len(evs) == 2, f"n={len(evs)}")
check("单格点事件 duration > 0 且 end > start",
      all(e["duration_s"] > 0 and e["end_time_s"] > e["start_time_s"] for e in evs),
      "; ".join(f"[{e['start_time_s']:.0f},{e['end_time_s']:.0f}]" for e in evs))
check("事件最小距离 10 / 5 km",
      abs(evs[0]["min_distance_km"] - 10.0) < 1e-9
      and abs(evs[1]["min_distance_km"] - 5.0) < 1e-9)


print("=" * 70)
print(f"结果：PASS {len(PASS)} / FAIL {len(FAIL)}")
print("=" * 70)
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  - " + f)
sys.exit(1 if FAIL else 0)
