"""Không trùng lịch theo giờ đồng hồ: một GV / lớp / phòng không có hai tiết giao nhau về giờ.

So theo giờ thực chứ không theo số thứ tự tiết, vì tiết TH 35 phút và THCS 45 phút có giờ chuông
lệch nhau: GV dạy cả hai cấp không được có tiết TH và tiết THCS chồng giờ.
"""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import overlapping_pairs
from app.solver.constraints.base import (
    REQUIRED_ONLY,
    ConstraintPlugin,
    ConstraintSpec,
    TimeMode,
    labels,
    register,
)
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Lesson, Placed, Problem, max_non_overlapping
from app.solver.text import Names, scope_suffix

if TYPE_CHECKING:
    from app.solver.model import SolverModel


def _entities(spec: ConstraintSpec, problem: Problem) -> list[int]:
    assert isinstance(spec.params, Params)
    per = spec.params.per
    if per == "teacher":
        return problem.teachers_in(spec.scope)
    if per == "class":
        return problem.classes_in(spec.scope)
    return problem.rooms_in(spec.scope)


PER = {"teacher": "giáo viên", "class": "lớp", "room": "phòng"}
WHAT = {
    "teacher": "không dạy hai tiết trùng giờ",
    "class": "không học hai tiết cùng lúc",
    "room": "không có hai lớp cùng lúc",
}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    per: Literal["teacher", "class", "room"] = Field(
        "teacher", title="Áp dụng cho từng", json_schema_extra=labels(**PER)
    )


@register
class NoOverlap(ConstraintPlugin):
    code = "no_overlap"
    name = "Không trùng lịch (theo giờ đồng hồ)"
    description = (
        "Mỗi GV / lớp / phòng không có hai tiết chồng giờ. So theo giờ đồng hồ, "
        "nên bắt được trùng giữa tiết Tiểu học (35 phút) và tiết THCS (45 phút)."
    )
    example = "GV dạy cả hai cấp được kiểm tra theo giờ thực"
    Params = Params
    scope_kinds = frozenset(
        {"teacher_ids", "department_ids", "class_ids", "grades", "levels", "room_ids"}
    )
    time_mode = TimeMode.NONE
    strengths = REQUIRED_ONLY
    sort_order = 150

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        per = spec.params.per
        text = f"Mỗi {PER[per]}{scope_suffix(spec.scope, names)} {WHAT[per]}"
        if per == "teacher":
            text += " (so theo giờ đồng hồ, kể cả GV dạy cả TH và THCS)"
        else:
            text += " (so theo giờ đồng hồ)"
        return text

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        per = spec.params.per
        for entity in _entities(spec, model.p):
            if per == "teacher":
                items, fixed = model.teacher_items(entity)
            elif per == "class":
                items = [(slot, var) for _, slot, var in model.class_items(entity)]
                fixed = []
            else:
                items, fixed = model.room_items(entity)
            for _, terms, constant in model.at_each_moment(items, fixed):
                model.le(spec, terms, max(1 - constant, 0))

    def _items(self, spec: ConstraintSpec, ctx: EvalContext, entity: int) -> list[Placed]:
        assert isinstance(spec.params, Params)
        per = spec.params.per
        if per == "teacher":
            return ctx.by_teacher.get(entity, [])
        if per == "class":
            return ctx.by_class.get(entity, [])
        return ctx.by_room.get(entity, [])

    def _who(self, spec: ConstraintSpec, ctx: EvalContext, entity: int) -> str:
        assert isinstance(spec.params, Params)
        per = spec.params.per
        if per == "teacher":
            return ctx.p.teacher_text(entity)
        if per == "class":
            return ctx.p.class_text(entity)
        return ctx.p.room_text(entity)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi GV / lớp / phòng là một mục; liệt kê từng cặp tiết chồng giờ."""
        assert isinstance(spec.params, Params)
        ev = Evaluation()
        for entity in _entities(spec, ctx.p):
            pairs = overlapping_pairs(self._items(spec, ctx, entity), ctx.p)
            ev.total += 1
            if not pairs:
                continue
            ev.violated += 1
            for a, b in pairs[:20]:
                ev.violations.append(
                    Violation(
                        f"{self._who(spec, ctx, entity)} trùng giờ: {ctx.item_text(a)} và "
                        f"{ctx.item_text(b)}",
                        [ctx.cell(a), ctx.cell(b)],
                        class_id=entity if spec.params.per == "class" else a.class_id,
                        teacher_id=entity if spec.params.per == "teacher" else a.teacher_id,
                        room_id=entity if spec.params.per == "room" else a.room_id,
                    )
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        """GV / lớp / phòng có nhiều tiết hơn số ô rảnh không trùng giờ."""
        assert isinstance(spec.params, Params)
        per = spec.params.per
        for entity in _entities(spec, ctx.p):
            if per == "teacher":
                lessons = [x for x in ctx.p.lessons if x.teacher_id == entity]

                def measure(domains: dict[int, set[int]], t: int = entity) -> int:
                    return ctx.teacher_supply(t, domains)

                who = ctx.p.teacher_text(entity)
                fix = "giảm phân công của GV này"
            elif per == "class":
                lessons = [x for x in ctx.p.lessons if x.class_id == entity]

                def measure(domains: dict[int, set[int]]) -> int:
                    return len(set().union(*domains.values())) if domains else 0

                who = ctx.p.class_text(entity)
                fix = "giảm số tiết của lớp"
            else:
                lessons = [x for x in ctx.p.lessons if x.rooms == (entity,)]
                busy = [ctx.p.slot[b.slot_id] for b in ctx.p.background if b.room_id == entity]

                def measure(domains: dict[int, set[int]], busy: list = busy) -> int:
                    slots = {ctx.p.slot[s] for d in domains.values() for s in d}
                    return max_non_overlapping(
                        [s for s in slots if not any(s.overlaps(b) for b in busy)]
                    )

                who = ctx.p.room_text(entity)
                fix = "thêm phòng cùng loại"
            self._check_supply(spec, ctx, lessons, measure, who, fix)

    def _check_supply(self, spec, ctx, lessons: list[Lesson], measure, who: str, fix: str) -> None:
        if not lessons:
            return
        if any(len(ctx.domains[x.id]) < x.count for x in lessons):
            return  # đã báo ở phần "ô được phép" của từng tiết
        demand = sum(x.count for x in lessons)
        supply = measure({x.id: ctx.domains[x.id] for x in lessons})
        if demand <= supply:
            return
        culprits = ctx.culprits(lessons, measure)
        message = (
            f"{who} có {demand} tiết/tuần nhưng chỉ còn {supply} ô có thể xếp (không trùng giờ)."
        )
        if culprits:
            message += f" Các điều kiện bắt buộc đang chiếm chỗ: {ctx.culprit_text(culprits)}."
            suggestion = f"Nới một trong các điều kiện này, hoặc {fix}."
        else:
            suggestion = f"Kiểm tra khung tiết hoặc {fix}."
        ctx.error(message, suggestion, [spec, *(c for c, _ in culprits)])
