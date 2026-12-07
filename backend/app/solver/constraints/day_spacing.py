"""Giãn cách: các ngày học một môn của một lớp cách nhau ít nhất N ngày."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import class_days, class_subject_groups, day_text
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.text import Names, capitalize, scope_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_gap: int = Field(1, ge=1, le=3, title="Cách nhau ít nhất (ngày)")


@register
class DaySpacing(ConstraintPlugin):
    code = "day_spacing"
    name = "Giãn cách ngày"
    description = (
        "Các ngày có tiết của một môn với một lớp cách nhau ít nhất N ngày "
        "(N = 1: không học hai ngày liền nhau)."
    )
    example = "Các tiết Toán của một lớp cách nhau ít nhất 1 ngày"
    Params = Params
    scope_kinds = frozenset({"levels", "grades", "class_ids", "subject_ids"})
    time_mode = TimeMode.NONE
    sort_order = 100

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        who = capitalize(scope_text(spec.scope, names, empty="mọi môn"))
        return f"{who}: các ngày học của một lớp cách nhau ít nhất {spec.params.min_gap} ngày"

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        gap = spec.params.min_gap
        for (class_id, _), lessons in class_subject_groups(model.p, spec.scope).items():
            by_day: dict[int, list] = {}
            for lesson in lessons:
                for slot, var in model.placements(lesson):
                    by_day.setdefault(slot.day, []).append(var)
            if sum(x.count for x in lessons) < 2:
                continue
            has = {day: model.any_of(terms, "day") for day, terms in by_day.items()}
            for day in class_days(model.p, class_id):
                for k in range(1, gap + 1):
                    if day in has and day + k in has:
                        model.le(spec, [has[day], has[day + k]], 1)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi ngày học (trừ ngày đầu) của một môn với một lớp là một mục: đạt khi cách ngày học
        trước đủ số ngày."""
        assert isinstance(spec.params, Params)
        gap = spec.params.min_gap
        ev = Evaluation()
        for (class_id, subject_id), lessons in class_subject_groups(ctx.p, spec.scope).items():
            placed = [x for lesson in lessons for x in ctx.by_key.get(lesson.key, [])]
            days = sorted({ctx.slot(x).day for x in placed})
            for prev, day in zip(days, days[1:], strict=False):
                ev.check(
                    day - prev > gap,
                    Violation(
                        f"{ctx.p.class_text(class_id)} học {ctx.p.subject_text(subject_id)} "
                        f"{day_text(prev)} và {day_text(day)} (cần cách ít nhất {gap} ngày)",
                        [ctx.cell(x) for x in placed if ctx.slot(x).day in (prev, day)],
                        class_id=class_id,
                    ),
                )
        return ev
