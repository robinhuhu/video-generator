import argparse
import csv
import json
import math
import os
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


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
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def aggregate_daily(hourly: dict) -> list[dict]:
    by_day = defaultdict(lambda: {"temp": [], "rh": [], "wind": [], "precip": []})
    times = hourly["time"]
    for i, ts in enumerate(times):
        day = ts.split("T")[0]
        by_day[day]["temp"].append(hourly["temperature_2m"][i])
        by_day[day]["rh"].append(hourly["relative_humidity_2m"][i])
        by_day[day]["wind"].append(hourly["wind_speed_10m"][i])
        by_day[day]["precip"].append(hourly["precipitation"][i])

    daily = []
    no_rain_days = 0
    for day in sorted(by_day.keys()):
        vals = by_day[day]
        tmax = max(vals["temp"])
        rhmin = min(vals["rh"])
        wmax = max(vals["wind"])
        p24 = sum(v for v in vals["precip"] if v is not None)
        if p24 < 0.1:
            no_rain_days += 1
        else:
            no_rain_days = 0
        daily.append(
            {
                "date": day,
                "tmax": tmax,
                "rhmin": rhmin,
                "wmax": wmax,
                "precip_24h": p24,
                "no_rain_days": no_rain_days,
            }
        )
    return daily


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


def compute_gbt_inspired_index(rec: dict) -> tuple[float, str]:
    # GB/T 36743-2018-inspired proxy:
    # use Tmax, RHmin, Wmax, and precipitation-free duration with rainfall correction semantics.
    s_t = score_piecewise_tmax(rec["tmax"])
    s_rh = score_piecewise_rh(rec["rhmin"])
    s_w = score_piecewise_wind(rec["wmax"])
    s_d = score_piecewise_dry(rec["no_rain_days"], rec["precip_24h"])

    index = 0.35 * s_t + 0.30 * s_rh + 0.20 * s_w + 0.15 * s_d

    if index < 20:
        level = "1级 低"
    elif index < 40:
        level = "2级 较低"
    elif index < 60:
        level = "3级 较高"
    elif index < 80:
        level = "4级 高"
    else:
        level = "5级 极高"
    return index, level


def save_outputs(raw: dict, daily: list[dict], out_xlsx: str, out_csv: str, meta: dict) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "日火险等级"

    headers = [
        "日期",
        "最高气温(℃)",
        "最小相对湿度(%)",
        "最大风速(m/s)",
        "24h降水(mm)",
        "连续无雨日",
        "温度分",
        "湿度分",
        "风速分",
        "干燥分",
        "森林火险天气指数",
        "森林火险等级",
    ]
    ws.append(headers)
    blue_fill = PatternFill("solid", fgColor="D9EAF7")
    yellow_fill = PatternFill("solid", fgColor="FFF2CC")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = blue_fill

    for rec in daily:
        s_t = score_piecewise_tmax(rec["tmax"])
        s_rh = score_piecewise_rh(rec["rhmin"])
        s_w = score_piecewise_wind(rec["wmax"])
        s_d = score_piecewise_dry(rec["no_rain_days"], rec["precip_24h"])
        idx, level = compute_gbt_inspired_index(rec)
        ws.append(
            [
                rec["date"],
                rec["tmax"],
                rec["rhmin"],
                rec["wmax"],
                rec["precip_24h"],
                rec["no_rain_days"],
                s_t,
                s_rh,
                s_w,
                s_d,
                idx,
                level,
            ]
        )

    for r in range(2, ws.max_row + 1):
        for col in ["G", "H", "I", "J", "K", "L"]:
            ws[f"{col}{r}"].fill = yellow_fill

    for col, width in {
        "A": 14,
        "B": 14,
        "C": 16,
        "D": 14,
        "E": 14,
        "F": 12,
        "G": 10,
        "H": 10,
        "I": 10,
        "J": 10,
        "K": 18,
        "L": 14,
    }.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"

    note = wb.create_sheet("说明")
    note.append(["项目", "内容"])
    note.append(["位置", f"{meta['city']} ({meta['latitude']}, {meta['longitude']})"])
    note.append(["数据源", "Open-Meteo Historical Weather API"])
    note.append(["时间范围", f"{meta['start_date']} 至 {meta['end_date']}"])
    note.append(["时区", meta["timezone"]])
    note.append(["设计口径", "按 GB/T 36743-2018 思路，使用最高气温、最小相对湿度、最大风速、连续无雨日构建日火险指数"])
    note.append(["重要说明", "这是一份 GB/T 36743-2018-inspired 计算表，侧重与国标思路保持一致；并非标准全文中的逐字公式复刻。"])
    note.append(["分级", "指数<20:1级低；20-40:2级较低；40-60:3级较高；60-80:4级高；>=80:5级极高"])
    note.append(["Open-Meteo变量", "temperature_2m, relative_humidity_2m, wind_speed_10m, precipitation"])
    note.column_dimensions["A"].width = 22
    note.column_dimensions["B"].width = 110

    raw_ws = wb.create_sheet("逐小时原始数据")
    raw_headers = ["time", "temperature_2m", "relative_humidity_2m", "wind_speed_10m", "precipitation"]
    raw_ws.append(raw_headers)
    for cell in raw_ws[1]:
        cell.font = Font(bold=True)
        cell.fill = blue_fill
    hourly = raw["hourly"]
    for i, ts in enumerate(hourly["time"]):
        raw_ws.append(
            [
                ts,
                hourly["temperature_2m"][i],
                hourly["relative_humidity_2m"][i],
                hourly["wind_speed_10m"][i],
                hourly["precipitation"][i],
            ]
        )
    for col, width in {"A": 20, "B": 16, "C": 20, "D": 16, "E": 14}.items():
        raw_ws.column_dimensions[col].width = width

    wb.save(out_xlsx)

    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for r in ws.iter_rows(min_row=2, values_only=True):
            writer.writerow(r)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--latitude", type=float, default=22.8167)
    parser.add_argument("--longitude", type=float, default=108.3167)
    parser.add_argument("--city", default="南宁市")
    parser.add_argument("--start-date", default="2026-04-01")
    parser.add_argument("--end-date", default="2026-04-12")
    parser.add_argument("--timezone", default="Asia/Shanghai")
    parser.add_argument("--out-xlsx", default=r"E:\code\video-generator\南宁市_每日森林火险等级计算表_GBT思路.xlsx")
    parser.add_argument("--out-csv", default=r"E:\code\video-generator\南宁市_每日森林火险等级计算表_GBT思路.csv")
    args = parser.parse_args()

    raw = fetch_open_meteo(args.latitude, args.longitude, args.start_date, args.end_date, args.timezone)
    daily = aggregate_daily(raw["hourly"])
    save_outputs(
        raw,
        daily,
        args.out_xlsx,
        args.out_csv,
        {
            "city": args.city,
            "latitude": args.latitude,
            "longitude": args.longitude,
            "start_date": args.start_date,
            "end_date": args.end_date,
            "timezone": args.timezone,
        },
    )
    print(args.out_xlsx)
    print(args.out_csv)


if __name__ == "__main__":
    main()
