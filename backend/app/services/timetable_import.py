"""Nhập TKB đang dùng từ Excel vào base_timetable, trạng thái "Đã ban hành".

Mỗi dòng: Lớp | Thứ | Buổi | Tiết | Môn | Mã GV | Phòng.
Kiểm tra trùng theo GIỜ THỰC TẾ (không theo số tiết), vì TH và THCS có khung tiết khác nhau
và một GV có thể dạy cả hai cấp.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.errors import AppError
from app.core.permissions import Principal
from app.models.catalog import (
    CurriculumPlan,
    Period,
    Room,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.enums import DAY_LABELS, DAY_SESSION_LABELS, RoomType, TimetableStatus
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry, ImportBatch
from app.models.workflow import TimetableStatusHistory
from app.services import sheet_parser as sp
from app.services.auth import utcnow
from app.services.catalog import level_label, subject_fits_level
from app.services.catalog_import import SheetResult, ValidationResult
from app.services.sheet_parser import Column, Issue, ParsedRow, SheetSpec

TIMETABLE_SHEET = SheetSpec(
    "TKB",
    [
        Column("class_code", "Lớp", sp.to_code, True, "Mã lớp, ví dụ 6A"),
        Column("day", "Thứ", sp.to_day, True, "Thứ 2 … Thứ 7", [f"Thứ {d}" for d in range(2, 8)]),
        Column("session", "Buổi", sp.to_session, True, "Sáng hoặc Chiều", ["Sáng", "Chiều"]),
        Column("period_number", "Tiết", sp.to_int(1, 10), True, "Tiết thứ mấy trong buổi"),
        Column("subject_code", "Môn", sp.to_code, True, "Mã môn ở danh mục Môn học"),
        Column("teacher_code", "Mã GV", sp.to_code, hint="Bỏ trống được với tiết cố định"),
        Column("room_code", "Phòng", sp.to_code, hint="Bỏ trống = phòng của lớp"),
    ],
    "Mỗi dòng là một tiết của một lớp. Chỉ nhập lớp thuộc cấp đã chọn khi nhập.",
)
TIMETABLE_INTRO = [
    "Mỗi dòng là một tiết học của một lớp trong tuần. Cột có dấu * là bắt buộc.",
    "Nhập riêng TKB Tiểu học và TKB THCS (chọn cấp khi tải file lên).",
    "Mã lớp, mã môn, mã GV, mã phòng phải có sẵn trong danh mục năm học.",
    "Hệ thống báo trùng GV, trùng phòng theo giờ thực tế, kể cả GV dạy hai cấp.",
    "TKB nhập vào ở trạng thái Đã ban hành; TKB cũ cùng cấp chuyển Hết hiệu lực.",
]


@dataclass
class TimetableOptions:
    school_level: str
    code: str
    effective_from: date
    note: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TimetableOptions":
        return cls(
            school_level=data["school_level"],
            code=data["code"],
            effective_from=date.fromisoformat(data["effective_from"]),
            note=data.get("note"),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "school_level": self.school_level,
            "code": self.code,
            "effective_from": self.effective_from.isoformat(),
            "note": self.note,
        }


def read_timetable_file(content: bytes) -> dict[str, Any]:
    sheets = sp.load(content)
    ws = sp.find_sheet(sheets, TIMETABLE_SHEET)
    if ws is None:
        # Cho phép file chỉ có một sheet dữ liệu với tên khác
        data_sheets = [s for k, s in sheets.items() if k != sp.plain_key("Hướng dẫn")]
        ws = data_sheets[0] if len(data_sheets) == 1 else None
    if ws is None:
        issue = Issue("TKB", 0, None, "Không tìm thấy sheet 'TKB'. Hãy dùng file mẫu.")
        return {"rows": [], "issues": [issue.as_dict()]}
    rows, issues = sp.read_rows(ws, TIMETABLE_SHEET)
    return {"rows": rows, "issues": [i.as_dict() for i in issues]}


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _overlap(a: Period, b: Period) -> bool:
    return _minutes(a.start_time) < _minutes(b.end_time) and _minutes(b.start_time) < _minutes(
        a.end_time
    )


def _slot_text(day: int, period: Period) -> str:
    return (
        f"{DAY_LABELS[day]} tiết {period.period_number} buổi "
        f"{DAY_SESSION_LABELS[period.session].lower()} "
        f"({period.start_time:%H:%M}–{period.end_time:%H:%M})"
    )


@dataclass
class Booking:
    day: int
    period: Period
    class_code: str
    row: int | None  # None = ở TKB cấp khác đã ban hành


class TimetableValidator:
    def __init__(
        self, db: Session, year: SchoolYear, principal: Principal, options: TimetableOptions
    ) -> None:
        self.db = db
        self.year = year
        self.principal = principal
        self.options = options
        yid = year.id
        self.classes = {
            c.code: c
            for c in db.scalars(select(SchoolClass).where(SchoolClass.school_year_id == yid))
        }
        self.subjects = {
            s.code: s for s in db.scalars(select(Subject).where(Subject.school_year_id == yid))
        }
        self.teachers = {
            t.code: t for t in db.scalars(select(Teacher).where(Teacher.school_year_id == yid))
        }
        self.rooms = {r.code: r for r in db.scalars(select(Room).where(Room.school_year_id == yid))}
        self.periods = {
            (p.session, p.period_number): p
            for p in db.scalars(
                select(Period).where(
                    Period.school_year_id == yid, Period.school_level == options.school_level
                )
            )
        }

    def _other_level_bookings(self) -> tuple[dict[int, list[Booking]], dict[int, list[Booking]]]:
        """Lịch GV, phòng ở TKB cấp còn lại đang ban hành (để bắt trùng giữa hai cấp)."""
        teacher_busy: dict[int, list[Booking]] = defaultdict(list)
        room_busy: dict[int, list[Booking]] = defaultdict(list)
        entries = self.db.scalars(
            select(BaseTimetableEntry)
            .join(BaseTimetable)
            .options(
                selectinload(BaseTimetableEntry.period),
                selectinload(BaseTimetableEntry.school_class),
            )
            .where(
                BaseTimetable.school_year_id == self.year.id,
                BaseTimetable.school_level != self.options.school_level,
                BaseTimetable.status == TimetableStatus.PUBLISHED,
            )
        )
        for entry in entries:
            booking = Booking(entry.day_of_week, entry.period, entry.school_class.code, None)
            if entry.teacher_id:
                teacher_busy[entry.teacher_id].append(booking)
            if entry.room_id:
                room_busy[entry.room_id].append(booking)
        return teacher_busy, room_busy

    def validate(self, payload: dict[str, Any]) -> ValidationResult:
        spec = TIMETABLE_SHEET
        options = self.options
        level = options.school_level
        result = SheetResult(spec, sheet_issues=[Issue(**i) for i in payload.get("issues", [])])
        general: list[Issue] = []

        if level not in self.principal.writable_levels:
            general.append(
                Issue(spec.name, 0, None, f"Bạn không phụ trách cấp {level_label(level)}.")
            )
        duplicate_code = self.db.scalar(
            select(BaseTimetable).where(
                BaseTimetable.school_year_id == self.year.id, BaseTimetable.code == options.code
            )
        )
        if duplicate_code is not None:
            general.append(Issue(spec.name, 0, None, f"Số hiệu TKB '{options.code}' đã được dùng."))
        if not self.periods:
            general.append(
                Issue(
                    spec.name,
                    0,
                    None,
                    f"Chưa có khung tiết {level_label(level)}. Hãy nhập danh mục Khung tiết trước.",
                )
            )
        if not payload.get("rows") and not result.sheet_issues:
            general.append(Issue(spec.name, 0, None, "File không có dòng TKB nào."))

        other_teacher, other_room = self._other_level_bookings()
        class_slots: dict[tuple[str, int, int], int] = {}
        teacher_busy: dict[int, list[Booking]] = defaultdict(list)
        room_busy: dict[int, list[Booking]] = defaultdict(list)

        for item in payload.get("rows", []):
            row = sp.convert_row(spec, item["row"], item["values"])
            result.rows.append(row)
            if row.has_error:
                continue
            self._check_row(
                row, spec, class_slots, teacher_busy, room_busy, other_teacher, other_room
            )
            if not row.has_error:
                result.actions[row.row] = "create"

        general += self._plan_warnings(result.rows)
        return ValidationResult({spec.name: result}, general)

    def _check_row(
        self,
        row: ParsedRow,
        spec: SheetSpec,
        class_slots: dict[tuple[str, int, int], int],
        teacher_busy: dict[int, list[Booking]],
        room_busy: dict[int, list[Booking]],
        other_teacher: dict[int, list[Booking]],
        other_room: dict[int, list[Booking]],
    ) -> None:
        d = row.data
        level = self.options.school_level

        def error(column: str | None, message: str) -> None:
            row.issues.append(Issue(spec.name, row.row, column, message))

        def warn(column: str | None, message: str) -> None:
            row.issues.append(Issue(spec.name, row.row, column, message, "warning"))

        school_class = self.classes.get(d["class_code"])
        if school_class is None:
            error("Lớp", f"Không có lớp mã '{d['class_code']}' trong danh mục.")
        elif school_class.school_level != level:
            error(
                "Lớp",
                f"Lớp {school_class.code} thuộc {level_label(school_class.school_level)}, "
                f"không thuộc TKB {level_label(level)}.",
            )
        period = self.periods.get((d["session"], d["period_number"]))
        if period is None:
            error(
                "Tiết",
                f"Khung tiết {level_label(level)} không có tiết {d['period_number']} buổi "
                f"{DAY_SESSION_LABELS[d['session']].lower()}.",
            )
        subject = self.subjects.get(d["subject_code"])
        if subject is None:
            error("Môn", f"Không có môn mã '{d['subject_code']}' trong danh mục.")
        elif not subject_fits_level(subject.school_level, level):
            error("Môn", f"Môn {subject.name} không dùng cho {level_label(level)}.")

        teacher = None
        if d.get("teacher_code"):
            teacher = self.teachers.get(d["teacher_code"])
            if teacher is None:
                error("Mã GV", f"Không có giáo viên mã '{d['teacher_code']}' trong danh mục.")
        elif subject is not None and not subject.is_fixed_activity:
            error("Mã GV", "Thiếu Mã GV (chỉ tiết cố định như Chào cờ mới được bỏ trống).")

        room = None
        if d.get("room_code"):
            room = self.rooms.get(d["room_code"])
            if room is None:
                error("Phòng", f"Không có phòng mã '{d['room_code']}' trong danh mục.")
        elif school_class is not None and school_class.default_room_id:
            room = self.db.get(Room, school_class.default_room_id)

        if row.has_error or school_class is None or period is None or subject is None:
            return

        slot_key = (school_class.code, d["day"], period.id)
        if slot_key in class_slots:
            error(
                None,
                f"Lớp {school_class.code} đã có tiết vào {_slot_text(d['day'], period)} "
                f"(dòng {class_slots[slot_key]}).",
            )
            return
        class_slots[slot_key] = row.row

        if teacher is not None:
            for booking in teacher_busy[teacher.id] + other_teacher.get(teacher.id, []):
                if booking.day == d["day"] and _overlap(booking.period, period):
                    where = (
                        f"dòng {booking.row}"
                        if booking.row
                        else f"TKB {level_label(booking.period.school_level)} đang ban hành"
                    )
                    error(
                        "Mã GV",
                        f"GV {teacher.code} – {teacher.full_name} đã dạy lớp {booking.class_code} "
                        f"cùng giờ {_slot_text(d['day'], period)} ({where}).",
                    )
                    break
            if not row.has_error:
                teacher_busy[teacher.id].append(
                    Booking(d["day"], period, school_class.code, row.row)
                )

        # Sân/nhà đa năng chứa được nhiều lớp cùng lúc; phòng khác thì không
        if room is not None and room.room_type != RoomType.SPORT:
            for booking in room_busy[room.id] + other_room.get(room.id, []):
                if booking.day == d["day"] and _overlap(booking.period, period):
                    where = f"dòng {booking.row}" if booking.row else "TKB cấp khác"
                    error(
                        "Phòng",
                        f"Phòng {room.code} đã có lớp {booking.class_code} cùng giờ ({where}).",
                    )
                    break
            if not row.has_error:
                room_busy[room.id].append(Booking(d["day"], period, school_class.code, row.row))

        if subject.required_room_type and (
            room is None or room.room_type != subject.required_room_type
        ):
            warn(
                "Phòng", f"Môn {subject.name} cần phòng chuyên, nhưng dòng này không xếp phòng đó."
            )
        if teacher is not None:
            # Môn do nhiều GV cùng dạy: GV trong TKB chỉ cần là một trong số đó
            assigned = set(
                self.db.scalars(
                    select(TeachingAssignment.teacher_id).where(
                        TeachingAssignment.class_id == school_class.id,
                        TeachingAssignment.subject_id == subject.id,
                    )
                )
            )
            if assigned and teacher.id not in assigned:
                warn("Mã GV", "Không khớp phân công chuyên môn (môn này của lớp do GV khác dạy).")

    def _plan_warnings(self, rows: list[ParsedRow]) -> list[Issue]:
        """So số tiết mỗi môn của mỗi lớp với kế hoạch tiết của khối."""
        counts: dict[tuple[str, str], int] = defaultdict(int)
        for row in rows:
            if not row.has_error:
                counts[(row.data["class_code"], row.data["subject_code"])] += 1
        plans: dict[tuple[int, str], int] = {}
        subject_by_id = {s.id: s for s in self.subjects.values()}
        for plan in self.db.scalars(
            select(CurriculumPlan).where(CurriculumPlan.school_year_id == self.year.id)
        ):
            plans[(plan.grade, subject_by_id[plan.subject_id].code)] = plan.periods_per_week
        issues: list[Issue] = []
        classes_in_file = {class_code for class_code, _ in counts}
        for class_code in sorted(classes_in_file):
            school_class = self.classes.get(class_code)
            if school_class is None:
                continue
            for (grade, subject_code), planned in sorted(plans.items()):
                if grade != school_class.grade:
                    continue
                actual = counts.get((class_code, subject_code), 0)
                if actual != planned:
                    issues.append(
                        Issue(
                            "TKB",
                            0,
                            None,
                            f"Lớp {class_code} môn {subject_code}: TKB có {actual} tiết, "
                            f"kế hoạch {planned} tiết/tuần.",
                            "warning",
                        )
                    )
        return issues


def commit_timetable_batch(
    db: Session, batch: ImportBatch, year: SchoolYear, principal: Principal, request: Request | None
) -> tuple[dict[str, dict[str, int]], str]:
    options = TimetableOptions.from_dict(batch.options)
    validator = TimetableValidator(db, year, principal, options)
    result = validator.validate(batch.payload)
    if result.has_error:
        error_rows = {(i.sheet, i.row) for i in result.issues if i.severity == "error"}
        raise AppError(
            409,
            f"TKB còn lỗi ở {len(error_rows)} dòng, chưa ghi gì vào CSDL.",
            "import_has_errors",
        )

    now = utcnow()
    previous = db.scalars(
        select(BaseTimetable).where(
            BaseTimetable.school_year_id == year.id,
            BaseTimetable.school_level == options.school_level,
            BaseTimetable.status == TimetableStatus.PUBLISHED,
        )
    ).all()
    for old in previous:
        old.status = TimetableStatus.EXPIRED
        old.expired_at = now
        if old.group_id is not None:
            db.add(
                TimetableStatusHistory(
                    group_id=old.group_id,
                    action="expire",
                    from_status=TimetableStatus.PUBLISHED.value,
                    to_status=TimetableStatus.EXPIRED.value,
                    actor_id=principal.user.id,
                    reason=f"Thay bằng TKB {options.code}",
                )
            )
        audit.record(
            db,
            actor_id=principal.user.id,
            action="expire",
            entity_type="base_timetable",
            entity_id=old.id,
            before={"status": TimetableStatus.PUBLISHED.value},
            after={"status": TimetableStatus.EXPIRED.value},
            request=request,
            note=f"Thay bằng TKB {options.code}",
        )
    db.flush()

    timetable = BaseTimetable(
        school_year_id=year.id,
        school_level=options.school_level,
        code=options.code,
        effective_from=options.effective_from,
        status=TimetableStatus.PUBLISHED,
        note=options.note or "Nhập từ TKB đang dùng (file Excel)",
        created_by=principal.user.id,
        published_at=now,
    )
    db.add(timetable)
    db.flush()
    timetable.group_id = timetable.id  # mỗi TKB gốc thuộc một nhóm (để xem, tạo bản nháp sửa)
    db.add(
        TimetableStatusHistory(
            group_id=timetable.id,
            action="import",
            from_status=None,
            to_status=TimetableStatus.PUBLISHED.value,
            actor_id=principal.user.id,
            reason="Nhập từ TKB đang dùng (file Excel)",
        )
    )

    sheet = result.sheets[TIMETABLE_SHEET.name]
    count = 0
    for row in sheet.rows:
        if row.row not in sheet.actions:
            continue
        d = row.data
        school_class = validator.classes[d["class_code"]]
        teacher = validator.teachers.get(d.get("teacher_code") or "")
        room = validator.rooms.get(d.get("room_code") or "")
        if room is None and school_class.default_room_id:
            room_id = school_class.default_room_id
        else:
            room_id = room.id if room else None
        db.add(
            BaseTimetableEntry(
                timetable_id=timetable.id,
                class_id=school_class.id,
                day_of_week=d["day"],
                period_id=validator.periods[(d["session"], d["period_number"])].id,
                subject_id=validator.subjects[d["subject_code"]].id,
                teacher_id=teacher.id if teacher else None,
                room_id=room_id,
            )
        )
        count += 1
    db.flush()
    audit.record(
        db,
        actor_id=principal.user.id,
        action="publish",
        entity_type="base_timetable",
        entity_id=timetable.id,
        after={**audit.snapshot(timetable), "entry_count": count},
        request=request,
        note="Nhập TKB đang dùng từ Excel, ban hành ngay",
    )
    counts = {"TKB": {"created": count, "updated": 0, "unchanged": 0}}
    expired = (
        f"; TKB cũ ({', '.join(o.code for o in previous)}) đã hết hiệu lực" if previous else ""
    )
    return counts, f"Đã ban hành TKB {options.code} với {count} tiết{expired}."
