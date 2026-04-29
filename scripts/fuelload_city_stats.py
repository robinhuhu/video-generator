import json
import math
import os
import re
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw
from PIL import Image as PILImage
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage


def extract_map_json(js_text: str) -> dict:
    marker = "registerMap('广西',"
    start = js_text.find(marker)
    if start == -1:
        raise ValueError("Could not find registerMap('广西', ...) in JS file")

    brace_start = js_text.find("{", start)
    if brace_start == -1:
        raise ValueError("Could not find map JSON object start")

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
        dx = ord(encoded[i]) - 64
        dy = ord(encoded[i + 1]) - 64
        dx = zigzag_decode(dx)
        dy = zigzag_decode(dy)
        x += dx
        y += dy
        points.append([x / 1024.0, y / 1024.0])
    return points


def decode_geometry(geometry: dict) -> dict:
    if not geometry.get("coordinates"):
        return geometry

    gtype = geometry["type"]
    coordinates = geometry["coordinates"]
    encode_offsets = geometry["encodeOffsets"]

    if gtype == "Polygon":
        decoded = []
        for ring, offset in zip(coordinates, encode_offsets):
            decoded.append(decode_ring(ring, offset))
        geometry["coordinates"] = decoded
    elif gtype == "MultiPolygon":
        decoded = []
        for polygon, poly_offsets in zip(coordinates, encode_offsets):
            decoded_poly = []
            for ring, offset in zip(polygon, poly_offsets):
                decoded_poly.append(decode_ring(ring, offset))
            decoded.append(decoded_poly)
        geometry["coordinates"] = decoded
    else:
        raise ValueError(f"Unsupported geometry type: {gtype}")

    geometry["UTF8Encoding"] = False
    return geometry


def lonlat_to_pixel(lon: float, lat: float, xmin: float, ymax: float, sx: float, sy: float) -> tuple[float, float]:
    px = (lon - xmin) / sx
    py = (ymax - lat) / sy
    return px, py


def polygon_bbox(rings: list[list[list[float]]]) -> tuple[int, int, int, int]:
    xs = []
    ys = []
    for ring in rings:
        for x, y in ring:
            xs.append(x)
            ys.append(y)
    return math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys))


def city_mask_and_stats(feature: dict, arr: np.ndarray, valid_mask: np.ndarray, meta: dict) -> dict:
    name = feature["properties"]["name"]
    geometry = feature["geometry"]
    width = meta["width"]
    height = meta["height"]
    sx = meta["sx"]
    sy = meta["sy"]
    xmin = meta["xmin"]
    ymax = meta["ymax"]

    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        raise ValueError(f"Unsupported geometry type: {geometry['type']}")

    all_pixel_polygons = []
    for polygon in polygons:
        pixel_rings = []
        for ring in polygon:
            pixel_ring = [lonlat_to_pixel(lon, lat, xmin, ymax, sx, sy) for lon, lat in ring]
            pixel_rings.append(pixel_ring)
        all_pixel_polygons.append(pixel_rings)

    min_x = width - 1
    min_y = height - 1
    max_x = 0
    max_y = 0
    for polygon in all_pixel_polygons:
        bx0, by0, bx1, by1 = polygon_bbox(polygon)
        min_x = min(min_x, bx0)
        min_y = min(min_y, by0)
        max_x = max(max_x, bx1)
        max_y = max(max_y, by1)

    min_x = max(0, min_x)
    min_y = max(0, min_y)
    max_x = min(width - 1, max_x)
    max_y = min(height - 1, max_y)

    crop_w = max_x - min_x + 1
    crop_h = max_y - min_y + 1

    mask_img = Image.new("L", (crop_w, crop_h), 0)
    draw = ImageDraw.Draw(mask_img)
    for polygon in all_pixel_polygons:
        outer = [(x - min_x, y - min_y) for x, y in polygon[0]]
        draw.polygon(outer, fill=1)
        for hole in polygon[1:]:
            hole_pts = [(x - min_x, y - min_y) for x, y in hole]
            draw.polygon(hole_pts, fill=0)

    city_mask = np.array(mask_img, dtype=bool)
    valid_crop = valid_mask[min_y : max_y + 1, min_x : max_x + 1]
    values = arr[min_y : max_y + 1, min_x : max_x + 1][city_mask & valid_crop]

    if values.size == 0:
        stats = {
            "city": name,
            "feature_id": feature.get("id", ""),
            "valid_pixels": 0,
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "std": None,
            "sum": None,
            "p05": None,
            "p25": None,
            "p75": None,
            "p95": None,
        }
    else:
        stats = {
            "city": name,
            "feature_id": feature.get("id", ""),
            "valid_pixels": int(values.size),
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "std": float(np.std(values)),
            "sum": float(np.sum(values)),
            "p05": float(np.percentile(values, 5)),
            "p25": float(np.percentile(values, 25)),
            "p75": float(np.percentile(values, 75)),
            "p95": float(np.percentile(values, 95)),
        }

    stats["bbox_px"] = f"{min_x},{min_y},{max_x},{max_y}"
    return stats


