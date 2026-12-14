"""地理计算：Haversine 距离与经纬度校验。

分层位置：纯计算模块，被 api/checkins 调用；不依赖 Flask，也不碰数据库。
依赖方向：只依赖标准库 math。
关键约定：
- 函数签名固定为 (lat1, lng1, lat2, lng2)，**纬度在前**；写反是最常见的坑，
  所以在函数名与参数名上反复强调，测试也专门盯这一点。
- 返回整数米，与库表 distance_m / radius_m 的字段类型一致。
"""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6371000.0


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """两点球面距离（米），纬度在前；四舍五入到整数米。"""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * EARTH_RADIUS_M * math.asin(math.sqrt(a)))


def valid_lat(value: float) -> bool:
    """纬度必须在 [-90, 90]。"""
    return -90 <= value <= 90


def valid_lng(value: float) -> bool:
    """经度必须在 [-180, 180]。"""
    return -180 <= value <= 180
