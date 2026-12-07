"""Lịch bận / nguyện vọng của GV và sự kiện của trường.

GV đăng ký cho bản thân (chờ PHT duyệt); PHT, HT đăng ký hộ, duyệt hoặc từ chối.
Lý do chỉ PHT, HT và chính GV đó xem được; người khác thấy "bận".
"""

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_principal, get_school_year, require
from app.core import audit
from app.core.errors import AppError, bad_request, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.catalog import Teacher
from app.models.constraints import SchoolEvent, TeacherAvailability
from app.models.enums import ApprovalStatus, AvailabilitySource, Recurrence, Strength
from app.models.school_year import SchoolYear
from app.services.auth import utcnow
from app.services.availability import (
    BUSY,
    DEFAULT_STRENGTH,
    MAX_PREFERENCES,
    active_preferences,
    can_review,
    can_see_reason,
    default_weight,
    source_label,
    summary,
    sync_event,
    when_text,
)
from app.services.constraints import HIDDEN_REASON, sync_availability
from app.services.notifications import notify
from app.services.year_index import YearIndex
from app.solver.spec import Scope, TimeSpec
from app.solver.text import scope_text

router = APIRouter(tags=["Lịch bận GV"])


# ---------- Schema ----------


class AvailabilityIn(BaseModel):
    teacher_id: int | None = None  # trống = GV đang đăng nhập
    source: AvailabilitySource
    recurrence: Recurrence = Recurrence.WEEKLY
    time: TimeSpec = Field(default_factory=TimeSpec)
    date_from: date | None = None
    date_to: date | None = None
    strength: Strength | None = None  # chỉ PHT/HT chọn; GV gửi thì theo nguồn
    weight: int | None = Field(default=None, ge=1, le=1000)
    reason: str | None = Field(default=None, max_length=500)


class AvailabilityOut(BaseModel):
    id: int
    teacher_id: int
    teacher_code: str
    teacher_name: str
    source: str
    source_label: str
    recurrence: str
    time: dict[str, Any]
    date_from: date | None
    date_to: date | None
    strength: str
    weight: int
    reason: str | None
    reason_hidden: bool
    status: str
    review_note: str | None
    reviewed_at: datetime | None
    event_id: int | None
    summary: str
    can_edit: bool
    can_review: bool
    created_at: datetime


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    strength: Strength | None = None
    weight: int | None = Field(default=None, ge=1, le=1000)
    note: str | None = Field(default=None, max_length=500)


class DescribeIn(BaseModel):
    source: AvailabilitySource = AvailabilitySource.FIXED_DUTY
    recurrence: Recurrence = Recurrence.WEEKLY
    time: TimeSpec = Field(default_factory=TimeSpec)
    date_from: date | None = None
    date_to: date | None = None


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    date_from: date
    date_to: date
    time: TimeSpec = Field(default_factory=TimeSpec)
    scope: Scope = Field(default_factory=Scope)  # lớp tham gia: cấp / khối / lớp
    teacher_ids: list[int] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=1000)


class EventOut(BaseModel):
    id: int
    title: str
    date_from: date
    date_to: date
    time: dict[str, Any]
    scope: dict[str, Any]
    teacher_ids: list[int]
    note: str | None
    summary: str
    classes_text: str
    teacher_names: list[str]
    can_edit: bool


# ---------- Hàm phụ ----------


def _audit_data(item: TeacherAvailability) -> dict[str, Any]:
    data = audit.snapshot(item)
    if data.get("reason") and item.source != AvailabilitySource.SCHOOL_EVENT:
        data["reason"] = HIDDEN_REASON  # lý do cá nhân không ghi vào nhật ký
    return data


def _is_owner(principal: Principal, item: TeacherAvailability) -> bool:
    return principal.teacher is not None and principal.teacher.id == item.teacher_id


