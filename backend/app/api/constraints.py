"""Bộ điều kiện xếp TKB (mục 5.5): loại điều kiện, bộ điều kiện, từng điều kiện, Excel.

- PHT quản lý điều kiện thuộc cấp mình; điều kiện theo quy định Bộ (khóa) chỉ HT, Quản trị sửa.
- Tổ trưởng đề xuất điều kiện cho tổ mình; PHT duyệt thì điều kiện mới có hiệu lực.
- Mọi thay đổi ghi nhật ký; lý do "chỉ PHT, HT xem" được che trong nhật ký và với người khác.
"""

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_principal, get_school_year, require
from app.api.imports import (
    CommitResponse,
    PreviewResponse,
    _load_batch,
    _new_batch,
    _read_upload,
    build_preview,
)
from app.core import audit
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.constraints import Constraint, ConstraintSet
from app.models.enums import (
    APPROVAL_STATUS_LABELS,
    STRENGTH_LABELS,
    VALIDITY_LABELS,
    ApprovalStatus,
    ConstraintSource,
    ReasonVisibility,
    SchoolLevel,
    Strength,
    ValidityKind,
)
from app.models.school_year import SchoolYear
from app.models.user import User
from app.services.auth import utcnow
from app.services.constraint_excel import (
    CONSTRAINT_SHEET,
    ConstraintImporter,
    export_workbook,
    read_constraint_file,
    template_workbook,
)
from app.services.constraint_template import TEMPLATE_NAME, create_template_set
from app.services.constraints import (
    HIDDEN_REASON,
    ConstraintData,
    apply_data,
    audit_snapshot,
    can_edit_constraint,
    can_edit_proposal,
    can_edit_set,
    check_constraint,
    copy_set,
    describe,
    next_sort_order,
    proposal_scope_errors,
    pull_availability,
    raise_errors,
    sync_constraint_types,
)
from app.services.excel import workbook_response
from app.services.year_index import YearIndex
from app.solver.constraints import get_plugin, plugins
from app.solver.spec import Scope

router = APIRouter(tags=["Bộ điều kiện"])

CanView = Depends(require(Perm.CONSTRAINTS_VIEW))


# ---------- Schema ----------


class ConstraintTypeOut(BaseModel):
    code: str
    name: str
    description: str
    example: str
    params_schema: dict[str, Any]
    scope_kinds: list[str]
    time_mode: str
    strengths: list[str]


class SetIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    school_level: SchoolLevel | None = None
    description: str | None = Field(default=None, max_length=2000)
    include_availability: bool = True


class SetUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    include_availability: bool = True


class TemplateIn(BaseModel):
    name: str = Field(default=TEMPLATE_NAME, min_length=1, max_length=150)


class CopyIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    school_year_id: int | None = None  # trống = cùng năm học


class SetOut(BaseModel):
    id: int
    school_year_id: int
    name: str
    school_level: str | None
    description: str | None
    is_template: bool
    include_availability: bool
    copied_from_id: int | None
    constraint_count: int
    enabled_count: int
    pending_count: int
    can_edit: bool
    created_at: datetime
    updated_at: datetime


class ConstraintOut(BaseModel):
    id: int
    set_id: int
    type_code: str
    type_name: str
    scope: dict[str, Any]
    time: dict[str, Any]
    params: dict[str, Any]
    strength: str
    strength_label: str
    weight: int
    valid_kind: str
    valid_label: str
    valid_from: date | None
    valid_to: date | None
    reason: str | None
    reason_hidden: bool
    reason_visibility: str
    is_enabled: bool
    is_locked: bool
    approval_status: str
    approval_label: str
    proposed_by_name: str | None
    review_note: str | None
    source: str
    availability_id: int | None
    sort_order: int
    text: str
    levels: list[str]
    can_edit: bool
    can_toggle: bool
    can_review: bool


class SetDetail(SetOut):
    constraints: list[ConstraintOut]


class ConstraintIn(ConstraintData):
    pass


class DescribeIn(ConstraintData):
    set_id: int | None = None


class DescribeOut(BaseModel):
    text: str | None
    errors: list[str]
    levels: list[str]


class EnabledIn(BaseModel):
    is_enabled: bool


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=500)


# ---------- Hàm phụ ----------


