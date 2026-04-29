import json
import math
import os
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


DOCX_PATH = r"E:\2026\0409地图\2023-2025年晴好天气日数及大风天气日数统计情况.docx"
OUT_XLSX = r"E:\code\video-generator\2023-2025年晴好天气及大风天气_县转市_面积加权汇总.xlsx"

CITY_ADCODE = {
    "南宁市": 450100,
    "柳州市": 450200,
    "桂林市": 450300,
    "梧州市": 450400,
    "北海市": 450500,
    "防城港市": 450600,
    "钦州市": 450700,
    "贵港市": 450800,
    "玉林市": 450900,
    "百色市": 451000,
    "贺州市": 451100,
    "河池市": 451200,
    "来宾市": 451300,
    "崇左市": 451400,
}

NAME_ALIAS = {
    "靖西县": "靖西市",
    "平果县": "平果市",
    "田阳县": "田阳区",
    "荔浦县": "荔浦市",
    "临桂县": "临桂区",
    "宜州市": "宜州区",
    "柳江县": "柳江区",
    "横县": "横州市",
    "武鸣县": "武鸣区",
    "邕宁县": "邕宁区",
}

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
EARTH_R = 6378137.0


def parse_docx_tables(docx_path: str):
    with zipfile.ZipFile(docx_path) as z:
        root = ET.fromstring(z.read("word/document.xml"))

    tables = []
    for tbl in root.findall(".//w:tbl", NS):
        rows = []
        current_city = ""
        tr_list = tbl.findall("./w:tr", NS)
        header = []
        for i, tr in enumerate(tr_list):
            cells = []
            for tc in tr.findall("./w:tc", NS):
                texts = [t.text for t in tc.findall(".//w:t", NS) if t.text]
                cells.append("".join(texts).strip())
            if i == 0:
                header = cells
                continue
            if cells and cells[0]:
                current_city = cells[0]
            rows.append(
                {
                    "city": current_city,
                    "county": cells[1],
                    "2023": float(cells[2]),
                    "2024": float(cells[3]),
                    "2025": float(cells[4]),
                    "total": float(cells[5]),
                }
            )
        tables.append({"header": header, "rows": rows})
    return tables


def fetch_city_features(adcode: int):
    url = f"https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json"
    with urllib.request.urlopen(url, timeout=60) as r:
        data = json.load(r)
    return data["features"]


def normalize_doc_name(name: str) -> str:
    return NAME_ALIAS.get(name, name)


def ring_area_m2(ring):
    area = 0.0
    pts = [(math.radians(x), math.radians(y)) for x, y in ring]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    for i in range(len(pts) - 1):
        lon1, lat1 = pts[i]
        lon2, lat2 = pts[i + 1]
        area += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return abs(area) * EARTH_R * EARTH_R / 2.0


def polygon_area_m2(coords):
    if not coords:
        return 0.0
    outer = ring_area_m2(coords[0])
    holes = sum(ring_area_m2(r) for r in coords[1:])
    return max(0.0, outer - holes)


def feature_area_m2(feature):
    geom = feature["geometry"]
    if geom["type"] == "Polygon":
        return polygon_area_m2(geom["coordinates"])
    if geom["type"] == "MultiPolygon":
        return sum(polygon_area_m2(poly) for poly in geom["coordinates"])
    return 0.0


def build_area_mapping(table_rows):
    city_groups = defaultdict(list)
    for row in table_rows:
        city_groups[row["city"]].append(row)

    mapping_rows = []
    city_weighted = {}

    for city, rows in city_groups.items():
        adcode = CITY_ADCODE[city]
        features = fetch_city_features(adcode)
        feature_area = {f["properties"]["name"]: feature_area_m2(f) for f in features}
        all_names = set(feature_area.keys())

        explicit_names = set()
        city_row = None
        for row in rows:
            if row["county"] == city:
                city_row = row
            else:
                explicit_names.add(normalize_doc_name(row["county"]))

        remainder_names = sorted(all_names - explicit_names)
        total_area = sum(feature_area.values())

        year_sums = {"2023": 0.0, "2024": 0.0, "2025": 0.0, "total": 0.0}

        for row in rows:
            if row["county"] == city:
                names = remainder_names
            else:
                names = [normalize_doc_name(row["county"])]
            area = sum(feature_area.get(n, 0.0) for n in names)
            share = area / total_area if total_area else 0.0
            for y in ["2023", "2024", "2025", "total"]:
                year_sums[y] += row[y] * share

            mapping_rows.append(
                {
                    "city": city,
                    "county_doc": row["county"],
                    "matched_units": "、".join(names),
                    "area_km2": area / 1_000_000,
                    "area_share": share,
                    "2023": row["2023"],
                    "2024": row["2024"],
                    "2025": row["2025"],
                    "total": row["total"],
                    "w_2023": row["2023"] * share,
                    "w_2024": row["2024"] * share,
                    "w_2025": row["2025"] * share,
                    "w_total": row["total"] * share,
                }
            )

        city_weighted[city] = {
            "2023": year_sums["2023"],
            "2024": year_sums["2024"],
            "2025": year_sums["2025"],
            "total": year_sums["total"],
        }

    return mapping_rows, city_weighted


