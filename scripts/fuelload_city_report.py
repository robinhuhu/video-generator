import csv
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage


def load_stats(csv_path: str) -> list[dict]:
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        for key in ["valid_pixels", "min", "max", "mean", "median", "std", "sum", "p05", "p25", "p75", "p95"]:
            row[key] = float(row[key]) if row[key] else None
        row["valid_pixels"] = int(row["valid_pixels"]) if row["valid_pixels"] is not None else 0
    return rows


def extract_map_json(js_text: str) -> dict:
    marker = "registerMap('广西',"
    start = js_text.find(marker)
    if start == -1:
        raise ValueError("Could not find registerMap('广西', ...) in JS file")
    brace_start = js_text.find("{", start)
    depth = 0
    in_string = False
    escaped = False
    string_quote = ""
    for i in range(brace_start, len(js_text)):
        ch = js_text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == string_quote:
                in_string = False
        else:
            if ch in ("'", '"'):
                in_string = True
                string_quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(js_text[brace_start : i + 1])
    raise ValueError("Could not match map JSON braces")


def zigzag_decode(value: int) -> int:
    return (value >> 1) ^ (-(value & 1))


def decode_ring(encoded: str, offset: list[int]) -> list[list[float]]:
    x = offset[0]
    y = offset[1]
    points = []
    for i in range(0, len(encoded), 2):
        dx = zigzag_decode(ord(encoded[i]) - 64)
        dy = zigzag_decode(ord(encoded[i + 1]) - 64)
        x += dx
        y += dy
        points.append([x / 1024.0, y / 1024.0])
    return points


def decode_geometry(geometry: dict) -> None:
    gtype = geometry["type"]
    coords = geometry["coordinates"]
    offsets = geometry["encodeOffsets"]
    if gtype == "Polygon":
        geometry["coordinates"] = [decode_ring(ring, offset) for ring, offset in zip(coords, offsets)]
    elif gtype == "MultiPolygon":
        out = []
        for poly, poly_offsets in zip(coords, offsets):
            out.append([decode_ring(ring, offset) for ring, offset in zip(poly, poly_offsets)])
        geometry["coordinates"] = out
    else:
        raise ValueError(f"Unsupported geometry type: {gtype}")


def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def color_for_value(value: float, vmin: float, vmax: float) -> tuple[int, int, int]:
    t = 0.5 if vmax <= vmin else (value - vmin) / (vmax - vmin)
    t = max(0.0, min(1.0, t))
    palette = [
        (36, 92, 155),
        (72, 147, 195),
        (145, 198, 135),
        (242, 203, 99),
        (226, 126, 70),
        (183, 55, 46),
    ]
    pos = t * (len(palette) - 1)
    idx = min(len(palette) - 2, int(pos))
    frac = pos - idx
    a = palette[idx]
    b = palette[idx + 1]
    return tuple(int(a[i] + (b[i] - a[i]) * frac) for i in range(3))


def project_point(lon: float, lat: float, bounds: tuple[float, float, float, float], size: tuple[int, int], pad: int) -> tuple[float, float]:
    min_lon, min_lat, max_lon, max_lat = bounds
    width, height = size
    inner_w = width - pad * 2
    inner_h = height - pad * 2
    scale_x = inner_w / (max_lon - min_lon)
    scale_y = inner_h / (max_lat - min_lat)
    scale = min(scale_x, scale_y)
    used_w = (max_lon - min_lon) * scale
    used_h = (max_lat - min_lat) * scale
    offset_x = (width - used_w) / 2
    offset_y = (height - used_h) / 2
    x = offset_x + (lon - min_lon) * scale
    y = offset_y + (max_lat - lat) * scale
    return x, y


def feature_center(feature: dict) -> tuple[float, float]:
    return tuple(feature["properties"]["cp"])


