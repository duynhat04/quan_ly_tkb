"""Nhập / xuất bộ điều kiện bằng Excel.

Mỗi dòng là một điều kiện. Phạm vi, thời gian, tham số viết bằng chữ để người dùng sửa tay:
  Áp dụng cho: "Môn: GDTC; Cấp: THCS"        (mã lớp, môn, GV, tổ, phòng như trong danh mục)
  Thời gian:   "Thứ: 2, 3; Buổi: Sáng; Tiết: 1-3; Giờ: 07:00-09:00"
  Tham số:     "Tối đa (tiết)=7; Tính theo=ngày"
Cột "Mã điều kiện" có giá trị thì cập nhật điều kiện đó, trống thì thêm mới.
"""

import re
from dataclasses import dataclass
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from sqlalchemy.orm import Session

from app.core import audit
from app.core.permissions import Principal
from app.models.constraints import Constraint, ConstraintSet
from app.models.enums import (
    STRENGTH_LABELS,
    VALIDITY_LABELS,
    ApprovalStatus,
    ConstraintSource,
    ReasonVisibility,
    Strength,
    ValidityKind,
)
from app.models.school_year import SchoolYear
from app.services import sheet_parser as sp
from app.services.accounts import plain_key
from app.services.catalog_import import SheetResult, ValidationResult
from app.services.constraints import (
    HIDDEN_REASON,
    ConstraintData,
    apply_data,
    audit_snapshot,
    can_edit_constraint,
    can_edit_set,
    check_constraint,
    describe,
    next_sort_order,
)
from app.services.excel import write_table
from app.services.import_templates import build_template
from app.services.year_index import YearIndex
from app.solver.constraints import get_plugin, plugins
from app.solver.spec import Scope, TimeSpec
from app.solver.text import number_ranges

SHEET_NAME = "Điều kiện"
VISIBILITY_LABELS = {ReasonVisibility.ALL: "Mọi người", ReasonVisibility.MANAGERS: "Chỉ PHT, HT"}
SESSION_LABELS = {"morning": "Sáng", "afternoon": "Chiều"}
LEVEL_LABELS = {"primary": "TH", "secondary": "THCS"}

# Khóa trong ô "Áp dụng cho" -> (kiểu phạm vi, tên hiển thị khi xuất)
SCOPE_KEYS = {
    "cap": "levels",
    "khoi": "grades",
    "lop": "class_ids",
    "mon": "subject_ids",
    "gv": "teacher_ids",
    "giao vien": "teacher_ids",
    "to": "department_ids",
    "to chuyen mon": "department_ids",
    "phong": "room_ids",
}
SCOPE_HEADERS = {
    "levels": "Cấp",
    "grades": "Khối",
    "class_ids": "Lớp",
    "subject_ids": "Môn",
    "teacher_ids": "GV",
    "department_ids": "Tổ",
    "room_ids": "Phòng",
}
SCOPE_BOOKS = {
    "class_ids": ("classes", "lớp"),
    "subject_ids": ("subjects", "môn"),
    "teacher_ids": ("teachers", "giáo viên"),
    "department_ids": ("departments", "tổ"),
    "room_ids": ("rooms", "phòng"),
}
TIME_KEYS = {"thu": "days", "buoi": "sessions", "tiet": "periods", "gio": "clock"}


def _choices(mapping: dict[Any, str]) -> list[str]:
    return list(mapping.values())