def _out(principal: Principal, item: TeacherAvailability) -> AvailabilityOut:
    visible = can_see_reason(principal, item)
    reviewer = can_review(principal, item.teacher)
    editable = item.source != AvailabilitySource.SCHOOL_EVENT and (
        _is_owner(principal, item) or reviewer
    )
    return AvailabilityOut(
        id=item.id,
        teacher_id=item.teacher_id,
        teacher_code=item.teacher.code,
        teacher_name=item.teacher.full_name,
        source=item.source,
        source_label=source_label(item.source) if visible else BUSY,
        recurrence=item.recurrence,
        time=item.time or {},
        date_from=item.date_from,
        date_to=item.date_to,
        strength=item.strength,
        weight=item.weight,
        reason=item.reason if visible else None,
        reason_hidden=bool(item.reason) and not visible,
        status=item.status,
        review_note=item.review_note,
        reviewed_at=item.reviewed_at,
        event_id=item.event_id,
        summary=summary(item)
        if visible
        else summary(item).replace("Nguyện vọng: không dạy", "Bận"),
        can_edit=editable,
        can_review=reviewer and item.source != AvailabilitySource.SCHOOL_EVENT,
        created_at=item.created_at,
    )


def _get_item(db: Session, item_id: int) -> TeacherAvailability:
    item = db.get(TeacherAvailability, item_id)
    if item is None:
        raise not_found("Không tìm thấy mục lịch bận.")
    return item


def _check_dates(year: SchoolYear, body: AvailabilityIn | EventIn) -> None:
    start, end = body.date_from, body.date_to
    recurrence = getattr(body, "recurrence", Recurrence.DATED)
    if recurrence == Recurrence.DATED and (start is None or end is None):
        raise bad_request("Chọn ngày bắt đầu và ngày kết thúc.")
    if start and end and end < start:
        raise bad_request("Ngày kết thúc phải sau ngày bắt đầu.")
    for day in (start, end):
        if day and not year.start_date <= day <= year.end_date:
            raise bad_request("Ngày phải nằm trong năm học.")


def _apply(item: TeacherAvailability, body: AvailabilityIn) -> None:
    item.source = body.source.value
    item.recurrence = body.recurrence.value
    item.time = body.time.model_dump(exclude_defaults=True)
    item.date_from, item.date_to = body.date_from, body.date_to
    item.reason = (body.reason or "").strip() or None


def _year_of(db: Session, item: TeacherAvailability) -> SchoolYear:
    year = db.get(SchoolYear, item.school_year_id)
    assert year is not None
    return year


# ---------- Lịch bận ----------


