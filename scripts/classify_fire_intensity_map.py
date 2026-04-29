import json
import os
import shutil

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from PIL import Image, ImageDraw, ImageFont


def extract_map_json(js_text: str) -> dict:
    marker = "registerMap('广西',"
    start = js_text.find(marker)
    if start == -1:
        raise ValueError("Could not find Guangxi map registration in JS file")
    brace_start = js_text.find("{", start)
    depth = 0
    in_string = False
    escaped = False
    quote = ""
    for i in range(brace_start, len(js_text)):
        ch = js_text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_string = False
        else:
            if ch in ("'", '"'):
                in_string = True
                quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(js_text[brace_start : i + 1])
    raise ValueError("Could not parse map JSON")


def zigzag_decode(value: int) -> int:
    return (value >> 1) ^ (-(value & 1))


def decode_ring(encoded: str, offset: list[int]) -> list[list[float]]:
    x, y = offset
    points = []
    for i in range(0, len(encoded), 2):
        dx = zigzag_decode(ord(encoded[i]) - 64)
        dy = zigzag_decode(ord(encoded[i + 1]) - 64)
        x += dx
        y += dy
        points.append([x / 1024.0, y / 1024.0])
    return points


def decode_geometry(geometry: dict) -> None:
    if geometry["type"] == "Polygon":
        geometry["coordinates"] = [
            decode_ring(ring, offset)
            for ring, offset in zip(geometry["coordinates"], geometry["encodeOffsets"])
        ]
    elif geometry["type"] == "MultiPolygon":
        decoded = []
        for polygon, polygon_offsets in zip(geometry["coordinates"], geometry["encodeOffsets"]):
            decoded.append([decode_ring(ring, offset) for ring, offset in zip(polygon, polygon_offsets)])
        geometry["coordinates"] = decoded
    else:
        raise ValueError(f"Unsupported geometry type: {geometry['type']}")


def get_font(size: int):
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


def project_point(lon: float, lat: float, bounds: tuple[float, float, float, float], canvas_size: tuple[int, int], pad: int):
    min_lon, min_lat, max_lon, max_lat = bounds
    width, height = canvas_size
    inner_w = width - pad * 2
    inner_h = height - pad * 2
    scale_x = inner_w / (max_lon - min_lon)
    scale_y = inner_h / (max_lat - min_lat)
    scale = min(scale_x, scale_y)
    used_w = (max_lon - min_lon) * scale
    used_h = (max_lat - min_lat) * scale
    ox = (width - used_w) / 2
    oy = (height - used_h) / 2
    x = ox + (lon - min_lon) * scale
    y = oy + (max_lat - lat) * scale
    return x, y


