"""Xếp TKB tự động: dựng bài toán từ CSDL, chọn điều kiện, kiểm tra trước, chạy bộ xếp,
lưu phương án và tạo bản nháp TKB gốc từ một phương án.

Bộ xếp (app/solver) không biết gì về CSDL; module này chuyển dữ liệu qua lại.
- Điều kiện dùng: đã duyệt, đang bật, còn hiệu lực tại ngày dự kiến áp dụng. Lịch bận theo
  ngày cụ thể (công tác ngày 10/12…) chỉ ảnh hưởng TKB tuần, không dùng cho TKB gốc.
- Xếp một cấp: TKB cấp kia (bản nháp nguồn nếu có, nếu không là TKB đang ban hành) giữ nguyên,
  chỉ chiếm giờ GV và phòng dùng chung.
- Xếp lại một phần: các ô đã khóa của bản nháp nguồn giữ nguyên, các ô còn lại dùng làm gợi ý.
"""

import threading
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from fastapi import Request
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.core.errors import bad_request, conflict
from app.models.catalog import CurriculumPlan, SchoolClass, TeachingAssignment
from app.models.constraints import Constraint, ConstraintSet, TeacherAvailability
from app.models.enums import (
    ApprovalStatus,
    ConstraintSource,
    Recurrence,
    SolverRunStatus,
    TimetableStatus,
)
from app.models.school_year import SchoolYear
from app.models.solver import SolverRun, SolverRunVariant
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.workflow import TimetableStatusHistory
from app.services.constraints import describe, sync_constraint_types, validity_range
from app.services.year_index import YearIndex
from app.solver.constraints import ConstraintSpec, get_plugin
from app.solver.engine import SolveOptions, SolveResult, solve
from app.solver.evaluate import Evaluation
from app.solver.precheck import Issue, run_precheck
from app.solver.problem import (
    LEVEL_SHORT,
    ClassInfo,
    Lesson,
    Locked,
    Placed,
    Problem,
    RoomInfo,
    Slot,
    SubjectInfo,
    TeacherInfo,
)
from app.solver.spec import Scope, TimeSpec, clock_minutes

DAYS = (1, 2, 3, 4, 5, 6)
REPORT_VIOLATIONS = 200


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- Dựng bài toán ----------


@dataclass
class Built:
    problem: Problem
    slot_of: dict[tuple[int, int], int]  # (thứ, tiết) -> ô
    issues: list[Issue] = field(default_factory=list)


def _minutes(value: Any) -> int:
    return clock_minutes(value.strftime("%H:%M"))


def group_timetables(db: Session, year: SchoolYear, group_id: int) -> list[BaseTimetable]:
    return list(
        db.scalars(
            select(BaseTimetable)
            .where(BaseTimetable.school_year_id == year.id, BaseTimetable.group_id == group_id)
            .order_by(BaseTimetable.school_level)
        )
    )


def _published(db: Session, year: SchoolYear, level: str) -> BaseTimetable | None:
    return db.scalar(
        select(BaseTimetable).where(
            BaseTimetable.school_year_id == year.id,
            BaseTimetable.school_level == level,
            BaseTimetable.status == TimetableStatus.PUBLISHED,
        )
    )


