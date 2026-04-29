import json
import os

from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont


WORKBOOK = r"E:\2026\0409地图\结果\广西山火强度综合计算表_最大值比例版_GBT天气 0420.xlsx"
MAP_JS = r"E:\2026\guangxi.js"
OUT_PNG = r"E:\code\video-generator\广西2023-2025山火强度图_海报版_v4_16x9.png"

LEFT_CITIES = ["河池市", "百色市", "来宾市", "南宁市", "崇左市", "防城港市", "北海市"]
RIGHT_CITIES = ["柳州市", "桂林市", "贺州市", "梧州市", "贵港市", "玉林市", "钦州市"]

LEVEL_COLORS = {
    "高强度": "#c0392b",
    "较高强度": "#e67e22",
    "中等强度": "#f1c40f",
    "低强度": "#3498db",
}


def get_font(size: int, bold: bool = False):
    candidates = []
    if bold:
        candidates.extend(
            [
                r"C:\Windows\Fonts\msyhbd.ttc",
                r"C:\Windows\Fonts\simhei.ttf",
            ]
        )
    candidates.extend(
        [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def extract_map_json(js_text: str) -> dict:
    marker = "registerMap('广西',"
    start = js_text.find(marker)
    if start == -1:
        raise ValueError("Could not find Guangxi map registration")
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
    raise ValueError("Could not parse map json")


def zigzag_decode(value: int) -> int:
    return (value >> 1) ^ (-(value & 1))


def decode_ring(encoded: str, offset):
    x, y = offset
    points = []
    for i in range(0, len(encoded), 2):
        dx = zigzag_decode(ord(encoded[i]) - 64)
        dy = zigzag_decode(ord(encoded[i + 1]) - 64)
        x += dx
        y += dy
        points.append([x / 1024.0, y / 1024.0])
    return points


def decode_geometry(geometry):
    if geometry["type"] == "Polygon":
        geometry["coordinates"] = [
            decode_ring(r, o) for r, o in zip(geometry["coordinates"], geometry["encodeOffsets"])
        ]
    elif geometry["type"] == "MultiPolygon":
        geometry["coordinates"] = [
            [decode_ring(r, o) for r, o in zip(poly, offsets)]
            for poly, offsets in zip(geometry["coordinates"], geometry["encodeOffsets"])
        ]


def project_point(lon, lat, bounds, box, pad):
    min_lon, min_lat, max_lon, max_lat = bounds
    x0, y0, x1, y1 = box
    width = x1 - x0
    height = y1 - y0
    scale = min((width - pad * 2) / (max_lon - min_lon), (height - pad * 2) / (max_lat - min_lat))
    used_w = (max_lon - min_lon) * scale
    used_h = (max_lat - min_lat) * scale
    ox = x0 + (width - used_w) / 2
    oy = y0 + (height - used_h) / 2
    x = ox + (lon - min_lon) * scale
    y = oy + (max_lat - lat) * scale
    return x, y


def draw_center_text(draw, position, text, font, fill):
    draw.text(position, text, font=font, fill=fill, anchor="mm")


def draw_map_label(draw, x, y, text, font):
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        draw.text((x + dx, y + dy), text, font=font, fill="white", anchor="mm")
    draw.text((x, y), text, font=font, fill="#1f1f1f", anchor="mm")


def draw_city_card(draw, box, city_short, fuel, sunny_avg, windy_avg, level, fonts, title_align="left"):
    title_font, head_font, cell_font = fonts
    x0, y0, x1, y1 = box
    card_color = "#ffffff"
    border = "#e7e7e7"
    accent = LEVEL_COLORS.get(level, "#999999")

    draw.rounded_rectangle(box, radius=16, fill=card_color, outline=border, width=2)
    accent_x0 = x0 + 28
    draw.rounded_rectangle((accent_x0, y0 + 12, accent_x0 + 8, y1 - 12), radius=4, fill=accent, outline=accent)
    if title_align == "right":
        draw.text((accent_x0 + 74, y0 + 8), city_short, font=title_font, fill=accent, anchor="ra")
    else:
        draw.text((accent_x0 + 22, y0 + 8), city_short, font=title_font, fill=accent)

    text_x0 = accent_x0 + 22
    value_x = x1 - 16
    row_y0 = y0 + 30
    row_h = 18

    labels = ["可燃物载量", "年均晴好天气", "年均大风天气"]
    values = [f"{fuel:.2f}", f"{sunny_avg:.1f}天", f"{windy_avg:.1f}天"]
    for i, (label, value) in enumerate(zip(labels, values)):
        yy = row_y0 + i * row_h
        draw.text((text_x0, yy), f"{label}:", font=head_font, fill="#777777")
        draw.text((value_x, yy), value, font=cell_font, fill="#333333", anchor="ra")


def main():
    wb = load_workbook(WORKBOOK, data_only=True)
    ws = wb.worksheets[0]

    city_data = {}
    for row in range(2, 16):
        city = ws[f"A{row}"].value
        city_data[city] = {
            "fuel": float(ws[f"C{row}"].value or 0),
            "sunny": float(ws[f"D{row}"].value or 0) / 3.0,
            "windy": float(ws[f"E{row}"].value or 0) / 3.0,
            "score": float(ws[f"M{row}"].value or 0),
            "level": ws[f"N{row}"].value or "",
        }

    with open(MAP_JS, "r", encoding="utf-8") as f:
        geo = extract_map_json(f.read())
    for feature in geo["features"]:
        decode_geometry(feature["geometry"])

    all_lons, all_lats = [], []
    for feature in geo["features"]:
        polygons = (
            [feature["geometry"]["coordinates"]]
            if feature["geometry"]["type"] == "Polygon"
            else feature["geometry"]["coordinates"]
        )
        for polygon in polygons:
            for ring in polygon:
                for lon, lat in ring:
                    all_lons.append(lon)
                    all_lats.append(lat)
    bounds = (min(all_lons), min(all_lats), max(all_lons), max(all_lats))

    img = Image.new("RGB", (1600, 900), "#f2ede3")
    draw = ImageDraw.Draw(img)

    title_font = get_font(38, bold=True)
    subtitle_font = get_font(17, bold=False)
    card_title_font = get_font(16, bold=True)
    card_head_font = get_font(11, bold=False)
    card_cell_font = get_font(13, bold=True)
    map_city_font = get_font(18, bold=True)
    legend_title_font = get_font(20, bold=True)
    legend_font = get_font(16, bold=False)

    draw.rounded_rectangle((18, 18, 1582, 882), radius=28, fill="#fbf8f1", outline="#e3dccf", width=2)
    draw_center_text(draw, (800, 48), "广西2023-2025山火强度图", title_font, "#333333")
    draw_center_text(
        draw,
        (800, 84),
        "展示地市山火强度等级及关键指标信息",
        subtitle_font,
        "#7a7a7a",
    )

    map_box = (370, 100, 1230, 714)
    draw.rounded_rectangle((344, 94, 1256, 734), radius=26, fill="#fffdfa", outline="#e8e0d3", width=2)

    for feature in geo["features"]:
        city = feature["properties"]["name"]
        color = LEVEL_COLORS.get(city_data[city]["level"], "#dddddd")
        polygons = (
            [feature["geometry"]["coordinates"]]
            if feature["geometry"]["type"] == "Polygon"
            else feature["geometry"]["coordinates"]
        )
        for polygon in polygons:
            outer = [project_point(lon, lat, bounds, map_box, 22) for lon, lat in polygon[0]]
            draw.polygon(outer, fill=color, outline="white", width=4)
            for hole in polygon[1:]:
                points = [project_point(lon, lat, bounds, map_box, 22) for lon, lat in hole]
                draw.polygon(points, fill="#ffffff", outline="#ffffff", width=2)

    for feature in geo["features"]:
        city = feature["properties"]["name"]
        short = city.replace("市", "")
        lon, lat = feature["properties"]["cp"]
        x, y = project_point(lon, lat, bounds, map_box, 22)
        draw_map_label(draw, x, y, short, map_city_font)

    left_x0, left_x1 = 52, 292
    right_x0, right_x1 = 1310, 1550
    card_y0 = 112
    card_h = 88
    card_gap = 7

    fonts = (card_title_font, card_head_font, card_cell_font)

    for i, city in enumerate(LEFT_CITIES):
        top = card_y0 + i * (card_h + card_gap)
        data = city_data[city]
        draw_city_card(
            draw,
            (left_x0, top, left_x1, top + card_h),
            city.replace("市", ""),
            data["fuel"],
            data["sunny"],
            data["windy"],
            data["level"],
            fonts,
            title_align="right",
        )

    for i, city in enumerate(RIGHT_CITIES):
        top = card_y0 + i * (card_h + card_gap)
        data = city_data[city]
        draw_city_card(
            draw,
            (right_x0, top, right_x1, top + card_h),
            city.replace("市", ""),
            data["fuel"],
            data["sunny"],
            data["windy"],
            data["level"],
            fonts,
            title_align="left",
        )

    legend_box = (585, 730, 1015, 834)
    draw.rounded_rectangle(legend_box, radius=20, fill="#fffdfa", outline="#e2dbcf", width=2)
    draw.text((602, 740), "等级说明", font=legend_title_font, fill="#333333")

    legend_items = [
        ("高强度", LEVEL_COLORS["高强度"]),
        ("较高强度", LEVEL_COLORS["较高强度"]),
        ("中等强度", LEVEL_COLORS["中等强度"]),
        ("低强度", LEVEL_COLORS["低强度"]),
    ]
    for i, (label, color) in enumerate(legend_items):
        xx = 602 + (i % 2) * 190
        yy = 778 + (i // 2) * 30
        draw.rounded_rectangle((xx, yy, xx + 18, yy + 18), radius=4, fill=color, outline=color)
        draw.text((xx + 28, yy - 2), label, font=legend_font, fill="#555555")

    footnote = "注：晴好天气和大风天气为2023-2025年平均值，颜色对应综合评估后的山火强度等级。"
    draw_center_text(draw, (800, 862), footnote, card_head_font, "#8a8a8a")

    img.save(OUT_PNG)
    print(OUT_PNG)


if __name__ == "__main__":
    main()