@router.get("/school-years/{school_year_id}/availability", response_model=list[AvailabilityOut])
def list_availability(
    teacher_id: int | None = None,
    status_filter: ApprovalStatus | None = Query(default=None, alias="status"),
    mine: bool = False,
    principal: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[AvailabilityOut]:
    overview = principal.has(Perm.AVAILABILITY_REVIEW) or principal.has(Perm.CONSTRAINTS_VIEW)
    stmt = select(TeacherAvailability).where(TeacherAvailability.school_year_id == year.id)
    if mine or not overview:
        if principal.teacher is None or principal.teacher.school_year_id != year.id:
            if not overview:
                raise forbidden("Tài khoản chưa gắn với giáo viên nào trong năm học này.")
            return []
        stmt = stmt.where(TeacherAvailability.teacher_id == principal.teacher.id)
    elif teacher_id is not None:
        stmt = stmt.where(TeacherAvailability.teacher_id == teacher_id)
    if status_filter is not None:
        stmt = stmt.where(TeacherAvailability.status == status_filter.value)
    items = db.scalars(stmt.order_by(TeacherAvailability.created_at.desc())).all()
    return [_out(principal, item) for item in items]


@router.post(
    "/school-years/{school_year_id}/availability",
    response_model=AvailabilityOut,
    status_code=201,
)
def create_availability(
    body: AvailabilityIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> AvailabilityOut:
    own = (
        principal.teacher
        if principal.teacher and principal.teacher.school_year_id == year.id
        else None
    )
    teacher_id = body.teacher_id or (own.id if own else None)
    if teacher_id is None:
        raise forbidden("Tài khoản chưa gắn với giáo viên nào trong năm học này.")
    teacher = db.get(Teacher, teacher_id)
    if teacher is None or teacher.school_year_id != year.id:
        raise not_found("Không tìm thấy giáo viên.")
    is_self = own is not None and own.id == teacher.id
    reviewer = can_review(principal, teacher)
    if not (is_self or reviewer):
        raise forbidden("Bạn chỉ đăng ký được lịch bận của bản thân.")
    if body.source == AvailabilitySource.SCHOOL_EVENT:
        raise bad_request("Sự kiện của trường được tạo ở trang Sự kiện.")
    _check_dates(year, body)
    if body.source == AvailabilitySource.PREFERENCE and (
        active_preferences(db, teacher.id) >= MAX_PREFERENCES
    ):
        raise AppError(
            status.HTTP_409_CONFLICT,
            f"Mỗi GV đăng ký tối đa {MAX_PREFERENCES} nguyện vọng. "
            "Hãy xóa bớt nguyện vọng cũ trước khi thêm.",
            "too_many_preferences",
        )

    item = TeacherAvailability(
        school_year_id=year.id, teacher_id=teacher.id, created_by=principal.user.id
    )
    _apply(item, body)
    if reviewer:
        # PHT/HT nhập hộ: có hiệu lực ngay
        item.strength = (body.strength or DEFAULT_STRENGTH[body.source]).value
        item.weight = body.weight or default_weight(item.strength)
        item.status = ApprovalStatus.APPROVED.value
        item.reviewed_by, item.reviewed_at = principal.user.id, utcnow()
    else:
        item.strength = DEFAULT_STRENGTH[body.source].value
        item.weight = default_weight(item.strength)
        item.status = ApprovalStatus.PENDING.value
    if item.strength == Strength.REQUIRED:
        item.weight = 0
    db.add(item)
    db.flush()
    sync_availability(db, year, item)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="teacher_availability",
        entity_id=item.id,
        after=_audit_data(item),
        request=request,
    )
    db.commit()
    db.refresh(item)
    return _out(principal, item)


@router.put("/availability/{item_id}", response_model=AvailabilityOut)
def update_availability(
    item_id: int,
    body: AvailabilityIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> AvailabilityOut:
    item = _get_item(db, item_id)
    year = _year_of(db, item)
    reviewer = can_review(principal, item.teacher)
    if not (_is_owner(principal, item) or reviewer):
        raise forbidden("Bạn chỉ sửa được lịch bận của bản thân.")
    if (
        item.source == AvailabilitySource.SCHOOL_EVENT
        or body.source == AvailabilitySource.SCHOOL_EVENT
    ):
        raise bad_request("Lịch bận do sự kiện của trường được sửa ở trang Sự kiện.")
    _check_dates(year, body)
    if body.source == AvailabilitySource.PREFERENCE and (
        active_preferences(db, item.teacher_id, exclude_id=item.id) >= MAX_PREFERENCES
    ):
        raise AppError(
            status.HTTP_409_CONFLICT,
            f"Mỗi GV đăng ký tối đa {MAX_PREFERENCES} nguyện vọng.",
            "too_many_preferences",
        )
    before = _audit_data(item)
    _apply(item, body)
    if reviewer:
        if body.strength is not None:
            item.strength = body.strength.value
        if body.weight is not None:
            item.weight = body.weight
        item.status = ApprovalStatus.APPROVED.value
        item.reviewed_by, item.reviewed_at = principal.user.id, utcnow()
    else:
        # GV sửa thì phải duyệt lại
        item.strength = DEFAULT_STRENGTH[body.source].value
        item.weight = default_weight(item.strength)
        item.status = ApprovalStatus.PENDING.value
        item.review_note = None
    if item.strength == Strength.REQUIRED:
        item.weight = 0
    elif not item.weight:
        item.weight = default_weight(item.strength)
    db.flush()
    sync_availability(db, year, item)
    old, new = audit.changed_only(before, _audit_data(item))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="teacher_availability",
            entity_id=item.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    db.refresh(item)
    return _out(principal, item)


@router.delete("/availability/{item_id}", status_code=204)
def delete_availability(
    item_id: int,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> Response:
    item = _get_item(db, item_id)
    if not (_is_owner(principal, item) or can_review(principal, item.teacher)):
        raise forbidden("Bạn chỉ xóa được lịch bận của bản thân.")
    if item.source == AvailabilitySource.SCHOOL_EVENT:
        raise bad_request("Lịch bận do sự kiện của trường được sửa ở trang Sự kiện.")
    before = _audit_data(item)
    db.delete(item)  # điều kiện sinh từ mục này bị xóa theo (ON DELETE CASCADE)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="teacher_availability",
        entity_id=item_id,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/availability/{item_id}/review", response_model=AvailabilityOut)
def review_availability(
    item_id: int,
    body: ReviewIn,
    request: Request,
    principal: Principal = Depends(require(Perm.AVAILABILITY_REVIEW)),
    db: Session = Depends(get_db),
) -> AvailabilityOut:
    item = _get_item(db, item_id)
    if not can_review(principal, item.teacher):
        raise forbidden("Bạn chỉ duyệt lịch bận của GV thuộc cấp mình phụ trách.")
    if item.source == AvailabilitySource.SCHOOL_EVENT:
        raise bad_request("Lịch bận do sự kiện của trường không cần duyệt.")
    before = _audit_data(item)
    if body.decision == "approve":
        if body.strength is not None:
            item.strength = body.strength.value
        if item.strength == Strength.REQUIRED:
            item.weight = 0
        else:
            item.weight = body.weight or item.weight or default_weight(item.strength)
        item.status = ApprovalStatus.APPROVED.value
    else:
        item.status = ApprovalStatus.REJECTED.value
    item.review_note = (body.note or "").strip() or None
    item.reviewed_by, item.reviewed_at = principal.user.id, utcnow()
    db.flush()
    sync_availability(db, _year_of(db, item), item)
    old, new = audit.changed_only(before, _audit_data(item))
    audit.record(
        db,
        actor_id=principal.user.id,
        action="approve" if body.decision == "approve" else "reject",
        entity_type="teacher_availability",
        entity_id=item.id,
        before=old,
        after=new,
        request=request,
    )
    approved = body.decision == "approve"
    notify(
        db,
        [item.teacher.user_id],
        kind="availability_approved" if approved else "availability_rejected",
        title="Lịch bận của bạn đã được duyệt" if approved else "Lịch bận của bạn bị từ chối",
        body=f"{principal.user.full_name} đã {'duyệt' if approved else 'từ chối'} một mục lịch bận."
        + (f" Ghi chú: {item.review_note}" if item.review_note else ""),
        link="/lich-ban",
        exclude=[principal.user.id],
    )
    db.commit()
    db.refresh(item)
    return _out(principal, item)


@router.post("/school-years/{school_year_id}/availability/describe")
def describe_availability(
    body: DescribeIn,
    _: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
) -> dict[str, str]:
    """Câu mô tả để GV kiểm tra trước khi gửi (vd "Bận chiều thứ Năm hằng tuần")."""
    label = "Nguyện vọng: không dạy" if body.source == AvailabilitySource.PREFERENCE else "Bận"
    return {
        "text": f"{label} {when_text(body.recurrence, body.time, body.date_from, body.date_to)}"
    }


# ---------- Sự kiện của trường ----------


def _event_out(principal: Principal, event: SchoolEvent, index: YearIndex) -> EventOut:
    scope = Scope.model_validate(event.scope or {})
    time = TimeSpec.model_validate(event.time or {})
    when = when_text(Recurrence.DATED, time, event.date_from, event.date_to)
    return EventOut(
        id=event.id,
        title=event.title,
        date_from=event.date_from,
        date_to=event.date_to,
        time=event.time or {},
        scope=event.scope or {},
        teacher_ids=list(event.teacher_ids or []),
        note=event.note,
        summary=f"{event.title}: {when}",
        classes_text=scope_text(scope, index.names(), empty="không có lớp nào nghỉ học"),
        teacher_names=[index.names().teacher(i) for i in event.teacher_ids or []],
        can_edit=principal.has(Perm.EVENTS_MANAGE),
    )


def _check_event(index: YearIndex, principal: Principal, body: EventIn) -> None:
    if body.scope.kinds() - {"levels", "grades", "class_ids"}:
        raise bad_request("Lớp tham gia chỉ chọn theo cấp, khối hoặc lớp.")
    errors = index.missing(body.scope)
    if any(i not in index.teachers for i in body.teacher_ids):
        errors.append("Có giáo viên đã chọn không thuộc năm học này.")
    if errors:
        raise bad_request(errors[0])
    if not body.scope.is_school() and not (
        index.touched_levels(body.scope) & principal.managed_levels
    ):
        raise forbidden("Bạn chỉ tạo sự kiện cho lớp thuộc cấp mình phụ trách.")


def _apply_event(event: SchoolEvent, body: EventIn) -> None:
    event.title = body.title.strip()
    event.date_from, event.date_to = body.date_from, body.date_to
    event.time = body.time.model_dump(exclude_defaults=True)
    event.scope = body.scope.model_dump(exclude_defaults=True)
    event.teacher_ids = sorted(set(body.teacher_ids))
    event.note = (body.note or "").strip() or None


def _get_event(db: Session, event_id: int) -> SchoolEvent:
    event = db.get(SchoolEvent, event_id)
    if event is None:
        raise not_found("Không tìm thấy sự kiện.")
    return event


@router.get("/school-years/{school_year_id}/events", response_model=list[EventOut])
def list_events(
    principal: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[EventOut]:
    index = YearIndex.load(db, year)
    events = db.scalars(
        select(SchoolEvent)
        .where(SchoolEvent.school_year_id == year.id)
        .order_by(SchoolEvent.date_from.desc())
    ).all()
    return [_event_out(principal, e, index) for e in events]


@router.post("/school-years/{school_year_id}/events", response_model=EventOut, status_code=201)
def create_event(
    body: EventIn,
    request: Request,
    principal: Principal = Depends(require(Perm.EVENTS_MANAGE)),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> EventOut:
    index = YearIndex.load(db, year)
    _check_event(index, principal, body)
    _check_dates(year, body)
    event = SchoolEvent(school_year_id=year.id, created_by=principal.user.id)
    _apply_event(event, body)
    db.add(event)
    db.flush()
    sync_event(db, year, event, principal.user.id)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="school_event",
        entity_id=event.id,
        after=audit.snapshot(event),
        request=request,
    )
    db.commit()
    return _event_out(principal, event, index)


@router.put("/events/{event_id}", response_model=EventOut)
def update_event(
    event_id: int,
    body: EventIn,
    request: Request,
    principal: Principal = Depends(require(Perm.EVENTS_MANAGE)),
    db: Session = Depends(get_db),
) -> EventOut:
    event = _get_event(db, event_id)
    year = db.get(SchoolYear, event.school_year_id)
    assert year is not None
    index = YearIndex.load(db, year)
    _check_event(index, principal, body)
    _check_dates(year, body)
    before = audit.snapshot(event)
    _apply_event(event, body)
    db.flush()
    sync_event(db, year, event, principal.user.id)
    old, new = audit.changed_only(before, audit.snapshot(event))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="school_event",
            entity_id=event.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    return _event_out(principal, event, index)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(
    event_id: int,
    request: Request,
    principal: Principal = Depends(require(Perm.EVENTS_MANAGE)),
    db: Session = Depends(get_db),
) -> Response:
    event = _get_event(db, event_id)
    before = audit.snapshot(event)
    db.delete(event)  # lịch bận và điều kiện sinh từ sự kiện bị xóa theo
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="school_event",
        entity_id=event_id,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