def build_problem(
    db: Session,
    year: SchoolYear,
    levels: Sequence[str],
    source: Sequence[BaseTimetable] = (),
) -> Built:
    index = YearIndex.load(db, year)
    run_levels = frozenset(levels)
    issues: list[Issue] = []

    slots: list[Slot] = []
    slot_of: dict[tuple[int, int], int] = {}
    for period in sorted(index.periods, key=lambda p: (p.school_level, p.start_time)):
        for day in DAYS:
            slot = Slot(
                id=len(slots),
                level=period.school_level,
                day=day,
                session=period.session,
                number=period.period_number,
                start=_minutes(period.start_time),
                end=_minutes(period.end_time),
                period_id=period.id,
            )
            slots.append(slot)
            slot_of[(day, period.id)] = slot.id

    rooms_by_type: dict[str, list[int]] = defaultdict(list)
    for room in index.rooms.values():
        rooms_by_type[room.room_type].append(room.id)

    assignments = db.scalars(
        select(TeachingAssignment)
        .where(TeachingAssignment.school_year_id == year.id)
        .order_by(TeachingAssignment.id)
    ).all()
    lessons: list[Lesson] = []
    missing_rooms: set[str] = set()
    for a in assignments:
        school_class = index.classes.get(a.class_id)
        subject = index.subjects.get(a.subject_id)
        if school_class is None or subject is None or school_class.school_level not in run_levels:
            continue
        if subject.required_room_type:
            rooms = tuple(sorted(rooms_by_type.get(subject.required_room_type, [])))
            if not rooms:
                missing_rooms.add(subject.name)
        else:
            rooms = (school_class.default_room_id,) if school_class.default_room_id else ()
        lessons.append(
            Lesson(
                id=len(lessons),
                class_id=a.class_id,
                subject_id=a.subject_id,
                teacher_id=a.teacher_id,
                count=a.periods_per_week,
                rooms=rooms,
                part_name=a.part_name,
            )
        )
    if missing_rooms:
        issues.append(
            Issue(
                "warning",
                f"Chưa có phòng đúng loại cho môn {', '.join(sorted(missing_rooms))}: "
                "các tiết này được xếp mà không gán phòng.",
                "Thêm phòng trong Danh mục → Phòng hoặc bỏ loại phòng cần của môn.",
            )
        )

    plans = db.scalars(select(CurriculumPlan).where(CurriculumPlan.school_year_id == year.id)).all()
    plan_periods: dict[tuple[int, int], int] = {}
    plan_doubles: dict[tuple[int, int], int] = {}
    by_grade = defaultdict(list)
    for plan in plans:
        by_grade[plan.grade].append(plan)
    for class_id, school_class in index.classes.items():
        if school_class.school_level not in run_levels:
            continue
        for plan in by_grade.get(school_class.grade, []):
            plan_periods[(class_id, plan.subject_id)] = plan.periods_per_week
            if plan.double_periods:
                plan_doubles[(class_id, plan.subject_id)] = plan.double_periods

    problem = Problem(
        slots=slots,
        classes={
            i: ClassInfo(i, c.code, c.school_level, c.grade, c.homeroom_teacher_id)
            for i, c in index.classes.items()
        },
        teachers={
            i: TeacherInfo(i, t.code, t.full_name, t.department_id)
            for i, t in index.teachers.items()
        },
        subjects={i: SubjectInfo(i, s.code, s.name) for i, s in index.subjects.items()},
        rooms={i: RoomInfo(i, r.code, r.name, r.room_type) for i, r in index.rooms.items()},
        lessons=lessons,
        levels=run_levels,
        plan_periods=plan_periods,
        plan_doubles=plan_doubles,
        names=index.names(),
    )

    # TKB cấp không xếp lần này: giữ nguyên làm nền
    source_by_level = {t.school_level: t for t in source}
    for level in sorted({p.school_level for p in index.periods} - run_levels):
        timetable = source_by_level.get(level) or _published(db, year, level)
        if timetable is None:
            continue
        for e in _entries(db, timetable.id):
            slot_id = slot_of.get((e.day_of_week, e.period_id))
            if slot_id is not None:
                problem.background.append(
                    Placed(e.class_id, e.subject_id, e.teacher_id, e.room_id, slot_id, fixed=True)
                )

    # Bản nháp nguồn của các cấp đang xếp: ô khóa giữ nguyên, ô khác làm gợi ý
    locked_count: dict[int, int] = defaultdict(int)
    for timetable in source:
        if timetable.school_level not in run_levels:
            continue
        for e in _entries(db, timetable.id):
            slot_id = slot_of.get((e.day_of_week, e.period_id))
            lesson = problem.lessons_by_key.get((e.class_id, e.subject_id, e.teacher_id))
            if slot_id is None:
                continue
            if lesson is None:
                if e.is_locked:
                    problem.background.append(
                        Placed(
                            e.class_id, e.subject_id, e.teacher_id, e.room_id, slot_id, fixed=True
                        )
                    )
                    issues.append(
                        Issue(
                            "warning",
                            f"Ô đã khóa {problem.class_text(e.class_id)} "
                            f"{problem.subject_text(e.subject_id)} "
                            f"({problem.slot_text(slot_id)}) không còn trong phân công: giữ "
                            "nguyên nhưng không tính vào số tiết.",
                        )
                    )
                continue
            if e.is_locked:
                room = e.room_id if e.room_id in lesson.rooms else None
                problem.locked.append(Locked(lesson.id, slot_id, room))
                locked_count[lesson.id] += 1
            else:
                problem.hints.append((lesson.id, slot_id))
    for lesson_id, n in locked_count.items():
        lesson = problem.lesson[lesson_id]
        if n > lesson.count:
            issues.append(
                Issue(
                    "error",
                    f"{problem.lesson_text(lesson)}: khóa {n} ô nhưng chỉ được phân công "
                    f"{lesson.count} tiết/tuần.",
                    "Mở khóa bớt các ô của môn này.",
                )
            )
    return Built(problem, slot_of, issues)


