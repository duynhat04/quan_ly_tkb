"""Nghiệp vụ bộ điều kiện xếp TKB: kiểm tra hợp lệ, viết thành câu, phân quyền theo cấp,
đồng bộ lịch bận GV đã duyệt vào bộ, sao chép bộ."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import AppError
from app.core.permissions import Perm, Principal
from app.models.constraints import (
    Constraint,
    ConstraintSet,
    ConstraintType,
    TeacherAvailability,
)
from app.models.enums import (
    DEFAULT_WEIGHTS,
    ApprovalStatus,
    ConstraintSource,
    ReasonVisibility,
    Recurrence,
    Strength,
    ValidityKind,
)
from app.models.school_year import SchoolYear
from app.services.year_index import YearIndex
from app.solver.constraints import ConstraintSpec, TimeMode, get_plugin, plugins
from app.solver.spec import SCOPE_KIND_LABELS, Scope, TimeSpec
from app.solver.text import Names

HIDDEN_REASON = "(ẩn – chỉ PHT, HT xem)"

# ---------- Danh mục loại điều kiện ----------


def sync_constraint_types(db: Session) -> None:
    """Đưa danh sách plugin trong mã nguồn vào bảng constraint_types (thêm/cập nhật)."""
    existing = {t.code: t for t in db.scalars(select(ConstraintType))}
    seen = set()
    for plugin in plugins():
        seen.add(plugin.code)
        values = {
            "name": plugin.name,
            "description": plugin.description,
            "example": plugin.example,
            "params_schema": plugin.params_schema(),
            "scope_kinds": sorted(plugin.scope_kinds),
            "time_mode": plugin.time_mode.value,
            "strengths": [s.value for s in Strength if s in plugin.strengths],
            "sort_order": plugin.sort_order,
            "is_available": True,
        }
        row = existing.get(plugin.code)
        if row is None:
            db.add(ConstraintType(code=plugin.code, **values))
        elif any(getattr(row, k) != v for k, v in values.items()):
            for key, value in values.items():
                setattr(row, key, value)
    for code, row in existing.items():
        if code not in seen and row.is_available:
            row.is_available = False
    db.flush()


# ---------- Kiểm tra một điều kiện ----------


class ConstraintData(BaseModel):
    """Dữ liệu một điều kiện gửi lên từ biểu mẫu hoặc dòng Excel."""

    type_code: str
    scope: dict[str, Any] = {}
    time: dict[str, Any] = {}
    params: dict[str, Any] = {}
    strength: Strength = Strength.REQUIRED
    weight: int | None = None
    valid_kind: ValidityKind = ValidityKind.YEAR
    valid_from: date | None = None
    valid_to: date | None = None
    reason: str | None = None
    reason_visibility: ReasonVisibility = ReasonVisibility.ALL
    is_enabled: bool = True
    is_locked: bool = False


def _translate(exc: ValidationError, titles: dict[str, str] | None = None) -> list[str]:
    """Lỗi Pydantic thành câu tiếng Việt."""
    messages = []
    for error in exc.errors():
        loc = error.get("loc") or ()
        name = str(loc[0]) if loc else ""
        label = (titles or {}).get(name, name)
        kind = error.get("type", "")
        ctx = error.get("ctx") or {}
        if kind == "value_error":
            text = str(ctx.get("error", error.get("msg", "")))
        elif kind in ("greater_than_equal", "greater_than"):
            text = f"phải từ {ctx.get('ge', ctx.get('gt'))} trở lên"
        elif kind in ("less_than_equal", "less_than"):
            text = f"tối đa {ctx.get('le', ctx.get('lt'))}"
        elif kind.startswith("int_"):
            text = "phải là số nguyên"
        elif kind == "literal_error":
            text = "giá trị không hợp lệ"
        elif kind == "extra_forbidden":
            text = "không có trong mẫu của loại điều kiện này"
        elif kind == "missing":
            text = "còn thiếu"
        else:
            text = str(error.get("msg", ""))
        messages.append(f"{label}: {text}" if label else text)
    return messages


def _titles(model: type[BaseModel]) -> dict[str, str]:
    return {name: info.title or name for name, info in model.model_fields.items()}


@dataclass
class Checked:
    spec: ConstraintSpec | None
    errors: list[str] = field(default_factory=list)
    levels: set[str] = field(default_factory=set)


def check_constraint(
    index: YearIndex, data: ConstraintData, set_level: str | None = None
) -> Checked:
    """Kiểm tra đủ mọi lỗi của một điều kiện (để báo hết một lần)."""
    errors: list[str] = []
    plugin = get_plugin(data.type_code)
    if plugin is None:
        return Checked(None, [f"Không có loại điều kiện '{data.type_code}'."])

    try:
        scope = Scope.model_validate(data.scope or {})
    except ValidationError as exc:
        errors += ["Áp dụng cho – " + m for m in _translate(exc)]
        scope = Scope()
    not_allowed = scope.kinds() - set(plugin.scope_kinds)
    if not_allowed:
        names = ", ".join(SCOPE_KIND_LABELS[k] for k in sorted(not_allowed))
        errors.append(f'Loại "{plugin.name}" không áp dụng theo: {names}.')
    errors += index.missing(scope)

    try:
        time = TimeSpec.model_validate(data.time or {})
    except ValidationError as exc:
        errors += ["Thời gian – " + m for m in _translate(exc)]
        time = TimeSpec()
    if plugin.time_mode == TimeMode.REQUIRED and time.is_empty():
        errors.append("Chọn thời gian (thứ, buổi, tiết hoặc giờ) cho điều kiện này.")
    if plugin.time_mode == TimeMode.NONE and not time.is_empty():
        errors.append(f'Loại "{plugin.name}" không dùng thời gian; hãy bỏ chọn thời gian.')

    try:
        params = plugin.parse_params(data.params)
    except ValidationError as exc:
        errors += ["Tham số – " + m for m in _translate(exc, _titles(plugin.Params))]
        params = plugin.Params.model_construct()

    strength = data.strength
    if strength not in plugin.strengths:
        allowed = "bắt buộc" if strength != Strength.REQUIRED else "ưu tiên"
        errors.append(f'Loại "{plugin.name}" chỉ dùng mức {allowed}.')
    if strength == Strength.REQUIRED:
        weight = 0
    else:
        weight = DEFAULT_WEIGHTS[strength] if data.weight is None else data.weight
        if not 1 <= weight <= 1000:
            errors.append("Trọng số phải từ 1 đến 1000.")

    year = index.year
    if data.valid_kind == ValidityKind.RANGE:
        if data.valid_from is None or data.valid_to is None:
            errors.append("Hiệu lực theo khoảng ngày cần cả ngày bắt đầu và ngày kết thúc.")
        elif data.valid_to < data.valid_from:
            errors.append("Ngày kết thúc hiệu lực phải sau ngày bắt đầu.")
    elif (
        data.valid_kind in (ValidityKind.SEMESTER1, ValidityKind.SEMESTER2)
        and year.semester2_start is None
    ):
        errors.append(
            "Năm học chưa có ngày bắt đầu học kỳ II (khai báo ở trang Năm học) "
            "nên chưa chọn hiệu lực theo học kỳ được."
        )

    spec = ConstraintSpec(
        type_code=plugin.code,
        scope=scope,
        time=time,
        params=params,
        strength=strength.value,
        weight=weight,
    )
    if not errors:
        errors += plugin.validate(spec)
    levels = index.touched_levels(scope)
    if not levels:
        errors.append(
            "Phạm vi đã chọn không có lớp, GV hay môn nào chung (ví dụ khối 1 và lớp 6A)."
        )
    elif set_level and set_level not in levels:
        errors.append("Bộ điều kiện này của một cấp; phạm vi đã chọn thuộc cấp khác.")
    return Checked(spec if not errors else None, errors, levels)


def validity_range(year: SchoolYear, c: Any) -> tuple[date, date]:
    """Khoảng ngày hiệu lực thực tế của một điều kiện."""
    kind = c.valid_kind
    if kind == ValidityKind.RANGE and c.valid_from and c.valid_to:
        return c.valid_from, c.valid_to
    if kind == ValidityKind.SEMESTER1 and year.semester2_start:
        return year.start_date, date.fromordinal(year.semester2_start.toordinal() - 1)
    if kind == ValidityKind.SEMESTER2 and year.semester2_start:
        return year.semester2_start, year.end_date
    return year.start_date, year.end_date


def spec_of(c: Constraint) -> ConstraintSpec | None:
    """Điều kiện trong CSDL thành ConstraintSpec (None nếu loại không còn hoặc dữ liệu hỏng)."""
    plugin = get_plugin(c.type_code)
    if plugin is None:
        return None
    try:
        return ConstraintSpec(
            type_code=c.type_code,
            scope=Scope.model_validate(c.scope or {}),
            time=TimeSpec.model_validate(c.time or {}),
            params=plugin.parse_params(c.params),
            strength=c.strength,
            weight=c.weight,
            id=c.id,
        )
    except ValidationError:
        return None


def describe(c: Constraint, names: Names) -> str:
    spec = spec_of(c)
    plugin = get_plugin(c.type_code)
    if spec is None or plugin is None:
        return f"(Điều kiện loại '{c.type_code}' không đọc được – hãy sửa hoặc xóa)"
    return plugin.describe(spec, names)


# ---------- Quyền sửa ----------


def can_edit_set(principal: Principal, cset: ConstraintSet) -> bool:
    if not principal.has(Perm.CONSTRAINTS_WRITE):
        return False
    if cset.school_level is None:
        return bool(principal.managed_levels)
    return cset.school_level in principal.managed_levels


def can_edit_constraint(
    principal: Principal, cset: ConstraintSet, c: Constraint, levels: set[str]
) -> bool:
    """PHT sửa điều kiện chạm tới cấp mình; điều kiện khóa (quy định Bộ) chỉ HT, Quản trị."""
    if c.is_locked:
        return principal.has(Perm.CONSTRAINTS_LOCKED)
    if not can_edit_set(principal, cset):
        return False
    return bool(levels & principal.managed_levels)


def can_edit_proposal(principal: Principal, c: Constraint) -> bool:
    return (
        c.approval_status == ApprovalStatus.PENDING
        and c.proposed_by == principal.user.id
        and principal.has(Perm.CONSTRAINTS_PROPOSE)
    )


def proposal_scope_errors(principal: Principal, index: YearIndex, scope: Scope) -> list[str]:
    """Tổ trưởng chỉ đề xuất điều kiện cho tổ mình (chọn tổ hoặc GV trong tổ)."""
    teacher = principal.teacher
    if teacher is None or teacher.department_id is None:
        return ["Bạn chưa thuộc tổ chuyên môn nào nên chưa đề xuất được điều kiện."]
    own = teacher.department_id
    members = index.department_teacher_ids(own)
    ok_department = scope.department_ids in ([], [own])
    ok_teachers = set(scope.teacher_ids) <= members
    if not (scope.department_ids or scope.teacher_ids) or not ok_department or not ok_teachers:
        return ["Tổ trưởng chỉ đề xuất điều kiện cho tổ mình (chọn tổ hoặc GV trong tổ)."]
    return []


# ---------- Ghi một điều kiện ----------


def apply_data(c: Constraint, data: ConstraintData, spec: ConstraintSpec) -> None:
    c.type_code = spec.type_code
    c.scope = spec.scope.model_dump(exclude_defaults=True)
    c.time = spec.time.model_dump(exclude_defaults=True)
    c.params = spec.params.model_dump()
    c.strength = spec.strength
    c.weight = spec.weight
    c.valid_kind = data.valid_kind.value
    c.valid_from = data.valid_from if data.valid_kind == ValidityKind.RANGE else None
    c.valid_to = data.valid_to if data.valid_kind == ValidityKind.RANGE else None
    c.reason = (data.reason or "").strip() or None
    c.reason_visibility = data.reason_visibility.value
    c.is_enabled = data.is_enabled


def audit_snapshot(c: Constraint) -> dict[str, Any]:
    data = audit.snapshot(c)
    if c.reason and c.reason_visibility == ReasonVisibility.MANAGERS:
        data["reason"] = HIDDEN_REASON
    return data


def next_sort_order(db: Session, set_id: int) -> int:
    orders = db.scalars(select(Constraint.sort_order).where(Constraint.set_id == set_id)).all()
    return (max(orders) + 10) if orders else 10


# ---------- Lịch bận GV → điều kiện ----------


def availability_values(year: SchoolYear, item: TeacherAvailability) -> dict[str, Any]:
    """Điều kiện tương ứng một mục lịch bận đã duyệt: bắt buộc → Không xếp vào,
    ưu tiên → Tránh vị trí; chỉ áp cho GV đó."""
    time = dict(item.time or {})
    if TimeSpec.model_validate(time).is_empty():
        time = {"sessions": ["morning", "afternoon"]}  # cả ngày
    if item.recurrence == Recurrence.DATED or item.date_from or item.date_to:
        valid_kind = ValidityKind.RANGE.value
        valid_from = item.date_from or year.start_date
        valid_to = item.date_to or year.end_date
    else:
        valid_kind, valid_from, valid_to = ValidityKind.YEAR.value, None, None
    required = item.strength == Strength.REQUIRED
    return {
        "type_code": "forbid_slots" if required else "avoid_slots",
        "scope": {"teacher_ids": [item.teacher_id]},
        "time": time,
        "params": {},
        "strength": item.strength,
        "weight": 0 if required else (item.weight or DEFAULT_WEIGHTS[Strength(item.strength)]),
        "valid_kind": valid_kind,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "reason": None,  # lý do nằm ở mục lịch bận, chỉ PHT/HT xem
        "reason_visibility": ReasonVisibility.MANAGERS.value,
        "source": ConstraintSource.AVAILABILITY.value,
        "approval_status": ApprovalStatus.APPROVED.value,
    }


def _set_accepts(cset: ConstraintSet, index: YearIndex, teacher_id: int) -> bool:
    if cset.school_level is None:
        return True
    teacher = index.teachers.get(teacher_id)
    return teacher is not None and cset.school_level in index.teacher_levels(teacher)


def sync_availability(
    db: Session, year: SchoolYear, item: TeacherAvailability, index: YearIndex | None = None
) -> int:
    """Đưa một mục lịch bận vào mọi bộ điều kiện có "tự lấy lịch bận" (hoặc gỡ ra nếu chưa duyệt).

    Giữ nguyên trạng thái bật/tắt PHT đã chọn. Trả về số điều kiện đã thêm/cập nhật.
    """
    existing = {
        c.set_id: c
        for c in db.scalars(select(Constraint).where(Constraint.availability_id == item.id))
    }
    if item.status != ApprovalStatus.APPROVED:
        for c in existing.values():
            db.delete(c)
        db.flush()
        return 0
    sync_constraint_types(db)
    index = index or YearIndex.load(db, year)
    values = availability_values(year, item)
    sets = db.scalars(
        select(ConstraintSet).where(
            ConstraintSet.school_year_id == year.id, ConstraintSet.include_availability.is_(True)
        )
    ).all()
    changed = 0
    for cset in sets:
        c = existing.pop(cset.id, None)
        if not _set_accepts(cset, index, item.teacher_id):
            if c is not None:
                db.delete(c)
            continue
        if c is None:
            c = Constraint(
                set_id=cset.id,
                availability_id=item.id,
                sort_order=next_sort_order(db, cset.id),
                created_by=item.reviewed_by,
            )
            db.add(c)
        for key, value in values.items():
            setattr(c, key, value)
        changed += 1
    for c in existing.values():  # bộ đã tắt "tự lấy lịch bận"
        db.delete(c)
    db.flush()
    return changed


def pull_availability(db: Session, year: SchoolYear, cset: ConstraintSet) -> int:
    """Bộ mới tạo: lấy mọi lịch bận đã duyệt của năm học vào bộ."""
    if not cset.include_availability:
        return 0
    sync_constraint_types(db)
    index = YearIndex.load(db, year)
    items = db.scalars(
        select(TeacherAvailability).where(
            TeacherAvailability.school_year_id == year.id,
            TeacherAvailability.status == ApprovalStatus.APPROVED,
        )
    ).all()
    count = 0
    order = next_sort_order(db, cset.id)
    for item in items:
        if not _set_accepts(cset, index, item.teacher_id):
            continue
        c = Constraint(set_id=cset.id, availability_id=item.id, sort_order=order)
        for key, value in availability_values(year, item).items():
            setattr(c, key, value)
        db.add(c)
        order += 10
        count += 1
    db.flush()
    return count


# ---------- Sao chép bộ ----------

_REMAP = (
    ("class_ids", "classes"),
    ("subject_ids", "subjects"),
    ("teacher_ids", "teachers"),
    ("department_ids", "departments"),
    ("room_ids", "rooms"),
)


def copy_set(
    db: Session,
    source: ConstraintSet,
    target_year: SchoolYear,
    name: str,
    actor_id: int,
) -> tuple[ConstraintSet, list[str]]:
    """Sao chép bộ điều kiện (cùng năm hoặc sang năm học khác, đổi mã theo mã danh mục)."""
    notes: list[str] = []
    sync_constraint_types(db)
    same_year = source.school_year_id == target_year.id
    copy = ConstraintSet(
        school_year_id=target_year.id,
        name=name,
        school_level=source.school_level,
        description=source.description,
        is_template=False,
        include_availability=source.include_availability,
        copied_from_id=source.id,
        created_by=actor_id,
    )
    db.add(copy)
    db.flush()
    mapping: dict[str, dict[int, int]] = {}
    if not same_year:
        source_year = db.get(SchoolYear, source.school_year_id)
        assert source_year is not None
        old, new = YearIndex.load(db, source_year), YearIndex.load(db, target_year)
        for _kind, attr in _REMAP:
            new_by_code = {obj.code: i for i, obj in getattr(new, attr).items()}
            mapping[attr] = {
                i: new_by_code[obj.code]
                for i, obj in getattr(old, attr).items()
                if obj.code in new_by_code
            }
    for c in source.constraints:
        if c.availability_id is not None and not same_year:
            continue  # lịch bận thuộc năm học cũ
        if c.approval_status != ApprovalStatus.APPROVED:
            continue
        scope = dict(c.scope or {})
        enabled = c.is_enabled
        if not same_year:
            for kind, attr in _REMAP:
                ids = scope.get(kind) or []
                mapped = [mapping[attr][i] for i in ids if i in mapping[attr]]
                if len(mapped) != len(ids):
                    enabled = False
                    notes.append(
                        f"Điều kiện #{c.id}: có {SCOPE_KIND_LABELS[kind].lower()} không còn trong "
                        "năm học mới – đã bỏ đối tượng đó và tắt điều kiện để bạn kiểm tra lại."
                    )
                if ids:
                    scope[kind] = mapped
            scope = {k: v for k, v in scope.items() if v}
        db.add(
            Constraint(
                set_id=copy.id,
                type_code=c.type_code,
                scope=scope,
                time=dict(c.time or {}),
                params=dict(c.params or {}),
                strength=c.strength,
                weight=c.weight,
                valid_kind=c.valid_kind if same_year else ValidityKind.YEAR.value,
                valid_from=c.valid_from if same_year else None,
                valid_to=c.valid_to if same_year else None,
                reason=c.reason,
                reason_visibility=c.reason_visibility,
                is_enabled=enabled,
                is_locked=c.is_locked,
                source=c.source,
                availability_id=c.availability_id if same_year else None,
                sort_order=c.sort_order,
                created_by=actor_id,
            )
        )
    db.flush()
    if not same_year:
        pull_availability(db, target_year, copy)
    return copy, notes


def raise_errors(errors: list[str]) -> None:
    if errors:
        raise AppError(
            400,
            errors[0] if len(errors) == 1 else "Điều kiện chưa hợp lệ.",
            "invalid_constraint",
            {"errors": errors},
        )
