"""Sửa bản nháp TKB gốc và quy trình duyệt: Nháp → Chờ duyệt → Đã ban hành → Hết hiệu lực.

Quyền (kiểm tra ở đây, không dựa vào ẩn nút):
- PHT (timetable.solve, cấp mình): sửa bản nháp (đổi ô, khóa ô, bộ điều kiện), mời Tổ trưởng
  góp ý, trình duyệt, tạo bản nháp sửa từ TKB đã ban hành, đánh dấu góp ý đã xử lý.
- Tổ trưởng (timetable.review): xem bản nháp được mời góp ý / bản chờ duyệt của cấp mình dạy,
  góp ý; chỉ đọc.
- HT (timetable.approve): xem bản chờ duyệt, duyệt và ban hành (số hiệu, ngày áp dụng) hoặc
  trả lại kèm lý do. Quản trị (nhân viên IT) không có quyền duyệt.
"""

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_school_year, require, require_any
from app.api.solver import EntryOut, Lookup, _lookup
from app.core.errors import bad_request, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.enums import TIMETABLE_STATUS_LABELS, TimetableStatus
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.user import User
from app.models.workflow import TimetableComment, TimetableStatusHistory
from app.services import timetable_workflow as wf
from app.services.solver_runs import group_timetables

router = APIRouter(tags=["Duyệt TKB"])

CanSee = Depends(require_any(Perm.TIMETABLE_SOLVE, Perm.TIMETABLE_REVIEW, Perm.TIMETABLE_APPROVE))
CanEdit = Depends(require(Perm.TIMETABLE_SOLVE))  # PHT: sửa bản nháp, trình duyệt
CanApprove = Depends(require(Perm.TIMETABLE_APPROVE))  # HT: duyệt, trả lại
CanResolve = Depends(require_any(Perm.TIMETABLE_SOLVE, Perm.TIMETABLE_APPROVE))
Status = TimetableStatus

HISTORY_LABELS = {
    "create": "Tạo bản nháp",
    "import": "Nhập từ Excel và ban hành",
    "request_review": "Mời Tổ trưởng góp ý",
    "submit": "Trình duyệt",
    "return": "Trả lại",
    "approve": "Duyệt và ban hành",
    "expire": "Hết hiệu lực",
}


# ---------- Ai xem / làm được gì ----------


def _reviewer_levels(principal: Principal) -> frozenset[str]:
    """Cấp người góp ý được xem: HT, PHT theo cấp quản lý; Tổ trưởng theo cấp mình dạy."""
    if principal.managed_levels:
        return principal.managed_levels
    teacher = principal.teacher
    if teacher is None:
        return frozenset()
    return frozenset(
        level
        for level, teaches in (
            ("primary", teacher.teaches_primary),
            ("secondary", teacher.teaches_secondary),
        )
        if teaches
    )


def _can_manage(principal: Principal, timetables: list[BaseTimetable]) -> bool:
    return principal.has(Perm.TIMETABLE_SOLVE) and set(wf.levels_of(timetables)) <= set(
        principal.managed_levels
    )


def _shared(timetables: list[BaseTimetable]) -> bool:
    """Bản nháp đã mời góp ý hoặc đã từng trình duyệt (bị trả lại) thì người góp ý xem được."""
    first = timetables[0]
    return (
        wf.status_of(timetables) != Status.DRAFT
        or first.review_requested_at is not None
        or first.submitted_at is not None
    )


def _can_view(principal: Principal, timetables: list[BaseTimetable]) -> bool:
    levels = set(wf.levels_of(timetables))
    if principal.has(Perm.TIMETABLE_SOLVE) and levels & set(principal.managed_levels):
        return True
    if not _shared(timetables):
        return False
    if principal.has(Perm.TIMETABLE_APPROVE):
        return True
    return principal.has(Perm.TIMETABLE_REVIEW) and bool(levels & _reviewer_levels(principal))


def _load(
    db: Session, principal: Principal, group_id: int
) -> tuple[SchoolYear, list[BaseTimetable]]:
    first = db.get(BaseTimetable, group_id)
    if first is None or first.group_id != group_id:
        raise not_found("Không tìm thấy TKB.")
    year = db.get(SchoolYear, first.school_year_id)
    assert year is not None
    timetables = group_timetables(db, year, group_id)
    if not _can_view(principal, timetables):
        raise not_found("Không tìm thấy TKB.")
    return year, timetables


