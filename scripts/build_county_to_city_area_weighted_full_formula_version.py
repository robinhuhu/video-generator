import shutil

from openpyxl import load_workbook


def main():
    src = r"E:\code\video-generator\2023-2025年晴好天气及大风天气_县转市_面积加权汇总_公式版.xlsx"
    out = r"E:\code\video-generator\2023-2025年晴好天气及大风天气_县转市_面积加权汇总_全公式版.xlsx"

    shutil.copy2(src, out)
    wb = load_workbook(out)

    # 0: 晴好天气_县级原表
    # 1: 大风天气_县级原表
    # 2: 晴好天气_面积占比计算
    # 3: 大风天气_面积占比计算
    ws_sunny_raw = wb.worksheets[0]
    ws_windy_raw = wb.worksheets[1]
    ws_sunny_calc = wb.worksheets[2]
    ws_windy_calc = wb.worksheets[3]

    def apply_formula(calc_ws, raw_ws):
        # Row-by-row same order between raw and calc sheets
        start_row = 2
        end_row = calc_ws.max_row
        for r in range(start_row, end_row + 1):
            calc_ws[f"F{r}"] = f"='{raw_ws.title}'!C{r}"
            calc_ws[f"G{r}"] = f"='{raw_ws.title}'!D{r}"
            calc_ws[f"H{r}"] = f"='{raw_ws.title}'!E{r}"
            calc_ws[f"I{r}"] = f"='{raw_ws.title}'!F{r}"
            calc_ws[f"J{r}"] = f"=F{r}*E{r}"
            calc_ws[f"K{r}"] = f"=G{r}*E{r}"
            calc_ws[f"L{r}"] = f"=H{r}*E{r}"
            calc_ws[f"M{r}"] = f"=I{r}*E{r}"

    apply_formula(ws_sunny_calc, ws_sunny_raw)
    apply_formula(ws_windy_calc, ws_windy_raw)

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
