"""从阿里 DataV 的省级边界生成「省下地市」简化地理数据。

用法（需要联网，一般只在新版边界发布时手动跑一次）：

    python scripts/make_cities_geo.py [--src URL] [--tol 0.03]

产物：scripts/lawref/data/cities_geo.json，供 lawref.chinamap 渲染
「放大某省看地市」的地图。和 make_china_geo.py 一样只做抽稀与格式转换，
不改动任何边界点。
"""
from __future__ import annotations

import argparse
import json
import math
import urllib.request
from pathlib import Path

DEFAULT_SRC = "https://geo.datav.aliyun.com/areas_v3/bound/{code}_full.json"
OUT = Path(__file__).resolve().parent / "lawref" / "data" / "cities_geo.json"

# 省份简称 → DataV 省级 adcode
PROVINCE_ADCODE = {
    "北京": 110000, "天津": 120000, "河北": 130000, "山西": 140000,
    "内蒙古": 150000, "辽宁": 210000, "吉林": 220000, "黑龙江": 230000,
    "上海": 310000, "江苏": 320000, "浙江": 330000, "安徽": 340000,
    "福建": 350000, "江西": 360000, "山东": 370000, "河南": 410000,
    "湖北": 420000, "湖南": 430000, "广东": 440000, "广西": 450000,
    "海南": 460000, "重庆": 500000, "四川": 510000, "贵州": 520000,
    "云南": 530000, "西藏": 540000, "陕西": 610000, "甘肃": 620000,
    "青海": 630000, "宁夏": 640000, "新疆": 650000,
}

MUNICIPALITIES = {"北京", "天津", "上海", "重庆"}


def simplify_ring(ring: list[list[float]], tol: float) -> list[list[float]]:
    """Douglas-Peucker 抽稀闭合环，返回不含重复收尾点的坐标列表。"""
    pts = [(float(x), float(y)) for x, y in ring]
    while len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < 4:
        return [[round(x, 3), round(y, 3)] for x, y in pts]

    def dp(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        keep = [False] * len(points)
        keep[0] = keep[-1] = True
        stack = [(0, len(points) - 1)]
        while stack:
            start, end = stack.pop()
            if end <= start + 1:
                continue
            ax, ay = points[start]
            bx, by = points[end]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            best_index, best_dist = -1, 0.0
            for index in range(start + 1, end):
                px, py = points[index]
                dist = abs(dy * (px - ax) - dx * (py - ay)) / length
                if dist > best_dist:
                    best_index, best_dist = index, dist
            if best_dist > tol:
                keep[best_index] = True
                stack.append((start, best_index))
                stack.append((best_index, end))
        return [point for point, flag in zip(points, keep, strict=True) if flag]

    return [[round(x, 3), round(y, 3)] for x, y in dp(pts)]


def flatten_rings(coordinates) -> list[list[list[float]]]:
    """Polygon / MultiPolygon 统一成环的列表。"""
    def is_point(value) -> bool:
        return (isinstance(value, list) and len(value) >= 2
                and all(isinstance(v, (int, float)) for v in value[:2]))

    rings: list[list[list[float]]] = []

    def walk(node) -> None:
        if is_point(node):
            return
        if not node:
            return
        if is_point(node[0]):
            rings.append([list(point) for point in node])
            return
        for child in node:
            walk(child)

    walk(coordinates)
    return rings


def bbox_of(rings: list[list[list[float]]]) -> tuple[float, float, float, float] | None:
    points = [point for ring in rings for point in ring]
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def fetch(code: int) -> dict:
    url = DEFAULT_SRC.format(code=code)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC)
    parser.add_argument("--tol", type=float, default=0.03)
    args = parser.parse_args()

    out: dict[str, dict] = {}
    for province, code in PROVINCE_ADCODE.items():
        data = fetch(code)
        cities = []
        for feature in data.get("features", []):
            props = feature.get("properties") or {}
            name = props.get("name")
            geometry = feature.get("geometry")
            if not name or not geometry:
                continue
            rings = [ring for ring in (simplify_ring(r, args.tol)
                                       for r in flatten_rings(geometry["coordinates"]))
                     if len(ring) >= 3]
            box = bbox_of(rings)
            if not box:
                continue
            cities.append({
                "name": name,
                "adcode": props.get("adcode"),
                "level": props.get("level") or "",
                "center": [round((box[0] + box[2]) / 2, 3),
                           round((box[1] + box[3]) / 2, 3)],
                "bbox": [round(v, 3) for v in box],
                "rings": rings,
            })
        cities.sort(key=lambda item: (-len(item["rings"]), item["name"]))
        out[province] = {
            "code": code,
            "municipality": province in MUNICIPALITIES,
            "cities": cities,
        }
        print(f"{province}: {len(cities)} 个地市，"
              f"{sum(len(c['rings']) for c in cities)} 个环")

    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print(f"输出：{OUT}（{OUT.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