CONSTRAINT_SHEET = sp.SheetSpec(
    SHEET_NAME,
    [
        sp.Column(
            "id",
            "Mã điều kiện",
            sp.to_int(1, 2_000_000_000),
            hint="Có trong file xuất ra. Giữ nguyên để cập nhật; để trống để thêm điều kiện mới.",
        ),
        sp.Column(
            "type",
            "Loại",
            sp.to_text(150),
            required=True,
            hint="Tên loại điều kiện (xem sheet Loại điều kiện).",
            choices=[p.name for p in plugins()],
        ),
        sp.Column(
            "scope",
            "Áp dụng cho",
            sp.to_text(1000),
            hint='Ví dụ "Môn: GDTC; Cấp: THCS" hoặc "GV: GV01, GV02". Trống = toàn trường. '
            "Khóa: Cấp (TH, THCS), Khối, Lớp, Môn, GV, Tổ, Phòng – ghi mã như trong danh mục.",
        ),
        sp.Column(
            "time",
            "Thời gian",
            sp.to_text(500),
            hint='Ví dụ "Thứ: 2, 3; Buổi: Sáng; Tiết: 1-3" hoặc "Giờ: 07:00-09:00". '
            "Trống = mọi tiết.",
        ),
        sp.Column(
            "params",
            "Tham số",
            sp.to_text(500),
            hint='Ví dụ "Tối đa (tiết)=7; Tính theo=ngày". Trống = giá trị mặc định.',
        ),
        sp.Column(
            "strength",
            "Mức",
            sp.to_text(50),
            required=True,
            hint="Bắt buộc, Ưu tiên cao, Ưu tiên trung bình hoặc Ưu tiên thấp.",
            choices=_choices(STRENGTH_LABELS),
        ),
        sp.Column(
            "weight",
            "Trọng số",
            sp.to_int(1, 1000),
            hint="1–1000, chỉ dùng cho mức ưu tiên. Trống = mặc định (cao 100, TB 30, thấp 10).",
        ),
        sp.Column(
            "valid_kind",
            "Hiệu lực",
            sp.to_text(50),
            hint="Cả năm học (mặc định), Học kỳ I, Học kỳ II hoặc Khoảng ngày.",
            choices=_choices(VALIDITY_LABELS),
        ),
        sp.Column(
            "valid_from", "Từ ngày", sp.to_date, hint="dd/mm/yyyy, khi hiệu lực là khoảng ngày."
        ),
        sp.Column(
            "valid_to", "Đến ngày", sp.to_date, hint="dd/mm/yyyy, khi hiệu lực là khoảng ngày."
        ),
        sp.Column("reason", "Lý do", sp.to_text(500), hint="Không bắt buộc."),
        sp.Column(
            "reason_visibility",
            "Ai xem lý do",
            sp.to_text(50),
            hint="Mọi người (mặc định) hoặc Chỉ PHT, HT.",
            choices=_choices(VISIBILITY_LABELS),
        ),
        sp.Column("is_enabled", "Bật", sp.to_bool, hint="Có (mặc định) hoặc Không."),
        sp.Column("text", "Câu mô tả", hint="Chỉ để đọc, hệ thống bỏ qua khi nhập."),
    ],
    description="Mỗi dòng là một điều kiện của bộ.",
)

INTRO = [
    "Mỗi dòng của sheet Điều kiện là một điều kiện. Cột có dấu * là bắt buộc.",
    "Dòng có Mã điều kiện thì cập nhật điều kiện đó, dòng không có mã thì thêm mới.",
    "Điều kiện không có trong file được giữ nguyên (không xóa).",
    "Lịch bận GV không có trong file: quản lý ở trang Lịch bận.",
    "Hệ thống kiểm tra từng dòng và chỉ ghi khi mọi dòng đều hợp lệ.",
]


# ---------- Viết ra chữ ----------


def _codes(index: YearIndex, kind: str, ids: list[int]) -> list[str]:
    attr, _ = SCOPE_BOOKS[kind]
    book = getattr(index, attr)
    return [book[i].code if i in book else f"#{i}" for i in ids]


def format_scope(scope: dict[str, Any], index: YearIndex) -> str:
    parsed = Scope.model_validate(scope or {})
    parts = []
    for kind, header in SCOPE_HEADERS.items():
        values = getattr(parsed, kind)
        if not values:
            continue
        if kind == "levels":
            text = ", ".join(LEVEL_LABELS[v] for v in values)
        elif kind == "grades":
            text = number_ranges(values).replace("–", "-")
        else:
            text = ", ".join(_codes(index, kind, values))
        parts.append(f"{header}: {text}")
    return "; ".join(parts)


def format_time(time: dict[str, Any]) -> str:
    parsed = TimeSpec.model_validate(time or {})
    parts = []
    if parsed.days:
        parts.append("Thứ: " + ", ".join(str(d + 1) for d in parsed.days))
    if parsed.sessions:
        parts.append("Buổi: " + ", ".join(SESSION_LABELS[s] for s in parsed.sessions))
    if parsed.periods:
        parts.append("Tiết: " + number_ranges(parsed.periods).replace("–", "-"))
    if parsed.clock_from and parsed.clock_to:
        parts.append(f"Giờ: {parsed.clock_from}-{parsed.clock_to}")
    return "; ".join(parts)