def _entries(db: Session, timetable_id: int) -> Sequence[BaseTimetableEntry]:
    return db.scalars(
        select(BaseTimetableEntry).where(BaseTimetableEntry.timetable_id == timetable_id)
    ).all()


# ---------- Điều kiện ----------


def select_constraints(
    db: Session, year: SchoolYear, cset: ConstraintSet, apply_date: date
) -> list[Constraint]:
    """Điều kiện dùng cho TKB gốc áp dụng từ `apply_date`."""
    sync_constraint_types(db)
    rows = db.scalars(
        select(Constraint)
        .where(
            Constraint.set_id == cset.id,
            Constraint.is_enabled.is_(True),
            Constraint.approval_status == ApprovalStatus.APPROVED,
        )
        .order_by(Constraint.sort_order, Constraint.id)
    ).all()
    dated = set(
        db.scalars(
            select(TeacherAvailability.id).where(
                TeacherAvailability.school_year_id == year.id,
                TeacherAvailability.recurrence == Recurrence.DATED,
            )
        )
    )
    result = []
    for c in rows:
        if c.source == ConstraintSource.AVAILABILITY and c.availability_id in dated:
            continue
        start, end = validity_range(year, c)
        if start <= apply_date <= end:
            result.append(c)
    return result


def snapshot(constraints: Sequence[Constraint], index: YearIndex) -> list[dict[str, Any]]:
    names = index.names()
    return [
        {
            "id": c.id,
            "type_code": c.type_code,
            "scope": c.scope or {},
            "time": c.time or {},
            "params": c.params or {},
            "strength": c.strength,
            "weight": c.weight,
            "locked": c.is_locked,
            "source": c.source,
            "text": describe(c, names),
        }
        for c in constraints
    ]


def specs_from_snapshot(items: Sequence[dict[str, Any]]) -> tuple[list[ConstraintSpec], list[str]]:
    specs: list[ConstraintSpec] = []
    skipped: list[str] = []
    for item in items:
        plugin = get_plugin(item["type_code"])
        if plugin is None:
            skipped.append(item.get("text") or item["type_code"])
            continue
        try:
            specs.append(
                ConstraintSpec(
                    type_code=item["type_code"],
                    scope=Scope.model_validate(item.get("scope") or {}),
                    time=TimeSpec.model_validate(item.get("time") or {}),
                    params=plugin.parse_params(item.get("params")),
                    strength=item["strength"],
                    weight=item.get("weight") or 0,
                    id=item.get("id"),
                    locked=bool(item.get("locked")),
                )
            )
        except ValidationError:
            skipped.append(item.get("text") or item["type_code"])
    return specs, skipped


# ---------- Chuẩn bị một lượt xếp ----------


@dataclass
class Prepared:
    year: SchoolYear
    cset: ConstraintSet
    levels: list[str]
    apply_date: date
    source: list[BaseTimetable]
    built: Built
    snapshot: list[dict[str, Any]]
    specs: list[ConstraintSpec]
    issues: list[Issue]

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)

    def summary(self) -> dict[str, Any]:
        p = self.built.problem
        return {
            "lessons": sum(x.count for x in p.lessons),
            "classes": len({x.class_id for x in p.lessons}),
            "teachers": len({x.teacher_id for x in p.lessons}),
            "constraints": len(self.specs),
            "required": sum(1 for s in self.specs if s.is_required),
            "locked_cells": len(p.locked),
            "background": len(p.background),
        }