def _get_set(db: Session, set_id: int) -> ConstraintSet:
    cset = db.get(ConstraintSet, set_id)
    if cset is None:
        raise not_found("Không tìm thấy bộ điều kiện.")
    return cset


def _year(db: Session, cset: ConstraintSet) -> SchoolYear:
    year = db.get(SchoolYear, cset.school_year_id)
    assert year is not None
    return year


def _get_constraint(db: Session, constraint_id: int) -> Constraint:
    c = db.get(Constraint, constraint_id)
    if c is None:
        raise not_found("Không tìm thấy điều kiện.")
    return c


def _levels(index: YearIndex, c: Constraint) -> set[str]:
    try:
        return index.touched_levels(Scope.model_validate(c.scope or {}))
    except ValueError:
        return set()


def _set_out(principal: Principal, cset: ConstraintSet) -> SetOut:
    items = cset.constraints
    return SetOut(
        id=cset.id,
        school_year_id=cset.school_year_id,
        name=cset.name,
        school_level=cset.school_level,
        description=cset.description,
        is_template=cset.is_template,
        include_availability=cset.include_availability,
        copied_from_id=cset.copied_from_id,
        constraint_count=sum(1 for c in items if c.approval_status == ApprovalStatus.APPROVED),
        enabled_count=sum(
            1 for c in items if c.is_enabled and c.approval_status == ApprovalStatus.APPROVED
        ),
        pending_count=sum(1 for c in items if c.approval_status == ApprovalStatus.PENDING),
        can_edit=can_edit_set(principal, cset),
        created_at=cset.created_at,
        updated_at=cset.updated_at,
    )


def _constraint_out(
    principal: Principal,
    cset: ConstraintSet,
    c: Constraint,
    index: YearIndex,
    users: dict[int, str] | None = None,
) -> ConstraintOut:
    plugin = get_plugin(c.type_code)
    levels = _levels(index, c)
    hidden = bool(c.reason) and (
        c.reason_visibility == ReasonVisibility.MANAGERS and not principal.sees_private_reasons
    )
    editable = can_edit_constraint(principal, cset, c, levels)
    from_availability = c.availability_id is not None
    pending = c.approval_status == ApprovalStatus.PENDING
    return ConstraintOut(
        id=c.id,
        set_id=c.set_id,
        type_code=c.type_code,
        type_name=plugin.name if plugin else c.type_code,
        scope=c.scope or {},
        time=c.time or {},
        params=c.params or {},
        strength=c.strength,
        strength_label=STRENGTH_LABELS[Strength(c.strength)],
        weight=c.weight,
        valid_kind=c.valid_kind,
        valid_label=VALIDITY_LABELS[ValidityKind(c.valid_kind)],
        valid_from=c.valid_from,
        valid_to=c.valid_to,
        reason=None if hidden else c.reason,
        reason_hidden=hidden,
        reason_visibility=c.reason_visibility,
        is_enabled=c.is_enabled,
        is_locked=c.is_locked,
        approval_status=c.approval_status,
        approval_label=APPROVAL_STATUS_LABELS[ApprovalStatus(c.approval_status)],
        proposed_by_name=(users or {}).get(c.proposed_by) if c.proposed_by else None,
        review_note=c.review_note,
        source=c.source,
        availability_id=c.availability_id,
        sort_order=c.sort_order,
        text=describe(c, index.names()),
        levels=sorted(levels),
        can_edit=(editable and not from_availability and not pending)
        or can_edit_proposal(principal, c),
        can_toggle=editable and not pending,
        can_review=pending and editable,
    )


def _user_names(db: Session, cset: ConstraintSet) -> dict[int, str]:
    ids = {c.proposed_by for c in cset.constraints if c.proposed_by}
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(ids)))}


def _detail(principal: Principal, db: Session, cset: ConstraintSet) -> SetDetail:
    index = YearIndex.load(db, _year(db, cset))
    users = _user_names(db, cset)
    return SetDetail(
        **_set_out(principal, cset).model_dump(),
        constraints=[_constraint_out(principal, cset, c, index, users) for c in cset.constraints],
    )


