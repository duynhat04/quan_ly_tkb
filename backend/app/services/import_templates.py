"""Sinh file Excel mẫu trống (có sheet Hướng dẫn và danh sách chọn ở các cột cố định giá trị)."""

from collections.abc import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.services.excel import write_table
from app.services.sheet_parser import SheetSpec

TEMPLATE_ROWS = 1000


def build_template(
    specs: Sequence[SheetSpec],
    title: str,
    intro: Sequence[str],
    rows_by_sheet: dict[str, list[list[object]]] | None = None,
) -> Workbook:
    """File mẫu; rows_by_sheet dùng khi sinh file dữ liệu mẫu (có sẵn dòng)."""
    wb = Workbook()
    guide = wb.active
    guide.title = "Hướng dẫn"
    guide["A1"] = title
    guide["A1"].font = Font(bold=True, size=14)
    line = 3
    for text in intro:
        guide.cell(row=line, column=1, value=text)
        line += 1
    line += 1
    for spec in specs:
        guide.cell(row=line, column=1, value=f"Sheet: {spec.name}").font = Font(bold=True)
        line += 1
        if spec.description:
            guide.cell(row=line, column=1, value=spec.description).font = Font(italic=True)
            line += 1
        for column in spec.columns:
            required = "Bắt buộc" if column.required else "Không bắt buộc"
            guide.cell(row=line, column=1, value=column.header)
            guide.cell(row=line, column=2, value=required)
            guide.cell(row=line, column=3, value=column.hint)
            line += 1
        line += 1
    guide.column_dimensions["A"].width = 26
    guide.column_dimensions["B"].width = 16
    guide.column_dimensions["C"].width = 70
    for row in guide.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    for spec in specs:
        ws = wb.create_sheet(spec.name)
        headers = [c.header + (" *" if c.required else "") for c in spec.columns]
        rows = (rows_by_sheet or {}).get(spec.name, [])
        write_table(ws, headers, rows, widths=[max(14, len(h) + 4) for h in headers])
        for index, column in enumerate(spec.columns, start=1):
            if not column.choices:
                continue
            letter = get_column_letter(index)
            validation = DataValidation(
                type="list",
                formula1='"' + ",".join(column.choices) + '"',
                allow_blank=True,
                showErrorMessage=False,  # vẫn cho gõ giá trị khác; hệ thống kiểm tra khi nhập
            )
            validation.add(f"{letter}2:{letter}{TEMPLATE_ROWS}")
            ws.add_data_validation(validation)
    return wb