def _manage(principal: Principal, timetables: list[BaseTimetable]) -> None:
    if not _can_manage(principal, timetables):
        raise forbidden("Chỉ PHT phụ trách cấp của bản này mới làm được việc này.")


def _approver(principal: Principal) -> None:
    if not principal.has(Perm.TIMETABLE_APPROVE):
        raise forbidden("Chỉ Hiệu trưởng duyệt, trả lại hoặc ban hành TKB.")


# ---------- Dữ liệu trả về ----------


class TimetableInfo(BaseModel):
    id: int
    code: str
    school_level: str
    status: str
    status_label: str
    effective_from: date
    note: str | None
    published_at: datetime | None
    expired_at: datetime | None
    approved_by_name: str | None
    suggested_code: str | None


class CheckOut(BaseModel):
    constraint_set_id: int
    constraint_set_name: str
    hard_ok: bool
    hard_violations: int
    soft_violations: int
    score: float
    report: list[dict[str, Any]]
    skipped: list[str]


class CommentOut(BaseModel):
    id: int
    body: str
    author_name: str | None
    author_id: int | None
    class_id: int | None
    day: int | None
    period_id: int | None
    created_at: datetime
    resolved_at: datetime | None
    resolved_by_name: str | None


class HistoryOut(BaseModel):
    id: int
    action: str
    action_label: str
    from_status: str | None
    to_status: str
    actor_name: str | None
    reason: str | None
    created_at: datetime


class Abilities(BaseModel):
    edit: bool  # đổi ô, khóa ô, đổi bộ điều kiện, xóa
    submit: bool
    request_review: bool
    approve: bool  # duyệt và ban hành / trả lại
    comment: bool
    resolve: bool  # đánh dấu góp ý đã xử lý
    copy_to_draft: bool  # tạo bản nháp sửa từ TKB đã ban hành


class EditorOut(BaseModel):
    group_id: int
    school_year_id: int
    levels: list[str]
    status: str
    status_label: str
    timetables: list[TimetableInfo]
    source_run_id: int | None
    created_at: datetime
    created_by_name: str | None
    review_requested_at: datetime | None
    submitted_at: datetime | None
    submitted_by_name: str | None
    return_reason: str | None
    constraint_set_id: int | None
    check: CheckOut | None
    entries: list[EntryOut]
    lookup: Lookup
    comments: list[CommentOut]
    history: list[HistoryOut]
    can: Abilities


def _names(db: Session, ids: set[int | None]) -> dict[int, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    return {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(wanted)))}


def _entry_out(e: BaseTimetableEntry) -> EntryOut:
    return EntryOut(
        id=e.id,
        timetable_id=e.timetable_id,
        class_id=e.class_id,
        day=e.day_of_week,
        period_id=e.period_id,
        subject_id=e.subject_id,
        teacher_id=e.teacher_id,
        room_id=e.room_id,
        is_locked=e.is_locked,
    )


def _check_out(check: wf.GroupCheck | None) -> CheckOut | None:
    if check is None:
        return None
    return CheckOut(
        constraint_set_id=check.constraint_set_id,
        constraint_set_name=check.constraint_set_name,
        hard_ok=check.hard_ok,
        hard_violations=check.hard_violations,
        soft_violations=check.soft_violations,
        score=check.score,
        report=check.report,
        skipped=check.skipped,
    )


def _comments(db: Session, group_id: int) -> list[TimetableComment]:
    return list(
        db.scalars(
            select(TimetableComment)
            .where(TimetableComment.group_id == group_id)
            .order_by(TimetableComment.id)
        )
    )


def _comment_out(c: TimetableComment, names: dict[int, str]) -> CommentOut:
    return CommentOut(
        id=c.id,
        body=c.body,
        author_name=names.get(c.author_id) if c.author_id else None,
        author_id=c.author_id,
        class_id=c.class_id,
        day=c.day_of_week,
        period_id=c.period_id,
        created_at=c.created_at,
        resolved_at=c.resolved_at,
        resolved_by_name=names.get(c.resolved_by) if c.resolved_by else None,
    )


