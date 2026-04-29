import shutil

from openpyxl import load_workbook


def main():
    src = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT_公式版.xlsx"
    out = r"E:\code\video-generator\广西各市年度高火险分析结果_GBT_公式版_含等级.xlsx"

    shutil.copy2(src, out)
    wb = load_workbook(out)
    ws = wb.worksheets[1]

    ws["G1"] = "风险等级"
    start_row = 2
    end_row = ws.max_row

    ws["I1"] = "分级方法"
    ws["J1"] = "按合计高火险天数四分位分级"
    ws["I2"] = "Q1阈值"
    ws["J2"] = f'=QUARTILE($E${start_row}:$E${end_row},1)'
    ws["I3"] = "Q2阈值"
    ws["J3"] = f'=QUARTILE($E${start_row}:$E${end_row},2)'
    ws["I4"] = "Q3阈值"
    ws["J4"] = f'=QUARTILE($E${start_row}:$E${end_row},3)'

    for r in range(start_row, end_row + 1):
        ws[f"G{r}"] = f'=IF(E{r}>=$J$4,"高风险",IF(E{r}>=$J$3,"较高风险",IF(E{r}>=$J$2,"中等风险","低风险")))'

    wb.save(out)
    print(out)


if __name__ == "__main__":
    main()
