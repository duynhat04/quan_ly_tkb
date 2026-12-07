"""Xuất TKB tuần ra Excel để tải lên vnEdu, theo cấu hình ánh xạ lưu trong CSDL (export_profiles).

Chưa có mẫu vnEdu thật nên mọi thứ cấu hình được, không sửa mã:
- cột: trường dữ liệu nào, tên cột, thứ tự cột;
- định dạng thứ (2…7 / Thứ Hai / T2), tiết (trong buổi / trong ngày / Sáng 1), ngày;
- bảng đổi mã lớp, mã GV, mã môn (mã trong hệ thống -> mã vnEdu; không có thì giữ mã hệ thống).
"Tải mẫu cấu hình" ra file Excel đã điền sẵn cấu hình hiện tại và danh sách lớp/GV/môn; sửa rồi
tải lên lại. "Thử xuất" xem trước 20 dòng đầu trước khi tải file.
"""

from collections import defaultdict
from datetime import date, time
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, bad_request
from app.models.school_year import SchoolYear
from app.models.weekly import ExportProfile
from app.services import weekly as wk
from app.services.excel import write_table, write_title
from app.services.year_index import YearIndex

FIELDS: dict[str, tuple[str, str]] = {
    "week_start": ("Tuần", "Ngày thứ Hai của tuần"),
    "date": ("Ngày", "Ngày học (theo định dạng ngày)"),
    "day": ("Thứ", "Thứ trong tuần (theo định dạng thứ)"),
    "session": ("Buổi", "Sáng / Chiều"),
    "period": ("Tiết", "Tiết (theo định dạng tiết)"),
    "start_time": ("Giờ bắt đầu", "Giờ vào tiết, vd 07:00"),
    "end_time": ("Giờ kết thúc", "Giờ ra tiết"),
    "level": ("Cấp", "TH / THCS"),
    "class_code": ("Mã lớp", "Mã lớp (đổi theo bảng mã lớp vnEdu nếu có)"),
    "class_name": ("Tên lớp", "Tên lớp trong hệ thống"),
    "subject_code": ("Mã môn", "Mã môn (đổi theo bảng mã môn vnEdu nếu có)"),
    "subject_name": ("Tên môn", "Tên môn trong hệ thống"),
    "teacher_code": ("Mã GV", "Mã GV (đổi theo bảng mã GV vnEdu nếu có)"),
    "teacher_name": ("Họ tên GV", "Họ tên GV dạy tiết này"),
    "room_code": ("Mã phòng", "Mã phòng học"),
    "room_name": ("Tên phòng", "Tên phòng học"),
    "change": ("Ghi chú thay đổi", "Đổi tiết / Dạy thay / Cần dạy thay / Dạy bù / Nghỉ"),
}
DAY_FORMATS = {
    "number": "Số: 2, 3, …, 7",
    "text": "Chữ: Thứ Hai … Thứ Bảy",
    "short": "Viết tắt: T2 … T7",
}
PERIOD_FORMATS = {
    "session": "Tiết trong buổi: 1–5",
    "day": "Tiết trong ngày: sáng 1–5, chiều tiếp theo (6, 7…)",
    "label": "Buổi và tiết: Sáng 1, Chiều 2",
}
DATE_FORMATS = {
    "dd/mm/yyyy": "14/12/2026",
    "yyyy-mm-dd": "2026-12-14",
    "excel": "Ô kiểu ngày của Excel",
}
DAY_TEXT = {1: "Thứ Hai", 2: "Thứ Ba", 3: "Thứ Tư", 4: "Thứ Năm", 5: "Thứ Sáu", 6: "Thứ Bảy"}
SESSION_TEXT = {"morning": "Sáng", "afternoon": "Chiều"}
DEFAULT_COLUMNS = [
    {"field": "class_code", "header": "Mã lớp"},
    {"field": "day", "header": "Thứ"},
    {"field": "session", "header": "Buổi"},
    {"field": "period", "header": "Tiết"},
    {"field": "subject_code", "header": "Mã môn"},
    {"field": "subject_name", "header": "Môn học"},
    {"field": "teacher_code", "header": "Mã GV"},
    {"field": "teacher_name", "header": "Giáo viên"},
    {"field": "date", "header": "Ngày"},
]
DEFAULT_NAME = "Mẫu mặc định (chờ mẫu vnEdu thật)"
PREVIEW_ROWS = 20