def render_map(features: list[dict], city_data: dict, out_png: str):
    width, height = 1800, 1200
    img = Image.new("RGB", (width, height), (245, 243, 238))
    draw = ImageDraw.Draw(img)
    title_font = get_font(40)
    label_font = get_font(20)
    note_font = get_font(18)

    all_lons, all_lats = [], []
    for feature in features:
        polygons = [feature["geometry"]["coordinates"]] if feature["geometry"]["type"] == "Polygon" else feature["geometry"]["coordinates"]
        for polygon in polygons:
            for ring in polygon:
                for lon, lat in ring:
                    all_lons.append(lon)
                    all_lats.append(lat)
    bounds = (min(all_lons), min(all_lats), max(all_lons), max(all_lats))

    draw.rounded_rectangle((30, 30, 1180, 1080), radius=26, fill=(252, 251, 247), outline=(218, 210, 198), width=2)
    draw.rounded_rectangle((1210, 30, 1770, 1080), radius=26, fill=(252, 251, 247), outline=(218, 210, 198), width=2)
    draw.text((60, 60), "广西各地市山火强度四级分级图", fill=(53, 61, 70), font=title_font)
    draw.text((60, 112), "计算规则：单项得分 = 地市该项值 / 全区该项总和 × 100", fill=(110, 116, 122), font=note_font)

    level_colors = {
        "高强度": (192, 57, 43),
        "较高强度": (230, 126, 34),
        "中等强度": (241, 196, 15),
        "低强度": (52, 152, 219),
    }

    # Polygons
    for feature in features:
        city = feature["properties"]["name"]
        polygons = [feature["geometry"]["coordinates"]] if feature["geometry"]["type"] == "Polygon" else feature["geometry"]["coordinates"]
        fill = level_colors[city_data[city]["level"]]
        for polygon in polygons:
            outer = [project_point(lon, lat, bounds, (1120, 940), 80) for lon, lat in polygon[0]]
            outer = [(x + 40, y + 95) for x, y in outer]
            draw.polygon(outer, fill=fill, outline=(247, 246, 241))
            for hole in polygon[1:]:
                pts = [project_point(lon, lat, bounds, (1120, 940), 80) for lon, lat in hole]
                pts = [(x + 40, y + 95) for x, y in pts]
                draw.polygon(pts, fill=(252, 251, 247), outline=(247, 246, 241))

    # Labels
    for feature in features:
        city = feature["properties"]["name"]
        lon, lat = feature["properties"]["cp"]
        px, py = project_point(lon, lat, bounds, (1120, 940), 80)
        px += 40
        py += 95
        text = f"{city}\n{city_data[city]['total']:.2f}"
        bbox = draw.multiline_textbbox((0, 0), text, font=label_font, spacing=2, align="center")
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.rounded_rectangle((px - tw / 2 - 6, py - th / 2 - 5, px + tw / 2 + 6, py + th / 2 + 5), radius=8, fill=(255, 255, 255), outline=(220, 214, 205))
        draw.multiline_text((px, py - th / 2), text, fill=(53, 61, 70), font=label_font, anchor="ma", spacing=2, align="center")

    # Legend and ranking
    legend_x = 1240
    legend_y = 100
    draw.text((legend_x, legend_y), "等级图例", fill=(53, 61, 70), font=get_font(30))
    legend_items = ["高强度", "较高强度", "中等强度", "低强度"]
    for i, item in enumerate(legend_items):
        y = legend_y + 60 + i * 50
        draw.rounded_rectangle((legend_x, y, legend_x + 42, y + 28), radius=6, fill=level_colors[item])
        draw.text((legend_x + 60, y + 2), item, fill=(53, 61, 70), font=get_font(22))

    ranking = sorted(city_data.values(), key=lambda x: x["total"], reverse=True)
    draw.text((legend_x, 360), "强度排名", fill=(53, 61, 70), font=get_font(30))
    for i, row in enumerate(ranking):
        y = 415 + i * 42
        draw.text((legend_x, y), f"{i + 1:>2}. {row['city']}", fill=(53, 61, 70), font=note_font)
        draw.text((legend_x + 260, y), f"{row['total']:.2f}", fill=(53, 61, 70), font=note_font)
        draw.text((legend_x + 340, y), row["level"], fill=level_colors[row["level"]], font=note_font)

    draw.text((1240, 1015), "四级划分方法：按总体山火强度四分位分级", fill=(110, 116, 122), font=note_font)
    img.save(out_png)


