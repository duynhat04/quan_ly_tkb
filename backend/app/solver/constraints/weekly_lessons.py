"""Đủ số tiết/tuần theo kế hoạch tiết và phân công chuyên môn (quy định của Bộ)."""

from collections import defaultdict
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
from app.solver.problem import Lesson, Problem
from app.solver.text import Names, scope_suffix

if TYPE_CHECKING:
    from app.solver.model import SolverModel


@register
class WeeklyLessons(ConstraintPlugin):
    code = "weekly_lessons"
    name = "Đủ số tiết/tuần theo kế hoạch"
    description = (
        "Mỗi môn của mỗi lớp được xếp đúng số tiết/tuần theo phân công chuyên môn "
        "(tổng các GV bằng kế hoạch tiết của khối)."
    )
    example = "Toàn trường: xếp đủ số tiết/tuần của mọi môn"
    scope_kinds = frozenset({"levels", "grades", "class_ids", "subject_ids"})
    time_mode = TimeMode.NONE
    strengths = REQUIRED_ONLY
    sort_order = 1
    applies_to_week = False  # tuần nghỉ sự kiện thì thiếu tiết: ghi nợ, không phải vi phạm

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        return (
            "Xếp đủ số tiết/tuần của mỗi môn theo kế hoạch tiết và phân công"
            f"{scope_suffix(spec.scope, names)}"
        )

    def requires_placement(self, spec: ConstraintSpec, problem: Problem, lesson: Lesson) -> bool:
        return problem.lesson_matches(spec.scope, lesson)

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        for lesson in model.lessons(spec.scope):
            terms = [var for _, var in model.placements(lesson)]
            model.ge(spec, terms, lesson.count, lesson.count)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        ev = Evaluation()
        for lesson in ctx.p.lessons_in(spec.scope):
            placed = ctx.by_key.get(lesson.key, [])
            ev.check(
                len(placed) == lesson.count,
                Violation(
                    f"{ctx.p.lesson_text(lesson)}: xếp {len(placed)}/{lesson.count} tiết",
                    [ctx.cell(x) for x in placed],
                    class_id=lesson.class_id,
                    teacher_id=lesson.teacher_id,
                ),
            )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        """Số tiết phân công (tổng các GV) khác kế hoạch tiết của khối."""
        assigned: dict[tuple[int, int], int] = defaultdict(int)
        for lesson in ctx.p.lessons_in(spec.scope):
            assigned[(lesson.class_id, lesson.subject_id)] += lesson.count
        classes = set(ctx.p.classes_in(spec.scope))
        diffs = []
        for (class_id, subject_id), planned in sorted(ctx.p.plan_periods.items()):
            if class_id not in classes:
                continue
            if spec.scope.subject_ids and subject_id not in spec.scope.subject_ids:
                continue
            have = assigned.get((class_id, subject_id), 0)
            if have != planned:
                diffs.append(
                    f"{ctx.p.class_text(class_id)} {ctx.p.subject_text(subject_id)} "
                    f"(phân công {have}, kế hoạch {planned})"
                )
        if diffs:
            ctx.warning(
                f"Số tiết phân công khác kế hoạch tiết ở {len(diffs)} môn: {listing(diffs)}.",
                "Bộ xếp xếp theo phân công. Sửa Phân công chuyên môn hoặc Kế hoạch tiết nếu cần.",
                [spec],
            )
