import csv
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def load_fuel_stats(csv_path: str) -> list[dict]:
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out = []
    for row in rows:
        out.append(
            {
                "city": row["city"],
                "feature_id": row["feature_id"],
                "fuel_mean": float(row["mean"]),
                "fuel_sum": float(row["sum"]),
                "fuel_pixels": int(float(row["valid_pixels"])),
            }
        )
    return sorted(out, key=lambda x: x["city"])


def main() -> None:
    source_csv = r"E:\code\video-generator\Fuelload_202602_NW_guangxi_city_stats.csv"
    out_xlsx = r"E:\code\video-generator\广西山火强度综合计算表.xlsx"

    rows = load_fuel_stats(source_csv)

    wb = Workbook()
    ws = wb.active
    ws.title = "综合计算表"

    headers = [
        "地市",
        "行政区代码",
        "可燃物载量均值",
        "天气占比",
        "历史山火跳闸占比",
        "森林草原火灾事件占比",
        "火点数量占比",
        "可燃物得分",
        "天气得分",
        "跳闸得分",
        "火灾事件得分",
        "火点得分",
        "总体山火强度",
        "强度等级",
        "备注",
    ]
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    calc_fill = PatternFill("solid", fgColor="FFF2CC")
    input_fill = PatternFill("solid", fgColor="E2F0D9")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill

    start_row = 2
    end_row = start_row + len(rows) - 1

    for idx, row in enumerate(rows, start=start_row):
        ws[f"A{idx}"] = row["city"]
        ws[f"B{idx}"] = row["feature_id"]
        ws[f"C{idx}"] = row["fuel_mean"]
        ws[f"D{idx}"] = None
        ws[f"E{idx}"] = None
        ws[f"F{idx}"] = None
        ws[f"G{idx}"] = None

        # 0-100 min-max scores
        ws[f"H{idx}"] = f'=IFERROR((C{idx}-MIN($C${start_row}:$C${end_row}))/(MAX($C${start_row}:$C${end_row})-MIN($C${start_row}:$C${end_row}))*100,0)'
        ws[f"I{idx}"] = f'=IF(D{idx}="","",IFERROR((D{idx}-MIN($D${start_row}:$D${end_row}))/(MAX($D${start_row}:$D${end_row})-MIN($D${start_row}:$D${end_row}))*100,0))'
        ws[f"J{idx}"] = f'=IF(E{idx}="","",IFERROR((E{idx}-MIN($E${start_row}:$E${end_row}))/(MAX($E${start_row}:$E${end_row})-MIN($E${start_row}:$E${end_row}))*100,0))'
        ws[f"K{idx}"] = f'=IF(F{idx}="","",IFERROR((F{idx}-MIN($F${start_row}:$F${end_row}))/(MAX($F${start_row}:$F${end_row})-MIN($F${start_row}:$F${end_row}))*100,0))'
        ws[f"L{idx}"] = f'=IF(G{idx}="","",IFERROR((G{idx}-MIN($G${start_row}:$G${end_row}))/(MAX($G${start_row}:$G${end_row})-MIN($G${start_row}:$G${end_row}))*100,0))'

        ws[f"M{idx}"] = f'=IF(COUNTA(D{idx}:G{idx})<4,"",H{idx}*$Q$2+I{idx}*$Q$3+J{idx}*$Q$4+K{idx}*$Q$5+L{idx}*$Q$6)'
        ws[f"N{idx}"] = (
            f'=IF(M{idx}="","",IF(M{idx}>=80,"高强度",IF(M{idx}>=60,"较高",IF(M{idx}>=40,"中等",IF(M{idx}>=20,"较低","低")))))'
        )

    for row_idx in range(start_row, end_row + 1):
        for col in "DEFG":
            ws[f"{col}{row_idx}"].fill = input_fill
        for col in "HIJKLMN":
            ws[f"{col}{row_idx}"].fill = calc_fill

    widths = {
        "A": 12,
        "B": 12,
        "C": 14,
        "D": 14,
        "E": 16,
        "F": 18,
        "G": 14,
        "H": 12,
        "I": 12,
        "J": 12,
        "K": 12,
        "L": 12,
        "M": 14,
        "N": 12,
        "O": 18,
        "Q": 18,
        "R": 12,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"

    # Weight section
    ws["Q1"] = "权重设置"
    ws["Q1"].font = Font(bold=True)
    ws["Q2"] = 0.30
    ws["Q3"] = 0.25
    ws["Q4"] = 0.20
    ws["Q5"] = 0.15
    ws["Q6"] = 0.10
    ws["R2"] = "可燃物载量"
    ws["R3"] = "天气占比"
    ws["R4"] = "历史山火跳闸"
    ws["R5"] = "森林草原火灾事件"
    ws["R6"] = "火点数量"

    # Notes
    note = wb.create_sheet("说明")
    note.append(["项目", "内容"])
    note.append(["总体公式", "总体山火强度 = 0.30*可燃物得分 + 0.25*天气得分 + 0.20*跳闸得分 + 0.15*火灾事件得分 + 0.10*火点得分"])
    note.append(["标准化方法", "各项指标按各地市最小值-最大值进行 0~100 标准化"])
    note.append(["已自动填入", "可燃物载量均值来自现有 Fuelload 分市均值"])
    note.append(["需手工填写", "天气占比、历史山火跳闸占比、森林草原火灾事件占比、火点数量占比"])
    note.append(["等级划分", "80~100 高强度；60~80 较高；40~60 中等；20~40 较低；0~20 低"])
    note.append(["数据源", source_csv])
    note.column_dimensions["A"].width = 20
    note.column_dimensions["B"].width = 110

    wb.save(out_xlsx)
    print(out_xlsx)


if __name__ == "__main__":
    main()
