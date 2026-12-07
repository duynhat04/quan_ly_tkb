"""Chỉ xếp vào: các tiết của phạm vi đã chọn chỉ được nằm trong thời gian đã chọn."""

from typing import TYPE_CHECKING

from app.solver.constraints._common import apply_slots, evaluate_slots, restrict_slots
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation
from app.solver.problem import Lesson, Problem

if TYPE_CHECKING:
    from app.solver.model import SolverModel
from app.solver.spec import SCOPE_KINDS
from app.solver.text import Names, capitalize, scope_text, time_text


@register
class OnlySlots(ConstraintPlugin):
    code = "only_slots"
    name = "Chỉ xếp vào"
    description = (
        "Các tiết của GV / lớp / môn / phòng đã chọn chỉ được xếp trong thời gian đã chọn."
    )
    example = "GV dạy liên trường chỉ dạy thứ Ba và thứ Năm"
    scope_kinds = frozenset(SCOPE_KINDS)
    time_mode = TimeMode.REQUIRED
    sort_order = 30

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        return f"{capitalize(scope_text(spec.scope, names))} chỉ xếp vào {time_text(spec.time)}"

    def restrict(self, spec: ConstraintSpec, problem: Problem, lesson: Lesson) -> set[int] | None:
        return restrict_slots(spec, problem, lesson, inside=True)

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        apply_slots(spec, model, inside=True)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        return evaluate_slots(spec, ctx, inside=True)
