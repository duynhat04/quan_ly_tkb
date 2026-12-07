"""Buổi nghỉ trọn: mỗi GV có ít nhất N buổi không có tiết nào trong tuần."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Slot
from app.solver.text import Names, scope_suffix, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_sessions: int = Field(1, ge=1, le=6, title="Ít nhất (buổi/tuần)")


@register
class FreeSession(ConstraintPlugin):
    code = "free_session"
    name = "Buổi nghỉ trọn"
    description = (
        "Dồn lịch để mỗi GV có ít nhất N buổi không dạy tiết nào. "
        "Chọn thời gian nếu chỉ tính các buổi trong khoảng đó."
    )
    example = "Mỗi GV có ít nhất 1 buổi nghỉ trọn trong tuần"
    Params = Params
    scope_kinds = frozenset({"teacher_ids", "department_ids", "levels"})
    time_mode = TimeMode.OPTIONAL
    sort_order = 130

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        text = (
            f"Mỗi GV{scope_suffix(spec.scope, names)} có ít nhất {spec.params.min_sessions} "
            "buổi nghỉ trọn trong tuần"
        )
        if not spec.time.is_empty():
            text += f" (chọn trong {time_text(spec.time)})"
        return text

    # Chỉ tính các buổi GV có thể phải dạy (có ô được phép cho tiết của GV), nên thứ Bảy của
    # cấp không học thứ Bảy không được tính là "buổi nghỉ".

    def _sessions(self, spec: ConstraintSpec, slots: list[Slot]) -> set[tuple[int, str]]:
        return {(s.day, s.session) for s in slots if spec.time.is_empty() or s.matches(spec.time)}

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        for teacher_id in model.p.teachers_in(spec.scope):
            items, fixed = model.teacher_items(teacher_id)
            busy = {(s.day, s.session) for s in fixed}
            frees = []
            for key in sorted(self._sessions(spec, [s for s, _ in items] + list(fixed)) - busy):
                free = model.new_bool("free")
                for slot, var in items:
                    if (slot.day, slot.session) == key:
                        model.cp.Add(free + var <= 1)
                frees.append(free)
            need = spec.params.min_sessions
            model.ge(spec, frees, need, need)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi GV là một mục."""
        assert isinstance(spec.params, Params)
        ev = Evaluation()
        for teacher_id in ctx.p.teachers_in(spec.scope):
            lessons = [x for x in ctx.p.lessons if x.teacher_id == teacher_id]
            items = ctx.by_teacher.get(teacher_id, [])
            possible = [ctx.p.slot[s] for s in ctx.possible_slots(lessons)]
            possible += [ctx.slot(x) for x in items]
            sessions = self._sessions(spec, possible)
            used = {(ctx.slot(x).day, ctx.slot(x).session) for x in items}
            free = sorted(sessions - used)
            need = spec.params.min_sessions
            ev.check(
                len(free) >= need,
                Violation(
                    f"{ctx.p.teacher_text(teacher_id)} có {len(free)} buổi nghỉ trọn "
                    f"(cần ít nhất {need})",
                    [ctx.cell(x) for x in items],
                    teacher_id=teacher_id,
                ),
            )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        assert isinstance(spec.params, Params)
        if not spec.is_required:
            return
        for teacher_id in ctx.p.teachers_in(spec.scope):
            lessons = [x for x in ctx.p.lessons if x.teacher_id == teacher_id]
            slots = [ctx.p.slot[s] for x in lessons for s in ctx.domains[x.id]]
            sessions = self._sessions(spec, slots)
            if len(sessions) < spec.params.min_sessions:
                ctx.error(
                    f"{ctx.p.teacher_text(teacher_id)} chỉ có {len(sessions)} buổi có thể dạy "
                    f"nên không đạt {ctx.quote(spec)}.",
                    "Giảm số buổi nghỉ hoặc nới điều kiện cấm ô của GV.",
                    [spec],
                )
