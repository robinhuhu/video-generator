import shutil

from openpyxl import load_workbook


def main():
    src = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT.xlsx"
    out = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT_公式版.xlsx"

    shutil.copy2(src, out)
    wb = load_workbook(out)
    ws = wb["各市火险汇总"]

    start_row = 2
    end_row = ws.max_row

    for r in range(start_row, end_row + 1):
        ws[f"E{r}"] = f'=SUM(B{r}:D{r})'
        ws[f"F{r}"] = f'=IFERROR(E{r}/MAX($E${start_row}:$E${end_row})*100,0)'

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