def prepare(
    db: Session,
    year: SchoolYear,
    cset: ConstraintSet,
    levels: Sequence[str],
    apply_date: date,
    source_group_id: int | None = None,
) -> Prepared:
    levels = sorted(set(levels))
    if not levels:
        raise bad_request("Chọn ít nhất một cấp để xếp.")
    if cset.school_year_id != year.id:
        raise bad_request("Bộ điều kiện không thuộc năm học này.")
    if cset.school_level and set(levels) != {cset.school_level}:
        raise bad_request(
            f"Bộ điều kiện này dành cho cấp {LEVEL_SHORT.get(cset.school_level, '')}; "
            "chọn đúng cấp hoặc dùng bộ cả hai cấp."
        )
    if not (year.start_date <= apply_date <= year.end_date):
        raise bad_request("Ngày áp dụng phải nằm trong năm học.")
    source: list[BaseTimetable] = []
    if source_group_id is not None:
        source = group_timetables(db, year, source_group_id)
        if not source:
            raise bad_request("Không tìm thấy bản nháp để xếp lại.")
        if any(t.status != TimetableStatus.DRAFT for t in source):
            raise conflict("Chỉ xếp lại một phần trên bản nháp.")
    built = build_problem(db, year, levels, source)
    index = YearIndex.load(db, year)
    constraints = select_constraints(db, year, cset, apply_date)
    snap = snapshot(constraints, index)
    specs, skipped = specs_from_snapshot(snap)
    issues = list(built.issues)
    for text in skipped:
        issues.append(
            Issue(
                "warning", f"Bỏ qua điều kiện không đọc được: {text}", "Sửa hoặc xóa điều kiện này."
            )
        )
    issues += run_precheck(built.problem, specs)
    issues.sort(key=lambda i: 0 if i.severity == "error" else 1)
    return Prepared(year, cset, levels, apply_date, source, built, snap, specs, issues)


def create_run(
    db: Session,
    prepared: Prepared,
    *,
    time_limit: int,
    variants: int,
    actor_id: int,
    request: Request | None = None,
) -> SolverRun:
    if prepared.has_errors:
        raise conflict(
            "Kiểm tra trước còn lỗi: sửa các lỗi được báo rồi chạy lại.", "precheck_failed"
        )
    source_group = prepared.source[0].group_id if prepared.source else None
    run = SolverRun(
        school_year_id=prepared.year.id,
        constraint_set_id=prepared.cset.id,
        constraint_set_name=prepared.cset.name,
        levels=prepared.levels,
        apply_date=prepared.apply_date,
        mode="partial" if source_group else "full",
        source_group_id=source_group,
        options={"time_limit": time_limit, "variants": variants},
        status=SolverRunStatus.QUEUED,
        progress={"fraction": 0, "message": "Đang chờ bộ xếp nhận việc"},
        constraints_snapshot=prepared.snapshot,
        precheck=[i.to_dict() for i in prepared.issues],
        result={"summary": prepared.summary()},
        created_by=actor_id,
    )
    db.add(run)
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="create",
        entity_type="solver_run",
        entity_id=run.id,
        after={
            "constraint_set": prepared.cset.name,
            "levels": prepared.levels,
            "apply_date": prepared.apply_date.isoformat(),
            "mode": run.mode,
            "source_group_id": source_group,
            "options": run.options,
            "constraints": len(prepared.snapshot),
        },
        request=request,
    )
    return run


# ---------- Chạy (trong worker) ----------


class LiveChannel:
    """Ghi tiến độ và đọc lệnh dừng bằng phiên CSDL riêng (worker), không chặn luồng xếp."""

    def __init__(self, engine: Engine, interval: float = 1.0) -> None:
        self.engine = engine
        self.interval = interval

    def write(self, run_id: int, progress: dict[str, Any]) -> None:
        with Session(self.engine) as s:
            s.execute(
                update(SolverRun)
                .where(SolverRun.id == run_id)
                .values(progress=progress, heartbeat_at=_now())
            )
            s.commit()

    def cancelled(self, run_id: int) -> bool:
        with Session(self.engine) as s:
            return bool(s.scalar(select(SolverRun.cancel_requested).where(SolverRun.id == run_id)))


class RunProgress:
    """Nhận tiến độ từ bộ xếp; ghi ra CSDL mỗi giây (nếu có kênh)."""

    def __init__(self, run_id: int, live: LiveChannel | None) -> None:
        self.run_id = run_id
        self.live = live
        self.state: dict[str, Any] = {"fraction": 0, "message": ""}
        self._lock = threading.Lock()
        self._last_write = 0.0
        self._last_check = 0.0
        self._cancel = False

    def report(self, fraction: float, message: str, data: dict[str, Any]) -> None:
        with self._lock:
            self.state = {"fraction": round(fraction, 3), "message": message, **data}
            state = dict(self.state)
        if self.live and time.monotonic() - self._last_write >= self.live.interval:
            self._last_write = time.monotonic()
            self.live.write(self.run_id, state)

    def should_stop(self) -> bool:
        if self._cancel:
            return True
        if self.live and time.monotonic() - self._last_check >= self.live.interval:
            self._last_check = time.monotonic()
            self._cancel = self.live.cancelled(self.run_id)
        return self._cancel


