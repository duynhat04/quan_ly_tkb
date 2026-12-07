"""Cùng trống: các GV đã chọn cùng không có tiết trong một khoảng thời gian (sinh hoạt tổ)."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, labels, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Problem
from app.solver.text import Names, capitalize, scope_text, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel

MODES = {
    "exact": "đúng thời gian đã chọn",
    "any_session": "một buổi bất kỳ trong thời gian đã chọn",
}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["exact", "any_session"] = Field(
        "exact", title="Cách chọn", json_schema_extra=labels(**MODES)
    )


@register
class CommonFree(ConstraintPlugin):
    code = "common_free"
    name = "Cùng trống"
    description = (
        "Các GV đã chọn (thường là cả tổ) cùng không có tiết, để sinh hoạt chuyên môn. "
        "Có thể để hệ thống tự chọn một buổi trong khoảng thời gian cho phép."
    )
    example = "Tổ Văn – Sử trống chiều thứ Tư để sinh hoạt tổ"
    Params = Params
    scope_kinds = frozenset({"teacher_ids", "department_ids"})
    time_mode = TimeMode.REQUIRED
    sort_order = 50

    def validate(self, spec: ConstraintSpec) -> list[str]:
        if not spec.scope.kinds() & {"teacher_ids", "department_ids"}:
            return ["Chọn tổ chuyên môn hoặc các GV cần cùng trống."]
        return []

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        who = capitalize(scope_text(spec.scope, names))
        when = time_text(spec.time)
        if spec.params.mode == "any_session":
            return f"{who} cùng trống một buổi trong {when}"
        return f"{who} cùng trống {when}"

    def _sessions(self, spec: ConstraintSpec, problem: Problem) -> list[tuple[int, str]]:
        """Các buổi (thứ, buổi) có ô khớp thời gian đã chọn (ở bất kỳ cấp nào)."""
        return sorted({(s.day, s.session) for s in problem.slots if s.matches(spec.time)})

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        teachers = model.p.teachers_in(spec.scope)
        if spec.params.mode == "exact":
            for teacher_id in teachers:
                items, fixed = model.teacher_items(teacher_id)
                for slot, var in items:
                    if slot.matches(spec.time):
                        model.forbid(spec, var)
                busy = sum(1 for s in fixed if s.matches(spec.time))
                if busy:
                    model.unsatisfiable(spec, busy)
            return
        choices = []
        for key in self._sessions(spec, model.p):
            choice = model.new_bool("together")
            for teacher_id in teachers:
                items, fixed = model.teacher_items(teacher_id)
                if any((s.day, s.session) == key and s.matches(spec.time) for s in fixed):
                    model.cp.Add(choice == 0)
                for slot, var in items:
                    if (slot.day, slot.session) == key and slot.matches(spec.time):
                        model.cp.Add(choice + var <= 1)
            choices.append(choice)
        model.ge(spec, choices, 1, 1)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        assert isinstance(spec.params, Params)
        teachers = ctx.p.teachers_in(spec.scope)
        ev = Evaluation()
        if spec.params.mode == "exact":
            for teacher_id in teachers:
                busy = [
                    x for x in ctx.by_teacher.get(teacher_id, []) if ctx.slot(x).matches(spec.time)
                ]
                ev.check(
                    not busy,
                    Violation(
                        f"{ctx.p.teacher_text(teacher_id)} có {len(busy)} tiết trong thời gian "
                        "cần trống",
                        [ctx.cell(x) for x in busy],
                        teacher_id=teacher_id,
                    ),
                )
            return ev
        if not teachers:
            return ev
        for key in self._sessions(spec, ctx.p):
            if not any(
                (ctx.slot(x).day, ctx.slot(x).session) == key and ctx.slot(x).matches(spec.time)
                for t in teachers
                for x in ctx.by_teacher.get(t, [])
            ):
                ev.check(True)
                return ev
        ev.check(False, Violation("Không có buổi nào các GV đã chọn cùng trống"))
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        assert isinstance(spec.params, Params)
        if not ctx.p.teachers_in(spec.scope):
            ctx.warning(
                f"{ctx.quote(spec)}: không có GV nào trong phạm vi có tiết cần xếp lần này.",
                specs=[spec],
            )
            return
        if spec.params.mode == "any_session" and not self._sessions(spec, ctx.p):
            ctx.warning(
                f"{ctx.quote(spec)}: thời gian đã chọn không có buổi nào trong khung tiết.",
                "Kiểm tra lại thứ, buổi của điều kiện.",
                [spec],
            )
