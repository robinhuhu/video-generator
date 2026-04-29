from openpyxl import load_workbook


def main():
    src = r"E:\code\video-generator\广西山火强度综合计算表_最大值比例版_GBT天气.xlsx"
    out = r"E:\code\video-generator\广西山火强度综合计算表_最大值比例版_GBT天气_结果版.xlsx"

    wb = load_workbook(src, data_only=False)
    ws = wb.worksheets[0]

    # Read weights
    wf = float(ws["P2"].value or 0.3)
    ww = float(ws["P3"].value or 0.25)
    wt = float(ws["P4"].value or 0.2)
    we = float(ws["P5"].value or 0.15)
    wh = float(ws["P6"].value or 0.1)

    rows = []
    for r in range(2, ws.max_row + 1):
        city = ws[f"A{r}"].value
        if city:
            rows.append(
                {
                    "row": r,
                    "city": city,
                    "fuel": float(ws[f"C{r}"].value or 0),
                    "weather": float(ws[f"D{r}"].value or 0),
                    "trip": float(ws[f"E{r}"].value or 0),
                    "event": float(ws[f"F{r}"].value or 0),
                    "hot": float(ws[f"G{r}"].value or 0),
                }
            )

    max_fuel = max(x["fuel"] for x in rows) if rows else 0
    max_weather = max(x["weather"] for x in rows) if rows else 0
    max_trip = max(x["trip"] for x in rows) if rows else 0
    max_event = max(x["event"] for x in rows) if rows else 0
    max_hot = max(x["hot"] for x in rows) if rows else 0

    for x in rows:
        x["fuel_score"] = x["fuel"] / max_fuel * 100 if max_fuel else 0
        x["weather_score"] = x["weather"] / max_weather * 100 if max_weather else 0
        x["trip_score"] = x["trip"] / max_trip * 100 if max_trip else 0
        x["event_score"] = x["event"] / max_event * 100 if max_event else 0
        x["hot_score"] = x["hot"] / max_hot * 100 if max_hot else 0
        x["total"] = (
            x["fuel_score"] * wf
            + x["weather_score"] * ww
            + x["trip_score"] * wt
            + x["event_score"] * we
            + x["hot_score"] * wh
        )

    totals = sorted(x["total"] for x in rows)
    n = len(totals)
    q1 = totals[(n - 1) // 4]
    q2 = totals[(n - 1) // 2]
    q3 = totals[((n - 1) * 3) // 4]

    for x in rows:
        if x["total"] >= q3:
            level = "高强度"
        elif x["total"] >= q2:
            level = "较高强度"
        elif x["total"] >= q1:
            level = "中等强度"
        else:
            level = "低强度"

        r = x["row"]
        ws[f"H{r}"] = x["fuel_score"]
        ws[f"I{r}"] = x["weather_score"]
        ws[f"J{r}"] = x["trip_score"]
        ws[f"K{r}"] = x["event_score"]
        ws[f"L{r}"] = x["hot_score"]
        ws[f"M{r}"] = x["total"]
        ws[f"N{r}"] = level

    ws["R9"] = q1
    ws["R10"] = q2
    ws["R11"] = q3

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
