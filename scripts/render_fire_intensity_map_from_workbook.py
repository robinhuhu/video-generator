import json
import os

from PIL import Image, ImageDraw, ImageFont
from openpyxl import load_workbook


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
        geometry["coordinates"] = [decode_ring(ring, offset) for ring, offset in zip(geometry["coordinates"], geometry["encodeOffsets"])]
    elif geometry["type"] == "MultiPolygon":
        decoded = []
        for poly, poly_offsets in zip(geometry["coordinates"], geometry["encodeOffsets"]):
            decoded.append([decode_ring(ring, offset) for ring, offset in zip(poly, poly_offsets)])
        geometry["coordinates"] = decoded


def get_font(size: int):
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def project_point(lon, lat, bounds, canvas_size, pad):
    min_lon, min_lat, max_lon, max_lat = bounds
    width, height = canvas_size
    inner_w = width - pad * 2
    inner_h = height - pad * 2
    scale = min(inner_w / (max_lon - min_lon), inner_h / (max_lat - min_lat))
    used_w = (max_lon - min_lon) * scale
    used_h = (max_lat - min_lat) * scale
    ox = (width - used_w) / 2
    oy = (height - used_h) / 2
    x = ox + (lon - min_lon) * scale
    y = oy + (max_lat - lat) * scale
    return x, y


def main():
    src_xlsx = r"E:\2026\0409地图\结果\广西山火强度综合计算表_最大值比例版_GBT天气.xlsx"
    map_js = r"E:\2026\guangxi.js"
    out_png = r"E:\code\video-generator\广西山火强度四级分级图_GBT天气.png"

    wb = load_workbook(src_xlsx, data_only=True)
    ws = wb.worksheets[0]
    city_data = {}
    for r in range(2, ws.max_row + 1):
        city = ws[f"A{r}"].value
        if city:
            city_data[city] = {
                "city": city,
                "weather": ws[f"D{r}"].value,
                "total": float(ws[f"M{r}"].value or 0),
                "level": ws[f"N{r}"].value or "",
            }

    with open(map_js, "r", encoding="utf-8") as f:
        geo = extract_map_json(f.read())
    for feature in geo["features"]:
        decode_geometry(feature["geometry"])

    width, height = 1800, 1200
    img = Image.new("RGB", (width, height), (245, 243, 238))
    draw = ImageDraw.Draw(img)
    title_font = get_font(40)
    label_font = get_font(20)
    note_font = get_font(18)

    draw.rounded_rectangle((30, 30, 1180, 1080), radius=26, fill=(252, 251, 247), outline=(218, 210, 198), width=2)
    draw.rounded_rectangle((1210, 30, 1770, 1080), radius=26, fill=(252, 251, 247), outline=(218, 210, 198), width=2)
    draw.text((60, 60), "广西各地市山火强度图", fill=(53, 61, 70), font=title_font)
    draw.text((60, 112), "依据：最大值比例归一化版 + GB/T高火险天数填入天气列", fill=(110, 116, 122), font=note_font)

    level_colors = {
        "高强度": (192, 57, 43),
        "较高强度": (230, 126, 34),
        "中等强度": (241, 196, 15),
        "低强度": (52, 152, 219),
    }

    all_lons, all_lats = [], []
    for feature in geo["features"]:
        polygons = [feature["geometry"]["coordinates"]] if feature["geometry"]["type"] == "Polygon" else feature["geometry"]["coordinates"]
        for polygon in polygons:
            for ring in polygon:
                for lon, lat in ring:
                    all_lons.append(lon)
                    all_lats.append(lat)
    bounds = (min(all_lons), min(all_lats), max(all_lons), max(all_lats))

    for feature in geo["features"]:
        city = feature["properties"]["name"]
        fill = level_colors.get(city_data[city]["level"], (180, 180, 180))
        polygons = [feature["geometry"]["coordinates"]] if feature["geometry"]["type"] == "Polygon" else feature["geometry"]["coordinates"]
        for polygon in polygons:
            outer = [project_point(lon, lat, bounds, (1120, 940), 80) for lon, lat in polygon[0]]
            outer = [(x + 40, y + 95) for x, y in outer]
            draw.polygon(outer, fill=fill, outline=(247, 246, 241))
            for hole in polygon[1:]:
                pts = [project_point(lon, lat, bounds, (1120, 940), 80) for lon, lat in hole]
                pts = [(x + 40, y + 95) for x, y in pts]
                draw.polygon(pts, fill=(252, 251, 247), outline=(247, 246, 241))

    for feature in geo["features"]:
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

    legend_x = 1240
    legend_y = 100
    draw.text((legend_x, legend_y), "等级图例", fill=(53, 61, 70), font=get_font(30))
    items = ["高强度", "较高强度", "中等强度", "低强度"]
    for i, item in enumerate(items):
        y = legend_y + 60 + i * 50
        draw.rounded_rectangle((legend_x, y, legend_x + 42, y + 28), radius=6, fill=level_colors[item])
        draw.text((legend_x + 60, y + 2), item, fill=(53, 61, 70), font=get_font(22))

    ranking = sorted(city_data.values(), key=lambda x: x["total"], reverse=True)
    draw.text((legend_x, 360), "强度排名", fill=(53, 61, 70), font=get_font(30))
    for i, row in enumerate(ranking):
        y = 415 + i * 42
        draw.text((legend_x, y), f"{i + 1:>2}. {row['city']}", fill=(53, 61, 70), font=note_font)
        draw.text((legend_x + 260, y), f"{row['total']:.2f}", fill=(53, 61, 70), font=note_font)
        draw.text((legend_x + 340, y), row["level"], fill=level_colors.get(row["level"], (80, 80, 80)), font=note_font)

    img.save(out_png)
    print(out_png)


if __name__ == "__main__":
    main()
