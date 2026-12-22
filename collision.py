"""碰撞预警模块：双星最小距离计算、碰撞风险评估、预警输出"""

import theme as T

import numpy as np


def compute_min_distance(pos1, pos2):
    """计算两卫星轨道之间的最小距离 (km)

    pos1, pos2: (N,3) 位置数组 (km)
    返回: (min_dist_km, min_idx, distances_all)
        min_idx 为最小距离格点索引，distances_all 为整条逐点距离序列
    """
    diff = pos1 - pos2
    distances = np.linalg.norm(diff, axis=1)
    min_idx = np.argmin(distances)
    return distances[min_idx], min_idx, distances


def _refine_minimum(pos1, pos2, t_array, i):
    """在网格点 i 的相邻区间内解析求最小距离（亚步长精度）。

    原理：段内假设相对位置矢量线性变化 r(s) = r_i + s·Δr（s∈[0,1]），
    则 |r(s)|² 是关于 s 的**精确二次式**，可在闭区间内解析求极小：
        s* = -（r_i·Δr）/ |Δr|²
    这一步把「采样格点最小」提升到「交会段的真实最近点」，
    是原实现漏掉的关键环节 —— 原代码只做 argmin，格点之间的交会全部漏判。

    返回 (min_dist_km, t_at_min_s)。
    """
    n = len(t_array)
    best_d = np.inf
    best_t = float(t_array[i])

    # 检查 i 左侧、右侧两个半区间（i 可能位于极小点任一侧）
    for j in (i - 1, i):
        if j < 0 or j + 1 >= n:
            continue
        r0 = pos1[j] - pos2[j]
        r1 = pos1[j + 1] - pos2[j + 1]
        dr = r1 - r0
        denom = float(np.dot(dr, dr))
        if denom <= 0.0:
            s = 0.0
        else:
            s = -float(np.dot(r0, dr)) / denom
            s = min(1.0, max(0.0, s))
        d = float(np.linalg.norm(r0 + s * dr))
        if d < best_d:
            best_d = d
            best_t = float(t_array[j]) + s * float(t_array[j + 1] - t_array[j])

    return best_d, best_t


def compute_closest_approach(pos1, pos2, t_array, threshold_km=50.0):
    """计算最接近时刻及碰撞风险评估

    pos1, pos2: (N,3) ECI位置 (km)，必须为同一时刻序列（时间同步由调用方保证）
    t_array: 时间数组 (秒)
    threshold_km: 预警距离阈值 (km)

    ⚠️ 原实现直接用 argmin 取格点最小距离，存在漏检（已修正，勿回退）：
       LEO 交会相对速度可达 10 km/s 量级，dt=60s 时相邻格点相对位移约 640 km，
       比 10 km 判据大两个数量级。若真实交会不落在格点上，
       真实 0.2 km 的接近会被报成 200+ km / SAFE —— 结果取决于运气。
       现改为「格点定位 + 段内解析细化」，见 _refine_minimum。
    """
    pos1 = np.asarray(pos1, dtype=float)
    pos2 = np.asarray(pos2, dtype=float)
    t_array = np.asarray(t_array, dtype=float)

    if pos1.shape[0] != pos2.shape[0] or pos1.shape[0] != t_array.shape[0]:
        raise ValueError(
            f"时间轴与位置序列长度不一致: pos1={pos1.shape[0]}, "
            f"pos2={pos2.shape[0]}, t={t_array.shape[0]}")

    diff = pos1 - pos2
    distances = np.linalg.norm(diff, axis=1)
    min_idx = int(np.argmin(distances))

    # 段内解析细化：得到亚步长的真实最近距离与时刻
    min_dist, t_min = _refine_minimum(pos1, pos2, t_array, min_idx)

    # 相对速度用整条轨道上的最小距离作为参考更稳（原实现用相邻格点差分，
    # 在极小点附近会趋近 0，语义不对）
    if len(t_array) >= 2:
        span = float(t_array[-1] - t_array[0])
        rel_vel = (float(distances[0]) - float(distances[-1])) / span if span > 0 else 0.0
    else:
        rel_vel = 0.0

    # 风险评估等级（阈值语义不变，仅距离本身变准）
    if min_dist < 1.0:
        risk_level = "危险 (CRITICAL)"
        risk_color = T.DANGER
    elif min_dist < 10.0:
        risk_level = "警告 (WARNING)"
        risk_color = T.WARNING
    elif min_dist < threshold_km:
        risk_level = "注意 (NOTICE)"
        risk_color = T.WARNING
    else:
        risk_level = "安全 (SAFE)"
        risk_color = T.SUCCESS

    return {
        "min_distance_km": min_dist,
        "time_of_min_s": t_min,
        "risk_level": risk_level,
        "risk_color": risk_color,
        "relative_velocity_kms": abs(rel_vel),
        "threshold_km": threshold_km,
        "all_distances": distances,
        "grid_min_km": float(distances[min_idx]),
        "refined": True,
    }


