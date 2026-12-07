"""Dựng TKB để xem theo tuần: theo lớp, theo GV, theo phòng.

Mỗi cấp trong tuần đang xem: TKB tuần đã chốt nếu có, không thì TKB gốc áp dụng cho từng ngày
(TKB mới có thể áp dụng từ giữa tuần). Ô thay đổi so với TKB gốc có nhãn: Đổi tiết, Dạy thay,
Cần dạy thay, Dạy bù, Nghỉ. Không có lý do vắng cá nhân ở đây (trang công khai dùng chung).
GV dạy cả hai cấp thấy TKB gộp của cả hai cấp (mỗi tiết kèm giờ thực tế).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Period, Room, SchoolClass, Teacher
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable
from app.services import weekly as wk
from app.services.year_index import YearIndex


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
    # Thay đổi so với TKB gốc trong tuần đang xem (None: như TKB gốc)
    change: str | None = None  # moved | substitute | needs_substitute | makeup | cancelled | away
    change_label: str | None = None
    change_note: str | None = None


class TimetableBrief(BaseModel):
    id: int
    code: str
    school_level: str
    effective_from: str


class WeekSourceView(BaseModel):
    school_level: str
    kind: str  # weekly | base | none
    label: str


class WeekView(BaseModel):
    week_start: str
    week_end: str
    label: str
    prev_week: str | None
    next_week: str | None
    is_current: bool
    sources: list[WeekSourceView]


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
    week: WeekView | None = None


@dataclass
class _Target:
    kind: str
    id: int
    title: str
    subtitle: str | None
    levels: set[str]
    # GV: cấp hiện khung tiết = cấp GV dạy theo danh mục + cấp GV thực sự có tiết trong tuần
    min_levels: set[str] | None = None


def _week_view(year: SchoolYear, week: date, sources: list[wk.WeekSource]) -> WeekView:
    prev = week - timedelta(days=7)
    nxt = week + timedelta(days=7)
    labels = []
    for s in sources:
        level = wk.level_text(s.level)
        if s.kind == "weekly":
            published = s.status == wk.WeeklyStatus.PUBLISHED
            label = f"TKB tuần {level} {'đã chốt' if published else 'bản nháp (chưa chốt)'}"
            if s.base_codes:
                label += f" (TKB gốc {', '.join(s.base_codes)})"
        elif s.kind == "base":
            label = f"TKB gốc {level} số {', '.join(s.base_codes)} (chưa có TKB tuần đã chốt)"
        else:
            label = f"Chưa có TKB {level} cho tuần này"
        labels.append(WeekSourceView(school_level=s.level, kind=s.kind, label=label))
    return WeekView(
        week_start=week.isoformat(),
        week_end=wk.day_date(week, 6).isoformat(),
        label=wk.week_text(week),
        prev_week=prev.isoformat() if wk.day_date(prev, 6) >= year.start_date else None,
        next_week=nxt.isoformat() if nxt <= year.end_date else None,
        is_current=week == wk.week_start_of(wk.today_local()),
        sources=labels,
    )


def resolve_week(year: SchoolYear, week: date | None) -> date:
    if week is None:
        week = wk.default_week()
        # Ngoài năm học (hè): xem tuần đầu / tuần cuối năm học
        if week < wk.week_start_of(year.start_date):
            week = wk.week_start_of(year.start_date)
        elif week > year.end_date:
            week = wk.week_start_of(year.end_date)
        return week
    return wk.normalize_week(year, week)


def _build(
    db: Session,
    year: SchoolYear,
    target: _Target,
    match: Callable[[wk.Cell], str | None],
    *,
    show_teacher: bool,
    show_class: bool,
    week: date | None,
) -> TimetableView:
    """match(ô) -> None nếu ô không thuộc đối tượng; "self" nếu thuộc; "away" nếu đối tượng là
    GV vắng ở tiết này (có người dạy thay / chờ phân công)."""
    week = resolve_week(year, week)
    index = YearIndex.load(db, year)
    entries: list[EntryView] = []
    sources: list[wk.WeekSource] = []
    base_ids: set[int] = set()
    used_levels: set[str] = set()
    for level in sorted(target.levels):
        cells, source = wk.effective_cells(db, year, level, week)
        sources.append(source)
        base_ids |= {b.id for b in wk.bases_for_week(db, year, level, week).values()}
        for c in cells:
            relation = match(c)
            if relation is None:
                continue
            used_levels.add(level)
            subject = index.subjects.get(c.subject_id)
            if subject is None:
                continue
            school_class = index.classes.get(c.class_id)
            teacher = index.teachers.get(c.teacher_id or 0)
            room = index.rooms.get(c.room_id or 0)
            change = c.change if c.change != "none" else None
            label = wk.CHANGE_LABELS.get(change) if change else None
            note = wk.public_note(c, index)
            if relation == "away":
                change, label = "away", "Vắng"
                note = f"{teacher.full_name} dạy thay" if teacher else "Đang phân công dạy thay"
            entries.append(
                EntryView(
                    day=c.day,
                    period_id=c.period_id,
                    subject_code=subject.code,
                    subject_name=subject.name,
                    subject_short=subject.short_name,
                    class_id=c.class_id if show_class else None,
                    class_code=school_class.code if show_class and school_class else None,
                    teacher_id=c.teacher_id if show_teacher and teacher else None,
                    teacher_name=teacher.full_name if show_teacher and teacher else None,
                    room_code=room.code if room else None,
                    room_name=room.name if room else None,
                    change=change,
                    change_label=label,
                    change_note=note,
                )
            )
    timetables = (
        db.scalars(select(BaseTimetable).where(BaseTimetable.id.in_(base_ids))).all()
        if base_ids
        else []
    )
    shown = target.levels if target.min_levels is None else (target.min_levels | used_levels)
    shown = shown or target.levels
    periods = db.scalars(
        select(Period)
        .where(Period.school_year_id == year.id, Period.school_level.in_(shown))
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
            for t in sorted(timetables, key=lambda t: (t.school_level, t.effective_from))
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
        entries=entries,
        week=_week_view(year, week, sources),
    )


def class_view(
    db: Session, year: SchoolYear, school_class: SchoolClass, week: date | None = None
) -> TimetableView:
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
        lambda c: "self" if c.class_id == school_class.id else None,
        show_teacher=True,
        show_class=False,
        week=week,
    )


def teacher_view(
    db: Session, year: SchoolYear, teacher: Teacher, week: date | None = None
) -> TimetableView:
    levels = set()
    if teacher.teaches_primary:
        levels.add("primary")
    if teacher.teaches_secondary:
        levels.add("secondary")

    def match(c: wk.Cell) -> str | None:
        if c.teacher_id == teacher.id:
            return "self"
        if c.original_teacher_id == teacher.id and not c.is_cancelled:
            return "away"
        return None

    return _build(
        db,
        year,
        _Target(
            "teacher",
            teacher.id,
            teacher.full_name,
            f"Mã GV: {teacher.code}",
            {"primary", "secondary"},
            min_levels=levels,
        ),
        match,
        show_teacher=False,
        show_class=True,
        week=week,
    )


def room_view(db: Session, year: SchoolYear, room: Room, week: date | None = None) -> TimetableView:
    return _build(
        db,
        year,
        _Target("room", room.id, room.name, f"Mã phòng: {room.code}", {"primary", "secondary"}),
        lambda c: "self" if c.room_id == room.id else None,
        show_teacher=True,
        show_class=True,
        week=week,
    )
