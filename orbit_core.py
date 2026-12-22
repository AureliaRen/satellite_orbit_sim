"""轨道计算引擎：开普勒方程、轨道要素转换、数值积分、摄动力模型"""

import numpy as np
from scipy.integrate import solve_ivp
from utils import MU_EARTH, R_EARTH, J2, OMEGA_EARTH, solve_kepler, ecef_to_geodetic


def coe_to_rv(coe, mu=MU_EARTH):
    """轨道六根数 → ECI位置(m)和速度(m/s)矢量

    coe: dict with keys [a(km), e, i(deg), raan(deg), argp(deg), nu(deg)]
    返回: r_eci(3,), v_eci(3,)
    """
    a = coe["a"] * 1000.0  # km → m
    e = coe["e"]
    i_rad = np.radians(coe["i"])
    raan_rad = np.radians(coe["raan"])
    argp_rad = np.radians(coe["argp"])
    nu_rad = np.radians(coe["nu"])

    p = a * (1 - e**2)
    r_mag = p / (1 + e * np.cos(nu_rad))

    # 轨道平面内位置和速度
    r_pqw = np.array([r_mag * np.cos(nu_rad), r_mag * np.sin(nu_rad), 0.0])
    v_pqw = np.array([
        -np.sqrt(mu / p) * np.sin(nu_rad),
        np.sqrt(mu / p) * (e + np.cos(nu_rad)),
        0.0
    ])

    # 旋转矩阵：PQW → ECI (3-1-3序列)
    c_raan, s_raan = np.cos(raan_rad), np.sin(raan_rad)
    c_i, s_i = np.cos(i_rad), np.sin(i_rad)
    c_ap, s_ap = np.cos(argp_rad), np.sin(argp_rad)

    R11 = c_raan * c_ap - s_raan * s_ap * c_i
    R12 = -c_raan * s_ap - s_raan * c_ap * c_i
    R13 = s_raan * s_i
    R21 = s_raan * c_ap + c_raan * s_ap * c_i
    R22 = -s_raan * s_ap + c_raan * c_ap * c_i
    R23 = -c_raan * s_i
    R31 = s_ap * s_i
    R32 = c_ap * s_i
    R33 = c_i

    R = np.array([
        [R11, R12, R13],
        [R21, R22, R23],
        [R31, R32, R33]
    ])

    r_eci = R @ r_pqw
    v_eci = R @ v_pqw
    return r_eci, v_eci


def rv_to_coe(r, v, mu=MU_EARTH):
    """ECI位置速度矢量 → 轨道六根数"""
    r_norm = np.linalg.norm(r)
    v_norm = np.linalg.norm(v)

    h = np.cross(r, v)
    h_norm = np.linalg.norm(h)

    k = np.array([0, 0, 1])
    n = np.cross(k, h)
    n_norm = np.linalg.norm(n)

    e_vec = ((v_norm**2 - mu / r_norm) * r - np.dot(r, v) * v) / mu
    e = np.linalg.norm(e_vec)

    # 半长轴
    xi = v_norm**2 / 2 - mu / r_norm
    if abs(xi) < 1e-12:
        a = np.inf
    else:
        a = -mu / (2 * xi)

    # 倾角
    i = np.degrees(np.arccos(np.clip(h[2] / h_norm, -1, 1)))

    # 升交点赤经
    if n_norm < 1e-12:
        raan = 0.0
    else:
        raan = np.degrees(np.arccos(np.clip(n[0] / n_norm, -1, 1)))
        if n[1] < 0:
            raan = 360 - raan

    # 近地点幅角
    if e < 1e-12:
        argp = 0.0
    elif n_norm < 1e-12:
        argp = np.degrees(np.arctan2(e_vec[1], e_vec[0])) % 360
    else:
        cos_ap = np.dot(n, e_vec) / (n_norm * e)
        argp = np.degrees(np.arccos(np.clip(cos_ap, -1, 1)))
        if e_vec[2] < 0:
            argp = 360 - argp

    # 真近点角
    if e < 1e-12:
        # 圆轨道退化情形：偏心率矢量无定义，改用「纬度幅角」u = argp + nu。
        # 约定 argp=0，则 nu 等于从升交点量起的幅角。
        # ⚠️ 原实现用 arccos([1,0,0]·r̂) 直接取 X 分量夹角，
        #    丢失象限且与轨道面无关，往返误差可达上万公里（已修正）。
        if n_norm < 1e-12:
            # 赤道圆轨道：升交点也无定义，用惯性系 X 轴为基准
            base = np.array([1.0, 0.0, 0.0])
            normal = k
        else:
            base = n / n_norm
            normal = h / h_norm
        r_hat = r / r_norm
        cos_u = np.clip(np.dot(base, r_hat), -1, 1)
        u = np.degrees(np.arccos(cos_u))
        # 用轨道法向定象限：r 在 base×normal 方向上的分量为正时 u 在 0~180°
        if np.dot(np.cross(base, r_hat), normal) < 0:
            u = 360 - u
        nu = u
    else:
        cos_nu = np.dot(e_vec, r) / (e * r_norm)
        nu = np.degrees(np.arccos(np.clip(cos_nu, -1, 1)))
        if np.dot(r, v) < 0:
            nu = 360 - nu

    return {
        "a": a / 1000.0 if np.isfinite(a) else 1e9,
        "e": e,
        "i": i,
        "raan": raan,
        "argp": argp,
        "nu": nu,
    }


