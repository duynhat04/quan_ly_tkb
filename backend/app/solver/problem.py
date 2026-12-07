"""Dữ liệu đầu vào của bộ xếp TKB, dạng thuần Python (không phụ thuộc CSDL hay API).

- Slot: một ô (cấp, thứ, buổi, tiết) kèm giờ đồng hồ thật. TH và THCS có khung tiết riêng,
  giờ chuông lệch nhau, nên so trùng luôn theo giờ đồng hồ (Slot.overlaps).
- Lesson: một dòng phân công (lớp, môn, GV) cần xếp `count` tiết/tuần. Môn nhiều GV cùng dạy
  một lớp (KHTN, Lịch sử và Địa lí…) là nhiều Lesson, mỗi GV một phần.
- Placed: một tiết đã nằm trên TKB (kết quả xếp, ô đã khóa, hoặc TKB cấp khác giữ nguyên).

Không có điều kiện xếp nào ở đây: mọi điều kiện là plugin trong app/solver/constraints.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property

from app.solver.spec import Scope, TimeSpec
from app.solver.text import DAY_NAMES, SESSION_NAMES, Names

LEVEL_SHORT = {"primary": "TH", "secondary": "THCS"}
DAYS = (1, 2, 3, 4, 5, 6)


@dataclass(frozen=True)
class Slot:
    id: int
    level: str
    day: int
    session: str
    number: int  # tiết thứ mấy trong buổi
    start: int  # phút tính từ 0h
    end: int
    period_id: int

    def overlaps(self, other: "Slot") -> bool:
        return self.day == other.day and self.start < other.end and other.start < self.end

    def covers(self, minute: int) -> bool:
        return self.start <= minute < self.end

    def matches(self, time: TimeSpec) -> bool:
        return time.matches(self.day, self.session, self.number, self.start, self.end)


@dataclass(frozen=True)
class ClassInfo:
    id: int
    code: str
    level: str
    grade: int
    homeroom_teacher_id: int | None = None


@dataclass(frozen=True)
class TeacherInfo:
    id: int
    code: str
    name: str
    department_id: int | None = None


@dataclass(frozen=True)
class SubjectInfo:
    id: int
    code: str
    name: str


@dataclass(frozen=True)
class RoomInfo:
    id: int
    code: str
    name: str
    room_type: str = "standard"


@dataclass(frozen=True)
class Lesson:
    """Một dòng phân công cần xếp: `count` tiết/tuần của (lớp, môn, GV)."""

    id: int
    class_id: int
    subject_id: int
    teacher_id: int | None
    count: int
    rooms: tuple[int, ...] = ()  # phòng có thể dùng; rỗng = không cần phòng
    part_name: str | None = None

    @property
    def key(self) -> tuple[int, int, int | None]:
        return (self.class_id, self.subject_id, self.teacher_id)


@dataclass(frozen=True)
class Placed:
    """Một tiết trên TKB. fixed=True: tiết của cấp không xếp lần này (giữ nguyên, chỉ chiếm
    giờ của GV và phòng)."""

    class_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    slot_id: int
    fixed: bool = False

    @property
    def key(self) -> tuple[int, int, int | None]:
        return (self.class_id, self.subject_id, self.teacher_id)


@dataclass(frozen=True)
class Locked:
    """Ô đã khóa (xếp lại một phần): tiết này giữ đúng ô, đúng phòng."""

    lesson_id: int
    slot_id: int
    room_id: int | None = None


@dataclass
class Problem:
    slots: list[Slot]
    classes: dict[int, ClassInfo]
    teachers: dict[int, TeacherInfo]
    subjects: dict[int, SubjectInfo]
    rooms: dict[int, RoomInfo]
    lessons: list[Lesson]
    levels: frozenset[str]  # các cấp được xếp lần này
    plan_periods: dict[tuple[int, int], int] = field(default_factory=dict)  # (lớp, môn) -> tiết
    plan_doubles: dict[tuple[int, int], int] = field(default_factory=dict)  # (lớp, môn) -> lần
    background: list[Placed] = field(default_factory=list)
    locked: list[Locked] = field(default_factory=list)
    hints: list[tuple[int, int]] = field(default_factory=list)  # (lesson_id, slot_id)
    names: Names = field(default_factory=Names)

    # ---------- Tra cứu ----------

    @cached_property
    def slot(self) -> dict[int, Slot]:
        return {s.id: s for s in self.slots}

    @cached_property
    def level_slots(self) -> dict[str, list[Slot]]:
        result: dict[str, list[Slot]] = defaultdict(list)
        for s in sorted(self.slots, key=lambda s: (s.day, s.start, s.level)):
            result[s.level].append(s)
        return dict(result)

    @cached_property
    def lesson(self) -> dict[int, Lesson]:
        return {lesson.id: lesson for lesson in self.lessons}

    @cached_property
    def lessons_by_key(self) -> dict[tuple[int, int, int | None], Lesson]:
        return {lesson.key: lesson for lesson in self.lessons}

    @cached_property
    def mixed_levels(self) -> bool:
        return len({s.level for s in self.slots}) > 1

    def class_level(self, class_id: int) -> str:
        return self.classes[class_id].level

    def slots_of(self, class_id: int) -> list[Slot]:
        return self.level_slots.get(self.class_level(class_id), [])

    def teacher_levels(self, teacher_id: int | None) -> set[str]:
        """Các cấp GV có tiết (theo phân công lần xếp này và TKB giữ nguyên)."""
        levels = {self.class_level(x.class_id) for x in self.lessons if x.teacher_id == teacher_id}
        levels |= {
            self.class_level(p.class_id) for p in self.background if p.teacher_id == teacher_id
        }
        return levels

    # ---------- Phạm vi ----------

    def matches(
        self,
        scope: Scope,
        class_id: int,
        subject_id: int,
        teacher_id: int | None,
        rooms: Iterable[int | None] = (),
    ) -> bool:
        """Một tiết (lớp, môn, GV, phòng) có thuộc phạm vi không: khác kiểu là "và",
        cùng kiểu là "hoặc"."""
        info = self.classes[class_id]
        if scope.levels and info.level not in scope.levels:
            return False
        if scope.grades and info.grade not in scope.grades:
            return False
        if scope.class_ids and class_id not in scope.class_ids:
            return False
        if scope.subject_ids and subject_id not in scope.subject_ids:
            return False
        if scope.teacher_ids and teacher_id not in scope.teacher_ids:
            return False
        if scope.department_ids:
            teacher = self.teachers.get(teacher_id) if teacher_id is not None else None
            if teacher is None or teacher.department_id not in scope.department_ids:
                return False
        return not scope.room_ids or any(r in scope.room_ids for r in rooms)

    def lesson_matches(self, scope: Scope, lesson: Lesson) -> bool:
        return self.matches(
            scope, lesson.class_id, lesson.subject_id, lesson.teacher_id, lesson.rooms
        )

    def lessons_in(self, scope: Scope) -> list[Lesson]:
        return [x for x in self.lessons if self.lesson_matches(scope, x)]

    def classes_in(self, scope: Scope) -> list[int]:
        """Lớp thuộc phạm vi (theo cấp/khối/lớp; nếu chọn môn, GV, tổ, phòng thì lớp có tiết
        khớp). Chỉ các lớp của cấp đang xếp."""
        direct = Scope(levels=scope.levels, grades=scope.grades, class_ids=scope.class_ids)
        indirect = scope.kinds() - {"levels", "grades", "class_ids"}
        result = []
        for class_id, info in sorted(self.classes.items()):
            if info.level not in self.levels:
                continue
            if direct.levels and info.level not in direct.levels:
                continue
            if direct.grades and info.grade not in direct.grades:
                continue
            if direct.class_ids and class_id not in direct.class_ids:
                continue
            if indirect and not any(
                x.class_id == class_id and self.lesson_matches(scope, x) for x in self.lessons
            ):
                continue
            result.append(class_id)
        return result

    def teachers_in(self, scope: Scope) -> list[int]:
        """GV thuộc phạm vi: chọn GV/tổ thì lọc trực tiếp; chọn cấp thì GV có tiết ở cấp đó;
        chọn lớp, khối, môn, phòng thì GV có tiết khớp. Chỉ GV có tiết cần xếp."""
        result = []
        teaching = {x.teacher_id for x in self.lessons if x.teacher_id is not None}
        for teacher_id in sorted(teaching):
            teacher = self.teachers.get(teacher_id)
            if scope.teacher_ids and teacher_id not in scope.teacher_ids:
                continue
            if scope.department_ids and (
                teacher is None or teacher.department_id not in scope.department_ids
            ):
                continue
            if scope.levels and not (self.teacher_levels(teacher_id) & set(scope.levels)):
                continue
            rest = Scope(
                grades=scope.grades,
                class_ids=scope.class_ids,
                subject_ids=scope.subject_ids,
                room_ids=scope.room_ids,
            )
            if not rest.is_school() and not any(
                x.teacher_id == teacher_id and self.lesson_matches(rest, x) for x in self.lessons
            ):
                continue
            result.append(teacher_id)
        return result

    def rooms_in(self, scope: Scope) -> list[int]:
        """Phòng thuộc phạm vi: chọn phòng thì đúng các phòng đó; nếu không, các phòng mà
        tiết khớp phạm vi có thể dùng."""
        if scope.room_ids:
            return sorted(r for r in scope.room_ids if r in self.rooms)
        found = {r for x in self.lessons_in(scope) for r in x.rooms}
        return sorted(found)

    # ---------- Hiển thị ----------

    def slot_text(self, slot_id: int) -> str:
        s = self.slot[slot_id]
        text = f"{DAY_NAMES[s.day]}, tiết {s.number} {SESSION_NAMES.get(s.session, s.session)}"
        if self.mixed_levels:
            text += f" ({LEVEL_SHORT.get(s.level, s.level)})"
        return text

    def class_text(self, class_id: int) -> str:
        return f"lớp {self.classes[class_id].code}"

    def teacher_text(self, teacher_id: int | None) -> str:
        if teacher_id is None or teacher_id not in self.teachers:
            return "(chưa có GV)"
        return f"GV {self.teachers[teacher_id].name}"

    def subject_text(self, subject_id: int) -> str:
        return f"môn {self.subjects[subject_id].name}"

    def room_text(self, room_id: int | None) -> str:
        if room_id is None or room_id not in self.rooms:
            return "(không phòng)"
        return self.rooms[room_id].name

    def lesson_text(self, lesson: Lesson) -> str:
        text = f"{self.class_text(lesson.class_id)} {self.subject_text(lesson.subject_id)}"
        if lesson.part_name:
            text += f" ({lesson.part_name})"
        return f"{text} – {self.teacher_text(lesson.teacher_id)}"


# ---------- Giờ đồng hồ ----------


def time_points(slots: Iterable[Slot]) -> dict[tuple[int, int], list[Slot]]:
    """(thứ, phút) -> các ô đang diễn ra tại phút đó, xét tại giờ bắt đầu của mọi ô.

    Hai tiết chồng giờ khi và chỉ khi tiết này chứa giờ bắt đầu của tiết kia, nên chỉ cần xét
    các giờ bắt đầu: "tại mỗi giờ bắt đầu, mỗi GV có tối đa 1 tiết" = không trùng giờ.
    """
    by_day: dict[int, list[Slot]] = defaultdict(list)
    for s in slots:
        by_day[s.day].append(s)
    result: dict[tuple[int, int], list[Slot]] = {}
    for day, items in by_day.items():
        for minute in sorted({s.start for s in items}):
            result[(day, minute)] = [s for s in items if s.covers(minute)]
    return result


def max_non_overlapping(slots: Iterable[Slot]) -> int:
    """Số tiết nhiều nhất xếp được vào các ô đã cho mà không chồng giờ (chọn theo giờ kết thúc
    sớm nhất – tối ưu cho bài toán chọn khoảng)."""
    by_day: dict[int, list[Slot]] = defaultdict(list)
    for s in set(slots):
        by_day[s.day].append(s)
    total = 0
    for items in by_day.values():
        last_end = -1
        for s in sorted(items, key=lambda s: (s.end, s.start)):
            if s.start >= last_end:
                total += 1
                last_end = s.end
    return total
