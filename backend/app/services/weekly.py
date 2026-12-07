"""TKB tuần (weekly_timetable): TKB gốc áp dụng từng ngày + lịch bận đã duyệt + sự kiện + dạy bù.

Tạo TKB tuần (8h sáng thứ Sáu worker tự tạo cho tuần sau, hoặc PHT bấm "Tạo TKB tuần"):
  1. Chép TKB gốc áp dụng cho từng ngày (TKB mới có thể áp dụng từ giữa tuần).
  2. Lớp tham gia sự kiện: các tiết trong giờ sự kiện thành "Nghỉ – sự kiện".
  3. Đề nghị đổi giờ của GV đã được PHT duyệt cho tuần này: áp vào.
  4. Chấm cả tuần theo bộ điều kiện (kể cả lịch bận theo ngày của tuần đó). Tiết nào vi phạm
     điều kiện bắt buộc (vd GV đi công tác) thì thử đổi tiết trong tuần: chuyển sang ô trống hoặc
     đổi chỗ với một tiết khác của cùng lớp, sao cho không sinh vi phạm bắt buộc mới (ưu tiên cùng
     ngày, gần nhất). Không đổi được thì đánh dấu "Cần dạy thay" (GV vắng, chờ phân công).
Chỉ các tiết bị ảnh hưởng mới thay đổi. Không có điều kiện nào viết cứng ở đây: "bị ảnh hưởng"
và "đổi được" đều do các plugin điều kiện của bộ điều kiện quyết định.

PHT xem danh sách thay đổi so với TKB gốc, sửa nếu cần (kéo-thả, dạy thay, cho nghỉ, thêm tiết
dạy bù), bấm "Chốt" để công bố: GV nhận chuông. Sửa sau khi chốt thì GV liên quan nhận chuông ngay.
TKB gốc không bao giờ bị sửa ở đây.
"""

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.config import get_settings
from app.core.errors import bad_request, conflict, not_found
from app.models.catalog import Period, Room, SchoolClass, Teacher
from app.models.constraints import Constraint, ConstraintSet, SchoolEvent
from app.models.enums import (
    ApprovalStatus,
    TimetableStatus,
    WeeklySource,
    WeeklyStatus,
)
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.weekly import WeeklyTimetable, WeeklyTimetableEntry
from app.services.constraints import sync_constraint_types, validity_range
from app.services.notifications import notify, users_with_role
from app.services.solver_runs import build_problem, report_items, snapshot, specs_from_snapshot
from app.services.year_index import YearIndex
from app.solver.constraints import ConstraintSpec, get_plugin
from app.solver.evaluate import evaluate, score
from app.solver.precheck import compute_domains
from app.solver.problem import DAYS, LEVEL_SHORT, Placed, Problem
from app.solver.spec import TimeSpec
from app.solver.text import DAY_NAMES

log = logging.getLogger("tkb.weekly")

MAX_CANDIDATES = 16  # số phương án đổi tiết thử cho mỗi tiết bị ảnh hưởng

CHANGE_LABELS = {
    "none": "",
    "moved": "Đổi tiết",
    "substitute": "Dạy thay",
    "needs_substitute": "Cần dạy thay",
    "makeup": "Dạy bù",
    "cancelled": "Nghỉ",
}


# ---------- Tuần và ngày ----------


def today_local() -> date:
    return datetime.now(ZoneInfo(get_settings().app_tz)).date()


def week_start_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def default_week(today: date | None = None) -> date:
    """Tuần mặc định để xem: tuần hiện tại; Chủ nhật thì tuần sau."""
    today = today or today_local()
    if today.weekday() == 6:
        return week_start_of(today) + timedelta(days=7)
    return week_start_of(today)


def day_date(week_start: date, day: int) -> date:
    return week_start + timedelta(days=day - 1)


def fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def week_text(week_start: date) -> str:
    end = day_date(week_start, 6)
    return f"{week_start.strftime('%d/%m')} – {fmt(end)}"


def normalize_week(year: SchoolYear, value: date) -> date:
    """Ngày bất kỳ -> thứ Hai của tuần đó; tuần phải nằm (một phần) trong năm học."""
    week = week_start_of(value)
    if day_date(week, 6) < year.start_date or week > year.end_date:
        raise bad_request(f"Tuần {week_text(week)} không thuộc {year.name}.")
    return week


def level_text(level: str) -> str:
    return LEVEL_SHORT.get(level, level)


# ---------- TKB gốc áp dụng cho từng ngày ----------


def base_for_date(db: Session, year_id: int, level: str, d: date) -> BaseTimetable | None:
    """TKB gốc áp dụng vào ngày d: bản đã ban hành (kể cả đã hết hiệu lực do có bản mới) có ngày
    áp dụng ≤ d, lấy bản áp dụng muộn nhất (cùng ngày áp dụng thì bản ban hành sau)."""
    return db.scalar(
        select(BaseTimetable)
        .where(
            BaseTimetable.school_year_id == year_id,
            BaseTimetable.school_level == level,
            BaseTimetable.status.in_([TimetableStatus.PUBLISHED, TimetableStatus.EXPIRED]),
            BaseTimetable.effective_from <= d,
            BaseTimetable.published_at.is_not(None),
        )
        .order_by(
            BaseTimetable.effective_from.desc(),
            BaseTimetable.published_at.desc(),
            BaseTimetable.id.desc(),
        )
        .limit(1)
    )


def bases_for_week(
    db: Session, year: SchoolYear, level: str, week: date
) -> dict[int, BaseTimetable]:
    result: dict[int, BaseTimetable] = {}
    for day in DAYS:
        d = day_date(week, day)
        if not (year.start_date <= d <= year.end_date):
            continue
        base = base_for_date(db, year.id, level, d)
        if base is not None:
            result[day] = base
    return result


def get_weekly(db: Session, year_id: int, level: str, week: date) -> WeeklyTimetable | None:
    return db.scalar(
        select(WeeklyTimetable).where(
            WeeklyTimetable.school_year_id == year_id,
            WeeklyTimetable.school_level == level,
            WeeklyTimetable.week_start == week,
        )
    )