class Column(BaseModel):
    field: str
    header: str = Field(min_length=1, max_length=100)

    @field_validator("field")
    @classmethod
    def known(cls, value: str) -> str:
        if value not in FIELDS:
            raise ValueError(
                f"Trường dữ liệu «{value}» không có. Chọn một trong: {', '.join(FIELDS)}."
            )
        return value


def _codes(value: dict[str, Any] | None) -> dict[str, str]:
    result = {}
    for k, v in (value or {}).items():
        key, code = str(k).strip(), str(v or "").strip()
        if key and code:
            result[key] = code[:50]
    return result


class ProfileData(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sheet_name: str = Field(default="TKB", min_length=1, max_length=31)
    include_header: bool = True
    columns: list[Column] = Field(min_length=1, max_length=40)
    day_format: str = "number"
    period_format: str = "session"
    date_format: str = "dd/mm/yyyy"
    include_cancelled: bool = False
    class_codes: dict[str, str] = Field(default_factory=dict)
    teacher_codes: dict[str, str] = Field(default_factory=dict)
    subject_codes: dict[str, str] = Field(default_factory=dict)

    @field_validator("day_format")
    @classmethod
    def _day(cls, value: str) -> str:
        if value not in DAY_FORMATS:
            raise ValueError(f"Định dạng thứ phải là một trong: {', '.join(DAY_FORMATS)}.")
        return value

    @field_validator("period_format")
    @classmethod
    def _period(cls, value: str) -> str:
        if value not in PERIOD_FORMATS:
            raise ValueError(f"Định dạng tiết phải là một trong: {', '.join(PERIOD_FORMATS)}.")
        return value

    @field_validator("date_format")
    @classmethod
    def _date(cls, value: str) -> str:
        if value not in DATE_FORMATS:
            raise ValueError(f"Định dạng ngày phải là một trong: {', '.join(DATE_FORMATS)}.")
        return value

    @field_validator("sheet_name")
    @classmethod
    def _sheet(cls, value: str) -> str:
        bad = set(value) & set("[]:*?/\\")
        if bad:
            raise ValueError("Tên sheet không được có các ký tự [ ] : * ? / \\")
        return value.strip()

    @field_validator("class_codes", "teacher_codes", "subject_codes", mode="before")
    @classmethod
    def _maps(cls, value: Any) -> dict[str, str]:
        return _codes(value)


def profile_data(p: ExportProfile) -> ProfileData:
    return ProfileData(
        name=p.name,
        sheet_name=p.sheet_name,
        include_header=p.include_header,
        columns=[Column(**c) for c in p.columns or DEFAULT_COLUMNS],
        day_format=p.day_format,
        period_format=p.period_format,
        date_format=p.date_format,
        include_cancelled=p.include_cancelled,
        class_codes=p.class_codes or {},
        teacher_codes=p.teacher_codes or {},
        subject_codes=p.subject_codes or {},
    )


def apply_data(p: ExportProfile, data: ProfileData) -> None:
    p.name = data.name.strip()
    p.sheet_name = data.sheet_name
    p.include_header = data.include_header
    p.columns = [c.model_dump() for c in data.columns]
    p.day_format = data.day_format
    p.period_format = data.period_format
    p.date_format = data.date_format
    p.include_cancelled = data.include_cancelled
    p.class_codes = data.class_codes
    p.teacher_codes = data.teacher_codes
    p.subject_codes = data.subject_codes


def ensure_default(db: Session) -> None:
    """Chưa có cấu hình nào thì tạo cấu hình mặc định (để "Thử xuất" dùng ngay)."""
    if db.scalar(select(ExportProfile.id).limit(1)) is not None:
        return
    p = ExportProfile(is_default=True)
    apply_data(p, ProfileData(name=DEFAULT_NAME, columns=[Column(**c) for c in DEFAULT_COLUMNS]))
    db.add(p)
    db.flush()


# ---------- Dòng xuất ----------


def _clock(t: time) -> str:
    return t.strftime("%H:%M")


def _date_value(d: date, fmt: str) -> Any:
    if fmt == "excel":
        return d
    if fmt == "yyyy-mm-dd":
        return d.isoformat()
    return d.strftime("%d/%m/%Y")


def build_rows(
    db: Session, year: SchoolYear, levels: list[str], week: date, profile: ProfileData
) -> tuple[list[str], list[list[Any]], list[str]]:
    """(tiêu đề, các dòng, cảnh báo) cho các cấp của tuần."""
    index = YearIndex.load(db, year)
    periods = {p.id: p for p in index.periods}
    morning_count: dict[str, int] = defaultdict(int)
    for p in index.periods:
        if p.session == "morning":
            morning_count[p.school_level] = max(morning_count[p.school_level], p.period_number)
    warnings: list[str] = []
    items = []
    for level in levels:
        cells, source = wk.effective_cells(db, year, level, week, include_drafts=True)
        level_name = wk.level_text(level)
        if source.kind == "none":
            warnings.append(f"Chưa có TKB {level_name} cho tuần {wk.week_text(week)}.")
        elif source.kind == "base":
            codes = ", ".join(source.base_codes)
            warnings.append(f"Chưa tạo TKB tuần {level_name}: đang xuất TKB gốc ({codes}).")
        elif source.status != wk.WeeklyStatus.PUBLISHED:
            warnings.append(f"TKB tuần {level_name} chưa chốt: đang xuất bản nháp.")
        for c in cells:
            if c.is_cancelled and not profile.include_cancelled:
                continue
            items.append((level, c))

    unmapped: dict[str, set[str]] = defaultdict(set)

    def mapped(kind: str, code: str | None, table: dict[str, str]) -> str:
        if not code:
            return ""
        if table and code not in table:
            unmapped[kind].add(code)
        return table.get(code, code)

    def value(field: str, level: str, c: wk.Cell) -> Any:
        period = periods.get(c.period_id)
        school_class = index.classes.get(c.class_id)
        subject = index.subjects.get(c.subject_id)
        teacher = index.teachers.get(c.teacher_id or 0)
        room = index.rooms.get(c.room_id or 0)
        d = wk.day_date(week, c.day)
        match field:
            case "week_start":
                return _date_value(week, profile.date_format)
            case "date":
                return _date_value(d, profile.date_format)
            case "day":
                if profile.day_format == "text":
                    return DAY_TEXT[c.day]
                if profile.day_format == "short":
                    return f"T{c.day + 1}"
                return c.day + 1
            case "session":
                return SESSION_TEXT.get(period.session, "") if period else ""
            case "period":
                if period is None:
                    return ""
                if profile.period_format == "day":
                    extra = morning_count[level] if period.session == "afternoon" else 0
                    return period.period_number + extra
                if profile.period_format == "label":
                    return f"{SESSION_TEXT.get(period.session, '')} {period.period_number}"
                return period.period_number
            case "start_time":
                return _clock(period.start_time) if period else ""
            case "end_time":
                return _clock(period.end_time) if period else ""
            case "level":
                return wk.level_text(level)
            case "class_code":
                return mapped("lớp", school_class.code if school_class else "", profile.class_codes)
            case "class_name":
                return school_class.name if school_class else ""
            case "subject_code":
                return mapped("môn", subject.code if subject else "", profile.subject_codes)
            case "subject_name":
                return subject.name if subject else ""
            case "teacher_code":
                return mapped("GV", teacher.code if teacher else "", profile.teacher_codes)
            case "teacher_name":
                return teacher.full_name if teacher else ""
            case "room_code":
                return room.code if room else ""
            case "room_name":
                return room.name if room else ""
            case "change":
                return wk.CHANGE_LABELS.get(c.change, "")
        return ""

    order = {p.id: (p.start_time, p.id) for p in index.periods}
    items.sort(
        key=lambda x: (
            index.classes[x[1].class_id].code if x[1].class_id in index.classes else "",
            x[1].day,
            order.get(x[1].period_id, (time(0), 0)),
        )
    )
    headers = [c.header for c in profile.columns]
    rows = [[value(col.field, level, c) for col in profile.columns] for level, c in items]
    for kind, codes in unmapped.items():
        warnings.append(
            f"{len(codes)} mã {kind} chưa có trong bảng đổi mã (giữ mã hệ thống): "
            f"{', '.join(sorted(codes)[:8])}{'…' if len(codes) > 8 else ''}"
        )
    return headers, rows, warnings


def workbook(headers: list[str], rows: list[list[Any]], profile: ProfileData) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = profile.sheet_name
    if profile.include_header:
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
        if profile.date_format == "excel":
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, date):
                    cell.number_format = "DD/MM/YYYY"
    for i, header in enumerate(headers, start=1):
        letter = ws.cell(row=1, column=i).column_letter
        ws.column_dimensions[letter].width = max(10, len(header) + 4)
    return wb


