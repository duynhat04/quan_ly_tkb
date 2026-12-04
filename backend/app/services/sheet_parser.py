"""Đọc sheet Excel theo mô tả cột, chuyển giá trị và báo lỗi theo từng dòng.

Dữ liệu thô của mỗi ô được giữ dưới dạng chuỗi để lưu vào bản xem trước (JSON),
khi bấm "Ghi vào CSDL" hệ thống đọc và kiểm tra lại từ chuỗi đó.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.models.enums import DaySession, RoomType, SchoolLevel
from app.services.accounts import plain_key


class CellError(ValueError):
    """Giá trị một ô không hợp lệ; thông điệp là câu tiếng Việt."""


Converter = Callable[[str], Any]


@dataclass
class Column:
    key: str
    header: str
    convert: Converter | None = None
    required: bool = False
    hint: str = ""  # mô tả trong sheet Hướng dẫn
    choices: list[str] | None = None  # danh sách chọn trong file mẫu


@dataclass
class SheetSpec:
    name: str
    columns: list[Column]
    description: str = ""

    def column(self, key: str) -> Column:
        return next(c for c in self.columns if c.key == key)


@dataclass
class Issue:
    sheet: str
    row: int  # số dòng trong Excel; 0 = lỗi của cả sheet
    column: str | None
    message: str
    severity: str = "error"  # error | warning

    def as_dict(self) -> dict[str, Any]:
        return {
            "sheet": self.sheet,
            "row": self.row,
            "column": self.column,
            "message": self.message,
            "severity": self.severity,
        }


@dataclass
class ParsedRow:
    row: int
    raw: dict[str, str | None]
    data: dict[str, Any] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def has_error(self) -> bool:
        return any(issue.severity == "error" for issue in self.issues)


# ---------- Chuyển giá trị ô thành chuỗi ----------


def cell_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "x" if value else None
    if isinstance(value, datetime):
        if value.hour or value.minute:
            return value.strftime("%H:%M")
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text or None


# ---------- Bộ chuyển đổi ----------


def to_text(max_length: int) -> Converter:
    def convert(value: str) -> str:
        value = re.sub(r"\s+", " ", value).strip()
        if len(value) > max_length:
            raise CellError(f"dài quá {max_length} ký tự")
        return value

    return convert


def to_code(value: str) -> str:
    """Mã: bỏ khoảng trắng, viết hoa ("6a" -> "6A")."""
    code = re.sub(r"\s+", "", value).upper()
    if len(code) > 30:
        raise CellError("mã dài quá 30 ký tự")
    return code


def to_int(minimum: int, maximum: int) -> Converter:
    def convert(value: str) -> int:
        try:
            number = float(value.replace(",", "."))
        except ValueError as exc:
            raise CellError(f"'{value}' không phải là số") from exc
        if not number.is_integer():
            raise CellError(f"'{value}' phải là số nguyên")
        if not minimum <= number <= maximum:
            raise CellError(f"phải từ {minimum} đến {maximum}")
        return int(number)

    return convert


def to_time(value: str) -> time:
    text = plain_key(value).replace(" ", "")
    match = re.fullmatch(r"(\d{1,2})(?:[:h.](\d{1,2})?)?", text)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
        if hour < 24 and minute < 60:
            return time(hour, minute)
    # Ô kiểu thời gian Excel lưu dạng phân số của ngày (0.2917 = 07:00)
    try:
        fraction = float(value)
        if 0 <= fraction < 1:
            minutes = round(fraction * 24 * 60)
            return time(minutes // 60, minutes % 60)
    except ValueError:
        pass
    raise CellError(f"'{value}' không phải giờ hợp lệ (ví dụ 07:00)")


def to_date(value: str) -> date:
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    raise CellError(f"'{value}' không phải ngày hợp lệ (dd/mm/yyyy)")


_LEVELS = {
    "th": SchoolLevel.PRIMARY,
    "tieu hoc": SchoolLevel.PRIMARY,
    "primary": SchoolLevel.PRIMARY,
    "thcs": SchoolLevel.SECONDARY,
    "trung hoc co so": SchoolLevel.SECONDARY,
    "secondary": SchoolLevel.SECONDARY,
}


def to_level(value: str) -> str:
    level = _LEVELS.get(plain_key(value))
    if level is None:
        raise CellError(f"'{value}' không phải cấp học (ghi TH hoặc THCS)")
    return level.value


_SESSIONS = {
    "sang": DaySession.MORNING,
    "s": DaySession.MORNING,
    "morning": DaySession.MORNING,
    "chieu": DaySession.AFTERNOON,
    "c": DaySession.AFTERNOON,
    "afternoon": DaySession.AFTERNOON,
}


def to_session(value: str) -> str:
    session = _SESSIONS.get(plain_key(value))
    if session is None:
        raise CellError(f"'{value}' không phải buổi học (ghi Sáng hoặc Chiều)")
    return session.value


_TRUE = {"x", "co", "c", "1", "true", "yes", "dung", "v"}
_FALSE = {"khong", "k", "0", "false", "no", "-"}


def to_bool(value: str) -> bool:
    key = plain_key(value)
    if key in _TRUE:
        return True
    if key in _FALSE:
        return False
    raise CellError(f"'{value}' không hợp lệ (đánh dấu x hoặc để trống)")


_ROOM_TYPES = {
    "thuong": RoomType.STANDARD,
    "phong hoc thuong": RoomType.STANDARD,
    "phong hoc": RoomType.STANDARD,
    "standard": RoomType.STANDARD,
    "tin hoc": RoomType.COMPUTER,
    "tin": RoomType.COMPUTER,
    "may tinh": RoomType.COMPUTER,
    "thi nghiem": RoomType.SCIENCE_LAB,
    "phong thi nghiem": RoomType.SCIENCE_LAB,
    "khtn": RoomType.SCIENCE_LAB,
    "ngoai ngu": RoomType.LANGUAGE,
    "tieng anh": RoomType.LANGUAGE,
    "am nhac": RoomType.MUSIC,
    "mi thuat": RoomType.ART,
    "my thuat": RoomType.ART,
    "the chat": RoomType.SPORT,
    "the duc": RoomType.SPORT,
    "gdtc": RoomType.SPORT,
    "nha da nang": RoomType.SPORT,
}

ROOM_TYPE_CHOICES = [
    "Thường",
    "Tin học",
    "Thí nghiệm",
    "Ngoại ngữ",
    "Âm nhạc",
    "Mĩ thuật",
    "Thể chất",
]


def to_room_type(value: str) -> str:
    room_type = _ROOM_TYPES.get(plain_key(value))
    if room_type is None:
        raise CellError(f"'{value}' không phải loại phòng ({', '.join(ROOM_TYPE_CHOICES)})")
    return room_type.value


_DAYS = {
    "2": 1,
    "3": 2,
    "4": 3,
    "5": 4,
    "6": 5,
    "7": 6,
    "hai": 1,
    "ba": 2,
    "tu": 3,
    "nam": 4,
    "sau": 5,
    "bay": 6,
}


def to_day(value: str) -> int:
    """'Thứ 2', 'T2', '2', 'thứ Hai' -> 1 ... 'Thứ 7' -> 6."""
    key = plain_key(value)
    key = re.sub(r"^(thu|t)\s*", "", key).strip()
    day = _DAYS.get(key)
    if day is None:
        raise CellError(f"'{value}' không phải thứ trong tuần (Thứ 2 … Thứ 7)")
    return day


# ---------- Đọc workbook ----------


def load(content: bytes) -> dict[str, Worksheet]:
    try:
        workbook = load_workbook(BytesIO(content), data_only=True, read_only=False)
    except Exception as exc:
        raise ValueError("File không đọc được. Hãy dùng file Excel .xlsx (tải file mẫu).") from exc
    return {plain_key(ws.title): ws for ws in workbook.worksheets}


def find_sheet(sheets: dict[str, Worksheet], spec: SheetSpec) -> Worksheet | None:
    return sheets.get(plain_key(spec.name))


def header_key(value: Any) -> str:
    """Tiêu đề cột để so khớp: bỏ dấu *, dấu tiếng Việt, hoa/thường."""
    return plain_key(str(value).replace("*", ""))


def read_rows(ws: Worksheet, spec: SheetSpec) -> tuple[list[dict[str, Any]], list[Issue]]:
    """Đọc dòng thô (chuỗi) của một sheet. Trả về [{row, values}] và lỗi cấp sheet."""
    issues: list[Issue] = []
    wanted = {header_key(c.header): c for c in spec.columns}
    header_row = None
    mapping: dict[int, Column] = {}
    for row_index, row in enumerate(ws.iter_rows(min_row=1, max_row=5, values_only=True), 1):
        found = {
            col_index: wanted[header_key(value)]
            for col_index, value in enumerate(row)
            if value is not None and header_key(value) in wanted
        }
        if len(found) >= max(1, sum(c.required for c in spec.columns)):
            header_row, mapping = row_index, found
            break
    if header_row is None:
        issues.append(Issue(spec.name, 0, None, "Không tìm thấy dòng tiêu đề cột (xem file mẫu)."))
        return [], issues

    present = {c.key for c in mapping.values()}
    for column in spec.columns:
        if column.required and column.key not in present:
            issues.append(
                Issue(
                    spec.name, header_row, column.header, f"Thiếu cột bắt buộc '{column.header}'."
                )
            )
    if any(i.severity == "error" for i in issues):
        return [], issues

    rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(
        ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1
    ):
        values = {column.key: None for column in spec.columns}
        for col_index, column in mapping.items():
            if col_index < len(row):
                values[column.key] = cell_text(row[col_index])
        if all(v is None for v in values.values()):
            continue  # bỏ dòng trống
        rows.append({"row": row_index, "values": values})
    return rows, issues


def convert_row(spec: SheetSpec, row: int, raw: dict[str, str | None]) -> ParsedRow:
    """Chuyển chuỗi thô thành giá trị; lỗi từng ô được ghi vào issues."""
    parsed = ParsedRow(row=row, raw=raw)
    for column in spec.columns:
        value = raw.get(column.key)
        if value is None:
            if column.required:
                parsed.issues.append(
                    Issue(spec.name, row, column.header, f"Thiếu giá trị '{column.header}'.")
                )
            parsed.data[column.key] = None
            continue
        try:
            parsed.data[column.key] = column.convert(value) if column.convert else value
        except CellError as exc:
            parsed.issues.append(Issue(spec.name, row, column.header, f"{column.header}: {exc}."))
            parsed.data[column.key] = None
    return parsed
