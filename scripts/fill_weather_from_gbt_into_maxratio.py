from openpyxl import load_workbook


def normalize_city_name(name: str) -> str:
    if not name:
        return ""
    return str(name).replace("市", "").strip()


def main():
    src_gbt = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT.xlsx"
    src_target = r"E:\code\video-generator\广西山火强度综合计算表_最大值比例版.xlsx"
    out_xlsx = r"E:\code\video-generator\广西山火强度综合计算表_最大值比例版_GBT天气.xlsx"

    wb_gbt = load_workbook(src_gbt, data_only=True)
    ws_gbt = wb_gbt.worksheets[1]
    gbt_map = {}
    for r in range(2, ws_gbt.max_row + 1):
        city = normalize_city_name(ws_gbt[f"A{r}"].value)
        total = ws_gbt[f"E{r}"].value
        if city:
            gbt_map[city] = total

    wb = load_workbook(src_target, data_only=False)
    ws = wb.worksheets[0]
    for r in range(2, ws.max_row + 1):
        city = normalize_city_name(ws[f"A{r}"].value)
        if city in gbt_map:
            ws[f"D{r}"] = gbt_map[city]

    if "说明_GBT天气" in wb.sheetnames:
        del wb["说明_GBT天气"]
    note = wb.create_sheet("说明_GBT天气")
    note.append(["项目", "内容"])
    note.append(["填入字段", "天气占比列（D列）"])
    note.append(["填入来源", "广西各市年度高火险分析结果_GBT.xlsx -> 各市火险汇总 -> 合计 (高火险天数)"])
    note.append(["说明", "该值已用于最大值比例归一化公式重新计算总体山火强度与四级等级。"])
    note.column_dimensions["A"].width = 20
    note.column_dimensions["B"].width = 100

    wb.save(out_xlsx)
    print(out_xlsx)


if __name__ == "__main__":
    main()
