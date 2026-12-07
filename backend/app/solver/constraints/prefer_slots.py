"""Ưu tiên vị trí: cố gắng xếp các tiết của phạm vi đã chọn vào thời gian đã chọn."""

from typing import TYPE_CHECKING

from app.solver.constraints._common import apply_slots, evaluate_slots, restrict_slots
from app.solver.constraints.base import (
    SOFT_ONLY,
    ConstraintPlugin,
    ConstraintSpec,
    TimeMode,
    register,
)
from app.solver.evaluate import EvalContext, Evaluation
from app.solver.problem import Lesson, Problem
from app.solver.spec import SCOPE_KINDS
from app.solver.text import Names, capitalize, scope_text, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


@register
class PreferSlots(ConstraintPlugin):
    code = "prefer_slots"
    name = "Ưu tiên vị trí"
    description = "Cố gắng xếp các tiết đã chọn vào thời gian đã chọn (không bắt buộc)."
    example = "Toán, Tiếng Việt ưu tiên tiết 1–3 buổi sáng"
    scope_kinds = frozenset(SCOPE_KINDS)
    time_mode = TimeMode.REQUIRED
    strengths = SOFT_ONLY
    sort_order = 80

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        return f"{capitalize(scope_text(spec.scope, names))} ưu tiên xếp vào {time_text(spec.time)}"

    # Điều kiện ưu tiên: restrict() chỉ dùng để phát hiện hai điều kiện không thể cùng đạt
    def restrict(self, spec: ConstraintSpec, problem: Problem, lesson: Lesson) -> set[int] | None:
        return restrict_slots(spec, problem, lesson, inside=True)

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        apply_slots(spec, model, inside=True)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        return evaluate_slots(spec, ctx, inside=True)
