import shutil

from openpyxl import load_workbook


def temp_score_formula(r: int) -> str:
    return (
        f'=IF(C{r}<20,10,IF(C{r}<25,30,IF(C{r}<30,55,IF(C{r}<35,80,100))))'
    )


def rh_score_formula(r: int) -> str:
    return (
        f'=IF(D{r}>=80,10,IF(D{r}>=65,30,IF(D{r}>=50,55,IF(D{r}>=35,80,100))))'
    )


def wind_score_formula(r: int) -> str:
    return (
        f'=IF(E{r}<2,10,IF(E{r}<4,30,IF(E{r}<6,55,IF(E{r}<8,80,100))))'
    )


def dry_score_formula(r: int) -> str:
    return (
        f'=IF(F{r}>=10,0,IF(F{r}>=2,10,IF(G{r}<=1,20,IF(G{r}<=3,45,IF(G{r}<=5,70,100)))))'
    )


def main():
    src = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT_公式版_含等级.xlsx"
    out = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT_全公式版.xlsx"

    shutil.copy2(src, out)
    wb = load_workbook(out)

    ws_raw = wb.worksheets[2]
    start_row = 2
    end_row = ws_raw.max_row

    for r in range(start_row, end_row + 1):
        if not ws_raw[f"A{r}"].value:
            continue
        ws_raw[f"H{r}"] = temp_score_formula(r)
        ws_raw[f"I{r}"] = rh_score_formula(r)
        ws_raw[f"J{r}"] = wind_score_formula(r)
        ws_raw[f"K{r}"] = dry_score_formula(r)
        ws_raw[f"L{r}"] = f'=0.35*H{r}+0.30*I{r}+0.20*J{r}+0.15*K{r}'
        ws_raw[f"M{r}"] = f'=IF(L{r}<20,"1级 低",IF(L{r}<40,"2级 较低",IF(L{r}<60,"3级 较高",IF(L{r}<80,"4级 高","5级 极高"))))'
        ws_raw[f"N{r}"] = f'=L{r}>=60'

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