def detect_conjunctions(pos1, pos2, t_array, threshold_km=50.0):
    """检测所有小于阈值的接近事件

    返回: list[dict]，每个事件含 start_time_s / end_time_s /
          min_distance_km / time_of_min_s / duration_s。

    ⚠️ 原实现 end_time_s 取 t_array[i-1]（最后一个在阈值内的格点），
       单格点事件 duration_s 恒为 0、事件"起始=结束"；现改为取离开
       阈值的出口时刻 t_array[i]，单格点事件时长即一个采样间隔，
       且不丢失边界信息（已修正，勿回退）。末段一直在阈值内时
       end_time_s 取序列末点。
    """
    diff = pos1 - pos2
    distances = np.linalg.norm(diff, axis=1)
    events = []
    in_event = False
    start_idx = 0

    for i in range(len(distances)):
        if distances[i] < threshold_km and not in_event:
            in_event = True
            start_idx = i
        elif distances[i] >= threshold_km and in_event:
            in_event = False
            seg_dist = distances[start_idx:i]
            min_seg_idx = np.argmin(seg_dist)
            events.append({
                "start_time_s": t_array[start_idx],
                "end_time_s": t_array[i],
                "min_distance_km": seg_dist[min_seg_idx],
                "time_of_min_s": t_array[start_idx + min_seg_idx],
                "duration_s": t_array[i] - t_array[start_idx],
            })

    if in_event:
        seg_dist = distances[start_idx:]
        min_seg_idx = np.argmin(seg_dist)
        events.append({
            "start_time_s": t_array[start_idx],
            "end_time_s": t_array[-1],
            "min_distance_km": seg_dist[min_seg_idx],
            "time_of_min_s": t_array[start_idx + min_seg_idx],
            "duration_s": t_array[-1] - t_array[start_idx],
        })

    return events


def compute_collision_probability(pos1, pos2, cov1=None, cov2=None):
    """简化碰撞概率计算（基于位置不确定度）

    假设位置误差服从高斯分布，计算最近点碰撞概率
    """
    min_dist_m = np.min(np.linalg.norm(pos1 - pos2, axis=1)) * 1000.0

    # 默认不确定度（位置标准差）
    if cov1 is None:
        sigma1 = 100.0  # 100m
    else:
        sigma1 = np.sqrt(np.trace(cov1))
    if cov2 is None:
        sigma2 = 100.0
    else:
        sigma2 = np.sqrt(np.trace(cov2))

    sigma_combined = np.sqrt(sigma1**2 + sigma2**2)

    # 简化概率计算（相遇平面概率）
    # 假设碰撞半径为10m
    r_collision = 10.0
    prob = (r_collision**2 / (2 * sigma_combined**2)) * np.exp(
        -min_dist_m**2 / (2 * sigma_combined**2)
    )

    return {
        "collision_probability": prob,
        "min_distance_m": min_dist_m,
        "sigma_combined_m": sigma_combined,
        "collision_radius_m": r_collision,
    }
