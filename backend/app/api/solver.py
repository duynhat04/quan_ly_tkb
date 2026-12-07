"""Xếp TKB tự động: kiểm tra trước, chạy (worker), tiến độ, dừng, phương án, bản nháp, khóa ô.

Quyền: timetable.solve (PHT cấp mình, Quản trị). Mọi cấp của lượt xếp / bản nháp phải nằm trong
các cấp người dùng quản lý.
"""

from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_school_year, require
from app.core import audit
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.catalog import Period, Room, SchoolClass, Subject, Teacher
from app.models.constraints import ConstraintSet
from app.models.enums import (
    FINISHED_RUN_STATUSES,
    SOLVER_RUN_STATUS_LABELS,
    TIMETABLE_STATUS_LABELS,
    SolverRunStatus,
    TimetableStatus,
)
from app.models.school_year import SchoolYear
from app.models.solver import SolverRun, SolverRunVariant
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.user import User
from app.services.solver_runs import create_draft, create_run, group_timetables, prepare
from app.services.timetable_view import PeriodView

router = APIRouter(tags=["Xếp TKB"])

CanSolve = Depends(require(Perm.TIMETABLE_SOLVE))
LevelName = Literal["primary", "secondary"]


def _check_levels(principal: Principal, levels: list[str] | set[str]) -> None:
    if not set(levels) <= set(principal.managed_levels):
        raise forbidden("Bạn chỉ được xếp TKB của cấp mình phụ trách.")


def _can_view(principal: Principal, levels: list[str] | set[str]) -> bool:
    return bool(set(levels) & set(principal.managed_levels))


# ---------- Bảng tra để vẽ lưới ----------


class LookupClass(BaseModel):
    id: int
    code: str
    school_level: str
    grade: int


class LookupItem(BaseModel):
    id: int
    code: str
    name: str
    short_name: str | None = None


class Lookup(BaseModel):
    periods: list[PeriodView]
    classes: list[LookupClass]
    subjects: list[LookupItem]
    teachers: list[LookupItem]
    rooms: list[LookupItem]


def _lookup(db: Session, year_id: int, levels: list[str] | set[str]) -> Lookup:
    periods = db.scalars(
        select(Period)
        .where(Period.school_year_id == year_id, Period.school_level.in_(list(levels)))
        .order_by(Period.start_time, Period.school_level)
    ).all()
    classes = db.scalars(
        select(SchoolClass)
        .where(SchoolClass.school_year_id == year_id, SchoolClass.school_level.in_(list(levels)))
        .order_by(SchoolClass.grade, SchoolClass.code)
    ).all()
    subjects = db.scalars(select(Subject).where(Subject.school_year_id == year_id)).all()
    teachers = db.scalars(
        select(Teacher).where(Teacher.school_year_id == year_id).order_by(Teacher.code)
    ).all()
    rooms = db.scalars(select(Room).where(Room.school_year_id == year_id).order_by(Room.code)).all()
    return Lookup(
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
        classes=[
            LookupClass(id=c.id, code=c.code, school_level=c.school_level, grade=c.grade)
            for c in classes
        ],
        subjects=[
            LookupItem(id=s.id, code=s.code, name=s.name, short_name=s.short_name) for s in subjects
        ],
        teachers=[LookupItem(id=t.id, code=t.code, name=t.full_name) for t in teachers],
        rooms=[LookupItem(id=r.id, code=r.code, name=r.name) for r in rooms],
    )


# ---------- Kiểm tra trước, tạo lượt xếp ----------


class RunIn(BaseModel):
    set_id: int
    levels: list[LevelName] = Field(min_length=1)
    apply_date: date
    source_group_id: int | None = None  # xếp lại một phần trên bản nháp này
    time_limit: int | None = Field(None, ge=10)
    variants: int = Field(3, ge=1, le=3)


class IssueOut(BaseModel):
    severity: str
    message: str
    suggestion: str
    constraint_ids: list[int]


