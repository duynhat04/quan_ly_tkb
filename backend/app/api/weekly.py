"""TKB tuần: xem, tạo, sửa (kéo-thả, dạy thay, cho nghỉ, dạy bù), chốt và công bố.

Quyền (kiểm tra ở đây, không dựa vào ẩn nút):
- PHT (weekly.manage, cấp mình) và Quản trị: tạo, sửa, chốt TKB tuần.
- HT, PHT cấp khác (weekly.view): chỉ xem.
GV, phụ huynh xem TKB tuần đã chốt qua trang TKB của tôi / Tra cứu / link lớp.
"""

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_school_year, require, require_any
from app.api.solver import Lookup, _lookup
from app.core.errors import bad_request, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.enums import (
    SWAP_REQUEST_STATUS_LABELS,
    WEEKLY_STATUS_LABELS,
    SwapRequestStatus,
    WeeklyStatus,
)
from app.models.school_year import SchoolYear
from app.models.user import User
from app.models.weekly import SwapRequest, WeeklyTimetable
from app.services import weekly as wk
from app.services.year_index import YearIndex

router = APIRouter(tags=["TKB tuần"])

CanView = Depends(require_any(Perm.WEEKLY_VIEW, Perm.WEEKLY_MANAGE))
CanManage = Depends(require(Perm.WEEKLY_MANAGE))
LEVELS = ("primary", "secondary")


class WeeklyEntryOut(BaseModel):
    id: int
    class_id: int
    day: int
    period_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    is_locked: bool = False
    cancelled: bool
    change: str
    change_label: str
    note: str | None
    original_teacher_id: int | None
    from_day: int | None
    from_period_id: int | None
    source: str


class WeekCheckOut(BaseModel):
    constraint_set_id: int
    constraint_set_name: str
    hard_ok: bool
    hard_violations: int
    soft_violations: int
    score: float
    report: list[dict[str, Any]]
    skipped: list[str]


class SwapBriefOut(BaseModel):
    id: int
    teacher_id: int
    teacher_name: str
    school_level: str
    week_start: date
    week_label: str
    status: str
    status_label: str
    ops_count: int
    note: str | None
    submitted_at: datetime | None
    return_reason: str | None
    applied_at: datetime | None
    created_at: datetime


class WeeklyAbilities(BaseModel):
    generate: bool
    edit: bool
    publish: bool


class WeeklyOut(BaseModel):
    school_year_id: int
    school_level: str
    week_start: date
    week_end: date
    week_label: str
    prev_week: date | None
    next_week: date | None
    status: str  # none | draft | published
    status_label: str
    weekly_id: int | None
    bases: dict[int, str]  # thứ -> số hiệu TKB gốc
    generated_at: datetime | None
    generated_by_name: str | None
    generation: dict[str, Any]
    published_at: datetime | None
    published_by_name: str | None
    changed_after_publish_at: datetime | None
    check: WeekCheckOut | None
    entries: list[WeeklyEntryOut]
    changes: list[dict[str, Any]]
    lookup: Lookup
    swap_requests: list[SwapBriefOut]
    editable_days: list[int]
    can: WeeklyAbilities


