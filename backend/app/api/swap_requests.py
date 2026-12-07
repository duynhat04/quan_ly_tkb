"""GV đề nghị đổi giờ cho một tuần; PHT cấp đó duyệt hoặc trả lại kèm lý do.

Quyền (kiểm tra ở đây, không dựa vào ẩn nút):
- GV (swap.request): tạo, sửa (chỉ chuyển tiết của chính mình), gửi, xóa đề nghị của mình.
- GV có tiết bị đổi chỗ theo đề nghị: xem (chỉ đọc).
- PHT (weekly.manage, cấp mình): duyệt / trả lại. HT, PHT cấp khác (weekly.view): xem.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_principal, get_school_year, require
from app.api.solver import Lookup, _lookup
from app.api.weekly import SwapBriefOut, WeekCheckOut, swap_brief
from app.core.errors import bad_request, forbidden
from app.core.permissions import Perm, Principal
from app.models.enums import WEEKLY_STATUS_LABELS, SwapRequestStatus, WeeklyStatus
from app.models.school_year import SchoolYear
from app.models.user import User
from app.models.weekly import SwapRequest
from app.services import swap_requests as sw
from app.services import weekly as wk
from app.services.year_index import YearIndex

router = APIRouter(tags=["Đổi giờ"])

CanRequest = Depends(require(Perm.SWAP_REQUEST))
CanManage = Depends(require(Perm.WEEKLY_MANAGE))
Status = SwapRequestStatus


class SwapEntryOut(BaseModel):
    id: int  # số thứ tự (chưa lưu thành TKB tuần nên không có mã riêng)
    class_id: int
    day: int
    period_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    is_locked: bool = False
    cancelled: bool
    change: str
    by_request: bool  # ô thay đổi do đề nghị này


class OpOut(BaseModel):
    index: int
    text: str
    error: str | None


class SwapAbilities(BaseModel):
    edit: bool
    submit: bool
    delete: bool
    review: bool


class SwapDetailOut(SwapBriefOut):
    weekly_status: str
    weekly_status_label: str
    ops: list[OpOut]
    partners: list[str]
    entries: list[SwapEntryOut]
    lookup: Lookup
    check: WeekCheckOut | None
    new_hard: list[str]
    editable_days: list[int]
    reviewed_by_name: str | None
    can: SwapAbilities


def _is_owner(principal: Principal, req: SwapRequest) -> bool:
    return principal.teacher is not None and principal.teacher.id == req.teacher_id


def _can_review(principal: Principal, req: SwapRequest) -> bool:
    return principal.has(Perm.WEEKLY_MANAGE) and req.school_level in principal.managed_levels


def detail(db: Session, principal: Principal, req: SwapRequest) -> SwapDetailOut:
    year = db.get(SchoolYear, req.school_year_id)
    assert year is not None
    index = YearIndex.load(db, year)
    prop = sw.proposal(db, year, req)
    partner_ids = sw.partners(req, prop)
    owner = _is_owner(principal, req)
    if not (
        owner
        or principal.has(Perm.WEEKLY_VIEW)
        or (principal.teacher is not None and principal.teacher.id in partner_ids)
    ):
        raise forbidden("Bạn không xem được đề nghị đổi giờ này.")
    result = sw.check(db, year, req, prop)
    today = wk.today_local()
    open_week = wk.day_date(req.week_start, 6) >= today
    editable = owner and req.status in sw.EDITABLE and open_week
    weekly = prop.weekly
    weekly_status = weekly.status if weekly else "none"
    reviewer = None
    if req.reviewed_by is not None:
        user = db.get(User, req.reviewed_by)
        reviewer = user.full_name if user else None
    check = result.check
    return SwapDetailOut(
        **swap_brief(req, index).model_dump(),
        weekly_status=weekly_status,
        weekly_status_label=WEEKLY_STATUS_LABELS[WeeklyStatus(weekly_status)]
        if weekly
        else "Chưa tạo TKB tuần",
        ops=[
            OpOut(index=i, text=wk.op_text(index, op), error=err)
            for i, (op, err) in enumerate(zip(req.ops or [], prop.results, strict=True))
        ],
        partners=sorted(index.teachers[t].full_name for t in partner_ids if t in index.teachers),
        entries=[
            SwapEntryOut(
                id=i + 1,
                class_id=c.class_id,
                day=c.day,
                period_id=c.period_id,
                subject_id=c.subject_id,
                teacher_id=c.teacher_id,
                room_id=c.room_id,
                cancelled=c.is_cancelled,
                change=c.change,
                by_request=c.swap_request_id == req.id,
            )
            for i, c in enumerate(prop.after)
        ],
        lookup=_lookup(db, year.id, [req.school_level]),
        check=WeekCheckOut(
            constraint_set_id=check.constraint_set_id,
            constraint_set_name=check.constraint_set_name,
            hard_ok=check.hard_ok,
            hard_violations=check.hard_violations,
            soft_violations=check.soft_violations,
            score=check.score,
            report=check.report,
            skipped=check.skipped,
        )
        if check
        else None,
        new_hard=result.new_hard,
        editable_days=[d for d in range(1, 7) if wk.day_date(req.week_start, d) >= today],
        reviewed_by_name=reviewer,
        can=SwapAbilities(
            edit=editable,
            submit=editable and bool(req.ops) and not result.new_hard and not prop.conflicts,
            delete=owner and req.status in sw.EDITABLE,
            review=_can_review(principal, req) and req.status == Status.SUBMITTED and open_week,
        ),
    )


@router.get("/school-years/{school_year_id}/swap-requests", response_model=list[SwapBriefOut])
def list_requests(
    scope: str = Query("mine", pattern="^(mine|review)$"),
    level: str | None = None,
    week: date | None = None,
    principal: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[SwapBriefOut]:
    stmt = select(SwapRequest).where(SwapRequest.school_year_id == year.id)
    if scope == "mine":
        if principal.teacher is None:
            return []
        stmt = stmt.where(SwapRequest.teacher_id == principal.teacher.id)
    else:
        if not (principal.has(Perm.WEEKLY_VIEW) or principal.has(Perm.WEEKLY_MANAGE)):
            raise forbidden()
        stmt = stmt.where(SwapRequest.status != Status.DRAFT)
        if level:
            stmt = stmt.where(SwapRequest.school_level == level)
    if week is not None:
        stmt = stmt.where(SwapRequest.week_start == wk.week_start_of(week))
    rows = db.scalars(
        stmt.order_by(SwapRequest.week_start.desc(), SwapRequest.id.desc()).limit(200)
    ).all()
    index = YearIndex.load(db, year)
    return [swap_brief(r, index) for r in rows]


class CreateIn(BaseModel):
    week_start: date
    school_level: str | None = None


@router.post(
    "/school-years/{school_year_id}/swap-requests",
    response_model=SwapDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def create_request(
    body: CreateIn,
    request: Request,
    principal: Principal = CanRequest,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    if principal.teacher is None:
        raise bad_request("Tài khoản chưa gắn với giáo viên nào nên không đề nghị đổi giờ được.")
    req = sw.create(
        db, year, principal.teacher, body.school_level, body.week_start, principal.user.id, request
    )
    db.commit()
    return detail(db, principal, req)


@router.get("/swap-requests/{request_id}", response_model=SwapDetailOut)
def get_request(
    request_id: int,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    return detail(db, principal, sw.get(db, request_id))


class OpIn(BaseModel):
    class_id: int
    day: int = Field(ge=1, le=6)
    period_id: int
    to_day: int = Field(ge=1, le=6)
    to_period_id: int


class OpResultOut(BaseModel):
    request: SwapDetailOut
    op: dict[str, Any]


@router.post("/swap-requests/{request_id}/ops", response_model=OpResultOut)
def add_op(
    request_id: int,
    body: OpIn,
    request: Request,
    principal: Principal = CanRequest,
    db: Session = Depends(get_db),
) -> OpResultOut:
    req = sw.get(db, request_id)
    year = db.get(SchoolYear, req.school_year_id)
    assert year is not None
    op = sw.add_op(
        db,
        year,
        req,
        principal.teacher,
        **body.model_dump(),
        actor_id=principal.user.id,
        request=request,
    )
    db.commit()
    return OpResultOut(request=detail(db, principal, req), op=op)


@router.post("/swap-requests/{request_id}/undo", response_model=SwapDetailOut)
def undo_op(
    request_id: int,
    request: Request,
    principal: Principal = CanRequest,
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    req = sw.get(db, request_id)
    sw.undo_op(db, req, principal.teacher, principal.user.id, request)
    db.commit()
    return detail(db, principal, req)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


@router.put("/swap-requests/{request_id}", response_model=SwapDetailOut)
def update_note(
    request_id: int,
    body: NoteIn,
    principal: Principal = CanRequest,
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    req = sw.get(db, request_id)
    sw.set_note(db, req, principal.teacher, body.note)
    db.commit()
    return detail(db, principal, req)


@router.post("/swap-requests/{request_id}/submit", response_model=SwapDetailOut)
def submit(
    request_id: int,
    body: NoteIn,
    request: Request,
    principal: Principal = CanRequest,
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    req = sw.get(db, request_id)
    year = db.get(SchoolYear, req.school_year_id)
    assert year is not None
    sw.submit(db, year, req, principal.teacher, body.note, principal.user.id, request)
    db.commit()
    return detail(db, principal, req)


@router.delete("/swap-requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request(
    request_id: int,
    request: Request,
    principal: Principal = CanRequest,
    db: Session = Depends(get_db),
) -> None:
    req = sw.get(db, request_id)
    sw.delete(db, req, principal.teacher, principal.user.id, request)
    db.commit()


def _review_target(db: Session, principal: Principal, request_id: int) -> SwapRequest:
    req = sw.get(db, request_id)
    if not _can_review(principal, req):
        raise forbidden(f"Bạn không phụ trách TKB {wk.level_text(req.school_level)}.")
    return req


class ApproveOut(BaseModel):
    request: SwapDetailOut
    applied: bool


@router.post("/swap-requests/{request_id}/approve", response_model=ApproveOut)
def approve(
    request_id: int,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> ApproveOut:
    req = _review_target(db, principal, request_id)
    year = db.get(SchoolYear, req.school_year_id)
    assert year is not None
    applied = sw.approve(db, year, req, principal.user.id, request)
    db.commit()
    return ApproveOut(request=detail(db, principal, req), applied=applied)


class ReturnIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


@router.post("/swap-requests/{request_id}/return", response_model=SwapDetailOut)
def return_request(
    request_id: int,
    body: ReturnIn,
    request: Request,
    principal: Principal = CanManage,
    db: Session = Depends(get_db),
) -> SwapDetailOut:
    req = _review_target(db, principal, request_id)
    sw.return_(db, req, body.reason, principal.user.id, request)
    db.commit()
    return detail(db, principal, req)
