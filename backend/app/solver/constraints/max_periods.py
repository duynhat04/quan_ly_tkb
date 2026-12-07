"""Số tiết tối đa mỗi ngày / buổi của một lớp hoặc một GV."""

from collections import defaultdict
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import day_text, session_text
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, labels, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Placed, Problem, Slot
from app.solver.text import Names, scope_suffix, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel

GroupKey = tuple[int, str]  # (thứ, buổi); buổi = "" khi tính theo ngày


def _key(params: "Params", slot: Slot) -> GroupKey:
    return (slot.day, slot.session if params.unit == "session" else "")


def _when(key: GroupKey) -> str:
    day, session = key
    return f"{session_text(session)} {day_text(day)}" if session else day_text(day)


def _counted(spec: ConstraintSpec, slot: Slot) -> bool:
    return spec.time.is_empty() or slot.matches(spec.time)


def _entities(spec: ConstraintSpec, problem: Problem) -> list[int]:
    assert isinstance(spec.params, Params)
    if spec.params.per == "class":
        return problem.classes_in(spec.scope)
    return problem.teachers_in(spec.scope)


UNIT = {"day": "ngày", "session": "buổi"}
PER = {"class": "lớp", "teacher": "GV"}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max: int = Field(7, ge=1, le=12, title="Tối đa (tiết)")
    unit: Literal["day", "session"] = Field(
        "day", title="Tính theo", json_schema_extra=labels(**UNIT)
    )
    per: Literal["class", "teacher"] = Field(
        "class", title="Áp dụng cho từng", json_schema_extra=labels(**PER)
    )


@register
class MaxPeriods(ConstraintPlugin):
    code = "max_periods"
    name = "Số tiết tối đa mỗi ngày / buổi"
    description = (
        "Giới hạn số tiết của mỗi lớp (hoặc mỗi GV) trong một ngày hoặc một buổi. "
        "Chọn thời gian nếu chỉ tính một phần, ví dụ chỉ buổi chiều."
    )
    example = "Lớp 1–2: tối đa 7 tiết/ngày, buổi chiều tối đa 3 tiết"
    Params = Params
    scope_kinds = frozenset({"levels", "grades", "class_ids", "teacher_ids", "department_ids"})
    time_mode = TimeMode.OPTIONAL
    sort_order = 10

    def validate(self, spec: ConstraintSpec) -> list[str]:
        assert isinstance(spec.params, Params)
        if spec.params.per == "class" and spec.scope.kinds() & {"teacher_ids", "department_ids"}:
            return ["Tính theo lớp thì phạm vi chọn cấp, khối hoặc lớp (không chọn GV, tổ)."]
        return []

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        p = spec.params
        text = (
            f"Mỗi {PER[p.per]}{scope_suffix(spec.scope, names)} tối đa {p.max} tiết "
            f"mỗi {UNIT[p.unit]}"
        )
        if not spec.time.is_empty():
            text += f", chỉ tính {time_text(spec.time)}"
        return text

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        p = spec.params
        for entity in _entities(spec, model.p):
            groups: dict[GroupKey, list] = defaultdict(list)
            fixed: dict[GroupKey, int] = defaultdict(int)
            if p.per == "class":
                for _, slot, var in model.class_items(entity):
                    if _counted(spec, slot):
                        groups[_key(p, slot)].append(var)
            else:
                items, busy = model.teacher_items(entity)
                for slot, var in items:
                    if _counted(spec, slot):
                        groups[_key(p, slot)].append(var)
                for slot in busy:
                    if _counted(spec, slot):
                        fixed[_key(p, slot)] += 1
            for key, terms in groups.items():
                model.le(spec, terms, p.max - fixed[key])

    def _items(self, spec: ConstraintSpec, ctx: EvalContext, entity: int) -> list[Placed]:
        assert isinstance(spec.params, Params)
        if spec.params.per == "class":
            return ctx.by_class.get(entity, [])
        return ctx.by_teacher.get(entity, [])

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        assert isinstance(spec.params, Params)
        p = spec.params
        ev = Evaluation()
        for entity in _entities(spec, ctx.p):
            groups: dict[GroupKey, list[Placed]] = defaultdict(list)
            for item in self._items(spec, ctx, entity):
                slot = ctx.slot(item)
                if _counted(spec, slot):
                    groups[_key(p, slot)].append(item)
            who = ctx.p.class_text(entity) if p.per == "class" else ctx.p.teacher_text(entity)
            for key, items in sorted(groups.items()):
                ev.check(
                    len(items) <= p.max,
                    Violation(
                        f"{who} có {len(items)} tiết {_when(key)} (tối đa {p.max})",
                        [ctx.cell(x) for x in items],
                        class_id=entity if p.per == "class" else None,
                        teacher_id=entity if p.per == "teacher" else None,
                    ),
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        """Lớp/GV có nhiều tiết hơn số chỗ điều kiện cho phép (theo các ô còn được phép)."""
        assert isinstance(spec.params, Params)
        if not spec.is_required:
            return
        p = spec.params
        for entity in _entities(spec, ctx.p):
            if p.per == "class":
                lessons = [x for x in ctx.p.lessons if x.class_id == entity]
                who = ctx.p.class_text(entity)
            else:
                lessons = [x for x in ctx.p.lessons if x.teacher_id == entity]
                who = ctx.p.teacher_text(entity)
            slots = {ctx.p.slot[s] for x in lessons for s in ctx.domains[x.id]}
            groups: dict[GroupKey, int] = defaultdict(int)
            free = 0
            for slot in slots:
                if _counted(spec, slot):
                    groups[_key(p, slot)] += 1
                else:
                    free += 1
            supply = free + sum(min(p.max, n) for n in groups.values())
            demand = sum(x.count for x in lessons)
            if demand > supply:
                ctx.error(
                    f"{who} có {demand} tiết/tuần nhưng {ctx.quote(spec)} chỉ cho xếp tối đa "
                    f"{supply} tiết trong các ô còn được phép.",
                    "Nới điều kiện này hoặc các điều kiện cấm ô của "
                    f"{'lớp' if p.per == 'class' else 'GV'} này, hoặc giảm phân công.",
                    [spec],
                )