def kepler_propagate(coe, t_array_seconds, mu=MU_EARTH):
    """开普勒轨道传播（二体问题解析解），返回每个时刻的ECI位置

    返回: positions_km (N,3), velocities (N,3)
    """
    a = coe["a"] * 1000.0
    e = coe["e"]
    n = np.sqrt(mu / a**3)  # 平均角速度

    # 初始真近点角 → 初始偏近点角
    nu0 = np.radians(coe["nu"])
    E0 = 2 * np.arctan(np.sqrt((1 - e) / (1 + e)) * np.tan(nu0 / 2))
    M0 = E0 - e * np.sin(E0)

    # 初始位置速度
    r0, v0 = coe_to_rv(coe, mu)

    positions = []
    velocities = []

    for t in t_array_seconds:
        if abs(t) < 1e-12:
            positions.append(r0 / 1000.0)
            velocities.append(v0 / 1000.0)
            continue

        M = M0 + n * t
        E = solve_kepler(M % (2 * np.pi), e)
        nu = 2 * np.arctan2(
            np.sqrt(1 + e) * np.sin(E / 2),
            np.sqrt(1 - e) * np.cos(E / 2)
        )

        coe_t = coe.copy()
        coe_t["nu"] = np.degrees(nu)
        r_t, v_t = coe_to_rv(coe_t, mu)
        positions.append(r_t / 1000.0)
        velocities.append(v_t / 1000.0)

    return (np.array(positions), np.array(velocities))


def j2_acceleration(r_eci, mu=MU_EARTH, j2=J2, re=R_EARTH):
    """计算J2摄动加速度 (m/s^2)"""
    r_norm = np.linalg.norm(r_eci)
    x, y, z = r_eci
    factor = -1.5 * j2 * (mu / r_norm**2) * (re / r_norm)**2

    ax = factor * x / r_norm * (1 - 5 * (z / r_norm)**2)
    ay = factor * y / r_norm * (1 - 5 * (z / r_norm)**2)
    az = factor * z / r_norm * (3 - 5 * (z / r_norm)**2)
    return np.array([ax, ay, az])


def drag_acceleration(r_eci, v_eci, cd=2.2, area=10.0, mass=1000.0, rho=1e-13):
    """计算简化大气阻力加速度 (m/s^2)

    cd: 阻力系数 (典型值 2.0-2.5)
    area: 迎风面积 (m^2)
    mass: 卫星质量 (kg)
    rho: 大气密度 (kg/m^3) - 需要根据高度计算
    """
    v_rel = v_eci - np.cross(np.array([0, 0, OMEGA_EARTH]), r_eci)
    v_rel_norm = np.linalg.norm(v_rel)
    if v_rel_norm < 1e-12:
        return np.zeros(3)
    a_drag = -0.5 * rho * cd * (area / mass) * v_rel_norm * v_rel
    return a_drag


def atmospheric_density_exponential(altitude_m):
    """简化指数大气密度模型（层间连续）

    ⚠️ 原实现直接用表列 rho0 从各自层底重新起算，相邻层在边界处密度
       突跳最高 7725 倍（200 km 边界实测 3.24e-14 → 2.50e-10）。
       阻力加速度 ∝ ρ，卫星穿越层边界时阻力突跳会造成自适应积分步长
       骤缩甚至求解失败。现按「上一层衰减到边界的值作为本层起点」
       重建参考密度表，保证层间连续（0 km 处仍为标准海平面 1.225）。
    """
    # 参考高度和密度 (m, kg/m^3)
    h0 = np.array([0, 100000, 200000, 300000, 500000, 800000, 1000000])
    rho0 = np.array([1.225, 5.6e-7, 2.5e-10, 2.5e-11, 5.2e-13, 1.9e-14, 4.0e-15])
    H = np.array([7200, 6000, 25000, 35000, 45000, 60000, 70000])

    # 层间连续化：每层起点密度 = 上一层衰减到该层底部边界时的值
    rho_ref = rho0.copy()
    for i in range(1, len(h0)):
        rho_ref[i] = rho_ref[i - 1] * np.exp(-(h0[i] - h0[i - 1]) / H[i - 1])

    alt = np.clip(altitude_m, 0, 990000)
    idx = np.searchsorted(h0, alt, side="right") - 1
    idx = np.clip(idx, 0, len(h0) - 2)

    return rho_ref[idx] * np.exp(-(alt - h0[idx]) / H[idx])