def _check_name(db: Session, year_id: int, name: str, exclude_id: int | None = None) -> None:
    stmt = select(ConstraintSet.id).where(
        ConstraintSet.school_year_id == year_id, ConstraintSet.name == name
    )
    if exclude_id is not None:
        stmt = stmt.where(ConstraintSet.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise conflict(f'Năm học đã có bộ điều kiện tên "{name}".', "duplicate")


def _require_set_edit(principal: Principal, cset: ConstraintSet) -> None:
    if not can_edit_set(principal, cset):
        raise forbidden("Bạn không có quyền sửa bộ điều kiện này.")


# ---------- Loại điều kiện ----------


@router.get("/constraint-types", response_model=list[ConstraintTypeOut])
def list_constraint_types(
    _: Principal = Depends(get_principal), db: Session = Depends(get_db)
) -> list[ConstraintTypeOut]:
    sync_constraint_types(db)
    db.commit()
    return [
        ConstraintTypeOut(
            code=p.code,
            name=p.name,
            description=p.description,
            example=p.example,
            params_schema=p.params_schema(),
            scope_kinds=sorted(p.scope_kinds),
            time_mode=p.time_mode.value,
            strengths=[s.value for s in Strength if s in p.strengths],
        )
        for p in plugins()
    ]


@router.get("/constraint-types/template.xlsx")
def constraint_template_file(_: Principal = CanView) -> Response:
    return workbook_response(template_workbook(), "mau-nhap-bo-dieu-kien.xlsx")


# ---------- Bộ điều kiện ----------


@router.get("/school-years/{school_year_id}/constraint-sets", response_model=list[SetOut])
def list_sets(
    principal: Principal = CanView,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[SetOut]:
    sets = db.scalars(
        select(ConstraintSet)
        .where(ConstraintSet.school_year_id == year.id)
        .order_by(ConstraintSet.is_template.desc(), ConstraintSet.name)
    ).all()
    return [_set_out(principal, s) for s in sets]


@router.post(
    "/school-years/{school_year_id}/constraint-sets", response_model=SetDetail, status_code=201
)
def create_set(
    body: SetIn,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> SetDetail:
    level = body.school_level.value if body.school_level else None
    if level is not None and level not in principal.managed_levels:
        raise forbidden("Bạn chỉ tạo bộ điều kiện cho cấp mình phụ trách.")
    name = body.name.strip()
    _check_name(db, year.id, name)
    cset = ConstraintSet(
        school_year_id=year.id,
        name=name,
        school_level=level,
        description=(body.description or "").strip() or None,
        include_availability=body.include_availability,
        created_by=principal.user.id,
    )
    db.add(cset)
    db.flush()
    pull_availability(db, year, cset)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="constraint_set",
        entity_id=cset.id,
        after=audit.snapshot(cset),
        request=request,
    )
    db.commit()
    db.refresh(cset)
    return _detail(principal, db, cset)


@router.post(
    "/school-years/{school_year_id}/constraint-sets/template",
    response_model=SetDetail,
    status_code=201,
)
def create_template(
    request: Request,
    body: TemplateIn | None = None,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> SetDetail:
    """Tạo bộ "Mẫu theo quy định" từ danh mục của năm học (quy định Bộ đã khóa sẵn)."""
    name = (body.name if body else TEMPLATE_NAME).strip()
    cset = create_template_set(db, year, principal.user.id, name)
    db.commit()
    db.refresh(cset)
    return _detail(principal, db, cset)


@router.get("/constraint-sets/{set_id}", response_model=SetDetail)
def get_set(
    set_id: int, principal: Principal = CanView, db: Session = Depends(get_db)
) -> SetDetail:
    return _detail(principal, db, _get_set(db, set_id))


@router.put("/constraint-sets/{set_id}", response_model=SetDetail)
def update_set(
    set_id: int,
    body: SetUpdate,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> SetDetail:
    cset = _get_set(db, set_id)
    _require_set_edit(principal, cset)
    name = body.name.strip()
    _check_name(db, cset.school_year_id, name, exclude_id=cset.id)
    before = audit.snapshot(cset)
    was_including = cset.include_availability
    cset.name = name
    cset.description = (body.description or "").strip() or None
    cset.include_availability = body.include_availability
    db.flush()
    if body.include_availability and not was_including:
        pull_availability(db, _year(db, cset), cset)
    elif was_including and not body.include_availability:
        for c in list(cset.constraints):
            if c.availability_id is not None:
                cset.constraints.remove(c)
        db.flush()
    old, new = audit.changed_only(before, audit.snapshot(cset))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="constraint_set",
            entity_id=cset.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    db.refresh(cset)
    return _detail(principal, db, cset)


@router.delete("/constraint-sets/{set_id}", status_code=204)
def delete_set(
    set_id: int,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> Response:
    cset = _get_set(db, set_id)
    _require_set_edit(principal, cset)
    before = {**audit.snapshot(cset), "constraint_count": len(cset.constraints)}
    db.delete(cset)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="constraint_set",
        entity_id=set_id,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/constraint-sets/{set_id}/copy", response_model=SetDetail, status_code=201)
def copy_constraint_set(
    set_id: int,
    body: CopyIn,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> SetDetail:
    source = _get_set(db, set_id)
    target_year = db.get(SchoolYear, body.school_year_id or source.school_year_id)
    if target_year is None:
        raise not_found("Không tìm thấy năm học.")
    if source.school_level is not None and source.school_level not in principal.managed_levels:
        raise forbidden("Bạn chỉ sao chép bộ điều kiện của cấp mình phụ trách.")
    name = body.name.strip()
    _check_name(db, target_year.id, name)
    copy, notes = copy_set(db, source, target_year, name, principal.user.id)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="copy",
        entity_type="constraint_set",
        entity_id=copy.id,
        after={"name": name, "copied_from_id": source.id, "notes": notes},
        request=request,
    )
    db.commit()
    db.refresh(copy)
    detail = _detail(principal, db, copy)
    if notes:
        detail.description = "\n".join(filter(None, [detail.description, *notes]))
    return detail


# ---------- Từng điều kiện ----------


@router.post("/school-years/{school_year_id}/constraints/describe", response_model=DescribeOut)
def describe_constraint(
    body: DescribeIn,
    principal: Principal = CanView,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> DescribeOut:
    """Viết điều kiện đang nhập thành câu và báo lỗi (biểu mẫu gọi mỗi khi người dùng chọn)."""
    index = YearIndex.load(db, year)
    level = None
    if body.set_id is not None:
        cset = _get_set(db, body.set_id)
        if cset.school_year_id != year.id:
            raise bad_request("Bộ điều kiện không thuộc năm học này.")
        level = cset.school_level
    checked = check_constraint(index, body, level)
    text = None
    if checked.spec is not None:
        plugin = get_plugin(checked.spec.type_code)
        assert plugin is not None
        text = plugin.describe(checked.spec, index.names())
    return DescribeOut(text=text, errors=checked.errors, levels=sorted(checked.levels))


@router.post("/constraint-sets/{set_id}/constraints", response_model=ConstraintOut, status_code=201)
def create_constraint(
    set_id: int,
    body: ConstraintIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> ConstraintOut:
    cset = _get_set(db, set_id)
    writer = principal.has(Perm.CONSTRAINTS_WRITE)
    if not writer and not principal.has(Perm.CONSTRAINTS_PROPOSE):
        raise forbidden()
    year = _year(db, cset)
    index = YearIndex.load(db, year)
    sync_constraint_types(db)
    checked = check_constraint(index, body, cset.school_level)
    raise_errors(checked.errors)
    assert checked.spec is not None

    c = Constraint(
        set_id=cset.id,
        sort_order=next_sort_order(db, cset.id),
        created_by=principal.user.id,
    )
    if writer:
        if body.is_locked and not principal.has(Perm.CONSTRAINTS_LOCKED):
            raise forbidden("Chỉ Hiệu trưởng hoặc Quản trị đặt điều kiện khóa (quy định Bộ).")
        c.is_locked = body.is_locked
        if not can_edit_constraint(principal, cset, c, checked.levels):
            raise forbidden("Bạn chỉ thêm điều kiện cho cấp mình phụ trách.")
        c.source = ConstraintSource.MANUAL.value
        c.approval_status = ApprovalStatus.APPROVED.value
        action = "create"
    else:
        # Tổ trưởng đề xuất cho tổ mình, chờ PHT duyệt
        raise_errors(proposal_scope_errors(principal, index, checked.spec.scope))
        c.source = ConstraintSource.PROPOSAL.value
        c.approval_status = ApprovalStatus.PENDING.value
        c.proposed_by = principal.user.id
        action = "propose"
    apply_data(c, body, checked.spec)
    db.add(c)
    db.flush()
    audit.record(
        db,
        actor_id=principal.user.id,
        action=action,
        entity_type="constraint",
        entity_id=c.id,
        after=audit_snapshot(c),
        request=request,
    )
    db.commit()
    db.refresh(c)
    return _constraint_out(principal, cset, c, index, _user_names(db, cset))


@router.put("/constraints/{constraint_id}", response_model=ConstraintOut)
def update_constraint(
    constraint_id: int,
    body: ConstraintIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> ConstraintOut:
    c = _get_constraint(db, constraint_id)
    cset = c.constraint_set
    year = _year(db, cset)
    index = YearIndex.load(db, year)
    if c.availability_id is not None:
        raise bad_request("Điều kiện sinh từ lịch bận GV được sửa ở trang Lịch bận.")
    proposal = can_edit_proposal(principal, c)
    if not proposal:
        if not can_edit_constraint(principal, cset, c, _levels(index, c)):
            raise forbidden(
                "Điều kiện theo quy định của Bộ chỉ Hiệu trưởng hoặc Quản trị sửa."
                if c.is_locked
                else "Bạn không có quyền sửa điều kiện này."
            )
        if c.approval_status == ApprovalStatus.PENDING:
            raise bad_request("Điều kiện đang chờ duyệt: hãy duyệt hoặc từ chối trước.")
    checked = check_constraint(index, body, cset.school_level)
    raise_errors(checked.errors)
    assert checked.spec is not None
    if proposal:
        raise_errors(proposal_scope_errors(principal, index, checked.spec.scope))
    elif not can_edit_constraint(principal, cset, c, checked.levels):
        raise forbidden("Bạn chỉ sửa điều kiện thuộc cấp mình phụ trách.")
    before = audit_snapshot(c)
    if principal.has(Perm.CONSTRAINTS_LOCKED) and not proposal:
        c.is_locked = body.is_locked
    if c.reason and body.reason == HIDDEN_REASON:
        body = body.model_copy(update={"reason": c.reason})
    apply_data(c, body, checked.spec)
    db.flush()
    old, new = audit.changed_only(before, audit_snapshot(c))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="constraint",
            entity_id=c.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    db.refresh(c)
    return _constraint_out(principal, cset, c, index, _user_names(db, cset))


@router.patch("/constraints/{constraint_id}/enabled", response_model=ConstraintOut)
def toggle_constraint(
    constraint_id: int,
    body: EnabledIn,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> ConstraintOut:
    """Bật / tắt (kể cả điều kiện sinh từ lịch bận GV)."""
    c = _get_constraint(db, constraint_id)
    cset = c.constraint_set
    index = YearIndex.load(db, _year(db, cset))
    if not can_edit_constraint(principal, cset, c, _levels(index, c)):
        raise forbidden(
            "Điều kiện theo quy định của Bộ chỉ Hiệu trưởng hoặc Quản trị bật/tắt."
            if c.is_locked
            else "Bạn không có quyền bật/tắt điều kiện này."
        )
    if c.approval_status != ApprovalStatus.APPROVED:
        raise bad_request("Điều kiện chưa được duyệt.")
    if c.is_enabled != body.is_enabled:
        c.is_enabled = body.is_enabled
        audit.record(
            db,
            actor_id=principal.user.id,
            action="enable" if body.is_enabled else "disable",
            entity_type="constraint",
            entity_id=c.id,
            before={"is_enabled": not body.is_enabled},
            after={"is_enabled": body.is_enabled},
            request=request,
        )
        db.commit()
        db.refresh(c)
    return _constraint_out(principal, cset, c, index, _user_names(db, cset))


@router.delete("/constraints/{constraint_id}", status_code=204)
def delete_constraint(
    constraint_id: int,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> Response:
    c = _get_constraint(db, constraint_id)
    cset = c.constraint_set
    index = YearIndex.load(db, _year(db, cset))
    if c.availability_id is not None:
        raise bad_request("Điều kiện sinh từ lịch bận GV: hãy tắt điều kiện hoặc xóa lịch bận.")
    if not (
        can_edit_proposal(principal, c)
        or can_edit_constraint(principal, cset, c, _levels(index, c))
    ):
        raise forbidden(
            "Điều kiện theo quy định của Bộ chỉ Hiệu trưởng hoặc Quản trị xóa."
            if c.is_locked
            else "Bạn không có quyền xóa điều kiện này."
        )
    before = audit_snapshot(c)
    db.delete(c)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="constraint",
        entity_id=constraint_id,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/constraints/{constraint_id}/review", response_model=ConstraintOut)
def review_constraint(
    constraint_id: int,
    body: ReviewIn,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> ConstraintOut:
    """PHT duyệt / từ chối điều kiện Tổ trưởng đề xuất."""
    c = _get_constraint(db, constraint_id)
    cset = c.constraint_set
    index = YearIndex.load(db, _year(db, cset))
    if c.approval_status != ApprovalStatus.PENDING:
        raise bad_request("Điều kiện này không ở trạng thái chờ duyệt.")
    if not can_edit_constraint(principal, cset, c, _levels(index, c)):
        raise forbidden("Bạn chỉ duyệt đề xuất thuộc cấp mình phụ trách.")
    before = audit_snapshot(c)
    c.approval_status = (
        ApprovalStatus.APPROVED.value
        if body.decision == "approve"
        else ApprovalStatus.REJECTED.value
    )
    c.review_note = (body.note or "").strip() or None
    c.reviewed_by, c.reviewed_at = principal.user.id, utcnow()
    db.flush()
    old, new = audit.changed_only(before, audit_snapshot(c))
    audit.record(
        db,
        actor_id=principal.user.id,
        action="approve" if body.decision == "approve" else "reject",
        entity_type="constraint",
        entity_id=c.id,
        before=old,
        after=new,
        request=request,
    )
    db.commit()
    db.refresh(c)
    return _constraint_out(principal, cset, c, index, _user_names(db, cset))


# ---------- Excel ----------


@router.get("/constraint-sets/{set_id}/export.xlsx")
def export_set(
    set_id: int, principal: Principal = CanView, db: Session = Depends(get_db)
) -> Response:
    cset = _get_set(db, set_id)
    index = YearIndex.load(db, _year(db, cset))
    wb = export_workbook(cset, index, principal)
    return workbook_response(wb, f"bo-dieu-kien-{cset.id}.xlsx")


@router.post("/constraint-sets/{set_id}/import/preview", response_model=PreviewResponse)
def preview_constraint_import(
    set_id: int,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PreviewResponse:
    cset = _get_set(db, set_id)
    _require_set_edit(principal, cset)
    year = _year(db, cset)
    content = _read_upload(file)
    try:
        payload = read_constraint_file(content)
    except ValueError as exc:
        raise bad_request(str(exc)) from exc
    sync_constraint_types(db)
    batch = _new_batch(db, "constraints", year, principal, file.filename)
    batch.payload = payload
    batch.options = {"set_id": cset.id}
    db.add(batch)
    db.flush()
    result = ConstraintImporter(db, year, principal, cset).validate(payload)
    db.commit()
    return build_preview(batch, result, [CONSTRAINT_SHEET])


@router.post("/constraint-sets/{set_id}/import/{batch_id}/commit", response_model=CommitResponse)
def commit_constraint_import(
    set_id: int,
    batch_id: int,
    request: Request,
    principal: Principal = Depends(require(Perm.CONSTRAINTS_WRITE)),
    db: Session = Depends(get_db),
) -> CommitResponse:
    cset = _get_set(db, set_id)
    _require_set_edit(principal, cset)
    batch = _load_batch(db, batch_id, principal)
    if batch.kind != "constraints" or (batch.options or {}).get("set_id") != cset.id:
        raise bad_request("Bản xem trước không thuộc bộ điều kiện này.")
    year = _year(db, cset)
    importer = ConstraintImporter(db, year, principal, cset)
    result = importer.validate(batch.payload)
    if result.has_error:
        preview = build_preview(batch, result, [CONSTRAINT_SHEET])
        raise AppError(
            status.HTTP_409_CONFLICT,
            f"Dữ liệu còn lỗi ở {preview.error_row_count} dòng, chưa ghi gì vào CSDL.",
            "import_has_errors",
            {"preview": preview.model_dump(mode="json")},
        )
    counts = importer.write(result, request)
    batch.status = "committed"
    batch.committed_at = utcnow()
    audit.record(
        db,
        actor_id=principal.user.id,
        action="import",
        entity_type="import_batch",
        entity_id=batch.id,
        after={"kind": batch.kind, "file_name": batch.file_name, "counts": counts},
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - đã kiểm tra trước
        db.rollback()
        raise conflict("Không ghi được dữ liệu, hãy thử lại.") from exc
    return CommitResponse(batch_id=batch.id, counts=counts, message="Đã nhập bộ điều kiện.")