# ---------- File cấu hình ----------

SHEET_SETTINGS = "Cấu hình"
SHEET_COLUMNS = "Cột"
SHEET_FIELDS = "Danh sách trường"
SHEET_CLASSES = "Mã lớp"
SHEET_TEACHERS = "Mã GV"
SHEET_SUBJECTS = "Mã môn"
YES, NO = "Có", "Không"
SETTING_ROWS = [
    ("Tên cấu hình", "name"),
    ("Tên sheet trong file xuất", "sheet_name"),
    ("Có dòng tiêu đề (Có/Không)", "include_header"),
    ("Định dạng thứ", "day_format"),
    ("Định dạng tiết", "period_format"),
    ("Định dạng ngày", "date_format"),
    ("Xuất cả tiết nghỉ (Có/Không)", "include_cancelled"),
]


def config_workbook(db: Session, year: SchoolYear, profile: ProfileData) -> Workbook:
    index = YearIndex.load(db, year)
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_SETTINGS
    start = write_title(
        ws,
        "Cấu hình xuất TKB cho vnEdu",
        "Sửa cột «Giá trị», các sheet «Cột» và bảng mã, rồi tải file này lên lại. "
        "Mã định dạng: xem cột «Các giá trị được phép».",
    )
    values = profile.model_dump()
    allowed = {
        "day_format": "; ".join(f"{k} = {v}" for k, v in DAY_FORMATS.items()),
        "period_format": "; ".join(f"{k} = {v}" for k, v in PERIOD_FORMATS.items()),
        "date_format": "; ".join(f"{k} = {v}" for k, v in DATE_FORMATS.items()),
        "include_header": f"{YES} / {NO}",
        "include_cancelled": f"{YES} / {NO}",
    }

    def show(key: str) -> Any:
        v = values[key]
        if isinstance(v, bool):
            return YES if v else NO
        return v

    write_table(
        ws,
        ["Mục", "Giá trị", "Các giá trị được phép"],
        [(label, show(key), allowed.get(key, "")) for label, key in SETTING_ROWS],
        start_row=start,
        widths=[32, 36, 90],
    )

    ws = wb.create_sheet(SHEET_COLUMNS)
    write_table(
        ws,
        ["Thứ tự", "Trường dữ liệu (mã)", "Ý nghĩa", "Tên cột trong file xuất"],
        [
            (i, c.field, FIELDS[c.field][1], c.header)
            for i, c in enumerate(profile.columns, start=1)
        ],
        widths=[10, 22, 50, 30],
    )

    ws = wb.create_sheet(SHEET_FIELDS)
    write_table(
        ws,
        ["Trường dữ liệu (mã)", "Tên gợi ý", "Ý nghĩa"],
        [(k, v[0], v[1]) for k, v in FIELDS.items()],
        widths=[22, 22, 60],
    )

    def code_sheet(
        name: str, headers: list[str], items: list[tuple[str, str]], table: dict[str, str]
    ) -> None:
        sheet = wb.create_sheet(name)
        write_table(
            sheet,
            headers,
            [(code, label, table.get(code, "")) for code, label in items],
            widths=[20, 36, 24],
        )

    code_sheet(
        SHEET_CLASSES,
        ["Mã lớp (hệ thống)", "Tên lớp", "Mã lớp vnEdu"],
        [(c.code, c.name) for c in sorted(index.classes.values(), key=lambda c: c.code)],
        profile.class_codes,
    )
    code_sheet(
        SHEET_TEACHERS,
        ["Mã GV (hệ thống)", "Họ tên", "Mã GV vnEdu"],
        [(t.code, t.full_name) for t in sorted(index.teachers.values(), key=lambda t: t.code)],
        profile.teacher_codes,
    )
    code_sheet(
        SHEET_SUBJECTS,
        ["Mã môn (hệ thống)", "Tên môn", "Mã môn vnEdu"],
        [(s.code, s.name) for s in sorted(index.subjects.values(), key=lambda s: s.code)],
        profile.subject_codes,
    )
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    return wb


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _find_header(ws: Any, first: str) -> int:
    for row in ws.iter_rows(min_row=1, max_row=10):
        if _text(row[0].value) == first:
            return row[0].row
    raise bad_request(f"Sheet «{ws.title}» không đúng mẫu (không thấy dòng tiêu đề «{first}»).")


