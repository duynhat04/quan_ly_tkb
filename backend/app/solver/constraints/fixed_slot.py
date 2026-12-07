"""Xếp cố định: tiết của môn đã chọn nằm đúng vị trí đã chọn (Chào cờ, Sinh hoạt lớp)."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

from app.solver.constraints.base import (
    REQUIRED_ONLY,
    ConstraintPlugin,
    ConstraintSpec,
    TimeMode,
    register,
)
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext, listing
from app.solver.problem import LEVEL_SHORT, Lesson, Problem, Slot
from app.solver.spec import Scope
from app.solver.text import Names, capitalize, join, scope_text, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


def _targets(
    spec: ConstraintSpec, problem: Problem
) -> Iterator[tuple[int, list[Slot], list[Lesson]]]:
    """(lớp, các ô phải có môn, các dòng phân công của môn đó ở lớp)."""
    subjects = set(spec.scope.subject_ids)
    classes = Scope(
        levels=spec.scope.levels, grades=spec.scope.grades, class_ids=spec.scope.class_ids
    )
    for class_id in problem.classes_in(classes):
        lessons = [
            x for x in problem.lessons if x.class_id == class_id and x.subject_id in subjects
        ]
        if not lessons:
            continue
        slots = [s for s in problem.slots_of(class_id) if s.matches(spec.time)]
        yield class_id, slots, lessons


def _subjects_text(problem: Problem, spec: ConstraintSpec) -> str:
    return join(problem.subjects[i].name for i in spec.scope.subject_ids if i in problem.subjects)


@register
class FixedSlot(ConstraintPlugin):
    code = "fixed_slot"
    name = "Xếp cố định"
    description = (
        "Môn đã chọn được xếp đúng vào các ô đã chọn ở mọi lớp trong phạm vi. "
        "Nếu môn có nhiều tiết hơn số ô đã chọn, các tiết còn lại xếp ở chỗ khác."
    )
    example = "Chào cờ tiết 1 sáng thứ Hai, tất cả các lớp"
    scope_kinds = frozenset({"subject_ids", "levels", "grades", "class_ids"})
    time_mode = TimeMode.REQUIRED
    strengths = REQUIRED_ONLY
    sort_order = 40

    def validate(self, spec: ConstraintSpec) -> list[str]:
        if not spec.scope.subject_ids:
            return ["Chọn môn cần xếp cố định (ví dụ Chào cờ)."]
        return []

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        return f"{capitalize(scope_text(spec.scope, names))} xếp cố định vào {time_text(spec.time)}"

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        for _, slots, lessons in _targets(spec, model.p):
            for slot in slots:
                terms = [model.var(x.id, slot.id) for x in lessons]
                model.ge(spec, [t for t in terms if t is not None], 1, 1)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        ev = Evaluation()
        subjects = set(spec.scope.subject_ids)
        what = _subjects_text(ctx.p, spec)
        for class_id, slots, _ in _targets(spec, ctx.p):
            for slot in slots:
                ok = any(
                    x.slot_id == slot.id and x.subject_id in subjects
                    for x in ctx.by_class.get(class_id, [])
                )
                ev.check(
                    ok,
                    Violation(
                        f"{ctx.p.class_text(class_id)} chưa có {what} vào "
                        f"{ctx.p.slot_text(slot.id)}",
                        [(class_id, slot.id)],
                        class_id=class_id,
                    ),
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        what = _subjects_text(ctx.p, spec)
        no_slot: set[str] = set()
        for class_id, slots, lessons in _targets(spec, ctx.p):
            if not slots:
                no_slot.add(LEVEL_SHORT.get(ctx.p.class_level(class_id), ""))
                continue
            total = sum(x.count for x in lessons)
            if len(slots) > total:
                ctx.error(
                    f"{ctx.quote(spec)}: {ctx.p.class_text(class_id)} cần {len(slots)} tiết "
                    f"{what} nhưng chỉ được phân công {total} tiết/tuần.",
                    "Thu hẹp thời gian của điều kiện hoặc sửa phân công.",
                    [spec],
                )
                continue
            for slot in slots:
                if any(slot.id in ctx.domains[x.id] for x in lessons):
                    continue
                culprits = [
                    ctx.specs[i]
                    for i in ctx.restricting(lessons)
                    if any(
                        slot.id not in ctx.restrictions[i].get(x.id, frozenset({slot.id}))
                        for x in lessons
                    )
                ]
                ctx.error(
                    f"{ctx.quote(spec)} mâu thuẫn với "
                    f"{listing([ctx.quote(c) for c in culprits]) or 'khung tiết'}: "
                    f"{ctx.p.class_text(class_id)} không xếp được {what} vào "
                    f"{ctx.p.slot_text(slot.id)}.",
                    "Sửa một trong các điều kiện trên.",
                    [spec, *culprits],
                )
        if no_slot:
            ctx.warning(
                f"{ctx.quote(spec)} không khớp ô nào trong khung tiết cấp "
                f"{', '.join(sorted(no_slot))}.",
                "Kiểm tra lại thứ, buổi, tiết của điều kiện.",
                [spec],
            )
        # Hai điều kiện xếp cố định khác môn vào cùng một ô
        mine = {(c, s.id) for c, slots, _ in _targets(spec, ctx.p) for s in slots}
        own_index = next(i for i, x in enumerate(ctx.specs) if x is spec)
        for other in ctx.specs[own_index + 1 :]:
            if other.type_code != self.code or not other.is_required:
                continue
            if set(other.scope.subject_ids) & set(spec.scope.subject_ids):
                continue
            clash = mine & {(c, s.id) for c, slots, _ in _targets(other, ctx.p) for s in slots}
            if clash:
                class_id, slot_id = sorted(clash)[0]
                ctx.error(
                    f"{ctx.quote(spec)} và {ctx.quote(other)} cùng đòi ô "
                    f"{ctx.p.slot_text(slot_id)} của {ctx.p.class_text(class_id)}"
                    + (f" và {len(clash) - 1} ô khác" if len(clash) > 1 else "")
                    + ".",
                    "Đổi thời gian của một trong hai điều kiện.",
                    [spec, other],
                )
