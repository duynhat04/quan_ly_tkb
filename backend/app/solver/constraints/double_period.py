"""Tiết đôi: hai tiết liền nhau của cùng một môn, cùng GV, trong cùng một buổi."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.solver.constraints._common import class_subject_groups
from app.solver.constraints.base import ConstraintPlugin, ConstraintSpec, TimeMode, labels, register
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.precheck import PrecheckContext
from app.solver.problem import Problem, Slot
from app.solver.text import Names, capitalize, scope_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel

SOURCES = {"plan": "theo cột Số tiết đôi của kế hoạch tiết", "fixed": "số lần cố định mỗi tuần"}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["plan", "fixed"] = Field(
        "plan", title="Số lần tiết đôi", json_schema_extra=labels(**SOURCES)
    )
    count: int = Field(1, ge=1, le=5, title="Số lần mỗi tuần (khi chọn số lần cố định)")


@register
class DoublePeriod(ConstraintPlugin):
    code = "double_period"
    name = "Tiết đôi"
    description = "Xếp hai tiết liền nhau trong cùng buổi cho môn cần tiết đôi."
    example = "Ngữ văn 8, 9: mỗi tuần 1 lần 2 tiết liền nhau"
    Params = Params
    scope_kinds = frozenset({"levels", "grades", "class_ids", "subject_ids"})
    time_mode = TimeMode.NONE
    sort_order = 70

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        assert isinstance(spec.params, Params)
        who = capitalize(scope_text(spec.scope, names, empty="mọi môn"))
        if spec.params.source == "plan":
            return f"{who}: xếp tiết đôi (2 tiết liền nhau) theo số tiết đôi trong kế hoạch tiết"
        return f"{who}: mỗi tuần {spec.params.count} lần 2 tiết liền nhau"

    def needed(self, spec: ConstraintSpec, problem: Problem, key: tuple[int, int]) -> int:
        assert isinstance(spec.params, Params)
        if spec.params.source == "plan":
            return problem.plan_doubles.get(key, 0)
        return spec.params.count

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        for key, lessons in class_subject_groups(model.p, spec.scope).items():
            need = self.needed(spec, model.p, key)
            if need <= 0:
                continue
            doubles = []
            for lesson in lessons:
                if lesson.count < 2:
                    continue
                placed = dict(model.placements(lesson))
                pairs = _pairs(list(placed))
                pair_vars = {}
                for a, b in pairs:
                    d = model.new_bool("double")
                    model.cp.Add(d <= placed[a])
                    model.cp.Add(d <= placed[b])
                    pair_vars[(a.id, b.id)] = d
                    doubles.append(d)
                # Hai cặp chung một tiết (tiết 1-2 và 2-3) chỉ tính một lần
                for (a, b), d in pair_vars.items():
                    for (c, e), d2 in pair_vars.items():
                        if c == b and (a, b) != (c, e):
                            model.cp.Add(d + d2 <= 1)
            model.ge(spec, doubles, need, need)

    def evaluate(self, spec: ConstraintSpec, ctx: EvalContext) -> Evaluation:
        ev = Evaluation()
        for key, lessons in class_subject_groups(ctx.p, spec.scope).items():
            need = self.needed(spec, ctx.p, key)
            if need <= 0:
                continue
            found = 0
            cells = []
            for lesson in lessons:
                items = ctx.by_key.get(lesson.key, [])
                slots = [ctx.slot(x) for x in items]
                found += _count_doubles(slots)
                cells += [ctx.cell(x) for x in items]
            class_id, subject_id = key
            ev.check(
                found >= need,
                Violation(
                    f"{ctx.p.class_text(class_id)} {ctx.p.subject_text(subject_id)}: "
                    f"{found}/{need} lần 2 tiết liền nhau",
                    cells,
                    class_id=class_id,
                ),
            )
        return ev

    def precheck(self, spec: ConstraintSpec, ctx: PrecheckContext) -> None:
        if not spec.is_required:
            return
        for key, lessons in class_subject_groups(ctx.p, spec.scope).items():
            need = self.needed(spec, ctx.p, key)
            possible = sum(x.count // 2 for x in lessons)
            if need > possible:
                class_id, subject_id = key
                ctx.error(
                    f"{ctx.quote(spec)}: {ctx.p.class_text(class_id)} "
                    f"{ctx.p.subject_text(subject_id)} cần {need} lần tiết đôi nhưng số tiết của "
                    f"từng GV chỉ đủ {possible} lần.",
                    "Giảm số tiết đôi hoặc sửa phân công.",
                    [spec],
                )


def _pairs(slots: list[Slot]) -> list[tuple[Slot, Slot]]:
    """Các cặp ô liền nhau trong cùng buổi (tiết n và n+1)."""
    by_key = {(s.level, s.day, s.session, s.number): s for s in slots}
    return [
        (s, by_key[(s.level, s.day, s.session, s.number + 1)])
        for s in slots
        if (s.level, s.day, s.session, s.number + 1) in by_key
    ]


def _count_doubles(slots: list[Slot]) -> int:
    """Số cặp tiết liền nhau không chung tiết (tiết 1-2-3 tính là 1 cặp)."""
    used: set[int] = set()
    count = 0
    for a, b in sorted(_pairs(slots), key=lambda pair: (pair[0].day, pair[0].start)):
        if a.id in used or b.id in used:
            continue
        used |= {a.id, b.id}
        count += 1
    return count