def render_city_preview(features: list[dict], meta: dict, output_png: str) -> None:
    width = meta["width"]
    height = meta["height"]
    sx = meta["sx"]
    sy = meta["sy"]
    xmin = meta["xmin"]
    ymax = meta["ymax"]

    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    palette = [
        (230, 57, 70),
        (29, 78, 137),
        (69, 123, 157),
        (42, 157, 143),
        (233, 196, 106),
        (244, 162, 97),
        (38, 70, 83),
        (106, 76, 147),
        (140, 94, 88),
        (87, 117, 144),
        (82, 121, 111),
        (188, 108, 37),
        (61, 64, 91),
        (150, 111, 214),
    ]

    for idx, feature in enumerate(features):
        geometry = feature["geometry"]
        if geometry["type"] == "Polygon":
            polygons = [geometry["coordinates"]]
        else:
            polygons = geometry["coordinates"]

        for polygon in polygons:
            outer = [lonlat_to_pixel(lon, lat, xmin, ymax, sx, sy) for lon, lat in polygon[0]]
            draw.polygon(outer, outline=palette[idx % len(palette)], fill=None)
            for hole in polygon[1:]:
                hole_pts = [lonlat_to_pixel(lon, lat, xmin, ymax, sx, sy) for lon, lat in hole]
                draw.polygon(hole_pts, outline=palette[idx % len(palette)], fill=None)

    canvas.thumbnail((1600, 1600))
    canvas.save(output_png)


def main() -> None:
    tif_path = r"E:\2026\0409地图\Fuelload_202602_NW.tif"
    map_js_path = r"E:\2026\guangxi.js"
    out_xlsx = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_stats.xlsx"
    out_csv = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_stats.csv"
    out_preview = r"E:\code\video-generator\tmp_guangxi_city_boundaries.png"

    with open(map_js_path, "r", encoding="utf-8") as f:
        js_text = f.read()
    geo = extract_map_json(js_text)

    for feature in geo["features"]:
        decode_geometry(feature["geometry"])

    with PILImage.open(tif_path) as img:
        arr = np.array(img, dtype=np.float32)
        tags = img.tag_v2
        width, height = img.size
        sx, sy, _ = tags[33550]
        _, _, _, xmin, ymax, _ = tags[33922]
        nodata = np.float32(float(tags.get(42113, -3.4028235e38)))

    valid_mask = arr != nodata
    meta = {
        "width": width,
        "height": height,
        "sx": float(sx),
        "sy": float(sy),
        "xmin": float(xmin),
        "ymax": float(ymax),
    }

    rows = []
    for feature in geo["features"]:
        rows.append(city_mask_and_stats(feature, arr, valid_mask, meta))
    rows.sort(key=lambda r: (r["city"] is None, r["city"]))

    with open(out_csv, "w", encoding="utf-8-sig") as f:
        headers = ["city", "feature_id", "valid_pixels", "min", "max", "mean", "median", "std", "sum", "p05", "p25", "p75", "p95", "bbox_px"]
        f.write(",".join(headers) + "\n")
        for row in rows:
            vals = []
            for h in headers:
                v = row[h]
                vals.append("" if v is None else str(v))
            f.write(",".join(vals) + "\n")

    render_city_preview(geo["features"], meta, out_preview)

    wb = Workbook()
    ws = wb.active
    ws.title = "city_stats"
    headers = ["city", "feature_id", "valid_pixels", "min", "max", "mean", "median", "std", "sum", "p05", "p25", "p75", "p95", "bbox_px"]
    ws.append(headers)
    for row in rows:
        ws.append([row[h] for h in headers])
    ws.freeze_panes = "A2"
    for col in ["A", "B", "N"]:
        ws.column_dimensions[col].width = 16
    for col in ["C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"]:
        ws.column_dimensions[col].width = 14

    ws2 = wb.create_sheet("summary")
    ws2.append(["metric", "value"])
    ws2.append(["city_count", len(rows)])
    ws2.append(["raster_file", tif_path])
    ws2.append(["boundary_file", map_js_path])
    ws2.append(["note", "Stats are calculated from valid raster pixels overlapped by each city polygon."])

    ws3 = wb.create_sheet("preview")
    xl_img = XLImage(out_preview)
    xl_img.width = 1100
    xl_img.height = 770
    ws3.add_image(xl_img, "A1")

    wb.save(out_xlsx)
    print(out_xlsx)
    print(out_csv)
    print(out_preview)


if __name__ == "__main__":
    main()