def render_map(features: list[dict], stats_by_city: dict, output_path: str) -> None:
    width, height = 1800, 1200
    pad = 90
    img = Image.new("RGB", (width, height), (247, 246, 241))
    draw = ImageDraw.Draw(img)
    title_font = get_font(38)
    label_font = get_font(20)
    small_font = get_font(18)

    all_lons = []
    all_lats = []
    for feature in features:
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        for polygon in polygons:
            for ring in polygon:
                for lon, lat in ring:
                    all_lons.append(lon)
                    all_lats.append(lat)
    bounds = (min(all_lons), min(all_lats), max(all_lons), max(all_lats))

    values = [stats_by_city[f["properties"]["name"]]["mean"] for f in features if stats_by_city[f["properties"]["name"]]["mean"] is not None]
    vmin = min(values)
    vmax = max(values)

    # Background panel
    draw.rounded_rectangle((40, 40, 1180, 1080), radius=28, fill=(255, 255, 252), outline=(220, 214, 205), width=2)
    draw.rounded_rectangle((1220, 40, 1760, 1080), radius=28, fill=(255, 255, 252), outline=(220, 214, 205), width=2)
    draw.text((70, 70), "广西各地市 Fuelload 均值分布", fill=(44, 52, 60), font=title_font)
    draw.text((70, 120), "颜色越暖表示均值越高", fill=(110, 116, 122), font=small_font)

    # Polygons
    for feature in features:
        city = feature["properties"]["name"]
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        fill = color_for_value(stats_by_city[city]["mean"], vmin, vmax)
        for polygon in polygons:
            outer = [project_point(lon, lat, bounds, (1140, 960), pad) for lon, lat in polygon[0]]
            outer = [(x + 40, y + 80) for x, y in outer]
            draw.polygon(outer, fill=fill, outline=(245, 243, 238))
            for hole in polygon[1:]:
                pts = [project_point(lon, lat, bounds, (1140, 960), pad) for lon, lat in hole]
                pts = [(x + 40, y + 80) for x, y in pts]
                draw.polygon(pts, fill=(255, 255, 252), outline=(245, 243, 238))

    # Labels
    for feature in features:
        city = feature["properties"]["name"]
        cx, cy = feature_center(feature)
        px, py = project_point(cx, cy, bounds, (1140, 960), pad)
        px += 40
        py += 80
        text = f"{city}\n{stats_by_city[city]['mean']:.2f}"
        bbox = draw.multiline_textbbox((0, 0), text, font=label_font, spacing=2, align="center")
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.rounded_rectangle((px - tw / 2 - 6, py - th / 2 - 4, px + tw / 2 + 6, py + th / 2 + 4), radius=8, fill=(255, 255, 255), outline=(220, 214, 205))
        draw.multiline_text((px, py - th / 2), text, fill=(44, 52, 60), font=label_font, anchor="ma", spacing=2, align="center")

    # Legend
    legend_x = 1260
    legend_y = 110
    draw.text((legend_x, legend_y), "均值色带", fill=(44, 52, 60), font=get_font(28))
    for i in range(240):
        c = color_for_value(vmin + (vmax - vmin) * i / 239, vmin, vmax)
        draw.line((legend_x, legend_y + 55 + i, legend_x + 52, legend_y + 55 + i), fill=c, width=1)
    draw.text((legend_x + 70, legend_y + 50), f"{vmax:.2f}", fill=(44, 52, 60), font=small_font)
    draw.text((legend_x + 70, legend_y + 280), f"{vmin:.2f}", fill=(44, 52, 60), font=small_font)

    # Ranking
    ranking = sorted(stats_by_city.values(), key=lambda r: r["mean"], reverse=True)
    draw.text((legend_x, 420), "均值排名", fill=(44, 52, 60), font=get_font(28))
    bar_x = legend_x
    bar_y = 470
    bar_w = 360
    row_h = 38
    max_val = ranking[0]["mean"]
    for i, row in enumerate(ranking):
        y = bar_y + i * row_h
        draw.text((bar_x, y), f"{i + 1:>2}. {row['city']}", fill=(44, 52, 60), font=small_font)
        x1 = bar_x + 130
        x2 = x1 + int((row["mean"] / max_val) * bar_w)
        fill = color_for_value(row["mean"], vmin, vmax)
        draw.rounded_rectangle((x1, y + 6, x1 + bar_w, y + 26), radius=8, fill=(236, 233, 227))
        draw.rounded_rectangle((x1, y + 6, x2, y + 26), radius=8, fill=fill)
        draw.text((x1 + bar_w + 14, y + 1), f"{row['mean']:.2f}", fill=(44, 52, 60), font=small_font)

    draw.text((1260, 1010), "统计口径：仅对栅格有效像元参与分市统计", fill=(110, 116, 122), font=small_font)
    img.save(output_path)