def _editor(
    db: Session, principal: Principal, year: SchoolYear, timetables: list[BaseTimetable]
) -> EditorOut:
    first = timetables[0]
    group_id = first.group_id
    assert group_id is not None
    entries = wf.group_entries(db, timetables)
    check = wf.check_group(db, year, timetables, entries)
    comments = _comments(db, group_id)
    events = db.scalars(
        select(TimetableStatusHistory)
        .where(TimetableStatusHistory.group_id == group_id)
        .order_by(TimetableStatusHistory.id)
    ).all()
    names = _names(
        db,
        {first.created_by, first.submitted_by}
        | {t.approved_by for t in timetables}
        | {c.author_id for c in comments}
        | {c.resolved_by for c in comments}
        | {h.actor_id for h in events},
    )
    status_now = wf.status_of(timetables)
    manage = _can_manage(principal, timetables)
    is_draft = status_now == Status.DRAFT
    return EditorOut(
        group_id=group_id,
        school_year_id=year.id,
        levels=wf.levels_of(timetables),
        status=status_now,
        status_label=TIMETABLE_STATUS_LABELS[Status(status_now)],
        timetables=[
            TimetableInfo(
                id=t.id,
                code=t.code,
                school_level=t.school_level,
                status=t.status,
                status_label=TIMETABLE_STATUS_LABELS[Status(t.status)],
                effective_from=t.effective_from,
                note=t.note,
                published_at=t.published_at,
                expired_at=t.expired_at,
                approved_by_name=names.get(t.approved_by) if t.approved_by else None,
                suggested_code=wf.suggest_code(db, year, t.school_level)
                if status_now == Status.PENDING
                else None,
            )
            for t in timetables
        ],
        source_run_id=first.source_run_id,
        created_at=first.created_at,
        created_by_name=names.get(first.created_by) if first.created_by else None,
        review_requested_at=first.review_requested_at,
        submitted_at=first.submitted_at,
        submitted_by_name=names.get(first.submitted_by) if first.submitted_by else None,
        return_reason=first.return_reason,
        constraint_set_id=first.constraint_set_id,
        check=_check_out(check),
        entries=[_entry_out(e) for e in entries],
        lookup=_lookup(db, year.id, wf.levels_of(timetables)),
        comments=[_comment_out(c, names) for c in comments],
        history=[
            HistoryOut(
                id=h.id,
                action=h.action,
                action_label=HISTORY_LABELS.get(h.action, h.action),
                from_status=h.from_status,
                to_status=h.to_status,
                actor_name=names.get(h.actor_id) if h.actor_id else None,
                reason=h.reason,
                created_at=h.created_at,
            )
            for h in events
        ],
        can=Abilities(
            edit=manage and is_draft,
            submit=manage and is_draft,
            request_review=manage and is_draft,
            approve=principal.has(Perm.TIMETABLE_APPROVE) and status_now == Status.PENDING,
            comment=status_now in (Status.DRAFT, Status.PENDING),
            resolve=(manage or principal.has(Perm.TIMETABLE_APPROVE))
            and status_now in (Status.DRAFT, Status.PENDING),
            copy_to_draft=manage and status_now in (Status.PUBLISHED, Status.EXPIRED),
        ),
    )


# ---------- Danh sách cho màn hình Duyệt TKB ----------


class ReviewGroup(BaseModel):
    group_id: int
    levels: list[str]
    codes: list[str]
    status: str
    status_label: str
    effective_from: date
    created_at: datetime
    created_by_name: str | None
    review_requested_at: datetime | None
    submitted_at: datetime | None
    submitted_by_name: str | None
    return_reason: str | None
    published_at: datetime | None
    open_comments: int


STATUS_ORDER = {Status.PENDING: 0, Status.DRAFT: 1, Status.PUBLISHED: 2, Status.EXPIRED: 3}


