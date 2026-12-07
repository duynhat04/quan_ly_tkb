"""Không xếp vào: các tiết của phạm vi đã chọn không được nằm trong thời gian đã chọn."""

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
class ForbidSlots(ConstraintPlugin):
    code = "forbid_slots"
    name = "Không xếp vào"
    description = "Không xếp tiết nào của GV / lớp / môn / phòng đã chọn vào thời gian đã chọn."
    example = "GV X không xếp sáng thứ Hai; phòng Tin không dùng tiết 5 thứ Sáu"
    scope_kinds = frozenset(SCOPE_KINDS)
    time_mode = TimeMode.REQUIRED
    sort_order = 20

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        return f"{capitalize(scope_text(spec.scope, names))} không xếp {time_text(spec.time)}"

    def restrict(self, spec: ConstraintSpec, problem: Problem, lesson: Lesson) -> set[int] | None:
        return restrict_slots(spec, problem, lesson, inside=False)

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        apply_slots(spec, model, inside=False)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        return evaluate_slots(spec, ctx, inside=False)
