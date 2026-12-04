"""Dựng TKB để xem: theo lớp, theo GV, theo phòng. Chỉ lấy TKB gốc đang "Đã ban hành".

GV dạy cả hai cấp thấy TKB gộp của cả hai cấp (mỗi tiết kèm giờ thực tế).
Sau này lớp lịch tuần/ngày (biến động) sẽ chồng lên kết quả này.
"""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Period, Room, SchoolClass, Teacher
from app.models.enums import TimetableStatus
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry


class PeriodView(BaseModel):
    id: int
    school_level: str
    session: str
    period_number: int
    start_time: str
    end_time: str


class EntryView(BaseModel):
    day: int
    period_id: int
    subject_code: str
    subject_name: str
    subject_short: str
    class_id: int | None = None
    class_code: str | None = None
    teacher_id: int | None = None
    teacher_name: str | None = None
    room_code: str | None = None
    room_name: str | None = None


class TimetableBrief(BaseModel):
    id: int
    code: str
    school_level: str
    effective_from: str


class TimetableView(BaseModel):
    kind: str  # class | teacher | room
    target_id: int
    title: str
    subtitle: str | None = None
    school_year_name: str
    timetables: list[TimetableBrief]
    periods: list[PeriodView]
    entries: list[EntryView]
    public_path: str | None = None


@dataclass
class _Target:
    kind: str
    id: int
    title: str
    subtitle: str | None
    levels: set[str]


def published(db: Session, school_year_id: int) -> list[BaseTimetable]:
    return list(
        db.scalars(
            select(BaseTimetable).where(
                BaseTimetable.school_year_id == school_year_id,
                BaseTimetable.status == TimetableStatus.PUBLISHED,
            )
        )
    )


def _build(
    db: Session,
    year: SchoolYear,
    target: _Target,
    condition: Any,
    *,
    show_teacher: bool,
    show_class: bool,
) -> TimetableView:
    timetables = [t for t in published(db, year.id) if t.school_level in target.levels]
    entries: list[BaseTimetableEntry] = []
    if timetables:
        entries = list(
            db.scalars(
                select(BaseTimetableEntry)
                .options(
                    selectinload(BaseTimetableEntry.subject),
                    selectinload(BaseTimetableEntry.teacher),
                    selectinload(BaseTimetableEntry.school_class),
                    selectinload(BaseTimetableEntry.room),
                )
                .where(BaseTimetableEntry.timetable_id.in_([t.id for t in timetables]), condition)
            )
        )
    periods = db.scalars(
        select(Period)
        .where(Period.school_year_id == year.id, Period.school_level.in_(target.levels))
        .order_by(Period.start_time, Period.school_level)
    ).all()
    return TimetableView(
        kind=target.kind,
        target_id=target.id,
        title=target.title,
        subtitle=target.subtitle,
        school_year_name=year.name,
        timetables=[
            TimetableBrief(
                id=t.id,
                code=t.code,
                school_level=t.school_level,
                effective_from=t.effective_from.isoformat(),
            )
            for t in timetables
        ],
        periods=[
            PeriodView(
                id=p.id,
                school_level=p.school_level,
                session=p.session,
                period_number=p.period_number,
                start_time=p.start_time.strftime("%H:%M"),
                end_time=p.end_time.strftime("%H:%M"),
            )
            for p in periods
        ],
        entries=[
            EntryView(
                day=e.day_of_week,
                period_id=e.period_id,
                subject_code=e.subject.code,
                subject_name=e.subject.name,
                subject_short=e.subject.short_name,
                class_id=e.class_id if show_class else None,
                class_code=e.school_class.code if show_class else None,
                teacher_id=e.teacher_id if show_teacher and e.teacher else None,
                teacher_name=e.teacher.full_name if show_teacher and e.teacher else None,
                room_code=e.room.code if e.room else None,
                room_name=e.room.name if e.room else None,
            )
            for e in entries
        ],
    )


def class_view(db: Session, year: SchoolYear, school_class: SchoolClass) -> TimetableView:
    homeroom = school_class.homeroom_teacher
    return _build(
        db,
        year,
        _Target(
            "class",
            school_class.id,
            school_class.name,
            f"GVCN: {homeroom.full_name}" if homeroom else None,
            {school_class.school_level},
        ),
        BaseTimetableEntry.class_id == school_class.id,
        show_teacher=True,
        show_class=False,
    )


def teacher_view(db: Session, year: SchoolYear, teacher: Teacher) -> TimetableView:
    # Cấp GV dạy: theo danh mục, cộng thêm cấp nào GV thực sự có tiết trong TKB
    levels = set()
    if teacher.teaches_primary:
        levels.add("primary")
    if teacher.teaches_secondary:
        levels.add("secondary")
    for timetable in published(db, year.id):
        has_entry = db.scalar(
            select(
                exists().where(
                    BaseTimetableEntry.timetable_id == timetable.id,
                    BaseTimetableEntry.teacher_id == teacher.id,
                )
            )
        )
        if has_entry:
            levels.add(timetable.school_level)
    return _build(
        db,
        year,
        _Target(
            "teacher",
            teacher.id,
            teacher.full_name,
            f"Mã GV: {teacher.code}",
            levels or {"primary", "secondary"},
        ),
        BaseTimetableEntry.teacher_id == teacher.id,
        show_teacher=False,
        show_class=True,
    )


def room_view(db: Session, year: SchoolYear, room: Room) -> TimetableView:
    return _build(
        db,
        year,
        _Target("room", room.id, room.name, f"Mã phòng: {room.code}", {"primary", "secondary"}),
        BaseTimetableEntry.room_id == room.id,
        show_teacher=True,
        show_class=True,
    )
