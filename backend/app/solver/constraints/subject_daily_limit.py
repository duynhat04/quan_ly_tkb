"""Giới hạn số tiết của một môn trong một ngày với một lớp."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import class_subject_groups, day_text
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.text import Names, capitalize, scope_parts

if TYPE_CHECKING:
    from app.solver.model import SolverModel


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max: int = Field(2, ge=1, le=7, title="Tối đa (tiết/ngày)")


@register
class SubjectDailyLimit(ConstraintPlugin):
    code = "subject_daily_limit"
    name = "Giới hạn số tiết một môn trong ngày"
    description = "Mỗi môn chỉ được học tối đa một số tiết trong một ngày với một lớp."
    example = "Mỗi môn tối đa 2 tiết/ngày với một lớp"
    Params = Params
    scope_kinds = frozenset({"levels", "grades", "class_ids", "subject_ids"})
    time_mode = TimeMode.NONE
    sort_order = 60

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        parts = scope_parts(spec.scope, names)
        if spec.scope.subject_ids:
            head, rest = parts[0], parts[1:]
        else:
            head, rest = "mỗi môn", parts
        suffix = f" ({', '.join(rest)})" if rest else ""
        return f"{capitalize(head)}{suffix} tối đa {spec.params.max} tiết/ngày với một lớp"

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        for lessons in class_subject_groups(model.p, spec.scope).values():
            by_day: dict[int, list] = {}
            for lesson in lessons:
                for slot, var in model.placements(lesson):
                    by_day.setdefault(slot.day, []).append(var)
            for terms in by_day.values():
                model.le(spec, terms, spec.params.max)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi (lớp, môn, ngày học) là một mục."""
        assert isinstance(spec.params, Params)
        ev = Evaluation()
        for (class_id, subject_id), lessons in class_subject_groups(ctx.p, spec.scope).items():
            placed = [x for lesson in lessons for x in ctx.by_key.get(lesson.key, [])]
            # Chỉ các ngày lớp có thể học môn này (thứ Bảy của cấp nghỉ thứ Bảy không tính)
            days = {ctx.p.slot[s].day for s in ctx.possible_slots(lessons)}
            days |= {ctx.slot(x).day for x in placed}
            for day in sorted(days):
                items = [x for x in placed if ctx.slot(x).day == day]
                ev.check(
                    len(items) <= spec.params.max,
                    Violation(
                        f"{ctx.p.class_text(class_id)} học {len(items)} tiết "
                        f"{ctx.p.subject_text(subject_id)} {day_text(day)} "
                        f"(tối đa {spec.params.max})",
                        [ctx.cell(x) for x in items],
                        class_id=class_id,
                    ),
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        assert isinstance(spec.params, Params)
        if not spec.is_required:
            return
        for (class_id, subject_id), lessons in class_subject_groups(ctx.p, spec.scope).items():
            days = {ctx.p.slot[s].day for x in lessons for s in ctx.domains[x.id]}
            need = sum(x.count for x in lessons)
            if need > spec.params.max * len(days):
                ctx.error(
                    f"{ctx.p.class_text(class_id)} {ctx.p.subject_text(subject_id)} có {need} "
                    f"tiết/tuần nhưng {ctx.quote(spec)} và {len(days)} ngày còn được xếp chỉ "
                    f"cho tối đa {spec.params.max * len(days)} tiết.",
                    "Tăng số tiết tối đa mỗi ngày hoặc nới các điều kiện cấm ngày.",
                    [spec],
                )