@router.get("/school-years/{school_year_id}/timetable-reviews", response_model=list[ReviewGroup])
def list_reviews(
    principal: Principal = CanSee,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[ReviewGroup]:
    timetables = db.scalars(
        select(BaseTimetable)
        .where(BaseTimetable.school_year_id == year.id, BaseTimetable.group_id.is_not(None))
        .order_by(BaseTimetable.group_id.desc(), BaseTimetable.school_level)
    ).all()
    groups: dict[int, list[BaseTimetable]] = {}
    for t in timetables:
        assert t.group_id is not None
        groups.setdefault(t.group_id, []).append(t)
    visible = [(gid, items) for gid, items in groups.items() if _can_view(principal, items)]
    # Bản cũ: chỉ giữ 10 bản hết hiệu lực gần nhất cho gọn
    expired = [gid for gid, items in visible if wf.status_of(items) == Status.EXPIRED][10:]
    visible = [(gid, items) for gid, items in visible if gid not in set(expired)]
    open_counts = dict(
        db.execute(
            select(TimetableComment.group_id, func.count())
            .where(
                TimetableComment.group_id.in_([gid for gid, _ in visible]),
                TimetableComment.resolved_at.is_(None),
            )
            .group_by(TimetableComment.group_id)
        ).all()
    )
    names = _names(
        db, {i[0].created_by for _, i in visible} | {i[0].submitted_by for _, i in visible}
    )
    result = []
    for gid, items in visible:
        first = items[0]
        state = wf.status_of(items)
        result.append(
            ReviewGroup(
                group_id=gid,
                levels=wf.levels_of(items),
                codes=[t.code for t in items],
                status=state,
                status_label=TIMETABLE_STATUS_LABELS[Status(state)],
                effective_from=first.effective_from,
                created_at=first.created_at,
                created_by_name=names.get(first.created_by) if first.created_by else None,
                review_requested_at=first.review_requested_at,
                submitted_at=first.submitted_at,
                submitted_by_name=names.get(first.submitted_by) if first.submitted_by else None,
                return_reason=first.return_reason,
                published_at=first.published_at,
                open_comments=open_counts.get(gid, 0),
            )
        )
    result.sort(key=lambda g: (STATUS_ORDER[Status(g.status)], -g.group_id))
    return result


# ---------- Xem / sửa bản nháp ----------


@router.get("/timetable-groups/{group_id}/editor", response_model=EditorOut)
def get_editor(
    group_id: int, principal: Principal = CanSee, db: Session = Depends(get_db)
) -> EditorOut:
    year, timetables = _load(db, principal, group_id)
    return _editor(db, principal, year, timetables)


class MoveIn(BaseModel):
    entry_id: int
    day: int = Field(ge=1, le=6)
    period_id: int


class MoveOut(BaseModel):
    entries: list[EntryOut]
    check: CheckOut | None
    moved_to: dict[str, int]
    undo: dict[str, int]
    swapped: bool


@router.post("/timetable-groups/{group_id}/moves", response_model=MoveOut)
def move(
    group_id: int,
    body: MoveIn,
    request: Request,
    principal: Principal = CanEdit,
    db: Session = Depends(get_db),
) -> MoveOut:
    """Kéo-thả một tiết sang ô khác của cùng lớp (ô có tiết thì đổi chỗ); trả về ngay kết quả
    chấm lại để tô đỏ (vi phạm bắt buộc) / vàng (vi phạm ưu tiên)."""
    year, timetables = _load(db, principal, group_id)
    _manage(principal, timetables)
    result = wf.move_entry(
        db, timetables, body.entry_id, body.day, body.period_id, principal.user.id, request
    )
    entries = wf.group_entries(db, timetables)
    check = wf.check_group(db, year, timetables, entries)
    db.commit()
    return MoveOut(
        entries=[_entry_out(e) for e in entries],
        check=_check_out(check),
        moved_to=result.moved_to,
        undo=result.undo,
        swapped=result.swapped,
    )


class SetIn(BaseModel):
    set_id: int


@router.put("/timetable-groups/{group_id}/constraint-set", response_model=EditorOut)
def change_set(
    group_id: int,
    body: SetIn,
    request: Request,
    principal: Principal = CanEdit,
    db: Session = Depends(get_db),
) -> EditorOut:
    year, timetables = _load(db, principal, group_id)
    _manage(principal, timetables)
    wf.set_constraint_set(db, year, timetables, body.set_id, principal.user.id, request)
    db.commit()
    return _editor(db, principal, year, timetables)


# ---------- Quy trình duyệt ----------


class NoteIn(BaseModel):
    note: str | None = Field(None, max_length=1000)


class Notified(BaseModel):
    notified: int


@router.post("/timetable-groups/{group_id}/request-review", response_model=Notified)
def request_review(
    group_id: int,
    body: NoteIn,
    request: Request,
    principal: Principal = CanEdit,
    db: Session = Depends(get_db),
) -> Notified:
    year, timetables = _load(db, principal, group_id)
    _manage(principal, timetables)
    count = wf.request_review(
        db, year, timetables, principal.user.id, (body.note or "").strip() or None, request
    )
    db.commit()
    return Notified(notified=count)


@router.post("/timetable-groups/{group_id}/submit", response_model=EditorOut)
def submit(
    group_id: int,
    body: NoteIn,
    request: Request,
    principal: Principal = CanEdit,
    db: Session = Depends(get_db),
) -> EditorOut:
    year, timetables = _load(db, principal, group_id)
    _manage(principal, timetables)
    wf.submit(db, year, timetables, principal.user.id, (body.note or "").strip() or None, request)
    db.commit()
    return _editor(db, principal, year, timetables)


class ReturnIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


@router.post("/timetable-groups/{group_id}/return", response_model=EditorOut)
def return_group(
    group_id: int,
    body: ReturnIn,
    request: Request,
    principal: Principal = CanApprove,
    db: Session = Depends(get_db),
) -> EditorOut:
    year, timetables = _load(db, principal, group_id)
    _approver(principal)
    wf.return_to_draft(db, timetables, principal.user.id, body.reason, request)
    db.commit()
    return _editor(db, principal, year, timetables)


class PublishItemIn(BaseModel):
    timetable_id: int
    code: str = Field(min_length=1, max_length=50)
    effective_from: date


class ApproveIn(BaseModel):
    items: list[PublishItemIn] = Field(min_length=1, max_length=2)


@router.post("/timetable-groups/{group_id}/approve", response_model=EditorOut)
def approve(
    group_id: int,
    body: ApproveIn,
    request: Request,
    principal: Principal = CanApprove,
    db: Session = Depends(get_db),
) -> EditorOut:
    year, timetables = _load(db, principal, group_id)
    _approver(principal)
    wf.approve(
        db,
        year,
        timetables,
        [wf.PublishItem(i.timetable_id, i.code, i.effective_from) for i in body.items],
        principal.user.id,
        request,
    )
    db.commit()
    return _editor(db, principal, year, timetables)


class CopyIn(BaseModel):
    constraint_set_id: int | None = None
    effective_from: date | None = None


class CopyOut(BaseModel):
    group_id: int


@router.post(
    "/timetables/{timetable_id}/copy-to-draft",
    response_model=CopyOut,
    status_code=status.HTTP_201_CREATED,
)
def copy_to_draft(
    timetable_id: int,
    body: CopyIn,
    request: Request,
    principal: Principal = CanEdit,
    db: Session = Depends(get_db),
) -> CopyOut:
    source = db.get(BaseTimetable, timetable_id)
    if source is None or source.group_id is None:
        raise not_found("Không tìm thấy TKB.")
    year, timetables = _load(db, principal, source.group_id)
    if not _can_manage(principal, [source]):
        raise forbidden("Chỉ PHT phụ trách cấp của TKB này mới tạo được bản nháp sửa.")
    draft = wf.copy_to_draft(
        db,
        year,
        source,
        principal.user.id,
        body.constraint_set_id,
        body.effective_from,
        request,
    )
    db.commit()
    return CopyOut(group_id=draft.id)


# ---------- Góp ý ----------


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    class_id: int | None = None
    day: int | None = Field(None, ge=1, le=6)
    period_id: int | None = None


@router.post(
    "/timetable-groups/{group_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    group_id: int,
    body: CommentIn,
    request: Request,
    principal: Principal = CanSee,
    db: Session = Depends(get_db),
) -> CommentOut:
    year, timetables = _load(db, principal, group_id)
    cell = None
    if body.class_id is not None or body.day is not None or body.period_id is not None:
        if body.class_id is None or body.day is None or body.period_id is None:
            raise bad_request("Ô góp ý cần đủ lớp, thứ và tiết.")
        cell = (body.class_id, body.day, body.period_id)
    comment = wf.add_comment(db, year, timetables, principal.user.id, body.body, cell, request)
    db.commit()
    return _comment_out(comment, _names(db, {comment.author_id}))


class ResolveIn(BaseModel):
    resolved: bool


@router.post("/timetable-comments/{comment_id}/resolve", response_model=CommentOut)
def resolve_comment(
    comment_id: int,
    body: ResolveIn,
    request: Request,
    principal: Principal = CanResolve,
    db: Session = Depends(get_db),
) -> CommentOut:
    comment = db.get(TimetableComment, comment_id)
    if comment is None:
        raise not_found("Không tìm thấy góp ý.")
    _, timetables = _load(db, principal, comment.group_id)
    if not (_can_manage(principal, timetables) or principal.has(Perm.TIMETABLE_APPROVE)):
        raise forbidden("Chỉ PHT phụ trách hoặc HT đánh dấu góp ý đã xử lý.")
    wf.resolve_comment(db, comment, body.resolved, principal.user.id, request)
    db.commit()
    return _comment_out(comment, _names(db, {comment.author_id, comment.resolved_by}))