def _properties(type_code: str) -> dict[str, dict[str, Any]]:
    plugin = get_plugin(type_code)
    return plugin.params_schema().get("properties", {}) if plugin else {}


def format_params(type_code: str, params: dict[str, Any]) -> str:
    parts = []
    for name, prop in _properties(type_code).items():
        if name not in (params or {}):
            continue
        value = params[name]
        label = (prop.get("x-labels") or {}).get(value, value)
        parts.append(f"{prop.get('title', name)}={label}")
    return "; ".join(parts)


# ---------- Đọc từ chữ ----------


def _pairs(text: str, sep: str) -> list[tuple[str, str]]:
    pairs = []
    for chunk in re.split(r"[;\n]", text):
        if not chunk.strip():
            continue
        if sep not in chunk:
            raise sp.CellError(f"'{chunk.strip()}' thiếu dấu '{sep}' (ví dụ 'Môn{sep} GDTC')")
        key, value = chunk.split(sep, 1)
        pairs.append((plain_key(key), value.strip()))
    return pairs


def _items(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _numbers(value: str, convert: Any = None) -> list[int]:
    """'1-3, 5' -> [1, 2, 3, 5]; convert đổi từng phần tử (vd 'Hai' -> 1)."""
    result: list[int] = []
    for item in _items(value.replace("–", "-")):
        if "-" in item:
            low_text, high_text = (p.strip() for p in item.split("-", 1))
            low = convert(low_text) if convert else _int(low_text)
            high = convert(high_text) if convert else _int(high_text)
            if high < low:
                raise sp.CellError(f"khoảng '{item}' không hợp lệ")
            result += list(range(low, high + 1))
        else:
            result.append(convert(item) if convert else _int(item))
    return result


def _int(value: str) -> int:
    if not re.fullmatch(r"\d+", value):
        raise sp.CellError(f"'{value}' không phải số")
    return int(value)


def parse_scope(text: str | None, index: YearIndex) -> dict[str, Any]:
    if not text or plain_key(text) in ("toan truong", "tat ca"):
        return {}
    result: dict[str, list[Any]] = {}
    for key, value in _pairs(text, ":"):
        kind = SCOPE_KEYS.get(key)
        if kind is None:
            raise sp.CellError(f"không hiểu '{key}' (dùng Cấp, Khối, Lớp, Môn, GV, Tổ hoặc Phòng)")
        if kind == "levels":
            values: list[Any] = [sp.to_level(v) for v in _items(value)]
        elif kind == "grades":
            values = _numbers(value)
        else:
            attr, label = SCOPE_BOOKS[kind]
            by_code = {sp.to_code(obj.code): i for i, obj in getattr(index, attr).items()}
            values = []
            for code in _items(value):
                found = by_code.get(sp.to_code(code))
                if found is None:
                    raise sp.CellError(f"không có {label} mã '{code}' trong năm học")
                values.append(found)
        result.setdefault(kind, [])
        result[kind] += values
    return result


def parse_time(text: str | None) -> dict[str, Any]:
    if not text or plain_key(text) in ("moi tiet", "ca tuan"):
        return {}
    result: dict[str, Any] = {}
    for key, value in _pairs(text, ":"):
        kind = TIME_KEYS.get(key)
        if kind == "days":
            result["days"] = _numbers(value, sp.to_day)
        elif kind == "sessions":
            result["sessions"] = [sp.to_session(v) for v in _items(value)]
        elif kind == "periods":
            result["periods"] = _numbers(value)
        elif kind == "clock":
            parts = [p.strip() for p in value.replace("–", "-").split("-")]
            if len(parts) != 2:
                raise sp.CellError("giờ ghi dạng 07:00-09:00")
            start, end = (sp.to_time(p).strftime("%H:%M") for p in parts)
            result["clock_from"], result["clock_to"] = start, end
        else:
            raise sp.CellError(f"không hiểu '{key}' (dùng Thứ, Buổi, Tiết hoặc Giờ)")
    return result


def parse_params(type_code: str, text: str | None) -> dict[str, Any]:
    if not text:
        return {}
    properties = _properties(type_code)
    by_key: dict[str, str] = {}
    for name, prop in properties.items():
        title = prop.get("title", name)
        by_key[plain_key(name)] = name
        by_key[plain_key(title)] = name
        by_key[plain_key(re.sub(r"\s*\(.*\)", "", title))] = name  # bỏ phần trong ngoặc
    result: dict[str, Any] = {}
    for key, value in _pairs(text, "="):
        name = by_key.get(key)
        if name is None:
            known = ", ".join(p.get("title", n) for n, p in properties.items()) or "không có"
            raise sp.CellError(f"loại điều kiện này không có tham số '{key}' (có: {known})")
        prop = properties[name]
        labels = prop.get("x-labels") or {}
        if labels:
            found = next(
                (v for v, label in labels.items() if plain_key(label) == plain_key(value)),
                None,
            )
            if found is None and value in labels:
                found = value
            if found is None:
                raise sp.CellError(
                    f"{prop.get('title', name)}: chọn một trong {', '.join(labels.values())}"
                )
            result[name] = found
        elif prop.get("type") == "integer":
            result[name] = _int(value)
        else:
            result[name] = value
    return result


def _by_label(value: str | None, mapping: dict[Any, str], extra: dict[str, Any]) -> Any:
    if value is None:
        return None
    key = plain_key(value)
    for enum_value, label in mapping.items():
        if plain_key(label) == key or key == enum_value:
            return enum_value
    if key in extra:
        return extra[key]
    raise sp.CellError(f"'{value}' không hợp lệ (chọn {', '.join(mapping.values())})")


def _find_plugin(value: str) -> str | None:
    key = plain_key(value)
    for plugin in plugins():
        if key in (plain_key(plugin.name), plugin.code):
            return plugin.code
    return None


# ---------- File ----------


def template_workbook() -> Workbook:
    wb = build_template([CONSTRAINT_SHEET], "FILE MẪU NHẬP BỘ ĐIỀU KIỆN", INTRO)
    _types_sheet(wb)
    return wb


def _types_sheet(wb: Workbook) -> None:
    ws = wb.create_sheet("Loại điều kiện")
    rows = []
    for plugin in plugins():
        params = []
        for name, prop in plugin.params_schema().get("properties", {}).items():
            labels = prop.get("x-labels") or {}
            choices = f" ({' / '.join(labels.values())})" if labels else ""
            default = labels.get(prop.get("default"), prop.get("default"))
            params.append(f"{prop.get('title', name)}{choices}, mặc định {default}")
        rows.append(
            [
                plugin.name,
                plugin.description,
                plugin.example,
                "; ".join(SCOPE_HEADERS[k] for k in SCOPE_HEADERS if k in plugin.scope_kinds)
                or "toàn trường",
                {"required": "Bắt buộc chọn", "optional": "Không bắt buộc", "none": "Không dùng"}[
                    plugin.time_mode.value
                ],
                "\n".join(params) or "Không có",
            ]
        )
    write_table(
        ws,
        ["Loại", "Ý nghĩa", "Ví dụ", "Áp dụng cho theo", "Thời gian", "Tham số"],
        rows,
        widths=[32, 60, 40, 30, 16, 50],
    )
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def export_workbook(cset: ConstraintSet, index: YearIndex, principal: Principal) -> Workbook:
    names = index.names()
    rows = []
    for c in cset.constraints:
        if c.availability_id is not None or c.approval_status != ApprovalStatus.APPROVED:
            continue
        plugin = get_plugin(c.type_code)
        reason = c.reason
        if (
            reason
            and c.reason_visibility == ReasonVisibility.MANAGERS
            and not (principal.sees_private_reasons)
        ):
            reason = HIDDEN_REASON
        rows.append(
            [
                c.id,
                plugin.name if plugin else c.type_code,
                format_scope(c.scope, index),
                format_time(c.time),
                format_params(c.type_code, c.params),
                STRENGTH_LABELS[Strength(c.strength)],
                c.weight or None,
                VALIDITY_LABELS[ValidityKind(c.valid_kind)],
                c.valid_from.strftime("%d/%m/%Y") if c.valid_from else None,
                c.valid_to.strftime("%d/%m/%Y") if c.valid_to else None,
                reason,
                VISIBILITY_LABELS[ReasonVisibility(c.reason_visibility)],
                "Có" if c.is_enabled else "Không",
                describe(c, names),
            ]
        )
    wb = build_template(
        [CONSTRAINT_SHEET],
        f"BỘ ĐIỀU KIỆN: {cset.name}",
        INTRO,
        rows_by_sheet={SHEET_NAME: rows},
    )
    ws = wb[SHEET_NAME]
    ws.column_dimensions["N"].width = 70
    for row in ws.iter_rows(min_row=2):
        row[-1].font = Font(italic=True, color="555555")
    _types_sheet(wb)
    return wb


def read_constraint_file(content: bytes) -> dict[str, Any]:
    sheets = sp.load(content)
    ws = sp.find_sheet(sheets, CONSTRAINT_SHEET)
    if ws is None:
        raise ValueError(f"File không có sheet '{SHEET_NAME}'. Hãy tải file mẫu và điền theo.")
    rows, issues = sp.read_rows(ws, CONSTRAINT_SHEET)
    return {"rows": rows, "issues": [i.as_dict() for i in issues]}


# ---------- Kiểm tra và ghi ----------


COMPARED = (
    "type_code",
    "scope",
    "time",
    "params",
    "strength",
    "weight",
    "valid_kind",
    "valid_from",
    "valid_to",
    "reason",
    "reason_visibility",
    "is_enabled",
)


def _same(target: Constraint, data: ConstraintData, spec: Any) -> bool:
    """Dòng Excel giống hệt điều kiện đang có."""
    probe = Constraint()
    apply_data(probe, data, spec)
    return all(getattr(probe, key) == getattr(target, key) for key in COMPARED)


@dataclass
class RowPlan:
    data: ConstraintData
    target_id: int | None
    levels: set[str]


class ConstraintImporter:
    def __init__(
        self, db: Session, year: SchoolYear, principal: Principal, cset: ConstraintSet
    ) -> None:
        self.db = db
        self.year = year
        self.principal = principal
        self.cset = cset
        self.index = YearIndex.load(db, year)
        self.existing = {c.id: c for c in cset.constraints}
        self.plans: dict[int, RowPlan] = {}

    def validate(self, payload: dict[str, Any]) -> ValidationResult:
        spec = CONSTRAINT_SHEET
        sheet = SheetResult(spec=spec)
        sheet.sheet_issues = [sp.Issue(**i) for i in payload.get("issues", [])]
        if not can_edit_set(self.principal, self.cset):
            sheet.sheet_issues.append(
                sp.Issue(SHEET_NAME, 0, None, "Bạn không có quyền sửa bộ điều kiện này.")
            )
        seen_ids: set[int] = set()
        for raw in payload.get("rows", []):
            row = sp.convert_row(spec, raw["row"], raw["values"])
            sheet.rows.append(row)
            self._check_row(row, seen_ids, sheet)
        if not payload.get("rows") and not sheet.sheet_issues:
            sheet.sheet_issues.append(sp.Issue(SHEET_NAME, 0, None, "Sheet không có dòng nào."))
        return ValidationResult(sheets={SHEET_NAME: sheet}, general=[])

    def _error(self, row: sp.ParsedRow, column: str | None, message: str) -> None:
        row.issues.append(sp.Issue(SHEET_NAME, row.row, column, message))

    def _cell(self, row: sp.ParsedRow, column: str, parse: Any) -> Any:
        try:
            return parse()
        except sp.CellError as exc:
            self._error(row, column, f"{column}: {exc}.")
            return None

    def _check_row(self, row: sp.ParsedRow, seen_ids: set[int], sheet: SheetResult) -> None:
        if row.has_error:
            return
        d = row.data
        type_code = _find_plugin(d["type"])
        if type_code is None:
            self._error(row, "Loại", f"Không có loại điều kiện '{d['type']}'.")
            return
        scope = self._cell(row, "Áp dụng cho", lambda: parse_scope(d["scope"], self.index))
        time = self._cell(row, "Thời gian", lambda: parse_time(d["time"]))
        params = self._cell(row, "Tham số", lambda: parse_params(type_code, d["params"]))
        strength = self._cell(
            row, "Mức", lambda: _by_label(d["strength"], STRENGTH_LABELS, {"uu tien tb": "medium"})
        )
        valid_kind = self._cell(
            row,
            "Hiệu lực",
            lambda: _by_label(
                d["valid_kind"],
                VALIDITY_LABELS,
                {"ca nam": "year", "hk1": "semester1", "hk2": "semester2"},
            ),
        )
        visibility = self._cell(
            row,
            "Ai xem lý do",
            lambda: _by_label(d["reason_visibility"], VISIBILITY_LABELS, {"pht, ht": "managers"}),
        )
        if row.has_error:
            return

        target: Constraint | None = None
        if d["id"] is not None:
            if d["id"] in seen_ids:
                self._error(row, "Mã điều kiện", f"Mã điều kiện {d['id']} lặp lại trong file.")
                return
            seen_ids.add(d["id"])
            target = self.existing.get(d["id"])
            if target is None:
                self._error(
                    row,
                    "Mã điều kiện",
                    f"Bộ này không có điều kiện mã {d['id']}. Xóa mã để thêm điều kiện mới.",
                )
                return
            if target.availability_id is not None:
                self._error(row, "Mã điều kiện", "Điều kiện từ lịch bận GV sửa ở trang Lịch bận.")
                return

        reason = d["reason"]
        if target is not None and reason == HIDDEN_REASON:
            reason = target.reason  # người xuất file không xem được lý do: giữ nguyên
        data = ConstraintData(
            type_code=type_code,
            scope=scope or {},
            time=time or {},
            params=params or {},
            strength=strength or Strength.REQUIRED,
            weight=d["weight"],
            valid_kind=valid_kind or ValidityKind.YEAR,
            valid_from=d["valid_from"],
            valid_to=d["valid_to"],
            reason=reason,
            reason_visibility=visibility or ReasonVisibility.ALL,
            is_enabled=True if d["is_enabled"] is None else d["is_enabled"],
            is_locked=target.is_locked if target is not None else False,
        )
        checked = check_constraint(self.index, data, self.cset.school_level)
        for message in checked.errors:
            self._error(row, None, message)
        if checked.spec is None:
            return
        if target is not None and _same(target, data, checked.spec):
            sheet.actions[row.row] = "unchanged"  # không ghi gì nên không cần quyền sửa
            return
        if target is not None:
            before_levels = self.index.touched_levels(Scope.model_validate(target.scope or {}))
            allowed = can_edit_constraint(
                self.principal, self.cset, target, before_levels
            ) and can_edit_constraint(self.principal, self.cset, target, checked.levels)
        else:
            dummy = Constraint(is_locked=False)
            allowed = can_edit_constraint(self.principal, self.cset, dummy, checked.levels)
        if not allowed:
            message = (
                "Điều kiện theo quy định của Bộ chỉ Hiệu trưởng hoặc Quản trị sửa."
                if target is not None and target.is_locked
                else "Điều kiện này thuộc cấp bạn không phụ trách."
            )
            self._error(row, None, message)
            return
        self.plans[row.row] = RowPlan(data, target.id if target else None, checked.levels)
        sheet.actions[row.row] = "update" if target is not None else "create"

    def write(self, result: ValidationResult, request: Any = None) -> dict[str, dict[str, int]]:
        counts = {"created": 0, "updated": 0, "unchanged": 0}
        order = next_sort_order(self.db, self.cset.id)
        sheet = result.sheets[SHEET_NAME]
        for row in sheet.rows:
            plan = self.plans.get(row.row)
            if plan is None:
                counts["unchanged"] += sheet.actions.get(row.row) == "unchanged"
                continue
            checked = check_constraint(self.index, plan.data, self.cset.school_level)
            assert checked.spec is not None
            if plan.target_id is None:
                c = Constraint(
                    set_id=self.cset.id,
                    source=ConstraintSource.IMPORT.value,
                    approval_status=ApprovalStatus.APPROVED.value,
                    sort_order=order,
                    created_by=self.principal.user.id,
                )
                apply_data(c, plan.data, checked.spec)
                self.db.add(c)
                self.db.flush()
                order += 10
                counts["created"] += 1
                audit.record(
                    self.db,
                    actor_id=self.principal.user.id,
                    action="import_create",
                    entity_type="constraint",
                    entity_id=c.id,
                    after=audit_snapshot(c),
                    request=request,
                )
                continue
            c = self.existing[plan.target_id]
            before = audit_snapshot(c)
            apply_data(c, plan.data, checked.spec)
            self.db.flush()
            old, new = audit.changed_only(before, audit_snapshot(c))
            if not new:
                counts["unchanged"] += 1
                continue
            counts["updated"] += 1
            audit.record(
                self.db,
                actor_id=self.principal.user.id,
                action="import_update",
                entity_type="constraint",
                entity_id=c.id,
                before=old,
                after=new,
                request=request,
            )
        return {SHEET_NAME: counts}