class PrecheckOut(BaseModel):
    issues: list[IssueOut]
    summary: dict[str, Any]
    can_run: bool


class SolverDefaults(BaseModel):
    time_limit: int
    max_time_limit: int
    levels: list[str]


def _load_set(db: Session, year: SchoolYear, set_id: int) -> ConstraintSet:
    cset = db.get(ConstraintSet, set_id)
    if cset is None or cset.school_year_id != year.id:
        raise not_found("Không tìm thấy bộ điều kiện.")
    return cset


def _prepare(db: Session, principal: Principal, year: SchoolYear, body: RunIn):
    _check_levels(principal, body.levels)
    cset = _load_set(db, year, body.set_id)
    if body.source_group_id is not None:
        source = group_timetables(db, year, body.source_group_id)
        if source and not {t.school_level for t in source} <= set(principal.managed_levels):
            raise forbidden("Bản nháp này có cấp bạn không phụ trách.")
    return prepare(db, year, cset, body.levels, body.apply_date, body.source_group_id)


@router.get("/solver/defaults", response_model=SolverDefaults)
def solver_defaults(principal: Principal = CanSolve) -> SolverDefaults:
    settings = get_settings()
    return SolverDefaults(
        time_limit=settings.solver_time_limit,
        max_time_limit=settings.solver_max_time_limit,
        levels=sorted(principal.managed_levels),
    )