def report_items(
    problem: Problem, specs: Sequence[ConstraintSpec], snap: dict[int, dict], evaluations
) -> list[dict[str, Any]]:
    items = []
    for spec, ev in zip(specs, evaluations, strict=True):
        info = snap.get(spec.id or -1, {})
        items.append(
            {
                "constraint_id": spec.id,
                "type_code": spec.type_code,
                "text": info.get("text", spec.type_code),
                "strength": spec.strength,
                "weight": spec.weight,
                "locked": spec.locked,
                "total": ev.total,
                "violated": ev.violated,
                "percent": ev.percent,
                "violations": [v.to_dict(problem) for v in ev.violations[:REPORT_VIOLATIONS]],
            }
        )
    return items


def _entry_dicts(problem: Problem, placements: Sequence[Placed]) -> list[dict[str, Any]]:
    locked = {(problem.lesson[x.lesson_id].key, x.slot_id) for x in problem.locked}
    result = []
    for p in placements:
        if p.fixed:
            continue
        slot = problem.slot[p.slot_id]
        result.append(
            {
                "class_id": p.class_id,
                "subject_id": p.subject_id,
                "teacher_id": p.teacher_id,
                "room_id": p.room_id,
                "day": slot.day,
                "period_id": slot.period_id,
                "locked": (p.key, p.slot_id) in locked,
            }
        )
    result.sort(key=lambda e: (e["class_id"], e["day"], e["period_id"]))
    return result


def _diagnosis(
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    snap: dict[int, dict],
    items: Sequence[tuple[int, Evaluation]],
) -> list[dict[str, Any]]:
    result = []
    for index, ev in items:
        spec = specs[index]
        info = snap.get(spec.id or -1, {})
        result.append(
            {
                "constraint_id": spec.id,
                "text": info.get("text", spec.type_code),
                "locked": spec.locked,
                "violated": ev.violated,
                "violations": [v.to_dict(problem) for v in ev.violations[:20]],
            }
        )
    return result


STATUS_OF = {
    "ok": SolverRunStatus.SUCCEEDED,
    "infeasible": SolverRunStatus.INFEASIBLE,
    "no_solution": SolverRunStatus.NO_SOLUTION,
    "stopped": SolverRunStatus.STOPPED,
}


def execute_run(db: Session, run_id: int, live: LiveChannel | None = None) -> SolverRun:
    """Chạy một lượt xếp đã được nhận (trạng thái running hoặc queued)."""
    run = db.get(SolverRun, run_id)
    if run is None:
        raise ValueError(f"Không có lượt xếp {run_id}")
    if run.cancel_requested:
        run.status = SolverRunStatus.STOPPED
        run.finished_at = _now()
        run.progress = {"fraction": 1, "message": "Đã dừng trước khi chạy"}
        db.commit()
        return run
    run.status = SolverRunStatus.RUNNING
    run.started_at = run.started_at or _now()
    run.heartbeat_at = _now()
    db.commit()

    year = db.get(SchoolYear, run.school_year_id)
    assert year is not None
    source = group_timetables(db, year, run.source_group_id) if run.source_group_id else []
    built = build_problem(db, year, run.levels, source)
    specs, _ = specs_from_snapshot(run.constraints_snapshot)
    settings = get_settings()
    options = SolveOptions(
        time_limit=float(run.options.get("time_limit") or settings.solver_time_limit),
        variants=int(run.options.get("variants") or 3),
        workers=settings.solver_workers,
    )
    progress = RunProgress(run.id, live)
    result: SolveResult = solve(built.problem, specs, options, progress)
    save_result(db, run, built.problem, specs, result, progress.state)
    db.commit()
    return run


