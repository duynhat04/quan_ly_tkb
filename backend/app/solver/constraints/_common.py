"""Hàm dùng chung cho các plugin điều kiện (không phải plugin, không tự đăng ký)."""

from collections import defaultdict
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from app.solver.constraints.base import ConstraintSpec
from app.solver.evaluate import EvalContext, Evaluation, Violation
from app.solver.problem import Lesson, Placed, Problem, Slot
from app.solver.spec import Scope
from app.solver.text import DAY_NAMES, SESSION_NAMES, time_text

if TYPE_CHECKING:
    from app.solver.model import SolverModel


# ---------- Điều kiện theo ô (Không xếp vào, Chỉ xếp vào, Tránh, Ưu tiên) ----------


def restrict_slots(
    spec: ConstraintSpec, problem: Problem, lesson: Lesson, *, inside: bool
) -> set[int] | None:
    """Ô được phép: inside=True -> chỉ các ô khớp thời gian; False -> trừ các ô khớp.
    Phạm vi có chọn phòng mà tiết còn phòng khác để dùng thì không giới hạn ô."""
    if not problem.lesson_matches(spec.scope, lesson):
        return None
    if spec.scope.room_ids and not set(lesson.rooms) <= set(spec.scope.room_ids):
        return None
    return {s.id for s in problem.slots_of(lesson.class_id) if s.matches(spec.time) == inside}


def apply_slots(spec: ConstraintSpec, m: "SolverModel", *, inside: bool) -> None:
    """Phạt/cấm các tiết thuộc phạm vi nằm ở ô không được phép."""
    for lesson in m.lessons(spec.scope):
        for slot, _ in m.placements(lesson):
            if slot.matches(spec.time) == inside:
                continue
            use = m.scoped_use(spec.scope, lesson, slot.id)
            if use is not None:
                m.forbid(spec, use)


def evaluate_slots(spec: ConstraintSpec, ctx: EvalContext, *, inside: bool) -> Evaluation:
    ev = Evaluation()
    where = time_text(spec.time)
    for item in ctx.placed(spec.scope):
        ok = ctx.slot(item).matches(spec.time) == inside
        message = f"{ctx.item_text(item)} – {ctx.p.teacher_text(item.teacher_id)}: " + (
            f"nằm ngoài {where}" if inside else f"nằm trong {where}"
        )
        ev.check(
            ok,
            Violation(
                message,
                [ctx.cell(item)],
                class_id=item.class_id,
                teacher_id=item.teacher_id,
                room_id=item.room_id,
            ),
        )
    return ev


# ---------- Nhóm ----------


def class_subject_groups(problem: Problem, scope: Scope) -> dict[tuple[int, int], list[Lesson]]:
    """(lớp, môn) -> các dòng phân công thuộc phạm vi (môn nhiều GV có nhiều dòng)."""
    groups: dict[tuple[int, int], list[Lesson]] = defaultdict(list)
    for lesson in problem.lessons_in(scope):
        groups[(lesson.class_id, lesson.subject_id)].append(lesson)
    return dict(groups)


def level_days(problem: Problem, level: str) -> list[int]:
    return sorted({s.day for s in problem.level_slots.get(level, [])})


def class_days(problem: Problem, class_id: int) -> list[int]:
    return level_days(problem, problem.class_level(class_id))


def day_text(day: int) -> str:
    return DAY_NAMES.get(day, f"thứ {day + 1}")


def session_text(session: str) -> str:
    return SESSION_NAMES.get(session, session)


def reference_level(problem: Problem, teacher_id: int | None) -> str | None:
    """Cấp dùng làm khung tiết để đếm tiết trống của GV: cấp GV dạy nhiều tiết hơn."""
    counts: dict[str, int] = defaultdict(int)
    for lesson in problem.lessons:
        if lesson.teacher_id == teacher_id:
            counts[problem.class_level(lesson.class_id)] += lesson.count
    for item in problem.background:
        if item.teacher_id == teacher_id:
            counts[problem.class_level(item.class_id)] += 1
    if not counts:
        return None
    return max(sorted(counts), key=lambda level: counts[level])


def grid(problem: Problem, level: str) -> dict[tuple[int, str], list[Slot]]:
    """(thứ, buổi) -> các ô của cấp, theo thứ tự tiết."""
    result: dict[tuple[int, str], list[Slot]] = defaultdict(list)
    for s in problem.level_slots.get(level, []):
        result[(s.day, s.session)].append(s)
    for items in result.values():
        items.sort(key=lambda s: s.number)
    return dict(result)


def overlapping_pairs(items: Sequence[Placed], problem: Problem) -> list[tuple[Placed, Placed]]:
    """Các cặp tiết chồng giờ (ít nhất một tiết thuộc lần xếp này)."""
    ordered = sorted(
        items, key=lambda x: (problem.slot[x.slot_id].day, problem.slot[x.slot_id].start)
    )
    pairs = []
    for i, a in enumerate(ordered):
        sa = problem.slot[a.slot_id]
        for b in ordered[i + 1 :]:
            sb = problem.slot[b.slot_id]
            if sb.day != sa.day or sb.start >= sa.end:
                break
            if not (a.fixed and b.fixed):
                pairs.append((a, b))
    return pairs


def gap_count(busy: Sequence[bool]) -> int:
    """Số tiết trống xen giữa (có tiết trước và sau trong cùng buổi)."""
    marks = [i for i, b in enumerate(busy) if b]
    if len(marks) < 2:
        return 0
    return sum(1 for i in range(marks[0], marks[-1] + 1) if not busy[i])


# ---------- Hàm CP-SAT ----------


def or2(m: "SolverModel", a: Any, b: Any) -> Any:
    """a hoặc b, với a, b là biến 0/1 hoặc hằng 0/1."""
    if isinstance(a, int) and isinstance(b, int):
        return 1 if (a or b) else 0
    if isinstance(a, int):
        return 1 if a else b
    if isinstance(b, int):
        return 1 if b else a
    var = m.new_bool("or")
    m.cp.AddMaxEquality(var, [a, b])
    return var


def gap_vars(m: "SolverModel", busy: Sequence[Any]) -> list[Any]:
    """Biến "tiết trống xen giữa" cho một buổi; busy: biến 0/1 hoặc hằng theo thứ tự tiết.
    Biến chỉ bị chặn dưới (đủ để giới hạn / phạt số tiết trống)."""
    n = len(busy)
    if n < 3:
        return []
    before: list[Any] = [0] * n
    after: list[Any] = [0] * n
    for i in range(1, n):
        before[i] = or2(m, before[i - 1], busy[i - 1])
    for i in range(n - 2, -1, -1):
        after[i] = or2(m, after[i + 1], busy[i + 1])
    gaps = []
    for i in range(1, n - 1):
        if (isinstance(busy[i], int) and busy[i]) or (isinstance(before[i], int) and not before[i]):
            continue
        if isinstance(after[i], int) and not after[i]:
            continue
        g = m.new_bool("gap")
        m.cp.Add(g >= before[i] + after[i] - busy[i] - 1)
        gaps.append(g)
    return gaps
