"""Lịch bận / nguyện vọng của GV (mục 5.1) và sự kiện của trường.

- GV tự đăng ký cho mình; mọi mục GV gửi đều chờ PHT duyệt (PHT quyết định mức bắt buộc/ưu tiên).
- Mỗi GV tối đa MAX_PREFERENCES nguyện vọng cá nhân đang chờ duyệt hoặc đã duyệt.
- Lý do chỉ PHT, HT và chính GV đó xem; người khác chỉ thấy "bận".
- Mục đã duyệt tự vào các bộ điều kiện (xem services/constraints.sync_availability).
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Perm, Principal
from app.models.catalog import Teacher
from app.models.constraints import SchoolEvent, TeacherAvailability
from app.models.enums import (
    AVAILABILITY_SOURCE_LABELS,
    DEFAULT_WEIGHTS,
    ApprovalStatus,
    AvailabilitySource,
    Recurrence,
    Strength,
)
from app.models.school_year import SchoolYear
from app.services.constraints import sync_availability
from app.services.year_index import YearIndex
from app.solver.spec import TimeSpec
from app.solver.text import time_text

MAX_PREFERENCES = 3
BUSY = "bận"

# Mức mặc định theo nguồn khi GV tự đăng ký (PHT đổi được khi duyệt)
DEFAULT_STRENGTH = {
    AvailabilitySource.FIXED_DUTY: Strength.REQUIRED,
    AvailabilitySource.OFFICIAL_TRIP: Strength.REQUIRED,
    AvailabilitySource.SCHOOL_EVENT: Strength.REQUIRED,
    AvailabilitySource.PREFERENCE: Strength.MEDIUM,
    AvailabilitySource.PRIORITY_REGIME: Strength.HIGH,
}


def fmt(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def when_text(recurrence: str, time: TimeSpec, date_from: date | None, date_to: date | None) -> str:
    """ "chiều thứ Năm hằng tuần", "sáng ngày 10/12/2026", "cả ngày 10/12 – 12/12/2026"."""
    if recurrence == Recurrence.DATED:
        part = time_text(time, empty="cả ngày")
        if date_from and date_to and date_from != date_to:
            days = f"từ {fmt(date_from)} đến {fmt(date_to)}"
        else:
            days = f"ngày {fmt(date_from)}" if date_from else ""
        return f"{part} {days}".strip()
    text = f"{time_text(time, empty='cả ngày')} hằng tuần"
    if date_from or date_to:
        start = fmt(date_from) if date_from else "đầu năm học"
        end = fmt(date_to) if date_to else "cuối năm học"
        text += f" (từ {start} đến {end})"
    return text


def summary(item: TeacherAvailability) -> str:
    time = TimeSpec.model_validate(item.time or {})
    label = "Nguyện vọng: không dạy" if item.source == AvailabilitySource.PREFERENCE else "Bận"
    return f"{label} {when_text(item.recurrence, time, item.date_from, item.date_to)}"


def source_label(source: str) -> str:
    return AVAILABILITY_SOURCE_LABELS.get(AvailabilitySource(source), source)


def can_review(principal: Principal, teacher: Teacher) -> bool:
    """PHT duyệt lịch bận của GV dạy cấp mình; HT duyệt mọi GV."""
    if not principal.has(Perm.AVAILABILITY_REVIEW):
        return False
    return bool(YearIndex.teacher_levels(teacher) & principal.managed_levels)


def can_see_reason(principal: Principal, item: TeacherAvailability) -> bool:
    own = principal.teacher is not None and principal.teacher.id == item.teacher_id
    return own or principal.sees_private_reasons


def active_preferences(db: Session, teacher_id: int, exclude_id: int | None = None) -> int:
    stmt = select(func.count(TeacherAvailability.id)).where(
        TeacherAvailability.teacher_id == teacher_id,
        TeacherAvailability.source == AvailabilitySource.PREFERENCE,
        TeacherAvailability.status.in_([ApprovalStatus.PENDING, ApprovalStatus.APPROVED]),
    )
    if exclude_id is not None:
        stmt = stmt.where(TeacherAvailability.id != exclude_id)
    return db.scalar(stmt) or 0


def default_weight(strength: str) -> int:
    if strength == Strength.REQUIRED:
        return 0
    return DEFAULT_WEIGHTS[Strength(strength)]


# ---------- Sự kiện của trường ----------


def sync_event(db: Session, year: SchoolYear, event: SchoolEvent, actor_id: int) -> None:
    """GV tham gia sự kiện được tính là bận (bắt buộc, đã duyệt) trong thời gian sự kiện."""
    old = db.scalars(
        select(TeacherAvailability).where(TeacherAvailability.event_id == event.id)
    ).all()
    by_teacher = {item.teacher_id: item for item in old}
    index = YearIndex.load(db, year)
    for teacher_id in event.teacher_ids or []:
        item = by_teacher.pop(teacher_id, None)
        if item is None:
            item = TeacherAvailability(
                school_year_id=year.id,
                teacher_id=teacher_id,
                source=AvailabilitySource.SCHOOL_EVENT.value,
                event_id=event.id,
                created_by=actor_id,
            )
            db.add(item)
        item.recurrence = Recurrence.DATED.value
        item.time = dict(event.time or {})
        item.date_from, item.date_to = event.date_from, event.date_to
        item.strength = Strength.REQUIRED.value
        item.weight = 0
        item.reason = event.title  # sự kiện của trường, không phải lý do cá nhân
        item.status = ApprovalStatus.APPROVED.value
        item.reviewed_by = actor_id
        db.flush()
        sync_availability(db, year, item, index)
    for item in by_teacher.values():  # GV không còn tham gia
        db.delete(item)
    db.flush()
