"""Nhập danh mục từ Excel: đọc, kiểm tra từng dòng, xem trước, rồi ghi vào CSDL.

Quy tắc:
  - Mã đã có trong năm học thì cập nhật, mã mới thì thêm. Không xóa dữ liệu nào.
  - Còn lỗi ở bất kỳ dòng nào thì không ghi gì (tránh dữ liệu nửa vời).
  - Dòng lỗi không kéo theo lỗi ở dòng khác: mã có mặt trong file (dù dòng đó lỗi)
    vẫn được coi là "có" khi kiểm tra tham chiếu, để báo đúng những dòng sai.
"""

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.permissions import Principal
from app.models.catalog import (
    CurriculumPlan,
    Department,
    Period,
    Room,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.enums import SchoolLevel, level_of_grade
from app.models.school_year import SchoolYear
from app.services import sheet_parser as sp
from app.services.catalog import ensure_public_link, level_label, subject_fits_level
from app.services.sheet_parser import CellError, Column, Issue, ParsedRow, SheetSpec

EXPECTED_MINUTES = {SchoolLevel.PRIMARY.value: 35, SchoolLevel.SECONDARY.value: 45}


def to_phone(value: str) -> str:
    if not re.fullmatch(r"[0-9 +.\-]{6,20}", value):
        raise CellError(f"'{value}' không phải số điện thoại")
    return value


def _bool_col(key: str, header: str, hint: str) -> Column:
    return Column(key, header, sp.to_bool, hint=hint, choices=["x"])


PERIODS = SheetSpec(
    "Khung tiết",
    [
        Column("school_level", "Cấp", sp.to_level, True, "TH hoặc THCS", ["TH", "THCS"]),
        Column("session", "Buổi", sp.to_session, True, "Sáng hoặc Chiều", ["Sáng", "Chiều"]),
        Column("period_number", "Tiết", sp.to_int(1, 10), True, "Tiết thứ mấy trong buổi: 1, 2…"),
        Column("start_time", "Bắt đầu", sp.to_time, True, "Giờ bắt đầu, ví dụ 07:00"),
        Column("end_time", "Kết thúc", sp.to_time, True, "Giờ kết thúc, ví dụ 07:35"),
    ],
    "Khung giờ từng tiết. Tiểu học 35 phút, THCS 45 phút.",
)
DEPARTMENTS = SheetSpec(
    "Tổ chuyên môn",
    [
        Column("code", "Mã tổ", sp.to_code, True, "Mã ngắn, không trùng, ví dụ TOAN-TIN"),
        Column("name", "Tên tổ", sp.to_text(150), True),
    ],
)
TEACHERS = SheetSpec(
    "Giáo viên",
    [
        Column("code", "Mã GV", sp.to_code, True, "Mã không trùng, ví dụ GV001"),
        Column("full_name", "Họ và tên", sp.to_text(150), True),
        Column("department_code", "Mã tổ", sp.to_code, hint="Mã tổ ở sheet Tổ chuyên môn"),
        _bool_col("is_department_head", "Tổ trưởng", "Đánh x nếu là tổ trưởng"),
        Column("weekly_quota", "Định mức tiết/tuần", sp.to_int(0, 60), True, "TH 23, THCS 19"),
        _bool_col("teaches_primary", "Dạy TH", "Đánh x nếu dạy Tiểu học"),
        _bool_col("teaches_secondary", "Dạy THCS", "Đánh x nếu dạy THCS"),
        Column("phone", "Số điện thoại", to_phone, hint="Không bắt buộc; chỉ QT/HT/PHT xem"),
    ],
)
SUBJECTS = SheetSpec(
    "Môn học",
    [
        Column("code", "Mã môn", sp.to_code, True, "Ví dụ TOAN, NV, TA"),
        Column("name", "Tên môn", sp.to_text(150), True),
        Column("short_name", "Tên viết tắt", sp.to_text(30), hint="Hiện trong ô TKB, vd Toán"),
        Column(
            "school_level",
            "Cấp",
            sp.to_level,
            hint="TH, THCS, hoặc để trống nếu dùng cho cả hai cấp",
            choices=["TH", "THCS"],
        ),
        Column(
            "required_room_type",
            "Loại phòng cần",
            sp.to_room_type,
            hint="Để trống nếu học ở phòng lớp",
            choices=sp.ROOM_TYPE_CHOICES,
        ),
        _bool_col("is_fixed_activity", "Tiết cố định", "Đánh x với Chào cờ, Sinh hoạt lớp"),
    ],
)
ROOMS = SheetSpec(
    "Phòng",
    [
        Column("code", "Mã phòng", sp.to_code, True),
        Column("name", "Tên phòng", sp.to_text(150), True),
        Column(
            "room_type",
            "Loại phòng",
            sp.to_room_type,
            hint="Để trống = phòng học thường",
            choices=sp.ROOM_TYPE_CHOICES,
        ),
        Column("capacity", "Sức chứa", sp.to_int(1, 500)),
    ],
)
CLASSES = SheetSpec(
    "Lớp",
    [
        Column("code", "Mã lớp", sp.to_code, True, "Ví dụ 1A, 6B"),
        Column("name", "Tên lớp", sp.to_text(100), hint="Để trống = Lớp + mã lớp"),
        Column("grade", "Khối", sp.to_int(1, 9), True, "1–5 Tiểu học, 6–9 THCS"),
        Column("homeroom_code", "Mã GVCN", sp.to_code, hint="Mã GV ở sheet Giáo viên"),
        Column("room_code", "Mã phòng", sp.to_code, hint="Phòng học của lớp"),
        Column("student_count", "Sĩ số", sp.to_int(1, 100)),
    ],
)
CURRICULUM = SheetSpec(
    "Kế hoạch tiết",
    [
        Column("grade", "Khối", sp.to_int(1, 9), True),
        Column("subject_code", "Mã môn", sp.to_code, True),
        Column("periods_per_week", "Số tiết/tuần", sp.to_int(0, 20), True),
        Column("double_periods", "Số tiết đôi", sp.to_int(0, 10), hint="Số cặp tiết liền nhau"),
    ],
    "Số tiết/tuần mỗi môn theo khối (CT GDPT 2018 và kế hoạch nhà trường).",
)
ASSIGNMENTS = SheetSpec(
    "Phân công",
    [
        Column("teacher_code", "Mã GV", sp.to_code, True),
        Column("class_code", "Mã lớp", sp.to_code, True),
        Column("subject_code", "Mã môn", sp.to_code, True),
        Column("periods_per_week", "Số tiết/tuần", sp.to_int(1, 20), True),
        Column(
            "part_name",
            "Phân môn",
            sp.to_text(50),
            hint="Khi nhiều GV cùng dạy một môn của lớp, vd Vật lí, Sinh học, Lịch sử, Địa lí",
        ),
    ],
    "Mỗi dòng: giáo viên dạy môn nào ở lớp nào. Môn do nhiều GV cùng dạy (KHTN, Lịch sử và "
    "Địa lí…) thì mỗi GV một dòng, tổng số tiết các dòng bằng kế hoạch tiết. Lớp và môn có trong "
    "file được thay bằng đúng các dòng trong file.",
)

CATALOG_SHEETS = [PERIODS, DEPARTMENTS, TEACHERS, SUBJECTS, ROOMS, CLASSES, CURRICULUM, ASSIGNMENTS]
GUIDE_SHEET = "Hướng dẫn"


# ---------- Đọc file thành dữ liệu thô (lưu vào bản xem trước) ----------


def read_catalog_file(content: bytes) -> dict[str, Any]:
    sheets = sp.load(content)
    payload: dict[str, Any] = {"sheets": {}, "ignored": []}
    known = {sp.plain_key(spec.name) for spec in CATALOG_SHEETS} | {sp.plain_key(GUIDE_SHEET)}
    for key, ws in sheets.items():
        if key not in known:
            payload["ignored"].append(ws.title)
    for spec in CATALOG_SHEETS:
        ws = sp.find_sheet(sheets, spec)
        if ws is None:
            continue
        rows, issues = sp.read_rows(ws, spec)
        payload["sheets"][spec.name] = {
            "rows": rows,
            "issues": [issue.as_dict() for issue in issues],
        }
    return payload


# ---------- Kiểm tra ----------


@dataclass
class SheetResult:
    spec: SheetSpec
    rows: list[ParsedRow] = field(default_factory=list)
    sheet_issues: list[Issue] = field(default_factory=list)
    actions: dict[int, str] = field(default_factory=dict)  # dòng -> create | update


@dataclass
class ValidationResult:
    sheets: dict[str, SheetResult]
    general: list[Issue]

    @property
    def issues(self) -> list[Issue]:
        result = list(self.general)
        for sheet in self.sheets.values():
            result += sheet.sheet_issues
            for row in sheet.rows:
                result += row.issues
        return result

    @property
    def has_error(self) -> bool:
        return any(issue.severity == "error" for issue in self.issues)


class CatalogValidator:
    def __init__(self, db: Session, year: SchoolYear, principal: Principal) -> None:
        self.db = db
        self.year = year
        self.principal = principal
        yid = year.id

        def by(model: Any, key: Callable[[Any], Any]) -> dict[Any, Any]:
            return {
                key(obj): obj
                for obj in db.scalars(select(model).where(model.school_year_id == yid))
            }

        self.db_periods = by(Period, lambda p: (p.school_level, p.session, p.period_number))
        self.db_departments = by(Department, lambda d: d.code)
        self.db_teachers = by(Teacher, lambda t: t.code)
        self.db_subjects = by(Subject, lambda s: s.code)
        self.db_rooms = by(Room, lambda r: r.code)
        self.db_classes = by(SchoolClass, lambda c: c.code)
        subjects_by_id = {s.id: s for s in self.db_subjects.values()}
        classes_by_id = {c.id: c for c in self.db_classes.values()}
        self.db_curriculum = by(
            CurriculumPlan, lambda p: (p.grade, subjects_by_id[p.subject_id].code)
        )
        teachers_by_id = {t.id: t for t in self.db_teachers.values()}
        self.db_assignments = by(
            TeachingAssignment,
            lambda a: (
                classes_by_id[a.class_id].code,
                subjects_by_id[a.subject_id].code,
                teachers_by_id[a.teacher_id].code,
            ),
        )
        # Dữ liệu có trong file (dòng đầu tiên của mỗi mã)
        self.file: dict[str, dict[Any, ParsedRow]] = {spec.name: {} for spec in CATALOG_SHEETS}

    # --- tiện ích ---

    def _error(self, row: ParsedRow, spec: SheetSpec, column: str | None, message: str) -> None:
        row.issues.append(Issue(spec.name, row.row, column, message))

    def _warn(self, row: ParsedRow, spec: SheetSpec, column: str | None, message: str) -> None:
        row.issues.append(Issue(spec.name, row.row, column, message, "warning"))

    def _check_level(self, row: ParsedRow, spec: SheetSpec, level: str | None) -> None:
        if level is not None and level not in self.principal.writable_levels:
            self._error(row, spec, None, f"Bạn không phụ trách cấp {level_label(level)}.")

    def _ref(
        self,
        row: ParsedRow,
        spec: SheetSpec,
        key: str,
        target: str,
        db_map: dict[Any, Any],
        label: str,
    ) -> None:
        code = row.data.get(key)
        if code is None:
            return
        if code not in self.file[target] and code not in db_map:
            header = spec.column(key).header
            self._error(
                row,
                spec,
                header,
                f"{header}: không có {label} mã '{code}' "
                f"(trong sheet {target} hoặc dữ liệu đã có).",
            )

    def _grade_of_class(self, code: str | None) -> int | None:
        if code is None:
            return None
        row = self.file["Lớp"].get(code)
        if row is not None:
            return row.data.get("grade")
        school_class = self.db_classes.get(code)
        return school_class.grade if school_class else None

    def _subject_level(self, code: str | None) -> tuple[bool, str | None]:
        """(có tìm thấy, cấp của môn)."""
        if code is None:
            return False, None
        row = self.file["Môn học"].get(code)
        if row is not None:
            return True, row.data.get("school_level")
        subject = self.db_subjects.get(code)
        if subject is not None:
            return True, subject.school_level
        return False, None

    def _teacher_levels(self, code: str | None) -> tuple[bool, bool] | None:
        if code is None:
            return None
        row = self.file["Giáo viên"].get(code)
        if row is not None:
            return bool(row.data.get("teaches_primary")), bool(row.data.get("teaches_secondary"))
        teacher = self.db_teachers.get(code)
        if teacher is not None:
            return teacher.teaches_primary, teacher.teaches_secondary
        return None

    # --- kiểm tra từng sheet ---

    KEYS: dict[str, Callable[[dict[str, Any]], Any]] = {
        "Khung tiết": lambda d: (d["school_level"], d["session"], d["period_number"]),
        "Tổ chuyên môn": lambda d: d["code"],
        "Giáo viên": lambda d: d["code"],
        "Môn học": lambda d: d["code"],
        "Phòng": lambda d: d["code"],
        "Lớp": lambda d: d["code"],
        "Kế hoạch tiết": lambda d: (d["grade"], d["subject_code"]),
        "Phân công": lambda d: (d["class_code"], d["subject_code"], d["teacher_code"]),
    }
    KEY_LABELS = {
        "Khung tiết": "tiết (cấp, buổi, số tiết)",
        "Tổ chuyên môn": "mã tổ",
        "Giáo viên": "mã GV",
        "Môn học": "mã môn",
        "Phòng": "mã phòng",
        "Lớp": "mã lớp",
        "Kế hoạch tiết": "khối và môn",
        "Phân công": "lớp, môn và GV",
    }

    def _db_map(self, sheet: str) -> dict[Any, Any]:
        return {
            "Khung tiết": self.db_periods,
            "Tổ chuyên môn": self.db_departments,
            "Giáo viên": self.db_teachers,
            "Môn học": self.db_subjects,
            "Phòng": self.db_rooms,
            "Lớp": self.db_classes,
            "Kế hoạch tiết": self.db_curriculum,
            "Phân công": self.db_assignments,
        }[sheet]

    def validate(self, payload: dict[str, Any]) -> ValidationResult:
        general: list[Issue] = []
        for name in payload.get("ignored", []):
            general.append(
                Issue(name, 0, None, f"Sheet '{name}' không thuộc mẫu, bỏ qua.", "warning")
            )
        results: dict[str, SheetResult] = {}
        raw_sheets = payload.get("sheets", {})
        if not raw_sheets:
            general.append(
                Issue(
                    "", 0, None, "File không có sheet nào đúng mẫu. Hãy tải file mẫu và điền theo."
                )
            )

        # Lượt 1: chuyển giá trị, ghi nhận mã có trong file, bắt trùng mã
        for spec in CATALOG_SHEETS:
            raw = raw_sheets.get(spec.name)
            if raw is None:
                continue
            result = SheetResult(spec, sheet_issues=[Issue(**i) for i in raw["issues"]])
            key_fn = self.KEYS[spec.name]
            first_row: dict[Any, int] = {}
            for item in raw["rows"]:
                row = sp.convert_row(spec, item["row"], item["values"])
                result.rows.append(row)
                try:
                    key = key_fn(row.data)
                except KeyError:
                    continue
                if key is None or (isinstance(key, tuple) and None in key):
                    continue
                if key in first_row:
                    self._error(
                        row,
                        spec,
                        None,
                        f"Trùng {self.KEY_LABELS[spec.name]} với dòng {first_row[key]}.",
                    )
                    continue
                first_row[key] = row.row
                self.file[spec.name][key] = row
                result.actions[row.row] = "update" if key in self._db_map(spec.name) else "create"
            results[spec.name] = result

        # Lượt 2: tham chiếu và quy tắc nghiệp vụ
        checks = {
            "Khung tiết": self._check_period,
            "Giáo viên": self._check_teacher,
            "Lớp": self._check_class,
            "Kế hoạch tiết": self._check_curriculum,
            "Phân công": self._check_assignment,
        }
        homeroom_seen: dict[str, int] = {}
        for name, result in results.items():
            check = checks.get(name)
            for row in result.rows:
                if check:
                    check(row, result.spec)
                if name == "Lớp" and row.data.get("homeroom_code"):
                    code = row.data["homeroom_code"]
                    if code in homeroom_seen:
                        self._warn(
                            row,
                            result.spec,
                            "Mã GVCN",
                            f"GV {code} đã là GVCN lớp khác (dòng {homeroom_seen[code]}).",
                        )
                    homeroom_seen.setdefault(code, row.row)
        if "Phân công" in results:
            self._check_assignment_totals(results["Phân công"])
        return ValidationResult(results, general)

    def _check_period(self, row: ParsedRow, spec: SheetSpec) -> None:
        d = row.data
        self._check_level(row, spec, d.get("school_level"))
        start, end = d.get("start_time"), d.get("end_time")
        if start and end:
            if end <= start:
                self._error(row, spec, "Kết thúc", "Giờ kết thúc phải sau giờ bắt đầu.")
            else:
                minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
                expected = EXPECTED_MINUTES.get(d.get("school_level") or "")
                if expected and minutes != expected:
                    self._warn(
                        row,
                        spec,
                        None,
                        f"Tiết dài {minutes} phút (thường {expected} phút với "
                        f"{level_label(d['school_level'])}).",
                    )

    def _check_teacher(self, row: ParsedRow, spec: SheetSpec) -> None:
        d = row.data
        self._ref(row, spec, "department_code", "Tổ chuyên môn", self.db_departments, "tổ")
        if d.get("is_department_head") and not d.get("department_code"):
            self._error(row, spec, "Mã tổ", "Tổ trưởng phải ghi Mã tổ.")
        if not d.get("teaches_primary") and not d.get("teaches_secondary"):
            self._warn(row, spec, None, "Chưa đánh dấu GV dạy cấp nào (Dạy TH / Dạy THCS).")

    def _check_class(self, row: ParsedRow, spec: SheetSpec) -> None:
        d = row.data
        if d.get("grade"):
            self._check_level(row, spec, level_of_grade(d["grade"]).value)
        self._ref(row, spec, "homeroom_code", "Giáo viên", self.db_teachers, "giáo viên")
        self._ref(row, spec, "room_code", "Phòng", self.db_rooms, "phòng")

    def _check_curriculum(self, row: ParsedRow, spec: SheetSpec) -> None:
        d = row.data
        if d.get("grade"):
            self._check_level(row, spec, level_of_grade(d["grade"]).value)
        self._ref(row, spec, "subject_code", "Môn học", self.db_subjects, "môn")
        found, subject_level = self._subject_level(d.get("subject_code"))
        if found and d.get("grade"):
            level = level_of_grade(d["grade"]).value
            if not subject_fits_level(subject_level, level):
                self._error(
                    row,
                    spec,
                    "Mã môn",
                    f"Môn {d['subject_code']} không dùng cho khối {d['grade']}.",
                )
        periods, doubles = d.get("periods_per_week"), d.get("double_periods")
        if periods is not None and doubles and doubles * 2 > periods:
            self._error(row, spec, "Số tiết đôi", "Số tiết đôi nhiều hơn số tiết trong tuần.")

    def _check_assignment(self, row: ParsedRow, spec: SheetSpec) -> None:
        d = row.data
        self._ref(row, spec, "teacher_code", "Giáo viên", self.db_teachers, "giáo viên")
        self._ref(row, spec, "class_code", "Lớp", self.db_classes, "lớp")
        self._ref(row, spec, "subject_code", "Môn học", self.db_subjects, "môn")
        grade = self._grade_of_class(d.get("class_code"))
        if grade is None:
            return
        level = level_of_grade(grade).value
        self._check_level(row, spec, level)
        found, subject_level = self._subject_level(d.get("subject_code"))
        if found and not subject_fits_level(subject_level, level):
            self._error(
                row,
                spec,
                "Mã môn",
                f"Môn {d['subject_code']} không dùng cho lớp {d['class_code']}.",
            )
        levels = self._teacher_levels(d.get("teacher_code"))
        if levels is not None:
            teaches = levels[0] if level == SchoolLevel.PRIMARY else levels[1]
            if not teaches:
                self._warn(
                    row,
                    spec,
                    "Mã GV",
                    f"GV {d['teacher_code']} chưa được đánh dấu dạy {level_label(level)}.",
                )

    def _plan_periods(self, grade: int, subject_code: str) -> int | None:
        plan_row = self.file["Kế hoạch tiết"].get((grade, subject_code))
        if plan_row is not None:
            return plan_row.data.get("periods_per_week")
        plan = self.db_curriculum.get((grade, subject_code))
        return plan.periods_per_week if plan is not None else None

    def _check_assignment_totals(self, result: "SheetResult") -> None:
        """Tổng số tiết các GV cùng dạy một môn của lớp phải bằng kế hoạch tiết của khối."""
        groups: dict[tuple[str, str], list[ParsedRow]] = defaultdict(list)
        for row in result.rows:
            d = row.data
            if row.has_error or not d.get("class_code") or not d.get("subject_code"):
                continue
            groups[(d["class_code"], d["subject_code"])].append(row)
        for (class_code, subject_code), rows in groups.items():
            grade = self._grade_of_class(class_code)
            if grade is None:
                continue
            planned = self._plan_periods(grade, subject_code)
            total = sum(r.data.get("periods_per_week") or 0 for r in rows)
            if planned is not None and total != planned:
                who = ""
                if len(rows) > 1:
                    who = (
                        " ("
                        + ", ".join(f"dòng {r.row}: {r.data.get('periods_per_week')}" for r in rows)
                        + ")"
                    )
                self._warn(
                    rows[0],
                    result.spec,
                    "Số tiết/tuần",
                    f"Lớp {class_code} môn {subject_code}: tổng {total} tiết{who}, "
                    f"kế hoạch khối {grade} là {planned} tiết/tuần.",
                )


# ---------- Ghi vào CSDL ----------


class CatalogWriter:
    """Ghi dữ liệu đã kiểm tra (không còn lỗi) vào CSDL: thêm mới hoặc cập nhật theo mã."""

    def __init__(
        self, db: Session, year: SchoolYear, principal: Principal, validator: CatalogValidator
    ) -> None:
        self.db = db
        self.year = year
        self.principal = principal
        self.v = validator
        self.counts: dict[str, dict[str, int]] = {}
        self.request = None

    def _save(
        self, sheet: str, entity: str, existing: Any, model: Any, values: dict[str, Any]
    ) -> Any:
        counts = self.counts.setdefault(sheet, {"created": 0, "updated": 0, "unchanged": 0})
        if existing is None:
            obj = model(school_year_id=self.year.id, **values)
            self.db.add(obj)
            self.db.flush()
            counts["created"] += 1
            audit.record(
                self.db,
                actor_id=self.principal.user.id,
                action="import_create",
                entity_type=entity,
                entity_id=obj.id,
                after=audit.snapshot(obj),
                request=self.request,
            )
            return obj
        before = audit.snapshot(existing)
        for key, value in values.items():
            setattr(existing, key, value)
        self.db.flush()
        old, new = audit.changed_only(before, audit.snapshot(existing))
        if new:
            counts["updated"] += 1
            audit.record(
                self.db,
                actor_id=self.principal.user.id,
                action="import_update",
                entity_type=entity,
                entity_id=existing.id,
                before=old,
                after=new,
                request=self.request,
            )
        else:
            counts["unchanged"] += 1
        return existing

    def write(self, result: ValidationResult, request: Any = None) -> dict[str, dict[str, int]]:
        self.request = request
        v = self.v
        rows = {
            name: [r for r in res.rows if r.row in res.actions]
            for name, res in result.sheets.items()
        }

        for row in rows.get("Khung tiết", []):
            d = row.data
            key = (d["school_level"], d["session"], d["period_number"])
            v.db_periods[key] = self._save(
                "Khung tiết",
                "periods",
                v.db_periods.get(key),
                Period,
                {
                    "school_level": d["school_level"],
                    "session": d["session"],
                    "period_number": d["period_number"],
                    "start_time": d["start_time"],
                    "end_time": d["end_time"],
                },
            )
        for row in rows.get("Tổ chuyên môn", []):
            d = row.data
            v.db_departments[d["code"]] = self._save(
                "Tổ chuyên môn",
                "departments",
                v.db_departments.get(d["code"]),
                Department,
                {"code": d["code"], "name": d["name"]},
            )
        for row in rows.get("Giáo viên", []):
            d = row.data
            department = v.db_departments.get(d.get("department_code"))
            v.db_teachers[d["code"]] = self._save(
                "Giáo viên",
                "teachers",
                v.db_teachers.get(d["code"]),
                Teacher,
                {
                    "code": d["code"],
                    "full_name": d["full_name"],
                    "department_id": department.id if department else None,
                    "is_department_head": bool(d.get("is_department_head")),
                    "weekly_quota": d["weekly_quota"],
                    "phone": d.get("phone"),
                    "teaches_primary": bool(d.get("teaches_primary")),
                    "teaches_secondary": bool(d.get("teaches_secondary")),
                },
            )
        for row in rows.get("Môn học", []):
            d = row.data
            v.db_subjects[d["code"]] = self._save(
                "Môn học",
                "subjects",
                v.db_subjects.get(d["code"]),
                Subject,
                {
                    "code": d["code"],
                    "name": d["name"],
                    "short_name": d.get("short_name") or d["name"][:30],
                    "school_level": d.get("school_level"),
                    "required_room_type": d.get("required_room_type"),
                    "is_fixed_activity": bool(d.get("is_fixed_activity")),
                },
            )
        for row in rows.get("Phòng", []):
            d = row.data
            v.db_rooms[d["code"]] = self._save(
                "Phòng",
                "rooms",
                v.db_rooms.get(d["code"]),
                Room,
                {
                    "code": d["code"],
                    "name": d["name"],
                    "room_type": d.get("room_type") or "standard",
                    "capacity": d.get("capacity"),
                },
            )
        for row in rows.get("Lớp", []):
            d = row.data
            homeroom = v.db_teachers.get(d.get("homeroom_code"))
            room = v.db_rooms.get(d.get("room_code"))
            school_class = self._save(
                "Lớp",
                "classes",
                v.db_classes.get(d["code"]),
                SchoolClass,
                {
                    "code": d["code"],
                    "name": d.get("name") or f"Lớp {d['code']}",
                    "grade": d["grade"],
                    "school_level": level_of_grade(d["grade"]).value,
                    "homeroom_teacher_id": homeroom.id if homeroom else None,
                    "default_room_id": room.id if room else None,
                    "student_count": d.get("student_count"),
                },
            )
            ensure_public_link(self.db, school_class, self.principal.user.id)
            v.db_classes[d["code"]] = school_class
        for row in rows.get("Kế hoạch tiết", []):
            d = row.data
            key = (d["grade"], d["subject_code"])
            v.db_curriculum[key] = self._save(
                "Kế hoạch tiết",
                "curriculum_plans",
                v.db_curriculum.get(key),
                CurriculumPlan,
                {
                    "grade": d["grade"],
                    "subject_id": v.db_subjects[d["subject_code"]].id,
                    "periods_per_week": d["periods_per_week"],
                    "double_periods": d.get("double_periods") or 0,
                },
            )
        file_keys: set[tuple[str, str, str]] = set()
        for row in rows.get("Phân công", []):
            d = row.data
            key = (d["class_code"], d["subject_code"], d["teacher_code"])
            file_keys.add(key)
            v.db_assignments[key] = self._save(
                "Phân công",
                "teaching_assignments",
                v.db_assignments.get(key),
                TeachingAssignment,
                {
                    "teacher_id": v.db_teachers[d["teacher_code"]].id,
                    "class_id": v.db_classes[d["class_code"]].id,
                    "subject_id": v.db_subjects[d["subject_code"]].id,
                    "periods_per_week": d["periods_per_week"],
                    "part_name": d.get("part_name"),
                },
            )
        # Lớp và môn có trong file: GV không còn trong file thì bỏ phân công cũ
        groups = {(c, s) for c, s, _ in file_keys}
        for key, existing in list(v.db_assignments.items()):
            if key[:2] in groups and key not in file_keys:
                counts = self.counts.setdefault(
                    "Phân công", {"created": 0, "updated": 0, "unchanged": 0}
                )
                counts["deleted"] = counts.get("deleted", 0) + 1
                audit.record(
                    self.db,
                    actor_id=self.principal.user.id,
                    action="import_delete",
                    entity_type="teaching_assignments",
                    entity_id=existing.id,
                    before=audit.snapshot(existing),
                    request=self.request,
                    note="Lớp và môn này trong file do GV khác dạy",
                )
                self.db.delete(existing)
                del v.db_assignments[key]
        self.db.flush()
        return self.counts
