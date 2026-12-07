"""Kiểm tra trước khi xếp: tìm điều kiện mâu thuẫn và điều kiện bắt buộc làm không thể xếp.

Khung này chỉ gọi plugin:
  - plugin.restrict(): các ô một tiết được phép theo điều kiện đó (Không xếp vào, Chỉ xếp vào…)
    -> tính "ô được phép" của từng tiết, tìm nhóm điều kiện nhỏ nhất làm hết ô;
  - plugin.precheck(): kiểm tra riêng của từng loại (GV đủ ô rảnh, phòng đủ ô, khung tiết…).
Báo bằng tiếng Việt, kèm gợi ý nên nới điều kiện nào.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

from app.solver.constraints.base import REGISTRY, ConstraintSpec
from app.solver.problem import Lesson, Problem, Slot, max_non_overlapping

Severity = Literal["error", "warning"]
MAX_LISTED = 5  # mỗi thông báo liệt kê tối đa chừng này tiết/lớp/GV


@dataclass
class Issue:
    severity: Severity
    message: str
    suggestion: str = ""
    constraint_ids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "message": self.message,
            "suggestion": self.suggestion,
            "constraint_ids": self.constraint_ids,
        }


def listing(items: Sequence[str], limit: int = MAX_LISTED) -> str:
    """ "a; b; c và 4 mục khác"."""
    shown = list(items[:limit])
    text = "; ".join(shown)
    if len(items) > limit:
        text += f" và {len(items) - limit} mục khác"
    return text


def compute_domains(
    problem: Problem, specs: Sequence[ConstraintSpec], *, required_only: bool = True
) -> dict[int, set[int]]:
    """Tiết -> các ô được phép (ô của cấp lớp đó, trừ ô bị điều kiện cấm)."""
    domains = {x.id: {s.id for s in problem.slots_of(x.class_id)} for x in problem.lessons}
    for spec in specs:
        if required_only and not spec.is_required:
            continue
        plugin = REGISTRY.get(spec.type_code)
        if plugin is None:
            continue
        for lesson in problem.lessons:
            allowed = plugin.restrict(spec, problem, lesson)
            if allowed is not None:
                domains[lesson.id] &= allowed
    return domains


class PrecheckContext:
    def __init__(self, problem: Problem, specs: Sequence[ConstraintSpec]) -> None:
        self.p = problem
        self.specs = list(specs)
        self.issues: list[Issue] = []
        self._seen: set[str] = set()

    # ---------- Ghi nhận ----------

    def add(
        self,
        severity: Severity,
        message: str,
        suggestion: str = "",
        specs: Iterable[ConstraintSpec] = (),
    ) -> None:
        if message in self._seen:
            return
        self._seen.add(message)
        ids = [s.id for s in specs if s.id is not None]
        self.issues.append(Issue(severity, message, suggestion, ids))

    def error(self, message: str, suggestion: str = "", specs: Iterable[ConstraintSpec] = ()):
        self.add("error", message, suggestion, specs)

    def warning(self, message: str, suggestion: str = "", specs: Iterable[ConstraintSpec] = ()):
        self.add("warning", message, suggestion, specs)

    def quote(self, spec: ConstraintSpec) -> str:
        plugin = REGISTRY.get(spec.type_code)
        text = plugin.describe(spec, self.p.names) if plugin else spec.type_code
        return f"«{text}»"

    # ---------- Ô được phép ----------

    @cached_property
    def restrictions(self) -> dict[int, dict[int, frozenset[int]]]:
        """Vị trí điều kiện -> {tiết -> ô được phép theo điều kiện đó} (mọi mức)."""
        result: dict[int, dict[int, frozenset[int]]] = {}
        for index, spec in enumerate(self.specs):
            plugin = REGISTRY.get(spec.type_code)
            if plugin is None:
                continue
            found = {}
            for lesson in self.p.lessons:
                allowed = plugin.restrict(spec, self.p, lesson)
                if allowed is not None:
                    found[lesson.id] = frozenset(allowed)
            if found:
                result[index] = found
        return result

    @cached_property
    def required_indices(self) -> list[int]:
        return [i for i in self.restrictions if self.specs[i].is_required]

    def level_domain(self, lesson: Lesson) -> set[int]:
        return {s.id for s in self.p.slots_of(lesson.class_id)}

    def domain(self, lesson: Lesson, indices: Iterable[int] | None = None) -> set[int]:
        """Ô được phép của tiết theo các điều kiện (mặc định: mọi điều kiện bắt buộc)."""
        result = self.level_domain(lesson)
        for i in self.required_indices if indices is None else indices:
            allowed = self.restrictions.get(i, {}).get(lesson.id)
            if allowed is not None:
                result &= allowed
        return result

    @cached_property
    def domains(self) -> dict[int, set[int]]:
        return {x.id: self.domain(x) for x in self.p.lessons}

    def restricting(self, lessons: Iterable[Lesson]) -> list[int]:
        """Các điều kiện bắt buộc có cấm ô của các tiết này."""
        ids = {x.id for x in lessons}
        lessons_by_id = self.p.lesson
        return [
            i
            for i in self.required_indices
            if any(
                lid in ids and allowed != self.level_domain(lessons_by_id[lid])
                for lid, allowed in self.restrictions[i].items()
            )
        ]

    def culprits(
        self,
        lessons: Sequence[Lesson],
        measure: Callable[[dict[int, set[int]]], int],
    ) -> list[tuple[ConstraintSpec, int]]:
        """Điều kiện bắt buộc nào làm giảm `measure` (số ô dùng được) của nhóm tiết này, và
        giảm bao nhiêu. Sắp theo mức giảm, nhiều trước."""
        indices = self.restricting(lessons)
        base = measure({x.id: self.domain(x) for x in lessons})
        result = []
        for i in indices:
            others = [j for j in indices if j != i]
            without = measure({x.id: self.domain(x, others) for x in lessons})
            if without > base:
                result.append((self.specs[i], without - base))
        result.sort(key=lambda item: -item[1])
        return result

    def busy_slots(self, teacher_id: int | None) -> list[Slot]:
        """Ô GV đã bận cố định (TKB cấp khác giữ nguyên)."""
        return [self.p.slot[b.slot_id] for b in self.p.background if b.teacher_id == teacher_id]

    def teacher_supply(self, teacher_id: int | None, domains: dict[int, set[int]]) -> int:
        """Số tiết nhiều nhất GV dạy được trong các ô được phép mà không trùng giờ."""
        busy = self.busy_slots(teacher_id)
        slots = {
            self.p.slot[s]
            for lesson_id, allowed in domains.items()
            for s in allowed
            if self.p.lesson[lesson_id].teacher_id == teacher_id
        }
        free = [s for s in slots if not any(s.overlaps(b) for b in busy)]
        return max_non_overlapping(free)

    def culprit_text(self, found: list[tuple[ConstraintSpec, int]], unit: str = "ô") -> str:
        return listing([f"{self.quote(spec)} (chiếm {lost} {unit})" for spec, lost in found], 4)


# ---------- Kiểm tra chung: ô được phép ----------


def _minimal_conflict(
    ctx: PrecheckContext, lesson: Lesson, indices: list[int], need: int
) -> list[int]:
    """Nhóm điều kiện nhỏ nhất (trong `indices`) mà riêng chúng đã làm số ô < need."""
    current = list(indices)
    for i in list(indices):
        trial = [j for j in current if j != i]
        if len(ctx.domain(lesson, trial)) < need:
            current = trial
    return current


def _check_domains(ctx: PrecheckContext) -> None:
    groups: dict[tuple[int, ...], list[Lesson]] = defaultdict(list)
    short: dict[tuple[int, ...], list[tuple[Lesson, int]]] = defaultdict(list)
    for lesson in ctx.p.lessons:
        domain = ctx.domains[lesson.id]
        if len(domain) >= lesson.count:
            continue
        level_slots = len(ctx.level_domain(lesson))
        if level_slots < lesson.count:
            ctx.error(
                f"{ctx.p.lesson_text(lesson)}: phân công {lesson.count} tiết/tuần nhưng cấp này "
                f"chỉ có {level_slots} ô/tuần.",
                "Kiểm tra lại phân công hoặc khung tiết.",
            )
            continue
        conflict = tuple(_minimal_conflict(ctx, lesson, ctx.required_indices, lesson.count))
        if len(domain) == 0:
            groups[conflict].append(lesson)
        else:
            short[conflict].append((lesson, len(domain)))

    for conflict, lessons in groups.items():
        specs = [ctx.specs[i] for i in conflict]
        names = listing([ctx.p.lesson_text(x) for x in lessons])
        if len(specs) >= 2:
            ctx.error(
                "Các điều kiện bắt buộc mâu thuẫn nhau: "
                + " và ".join(ctx.quote(s) for s in specs)
                + f". Không còn ô nào để xếp {sum(x.count for x in lessons)} tiết của: {names}.",
                "Tắt hoặc sửa một trong các điều kiện trên.",
                specs,
            )
        else:
            ctx.error(
                f"{' và '.join(ctx.quote(s) for s in specs)} cấm hết các ô của: {names}.",
                "Nới điều kiện này (thêm thời gian được xếp) hoặc thu hẹp phạm vi.",
                specs,
            )
    for conflict, items in short.items():
        specs = [ctx.specs[i] for i in conflict]
        details = listing(
            [f"{ctx.p.lesson_text(x)} cần {x.count} tiết, chỉ còn {n} ô" for x, n in items]
        )
        ctx.error(
            f"Không đủ ô để xếp do {' và '.join(ctx.quote(s) for s in specs)}: {details}.",
            "Nới một trong các điều kiện trên.",
            specs,
        )


def _check_soft_conflicts(ctx: PrecheckContext) -> None:
    """Hai điều kiện (có ít nhất một điều kiện ưu tiên) không thể cùng đạt với một tiết."""
    all_indices = list(ctx.restrictions)
    if len(all_indices) == len(ctx.required_indices):
        return
    groups: dict[tuple[int, ...], list[Lesson]] = defaultdict(list)
    for lesson in ctx.p.lessons:
        if not ctx.domains[lesson.id]:
            continue  # đã báo lỗi ở phần bắt buộc
        involved = [i for i in all_indices if lesson.id in ctx.restrictions[i]]
        if ctx.domain(lesson, involved):
            continue
        conflict = tuple(_minimal_conflict(ctx, lesson, involved, 1))
        if len(conflict) >= 2 and any(not ctx.specs[i].is_required for i in conflict):
            groups[conflict].append(lesson)
    for conflict, lessons in groups.items():
        specs = [ctx.specs[i] for i in conflict]
        ctx.warning(
            "Các điều kiện không thể cùng đạt: "
            + " và ".join(ctx.quote(s) for s in specs)
            + f" (với {listing([ctx.p.lesson_text(x) for x in lessons])}).",
            "Bộ xếp vẫn chạy nhưng điều kiện ưu tiên sẽ bị vi phạm; nên sửa cho thống nhất.",
            specs,
        )


def _check_locked(ctx: PrecheckContext) -> None:
    for item in ctx.p.locked:
        lesson = ctx.p.lesson.get(item.lesson_id)
        if lesson is None or item.slot_id in ctx.domains[lesson.id]:
            continue
        specs = [
            ctx.specs[i]
            for i in ctx.required_indices
            if item.slot_id not in ctx.restrictions[i].get(lesson.id, frozenset({item.slot_id}))
        ]
        ctx.error(
            f"Ô đã khóa {ctx.p.lesson_text(lesson)} ({ctx.p.slot_text(item.slot_id)}) "
            f"vi phạm {listing([ctx.quote(s) for s in specs]) or 'khung tiết của cấp'}.",
            "Mở khóa ô này hoặc sửa điều kiện.",
            specs,
        )


def _check_placement_required(ctx: PrecheckContext) -> None:
    """Tiết không có điều kiện bắt buộc nào yêu cầu xếp (vd thiếu «Đủ số tiết/tuần») thì bộ xếp
    có thể bỏ trống."""
    required = [s for s in ctx.specs if s.is_required and s.type_code in REGISTRY]
    missing = [
        x
        for x in ctx.p.lessons
        if not any(REGISTRY[s.type_code].requires_placement(s, ctx.p, x) for s in required)
    ]
    if missing:
        classes = sorted({ctx.p.classes[x.class_id].code for x in missing})
        ctx.warning(
            f"{sum(x.count for x in missing)} tiết không có điều kiện bắt buộc nào yêu cầu xếp "
            f"nên bộ xếp có thể để trống (lớp {listing(classes, 8)}).",
            "Thêm hoặc bật điều kiện «Đủ số tiết/tuần theo kế hoạch» cho các lớp này.",
        )


def run_precheck(problem: Problem, specs: Sequence[ConstraintSpec]) -> list[Issue]:
    ctx = PrecheckContext(problem, specs)
    if not problem.lessons:
        ctx.error(
            "Không có tiết nào để xếp ở các cấp đã chọn.",
            "Kiểm tra lại danh mục Phân công chuyên môn.",
        )
        return ctx.issues
    _check_domains(ctx)
    _check_soft_conflicts(ctx)
    _check_locked(ctx)
    _check_placement_required(ctx)
    for spec in specs:
        plugin = REGISTRY.get(spec.type_code)
        if plugin is not None:
            plugin.precheck(spec, ctx)
    ctx.issues.sort(key=lambda issue: 0 if issue.severity == "error" else 1)
    return ctx.issues