def save_result(
    db: Session,
    run: SolverRun,
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    result: SolveResult,
    state: dict[str, Any] | None = None,
) -> None:
    snap = {item["id"]: item for item in run.constraints_snapshot if item.get("id") is not None}
    run.variants.clear()
    db.flush()
    for variant in result.variants:
        run.variants.append(
            SolverRunVariant(
                number=variant.number,
                score=variant.score,
                objective=variant.objective,
                optimal=variant.optimal,
                report=report_items(problem, specs, snap, variant.evaluations),
                entries=_entry_dicts(problem, variant.placements),
            )
        )
    diagnosis = None
    if result.diagnosis is not None:
        diagnosis = {
            "found": result.diagnosis.found,
            "items": _diagnosis(problem, specs, snap, result.diagnosis.items),
        }
    run.result = {
        **(run.result or {}),
        "message": result.message,
        "stopped": result.stopped,
        "stats": result.stats,
        "diagnosis": diagnosis,
    }
    run.status = STATUS_OF[result.status]
    run.finished_at = _now()
    final = dict(state or {})
    final.update({"fraction": 1, "message": result.message or "Đã xong"})
    run.progress = final


def fail_run(db: Session, run_id: int, error: str) -> None:
    db.rollback()
    run = db.get(SolverRun, run_id)
    if run is None:
        return
    run.status = SolverRunStatus.FAILED
    run.error = error[:2000]
    run.finished_at = _now()
    run.progress = {**(run.progress or {}), "message": "Lỗi hệ thống khi xếp"}
    db.commit()


# ---------- Bản nháp từ phương án ----------


def create_draft(
    db: Session,
    run: SolverRun,
    variant: SolverRunVariant,
    actor_id: int,
    request: Request | None = None,
) -> int:
    if variant.draft_group_id is not None and db.scalar(
        select(BaseTimetable.id).where(BaseTimetable.group_id == variant.draft_group_id)
    ):
        raise conflict("Phương án này đã có bản nháp.", "draft_exists")
    classes = {
        c.id: c.school_level
        for c in db.scalars(
            select(SchoolClass).where(SchoolClass.school_year_id == run.school_year_id)
        )
    }
    seen: set[tuple[int, int, int]] = set()
    for e in variant.entries:
        key = (e["class_id"], e["day"], e["period_id"])
        if key in seen:
            raise conflict(
                "Phương án có lớp học hai tiết cùng lúc nên không tạo được bản nháp. "
                "Hãy bật điều kiện «Mỗi lớp không học hai tiết cùng lúc» rồi xếp lại.",
                "duplicate_cell",
            )
        seen.add(key)
    timetables: list[BaseTimetable] = []
    for level in run.levels:
        base = f"NHAP-{run.id}-{variant.number}-{LEVEL_SHORT.get(level, level)}"
        code = base
        suffix = 1
        while db.scalar(
            select(BaseTimetable.id).where(
                BaseTimetable.school_year_id == run.school_year_id, BaseTimetable.code == code
            )
        ):
            suffix += 1
            code = f"{base}-{suffix}"
        timetable = BaseTimetable(
            school_year_id=run.school_year_id,
            school_level=level,
            code=code,
            effective_from=run.apply_date,
            status=TimetableStatus.DRAFT,
            note=f"Bản nháp từ lượt xếp #{run.id}, phương án {variant.number}",
            created_by=actor_id,
            source_run_id=run.id,
            constraint_set_id=run.constraint_set_id,
        )
        db.add(timetable)
        timetables.append(timetable)
    db.flush()
    group_id = min(t.id for t in timetables)
    by_level = {t.school_level: t for t in timetables}
    count = 0
    for t in timetables:
        t.group_id = group_id
    db.add(
        TimetableStatusHistory(
            group_id=group_id,
            action="create",
            from_status=None,
            to_status=TimetableStatus.DRAFT.value,
            actor_id=actor_id,
            reason=f"Từ lượt xếp #{run.id}, phương án {variant.number}",
        )
    )
    for e in variant.entries:
        timetable = by_level.get(classes.get(e["class_id"], ""))
        if timetable is None:
            continue
        db.add(
            BaseTimetableEntry(
                timetable_id=timetable.id,
                class_id=e["class_id"],
                day_of_week=e["day"],
                period_id=e["period_id"],
                subject_id=e["subject_id"],
                teacher_id=e["teacher_id"],
                room_id=e["room_id"],
                is_locked=bool(e.get("locked")),
            )
        )
        count += 1
    variant.draft_group_id = group_id
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="create_draft",
        entity_type="base_timetable",
        entity_id=group_id,
        after={
            "codes": [t.code for t in timetables],
            "solver_run_id": run.id,
            "variant": variant.number,
            "entries": count,
            "effective_from": run.apply_date.isoformat(),
        },
        request=request,
    )
    return group_id