# ---------- Ô của tuần (trong bộ nhớ) ----------


@dataclass
class Cell:
    class_id: int
    day: int
    period_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    base_entry_id: int | None = None
    from_day: int | None = None
    from_period_id: int | None = None
    original_teacher_id: int | None = None
    is_cancelled: bool = False
    source: str = WeeklySource.BASE.value
    note: str | None = None
    swap_request_id: int | None = None
    id: int | None = None  # mã dòng weekly_timetable_entries (khi đã lưu)

    @property
    def slot(self) -> tuple[int, int, int]:
        return (self.class_id, self.day, self.period_id)

    @property
    def change(self) -> str:
        if self.is_cancelled:
            return "cancelled"
        if self.base_entry_id is None:
            return "makeup"
        if self.original_teacher_id is not None:
            return "needs_substitute" if self.teacher_id is None else "substitute"
        if self.from_day is not None:
            return "moved"
        return "none"

    def content(self) -> dict[str, Any]:
        return {
            "class_id": self.class_id,
            "day": self.day,
            "period_id": self.period_id,
            "subject_id": self.subject_id,
            "teacher_id": self.teacher_id,
            "room_id": self.room_id,
            "cancelled": self.is_cancelled,
        }


ROW_FIELDS = (
    "class_id",
    "subject_id",
    "teacher_id",
    "room_id",
    "base_entry_id",
    "from_day",
    "from_period_id",
    "original_teacher_id",
    "is_cancelled",
    "source",
    "note",
    "swap_request_id",
)


def cell_of(row: WeeklyTimetableEntry) -> Cell:
    return Cell(
        class_id=row.class_id,
        day=row.day_of_week,
        period_id=row.period_id,
        subject_id=row.subject_id,
        teacher_id=row.teacher_id,
        room_id=row.room_id,
        base_entry_id=row.base_entry_id,
        from_day=row.from_day,
        from_period_id=row.from_period_id,
        original_teacher_id=row.original_teacher_id,
        is_cancelled=row.is_cancelled,
        source=row.source,
        note=row.note,
        swap_request_id=row.swap_request_id,
        id=row.id,
    )


def weekly_rows(db: Session, weekly: WeeklyTimetable) -> list[WeeklyTimetableEntry]:
    return list(
        db.scalars(
            select(WeeklyTimetableEntry)
            .where(WeeklyTimetableEntry.weekly_id == weekly.id)
            .order_by(WeeklyTimetableEntry.id)
        )
    )


def cells_of(db: Session, weekly: WeeklyTimetable) -> list[Cell]:
    return [cell_of(r) for r in weekly_rows(db, weekly)]


def cells_from_bases(db: Session, bases: dict[int, BaseTimetable]) -> list[Cell]:
    by_timetable: dict[int, list[int]] = defaultdict(list)
    for day, base in bases.items():
        by_timetable[base.id].append(day)
    cells: list[Cell] = []
    for timetable_id, days in by_timetable.items():
        rows = db.scalars(
            select(BaseTimetableEntry).where(
                BaseTimetableEntry.timetable_id == timetable_id,
                BaseTimetableEntry.day_of_week.in_(days),
            )
        )
        for e in rows:
            cells.append(
                Cell(
                    class_id=e.class_id,
                    day=e.day_of_week,
                    period_id=e.period_id,
                    subject_id=e.subject_id,
                    teacher_id=e.teacher_id,
                    room_id=e.room_id,
                    base_entry_id=e.id,
                )
            )
    cells.sort(key=lambda c: (c.class_id, c.day, c.period_id))
    return cells


def active(cells: Iterable[Cell]) -> list[Cell]:
    return [c for c in cells if not c.is_cancelled]


def occupant(cells: Iterable[Cell], class_id: int, day: int, period_id: int) -> Cell | None:
    for c in cells:
        if not c.is_cancelled and c.slot == (class_id, day, period_id):
            return c
    return None


def relocate(c: Cell, day: int, period_id: int) -> None:
    """Chuyển tiết sang ô khác, nhớ ô gốc (về lại đúng ô gốc thì hết "đổi tiết")."""
    if c.base_entry_id is not None:
        origin = (c.from_day, c.from_period_id) if c.from_day is not None else (c.day, c.period_id)
        if (day, period_id) == origin:
            c.from_day = c.from_period_id = None
        else:
            c.from_day, c.from_period_id = origin
    c.day, c.period_id = day, period_id


def move_cell(cells: list[Cell], c: Cell, day: int, period_id: int) -> Cell | None:
    """Chuyển c sang (thứ, tiết) của cùng lớp; ô đích có tiết thì hai tiết đổi chỗ.
    Trả về tiết bị đổi chỗ (nếu có)."""
    other = occupant(cells, c.class_id, day, period_id)
    old = (c.day, c.period_id)
    relocate(c, day, period_id)
    if other is not None and other is not c:
        relocate(other, *old)
        return other
    return None


# ---------- Sự kiện ----------


def _in_event_scope(scope: dict[str, Any], school_class: SchoolClass) -> bool:
    levels = scope.get("levels") or []
    grades = scope.get("grades") or []
    class_ids = scope.get("class_ids") or []
    if not (levels or grades or class_ids):
        return False  # sự kiện chỉ có GV tham gia: lớp vẫn học bình thường
    if levels and school_class.school_level not in levels:
        return False
    if grades and school_class.grade not in grades:
        return False
    return not class_ids or school_class.id in class_ids


def _minutes(t: Any) -> int:
    return t.hour * 60 + t.minute


