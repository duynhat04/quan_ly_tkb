"""Chấm một TKB bất kỳ (kết quả bộ xếp, bản nháp sửa tay…) theo từng điều kiện.

Không đọc biến của CP-SAT: chỉ nhìn các tiết đã xếp (Placed), nên dùng được để tự kiểm tra lại
kết quả bộ xếp. Mỗi điều kiện ra: số mục được xét, số mục vi phạm, % đạt và danh sách vi phạm
(GV nào, lớp nào, tiết nào).
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from app.solver.constraints.base import REGISTRY, ConstraintSpec
from app.solver.problem import Lesson, Placed, Problem, Slot
from app.solver.spec import Scope

MAX_VIOLATIONS = 200  # mỗi điều kiện lưu tối đa chừng này vi phạm (vẫn đếm đủ)


@dataclass
class Violation:
    message: str
    cells: list[tuple[int | None, int]] = field(default_factory=list)  # (lớp, ô)
    class_id: int | None = None
    teacher_id: int | None = None
    room_id: int | None = None

    def to_dict(self, problem: Problem) -> dict[str, Any]:
        return {
            "message": self.message,
            "class_id": self.class_id,
            "teacher_id": self.teacher_id,
            "room_id": self.room_id,
            "cells": [
                {
                    "class_id": class_id,
                    "day": problem.slot[slot_id].day,
                    "period_id": problem.slot[slot_id].period_id,
                }
                for class_id, slot_id in self.cells
                if slot_id in problem.slot
            ],
        }


@dataclass
class Evaluation:
    total: int = 0  # số mục được xét (tiết, nhóm lớp-ngày, GV…)
    violated: int = 0
    violations: list[Violation] = field(default_factory=list)

    @property
    def percent(self) -> float:
        if self.total <= 0:
            return 100.0
        return round(100.0 * max(self.total - self.violated, 0) / self.total, 1)

    def check(self, ok: bool, violation: "Violation | None" = None) -> None:
        """Ghi nhận một mục được xét."""
        self.total += 1
        if not ok:
            self.violated += 1
            if violation is not None and len(self.violations) < MAX_VIOLATIONS:
                self.violations.append(violation)


class EvalContext:
    def __init__(
        self,
        problem: Problem,
        placements: Sequence[Placed],
        domains: dict[int, set[int]] | None = None,
    ) -> None:
        self.p = problem
        self.items = list(placements)
        self.domains = domains or {}

    @cached_property
    def active(self) -> list[Placed]:
        """Các tiết được xếp lần này (không gồm TKB cấp khác giữ nguyên)."""
        return [x for x in self.items if not x.fixed]

    @cached_property
    def by_class(self) -> dict[int, list[Placed]]:
        result: dict[int, list[Placed]] = defaultdict(list)
        for x in self.active:
            result[x.class_id].append(x)
        return result

    @cached_property
    def by_teacher(self) -> dict[int | None, list[Placed]]:
        """Gồm cả tiết cố định (GV dạy hai cấp vẫn bận ở cấp kia)."""
        result: dict[int | None, list[Placed]] = defaultdict(list)
        for x in self.items:
            result[x.teacher_id].append(x)
        return result

    @cached_property
    def by_room(self) -> dict[int | None, list[Placed]]:
        result: dict[int | None, list[Placed]] = defaultdict(list)
        for x in self.items:
            result[x.room_id].append(x)
        return result

    @cached_property
    def by_key(self) -> dict[tuple[int, int, int | None], list[Placed]]:
        result: dict[tuple[int, int, int | None], list[Placed]] = defaultdict(list)
        for x in self.active:
            result[x.key].append(x)
        return result

    def slot(self, item: Placed) -> Slot:
        return self.p.slot[item.slot_id]

    def in_scope(self, scope: Scope, item: Placed) -> bool:
        return self.p.matches(
            scope, item.class_id, item.subject_id, item.teacher_id, [item.room_id]
        )

    def placed(self, scope: Scope) -> list[Placed]:
        return [x for x in self.active if self.in_scope(scope, x)]

    def cell(self, item: Placed) -> tuple[int | None, int]:
        return (item.class_id, item.slot_id)

    def item_text(self, item: Placed) -> str:
        return (
            f"{self.p.class_text(item.class_id)} {self.p.subject_text(item.subject_id)} "
            f"({self.p.slot_text(item.slot_id)})"
        )

    def possible_slots(self, lessons: Iterable[Lesson]) -> set[int]:
        """Các ô các tiết này có thể được xếp (sau điều kiện bắt buộc)."""
        result: set[int] = set()
        for lesson in lessons:
            if lesson.id in self.domains:
                result |= self.domains[lesson.id]
            else:
                result |= {s.id for s in self.p.slots_of(lesson.class_id)}
        return result


def evaluate(
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    placements: Sequence[Placed],
    domains: dict[int, set[int]] | None = None,
) -> list[Evaluation]:
    ctx = EvalContext(problem, placements, domains)
    result = []
    for spec in specs:
        plugin = REGISTRY.get(spec.type_code)
        result.append(plugin.evaluate(spec, ctx) if plugin else Evaluation())
    return result


def score(specs: Sequence[ConstraintSpec], evaluations: Sequence[Evaluation]) -> float:
    """Điểm phương án (thang 100) = trung bình có trọng số % đạt của các điều kiện ưu tiên
    có áp dụng. Không có điều kiện ưu tiên nào thì 100."""
    total_weight = 0
    acc = 0.0
    for spec, ev in zip(specs, evaluations, strict=True):
        if spec.is_required or ev.total == 0:
            continue
        weight = max(spec.weight, 1)
        total_weight += weight
        acc += weight * ev.percent
    return round(acc / total_weight, 1) if total_weight else 100.0
