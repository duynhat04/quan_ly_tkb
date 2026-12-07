"""Sức chứa cùng lúc: số lớp dùng một phòng / sân (hoặc học một nhóm môn) cùng lúc."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, labels, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Placed, Problem, Slot, max_non_overlapping, time_points
from app.solver.spec import Scope
from app.solver.text import Names, capitalize, scope_text, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


def _without_rooms(scope: Scope) -> Scope:
    return scope.model_copy(update={"room_ids": []})


def _counted(spec: ConstraintSpec, slot: Slot) -> bool:
    return spec.time.is_empty() or slot.matches(spec.time)


def _rooms(spec: ConstraintSpec, problem: Problem) -> list[int]:
    return problem.rooms_in(spec.scope)


PER = {"room": "tính riêng từng phòng", "group": "tính chung cả nhóm đã chọn"}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max: int = Field(1, ge=1, le=30, title="Tối đa (lớp cùng lúc)")
    per: Literal["room", "group"] = Field(
        "room", title="Cách tính", json_schema_extra=labels(**PER)
    )


@register
class ConcurrentCapacity(ConstraintPlugin):
    code = "concurrent_capacity"
    name = "Sức chứa cùng lúc"
    description = (
        "Giới hạn số lớp dùng một phòng, sân (hoặc học các môn đã chọn) trong cùng một lúc. "
        "So theo giờ đồng hồ nên áp được cho phòng dùng chung hai cấp."
    )
    example = "Sân thể dục tối đa 3 lớp trong cùng một tiết"
    Params = Params
    scope_kinds = frozenset({"room_ids", "subject_ids", "levels", "grades"})
    time_mode = TimeMode.OPTIONAL
    sort_order = 110

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        p = spec.params
        who = capitalize(scope_text(spec.scope, names, empty="mỗi phòng"))
        if p.per == "group":
            text = f"{who}: tổng cộng tối đa {p.max} lớp cùng lúc"
        elif len(spec.scope.room_ids) == 1:
            text = f"{who}: tối đa {p.max} lớp cùng lúc"
        else:
            text = f"{who}: mỗi phòng tối đa {p.max} lớp cùng lúc"
        if not spec.time.is_empty():
            text += f", trong {time_text(spec.time)}"
        return text + " (so theo giờ đồng hồ)"

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        assert isinstance(spec.params, Params)
        p, problem = spec.params, model.p
        rest = _without_rooms(spec.scope)
        if p.per == "room":
            for room_id in _rooms(spec, problem):
                items = []
                for lesson in problem.lessons:
                    if room_id not in lesson.rooms or not problem.lesson_matches(rest, lesson):
                        continue
                    for slot, _ in model.placements(lesson):
                        use = model.room_use(lesson, slot.id, room_id)
                        if use is not None and _counted(spec, slot):
                            items.append((slot, use))
                fixed = [
                    problem.slot[b.slot_id]
                    for b in problem.background
                    if b.room_id == room_id
                    and problem.matches(rest, b.class_id, b.subject_id, b.teacher_id)
                    and _counted(spec, problem.slot[b.slot_id])
                ]
                for _, terms, constant in model.at_each_moment(items, fixed):
                    model.le(spec, terms, max(p.max - constant, 0))
            return
        items = []
        for lesson in model.lessons(spec.scope):
            for slot, _ in model.placements(lesson):
                use = model.scoped_use(spec.scope, lesson, slot.id)
                if use is not None and _counted(spec, slot):
                    items.append((slot, use))
        fixed = [
            problem.slot[b.slot_id]
            for b in problem.background
            if problem.matches(spec.scope, b.class_id, b.subject_id, b.teacher_id, [b.room_id])
            and _counted(spec, problem.slot[b.slot_id])
        ]
        for _, terms, constant in model.at_each_moment(items, fixed):
            model.le(spec, terms, max(p.max - constant, 0))

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        """Mỗi thời điểm có tiết (của từng phòng, hoặc của cả nhóm) là một mục."""
        assert isinstance(spec.params, Params)
        p = spec.params
        rest = _without_rooms(spec.scope)
        groups: list[tuple[str, list[Placed]]] = []
        if p.per == "room":
            for room_id in _rooms(spec, ctx.p):
                items = [
                    x
                    for x in ctx.by_room.get(room_id, [])
                    if ctx.p.matches(rest, x.class_id, x.subject_id, x.teacher_id)
                ]
                groups.append((ctx.p.room_text(room_id), items))
        else:
            items = [
                x
                for x in ctx.items
                if ctx.p.matches(spec.scope, x.class_id, x.subject_id, x.teacher_id, [x.room_id])
            ]
            groups.append((capitalize(scope_text(spec.scope, ctx.p.names)), items))
        ev = Evaluation()
        for who, items in groups:
            items = [x for x in items if _counted(spec, ctx.slot(x))]
            for (_, minute), covering in time_points({ctx.slot(x) for x in items}).items():
                ids = {s.id for s in covering}
                here = [x for x in items if x.slot_id in ids]
                if all(x.fixed for x in here):
                    continue
                hh, mm = divmod(minute, 60)
                ev.check(
                    len(here) <= p.max,
                    Violation(
                        f"{who} có {len(here)} lớp cùng lúc lúc {hh:02d}:{mm:02d} "
                        f"{ctx.p.slot_text(here[0].slot_id).split(',')[0]} (tối đa {p.max})",
                        [ctx.cell(x) for x in here],
                        room_id=here[0].room_id if p.per == "room" else None,
                    ),
                )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        """Phòng không đủ chỗ cho các tiết bắt buộc phải dùng phòng đó."""
        assert isinstance(spec.params, Params)
        p = spec.params
        if not spec.is_required or p.per != "room" or not spec.time.is_empty():
            return
        rest = _without_rooms(spec.scope)
        for room_id in _rooms(spec, ctx.p):
            lessons = [
                x for x in ctx.p.lessons if x.rooms == (room_id,) and ctx.p.lesson_matches(rest, x)
            ]
            if not lessons:
                continue
            busy = [ctx.p.slot[b.slot_id] for b in ctx.p.background if b.room_id == room_id]

            def measure(domains: dict[int, set[int]], busy: list = busy) -> int:
                slots = {ctx.p.slot[s] for d in domains.values() for s in d}
                free = [s for s in slots if not any(s.overlaps(b) for b in busy)]
                return p.max * max_non_overlapping(free)

            demand = sum(x.count for x in lessons)
            supply = measure({x.id: ctx.domains[x.id] for x in lessons})
            if demand <= supply:
                continue
            culprits = ctx.culprits(lessons, measure)
            message = (
                f"{ctx.p.room_text(room_id)} không đủ chỗ: cần {demand} tiết/tuần nhưng "
                f"{ctx.quote(spec)} chỉ cho tối đa {supply} tiết trong các ô còn được phép."
            )
            if culprits:
                message += f" Điều kiện đang chiếm chỗ: {ctx.culprit_text(culprits, 'chỗ')}."
            ctx.error(
                message,
                "Tăng sức chứa, thêm phòng cùng loại, hoặc nới các điều kiện cấm ô.",
                [spec, *(c for c, _ in culprits)],
            )