def apply_events(
    db: Session, year: SchoolYear, index: YearIndex, week: date, cells: list[Cell]
) -> int:
    """Lớp tham gia sự kiện: tiết trong giờ sự kiện thành "Nghỉ – sự kiện"."""
    end = day_date(week, 6)
    events = db.scalars(
        select(SchoolEvent).where(
            SchoolEvent.school_year_id == year.id,
            SchoolEvent.date_from <= end,
            SchoolEvent.date_to >= week,
        )
    ).all()
    periods = {p.id: p for p in index.periods}
    count = 0
    for event in events:
        time = TimeSpec.model_validate(event.time or {})
        for c in active(cells):
            if not (event.date_from <= day_date(week, c.day) <= event.date_to):
                continue
            school_class = index.classes.get(c.class_id)
            period = periods.get(c.period_id)
            if school_class is None or period is None:
                continue
            if not _in_event_scope(event.scope or {}, school_class):
                continue
            if not time.matches(
                c.day,
                period.session,
                period.period_number,
                _minutes(period.start_time),
                _minutes(period.end_time),
            ):
                continue
            c.is_cancelled = True
            c.source = WeeklySource.EVENT.value
            c.note = f"Sự kiện: {event.title}"[:300]
            count += 1
    return count


# ---------- Đề nghị đổi giờ (thao tác trên các ô) ----------


def op_text(index: YearIndex, op: dict[str, Any]) -> str:
    periods = {p.id: p for p in index.periods}
    school_class = index.classes.get(op["class_id"])
    subject = index.subjects.get(op["subject_id"])

    def where(day: int, period_id: int) -> str:
        p = periods.get(period_id)
        return f"{DAY_NAMES.get(day, day)} tiết {p.period_number if p else '?'}"

    return (
        f"{school_class.code if school_class else '?'} {subject.name if subject else '?'}: "
        f"{where(op['day'], op['period_id'])} → {where(op['to_day'], op['to_period_id'])}"
    )


def apply_op(
    cells: list[Cell],
    op: dict[str, Any],
    *,
    source: str = WeeklySource.SWAP_REQUEST.value,
    swap_request_id: int | None = None,
) -> str | None:
    """Áp một lần đổi của đề nghị đổi giờ. Trả về lý do nếu không áp được (tiết đã đổi chỗ)."""
    src = occupant(cells, op["class_id"], op["day"], op["period_id"])
    if src is None or src.subject_id != op["subject_id"] or src.teacher_id != op["teacher_id"]:
        return "tiết này không còn ở ô cũ (TKB tuần đã thay đổi sau khi GV đề nghị)"
    other = move_cell(cells, src, op["to_day"], op["to_period_id"])
    for c in (src, other):
        if c is None:
            continue
        c.source = source
        c.swap_request_id = swap_request_id
        c.note = "Đổi giờ theo đề nghị của GV" if c.change == "moved" else c.note
    return None


# ---------- Chấm theo bộ điều kiện ----------


@dataclass
class WeekContext:
    problem: Problem
    slot_of: dict[tuple[int, int], int]
    specs: list[ConstraintSpec]
    required: list[ConstraintSpec]
    snap_by_id: dict[int, dict[str, Any]]
    skipped: list[str]
    domains: dict[int, set[int]]
    cset: ConstraintSet


@dataclass
class WeekCheck:
    constraint_set_id: int
    constraint_set_name: str
    report: list[dict[str, Any]]
    hard_violations: int
    soft_violations: int
    score: float
    skipped: list[str]
    hard_cells: set[tuple[int, int, int]] = field(default_factory=set)
    hard_keys: set[str] = field(default_factory=set)

    @property
    def hard_ok(self) -> bool:
        return self.hard_violations == 0


def resolve_constraint_set(
    db: Session, year: SchoolYear, level: str, bases: dict[int, BaseTimetable]
) -> ConstraintSet | None:
    """Bộ điều kiện cho tuần: bộ của TKB gốc đang áp dụng; không có thì bộ mẫu của năm học."""
    for base in bases.values():
        if base.constraint_set_id is not None:
            cset = db.get(ConstraintSet, base.constraint_set_id)
            if cset is not None and cset.school_year_id == year.id:
                return cset
    return db.scalar(
        select(ConstraintSet)
        .where(
            ConstraintSet.school_year_id == year.id,
            ConstraintSet.is_template.is_(True),
            (ConstraintSet.school_level.is_(None)) | (ConstraintSet.school_level == level),
        )
        .order_by(ConstraintSet.id)
        .limit(1)
    )


def week_specs(
    db: Session, year: SchoolYear, cset: ConstraintSet, week: date, index: YearIndex
) -> tuple[list[dict[str, Any]], list[ConstraintSpec], list[str]]:
    """Điều kiện có hiệu lực trong tuần (kể cả lịch bận theo ngày). Điều kiện chỉ hiệu lực vài
    ngày của tuần thì chỉ áp cho các thứ đó. Loại điều kiện tính theo cả năm (đủ số tiết/tuần)
    không chấm trên TKB tuần (plugin khai báo applies_to_week=False)."""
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
    chosen: list[tuple[Constraint, list[int]]] = []
    for c in rows:
        plugin = get_plugin(c.type_code)
        if plugin is not None and not plugin.applies_to_week:
            continue
        start, end = validity_range(year, c)
        days = [d for d in DAYS if start <= day_date(week, d) <= end]
        if days:
            chosen.append((c, days))
    snap = snapshot([c for c, _ in chosen], index)
    kept: list[dict[str, Any]] = []
    for item, (_, days) in zip(snap, chosen, strict=True):
        if len(days) < len(DAYS):
            time = dict(item.get("time") or {})
            time["days"] = [d for d in (time.get("days") or list(DAYS)) if d in days]
            if not time["days"]:
                continue
            item["time"] = time
        kept.append(item)
    specs, skipped = specs_from_snapshot(kept)
    return kept, specs, skipped


def other_level_cells(db: Session, year: SchoolYear, level: str, week: date) -> list[Cell]:
    """Cấp còn lại của tuần (TKB tuần nếu đã có, không thì TKB gốc từng ngày): làm nền khi chấm
    (GV dạy hai cấp, phòng dùng chung)."""
    result: list[Cell] = []
    index_levels = {p for p in ("primary", "secondary") if p != level}
    for other in index_levels:
        weekly = get_weekly(db, year.id, other, week)
        if weekly is not None:
            result += active(cells_of(db, weekly))
        else:
            result += active(cells_from_bases(db, bases_for_week(db, year, other, week)))
    return result