def write_table_sheet(ws, title, rows):
    headers = ["市", "县", "2023年", "2024年", "2025年", "合计"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="D9EAF7")
    for row in rows:
        ws.append([row["city"], row["county"], row["2023"], row["2024"], row["2025"], row["total"]])
    ws.title = title
    for col, width in {"A": 12, "B": 20, "C": 10, "D": 10, "E": 10, "F": 10}.items():
        ws.column_dimensions[col].width = width


def write_area_sheet(ws, rows, title):
    headers = [
        "地市", "文档县名", "匹配行政单元", "面积(km2)", "面积占比",
        "2023年原值", "2024年原值", "2025年原值", "合计原值",
        "2023年加权值", "2024年加权值", "2025年加权值", "合计加权值",
    ]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="FFF2CC")
    for row in rows:
        ws.append([
            row["city"], row["county_doc"], row["matched_units"], row["area_km2"], row["area_share"],
            row["2023"], row["2024"], row["2025"], row["total"],
            row["w_2023"], row["w_2024"], row["w_2025"], row["w_total"],
        ])
    ws.title = title
    for col, width in {"A": 12, "B": 20, "C": 34, "D": 12, "E": 12, "F": 11, "G": 11, "H": 11, "I": 11, "J": 13, "K": 13, "L": 13, "M": 13}.items():
        ws.column_dimensions[col].width = width


def write_city_summary(ws, summary1, summary2):
    headers = [
        "地市",
        "晴好天气_2023", "晴好天气_2024", "晴好天气_2025", "晴好天气_面积加权合计",
        "大风天气_2023", "大风天气_2024", "大风天气_2025", "大风天气_面积加权合计",
    ]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E2F0D9")
    for city in CITY_ADCODE.keys():
        a = summary1[city]
        b = summary2[city]
        ws.append([
            city,
            round(a["2023"], 2), round(a["2024"], 2), round(a["2025"], 2), round(a["total"], 2),
            round(b["2023"], 2), round(b["2024"], 2), round(b["2025"], 2), round(b["total"], 2),
        ])
    ws.title = "地市面积加权汇总"
    for col, width in {"A": 12, "B": 12, "C": 12, "D": 12, "E": 16, "F": 12, "G": 12, "H": 12, "I": 16}.items():
        ws.column_dimensions[col].width = width


def write_note(ws):
    ws.title = "说明"
    ws.append(["项目", "内容"])
    rows = [
        ("数据来源", "原始表来自 DOCX 文档中的两张县级统计表；面积数据通过广西各市区县行政边界 GeoJSON 计算得到。"),
        ("汇总方法", "按县级行政单元面积占该地市总面积的比例，对县级日数进行加权平均，得到地市级结果。"),
        ("特别说明1", "文档中与地市同名的“县”行，按该市未单独列出的城区/区县剩余面积进行归并。"),
        ("特别说明2", "部分县名已按现行区划名称匹配，如：靖西县→靖西市、横县→横州市、柳江县→柳江区等。"),
    ]
    for r in rows:
        ws.append(list(r))
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 120


def main():
    tables = parse_docx_tables(DOCX_PATH)
    sunny_rows = tables[0]["rows"]
    windy_rows = tables[1]["rows"]

    sunny_area_rows, sunny_city = build_area_mapping(sunny_rows)
    windy_area_rows, windy_city = build_area_mapping(windy_rows)

    wb = Workbook()
    ws1 = wb.active
    write_table_sheet(ws1, "晴好天气_县级原表", sunny_rows)
    ws2 = wb.create_sheet()
    write_table_sheet(ws2, "大风天气_县级原表", windy_rows)
    ws3 = wb.create_sheet()
    write_area_sheet(ws3, sunny_area_rows, "晴好天气_面积占比计算")
    ws4 = wb.create_sheet()
    write_area_sheet(ws4, windy_area_rows, "大风天气_面积占比计算")
    ws5 = wb.create_sheet()
    write_city_summary(ws5, sunny_city, windy_city)
    ws6 = wb.create_sheet()
    write_note(ws6)

    wb.save(OUT_XLSX)
    print(OUT_XLSX)


if __name__ == "__main__":
    main()
