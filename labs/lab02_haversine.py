"""动手实验 02：Haversine 球面距离——为什么经纬度顺序写反会“悄悄算错”。

先猜一猜：
    如果两个点的经纬度都写反（把 lng 当 lat），距离会变成 0、几千公里，还是“看起来像那么回事的几公里”？

怎么跑（项目根目录）：
    uv run python labs/lab02_haversine.py

试着改坏它：
    把 radius 改成 100 或 2000，观察哪些景点允许打卡、哪些返回超出半径。

回到项目：任务三打卡距离校验（可新建 apps/server/app/utils_geo.py，见 docs/02-开发实战指南.md 第 4.3 节）。
"""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000

# 泉州几处典型点位的近似坐标（纬度, 经度）
POINTS = {
    "开元寺": (24.9136, 118.5809),
    "洛阳桥": (25.0113, 118.6399),
    "蟳埔村": (24.8800, 118.6300),
    "天后宫": (24.9050, 118.5850),
}


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """球面两点距离（米）。参数顺序固定：纬度在前，经度在后。"""
    d_lat = radians(lat2 - lat1)
    d_lng = radians(lng2 - lng1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


def main() -> None:
    lat, lng = POINTS["开元寺"]
    print("同一个点：", round(distance_m(lat, lng, lat, lng), 1), "米\n")

    for name, (other_lat, other_lng) in POINTS.items():
        if name == "开元寺":
            continue
        meters = distance_m(lat, lng, other_lat, other_lng)
        print(f"开元寺 → {name}: {meters:,.0f} 米（约 {meters / 1000:.2f} 公里）")

    print()
    other_lat, other_lng = POINTS["洛阳桥"]
    both_swapped = distance_m(lng, lat, other_lng, other_lat)
    one_swapped = distance_m(lng, lat, other_lat, other_lng)
    print(f"两边都写反：开元寺 → 洛阳桥 = {both_swapped:,.0f} 米（约 {both_swapped / 1000:.2f} 公里）")
    print("  → 最危险的 Bug：结果看起来还是几公里，但比真实距离短了整整 4 公里！")
    print(f"只反一边：  开元寺 → 洛阳桥 = {one_swapped:,.0f} 米（约 {one_swapped / 1000:,.0f} 公里）")
    print("  → 明显离谱，所以读 CSV（lng, lat）传进函数前必须按列名取值并先校范围。\n")

    radius = 500
    for name, (other_lat, other_lng) in POINTS.items():
        meters = distance_m(lat, lng, other_lat, other_lng)
        verdict = "可打卡" if meters <= radius else "超半径拒绝(400)"
        print(f"半径 {radius} 米：{name} → {verdict}（{meters:,.0f} 米）")


if __name__ == "__main__":
    main()
