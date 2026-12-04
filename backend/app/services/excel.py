"""Tiện ích ghi file Excel (.xlsx) trả về cho người dùng tải."""

from collections.abc import Iterable, Sequence
from datetime import datetime
from io import BytesIO
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.config import get_settings

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1D4ED8")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def local_now() -> datetime:
    return datetime.now(ZoneInfo(get_settings().app_tz))


def format_datetime(value: datetime | None) -> str:
    """dd/mm/yyyy HH:MM theo giờ Việt Nam."""
    if value is None:
        return ""
    return value.astimezone(ZoneInfo(get_settings().app_tz)).strftime("%d/%m/%Y %H:%M")


def write_table(
    ws: Worksheet,
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    start_row: int = 1,
    widths: Sequence[int] | None = None,
) -> int:
    """Ghi bảng có dòng tiêu đề tô màu; trả về số dòng cuối cùng đã ghi."""
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    row_number = start_row
    for row in rows:
        row_number += 1
        for col, value in enumerate(row, start=1):
            cell = ws.cell(row=row_number, column=col, value=value)
            cell.border = BORDER
    for col, header in enumerate(headers, start=1):
        width = widths[col - 1] if widths and col - 1 < len(widths) else max(12, len(header) + 4)
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    return row_number


def write_title(ws: Worksheet, title: str, subtitle: str | None = None) -> int:
    """Ghi tiêu đề ở đầu sheet; trả về dòng bắt đầu bảng."""
    ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=14)
    if subtitle:
        ws.cell(row=2, column=1, value=subtitle).font = Font(italic=True, color="555555")
        return 4
    return 3


def workbook_response(wb: Workbook, file_name: str) -> Response:
    buffer = BytesIO()
    wb.save(buffer)
    # Tên file có dấu: dùng filename* theo RFC 5987, kèm tên không dấu dự phòng
    ascii_name = file_name.encode("ascii", "ignore").decode() or "tep.xlsx"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(file_name)}"
    return Response(
        content=buffer.getvalue(),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": disposition},
    )
