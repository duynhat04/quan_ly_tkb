"""Số tiết trống xen giữa tối đa của GV trong một ngày."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import day_text, gap_count, gap_vars, grid, reference_level
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.text import Names, scope_suffix

if TYPE_CHECKING:
    from app.solver.model import SolverModel


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max: int = Field(2, ge=0, le=6, title="Tối đa (tiết trống/ngày)")


@register
class TeacherMaxGaps(ConstraintPlugin):
    code = "teacher_max_gaps"
    name = "Số tiết trống tối đa của GV"
    description = (
        "Hạn chế tiết trống xen giữa các tiết dạy của GV trong một buổi "
        "(tiết trống trước tiết đầu và sau tiết cuối không tính)."
    )
    example = "Mỗi GV tối đa 2 tiết trống xen giữa trong một ngày"
    Params = Params
    scope_kinds = frozenset({"teacher_ids", "department_ids", "levels"})
    time_mode = TimeMode.NONE
    sort_order = 120

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        return (
            f"Mỗi GV{scope_suffix(spec.scope, names)} tối đa {spec.params.max} "
            "tiết trống xen giữa trong một ngày"
        )

    # Tiết trống đếm theo khung tiết của cấp GV dạy nhiều hơn; một tiết của khung được coi là
    # "bận" khi GV có tiết (ở bất kỳ cấp nào) chồng giờ với nó.

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        for teacher_id in model.p.teachers_in(spec.scope):
            level = reference_level(model.p, teacher_id)
            if level is None:
                continue
            items, fixed = model.teacher_items(teacher_id)
            per_day: dict[int, list] = {}
            for (day, _), slots in grid(model.p, level).items():
                busy = []
                for ref in slots:
                    if any(ref.overlaps(b) for b in fixed):
                        busy.append(1)
                        continue
                    terms = [var for s, var in items if s.overlaps(ref)]
                    busy.append(model.any_of(terms, "busy") if terms else 0)
                per_day.setdefault(day, []).extend(gap_vars(model, busy))
            for gaps in per_day.values():
                model.le(spec, gaps, spec.params.max)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi ngày có tiết của mỗi GV là một mục."""
        assert isinstance(spec.params, Params)
        ev = Evaluation()
        for teacher_id in ctx.p.teachers_in(spec.scope):
            level = reference_level(ctx.p, teacher_id)
            items = ctx.by_teacher.get(teacher_id, [])
            if level is None or not items:
                continue
            slots = [ctx.slot(x) for x in items]
            per_day: dict[int, int] = {}
            for (day, _), refs in grid(ctx.p, level).items():
                busy = [any(ref.overlaps(s) for s in slots) for ref in refs]
                per_day[day] = per_day.get(day, 0) + gap_count(busy)
            teaching_days = {s.day for s in slots}
            for day in sorted(teaching_days):
                gaps = per_day.get(day, 0)
                ev.check(
                    gaps <= spec.params.max,
                    Violation(
                        f"{ctx.p.teacher_text(teacher_id)} có {gaps} tiết trống xen giữa "
                        f"{day_text(day)} (tối đa {spec.params.max})",
                        [ctx.cell(x) for x in items if ctx.slot(x).day == day],
                        teacher_id=teacher_id,
                    ),
                )
        return ev
