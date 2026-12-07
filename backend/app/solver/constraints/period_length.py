"""Thời lượng tiết theo cấp (TH 35 phút, THCS 45 phút) – kiểm tra khung tiết."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints.base import (
    REQUIRED_ONLY,
    ConstraintPlugin,
    ConstraintSpec,
    TimeMode,
    register,
)
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext, listing
from app.solver.problem import Problem, Slot
from app.solver.text import LEVEL_NAMES, SESSION_NAMES, Names

if TYPE_CHECKING:
    from app.solver.model import SolverModel


def _periods(problem: Problem, spec: ConstraintSpec) -> list[Slot]:
    """Mỗi tiết trong khung tiết của cấp (một ô đại diện cho mỗi tiết)."""
    seen: dict[int, Slot] = {}
    for level in spec.scope.levels:
        for s in problem.level_slots.get(level, []):
            seen.setdefault(s.period_id, s)
    return sorted(seen.values(), key=lambda s: (s.level, s.session != "morning", s.number))


def _wrong(problem: Problem, spec: ConstraintSpec) -> list[tuple[Slot, int]]:
    assert isinstance(spec.params, Params)
    return [
        (s, s.end - s.start)
        for s in _periods(problem, spec)
        if s.end - s.start != spec.params.minutes
    ]


def _period_text(s: Slot, minutes: int) -> str:
    return (
        f"tiết {s.number} {SESSION_NAMES.get(s.session, s.session)} "
        f"{LEVEL_NAMES.get(s.level, s.level)} dài {minutes} phút"
    )


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minutes: int = Field(35, ge=20, le=90, title="Số phút mỗi tiết")


@register
class PeriodLength(ConstraintPlugin):
    code = "period_length"
    name = "Thời lượng tiết"
    description = "Mỗi tiết của một cấp phải dài đúng số phút quy định (kiểm tra khung tiết)."
    example = "Mỗi tiết của cấp Tiểu học dài 35 phút"
    Params = Params
    scope_kinds = frozenset({"levels"})
    time_mode = TimeMode.NONE
    strengths = REQUIRED_ONLY
    sort_order = 2

    def validate(self, spec: ConstraintSpec) -> list[str]:
        if len(spec.scope.levels) != 1:
            return ["Chọn đúng một cấp (Tiểu học hoặc THCS) cho điều kiện thời lượng tiết."]
        return []

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        level = LEVEL_NAMES.get(spec.scope.levels[0], "") if spec.scope.levels else ""
        return f"Mỗi tiết của cấp {level} dài {spec.params.minutes} phút"

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        # Khung tiết là dữ liệu, bộ xếp không sửa được: sai thì không xếp (kiểm tra trước đã báo)
        wrong = _wrong(model.p, spec)
        if wrong:
            model.unsatisfiable(spec, len(wrong))

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        assert isinstance(spec.params, Params)
        ev = Evaluation()
        for s in _periods(ctx.p, spec):
            minutes = s.end - s.start
            ev.check(
                minutes == spec.params.minutes, Violation(f"Khung tiết: {_period_text(s, minutes)}")
            )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        assert isinstance(spec.params, Params)
        wrong = _wrong(ctx.p, spec)
        if wrong:
            ctx.error(
                f"Khung tiết không đúng {ctx.quote(spec)}: "
                + listing([_period_text(s, m) for s, m in wrong])
                + ".",
                "Sửa giờ bắt đầu, kết thúc trong Danh mục → Khung tiết.",
                [spec],
            )
