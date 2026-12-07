"""GVCN có tiết với lớp mình mỗi ngày học."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import day_text
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.text import Names, scope_suffix

if TYPE_CHECKING:
    from app.solver.model import SolverModel


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: int = Field(1, ge=1, le=5, title="Ít nhất (tiết/ngày)")


@register
class HomeroomDaily(ConstraintPlugin):
    code = "homeroom_daily"
    name = "GVCN có tiết với lớp mỗi ngày"
    description = "GV chủ nhiệm có ít nhất N tiết với lớp mình vào mỗi ngày lớp đi học."
    example = "GVCN tiểu học có tiết với lớp mình mỗi ngày"
    Params = Params
    scope_kinds = frozenset({"levels", "grades", "class_ids"})
    time_mode = TimeMode.NONE
    sort_order = 140

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        return (
            f"GVCN{scope_suffix(spec.scope, names)} có ít nhất {spec.params.min} tiết "
            "với lớp mình mỗi ngày"
        )

    def _targets(self, spec: ConstraintSpec, problem) -> list[tuple[int, int]]:
        """(lớp, GVCN) của các lớp thuộc phạm vi có GVCN."""
        result = []
        for class_id in problem.classes_in(spec.scope):
            teacher_id = problem.classes[class_id].homeroom_teacher_id
            if teacher_id is not None:
                result.append((class_id, teacher_id))
        return result

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        need = spec.params.min
        for class_id, teacher_id in self._targets(spec, model.p):
            by_day: dict[int, list] = {}
            own: dict[int, list] = {}
            for lesson, slot, var in model.class_items(class_id):
                by_day.setdefault(slot.day, []).append(var)
                if lesson.teacher_id == teacher_id:
                    own.setdefault(slot.day, []).append(var)
            for day, terms in by_day.items():
                attend = model.any_of(terms, "attend")
                model.ge(spec, own.get(day, []), need * attend, need)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi ngày lớp đi học là một mục."""
        assert isinstance(spec.params, Params)
        need = spec.params.min
        ev = Evaluation()
        for class_id, teacher_id in self._targets(spec, ctx.p):
            items = ctx.by_class.get(class_id, [])
            for day in sorted({ctx.slot(x).day for x in items}):
                own = [x for x in items if ctx.slot(x).day == day and x.teacher_id == teacher_id]
                ev.check(
                    len(own) >= need,
                    Violation(
                        f"GVCN {ctx.p.class_text(class_id)} ({ctx.p.teacher_text(teacher_id)}) "
                        f"có {len(own)} tiết với lớp {day_text(day)} (cần {need})",
                        [(class_id, s.id) for s in ctx.p.slots_of(class_id) if s.day == day][:1],
                        class_id=class_id,
                        teacher_id=teacher_id,
                    ),
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        assert isinstance(spec.params, Params)
        missing = [
            ctx.p.classes[c].code
            for c in ctx.p.classes_in(spec.scope)
            if ctx.p.classes[c].homeroom_teacher_id is None
        ]
        if missing:
            ctx.warning(
                f"Lớp {', '.join(missing)} chưa có GVCN nên không áp dụng {ctx.quote(spec)}.",
                "Nhập GVCN trong Danh mục → Lớp.",
                [spec],
            )
        for class_id, teacher_id in self._targets(spec, ctx.p):
            lessons = [x for x in ctx.p.lessons if x.class_id == class_id]
            days = {ctx.p.slot[s].day for x in lessons for s in ctx.domains[x.id]}
            own = sum(x.count for x in lessons if x.teacher_id == teacher_id)
            if own < spec.params.min * len(days):
                level = ctx.error if spec.is_required else ctx.warning
                level(
                    f"GVCN {ctx.p.class_text(class_id)} chỉ dạy lớp {own} tiết/tuần, chưa đủ "
                    f"{spec.params.min} tiết cho mỗi ngày trong {len(days)} ngày lớp có thể học "
                    f"({ctx.quote(spec)}).",
                    "Phân công thêm cho GVCN hoặc thu hẹp phạm vi điều kiện.",
                    [spec],
                )