def main() -> None:
    csv_path = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_stats.csv"
    map_js_path = r"E:\2026\guangxi.js"
    out_png = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_mean_map.png"
    out_xlsx = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_report_cn.xlsx"

    stats = load_stats(csv_path)
    stats_by_city = {row["city"]: row for row in stats}

    with open(map_js_path, "r", encoding="utf-8") as f:
        geo = extract_map_json(f.read())
    for feature in geo["features"]:
        decode_geometry(feature["geometry"])

    render_map(geo["features"], stats_by_city, out_png)

    wb = Workbook()
    ws0 = wb.active
    ws0.title = "概览"
    ws0["A1"] = "广西各地市 Fuelload 统计汇总"
    ws0["A3"] = "图中颜色按各地市均值着色，右侧给出均值排名。"
    ws0["A5"] = "主要结论"
    ranking = sorted(stats, key=lambda r: r["mean"], reverse=True)
    ws0["A6"] = f"均值最高：{ranking[0]['city']}（{ranking[0]['mean']:.3f}）"
    ws0["A7"] = f"均值最低：{ranking[-1]['city']}（{ranking[-1]['mean']:.3f}）"
    ws0["A8"] = f"总量最高：{max(stats, key=lambda r: r['sum'])['city']}（{max(stats, key=lambda r: r['sum'])['sum']:.1f}）"
    img = XLImage(out_png)
    img.width = 1200
    img.height = 800
    ws0.add_image(img, "A10")

    ws1 = wb.create_sheet("地市统计表")
    headers = [
        ("city", "地市"),
        ("feature_id", "行政区代码"),
        ("valid_pixels", "有效像元数"),
        ("min", "最小值"),
        ("max", "最大值"),
        ("mean", "均值"),
        ("median", "中位数"),
        ("std", "标准差"),
        ("sum", "总和"),
        ("p05", "5分位"),
        ("p25", "25分位"),
        ("p75", "75分位"),
        ("p95", "95分位"),
    ]
    ws1.append([label for _, label in headers])
    for row in ranking:
        ws1.append([row[key] for key, _ in headers])
    ws1.freeze_panes = "A2"
    for col, width in {"A": 12, "B": 12, "C": 14, "D": 12, "E": 12, "F": 12, "G": 12, "H": 12, "I": 14, "J": 12, "K": 12, "L": 12, "M": 12}.items():
        ws1.column_dimensions[col].width = width

    ws2 = wb.create_sheet("说明")
    notes = [
        ("数据文件", r"E:\2026\0409地图\Fuelload_202602_NW.tif"),
        ("边界文件", r"E:\2026\guangxi.js"),
        ("统计单位", "栅格像元值"),
        ("统计口径", "仅对落入各地市边界且不为 NoData 的像元进行统计"),
    ]
    ws2.append(["项目", "内容"])
    for row in notes:
        ws2.append(list(row))
    ws2.column_dimensions["A"].width = 18
    ws2.column_dimensions["B"].width = 90

    wb.save(out_xlsx)
    print(out_png)
    print(out_xlsx)


if __name__ == "__main__":
    main()