def build_context(
    db: Session, year: SchoolYear, level: str, week: date, cset: ConstraintSet
) -> WeekContext:
    built = build_problem(db, year, [level])
    problem = built.problem
    problem.background = []
    for c in other_level_cells(db, year, level, week):
        slot_id = built.slot_of.get((c.day, c.period_id))
        if slot_id is not None:
            problem.background.append(
                Placed(c.class_id, c.subject_id, c.teacher_id, c.room_id, slot_id, fixed=True)
            )
    index = YearIndex.load(db, year)
    snap, specs, skipped = week_specs(db, year, cset, week, index)
    return WeekContext(
        problem=problem,
        slot_of=built.slot_of,
        specs=specs,
        required=[s for s in specs if s.is_required],
        snap_by_id={item["id"]: item for item in snap},
        skipped=skipped,
        domains=compute_domains(problem, specs),
        cset=cset,
    )


def _placements(ctx: WeekContext, cells: Iterable[Cell]) -> list[Placed]:
    result = list(ctx.problem.background)
    for c in active(cells):
        slot_id = ctx.slot_of.get((c.day, c.period_id))
        if slot_id is not None:
            result.append(Placed(c.class_id, c.subject_id, c.teacher_id, c.room_id, slot_id))
    return result


def _cells_of_violations(ctx: WeekContext, evaluations: Sequence[Any]) -> set[tuple[int, int, int]]:
    found: set[tuple[int, int, int]] = set()
    for ev in evaluations:
        for v in ev.violations:
            for class_id, slot_id in v.cells:
                slot = ctx.problem.slot.get(slot_id)
                if class_id is not None and slot is not None:
                    found.add((class_id, slot.day, slot.period_id))
    return found


def check_cells(ctx: WeekContext, cells: Iterable[Cell]) -> WeekCheck:
    placements = _placements(ctx, cells)
    evaluations = evaluate(ctx.problem, ctx.specs, placements, ctx.domains)
    report = report_items(ctx.problem, ctx.specs, ctx.snap_by_id, evaluations)
    hard_evals = [ev for spec, ev in zip(ctx.specs, evaluations, strict=True) if spec.is_required]
    hard_keys = {
        f"{item['type_code']}|{v['message']}"
        for item in report
        if item["strength"] == "required"
        for v in item["violations"]
    }
    return WeekCheck(
        constraint_set_id=ctx.cset.id,
        constraint_set_name=ctx.cset.name,
        report=report,
        hard_violations=sum(r["violated"] for r in report if r["strength"] == "required"),
        soft_violations=sum(r["violated"] for r in report if r["strength"] != "required"),
        score=score(ctx.specs, evaluations),
        skipped=ctx.skipped,
        hard_cells=_cells_of_violations(ctx, hard_evals),
        hard_keys=hard_keys,
    )


def _screen(ctx: WeekContext, cells: Iterable[Cell]) -> tuple[int, set[tuple[int, int, int]]]:
    """Chấm nhanh chỉ các điều kiện bắt buộc: (số vi phạm, các ô dính vi phạm)."""
    evaluations = evaluate(ctx.problem, ctx.required, _placements(ctx, cells), ctx.domains)
    return sum(ev.violated for ev in evaluations), _cells_of_violations(ctx, evaluations)


def _soft_score(ctx: WeekContext, cells: Iterable[Cell]) -> float:
    soft = [s for s in ctx.specs if not s.is_required]
    if not soft:
        return 100.0
    return score(soft, evaluate(ctx.problem, soft, _placements(ctx, cells), ctx.domains))


# ---------- Tự đổi tiết khi GV bận ----------


@dataclass
class ResolveStats:
    moved: int = 0  # số tiết bị ảnh hưởng đã đổi được trong tuần
    needs_substitute: int = 0
    details: list[str] = field(default_factory=list)


def _allowed(ctx: WeekContext, c: Cell, day: int, period_id: int) -> bool:
    """Ô có nằm trong miền được phép của tiết (theo điều kiện bắt buộc một ô) không."""
    lesson = ctx.problem.lessons_by_key.get((c.class_id, c.subject_id, c.teacher_id))
    slot_id = ctx.slot_of.get((day, period_id))
    if slot_id is None:
        return False
    if lesson is None or lesson.id not in ctx.domains:
        return True
    return slot_id in ctx.domains[lesson.id]


def auto_resolve(
    ctx: WeekContext,
    cells: list[Cell],
    week: date,
    days: Iterable[int],
    today: date,
    index: YearIndex,
) -> ResolveStats:
    stats = ResolveStats()
    open_days = sorted(d for d in days if day_date(week, d) >= today)
    periods = sorted(index.periods, key=lambda p: (p.start_time, p.id))
    order = {p.id: i for i, p in enumerate(periods)}
    level_periods: dict[str, list[Period]] = defaultdict(list)
    for p in periods:
        level_periods[p.school_level].append(p)

    count, hard_cells = _screen(ctx, cells)
    affected = sorted(
        (c for c in active(cells) if c.slot in hard_cells and c.teacher_id is not None),
        key=lambda c: (c.day, order.get(c.period_id, 0), c.class_id),
    )
    for e in affected:
        count, hard_cells = _screen(ctx, cells)
        if e.is_cancelled or e.slot not in hard_cells:
            continue  # đã hết vi phạm nhờ lần đổi trước
        if day_date(week, e.day) < today:
            continue  # ngày đã qua: không đổi nữa
        school_class = index.classes.get(e.class_id)
        if school_class is None:
            continue
        origin = (e.day, e.period_id)
        candidates = []
        for day in open_days:
            for p in level_periods[school_class.school_level]:
                if (day, p.id) == origin:
                    continue
                other = occupant(cells, e.class_id, day, p.id)
                if not _allowed(ctx, e, day, p.id):
                    continue
                if other is not None and not _allowed(ctx, other, *origin):
                    continue
                distance = (abs(day - e.day), abs(order[p.id] - order.get(e.period_id, 0)))
                candidates.append((distance, day, p.id))
        candidates.sort()
        best: tuple[Any, ...] | None = None
        for distance, day, period_id in candidates[:MAX_CANDIDATES]:
            trial = [replace(c) for c in cells]
            moving = next(t for t in trial if t.slot == e.slot and not t.is_cancelled)
            other = move_cell(trial, moving, day, period_id)
            new_count, new_cells = _screen(ctx, trial)
            if new_count >= count or moving.slot in new_cells:
                continue
            if other is not None and other.slot in new_cells:
                continue
            key = (new_count, -_soft_score(ctx, trial), distance)
            if best is None or key < best[0]:
                best = (key, day, period_id)
        if best is not None:
            _, day, period_id = best
            other = move_cell(cells, e, day, period_id)
            for c in (e, other):
                if c is not None:
                    c.source = WeeklySource.AUTO.value
                    c.note = "Đổi tiết trong tuần (GV bận)" if c.change == "moved" else c.note
            stats.moved += 1
        else:
            e.original_teacher_id = e.teacher_id
            e.teacher_id = None
            e.source = WeeklySource.AUTO.value
            e.note = "GV vắng – cần dạy thay"
            stats.needs_substitute += 1
    return stats


