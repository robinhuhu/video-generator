import shutil

from openpyxl import load_workbook


def main():
    src = r"E:\code\video-generator\2023-2025年晴好天气及大风天气_县转市_面积加权汇总.xlsx"
    out = r"E:\code\video-generator\2023-2025年晴好天气及大风天气_县转市_面积加权汇总_公式版.xlsx"

    shutil.copy2(src, out)
    wb = load_workbook(out)

    ws_sunny_calc = wb.worksheets[2]
    ws_windy_calc = wb.worksheets[3]
    ws_summary = wb.worksheets[4]

    # Build row spans in calc sheets
    def group_ranges(ws):
        groups = {}
        start = 2
        current = None
        for r in range(2, ws.max_row + 1):
            city = ws[f"A{r}"].value
            if current is None:
                current = city
                start = r
            elif city != current:
                groups[current] = (start, r - 1)
                current = city
                start = r
        if current is not None:
            groups[current] = (start, ws.max_row)
        return groups

    sunny_groups = group_ranges(ws_sunny_calc)
    windy_groups = group_ranges(ws_windy_calc)

    for r in range(2, ws_summary.max_row + 1):
        city = ws_summary[f"A{r}"].value
        if not city:
            continue

        s1, e1 = sunny_groups[city]
        s2, e2 = windy_groups[city]

        ws_summary[f"B{r}"] = f'=SUMPRODUCT((\'{ws_sunny_calc.title}\'!$A${s1}:$A${e1}=$A{r})*\'{ws_sunny_calc.title}\'!$J${s1}:$J${e1})'
        ws_summary[f"C{r}"] = f'=SUMPRODUCT((\'{ws_sunny_calc.title}\'!$A${s1}:$A${e1}=$A{r})*\'{ws_sunny_calc.title}\'!$K${s1}:$K${e1})'
        ws_summary[f"D{r}"] = f'=SUMPRODUCT((\'{ws_sunny_calc.title}\'!$A${s1}:$A${e1}=$A{r})*\'{ws_sunny_calc.title}\'!$L${s1}:$L${e1})'
        ws_summary[f"E{r}"] = f'=SUMPRODUCT((\'{ws_sunny_calc.title}\'!$A${s1}:$A${e1}=$A{r})*\'{ws_sunny_calc.title}\'!$M${s1}:$M${e1})'

        ws_summary[f"F{r}"] = f'=SUMPRODUCT((\'{ws_windy_calc.title}\'!$A${s2}:$A${e2}=$A{r})*\'{ws_windy_calc.title}\'!$J${s2}:$J${e2})'
        ws_summary[f"G{r}"] = f'=SUMPRODUCT((\'{ws_windy_calc.title}\'!$A${s2}:$A${e2}=$A{r})*\'{ws_windy_calc.title}\'!$K${s2}:$K${e2})'
        ws_summary[f"H{r}"] = f'=SUMPRODUCT((\'{ws_windy_calc.title}\'!$A${s2}:$A${e2}=$A{r})*\'{ws_windy_calc.title}\'!$L${s2}:$L${e2})'
        ws_summary[f"I{r}"] = f'=SUMPRODUCT((\'{ws_windy_calc.title}\'!$A${s2}:$A${e2}=$A{r})*\'{ws_windy_calc.title}\'!$M${s2}:$M${e2})'

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