def parse_config(content: bytes) -> ProfileData:
    """Đọc file cấu hình đã sửa. Sai ở đâu thì báo rõ sheet, dòng."""
    try:
        wb = load_workbook(BytesIO(content), data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 - file hỏng / không phải Excel
        raise bad_request(
            "Không đọc được file. Hãy dùng file tải từ nút «Tải mẫu cấu hình»."
        ) from exc
    missing = [
        name
        for name in (SHEET_SETTINGS, SHEET_COLUMNS, SHEET_CLASSES, SHEET_TEACHERS, SHEET_SUBJECTS)
        if name not in wb.sheetnames
    ]
    if missing:
        raise bad_request(f"File thiếu sheet: {', '.join(missing)}. Hãy dùng file mẫu cấu hình.")
    errors: list[str] = []
    data: dict[str, Any] = {}

    ws = wb[SHEET_SETTINGS]
    header_row = _find_header(ws, "Mục")
    labels = {label: key for label, key in SETTING_ROWS}
    for row in ws.iter_rows(min_row=header_row + 1):
        label = _text(row[0].value)
        if label in labels:
            key = labels[label]
            raw = _text(row[1].value if len(row) > 1 else None)
            if key in ("include_header", "include_cancelled"):
                if raw not in (YES, NO):
                    errors.append(
                        f"Sheet «{SHEET_SETTINGS}», dòng {row[0].row}: ghi «Có» hoặc «Không»."
                    )
                    continue
                data[key] = raw == YES
            else:
                data[key] = raw

    ws = wb[SHEET_COLUMNS]
    header_row = _find_header(ws, "Thứ tự")
    columns = []
    for row in ws.iter_rows(min_row=header_row + 1):
        order, field, header = _text(row[0].value), _text(row[1].value), _text(row[3].value)
        if not (order or field or header):
            continue
        where = f"Sheet «{SHEET_COLUMNS}», dòng {row[0].row}"
        if field not in FIELDS:
            errors.append(f"{where}: trường «{field}» không có (xem sheet «{SHEET_FIELDS}»).")
            continue
        try:
            position = float(order)
        except ValueError:
            errors.append(f"{where}: «Thứ tự» phải là số.")
            continue
        column = {"field": field, "header": header or FIELDS[field][0]}
        columns.append((position, row[0].row, column))
    data["columns"] = [c for _, _, c in sorted(columns)]

    def codes(name: str) -> dict[str, str]:
        sheet = wb[name]
        result = {}
        for row in sheet.iter_rows(min_row=2):
            key, code = _text(row[0].value), _text(row[2].value if len(row) > 2 else None)
            if key and code:
                result[key] = code
        return result

    data["class_codes"] = codes(SHEET_CLASSES)
    data["teacher_codes"] = codes(SHEET_TEACHERS)
    data["subject_codes"] = codes(SHEET_SUBJECTS)
    if errors:
        raise AppError(400, " ".join(errors[:10]), "config_errors")
    try:
        return ProfileData.model_validate(data)
    except ValidationError as exc:
        messages = []
        for err in exc.errors():
            text = str(err.get("msg", "")).removeprefix("Value error, ")
            messages.append(text)
        message = "Cấu hình chưa hợp lệ: " + " ".join(messages[:6])
        raise AppError(400, message, "config_errors") from exc