# ---------- Tạo TKB tuần ----------


def sync_rows(db: Session, weekly: WeeklyTimetable, cells: list[Cell]) -> None:
    """Ghi các ô vào CSDL: dòng đã có thì cập nhật, ô mới thì thêm, dòng không còn thì xóa.
    Đổi chỗ hai tiết: tạm đánh dấu nghỉ để không vướng khóa "một tiết mỗi ô" giữa chừng."""
    rows = {r.id: r for r in weekly_rows(db, weekly)}
    keep = {c.id for c in cells if c.id is not None}
    for row_id, row in rows.items():
        if row_id not in keep:
            db.delete(row)
    db.flush()
    changed = []
    for c in cells:
        row = rows.get(c.id) if c.id is not None else None
        if row is None:
            continue
        if (row.day_of_week, row.period_id) != (c.day, c.period_id) or any(
            getattr(row, f) != getattr(c, f) for f in ROW_FIELDS
        ):
            changed.append((row, c))
    for row, _ in changed:
        row.is_cancelled = True
    db.flush()
    for row, c in changed:
        row.day_of_week, row.period_id = c.day, c.period_id
        for f in ROW_FIELDS:
            setattr(row, f, getattr(c, f))
    db.flush()
    for c in cells:
        if c.id is None or c.id not in rows:
            row = WeeklyTimetableEntry(
                weekly_id=weekly.id,
                day_of_week=c.day,
                period_id=c.period_id,
                **{f: getattr(c, f) for f in ROW_FIELDS},
            )
            db.add(row)
            db.flush()
            c.id = row.id


def generate(
    db: Session,
    year: SchoolYear,
    level: str,
    week: date,
    actor_id: int | None,
    request: Request | None = None,
    today: date | None = None,
) -> WeeklyTimetable:
    """Tạo (hoặc tạo lại bản nháp) TKB tuần. actor_id=None: hệ thống tự tạo."""
    from app.services import swap_requests  # tránh vòng import

    today = today or today_local()
    week = normalize_week(year, week)
    if day_date(week, 6) < today:
        raise bad_request(f"Tuần {week_text(week)} đã qua, không tạo TKB tuần được nữa.")
    weekly = get_weekly(db, year.id, level, week)
    if weekly is not None and weekly.status == WeeklyStatus.PUBLISHED:
        raise conflict(
            f"TKB tuần {week_text(week)} đã chốt. Muốn thay đổi thì sửa trực tiếp trên TKB tuần.",
            "weekly_published",
        )
    bases = bases_for_week(db, year, level, week)
    if not bases:
        raise bad_request(
            f"Chưa có TKB gốc {level_text(level)} nào áp dụng cho tuần {week_text(week)}."
        )
    index = YearIndex.load(db, year)
    cells = cells_from_bases(db, bases)
    cancelled = apply_events(db, year, index, week, cells)

    applied, skipped_ops = swap_requests.apply_approved(db, year, level, week, cells)

    cset = resolve_constraint_set(db, year, level, bases)
    stats = ResolveStats()
    if cset is not None:
        ctx = build_context(db, year, level, week, cset)
        stats = auto_resolve(ctx, cells, week, bases.keys(), today, index)

    now = datetime.now(UTC)
    before = None
    if weekly is None:
        weekly = WeeklyTimetable(
            school_year_id=year.id,
            school_level=level,
            week_start=week,
            status=WeeklyStatus.DRAFT.value,
            generated_at=now,
        )
        db.add(weekly)
        db.flush()
    else:
        before = {"generation": weekly.generation}
        for row in weekly_rows(db, weekly):
            db.delete(row)
        db.flush()
    weekly.generated_at = now
    weekly.generated_by = actor_id
    weekly.constraint_set_id = cset.id if cset else None
    weekly.base_by_day = {str(day): base.id for day, base in sorted(bases.items())}
    weekly.generation = {
        "moved": stats.moved,
        "needs_substitute": stats.needs_substitute,
        "cancelled": cancelled,
        "swap_requests": applied,
        "swap_conflicts": skipped_ops,
        "constraint_set": cset.name if cset else None,
        "auto": actor_id is None,
    }
    for c in cells:
        c.id = None
    sync_rows(db, weekly, cells)
    swap_requests.mark_applied(db, year, level, week, applied_ids=applied)
    audit.record(
        db,
        actor_id=actor_id,
        action="generate",
        entity_type="weekly_timetable",
        entity_id=weekly.id,
        before=before,
        after={
            "level": level,
            "week_start": week.isoformat(),
            "bases": {d: b.code for d, b in sorted(bases.items())},
            **weekly.generation,
        },
        request=request,
        note="Hệ thống tự tạo" if actor_id is None else None,
    )
    return weekly


def weekly_link(level: str, week: date) -> str:
    return f"/tkb-tuan?cap={level}&tuan={week.isoformat()}"


def generation_text(weekly: WeeklyTimetable) -> str:
    g = weekly.generation or {}
    parts = [
        f"{g.get('moved', 0)} tiết tự đổi trong tuần",
        f"{g.get('needs_substitute', 0)} tiết cần dạy thay",
        f"{g.get('cancelled', 0)} tiết nghỉ do sự kiện",
    ]
    if g.get("swap_requests"):
        parts.append(f"{len(g['swap_requests'])} đề nghị đổi giờ đã duyệt")
    return ", ".join(parts)


