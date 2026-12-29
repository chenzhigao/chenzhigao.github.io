"""多个 Excel 月报纵向合并。用 Python 3.12 和 openpyxl 3.1.5 测试。"""
import sys
from collections import Counter
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
# 只列入人工确认过的同义表头。每个文件都必须有这三类字段。
NAMES = {
    "订单号": ("订单号", "订单编号", "单号"),
    "门店": ("门店", "门店名称"),
    "实收金额": ("实收金额", "实收（元）", "实收"),
}


def cents(value):
    if type(value) not in (int, float):
        raise ValueError("实收金额必须是数值，不能留空或填文本")
    n = Decimal(str(value)) * 100
    if not n.is_finite() or n != n.to_integral_value():
        raise ValueError("实收金额须精确到分，不自动四舍五入")
    return int(n)


def records(path):
    try:
        book = load_workbook(path, data_only=False, keep_links=False)
    except Exception as exc:
        raise ValueError(f"{path.name} 无法打开，请检查格式、加密或文件损坏") from exc
    try:
        if len(book.sheetnames) != 1 or len(book.worksheets) != 1:
            raise ValueError(f"{path.name} 需要恰好一个工作表")
        sheet = book.worksheets[0]
        if sheet.merged_cells.ranges:
            raise ValueError(f"{path.name} 含合并单元格，请先整理为一行一笔的明细")
        rows = sheet.iter_rows()
        header = [str(c.value or "").strip() for c in next(rows, ())]
        positions = []
        for field, aliases in NAMES.items():
            hits = [i for i, name in enumerate(header) if name in aliases]
            if len(hits) != 1:
                raise ValueError(f"{path.name} 第 1 行的“{field}”列缺失或不唯一")
            positions.append(hits[0])
        if any(name and i not in positions for i, name in enumerate(header)):
            raise ValueError(f"{path.name} 存在未映射的列，请先核对表头")
        found = []
        for n, cells in enumerate(rows, 2):
            if all(c.value is None for c in cells):
                continue
            where = f"{path.name} / {sheet.title} / 第 {n} 行"
            if any(c.data_type in ("f", "e") for c in cells):
                raise ValueError(f"{where} 含公式或错误值，请核对后粘贴为值")
            if any(c.value is not None and i not in positions for i, c in enumerate(cells)):
                raise ValueError(f"{where} 存在无表头的数据")
            order, store, amount = (cells[i].value for i in positions)
            if any(x is not None and not isinstance(x, str) for x in (order, store)):
                raise ValueError(f"{where} 订单号和门店请使用文本，注意前导零")
            try:
                money = cents(amount)
            except ValueError as exc:
                raise ValueError(f"{where} {exc}") from exc
            found.append(((order or "").strip(), (store or "").strip(), money,
                          path.name, sheet.title, n))
        if not found:
            raise ValueError(f"{path.name} 只有表头，没有明细")
        return found
    finally:
        book.close()


def classify(rows):
    # 本例假设一个订单只有一笔实收，编号跨所有月报唯一。
    counts = Counter(r[0] for r in rows if r[0])
    accepted, pending = [], []
    for row in rows:
        order, store = row[:2]
        issues = []
        if not order:
            issues.append("缺订单号")
        elif counts[order] > 1:
            issues.append("订单号重复")
        if not store:
            issues.append("缺门店")
        if issues:
            pending.append((*row, "、".join(issues)))
        else:
            accepted.append(row)
    return accepted, pending


def audit(source, accepted, pending):
    totals = [sum(r[2] for r in group) for group in (source, accepted, pending)]
    row_gap = len(source) - len(accepted) - len(pending)
    gap = totals[0] - totals[1] - totals[2]
    if row_gap or gap:
        raise ValueError("行数或金额不平，已停止输出")
    return [len(source), len(accepted), len(pending),
            *(v / 100 for v in totals), row_gap, gap / 100]


def write_sheet(book, title, heads, values, widths, amount_cols):
    sheet = book.create_sheet(title)
    sheet.append(heads)
    for index, row in enumerate(values, 2):
        sheet.append(row)
        for i, value in enumerate(row, 1):
            if isinstance(value, str):
                sheet.cell(index, i).data_type = "s"  # 原文按文本保存
    for i, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    last = sheet.max_row
    for row in sheet:
        for c in row:
            if c.row == 1:
                c.fill = PatternFill("solid", fgColor="D9EFE8")
                c.font = Font(bold=True, color="124D42")
                c.alignment = Alignment(horizontal="center", vertical="center")
            else:
                numeric = c.data_type == "n"
                c.alignment = Alignment(horizontal="right" if numeric else "left", indent=1)
                if c.column in amount_cols:
                    c.number_format = '#,##0.00'
                if title == "核对" and c.row == last:
                    c.fill = PatternFill("solid", fgColor="EDF6F2")
                    c.font = Font(bold=True, color="124D42")
    sheet.row_dimensions[1].height = 24
    sheet.freeze_panes = "A2"
    if title != "核对":
        sheet.auto_filter.ref = sheet.dimensions


def main():
    if sys.argv[1:] not in ([], ["repeat"]):
        raise ValueError("用法：python merge_excel.py 或 python merge_excel.py repeat")
    group = "repeat" if sys.argv[1:] else "input"
    folder = BASE / group
    output = BASE / f"{group}_合并.xlsx"
    if output.exists():
        raise ValueError(f"{output.name} 已存在，请先移走旧结果")
    if not folder.is_dir():
        raise ValueError(f"请在脚本旁创建 {group} 文件夹")
    files = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.name.startswith("~$"):
            continue
        if p.suffix.lower() != ".xlsx" or p.is_symlink():
            raise ValueError(f"只接收普通 .xlsx 文件，请先移出 {p.name}")
        files.append(p)
    if not files:
        raise ValueError(f"{group} 里没有可合并的 .xlsx 文件")
    source = [row for path in files for row in records(path)]
    if len(source) > 1048575 or sum(abs(r[2]) for r in source) >= 10**15:
        raise ValueError("行数或金额超出演示脚本的处理范围")
    accepted, pending = classify(source)
    summary = []
    groups = (source, accepted, pending)
    for path in files:
        per_file = [[r for r in rows if r[3] == path.name] for rows in groups]
        summary.append([path.name, *audit(*per_file)])
    totals = audit(*groups)
    summary.append(["合计", *totals])

    book = Workbook()
    book.remove(book.active)
    write_sheet(book, "核对", ["来源文件", "源行数", "明细行数", "待核对行数",
                "源金额（元）", "明细金额（元）", "待核对金额（元）", "行数差", "金额差（元）"],
                summary, [28, 12, 14, 16, 20, 21, 23, 12, 18], {5, 6, 7, 9})
    heads = ["订单号", "门店", "实收金额（元）", "来源文件", "工作表", "原行号"]
    for label, rows, last in [("合并明细", accepted, []), ("待核对", pending, ["原因"])]:
        values = ([r[0], r[1], r[2] / 100, *r[3:]] for r in rows)
        write_sheet(book, label, heads + last, values, [20, 18, 21, 28, 20, 12, 32], {3})

    data = BytesIO()
    book.save(data)
    with output.open("xb") as f:
        f.write(data.getvalue())
    print(f"{len(files)} 份月报，{totals[0]} 行 = 明细 {totals[1]} 行 + 待核对 {totals[2]} 行")
    print(f"{totals[3]:,.2f} 元 = {totals[4]:,.2f} 元 + {totals[5]:,.2f} 元")
    print(f"已生成 {output.name}，请查看核对表和待核对表。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as err:
        raise SystemExit(f"停止：{err}") from None
