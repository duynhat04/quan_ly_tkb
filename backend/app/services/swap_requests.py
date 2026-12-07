"""GV đề nghị đổi giờ cho một tuần cụ thể (đã tự trao đổi với GV khác), PHT cấp đó duyệt.

- GV tạo đề nghị cho một tuần chưa qua, kéo-thả tiết CỦA MÌNH sang ô khác của cùng lớp; ô đích
  có tiết thì hai tiết đổi chỗ. Mỗi lần kéo lưu ngay thành một "lần đổi" (ops), hoàn tác được.
- Lưới GV thấy = TKB tuần (nếu đã tạo) hoặc TKB gốc của tuần đó + sự kiện + các đề nghị đã duyệt
  khác, cộng các lần đổi của đề nghị này. Chấm theo bộ điều kiện như PHT (đỏ/vàng).
- Gửi PHT: không gửi được nếu các lần đổi sinh vi phạm bắt buộc mới. GV bị đổi tiết chỉ nhận
  chuông báo (không phải bấm đồng ý, theo thống nhất 07/12/2026).
- PHT duyệt: tuần đã có TKB tuần thì áp ngay (đã chốt thì GV liên quan, GVCN nhận chuông); chưa
  có thì áp khi tạo TKB tuần. PHT trả lại kèm lý do: GV sửa rồi gửi lại.
TKB gốc không bị động tới.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models.catalog import Period, Teacher
from app.models.constraints import ConstraintSet
from app.models.enums import SwapRequestStatus, WeeklySource, WeeklyStatus
from app.models.school_year import SchoolYear
from app.models.weekly import SwapRequest, WeeklyTimetable
from app.services import weekly as wk
from app.services.notifications import notify, users_with_role
from app.services.year_index import YearIndex
from app.solver.text import DAY_NAMES

Status = SwapRequestStatus
EDITABLE = (Status.DRAFT, Status.RETURNED)


def teacher_levels(teacher: Teacher) -> list[str]:
    levels = []
    if teacher.teaches_primary:
        levels.append("primary")
    if teacher.teaches_secondary:
        levels.append("secondary")
    return levels


def link(req: SwapRequest) -> str:
    return f"/doi-gio/{req.id}"


def get(db: Session, request_id: int) -> SwapRequest:
    req = db.get(SwapRequest, request_id)
    if req is None:
        raise not_found("Không tìm thấy đề nghị đổi giờ.")
    return req


# ---------- Trạng thái tuần và các lần đổi ----------


def _approved_pending(
    db: Session,
    year: SchoolYear,
    level: str,
    week: date,
    exclude: int | None = None,
    *,
    only_pending: bool = True,
) -> list[SwapRequest]:
    """Đề nghị đã duyệt của tuần (only_pending: chỉ những đề nghị chưa áp vào TKB tuần)."""
    stmt = (
        select(SwapRequest)
        .where(
            SwapRequest.school_year_id == year.id,
            SwapRequest.school_level == level,
            SwapRequest.week_start == week,
            SwapRequest.status == Status.APPROVED,
        )
        .order_by(SwapRequest.reviewed_at, SwapRequest.id)
    )
    if only_pending:
        stmt = stmt.where(SwapRequest.applied_at.is_(None))
    if exclude is not None:
        stmt = stmt.where(SwapRequest.id != exclude)
    return list(db.scalars(stmt))


def week_state(
    db: Session, year: SchoolYear, level: str, week: date, exclude: int | None = None
) -> tuple[list[wk.Cell], WeeklyTimetable | None]:
    """Các ô của tuần trước khi áp đề nghị này."""
    weekly = wk.get_weekly(db, year.id, level, week)
    if weekly is not None:
        return wk.cells_of(db, weekly), weekly
    cells = wk.cells_from_bases(db, wk.bases_for_week(db, year, level, week))
    wk.apply_events(db, year, YearIndex.load(db, year), week, cells)
    for other in _approved_pending(db, year, level, week, exclude):
        _apply_all(cells, other)
    return cells, None


def _apply_all(cells: list[wk.Cell], req: SwapRequest) -> list[str | None]:
    """Áp lần lượt các lần đổi; lần nào không áp được thì ghi lý do (các lần khác vẫn áp)."""
    return [wk.apply_op(cells, op, swap_request_id=req.id) for op in req.ops or []]


@dataclass
class Proposal:
    before: list[wk.Cell]
    after: list[wk.Cell]
    results: list[str | None]  # từng lần đổi: None = áp được, chuỗi = lý do không áp được
    weekly: WeeklyTimetable | None

    @property
    def conflicts(self) -> list[str]:
        return [r for r in self.results if r]


def proposal(db: Session, year: SchoolYear, req: SwapRequest) -> Proposal:
    before, weekly = week_state(db, year, req.school_level, req.week_start, exclude=req.id)
    after = [replace(c) for c in before]
    results = _apply_all(after, req)
    return Proposal(before, after, results, weekly)


def partners(req: SwapRequest, prop: Proposal) -> set[int]:
    """GV khác có tiết bị đổi chỗ theo đề nghị."""
    result: set[int] = set()
    for c in prop.after:
        if c.swap_request_id == req.id and c.teacher_id not in (None, req.teacher_id):
            result.add(c.teacher_id)
    return result


def changed_classes(req: SwapRequest, prop: Proposal) -> set[int]:
    return {c.class_id for c in prop.after if c.swap_request_id == req.id}


@dataclass
class ProposalCheck:
    check: wk.WeekCheck | None
    new_hard: list[str]  # vi phạm bắt buộc mới do đề nghị này sinh ra


def check(db: Session, year: SchoolYear, req: SwapRequest, prop: Proposal) -> ProposalCheck:
    bases = wk.bases_for_week(db, year, req.school_level, req.week_start)
    cset = wk.resolve_constraint_set(db, year, req.school_level, bases)
    if prop.weekly is not None and prop.weekly.constraint_set_id is not None:
        cset = db.get(ConstraintSet, prop.weekly.constraint_set_id) or cset
    if cset is None:
        return ProposalCheck(None, [])
    ctx = wk.build_context(db, year, req.school_level, req.week_start, cset)
    before = wk.check_cells(ctx, prop.before)
    after = wk.check_cells(ctx, prop.after)
    new = sorted(after.hard_keys - before.hard_keys)
    return ProposalCheck(after, [key.split("|", 1)[1] for key in new])


# ---------- GV tạo, sửa, gửi ----------


def ensure_owner(req: SwapRequest, teacher: Teacher | None) -> Teacher:
    if teacher is None or teacher.id != req.teacher_id:
        raise forbidden("Chỉ GV tạo đề nghị mới sửa được.")
    return teacher


def ensure_editable(req: SwapRequest, today: date | None = None) -> None:
    if req.status not in EDITABLE:
        raise conflict(
            "Đề nghị đã gửi PHT, không sửa được nữa."
            if req.status == Status.SUBMITTED
            else "Đề nghị đã được duyệt, không sửa được nữa.",
            "not_editable",
        )
    if wk.day_date(req.week_start, 6) < (today or wk.today_local()):
        raise conflict("Tuần này đã qua.", "week_past")


def create(
    db: Session,
    year: SchoolYear,
    teacher: Teacher,
    level: str | None,
    week: date,
    actor_id: int,
    request: Request | None = None,
    today: date | None = None,
) -> SwapRequest:
    today = today or wk.today_local()
    week = wk.normalize_week(year, week)
    levels = teacher_levels(teacher)
    if level is None:
        if len(levels) != 1:
            raise bad_request("Chọn cấp (TH hoặc THCS) muốn đổi giờ.")
        level = levels[0]
    if level not in levels:
        raise bad_request(f"Bạn không dạy cấp {wk.level_text(level)}.")
    if wk.day_date(week, 6) < today:
        raise bad_request(f"Tuần {wk.week_text(week)} đã qua.")
    if not wk.bases_for_week(db, year, level, week):
        raise bad_request(
            f"Chưa có TKB gốc {wk.level_text(level)} áp dụng cho tuần {wk.week_text(week)}."
        )
    existing = db.scalar(
        select(SwapRequest).where(
            SwapRequest.school_year_id == year.id,
            SwapRequest.teacher_id == teacher.id,
            SwapRequest.school_level == level,
            SwapRequest.week_start == week,
            SwapRequest.status.in_([Status.DRAFT, Status.RETURNED, Status.SUBMITTED]),
        )
    )
    if existing is not None:
        raise conflict(
            f"Bạn đã có đề nghị đổi giờ cho tuần {wk.week_text(week)}. Mở đề nghị đó để sửa.",
            f"exists:{existing.id}",
        )
    req = SwapRequest(
        school_year_id=year.id,
        school_level=level,
        week_start=week,
        teacher_id=teacher.id,
        created_by=actor_id,
        status=Status.DRAFT.value,
        ops=[],
    )
    db.add(req)
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="create",
        entity_type="swap_request",
        entity_id=req.id,
        after={"level": level, "week_start": week.isoformat(), "teacher_id": teacher.id},
        request=request,
    )
    return req


def add_op(
    db: Session,
    year: SchoolYear,
    req: SwapRequest,
    teacher: Teacher | None,
    *,
    class_id: int,
    day: int,
    period_id: int,
    to_day: int,
    to_period_id: int,
    actor_id: int,
    request: Request | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    ensure_owner(req, teacher)
    today = today or wk.today_local()
    ensure_editable(req, today)
    period = db.get(Period, to_period_id)
    if (
        period is None
        or period.school_year_id != year.id
        or period.school_level != req.school_level
    ):
        raise bad_request(f"Tiết này không thuộc khung tiết {wk.level_text(req.school_level)}.")
    if (day, period_id) == (to_day, to_period_id):
        raise bad_request("Tiết đã ở đúng ô này.")
    for d in (day, to_day):
        if not 1 <= d <= 6:
            raise bad_request("Thứ không hợp lệ.")
        if wk.day_date(req.week_start, d) < today:
            raise bad_request(
                f"{DAY_NAMES.get(d, d)} ({wk.fmt(wk.day_date(req.week_start, d))}) đã qua, "
                "không đổi được."
            )
    prop = proposal(db, year, req)
    src = wk.occupant(prop.after, class_id, day, period_id)
    if src is None:
        raise not_found("Ô này không có tiết nào.")
    if src.teacher_id != req.teacher_id:
        raise forbidden(
            "Chỉ chuyển được tiết của chính bạn. Muốn đổi với GV khác thì kéo tiết của "
            "bạn vào ô của GV đó."
        )
    op = {
        "class_id": class_id,
        "day": day,
        "period_id": period_id,
        "subject_id": src.subject_id,
        "teacher_id": src.teacher_id,
        "to_day": to_day,
        "to_period_id": to_period_id,
    }
    req.ops = [*(req.ops or []), op]
    if req.status == Status.RETURNED:
        req.status = Status.DRAFT.value
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="move",
        entity_type="swap_request",
        entity_id=req.id,
        after={"op": op},
        request=request,
    )
    return op


def undo_op(
    db: Session,
    req: SwapRequest,
    teacher: Teacher | None,
    actor_id: int,
    request: Request | None = None,
) -> dict[str, Any]:
    ensure_owner(req, teacher)
    ensure_editable(req)
    if not req.ops:
        raise bad_request("Chưa có lần đổi nào để hoàn tác.")
    ops = list(req.ops)
    op = ops.pop()
    req.ops = ops
    db.flush()
    audit.record(
        db,
        actor_id=actor_id,
        action="undo",
        entity_type="swap_request",
        entity_id=req.id,
        before={"op": op},
        request=request,
    )
    return op


def set_note(db: Session, req: SwapRequest, teacher: Teacher | None, note: str | None) -> None:
    ensure_owner(req, teacher)
    ensure_editable(req)
    req.note = (note or "").strip() or None


def submit(
    db: Session,
    year: SchoolYear,
    req: SwapRequest,
    teacher: Teacher | None,
    note: str | None,
    actor_id: int,
    request: Request | None = None,
) -> int:
    owner = ensure_owner(req, teacher)
    ensure_editable(req)
    if note is not None:
        req.note = note.strip() or None
    if not req.ops:
        raise bad_request("Chưa có lần đổi nào. Kéo tiết của bạn sang ô khác rồi mới gửi.")
    prop = proposal(db, year, req)
    if prop.conflicts:
        raise conflict(
            "Có lần đổi không còn áp được vì TKB tuần đã thay đổi: hoàn tác lần đó rồi làm lại.",
            "op_conflict",
        )
    result = check(db, year, req, prop)
    if result.new_hard:
        raise conflict(
            f"Đề nghị sinh {len(result.new_hard)} vi phạm điều kiện bắt buộc (ô đỏ), "
            "chưa gửi được. Hoàn tác hoặc chọn ô khác.",
            "hard_violations",
        )
    req.status = Status.SUBMITTED.value
    req.submitted_at = datetime.now(UTC)
    req.return_reason = None
    index = YearIndex.load(db, year)
    lines = "; ".join(wk.op_text(index, op) for op in req.ops)[:400]
    title_week = f"tuần {wk.week_text(req.week_start)} ({wk.level_text(req.school_level)})"
    sent = notify(
        db,
        users_with_role(db, "vice_principal", req.school_level),
        kind="swap_submitted",
        title=f"{owner.full_name} đề nghị đổi giờ {title_week}",
        body=lines,
        link=link(req),
        exclude=[actor_id],
    )
    partner_users = wk._teacher_users(db, partners(req, prop))
    notify(
        db,
        partner_users.values(),
        kind="swap_partner",
        title=f"{owner.full_name} đề nghị đổi giờ với bạn – {title_week}",
        body=f"{lines}. Đề nghị đã gửi PHT duyệt; bạn không cần làm gì thêm.",
        link=link(req),
        exclude=[actor_id],
    )
    audit.record(
        db,
        actor_id=actor_id,
        action="submit",
        entity_type="swap_request",
        entity_id=req.id,
        after={"ops": req.ops, "note": req.note},
        request=request,
    )
    return sent


def delete(
    db: Session, req: SwapRequest, teacher: Teacher | None, actor_id: int, request: Request | None
) -> None:
    ensure_owner(req, teacher)
    if req.status not in EDITABLE:
        raise conflict("Chỉ xóa được đề nghị chưa gửi hoặc bị trả lại.", "not_editable")
    audit.record(
        db,
        actor_id=actor_id,
        action="delete",
        entity_type="swap_request",
        entity_id=req.id,
        before={"ops": req.ops, "status": req.status},
        request=request,
    )
    db.delete(req)
    db.flush()


# ---------- PHT duyệt / trả lại ----------


def approve(
    db: Session,
    year: SchoolYear,
    req: SwapRequest,
    actor_id: int,
    request: Request | None = None,
) -> bool:
    """Duyệt. Trả về True nếu đã áp ngay vào TKB tuần (tuần đã có TKB tuần)."""
    if req.status != Status.SUBMITTED:
        raise conflict("Chỉ duyệt được đề nghị đang chờ duyệt.", "not_submitted")
    prop = proposal(db, year, req)
    if prop.conflicts:
        raise conflict(
            "TKB tuần đã thay đổi sau khi GV đề nghị nên không áp được. Trả lại để GV làm lại.",
            "op_conflict",
        )
    now = datetime.now(UTC)
    applied = False
    weekly = prop.weekly
    if weekly is not None:
        wk.ensure_editable(weekly)
        changed = [c for c in prop.after if c.swap_request_id == req.id]
        changed_ids = {c.id for c in changed}
        before = [c.content() for c in prop.before if c.id in changed_ids]
        wk.sync_rows(db, weekly, prop.after)
        req.applied_at = now
        applied = True
        audit.record(
            db,
            actor_id=actor_id,
            action="update",
            entity_type="weekly_timetable",
            entity_id=weekly.id,
            before={"cells": before},
            after={"cells": [c.content() for c in changed]},
            request=request,
            note=f"Áp đề nghị đổi giờ #{req.id}",
        )
        if weekly.status == WeeklyStatus.PUBLISHED:
            weekly.changed_after_publish_at = now
            wk.notify_changed(db, year, weekly, before, changed)
    req.status = Status.APPROVED.value
    req.reviewed_by = actor_id
    req.reviewed_at = now
    owner = db.get(Teacher, req.teacher_id)
    week_label = f"tuần {wk.week_text(req.week_start)}"
    users = wk._teacher_users(db, {req.teacher_id} | partners(req, prop))
    index = YearIndex.load(db, year)
    homerooms = {
        index.classes[c].homeroom_teacher_id
        for c in changed_classes(req, prop)
        if c in index.classes and index.classes[c].homeroom_teacher_id
    }
    notify(
        db,
        [users.get(req.teacher_id)],
        kind="swap_approved",
        title=f"Đề nghị đổi giờ {week_label} đã được duyệt",
        body="Đã cập nhật vào TKB tuần."
        if applied
        else "Sẽ được đưa vào khi tạo TKB tuần đó (8h sáng thứ Sáu tuần trước).",
        link=link(req),
        exclude=[actor_id],
    )
    others = [u for t, u in users.items() if t != req.teacher_id]
    others += list(wk._teacher_users(db, homerooms).values())
    notify(
        db,
        others,
        kind="swap_approved",
        title=f"Đổi giờ {week_label}: đề nghị của {owner.full_name if owner else 'GV'} đã duyệt",
        body="; ".join(wk.op_text(index, op) for op in req.ops)[:400],
        link=f"/tkb/cua-toi?tuan={req.week_start.isoformat()}",
        exclude=[actor_id, users.get(req.teacher_id)],
    )
    audit.record(
        db,
        actor_id=actor_id,
        action="approve",
        entity_type="swap_request",
        entity_id=req.id,
        before={"status": Status.SUBMITTED.value},
        after={"status": Status.APPROVED.value, "applied": applied, "ops": req.ops},
        request=request,
    )
    return applied


def return_(
    db: Session,
    req: SwapRequest,
    reason: str,
    actor_id: int,
    request: Request | None = None,
) -> None:
    if req.status != Status.SUBMITTED:
        raise conflict("Chỉ trả lại được đề nghị đang chờ duyệt.", "not_submitted")
    reason = reason.strip()
    if len(reason) < 3:
        raise bad_request("Ghi rõ lý do trả lại để GV biết cần sửa gì.")
    req.status = Status.RETURNED.value
    req.return_reason = reason
    req.reviewed_by = actor_id
    req.reviewed_at = datetime.now(UTC)
    users = wk._teacher_users(db, [req.teacher_id])
    notify(
        db,
        users.values(),
        kind="swap_returned",
        title=f"Đề nghị đổi giờ tuần {wk.week_text(req.week_start)} bị trả lại",
        body=f"Lý do: {reason}"[:500],
        link=link(req),
        exclude=[actor_id],
    )
    audit.record(
        db,
        actor_id=actor_id,
        action="return",
        entity_type="swap_request",
        entity_id=req.id,
        after={"status": Status.RETURNED.value, "reason": reason},
        request=request,
    )


# ---------- Khi tạo TKB tuần ----------


def apply_approved(
    db: Session, year: SchoolYear, level: str, week: date, cells: list[wk.Cell]
) -> tuple[list[int], list[str]]:
    """Áp mọi đề nghị đã duyệt của tuần vào các ô đang tạo (tạo lại bản nháp thì áp lại).
    Đề nghị nào có lần đổi không áp được thì bỏ qua cả đề nghị (ghi lại để PHT biết)."""
    applied: list[int] = []
    skipped: list[str] = []
    index = YearIndex.load(db, year)
    for req in _approved_pending(db, year, level, week, only_pending=False):
        trial = [replace(c) for c in cells]
        results = _apply_all(trial, req)
        if any(results):
            owner = index.teachers.get(req.teacher_id)
            skipped.append(
                f"Đề nghị #{req.id} của {owner.full_name if owner else 'GV'}: "
                f"{next(r for r in results if r)}"
            )
            continue
        cells[:] = trial
        applied.append(req.id)
    return applied, skipped


def mark_applied(
    db: Session, year: SchoolYear, level: str, week: date, applied_ids: Sequence[int]
) -> None:
    if not applied_ids:
        return
    now = datetime.now(UTC)
    for req in db.scalars(select(SwapRequest).where(SwapRequest.id.in_(list(applied_ids)))):
        req.applied_at = now


def source_label(source: str) -> str:
    return {
        WeeklySource.BASE.value: "TKB gốc",
        WeeklySource.AUTO.value: "Tự đổi khi tạo TKB tuần",
        WeeklySource.EVENT.value: "Sự kiện",
        WeeklySource.MANUAL.value: "PHT sửa",
        WeeklySource.SWAP_REQUEST.value: "Đề nghị đổi giờ",
    }.get(source, source)