def auto_generate_due(db: Session, now: datetime | None = None) -> list[WeeklyTimetable]:
    """Worker gọi định kỳ: từ giờ hẹn (mặc định 8h sáng thứ Sáu) tới hết Chủ nhật, cấp nào chưa có
    TKB tuần sau thì tự tạo và báo PHT cấp đó."""
    settings = get_settings()
    if not settings.weekly_auto_enabled:
        return []
    tz = ZoneInfo(settings.app_tz)
    now = (now or datetime.now(UTC)).astimezone(tz)
    hour, minute = (int(x) for x in settings.weekly_auto_time.split(":"))
    this_week = week_start_of(now.date())
    due = datetime.combine(
        this_week + timedelta(days=settings.weekly_auto_weekday), datetime.min.time(), tz
    ).replace(hour=hour, minute=minute)
    if now < due:
        return []
    target = this_week + timedelta(days=7)
    year = db.scalar(select(SchoolYear).where(SchoolYear.is_current.is_(True)))
    if year is None or day_date(target, 6) < year.start_date or target > year.end_date:
        return []
    created = []
    for level in ("primary", "secondary"):
        if get_weekly(db, year.id, level, target) is not None:
            continue
        if not bases_for_week(db, year, level, target):
            continue
        # Mỗi cấp một điểm lưu: cấp này lỗi (hoặc worker khác vừa tạo) không ảnh hưởng cấp kia
        try:
            with db.begin_nested():
                weekly = generate(db, year, level, target, None, today=now.date())
                notify(
                    db,
                    users_with_role(db, "vice_principal", level),
                    kind="weekly_generated",
                    title=f"TKB tuần {week_text(target)} ({level_text(level)}) đã được tạo tự động",
                    body=f"{generation_text(weekly)}. Mời xem, sửa nếu cần rồi bấm Chốt.",
                    link=weekly_link(level, target),
                )
        except Exception:  # noqa: BLE001 - ghi log, lần sau thử lại
            log.exception("Không tự tạo được TKB tuần %s cấp %s", target, level)
            continue
        created.append(weekly)
    return created


# ---------- Danh sách thay đổi, nội dung hiển thị ----------


def slot_label(index: YearIndex, day: int, period_id: int) -> str:
    period = next((p for p in index.periods if p.id == period_id), None)
    number = period.period_number if period else "?"
    session = ""
    if period is not None:
        session = " sáng" if period.session == "morning" else " chiều"
    return f"{DAY_NAMES.get(day, day)} tiết {number}{session}"


def public_note(c: Cell, index: YearIndex) -> str | None:
    """Ghi chú công khai cho ô (không có lý do vắng cá nhân)."""
    kind = c.change
    if kind == "moved" and c.from_day is not None and c.from_period_id is not None:
        return f"Đổi từ {slot_label(index, c.from_day, c.from_period_id)}"
    if kind == "substitute":
        teacher = index.teachers.get(c.original_teacher_id or 0)
        return f"Dạy thay {teacher.full_name}" if teacher else "Dạy thay"
    if kind == "needs_substitute":
        return "GV vắng – đang phân công dạy thay"
    if kind == "cancelled":
        return c.note or "Nghỉ"
    if kind == "makeup":
        return c.note or "Dạy bù"
    return None


# ---------- Sửa TKB tuần ----------


def ensure_editable(weekly: WeeklyTimetable, today: date | None = None) -> None:
    today = today or today_local()
    if day_date(weekly.week_start, 6) < today:
        raise conflict("Tuần này đã qua, không sửa TKB tuần được nữa.", "weekly_past")


def _period_of_level(db: Session, year: SchoolYear, period_id: int, level: str) -> Period:
    period = db.get(Period, period_id)
    if period is None or period.school_year_id != year.id or period.school_level != level:
        raise bad_request(f"Tiết này không thuộc khung tiết {level_text(level)}.")
    return period


def _row(db: Session, weekly: WeeklyTimetable, entry_id: int) -> WeeklyTimetableEntry:
    row = db.get(WeeklyTimetableEntry, entry_id)
    if row is None or row.weekly_id != weekly.id:
        raise not_found("Không tìm thấy tiết này trong TKB tuần.")
    return row


@dataclass
class EditResult:
    changed: list[Cell]
    undo: dict[str, Any] | None = None
    moved_to: dict[str, int] | None = None
    swapped: bool = False


def _after_change(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    before: list[dict[str, Any]],
    changed: Sequence[Cell],
    action: str,
    actor_id: int,
    request: Request | None,
    note: str | None = None,
) -> None:
    audit.record(
        db,
        actor_id=actor_id,
        action=action,
        entity_type="weekly_timetable",
        entity_id=weekly.id,
        before={"cells": before},
        after={"cells": [c.content() for c in changed]},
        request=request,
        note=note,
    )
    if weekly.status == WeeklyStatus.PUBLISHED:
        weekly.changed_after_publish_at = datetime.now(UTC)
        notify_changed(db, year, weekly, before, changed)


def move(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    entry_id: int,
    day: int,
    period_id: int,
    actor_id: int,
    request: Request | None = None,
) -> EditResult:
    ensure_editable(weekly)
    row = _row(db, weekly, entry_id)
    if row.is_cancelled:
        raise conflict("Tiết này đang nghỉ. Bỏ nghỉ rồi mới chuyển được.", "cancelled")
    _period_of_level(db, year, period_id, weekly.school_level)
    if (row.day_of_week, row.period_id) == (day, period_id):
        raise bad_request("Tiết đã ở đúng ô này.")
    cells = cells_of(db, weekly)
    c = next(x for x in cells if x.id == row.id)
    before = [c.content()]
    other = occupant(cells, c.class_id, day, period_id)
    if other is not None:
        before.append(other.content())
    old = (c.day, c.period_id)
    move_cell(cells, c, day, period_id)
    for x in (c, other):
        if x is not None:
            x.source = WeeklySource.MANUAL.value
            x.note = None if x.change in ("moved", "none") else x.note
    sync_rows(db, weekly, cells)
    changed = [c] + ([other] if other is not None else [])
    _after_change(db, year, weekly, before, changed, "move", actor_id, request)
    return EditResult(
        changed=changed,
        undo={"entry_id": c.id, "day": old[0], "period_id": old[1]},
        moved_to={"class_id": c.class_id, "day": day, "period_id": period_id},
        swapped=other is not None,
    )


