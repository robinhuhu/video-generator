import os
import shutil

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage


def main():
    src_xlsx = r"E:\2026\0409地图\广西山火强度综合计算表.xlsx"
    out_xlsx = r"E:\code\video-generator\广西山火强度综合计算表_归一化版.xlsx"
    map_png = r"E:\code\video-generator\广西山火强度四级分级图.png"

    shutil.copy2(src_xlsx, out_xlsx)
    wb = load_workbook(out_xlsx)
    ws = wb.worksheets[0]

    start_row = 2
    end_row = ws.max_row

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
        ws[f"H{r}"] = f'=IFERROR((C{r}-MIN($C${start_row}:$C${end_row}))/(MAX($C${start_row}:$C${end_row})-MIN($C${start_row}:$C${end_row}))*100,0)'
        ws[f"I{r}"] = f'=IFERROR((D{r}-MIN($D${start_row}:$D${end_row}))/(MAX($D${start_row}:$D${end_row})-MIN($D${start_row}:$D${end_row}))*100,0)'
        ws[f"J{r}"] = f'=IFERROR((E{r}-MIN($E${start_row}:$E${end_row}))/(MAX($E${start_row}:$E${end_row})-MIN($E${start_row}:$E${end_row}))*100,0)'
        ws[f"K{r}"] = f'=IFERROR((F{r}-MIN($F${start_row}:$F${end_row}))/(MAX($F${start_row}:$F${end_row})-MIN($F${start_row}:$F${end_row}))*100,0)'
        ws[f"L{r}"] = f'=IFERROR((G{r}-MIN($G${start_row}:$G${end_row}))/(MAX($G${start_row}:$G${end_row})-MIN($G${start_row}:$G${end_row}))*100,0)'
        ws[f"M{r}"] = (
            f'=H{r}*{weight_cells["fuel"]}+I{r}*{weight_cells["weather"]}+'
            f'J{r}*{weight_cells["trip"]}+K{r}*{weight_cells["event"]}+L{r}*{weight_cells["hot"]}'
        )
        ws[f"N{r}"] = (
            f'=IF(M{r}>=$R$11,"高强度",IF(M{r}>=$R$10,"较高强度",IF(M{r}>=$R$9,"中等强度","低强度")))'
        )

    ws["Q8"] = "分级方法"
    ws["R8"] = "按总体山火强度四分位分级"
    ws["Q9"] = "Q1阈值"
    ws["R9"] = f'=QUARTILE($M${start_row}:$M${end_row},1)'
    ws["Q10"] = "Q2阈值"
    ws["R10"] = f'=QUARTILE($M${start_row}:$M${end_row},2)'
    ws["Q11"] = "Q3阈值"
    ws["R11"] = f'=QUARTILE($M${start_row}:$M${end_row},3)'

    ws["Q13"] = "评分方法"
    ws["R13"] = "单项按最小值-最大值归一化，最高100，最低0"

    if "分级地图" in wb.sheetnames:
        del wb["分级地图"]
    map_ws = wb.create_sheet("分级地图")
    map_ws["A1"] = "广西各地市山火强度四级分级图"
    if os.path.exists(map_png):
        img = XLImage(map_png)
        img.width = 1200
        img.height = 800
        map_ws.add_image(img, "A3")

    wb.save(out_xlsx)
    print(out_xlsx)


if __name__ == "__main__":
    main()