def derivatives_perturbed(t, state, mu=MU_EARTH, j2_on=True, drag_on=False,
                           cd=2.2, area=10.0, mass=1000.0):
    """含摄动的轨道动力学微分方程（用于数值积分）"""
    r = state[:3]
    v = state[3:6]
    r_norm = np.linalg.norm(r)

    a_gravity = -mu * r / r_norm**3
    a_total = a_gravity.copy()

    if j2_on:
        a_total += j2_acceleration(r, mu, J2, R_EARTH)

    if drag_on:
        alt = r_norm - R_EARTH
        rho = atmospheric_density_exponential(alt)
        a_total += drag_acceleration(r, v, cd, area, mass, rho)

    return np.concatenate([v, a_total])


def propagate_numerical(coe, t_span, dt=60.0, method="RK45", j2_on=True, drag_on=False):
    """数值轨道传播（包含J2摄动和大气阻力）

    t_span: (t0, tf) in seconds
    dt: 输出时间步长 (秒)
    返回: t_array, positions_km (N,3), velocities (N,3)

    ⚠️ 原实现的 t_eval = np.arange(t0, tf+dt, dt) 在 tf 不被 dt 整除时会多出
       一个 > tf 的末点（例如 hours=0.03/dt=60 → 末点 120 > tf=108），
       solve_ivp 直接抛 ValueError。GUI 只做 float() 不校验整除，
       用户填「1 小时 / 7 秒」就会看到无法理解的报错。此处改为先构造
       不超过 tf 的序列，并保证端点 tf 一定被采样到。
    """
    r0, v0 = coe_to_rv(coe, MU_EARTH)
    state0 = np.concatenate([r0, v0])

    t0, tf = float(t_span[0]), float(t_span[1])
    if dt <= 0:
        raise ValueError(f"dt 必须为正数，收到 {dt}")
    if tf <= t0:
        raise ValueError(f"t_span 必须满足 tf > t0，收到 ({t0}, {tf})")

    t_eval = np.arange(t0, tf + 1e-9, dt)
    t_eval = t_eval[t_eval <= tf]
    # 端点补齐：末点若未落在 tf 上，追加 tf，保证覆盖整个区间
    if t_eval.size == 0 or t_eval[-1] < tf - 1e-9:
        t_eval = np.append(t_eval, tf)

    sol = solve_ivp(
        lambda t, y: derivatives_perturbed(t, y, MU_EARTH, j2_on, drag_on),
        [t0, tf], state0,
        t_eval=t_eval,
        method=method,
        rtol=1e-9, atol=1e-9,
        max_step=min(300.0, tf - t0)
    )

    pos = sol.y[:3, :].T / 1000.0  # km
    vel = sol.y[3:6, :].T / 1000.0  # km/s
    return sol.t, pos, vel


def compute_ground_track(positions_km, t_array, gmst0):
    """计算地面轨迹（经度、纬度）

    positions_km: (N,3) ECI位置 (km)
    t_array: 时间数组 (秒)
    gmst0: 初始格林尼治恒星时 (弧度)

    ⚠️ 原实现按 len(positions) 循环却用 t_array[i] 取时刻，
       当数值传播返回的点数与调用方自建的 t_array 不一致时会抛
       IndexError（外层 except 再把它变成「模拟过程中发生错误」，
       用户看不出真正原因）。此处显式校验并给出可读错误。
    """
    positions_km = np.asarray(positions_km, dtype=float)
    t_array = np.asarray(t_array, dtype=float)

    n_pos = positions_km.shape[0]
    if t_array.shape[0] != n_pos:
        raise ValueError(
            f"时间轴长度({t_array.shape[0]})与位置序列长度({n_pos})不一致；"
            f"请用 propagate_numerical 返回的 sol.t 作为时间轴")

    lats, lons = [], []
    for i, r_km in enumerate(positions_km):
        r_m = r_km * 1000.0
        gmst = gmst0 + OMEGA_EARTH * t_array[i]
        r_ecef = np.array([
            r_m[0] * np.cos(gmst) + r_m[1] * np.sin(gmst),
            -r_m[0] * np.sin(gmst) + r_m[1] * np.cos(gmst),
            r_m[2]
        ])
        lat, lon, _ = ecef_to_geodetic_local(r_ecef)
        lats.append(lat)
        lons.append(lon)
    return np.array(lats), np.array(lons)


def ecef_to_geodetic_local(r_ecef):
    """ECEF → 地理经纬度+高度（统一委托 utils.ecef_to_geodetic）

    历史上有两份拷贝，曾出现一份修了极区退化、另一份没修的漂移；
    现统一为单一实现，仅保留本别名以兼容既有调用方。
    """
    return ecef_to_geodetic(r_ecef)