def update_entry(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    entry_id: int,
    changes: dict[str, Any],
    actor_id: int,
    request: Request | None = None,
) -> EditResult:
    """Đổi GV (dạy thay), đổi phòng, cho nghỉ / bỏ nghỉ, ghi chú."""
    ensure_editable(weekly)
    row = _row(db, weekly, entry_id)
    cells = cells_of(db, weekly)
    c = next(x for x in cells if x.id == row.id)
    before = [c.content()]
    if "teacher_id" in changes:
        teacher_id = changes["teacher_id"]
        if teacher_id is not None:
            teacher = db.get(Teacher, teacher_id)
            if teacher is None or teacher.school_year_id != year.id:
                raise bad_request("Không tìm thấy GV này.")
        original = c.original_teacher_id if c.original_teacher_id is not None else c.teacher_id
        c.teacher_id = teacher_id
        if c.base_entry_id is not None:
            c.original_teacher_id = None if teacher_id == original else original
        c.note = None
    if "room_id" in changes:
        room_id = changes["room_id"]
        if room_id is not None:
            room = db.get(Room, room_id)
            if room is None or room.school_year_id != year.id:
                raise bad_request("Không tìm thấy phòng này.")
        c.room_id = room_id
    if "cancelled" in changes:
        cancel = bool(changes["cancelled"])
        if not cancel and c.is_cancelled and occupant(cells, *c.slot) is not None:
            raise conflict(
                "Ô này đã có tiết khác. Chuyển tiết đó đi rồi mới bỏ nghỉ được.", "occupied"
            )
        c.is_cancelled = cancel
        c.note = (changes.get("note") or "Nghỉ") if cancel else None
    elif "note" in changes:
        c.note = (changes["note"] or None) and str(changes["note"])[:300]
    c.source = WeeklySource.MANUAL.value
    sync_rows(db, weekly, cells)
    _after_change(db, year, weekly, before, [c], "update", actor_id, request)
    return EditResult(changed=[c])


def add_entry(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    data: dict[str, Any],
    actor_id: int,
    request: Request | None = None,
) -> EditResult:
    """Thêm tiết dạy bù / tiết thêm vào ô trống của lớp."""
    ensure_editable(weekly)
    school_class = db.get(SchoolClass, data["class_id"])
    if (
        school_class is None
        or school_class.school_year_id != year.id
        or school_class.school_level != weekly.school_level
    ):
        raise bad_request(f"Lớp này không thuộc cấp {level_text(weekly.school_level)}.")
    _period_of_level(db, year, data["period_id"], weekly.school_level)
    cells = cells_of(db, weekly)
    if occupant(cells, school_class.id, data["day"], data["period_id"]) is not None:
        raise conflict("Lớp đã có tiết ở ô này. Chọn ô trống.", "occupied")
    c = Cell(
        class_id=school_class.id,
        day=data["day"],
        period_id=data["period_id"],
        subject_id=data["subject_id"],
        teacher_id=data.get("teacher_id"),
        room_id=data.get("room_id")
        if data.get("room_id") is not None
        else school_class.default_room_id,
        source=WeeklySource.MANUAL.value,
        note=(data.get("note") or "Dạy bù")[:300],
    )
    cells.append(c)
    sync_rows(db, weekly, cells)
    _after_change(db, year, weekly, [], [c], "create", actor_id, request, note="Thêm tiết dạy bù")
    return EditResult(changed=[c])


def delete_entry(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    entry_id: int,
    actor_id: int,
    request: Request | None = None,
) -> None:
    ensure_editable(weekly)
    row = _row(db, weekly, entry_id)
    if row.base_entry_id is not None:
        raise conflict(
            "Chỉ xóa được tiết dạy bù đã thêm. Tiết của TKB gốc thì dùng «Cho nghỉ».", "base_entry"
        )
    c = cell_of(row)
    before = [c.content()]
    db.delete(row)
    db.flush()
    c.is_cancelled = True  # để thông báo ghi "nghỉ"
    _after_change(db, year, weekly, before, [c], "delete", actor_id, request)


# ---------- Chốt, thông báo ----------


def _teacher_users(db: Session, teacher_ids: Iterable[int | None]) -> dict[int, int]:
    ids = {t for t in teacher_ids if t is not None}
    if not ids:
        return {}
    rows = db.execute(select(Teacher.id, Teacher.user_id).where(Teacher.id.in_(ids))).all()
    return {t: u for t, u in rows if u is not None}


def publish(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    actor_id: int,
    request: Request | None = None,
) -> int:
    """Chốt và công bố: GV có tiết trong tuần nhận chuông (kèm số tiết thay đổi của mình)."""
    if weekly.status == WeeklyStatus.PUBLISHED:
        raise conflict("TKB tuần này đã chốt rồi.", "weekly_published")
    ensure_editable(weekly)
    weekly.status = WeeklyStatus.PUBLISHED.value
    weekly.published_at = datetime.now(UTC)
    weekly.published_by = actor_id
    cells = cells_of(db, weekly)
    changes: dict[int, int] = defaultdict(int)
    teachers: set[int] = set()
    for c in cells:
        for t in (c.teacher_id, c.original_teacher_id):
            if t is not None:
                teachers.add(t)
                if c.change != "none":
                    changes[t] += 1
    users = _teacher_users(db, teachers)
    title = f"TKB tuần {week_text(weekly.week_start)} ({level_text(weekly.school_level)}) đã chốt"
    link = f"/tkb/cua-toi?tuan={weekly.week_start.isoformat()}"
    sent = 0
    for teacher_id in sorted(teachers):
        n = changes.get(teacher_id, 0)
        body = (
            f"Lịch của bạn có {n} tiết thay đổi so với TKB gốc. Bấm để xem."
            if n
            else "Lịch của bạn trong tuần giữ nguyên như TKB gốc."
        )
        sent += notify(
            db,
            [users.get(teacher_id)],
            kind="weekly_published",
            title=title,
            body=body,
            link=link,
            exclude=[actor_id],
        )
    audit.record(
        db,
        actor_id=actor_id,
        action="publish",
        entity_type="weekly_timetable",
        entity_id=weekly.id,
        before={"status": WeeklyStatus.DRAFT.value},
        after={"status": WeeklyStatus.PUBLISHED.value, "notified": sent},
        request=request,
    )
    return sent


