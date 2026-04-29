import json
import re
from typing import Dict, List


GUANGXI_CITY_NAME_MAP = {
    "450100": "南宁",
    "450200": "柳州",
    "450300": "桂林",
    "450400": "梧州",
    "450500": "北海",
    "450600": "防城港",
    "450700": "钦州",
    "450800": "贵港",
    "450900": "玉林",
    "451000": "百色",
    "451100": "贺州",
    "451200": "河池",
    "451300": "来宾",
    "451400": "崇左",
}


def load_echarts_map_from_js(path: str) -> Dict:
    text = open(path, "r", encoding="utf-8").read()
    match = re.search(r"registerMap\(\s*['\"].+?['\"]\s*,", text, re.S)
    if not match:
        raise ValueError("未找到 echarts.registerMap(...)")
    brace_start = text.find("{", match.end())
    if brace_start < 0:
        raise ValueError("未找到地图 JSON 起始位置")
    brace_end = _find_matching_brace(text, brace_start)
    return json.loads(text[brace_start:brace_end + 1])


def feature_regions_from_echarts_map(echarts_map: Dict) -> List[Dict]:
    features = echarts_map.get("features") or []
    out = []
    for feature in features:
        geometry = feature.get("geometry") or {}
        coords = geometry.get("coordinates") or []
        offsets = geometry.get("encodeOffsets") or []
        polygons = _decode_geometry(geometry.get("type") or "", coords, offsets, bool(echarts_map.get("UTF8Encoding")))
        if not polygons:
            continue
        best_polygon = max(polygons, key=len)
        region_id = str(feature.get("id") or feature.get("properties", {}).get("adcode") or "")
        region_name = str(feature.get("properties", {}).get("name") or GUANGXI_CITY_NAME_MAP.get(region_id) or region_id)
        xs = [pt[0] for pt in best_polygon]
        ys = [pt[1] for pt in best_polygon]
        out.append(
            {
                "id": region_id,
                "name": region_name,
                "polygon": best_polygon,
                "label_pos": [sum(xs) / len(xs), sum(ys) / len(ys)],
            }
        )
    return _normalize_regions(out)


def _normalize_regions(regions: List[Dict]) -> List[Dict]:
    all_points = [pt for region in regions for pt in region.get("polygon", [])]
    if not all_points:
        return []
    min_x = min(pt[0] for pt in all_points)
    max_x = max(pt[0] for pt in all_points)
    min_y = min(pt[1] for pt in all_points)
    max_y = max(pt[1] for pt in all_points)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    normalized = []
    for region in regions:
        polygon = [[(x - min_x) / span_x, 1.0 - ((y - min_y) / span_y)] for x, y in region.get("polygon", [])]
        label_pos = region.get("label_pos") or [0.5, 0.5]
        normalized.append(
            {
                **region,
                "polygon": polygon,
                "label_pos": [(label_pos[0] - min_x) / span_x, 1.0 - ((label_pos[1] - min_y) / span_y)],
            }
        )
    return normalized


def _decode_geometry(geometry_type: str, coords, offsets, utf8: bool) -> List[List[List[float]]]:
    polygons = []
    if not coords:
        return polygons
    if str(geometry_type).lower() == "polygon":
        polygons.extend(_decode_polygon_group(coords, offsets, utf8))
        return polygons
    for idx, group in enumerate(coords):
        group_offsets = offsets[idx] if idx < len(offsets) else []
        polygons.extend(_decode_polygon_group(group, group_offsets, utf8))
    return polygons


def _decode_polygon_group(group, offsets, utf8: bool):
    polygons = []
    for idx, poly in enumerate(group):
        offset = offsets[idx] if idx < len(offsets) else [0, 0]
        polygons.append(_decode_polygon(poly, offset, utf8))
    return polygons


def _decode_polygon(encoded, offset, utf8: bool):
    if not utf8:
        return [[float(x), float(y)] for x, y in encoded]
    prev_x, prev_y = int(offset[0]), int(offset[1])
    points = []
    for idx in range(0, len(encoded), 2):
        x = ord(encoded[idx]) - 64
        y = ord(encoded[idx + 1]) - 64
        x = (x >> 1) ^ (-(x & 1))
        y = (y >> 1) ^ (-(y & 1))
        prev_x += x
        prev_y += y
        points.append([prev_x / 1024.0, prev_y / 1024.0])
    return points


def _find_matching_brace(text: str, start_index: int) -> int:
    depth = 0
    in_string = False
    escape = False
    quote_char = ""
    for index in range(start_index, len(text)):
        ch = text[index]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote_char:
                in_string = False
            continue
        if ch in {"'", '"'}:
            in_string = True
            quote_char = ch
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return index
    raise ValueError("地图 JSON 花括号未闭合")
