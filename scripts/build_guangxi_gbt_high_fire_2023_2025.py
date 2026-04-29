import csv
import json
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font


CITY_COORDS = [
    ("南宁", 22.8167, 108.3167),
    ("柳州", 24.3264, 109.4286),
    ("桂林", 25.2736, 110.2900),
    ("梧州", 23.4769, 111.2790),
    ("北海", 21.4733, 109.1193),
    ("防城港", 21.6146, 108.3455),
    ("钦州", 21.9500, 108.6167),
    ("贵港", 23.0938, 109.6092),
    ("玉林", 22.6333, 110.1500),
    ("百色", 23.9022, 106.6188),
    ("贺州", 24.4033, 111.5672),
    ("河池", 24.6959, 108.0621),
    ("来宾", 23.7338, 109.2298),
    ("崇左", 22.4041, 107.3539),
]


def fetch_open_meteo(latitude: float, longitude: float, start_date: str, end_date: str, timezone: str) -> dict:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation",
        "timezone": timezone,
    }
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=90) as r:
        return json.load(r)


def aggregate_daily(hourly: dict) -> list[dict]:
    by_day = defaultdict(lambda: {"temp": [], "rh": [], "wind": [], "precip": []})
    for i, ts in enumerate(hourly["time"]):
        day = ts.split("T")[0]
        by_day[day]["temp"].append(hourly["temperature_2m"][i])
        by_day[day]["rh"].append(hourly["relative_humidity_2m"][i])
        by_day[day]["wind"].append(hourly["wind_speed_10m"][i])
        by_day[day]["precip"].append(hourly["precipitation"][i])

    out = []
    no_rain_days = 0
    for day in sorted(by_day):
        vals = by_day[day]
        tmax = max(vals["temp"])
        rhmin = min(vals["rh"])
        wmax = max(vals["wind"])
        p24 = sum(v for v in vals["precip"] if v is not None)
        if p24 < 0.1:
            no_rain_days += 1
        else:
            no_rain_days = 0
        out.append(
            {
                "date": day,
                "tmax": tmax,
                "rhmin": rhmin,
                "wmax": wmax,
                "precip_24h": p24,
                "no_rain_days": no_rain_days,
            }
        )
    return out


def score_piecewise_tmax(t: float) -> int:
    if t < 20:
        return 10
    if t < 25:
        return 30
    if t < 30:
        return 55
    if t < 35:
        return 80
    return 100


def score_piecewise_rh(rh: float) -> int:
    if rh >= 80:
        return 10
    if rh >= 65:
        return 30
    if rh >= 50:
        return 55
    if rh >= 35:
        return 80
    return 100


def score_piecewise_wind(w: float) -> int:
    if w < 2:
        return 10
    if w < 4:
        return 30
    if w < 6:
        return 55
    if w < 8:
        return 80
    return 100


def score_piecewise_dry(days: int, precip_24h: float) -> int:
    if precip_24h >= 10:
        return 0
    if precip_24h >= 2:
        return 10
    if days <= 1:
        return 20
    if days <= 3:
        return 45
    if days <= 5:
        return 70
    return 100


def compute_index_and_level(rec: dict) -> tuple[float, str]:
    s_t = score_piecewise_tmax(rec["tmax"])
    s_rh = score_piecewise_rh(rec["rhmin"])
    s_w = score_piecewise_wind(rec["wmax"])
    s_d = score_piecewise_dry(rec["no_rain_days"], rec["precip_24h"])
    idx = 0.35 * s_t + 0.30 * s_rh + 0.20 * s_w + 0.15 * s_d
    if idx < 20:
        level = "1级 低"
    elif idx < 40:
        level = "2级 较低"
    elif idx < 60:
        level = "3级 较高"
    elif idx < 80:
        level = "4级 高"
    else:
        level = "5级 极高"
    return idx, level


def year_from_date(date_str: str) -> int:
    return int(date_str[:4])