def quartile_levels(sorted_scores: list[float]) -> tuple[float, float, float]:
    n = len(sorted_scores)
    q1 = sorted_scores[(n - 1) // 4]
    q2 = sorted_scores[(n - 1) // 2]
    q3 = sorted_scores[((n - 1) * 3) // 4]
    return q1, q2, q3


def main():
    src_xlsx = r"E:\2026\0409地图\广西山火强度综合计算表.xlsx"
    out_xlsx = r"E:\code\video-generator\广西山火强度综合计算表_四级分级.xlsx"
    map_js = r"E:\2026\guangxi.js"
    out_png = r"E:\code\video-generator\广西山火强度四级分级图.png"

    shutil.copy2(src_xlsx, out_xlsx)
    wb = load_workbook(out_xlsx)
    ws = wb.worksheets[0]

    weights = {
        "fuel": float(ws["P2"].value or 0.3),
        "weather": float(ws["P3"].value or 0.25),
        "trip": float(ws["P4"].value or 0.2),
        "event": float(ws["P5"].value or 0.15),
        "hot": float(ws["P6"].value or 0.1),
    }

    records = []
    for r in range(2, ws.max_row + 1):
        city = ws[f"A{r}"].value
        if not city:
            continue
        rec = {
            "row": r,
            "city": city,
            "feature_id": str(ws[f"B{r}"].value),
            "fuel": float(ws[f"C{r}"].value or 0),
            "weather": float(ws[f"D{r}"].value or 0),
            "trip": float(ws[f"E{r}"].value or 0),
            "event": float(ws[f"F{r}"].value or 0),
            "hot": float(ws[f"G{r}"].value or 0),
        }
        records.append(rec)

    sums = {k: sum(rec[k] for rec in records) for k in ["fuel", "weather", "trip", "event", "hot"]}

    for rec in records:
        fuel_score = rec["fuel"] / sums["fuel"] * 100 if sums["fuel"] else 0
        weather_score = rec["weather"] / sums["weather"] * 100 if sums["weather"] else 0
        trip_score = rec["trip"] / sums["trip"] * 100 if sums["trip"] else 0
        event_score = rec["event"] / sums["event"] * 100 if sums["event"] else 0
        hot_score = rec["hot"] / sums["hot"] * 100 if sums["hot"] else 0
        total = (
            fuel_score * weights["fuel"]
            + weather_score * weights["weather"]
            + trip_score * weights["trip"]
            + event_score * weights["event"]
            + hot_score * weights["hot"]
        )

        rec["fuel_score"] = fuel_score
        rec["weather_score"] = weather_score
        rec["trip_score"] = trip_score
        rec["event_score"] = event_score
        rec["hot_score"] = hot_score
        rec["total"] = total

        ws[f"H{rec['row']}"] = fuel_score
        ws[f"I{rec['row']}"] = weather_score
        ws[f"J{rec['row']}"] = trip_score
        ws[f"K{rec['row']}"] = event_score
        ws[f"L{rec['row']}"] = hot_score
        ws[f"M{rec['row']}"] = total

    sorted_scores = sorted(rec["total"] for rec in records)
    q1, q2, q3 = quartile_levels(sorted_scores)

    for rec in records:
        if rec["total"] >= q3:
            level = "高强度"
        elif rec["total"] >= q2:
            level = "较高强度"
        elif rec["total"] >= q1:
            level = "中等强度"
        else:
            level = "低强度"
        rec["level"] = level
        ws[f"N{rec['row']}"] = level

    ws["Q8"] = "分级方法"
    ws["R8"] = "按总体山火强度四分位分级"
    ws["Q9"] = "Q1阈值"
    ws["R9"] = q1
    ws["Q10"] = "Q2阈值"
    ws["R10"] = q2
    ws["Q11"] = "Q3阈值"
    ws["R11"] = q3

    with open(map_js, "r", encoding="utf-8") as f:
        geo = extract_map_json(f.read())
    for feature in geo["features"]:
        decode_geometry(feature["geometry"])

    city_data = {rec["city"]: rec for rec in records}
    render_map(geo["features"], city_data, out_png)

    if "分级地图" in wb.sheetnames:
        del wb["分级地图"]
    map_ws = wb.create_sheet("分级地图")
    map_ws["A1"] = "广西各地市山火强度四级分级图"
    img = XLImage(out_png)
    img.width = 1200
    img.height = 800
    map_ws.add_image(img, "A3")

    wb.save(out_xlsx)
    print(out_xlsx)
    print(out_png)


if __name__ == "__main__":
    main()