@router.post("/school-years/{school_year_id}/solver/precheck", response_model=PrecheckOut)
def precheck(
    body: RunIn,
    principal: Principal = CanSolve,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> PrecheckOut:
    prepared = _prepare(db, principal, year, body)
    return PrecheckOut(
        issues=[IssueOut(**i.to_dict()) for i in prepared.issues],
        summary=prepared.summary(),
        can_run=not prepared.has_errors,
    )


# ---------- Lượt xếp ----------


class VariantBrief(BaseModel):
    number: int
    score: float
    optimal: bool
    hard_ok: bool
    soft: list[dict[str, Any]]  # % từng điều kiện ưu tiên (không kèm vi phạm)
    draft_group_id: int | None


class RunOut(BaseModel):
    id: int
    school_year_id: int
    constraint_set_id: int | None
    constraint_set_name: str
    levels: list[str]
    apply_date: date
    mode: str
    source_group_id: int | None
    options: dict[str, Any]
    status: str
    status_label: str
    finished: bool
    progress: dict[str, Any]
    cancel_requested: bool
    precheck: list[dict[str, Any]]
    result: dict[str, Any]
    error: str | None
    created_by_name: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    variants: list[VariantBrief]
    can_manage: bool


def _variant_brief(v: SolverRunVariant) -> VariantBrief:
    hard_ok = all(r["violated"] == 0 for r in v.report if r["strength"] == "required")
    soft = [
        {k: r[k] for k in ("constraint_id", "text", "strength", "weight", "percent", "total")}
        | {"violated": r["violated"]}
        for r in v.report
        if r["strength"] != "required" and r["total"] > 0
    ]
    return VariantBrief(
        number=v.number,
        score=v.score,
        optimal=v.optimal,
        hard_ok=hard_ok,
        soft=soft,
        draft_group_id=v.draft_group_id,
    )


def _run_out(db: Session, principal: Principal, run: SolverRun, *, full: bool = True) -> RunOut:
    creator = db.get(User, run.created_by) if run.created_by else None
    return RunOut(
        id=run.id,
        school_year_id=run.school_year_id,
        constraint_set_id=run.constraint_set_id,
        constraint_set_name=run.constraint_set_name,
        levels=run.levels,
        apply_date=run.apply_date,
        mode=run.mode,
        source_group_id=run.source_group_id,
        options=run.options or {},
        status=run.status,
        status_label=SOLVER_RUN_STATUS_LABELS[SolverRunStatus(run.status)],
        finished=run.status in FINISHED_RUN_STATUSES,
        progress=run.progress or {},
        cancel_requested=run.cancel_requested,
        precheck=run.precheck if full else [],
        result=(run.result or {}) if full else {},
        error=run.error,
        created_by_name=creator.full_name if creator else None,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        variants=[_variant_brief(v) for v in run.variants] if full else [],
        can_manage=set(run.levels) <= set(principal.managed_levels),
    )


def _get_run(db: Session, principal: Principal, run_id: int) -> SolverRun:
    run = db.get(SolverRun, run_id)
    if run is None or not _can_view(principal, run.levels):
        raise not_found("Không tìm thấy lượt xếp.")
    return run


@router.post(
    "/school-years/{school_year_id}/solver-runs",
    response_model=RunOut,
    status_code=status.HTTP_201_CREATED,
)
def start_run(
    body: RunIn,
    request: Request,
    principal: Principal = CanSolve,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> RunOut:
    settings = get_settings()
    time_limit = body.time_limit or settings.solver_time_limit
    if time_limit > settings.solver_max_time_limit:
        raise bad_request(f"Giới hạn thời gian tối đa {settings.solver_max_time_limit} giây.")
    prepared = _prepare(db, principal, year, body)
    if prepared.has_errors:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "Kiểm tra trước còn lỗi: sửa các lỗi được báo rồi chạy lại.",
            "precheck_failed",
            {"issues": [i.to_dict() for i in prepared.issues]},
        )
    busy = db.scalar(
        select(func.count())
        .select_from(SolverRun)
        .where(
            SolverRun.school_year_id == year.id,
            SolverRun.status.in_([SolverRunStatus.QUEUED, SolverRunStatus.RUNNING]),
            SolverRun.created_by == principal.user.id,
        )
    )
    if busy:
        raise conflict("Bạn đang có một lượt xếp chưa xong. Đợi xong hoặc bấm Dừng trước.")
    run = create_run(
        db,
        prepared,
        time_limit=time_limit,
        variants=body.variants,
        actor_id=principal.user.id,
        request=request,
    )
    db.commit()
    return _run_out(db, principal, run)


@router.get("/school-years/{school_year_id}/solver-runs", response_model=list[RunOut])
def list_runs(
    principal: Principal = CanSolve,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[RunOut]:
    runs = db.scalars(
        select(SolverRun)
        .where(SolverRun.school_year_id == year.id)
        .order_by(SolverRun.id.desc())
        .limit(30)
    ).all()
    return [_run_out(db, principal, r, full=False) for r in runs if _can_view(principal, r.levels)]


@router.get("/solver-runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, principal: Principal = CanSolve, db: Session = Depends(get_db)) -> RunOut:
    return _run_out(db, principal, _get_run(db, principal, run_id))


@router.post("/solver-runs/{run_id}/cancel", response_model=RunOut)
def cancel_run(
    run_id: int,
    request: Request,
    principal: Principal = CanSolve,
    db: Session = Depends(get_db),
) -> RunOut:
    run = _get_run(db, principal, run_id)
    _check_levels(principal, run.levels)
    if run.status in FINISHED_RUN_STATUSES:
        raise conflict("Lượt xếp đã kết thúc.")
    run.cancel_requested = True
    if run.status == SolverRunStatus.QUEUED:
        run.status = SolverRunStatus.STOPPED
        run.progress = {"fraction": 1, "message": "Đã dừng trước khi chạy"}
        run.finished_at = datetime.now(UTC)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="cancel",
        entity_type="solver_run",
        entity_id=run.id,
        request=request,
    )
    db.commit()
    db.refresh(run)
    return _run_out(db, principal, run)


class VariantOut(BaseModel):
    run_id: int
    number: int
    score: float
    optimal: bool
    report: list[dict[str, Any]]
    entries: list[dict[str, Any]]
    draft_group_id: int | None
    lookup: Lookup


def _get_variant(db: Session, run: SolverRun, number: int) -> SolverRunVariant:
    variant = db.scalar(
        select(SolverRunVariant).where(
            SolverRunVariant.run_id == run.id, SolverRunVariant.number == number
        )
    )
    if variant is None:
        raise not_found("Không tìm thấy phương án.")
    return variant


@router.get("/solver-runs/{run_id}/variants/{number}", response_model=VariantOut)
def get_variant(
    run_id: int, number: int, principal: Principal = CanSolve, db: Session = Depends(get_db)
) -> VariantOut:
    run = _get_run(db, principal, run_id)
    variant = _get_variant(db, run, number)
    return VariantOut(
        run_id=run.id,
        number=variant.number,
        score=variant.score,
        optimal=variant.optimal,
        report=variant.report,
        entries=variant.entries,
        draft_group_id=variant.draft_group_id,
        lookup=_lookup(db, run.school_year_id, run.levels),
    )


class DraftCreated(BaseModel):
    group_id: int


@router.post(
    "/solver-runs/{run_id}/variants/{number}/draft",
    response_model=DraftCreated,
    status_code=status.HTTP_201_CREATED,
)
def make_draft(
    run_id: int,
    number: int,
    request: Request,
    principal: Principal = CanSolve,
    db: Session = Depends(get_db),
) -> DraftCreated:
    run = _get_run(db, principal, run_id)
    _check_levels(principal, run.levels)
    variant = _get_variant(db, run, number)
    if not _variant_brief(variant).hard_ok:
        raise conflict("Phương án còn vi phạm điều kiện bắt buộc, không tạo bản nháp.")
    group_id = create_draft(db, run, variant, principal.user.id, request)
    db.commit()
    return DraftCreated(group_id=group_id)


# ---------- Bản nháp ----------


class TimetableBriefOut(BaseModel):
    id: int
    code: str
    school_level: str
    status: str
    status_label: str
    effective_from: date
    note: str | None


class GroupBrief(BaseModel):
    group_id: int
    timetables: list[TimetableBriefOut]
    source_run_id: int | None
    created_at: datetime
    entries: int
    locked: int


class EntryOut(BaseModel):
    id: int
    timetable_id: int
    class_id: int
    day: int
    period_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    is_locked: bool


class GroupOut(GroupBrief):
    entries_list: list[EntryOut]
    lookup: Lookup
    can_edit: bool


def _brief(t: BaseTimetable) -> TimetableBriefOut:
    return TimetableBriefOut(
        id=t.id,
        code=t.code,
        school_level=t.school_level,
        status=t.status,
        status_label=TIMETABLE_STATUS_LABELS[TimetableStatus(t.status)],
        effective_from=t.effective_from,
        note=t.note,
    )


def _group(
    db: Session, principal: Principal, group_id: int
) -> tuple[SchoolYear, list[BaseTimetable]]:
    first = db.get(BaseTimetable, group_id)
    if first is None or first.group_id != group_id:
        raise not_found("Không tìm thấy bản nháp.")
    year = db.get(SchoolYear, first.school_year_id)
    assert year is not None
    timetables = group_timetables(db, year, group_id)
    if not _can_view(principal, {t.school_level for t in timetables}):
        raise not_found("Không tìm thấy bản nháp.")
    return year, timetables


def _entries(db: Session, timetables: list[BaseTimetable]) -> list[BaseTimetableEntry]:
    return list(
        db.scalars(
            select(BaseTimetableEntry)
            .where(BaseTimetableEntry.timetable_id.in_([t.id for t in timetables]))
            .order_by(BaseTimetableEntry.id)
        )
    )


@router.get("/school-years/{school_year_id}/timetable-groups", response_model=list[GroupBrief])
def list_groups(
    principal: Principal = CanSolve,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[GroupBrief]:
    timetables = db.scalars(
        select(BaseTimetable)
        .where(
            BaseTimetable.school_year_id == year.id,
            BaseTimetable.group_id.is_not(None),
            BaseTimetable.status == TimetableStatus.DRAFT,
        )
        .order_by(BaseTimetable.group_id.desc(), BaseTimetable.school_level)
    ).all()
    groups: dict[int, list[BaseTimetable]] = {}
    for t in timetables:
        assert t.group_id is not None
        groups.setdefault(t.group_id, []).append(t)
    result = []
    for group_id, items in groups.items():
        if not _can_view(principal, {t.school_level for t in items}):
            continue
        counts = db.execute(
            select(func.count(), func.count().filter(BaseTimetableEntry.is_locked)).where(
                BaseTimetableEntry.timetable_id.in_([t.id for t in items])
            )
        ).one()
        result.append(
            GroupBrief(
                group_id=group_id,
                timetables=[_brief(t) for t in items],
                source_run_id=items[0].source_run_id,
                created_at=items[0].created_at,
                entries=counts[0],
                locked=counts[1],
            )
        )
    return result


@router.get("/timetable-groups/{group_id}", response_model=GroupOut)
def get_group(
    group_id: int, principal: Principal = CanSolve, db: Session = Depends(get_db)
) -> GroupOut:
    year, timetables = _group(db, principal, group_id)
    entries = _entries(db, timetables)
    levels = {t.school_level for t in timetables}
    return GroupOut(
        group_id=group_id,
        timetables=[_brief(t) for t in timetables],
        source_run_id=timetables[0].source_run_id,
        created_at=timetables[0].created_at,
        entries=len(entries),
        locked=sum(1 for e in entries if e.is_locked),
        entries_list=[
            EntryOut(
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
            for e in entries
        ],
        lookup=_lookup(db, year.id, levels),
        can_edit=levels <= set(principal.managed_levels)
        and all(t.status == TimetableStatus.DRAFT for t in timetables),
    )


class LocksIn(BaseModel):
    entry_ids: list[int] = Field(min_length=1, max_length=2000)
    locked: bool


class LocksOut(BaseModel):
    changed: int
    locked: int


@router.post("/timetable-groups/{group_id}/locks", response_model=LocksOut)
def set_locks(
    group_id: int,
    body: LocksIn,
    request: Request,
    principal: Principal = CanSolve,
    db: Session = Depends(get_db),
) -> LocksOut:
    _, timetables = _group(db, principal, group_id)
    _check_levels(principal, {t.school_level for t in timetables})
    if any(t.status != TimetableStatus.DRAFT for t in timetables):
        raise conflict("Chỉ khóa/mở ô trên bản nháp.")
    entries = {e.id: e for e in _entries(db, timetables)}
    unknown = [i for i in body.entry_ids if i not in entries]
    if unknown:
        raise bad_request("Có ô không thuộc bản nháp này.")
    changed = [entries[i] for i in set(body.entry_ids) if entries[i].is_locked != body.locked]
    for e in changed:
        e.is_locked = body.locked
    if changed:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="lock" if body.locked else "unlock",
            entity_type="base_timetable",
            entity_id=group_id,
            after={
                "cells": [
                    {"class_id": e.class_id, "day": e.day_of_week, "period_id": e.period_id}
                    for e in changed[:200]
                ],
                "count": len(changed),
            },
            request=request,
        )
    db.commit()
    return LocksOut(changed=len(changed), locked=sum(1 for e in entries.values() if e.is_locked))


@router.delete("/timetable-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int,
    request: Request,
    principal: Principal = CanSolve,
    db: Session = Depends(get_db),
) -> None:
    _, timetables = _group(db, principal, group_id)
    _check_levels(principal, {t.school_level for t in timetables})
    if any(t.status != TimetableStatus.DRAFT for t in timetables):
        raise conflict("Chỉ xóa được bản nháp.")
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="base_timetable",
        entity_id=group_id,
        before={"codes": [t.code for t in timetables]},
        request=request,
    )
    for variant in db.scalars(
        select(SolverRunVariant).where(SolverRunVariant.draft_group_id == group_id)
    ):
        variant.draft_group_id = None
    for t in timetables:
        db.delete(t)
    db.commit()