def main():
    start_date = "2023-01-01"
    end_date = "2025-12-31"
    timezone = "Asia/Shanghai"
    out_xlsx = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT.xlsx"
    out_csv = r"E:\code\video-generator\广西各市年度高火险逐日数据_GBT.csv"

    all_daily_rows = []
    summary = {}

    for idx, (city, lat, lon) in enumerate(CITY_COORDS, start=1):
        data = fetch_open_meteo(lat, lon, start_date, end_date, timezone)
        daily = aggregate_daily(data["hourly"])
        yearly = {2023: 0, 2024: 0, 2025: 0}

        for rec in daily:
            idx_value, level = compute_index_and_level(rec)
            is_high = idx_value >= 60  # 4级及以上定义为高火险天
            year = year_from_date(rec["date"])
            if is_high and year in yearly:
                yearly[year] += 1
            all_daily_rows.append(
                {
                    "date": rec["date"],
                    "city": city,
                    "tmax": rec["tmax"],
                    "rhmin": rec["rhmin"],
                    "wmax": rec["wmax"],
                    "precip_24h": rec["precip_24h"],
                    "no_rain_days": rec["no_rain_days"],
                    "temp_score": score_piecewise_tmax(rec["tmax"]),
                    "rh_score": score_piecewise_rh(rec["rhmin"]),
                    "wind_score": score_piecewise_wind(rec["wmax"]),
                    "dry_score": score_piecewise_dry(rec["no_rain_days"], rec["precip_24h"]),
                    "gbt_index": idx_value,
                    "level": level,
                    "is_high_fire": is_high,
                }
            )

        total = yearly[2023] + yearly[2024] + yearly[2025]
        summary[city] = {
            "2023": yearly[2023],
            "2024": yearly[2024],
            "2025": yearly[2025],
            "total": total,
        }
        time.sleep(0.2)

    max_total = max(v["total"] for v in summary.values()) if summary else 0
    for city in summary:
        summary[city]["score"] = round(summary[city]["total"] / max_total * 100, 2) if max_total else 0

    wb = Workbook()

    ws1 = wb.active
    ws1.title = "计算引擎与公式说明"
    ws1.append(["解释项", "详细内容"])
    ws1.append(["核心评价指标", "GB/T 36743-2018 思路下的森林火险天气等级日指数（代理实现）"])
    ws1.append(["数据来源", "Open-Meteo Archive API（逐小时 temperature_2m、relative_humidity_2m、wind_speed_10m、precipitation）"])
    ws1.append(["计算起点", f"{start_date} 开始"])
    ws1.append(["火险气象计算方法", "按日汇总逐小时数据，提取当日最高气温、最小相对湿度、最大风速、24h降水量和连续无雨日；再按 GB/T 36743-2018 的核心思路构建日火险指数：0.35*温度分 + 0.30*湿度分 + 0.20*风速分 + 0.15*干燥分。"])
    ws1.append(["高火险天数统计标准", "将日火险指数 >= 60 的日期认定为高火险天，对应 4级（高）及以上等级。"])
    ws1.append(["天气得分换算", "将14个地市中高火险天数最多者作为满分（100分），其余地市依比例折算，得到百分制火险归一化得分。"])
    for c in ws1[1]:
        c.font = Font(bold=True)
    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 120

    ws2 = wb.create_sheet("各市火险汇总")
    ws2.append(["地市", "2023", "2024", "2025", "合计 (高火险天数)", "火险归一化得分 (百分制)"])
    for city, *_ in CITY_COORDS:
        rec = summary[city]
        ws2.append([city, rec["2023"], rec["2024"], rec["2025"], rec["total"], rec["score"]])
    for c in ws2[1]:
        c.font = Font(bold=True)
    for col, width in {"A": 12, "B": 10, "C": 10, "D": 10, "E": 18, "F": 18}.items():
        ws2.column_dimensions[col].width = width

    ws3 = wb.create_sheet("逐日气象原始数据")
    headers = [
        "日期",
        "地市",
        "最高气温(℃)",
        "最小相对湿度(%)",
        "最大风速(m/s)",
        "当日总降水量(mm)",
        "连续无雨日",
        "温度分",
        "湿度分",
        "风速分",
        "干燥分",
        "GB/T思路火险指数",
        "火险等级",
        "是否为高火险天(>=4级)",
    ]
    ws3.append(headers)
    for row in all_daily_rows:
        ws3.append(
            [
                datetime.strptime(row["date"], "%Y-%m-%d"),
                row["city"],
                row["tmax"],
                row["rhmin"],
                row["wmax"],
                row["precip_24h"],
                row["no_rain_days"],
                row["temp_score"],
                row["rh_score"],
                row["wind_score"],
                row["dry_score"],
                row["gbt_index"],
                row["level"],
                row["is_high_fire"],
            ]
        )
    for c in ws3[1]:
        c.font = Font(bold=True)
    widths = {
        "A": 14, "B": 10, "C": 14, "D": 16, "E": 14, "F": 16, "G": 12,
        "H": 10, "I": 10, "J": 10, "K": 10, "L": 16, "M": 12, "N": 18
    }
    for col, width in widths.items():
        ws3.column_dimensions[col].width = width
    ws3.freeze_panes = "A2"

    wb.save(out_xlsx)

    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in all_daily_rows:
            writer.writerow(
                [
                    row["date"],
                    row["city"],
                    row["tmax"],
                    row["rhmin"],
                    row["wmax"],
                    row["precip_24h"],
                    row["no_rain_days"],
                    row["temp_score"],
                    row["rh_score"],
                    row["wind_score"],
                    row["dry_score"],
                    row["gbt_index"],
                    row["level"],
                    row["is_high_fire"],
                ]
            )

    print(out_xlsx)
    print(out_csv)


if __name__ == "__main__":
    main()
