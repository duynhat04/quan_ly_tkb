"""Bản nháp TKB gốc: chấm theo bộ điều kiện, đổi ô; quy trình Nháp → Chờ duyệt → Đã ban hành →
Hết hiệu lực; góp ý; thông báo.

- Chấm bản nháp bằng chính các plugin điều kiện (evaluate), với điều kiện hiện hành của bộ điều
  kiện gắn với bản nháp tại ngày áp dụng. Không có điều kiện nào viết cứng ở đây.
- Chỉ bản nháp mới sửa được (đổi ô, khóa ô, đổi bộ điều kiện, xóa). Bản chờ duyệt phải được trả
  lại mới sửa; bản đã ban hành không bao giờ sửa: muốn đổi thì tạo bản nháp mới từ nó.
- Trình duyệt và ban hành bị chặn khi còn vi phạm điều kiện bắt buộc.
- Ban hành: gán số hiệu, ngày áp dụng; TKB đang ban hành cùng cấp tự chuyển Hết hiệu lực.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import bad_request, conflict, not_found
from app.models.catalog import Period, SchoolClass
from app.models.constraints import ConstraintSet
from app.models.enums import TIMETABLE_STATUS_LABELS, TimetableStatus
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.user import User
from app.models.workflow import TimetableComment, TimetableStatusHistory
from app.services.notifications import (
    department_head_users,
    notify,
    teacher_users,
    users_with_role,
)
from app.services.solver_runs import (
    build_problem,
    report_items,
    select_constraints,
    snapshot,
    specs_from_snapshot,
)
from app.services.year_index import YearIndex
from app.solver.evaluate import evaluate, score
from app.solver.precheck import compute_domains
from app.solver.problem import LEVEL_SHORT, Placed

Status = TimetableStatus


def _now() -> datetime:
    return datetime.now(UTC)


def levels_of(timetables: Sequence[BaseTimetable]) -> list[str]:
    return sorted({t.school_level for t in timetables})


def status_of(timetables: Sequence[BaseTimetable]) -> str:
    """Các TKB trong một nhóm luôn chuyển trạng thái cùng nhau."""
    return timetables[0].status


def codes_text(timetables: Sequence[BaseTimetable]) -> str:
    return " + ".join(t.code for t in timetables)


def levels_text(timetables: Sequence[BaseTimetable]) -> str:
    return " + ".join(LEVEL_SHORT.get(level, level) for level in levels_of(timetables))


def group_entries(db: Session, timetables: Sequence[BaseTimetable]) -> list[BaseTimetableEntry]:
    return list(
        db.scalars(
            select(BaseTimetableEntry)
            .where(BaseTimetableEntry.timetable_id.in_([t.id for t in timetables]))
            .order_by(BaseTimetableEntry.id)
        )
    )


def ensure_draft(timetables: Sequence[BaseTimetable], what: str = "sửa") -> None:
    status = status_of(timetables)
    if status == Status.DRAFT:
        return
    if status == Status.PENDING:
        raise conflict(f"Bản này đang chờ duyệt, không {what} được. HT trả lại thì mới sửa.")
    raise conflict(
        f"TKB {TIMETABLE_STATUS_LABELS[Status(status)].lower()} không {what} được. "
        "Muốn điều chỉnh, hãy tạo bản nháp mới từ TKB này."
    )


def history(
    db: Session,
    group_id: int,
    action: str,
    from_status: str | None,
    to_status: str,
    actor_id: int | None,
    reason: str | None = None,
) -> None:
    db.add(
        TimetableStatusHistory(
            group_id=group_id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            actor_id=actor_id,
            reason=reason,
        )
    )


# ---------- Chấm bản nháp theo bộ điều kiện ----------


@dataclass
class GroupCheck:
    constraint_set_id: int
    constraint_set_name: str
    report: list[dict[str, Any]]
    hard_violations: int
    soft_violations: int
    score: float
    skipped: list[str]

    @property
    def hard_ok(self) -> bool:
        return self.hard_violations == 0


def constraint_set_of(
    db: Session, year: SchoolYear, timetables: Sequence[BaseTimetable]
) -> ConstraintSet | None:
    set_id = timetables[0].constraint_set_id
    if set_id is None:
        return None
    cset = db.get(ConstraintSet, set_id)
    if cset is None or cset.school_year_id != year.id:
        return None
    return cset


def check_group(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    entries: Sequence[BaseTimetableEntry],
) -> GroupCheck | None:
    """Chấm các ô hiện tại của nhóm theo bộ điều kiện của nhóm (None nếu chưa chọn bộ).

    Cấp không thuộc nhóm lấy TKB đang ban hành làm nền (GV dạy hai cấp, phòng dùng chung)."""
    cset = constraint_set_of(db, year, timetables)
    if cset is None:
        return None
    built = build_problem(db, year, levels_of(timetables))
    problem = built.problem
    constraints = select_constraints(db, year, cset, timetables[0].effective_from)
    snap = snapshot(constraints, YearIndex.load(db, year))
    specs, skipped = specs_from_snapshot(snap)
    placements = list(problem.background)
    for e in entries:
        slot_id = built.slot_of.get((e.day_of_week, e.period_id))
        if slot_id is not None:
            placements.append(
                Placed(e.class_id, e.subject_id, e.teacher_id, e.room_id, slot_id, fixed=False)
            )
    evaluations = evaluate(problem, specs, placements, compute_domains(problem, specs))
    snap_by_id = {item["id"]: item for item in snap}
    report = report_items(problem, specs, snap_by_id, evaluations)
    return GroupCheck(
        constraint_set_id=cset.id,
        constraint_set_name=cset.name,
        report=report,
        hard_violations=sum(r["violated"] for r in report if r["strength"] == "required"),
        soft_violations=sum(r["violated"] for r in report if r["strength"] != "required"),
        score=score(specs, evaluations),
        skipped=skipped,
    )


def require_clean(check: GroupCheck | None, action: str) -> GroupCheck:
    if check is None:
        raise conflict(
            f"Chưa chọn bộ điều kiện để kiểm tra bản nháp nên chưa {action} được.",
            "no_constraint_set",
        )
    if not check.hard_ok:
        raise conflict(
            f"Còn {check.hard_violations} vi phạm điều kiện bắt buộc (ô đỏ), chưa {action} được. "
            "Sửa hết ô đỏ rồi làm lại.",
            "hard_violations",
        )
    return check


def set_constraint_set(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    set_id: int,
    actor_id: int,
    request: Request | None = None,
) -> ConstraintSet:
    ensure_draft(timetables, "đổi bộ điều kiện")
    cset = db.get(ConstraintSet, set_id)
    if cset is None or cset.school_year_id != year.id:
        raise not_found("Không tìm thấy bộ điều kiện.")
    levels = set(levels_of(timetables))
    if cset.school_level and levels != {cset.school_level}:
        raise bad_request(
            f"Bộ điều kiện này dành cho cấp {LEVEL_SHORT.get(cset.school_level, '')}; "
            "chọn bộ đúng cấp hoặc bộ cả hai cấp."
        )
    before = timetables[0].constraint_set_id
    for t in timetables:
        t.constraint_set_id = cset.id
    audit.record(
        db,
        actor_id=actor_id,
        action="update",
        entity_type="base_timetable",
        entity_id=timetables[0].group_id,
        before={"constraint_set_id": before},
        after={"constraint_set_id": cset.id, "constraint_set": cset.name},
        request=request,
    )
    return cset


# ---------- Đổi ô ----------


@dataclass
class MoveResult:
    moved_to: dict[str, int]  # ô tiết được kéo tới: class_id, day, period_id
    undo: dict[str, int]  # gửi lại lệnh này để hoàn tác: entry_id, day, period_id
    swapped: bool


def _cell(e: BaseTimetableEntry) -> dict[str, Any]:
    return {
        "class_id": e.class_id,
        "day": e.day_of_week,
        "period_id": e.period_id,
        "subject_id": e.subject_id,
        "teacher_id": e.teacher_id,
        "room_id": e.room_id,
    }


def move_entry(
    db: Session,
    timetables: Sequence[BaseTimetable],
    entry_id: int,
    day: int,
    period_id: int,
    actor_id: int,
    request: Request | None = None,
) -> MoveResult:
    """Chuyển tiết `entry_id` sang (thứ, tiết) khác của cùng lớp. Nếu lớp đã có tiết ở ô đó thì
    hai tiết đổi chỗ cho nhau. Ô đã khóa không di chuyển, không bị đổi chỗ."""
    ensure_draft(timetables)
    entry = db.get(BaseTimetableEntry, entry_id)
    if entry is None or entry.timetable_id not in {t.id for t in timetables}:
        raise not_found("Không tìm thấy tiết này trong bản nháp.")
    if entry.is_locked:
        raise conflict("Tiết này đã khóa. Mở khóa rồi mới đổi được.", "locked")
    period = db.get(Period, period_id)
    school_class = db.get(SchoolClass, entry.class_id)
    assert school_class is not None
    if (
        period is None
        or period.school_year_id != school_class.school_year_id
        or period.school_level != school_class.school_level
    ):
        raise bad_request(f"Tiết này không thuộc khung tiết của lớp {school_class.code}.")
    old_day, old_period = entry.day_of_week, entry.period_id
    if (old_day, old_period) == (day, period_id):
        raise bad_request("Tiết đã ở đúng ô này.")
    other = db.scalar(
        select(BaseTimetableEntry).where(
            BaseTimetableEntry.timetable_id == entry.timetable_id,
            BaseTimetableEntry.class_id == entry.class_id,
            BaseTimetableEntry.day_of_week == day,
            BaseTimetableEntry.period_id == period_id,
        )
    )
    before = [_cell(entry)] + ([_cell(other)] if other else [])
    if other is None:
        entry.day_of_week, entry.period_id = day, period_id
        undo = {"entry_id": entry.id, "day": old_day, "period_id": old_period}
        after = [_cell(entry)]
    else:
        if other.is_locked:
            raise conflict("Ô muốn đổi tới đang có tiết đã khóa. Mở khóa tiết đó trước.", "locked")
        # Đổi nội dung hai ô (giữ vị trí bản ghi, tránh trùng khóa lớp–thứ–tiết khi cập nhật)
        for attr in ("subject_id", "teacher_id", "room_id"):
            a, b = getattr(entry, attr), getattr(other, attr)
            setattr(entry, attr, b)
            setattr(other, attr, a)
        undo = {"entry_id": other.id, "day": old_day, "period_id": old_period}
        after = [_cell(other), _cell(entry)]
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="move",
        entity_type="base_timetable",
        entity_id=timetables[0].group_id,
        before={"cells": before},
        after={"cells": after, "swapped": other is not None},
        request=request,
    )
    return MoveResult(
        moved_to={"class_id": entry.class_id, "day": day, "period_id": period_id},
        undo=undo,
        swapped=other is not None,
    )


# ---------- Quy trình duyệt ----------


def _link(group_id: int) -> str:
    return f"/ban-nhap/{group_id}"


def _name(db: Session, user_id: int | None) -> str:
    user = db.get(User, user_id) if user_id else None
    return user.full_name if user else "Hệ thống"


def request_review(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    actor_id: int,
    note: str | None,
    request: Request | None = None,
) -> int:
    """PHT mời Tổ trưởng (dạy các cấp của bản nháp) xem và góp ý. Trả về số người được báo."""
    ensure_draft(timetables, "mời góp ý")
    group_id = timetables[0].group_id
    assert group_id is not None
    now = _now()
    for t in timetables:
        t.review_requested_at = now
    history(db, group_id, "request_review", Status.DRAFT, Status.DRAFT, actor_id, note)
    audit.record(
        db,
        actor_id=actor_id,
        action="request_review",
        entity_type="base_timetable",
        entity_id=group_id,
        after={"codes": [t.code for t in timetables], "note": note},
        request=request,
    )
    return notify(
        db,
        department_head_users(db, year, levels_of(timetables)),
        kind="timetable_review_requested",
        title=f"Mời góp ý bản nháp TKB {levels_text(timetables)}",
        body=f"{_name(db, actor_id)} mời góp ý bản nháp {codes_text(timetables)}."
        + (f" Ghi chú: {note}" if note else ""),
        link=_link(group_id),
        exclude=[actor_id],
    )


def submit(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    actor_id: int,
    note: str | None,
    request: Request | None = None,
) -> GroupCheck:
    """PHT trình HT duyệt: Nháp → Chờ duyệt. Chặn khi còn vi phạm bắt buộc."""
    ensure_draft(timetables, "trình duyệt")
    check = require_clean(
        check_group(db, year, timetables, group_entries(db, timetables)), "trình duyệt"
    )
    group_id = timetables[0].group_id
    assert group_id is not None
    now = _now()
    for t in timetables:
        t.status = Status.PENDING
        t.submitted_at, t.submitted_by = now, actor_id
        t.return_reason = None
    history(db, group_id, "submit", Status.DRAFT, Status.PENDING, actor_id, note)
    audit.record(
        db,
        actor_id=actor_id,
        action="submit",
        entity_type="base_timetable",
        entity_id=group_id,
        before={"status": Status.DRAFT.value},
        after={
            "status": Status.PENDING.value,
            "codes": [t.code for t in timetables],
            "constraint_set": check.constraint_set_name,
            "soft_violations": check.soft_violations,
            "score": check.score,
            "note": note,
        },
        request=request,
    )
    notify(
        db,
        users_with_role(db, "principal"),
        kind="timetable_submitted",
        title=f"TKB {levels_text(timetables)} chờ duyệt",
        body=f"{_name(db, actor_id)} trình duyệt bản {codes_text(timetables)}."
        + (f" Ghi chú: {note}" if note else ""),
        link=_link(group_id),
        exclude=[actor_id],
    )
    return check


def return_to_draft(
    db: Session,
    timetables: Sequence[BaseTimetable],
    actor_id: int,
    reason: str,
    request: Request | None = None,
) -> None:
    """HT trả lại kèm lý do: Chờ duyệt → Nháp."""
    if status_of(timetables) != Status.PENDING:
        raise conflict("Chỉ trả lại được bản đang chờ duyệt.")
    reason = reason.strip()
    if len(reason) < 3:
        raise bad_request("Nhập lý do trả lại để PHT biết cần sửa gì.")
    group_id = timetables[0].group_id
    assert group_id is not None
    for t in timetables:
        t.status = Status.DRAFT
        t.return_reason = reason
    history(db, group_id, "return", Status.PENDING, Status.DRAFT, actor_id, reason)
    audit.record(
        db,
        actor_id=actor_id,
        action="return",
        entity_type="base_timetable",
        entity_id=group_id,
        before={"status": Status.PENDING.value},
        after={"status": Status.DRAFT.value, "reason": reason},
        request=request,
    )
    first = timetables[0]
    notify(
        db,
        [first.submitted_by, first.created_by],
        kind="timetable_returned",
        title=f"TKB {levels_text(timetables)} bị trả lại",
        body=f"{_name(db, actor_id)} trả lại bản {codes_text(timetables)}. Lý do: {reason}",
        link=_link(group_id),
        exclude=[actor_id],
    )


@dataclass
class PublishItem:
    timetable_id: int
    code: str
    effective_from: date


def suggest_code(db: Session, year: SchoolYear, level: str) -> str:
    """Số hiệu gợi ý: số thứ tự TKB gốc đã ban hành của cấp trong năm + 1, vd 02/TKB-THCS."""
    count = db.scalar(
        select(func.count())
        .select_from(BaseTimetable)
        .where(
            BaseTimetable.school_year_id == year.id,
            BaseTimetable.school_level == level,
            BaseTimetable.status.in_([Status.PUBLISHED, Status.EXPIRED]),
        )
    )
    number = (count or 0) + 1
    while True:
        code = f"{number:02d}/TKB-{LEVEL_SHORT.get(level, level)}"
        if not db.scalar(
            select(BaseTimetable.id).where(
                BaseTimetable.school_year_id == year.id, BaseTimetable.code == code
            )
        ):
            return code
        number += 1


def approve(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    items: Sequence[PublishItem],
    actor_id: int,
    request: Request | None = None,
) -> list[BaseTimetable]:
    """HT duyệt và ban hành: Chờ duyệt → Đã ban hành, gán số hiệu và ngày áp dụng từng cấp.
    TKB đang ban hành cùng cấp chuyển Hết hiệu lực. Chặn khi còn vi phạm bắt buộc.
    Trả về các TKB vừa hết hiệu lực."""
    if status_of(timetables) != Status.PENDING:
        raise conflict("Chỉ duyệt được bản đang chờ duyệt.")
    by_id = {t.id: t for t in timetables}
    given = {i.timetable_id: i for i in items}
    if set(given) != set(by_id):
        raise bad_request("Cần nhập số hiệu và ngày áp dụng cho từng cấp của bản này.")
    codes = [i.code.strip() for i in items]
    if any(not c for c in codes):
        raise bad_request("Số hiệu không được để trống.")
    if len(set(codes)) != len(codes):
        raise bad_request("Số hiệu của các cấp phải khác nhau.")
    for item in items:
        code = item.code.strip()
        taken = db.scalar(
            select(BaseTimetable.id).where(
                BaseTimetable.school_year_id == year.id,
                BaseTimetable.code == code,
                BaseTimetable.id != item.timetable_id,
            )
        )
        if taken:
            raise conflict(f"Số hiệu {code} đã dùng cho TKB khác trong năm học.", "code_taken")
        if not (year.start_date <= item.effective_from <= year.end_date):
            raise bad_request("Ngày áp dụng phải nằm trong năm học.")
    require_clean(check_group(db, year, timetables, group_entries(db, timetables)), "ban hành")

    group_id = timetables[0].group_id
    assert group_id is not None
    now = _now()
    expired: list[BaseTimetable] = []
    for t in timetables:
        old = db.scalar(
            select(BaseTimetable).where(
                BaseTimetable.school_year_id == year.id,
                BaseTimetable.school_level == t.school_level,
                BaseTimetable.status == Status.PUBLISHED,
                BaseTimetable.id != t.id,
            )
        )
        item = given[t.id]
        if old is not None:
            old.status = Status.EXPIRED
            old.expired_at = now
            expired.append(old)
            if old.group_id is not None:
                history(
                    db,
                    old.group_id,
                    "expire",
                    Status.PUBLISHED,
                    Status.EXPIRED,
                    actor_id,
                    f"Thay bằng TKB {item.code.strip()}",
                )
            audit.record(
                db,
                actor_id=actor_id,
                action="expire",
                entity_type="base_timetable",
                entity_id=old.id,
                before={"status": Status.PUBLISHED.value},
                after={"status": Status.EXPIRED.value},
                request=request,
                note=f"Thay bằng TKB {item.code.strip()}",
            )
    db.flush()  # chỉ một TKB "Đã ban hành" mỗi cấp: cho bản cũ hết hiệu lực trước
    for t in timetables:
        item = given[t.id]
        before = {
            "status": t.status,
            "code": t.code,
            "effective_from": t.effective_from.isoformat(),
        }
        t.status = Status.PUBLISHED
        t.code = item.code.strip()
        t.effective_from = item.effective_from
        t.approved_by = actor_id
        t.published_at = now
        t.return_reason = None
        audit.record(
            db,
            actor_id=actor_id,
            action="publish",
            entity_type="base_timetable",
            entity_id=t.id,
            before=before,
            after={
                "status": Status.PUBLISHED.value,
                "code": t.code,
                "effective_from": t.effective_from.isoformat(),
                "replaces": [o.code for o in expired if o.school_level == t.school_level],
            },
            request=request,
        )
    history(db, group_id, "approve", Status.PENDING, Status.PUBLISHED, actor_id)
    db.flush()

    first = timetables[0]
    published_text = ", ".join(
        f"{t.code} (áp dụng từ {t.effective_from.strftime('%d/%m/%Y')})" for t in timetables
    )
    notify(
        db,
        [first.submitted_by, first.created_by],
        kind="timetable_published",
        title=f"TKB {levels_text(timetables)} đã được ban hành",
        body=f"{_name(db, actor_id)} đã duyệt và ban hành {published_text}.",
        link=_link(group_id),
        exclude=[actor_id],
    )
    teachers = {e.teacher_id for e in group_entries(db, timetables)}
    notify(
        db,
        teacher_users(db, teachers),
        kind="timetable_published",
        title=f"Có TKB gốc mới ({levels_text(timetables)})",
        body=f"Nhà trường ban hành {published_text}. Xem lịch dạy của bạn.",
        link="/tkb/cua-toi",
        exclude=[actor_id, first.submitted_by, first.created_by],
    )
    return expired


def copy_to_draft(
    db: Session,
    year: SchoolYear,
    source: BaseTimetable,
    actor_id: int,
    constraint_set_id: int | None,
    effective_from: date | None,
    request: Request | None = None,
) -> BaseTimetable:
    """Tạo bản nháp mới từ một TKB đã ban hành / hết hiệu lực để điều chỉnh (bản gốc giữ nguyên)."""
    if source.status not in (Status.PUBLISHED, Status.EXPIRED):
        raise conflict("Chỉ tạo bản nháp sửa từ TKB đã ban hành hoặc đã hết hiệu lực.")
    apply_date = effective_from or max(date.today(), source.effective_from)
    if not (year.start_date <= apply_date <= year.end_date):
        raise bad_request("Ngày áp dụng phải nằm trong năm học.")
    if constraint_set_id is not None:
        cset = db.get(ConstraintSet, constraint_set_id)
        if cset is None or cset.school_year_id != year.id:
            raise not_found("Không tìm thấy bộ điều kiện.")
        if cset.school_level and cset.school_level != source.school_level:
            raise bad_request("Bộ điều kiện không cùng cấp với TKB này.")
    base = f"NHAP-SUA-{source.code}"[:45]
    code, suffix = base, 1
    while db.scalar(
        select(BaseTimetable.id).where(
            BaseTimetable.school_year_id == year.id, BaseTimetable.code == code
        )
    ):
        suffix += 1
        code = f"{base}-{suffix}"
    draft = BaseTimetable(
        school_year_id=year.id,
        school_level=source.school_level,
        code=code,
        effective_from=apply_date,
        status=Status.DRAFT,
        note=f"Bản nháp sửa từ TKB {source.code}",
        created_by=actor_id,
        constraint_set_id=constraint_set_id,
    )
    db.add(draft)
    db.flush()
    draft.group_id = draft.id
    entries = db.scalars(
        select(BaseTimetableEntry).where(BaseTimetableEntry.timetable_id == source.id)
    ).all()
    for e in entries:
        db.add(
            BaseTimetableEntry(
                timetable_id=draft.id,
                class_id=e.class_id,
                day_of_week=e.day_of_week,
                period_id=e.period_id,
                subject_id=e.subject_id,
                teacher_id=e.teacher_id,
                room_id=e.room_id,
            )
        )
    history(db, draft.id, "create", None, Status.DRAFT, actor_id, f"Sửa từ TKB {source.code}")
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="create_draft",
        entity_type="base_timetable",
        entity_id=draft.id,
        after={
            "code": draft.code,
            "copied_from": source.code,
            "entries": len(entries),
            "effective_from": apply_date.isoformat(),
            "constraint_set_id": constraint_set_id,
        },
        request=request,
    )
    return draft


# ---------- Góp ý ----------


def add_comment(
    db: Session,
    year: SchoolYear,
    timetables: Sequence[BaseTimetable],
    actor_id: int,
    body: str,
    cell: tuple[int, int, int] | None,
    request: Request | None = None,
) -> TimetableComment:
    if status_of(timetables) not in (Status.DRAFT, Status.PENDING):
        raise conflict("Chỉ góp ý trên bản nháp hoặc bản chờ duyệt.")
    body = body.strip()
    if not body:
        raise bad_request("Nhập nội dung góp ý.")
    class_id = day = period_id = None
    if cell is not None:
        class_id, day, period_id = cell
        school_class = db.get(SchoolClass, class_id)
        period = db.get(Period, period_id)
        if (
            school_class is None
            or school_class.school_year_id != year.id
            or school_class.school_level not in levels_of(timetables)
            or period is None
            or period.school_level != school_class.school_level
        ):
            raise bad_request("Ô được góp ý không thuộc bản này.")
    group_id = timetables[0].group_id
    assert group_id is not None
    comment = TimetableComment(
        group_id=group_id,
        author_id=actor_id,
        body=body,
        class_id=class_id,
        day_of_week=day,
        period_id=period_id,
    )
    db.add(comment)
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="comment",
        entity_type="base_timetable",
        entity_id=group_id,
        after={"comment_id": comment.id, "body": body, "cell": list(cell) if cell else None},
        request=request,
    )
    first = timetables[0]
    notify(
        db,
        [first.created_by, first.submitted_by],
        kind="timetable_comment",
        title=f"Góp ý mới về TKB {codes_text(timetables)}",
        body=f"{_name(db, actor_id)}: {body[:300]}",
        link=_link(group_id),
        exclude=[actor_id],
    )
    return comment


def resolve_comment(
    db: Session,
    comment: TimetableComment,
    resolved: bool,
    actor_id: int,
    request: Request | None = None,
) -> None:
    before = comment.resolved_at is not None
    if before == resolved:
        return
    comment.resolved_at = _now() if resolved else None
    comment.resolved_by = actor_id if resolved else None
    audit.record(
        db,
        actor_id=actor_id,
        action="resolve_comment" if resolved else "reopen_comment",
        entity_type="base_timetable",
        entity_id=comment.group_id,
        before={"comment_id": comment.id, "resolved": before},
        after={"comment_id": comment.id, "resolved": resolved},
        request=request,
    )