def _name(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.full_name if user else None


def swap_brief(req: SwapRequest, index: YearIndex) -> SwapBriefOut:
    teacher = index.teachers.get(req.teacher_id)
    return SwapBriefOut(
        id=req.id,
        teacher_id=req.teacher_id,
        teacher_name=teacher.full_name if teacher else "",
        school_level=req.school_level,
        week_start=req.week_start,
        week_label=wk.week_text(req.week_start),
        status=req.status,
        status_label=SWAP_REQUEST_STATUS_LABELS[SwapRequestStatus(req.status)],
        ops_count=len(req.ops or []),
        note=req.note,
        submitted_at=req.submitted_at,
        return_reason=req.return_reason,
        applied_at=req.applied_at,
        created_at=req.created_at,
    )


def _can_manage(principal: Principal, level: str) -> bool:
    return principal.has(Perm.WEEKLY_MANAGE) and level in principal.managed_levels


def _entry_out(c: wk.Cell, fake_id: int | None = None) -> WeeklyEntryOut:
    return WeeklyEntryOut(
        id=c.id if c.id is not None else (fake_id or 0),
        class_id=c.class_id,
        day=c.day,
        period_id=c.period_id,
        subject_id=c.subject_id,
        teacher_id=c.teacher_id,
        room_id=c.room_id,
        cancelled=c.is_cancelled,
        change=c.change,
        change_label=wk.CHANGE_LABELS[c.change],
        note=c.note,
        original_teacher_id=c.original_teacher_id,
        from_day=c.from_day,
        from_period_id=c.from_period_id,
        source=c.source,
    )


def build_out(
    db: Session, principal: Principal, year: SchoolYear, level: str, week: date
) -> WeeklyOut:
    index = YearIndex.load(db, year)
    weekly = wk.get_weekly(db, year.id, level, week)
    today = wk.today_local()
    manage = _can_manage(principal, level)
    open_week = wk.day_date(week, 6) >= today
    bases = wk.bases_for_week(db, year, level, week)
    requests = db.scalars(
        select(SwapRequest)
        .where(
            SwapRequest.school_year_id == year.id,
            SwapRequest.school_level == level,
            SwapRequest.week_start == week,
            SwapRequest.status != SwapRequestStatus.DRAFT,
        )
        .order_by(SwapRequest.submitted_at.desc().nulls_last(), SwapRequest.id.desc())
    ).all()
    check = None
    if weekly is not None:
        cells = wk.cells_of(db, weekly)
        result = wk.check_weekly(db, year, weekly)
        if result is not None:
            check = WeekCheckOut(
                constraint_set_id=result.constraint_set_id,
                constraint_set_name=result.constraint_set_name,
                hard_ok=result.hard_ok,
                hard_violations=result.hard_violations,
                soft_violations=result.soft_violations,
                score=result.score,
                report=result.report,
                skipped=result.skipped,
            )
        entries = [_entry_out(c) for c in cells]
        bases_text = wk.bases_info(db, weekly.base_by_day)
    else:
        # Chưa tạo: xem trước TKB gốc của tuần (chỉ đọc)
        cells = wk.cells_from_bases(db, bases)
        entries = [_entry_out(c, -(i + 1)) for i, c in enumerate(cells)]
        bases_text = {day: base.code for day, base in bases.items()}
    status_value = weekly.status if weekly else "none"
    return WeeklyOut(
        school_year_id=year.id,
        school_level=level,
        week_start=week,
        week_end=wk.day_date(week, 6),
        week_label=wk.week_text(week),
        prev_week=week - timedelta(days=7)
        if wk.day_date(week - timedelta(days=7), 6) >= year.start_date
        else None,
        next_week=week + timedelta(days=7) if week + timedelta(days=7) <= year.end_date else None,
        status=status_value,
        status_label=WEEKLY_STATUS_LABELS[WeeklyStatus(status_value)] if weekly else "Chưa tạo",
        weekly_id=weekly.id if weekly else None,
        bases=bases_text,
        generated_at=weekly.generated_at if weekly else None,
        generated_by_name=(_name(db, weekly.generated_by) or "Hệ thống tự tạo") if weekly else None,
        generation=weekly.generation if weekly else {},
        published_at=weekly.published_at if weekly else None,
        published_by_name=_name(db, weekly.published_by) if weekly else None,
        changed_after_publish_at=weekly.changed_after_publish_at if weekly else None,
        check=check,
        entries=entries,
        changes=wk.changes_list(cells, index) if weekly else [],
        lookup=_lookup(db, year.id, [level]),
        swap_requests=[swap_brief(r, index) for r in requests],
        editable_days=[d for d in range(1, 7) if wk.day_date(week, d) >= today],
        can=WeeklyAbilities(
            generate=manage
            and open_week
            and bool(bases)
            and (weekly is None or weekly.status == WeeklyStatus.DRAFT),
            edit=manage and open_week and weekly is not None,
            publish=manage and open_week and weekly is not None and weekly.status == "draft",
        ),
    )


def _level(value: str) -> str:
    if value not in LEVELS:
        raise bad_request("Cấp phải là primary (TH) hoặc secondary (THCS).")
    return value


def _load(
    db: Session, principal: Principal, weekly_id: int, *, manage: bool = True
) -> tuple[SchoolYear, WeeklyTimetable]:
    weekly = db.get(WeeklyTimetable, weekly_id)
    if weekly is None:
        raise not_found("Không tìm thấy TKB tuần.")
    if manage and not _can_manage(principal, weekly.school_level):
        raise forbidden(f"Bạn không phụ trách TKB {wk.level_text(weekly.school_level)}.")
    year = db.get(SchoolYear, weekly.school_year_id)
    assert year is not None
    return year, weekly


@router.get("/school-years/{school_year_id}/weekly", response_model=WeeklyOut)
def get_week(
    level: str = Query(...),
    week: date | None = Query(None, description="Ngày bất kỳ trong tuần (mặc định tuần sau)"),
    principal: Principal = CanView,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> WeeklyOut:
    level = _level(level)
    if week is None:
        # Mặc định tuần sau (tuần đang lập); hết năm học thì tuần cuối
        week = wk.week_start_of(wk.today_local()) + timedelta(days=7)
        week = min(week, wk.week_start_of(year.end_date))
        week = max(week, wk.week_start_of(year.start_date))
    week = wk.normalize_week(year, week)
    return build_out(db, principal, year, level, week)


class GenerateIn(BaseModel):
    school_level: str
    week_start: date


@router.post(
    "/school-years/{school_year_id}/weekly/generate",
    response_model=WeeklyOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_week(
    body: GenerateIn,
    request: Request,
    principal: Principal = CanManage,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> WeeklyOut:
    level = _level(body.school_level)
    if not _can_manage(principal, level):
        raise forbidden(f"Bạn không phụ trách TKB {wk.level_text(level)}.")
    weekly = wk.generate(db, year, level, body.week_start, principal.user.id, request)
    db.commit()
    return build_out(db, principal, year, level, weekly.week_start)


class MoveIn(BaseModel):
    entry_id: int
    day: int = Field(ge=1, le=6)
    period_id: int


class WeeklyMoveOut(BaseModel):
    weekly: WeeklyOut
    moved_to: dict[str, int] | None
    undo: dict[str, Any] | None
    swapped: bool


@router.post("/weekly-timetables/{weekly_id}/moves", response_model=WeeklyMoveOut)
def move_entry(
    weekly_id: int,
    body: MoveIn,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> WeeklyMoveOut:
    year, weekly = _load(db, principal, weekly_id)
    result = wk.move(
        db, year, weekly, body.entry_id, body.day, body.period_id, principal.user.id, request
    )
    db.commit()
    return WeeklyMoveOut(
        weekly=build_out(db, principal, year, weekly.school_level, weekly.week_start),
        moved_to=result.moved_to,
        undo=result.undo,
        swapped=result.swapped,
    )


class EntryUpdateIn(BaseModel):
    teacher_id: int | None = None
    room_id: int | None = None
    cancelled: bool | None = None
    note: str | None = Field(default=None, max_length=300)


@router.patch("/weekly-timetables/{weekly_id}/entries/{entry_id}", response_model=WeeklyOut)
def update_entry(
    weekly_id: int,
    entry_id: int,
    body: EntryUpdateIn,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> WeeklyOut:
    year, weekly = _load(db, principal, weekly_id)
    changes = {k: getattr(body, k) for k in body.model_fields_set}
    if not changes:
        raise bad_request("Chưa có gì để sửa.")
    wk.update_entry(db, year, weekly, entry_id, changes, principal.user.id, request)
    db.commit()
    return build_out(db, principal, year, weekly.school_level, weekly.week_start)


class EntryCreateIn(BaseModel):
    class_id: int
    day: int = Field(ge=1, le=6)
    period_id: int
    subject_id: int
    teacher_id: int | None = None
    room_id: int | None = None
    note: str | None = Field(default=None, max_length=300)


@router.post(
    "/weekly-timetables/{weekly_id}/entries",
    response_model=WeeklyOut,
    status_code=status.HTTP_201_CREATED,
)
def add_entry(
    weekly_id: int,
    body: EntryCreateIn,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> WeeklyOut:
    year, weekly = _load(db, principal, weekly_id)
    wk.add_entry(db, year, weekly, body.model_dump(), principal.user.id, request)
    db.commit()
    return build_out(db, principal, year, weekly.school_level, weekly.week_start)


@router.delete("/weekly-timetables/{weekly_id}/entries/{entry_id}", response_model=WeeklyOut)
def delete_entry(
    weekly_id: int,
    entry_id: int,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> WeeklyOut:
    year, weekly = _load(db, principal, weekly_id)
    wk.delete_entry(db, year, weekly, entry_id, principal.user.id, request)
    db.commit()
    return build_out(db, principal, year, weekly.school_level, weekly.week_start)


class PublishOut(BaseModel):
    weekly: WeeklyOut
    notified: int


@router.post("/weekly-timetables/{weekly_id}/publish", response_model=PublishOut)
def publish(
    weekly_id: int,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> PublishOut:
    year, weekly = _load(db, principal, weekly_id)
    sent = wk.publish(db, year, weekly, principal.user.id, request)
    db.commit()
    return PublishOut(
        weekly=build_out(db, principal, year, weekly.school_level, weekly.week_start),
        notified=sent,
    )


@router.get("/school-years/{school_year_id}/weekly/list")
def list_weeks(
    _: Principal = CanView,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Các TKB tuần đã tạo của năm học (mới nhất trước)."""
    rows = db.scalars(
        select(WeeklyTimetable)
        .where(WeeklyTimetable.school_year_id == year.id)
        .order_by(WeeklyTimetable.week_start.desc(), WeeklyTimetable.school_level)
    ).all()
    return [
        {
            "id": w.id,
            "school_level": w.school_level,
            "week_start": w.week_start.isoformat(),
            "week_label": wk.week_text(w.week_start),
            "status": w.status,
            "status_label": WEEKLY_STATUS_LABELS[WeeklyStatus(w.status)],
            "published_at": w.published_at.isoformat() if w.published_at else None,
        }
        for w in rows
    ]
