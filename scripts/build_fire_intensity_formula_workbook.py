import json
import os
import shutil

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage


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


def main():
    src_xlsx = r"E:\2026\0409地图\广西山火强度综合计算表.xlsx"
    formula_xlsx = r"E:\code\video-generator\广西山火强度综合计算表_公式版_v3.xlsx"
    map_png = r"E:\code\video-generator\广西山火强度四级分级图.png"

    shutil.copy2(src_xlsx, formula_xlsx)
    wb = load_workbook(formula_xlsx)
    ws = wb.worksheets[0]

    start_row = 2
    end_row = ws.max_row

    # Weight section lives at P/Q in the current workbook.
    weight_cells = {
        "fuel": "$P$2",
        "weather": "$P$3",
        "trip": "$P$4",
        "event": "$P$5",
        "hot": "$P$6",
    }

    for r in range(start_row, end_row + 1):
        if not ws[f"A{r}"].value:
            continue
        ws[f"H{r}"] = f'=IFERROR(C{r}/SUM($C${start_row}:$C${end_row})*100,0)'
        ws[f"I{r}"] = f'=IFERROR(D{r}/SUM($D${start_row}:$D${end_row})*100,0)'
        ws[f"J{r}"] = f'=IFERROR(E{r}/SUM($E${start_row}:$E${end_row})*100,0)'
        ws[f"K{r}"] = f'=IFERROR(F{r}/SUM($F${start_row}:$F${end_row})*100,0)'
        ws[f"L{r}"] = f'=IFERROR(G{r}/SUM($G${start_row}:$G${end_row})*100,0)'
        ws[f"M{r}"] = (
            f'=H{r}*{weight_cells["fuel"]}+I{r}*{weight_cells["weather"]}+'
            f'J{r}*{weight_cells["trip"]}+K{r}*{weight_cells["event"]}+L{r}*{weight_cells["hot"]}'
        )
        ws[f"N{r}"] = (
            f'=IF(M{r}>=$R$11,"高强度",IF(M{r}>=$R$10,"较高强度",IF(M{r}>=$R$9,"中等强度","低强度")))'
        )

    ws["Q8"] = "分级方法"
    ws["R8"] = "按总体山火强度四分位分级"
    # Use the older QUARTILE function for better compatibility with WPS/older Excel builds.
    ws["Q9"] = "Q1阈值"
    ws["R9"] = f'=QUARTILE($M${start_row}:$M${end_row},1)'
    ws["Q10"] = "Q2阈值"
    ws["R10"] = f'=QUARTILE($M${start_row}:$M${end_row},2)'
    ws["Q11"] = "Q3阈值"
    ws["R11"] = f'=QUARTILE($M${start_row}:$M${end_row},3)'

    # Add map sheet if not present; keep current static map image for convenience.
    if "分级地图" in wb.sheetnames:
        del wb["分级地图"]
    map_ws = wb.create_sheet("分级地图")
    map_ws["A1"] = "广西各地市山火强度四级分级图"
    if os.path.exists(map_png):
        img = XLImage(map_png)
        img.width = 1200
        img.height = 800
        map_ws.add_image(img, "A3")

    wb.save(formula_xlsx)
    print(formula_xlsx)


if __name__ == "__main__":
    main()