def notify_changed(
    db: Session,
    year: SchoolYear,
    weekly: WeeklyTimetable,
    before: Sequence[dict[str, Any]],
    changed: Sequence[Cell],
) -> int:
    """Sửa TKB tuần đã chốt: GV liên quan (trước và sau khi sửa) và GVCN lớp đó nhận chuông."""
    index = YearIndex.load(db, year)
    teacher_ids: set[int] = set()
    class_ids: set[int] = set()
    lines = []
    for item in before:
        teacher_ids.add(item.get("teacher_id") or 0)
    for c in changed:
        teacher_ids |= {c.teacher_id or 0, c.original_teacher_id or 0}
        class_ids.add(c.class_id)
        school_class = index.classes.get(c.class_id)
        subject = index.subjects.get(c.subject_id)
        label = CHANGE_LABELS.get(c.change) or "Thay đổi"
        lines.append(
            f"{school_class.code if school_class else ''} {subject.name if subject else ''} "
            f"{slot_label(index, c.day, c.period_id)}: {label.lower()}"
        )
    for class_id in class_ids:
        school_class = index.classes.get(class_id)
        if school_class is not None and school_class.homeroom_teacher_id:
            teacher_ids.add(school_class.homeroom_teacher_id)
    users = _teacher_users(db, teacher_ids)
    return notify(
        db,
        users.values(),
        kind="weekly_changed",
        title=f"TKB tuần {week_text(weekly.week_start)} có thay đổi",
        body="; ".join(lines)[:500],
        link=f"/tkb/cua-toi?tuan={weekly.week_start.isoformat()}",
    )


# ---------- TKB một tuần để xem / in / xuất ----------


@dataclass
class WeekSource:
    level: str
    kind: str  # weekly | base | none
    weekly_id: int | None = None
    status: str | None = None
    published_at: datetime | None = None
    base_codes: list[str] = field(default_factory=list)


def effective_cells(
    db: Session, year: SchoolYear, level: str, week: date, *, include_drafts: bool = False
) -> tuple[list[Cell], WeekSource]:
    """Các ô của tuần cho một cấp: TKB tuần đã chốt (hoặc cả bản nháp nếu include_drafts),
    không có thì TKB gốc áp dụng từng ngày."""
    weekly = get_weekly(db, year.id, level, week)
    bases = bases_for_week(db, year, level, week)
    codes = sorted({b.code for b in bases.values()})
    if weekly is not None and (include_drafts or weekly.status == WeeklyStatus.PUBLISHED):
        return cells_of(db, weekly), WeekSource(
            level, "weekly", weekly.id, weekly.status, weekly.published_at, codes
        )
    if not bases:
        return [], WeekSource(level, "none")
    return cells_from_bases(db, bases), WeekSource(level, "base", base_codes=codes)


def load_weekly(db: Session, weekly_id: int) -> WeeklyTimetable:
    weekly = db.scalar(
        select(WeeklyTimetable)
        .options(selectinload(WeeklyTimetable.entries))
        .where(WeeklyTimetable.id == weekly_id)
    )
    if weekly is None:
        raise not_found("Không tìm thấy TKB tuần.")
    return weekly


def bases_info(db: Session, weekly_or_bases: dict[str, Any]) -> dict[int, str]:
    """{thứ: số hiệu TKB gốc} từ base_by_day."""
    result: dict[int, str] = {}
    for day, base_id in (weekly_or_bases or {}).items():
        base = db.get(BaseTimetable, base_id)
        if base is not None:
            result[int(day)] = base.code
    return result


def check_weekly(db: Session, year: SchoolYear, weekly: WeeklyTimetable) -> WeekCheck | None:
    cset = db.get(ConstraintSet, weekly.constraint_set_id) if weekly.constraint_set_id else None
    if cset is None:
        return None
    ctx = build_context(db, year, weekly.school_level, weekly.week_start, cset)
    return check_cells(ctx, cells_of(db, weekly))


def changes_list(cells: Sequence[Cell], index: YearIndex) -> list[dict[str, Any]]:
    """Danh sách thay đổi so với TKB gốc (cho PHT; không có lý do vắng cá nhân)."""
    result = []
    for c in cells:
        kind = c.change
        if kind == "none":
            continue
        school_class = index.classes.get(c.class_id)
        subject = index.subjects.get(c.subject_id)
        teacher = index.teachers.get(c.teacher_id or 0)
        original = index.teachers.get(c.original_teacher_id or 0)
        result.append(
            {
                "entry_id": c.id,
                "kind": kind,
                "label": CHANGE_LABELS[kind],
                "class_id": c.class_id,
                "class_code": school_class.code if school_class else "",
                "day": c.day,
                "period_id": c.period_id,
                "slot": slot_label(index, c.day, c.period_id),
                "from_slot": slot_label(index, c.from_day, c.from_period_id)
                if c.from_day is not None and c.from_period_id is not None
                else None,
                "subject_name": subject.name if subject else "",
                "teacher_name": teacher.full_name if teacher else None,
                "original_teacher_name": original.full_name if original else None,
                "source": c.source,
                "note": c.note,
            }
        )
    order = {p.id: i for i, p in enumerate(sorted(index.periods, key=lambda p: p.start_time))}
    result.sort(key=lambda r: (r["day"], order.get(r["period_id"], 0), r["class_code"]))
    return result
