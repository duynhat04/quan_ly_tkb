"""Mô hình CP-SAT: biến và các hàm tiện ích cho plugin. KHÔNG chứa điều kiện xếp nào.

Biến:
  x[(tiết, ô)]       = 1 khi một tiết của dòng phân công được xếp vào ô đó
  room_x[(tiết, ô, phòng)] = 1 khi tiết đó dùng phòng đó (chỉ có khi được chọn giữa nhiều phòng)

Ràng buộc có sẵn duy nhất là định nghĩa của biến: một dòng phân công không xếp quá số tiết được
phân công, và tiết đã xếp thì chọn đúng một phòng. Mọi điều kiện khác (đủ số tiết, không trùng
giờ, sức chứa phòng…) do plugin thêm vào qua các hàm le/ge/forbid bên dưới:
  - điều kiện bắt buộc  -> ràng buộc cứng
  - điều kiện ưu tiên   -> điểm phạt × trọng số trong hàm mục tiêu
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from ortools.sat.python import cp_model

from app.solver.constraints.base import ConstraintSpec
from app.solver.problem import Lesson, Problem, Slot, time_points
from app.solver.spec import Scope

Term = Any  # biến hoặc biểu thức tuyến tính của CP-SAT


@dataclass
class Penalty:
    spec_index: int
    expr: Term
    upper: int  # giá trị lớn nhất có thể (để đổi ra điểm)


class SolverModel:
    def __init__(
        self,
        problem: Problem,
        domains: dict[int, set[int]],
        *,
        relax_required: bool = False,
    ) -> None:
        """domains: tiết -> các ô được phép (đã bỏ ô bị điều kiện bắt buộc cấm).
        relax_required: chế độ chẩn đoán – điều kiện bắt buộc thành điểm phạt để tìm ra
        điều kiện nào gây không xếp được."""
        self.p = problem
        self.cp = cp_model.CpModel()
        self.relax = relax_required
        self.x: dict[tuple[int, int], cp_model.IntVar] = {}
        self.room_x: dict[tuple[int, int, int], cp_model.IntVar] = {}
        self.penalties: list[Penalty] = []
        self.spec_index: dict[int, int] = {}  # id(spec) -> vị trí trong danh sách điều kiện
        self._counter = 0

        locked: dict[int, dict[int, int | None]] = defaultdict(dict)
        for item in problem.locked:
            locked[item.lesson_id][item.slot_id] = item.room_id
        for lesson in problem.lessons:
            slot_ids = sorted(set(domains.get(lesson.id, set())) | set(locked[lesson.id]))
            for slot_id in slot_ids:
                var = self.cp.NewBoolVar(f"x_{lesson.id}_{slot_id}")
                self.x[(lesson.id, slot_id)] = var
                if len(lesson.rooms) > 1:
                    choices = []
                    for room_id in lesson.rooms:
                        rv = self.cp.NewBoolVar(f"r_{lesson.id}_{slot_id}_{room_id}")
                        self.room_x[(lesson.id, slot_id, room_id)] = rv
                        choices.append(rv)
                    self.cp.Add(sum(choices) == var)
            if slot_ids:
                # Định nghĩa: không xếp quá số tiết được phân công
                self.cp.Add(sum(self.x[(lesson.id, s)] for s in slot_ids) <= lesson.count)
        for lesson_id, slots in locked.items():
            for slot_id, room_id in slots.items():
                self.cp.Add(self.x[(lesson_id, slot_id)] == 1)
                key = (lesson_id, slot_id, room_id) if room_id is not None else None
                if key in self.room_x:
                    self.cp.Add(self.room_x[key] == 1)
        for lesson_id, slot_id in problem.hints:
            var = self.x.get((lesson_id, slot_id))
            if var is not None:
                self.cp.AddHint(var, 1)

    # ---------- Tra cứu cho plugin ----------

    @cached_property
    def slots_by_lesson(self) -> dict[int, list[int]]:
        result: dict[int, list[int]] = defaultdict(list)
        for lesson_id, slot_id in self.x:
            result[lesson_id].append(slot_id)
        return result

    def lessons(self, scope: Scope) -> list[Lesson]:
        return self.p.lessons_in(scope)

    def var(self, lesson_id: int, slot_id: int) -> cp_model.IntVar | None:
        return self.x.get((lesson_id, slot_id))

    def placements(self, lesson: Lesson) -> list[tuple[Slot, cp_model.IntVar]]:
        return [
            (self.p.slot[s], self.x[(lesson.id, s)])
            for s in sorted(self.slots_by_lesson[lesson.id])
        ]

    def room_use(self, lesson: Lesson, slot_id: int, room_id: int) -> Term | None:
        """Biến "tiết này ở ô này dùng phòng này" (None nếu không thể)."""
        if room_id not in lesson.rooms:
            return None
        var = self.x.get((lesson.id, slot_id))
        if var is None:
            return None
        if len(lesson.rooms) == 1:
            return var
        return self.room_x[(lesson.id, slot_id, room_id)]

    def scoped_use(self, scope: Scope, lesson: Lesson, slot_id: int) -> Term | None:
        """Biến "tiết này nằm ở ô này và thuộc phạm vi" – khi phạm vi có chọn phòng thì chỉ
        tính lúc tiết dùng các phòng đó."""
        var = self.x.get((lesson.id, slot_id))
        if var is None:
            return None
        if not scope.room_ids:
            return var
        uses = [self.room_use(lesson, slot_id, r) for r in scope.room_ids]
        uses = [u for u in uses if u is not None]
        if not uses:
            return None
        if len(uses) == 1:
            return uses[0]
        return sum(uses)

    def teacher_items(self, teacher_id: int) -> tuple[list[tuple[Slot, Term]], list[Slot]]:
        """Các tiết có thể của GV (ô, biến) và các ô GV đã bận cố định (TKB cấp khác)."""
        items = [
            pair
            for lesson in self.p.lessons
            if lesson.teacher_id == teacher_id
            for pair in self.placements(lesson)
        ]
        fixed = [self.p.slot[b.slot_id] for b in self.p.background if b.teacher_id == teacher_id]
        return items, fixed

    def class_items(self, class_id: int) -> list[tuple[Lesson, Slot, Term]]:
        return [
            (lesson, slot, var)
            for lesson in self.p.lessons
            if lesson.class_id == class_id
            for slot, var in self.placements(lesson)
        ]

    def room_items(self, room_id: int) -> tuple[list[tuple[Slot, Term]], list[Slot]]:
        items = []
        for lesson in self.p.lessons:
            if room_id not in lesson.rooms:
                continue
            for slot_id in self.slots_by_lesson[lesson.id]:
                use = self.room_use(lesson, slot_id, room_id)
                if use is not None:
                    items.append((self.p.slot[slot_id], use))
        fixed = [self.p.slot[b.slot_id] for b in self.p.background if b.room_id == room_id]
        return items, fixed

    def at_each_moment(
        self, items: Sequence[tuple[Slot, Term]], fixed: Sequence[Slot] = ()
    ) -> list[tuple[tuple[int, int], list[Term], int]]:
        """Nhóm các tiết theo từng thời điểm (thứ, phút): [(thời điểm, biến, số tiết cố định)].
        Dùng cho điều kiện "không trùng giờ" và "sức chứa cùng lúc" theo giờ đồng hồ."""
        slots = {s for s, _ in items} | set(fixed)
        result = []
        for moment, covering in time_points(slots).items():
            covering_ids = {s.id for s in covering}
            terms = [t for s, t in items if s.id in covering_ids]
            constant = sum(1 for s in fixed if s.id in covering_ids)
            if terms:
                result.append((moment, terms, constant))
        return result

    # ---------- Thêm điều kiện ----------

    def _name(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}_{self._counter}"

    def strict(self, spec: ConstraintSpec) -> bool:
        return spec.is_required and not self.relax

    def penalize(self, spec: ConstraintSpec, expr: Term, upper: int) -> None:
        self.penalties.append(Penalty(self.spec_index[id(spec)], expr, max(upper, 0)))

    def le(self, spec: ConstraintSpec, terms: Iterable[Term], bound: int) -> None:
        """Tổng các biến ≤ bound."""
        items = list(terms)
        if not items:
            if bound < 0:
                self.unsatisfiable(spec, -bound)
            return
        if len(items) <= bound:
            return  # luôn đúng
        if self.strict(spec):
            self.cp.Add(sum(items) <= bound)
            return
        excess = self.cp.NewIntVar(0, len(items), self._name("over"))
        self.cp.Add(excess >= sum(items) - bound)
        self.penalize(spec, excess, len(items) - max(bound, 0))

    def ge(self, spec: ConstraintSpec, terms: Iterable[Term], bound: Term, upper: int) -> None:
        """Tổng các biến ≥ bound (bound có thể là biểu thức). upper: mức thiếu lớn nhất."""
        items = list(terms)
        if isinstance(bound, int):
            if bound <= 0:
                return  # luôn đúng
            if not items:
                self.unsatisfiable(spec, bound)
                return
        total = sum(items) if items else 0
        if self.strict(spec):
            if items:
                self.cp.Add(total >= bound)
            else:
                self.cp.Add(bound <= 0)
            return
        short = self.cp.NewIntVar(0, max(upper, 0), self._name("short"))
        self.cp.Add(short >= bound - total)
        self.penalize(spec, short, upper)

    def forbid(self, spec: ConstraintSpec, term: Term) -> None:
        """Biến (0/1) này phải bằng 0 (bắt buộc) hoặc bị phạt khi bằng 1 (ưu tiên)."""
        if self.strict(spec):
            self.cp.Add(term == 0)
        else:
            self.penalize(spec, term, 1)

    def unsatisfiable(self, spec: ConstraintSpec, amount: int = 1) -> None:
        """Dữ liệu đã vi phạm điều kiện, bộ xếp không sửa được."""
        if self.strict(spec):
            self.cp.AddBoolOr([])  # luôn sai -> không xếp được
        else:
            self.penalize(spec, amount, amount)

    def any_of(self, terms: Sequence[Term], name: str = "any") -> cp_model.IntVar:
        """Biến 0/1 bằng 1 khi có ít nhất một biến trong danh sách bằng 1."""
        var = self.cp.NewBoolVar(self._name(name))
        if not terms:
            self.cp.Add(var == 0)
            return var
        self.cp.AddMaxEquality(var, list(terms))
        return var

    def new_bool(self, name: str) -> cp_model.IntVar:
        return self.cp.NewBoolVar(self._name(name))
