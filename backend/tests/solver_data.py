"""Bài toán xếp TKB nhỏ dựng thẳng bằng Python (không cần CSDL) cho test bộ xếp.

Hai cấp có giờ chuông lệch nhau: TH tiết 35 phút (sáng 4 tiết, chiều 3 tiết, thứ Hai–Bảy),
THCS tiết 45 phút (sáng 5 tiết, thứ Hai–Bảy). GV "T3" dạy cả hai cấp.
"""

from dataclasses import dataclass, field
from typing import Any

from app.solver.constraints import ConstraintSpec, get_plugin
from app.solver.problem import (
    ClassInfo,
    Lesson,
    Placed,
    Problem,
    RoomInfo,
    Slot,
    SubjectInfo,
    TeacherInfo,
)
from app.solver.spec import Scope, TimeSpec
from app.solver.text import Names

TH_TIMES = {
    "morning": [(7, 0), (7, 40), (8, 35), (9, 15)],
    "afternoon": [(14, 0), (14, 40), (15, 20)],
}
THCS_TIMES = {"morning": [(7, 0), (7, 50), (8, 50), (9, 40), (10, 30)]}


def build_slots(levels: tuple[str, ...] = ("primary", "secondary")) -> list[Slot]:
    slots: list[Slot] = []
    period_id = 0
    for level in levels:
        times, length = (TH_TIMES, 35) if level == "primary" else (THCS_TIMES, 45)
        for session, starts in times.items():
            for number, (hour, minute) in enumerate(starts, start=1):
                period_id += 1
                start = hour * 60 + minute
                for day in range(1, 7):
                    slots.append(
                        Slot(
                            len(slots),
                            level,
                            day,
                            session,
                            number,
                            start,
                            start + length,
                            period_id,
                        )
                    )
    return slots


@dataclass
class Spec:
    """Viết gọn một điều kiện cho test."""

    type_code: str
    scope: dict[str, Any] = field(default_factory=dict)
    time: dict[str, Any] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    strength: str = "required"
    weight: int = 0
    id: int | None = None

    def build(self, index: int) -> ConstraintSpec:
        plugin = get_plugin(self.type_code)
        assert plugin is not None
        return ConstraintSpec(
            type_code=self.type_code,
            scope=Scope.model_validate(self.scope),
            time=TimeSpec.model_validate(self.time),
            params=plugin.parse_params(self.params),
            strength=self.strength,
            weight=self.weight if self.strength != "required" else 0,
            id=self.id if self.id is not None else index + 1,
        )


def specs(*items: Spec) -> list[ConstraintSpec]:
    return [item.build(i) for i, item in enumerate(items)]


# Mã số trong bài toán nhỏ
C1A, C6A, C6B = 1, 6, 7
T1, T2, T3, T4 = 101, 102, 103, 104  # T1: GVCN 1A; T2: THCS; T3: hai cấp; T4: THCS
TOAN, TV, TA, CC, TIN = 201, 202, 203, 204, 205
P1A, P6A, P6B, PTIN = 301, 306, 307, 310
DEPT_A, DEPT_B = 401, 402


def school(lessons: list[tuple[int, int, int, int]] | None = None, **extra: Any) -> Problem:
    """lessons: (lớp, môn, GV, số tiết). Mặc định: 1A Toán 5, TV 8, TA 2 (T3);
    6A Toán 4 (T2), TA 3 (T3); 6B Toán 4 (T4), TA 3 (T3)."""
    rows = lessons or [
        (C1A, TOAN, T1, 5),
        (C1A, TV, T1, 8),
        (C1A, TA, T3, 2),
        (C6A, TOAN, T2, 4),
        (C6A, TA, T3, 3),
        (C6B, TOAN, T4, 4),
        (C6B, TA, T3, 3),
    ]
    default_room = {C1A: P1A, C6A: P6A, C6B: P6B}
    built = [
        Lesson(i, c, s, t, n, (PTIN,) if s == TIN else (default_room[c],))
        for i, (c, s, t, n) in enumerate(rows)
    ]
    teachers = {
        T1: TeacherInfo(T1, "T1", "Thử Một", DEPT_A),
        T2: TeacherInfo(T2, "T2", "Thử Hai", DEPT_B),
        T3: TeacherInfo(T3, "T3", "Thử Ba", DEPT_B),
        T4: TeacherInfo(T4, "T4", "Thử Bốn", DEPT_B),
    }
    problem = Problem(
        slots=build_slots(),
        classes={
            C1A: ClassInfo(C1A, "1A", "primary", 1, T1),
            C6A: ClassInfo(C6A, "6A", "secondary", 6, T2),
            C6B: ClassInfo(C6B, "6B", "secondary", 6, T4),
        },
        teachers=teachers,
        subjects={
            TOAN: SubjectInfo(TOAN, "TOAN", "Toán"),
            TV: SubjectInfo(TV, "TV", "Tiếng Việt"),
            TA: SubjectInfo(TA, "TA", "Tiếng Anh"),
            CC: SubjectInfo(CC, "CC", "Chào cờ"),
            TIN: SubjectInfo(TIN, "TIN", "Tin học"),
        },
        rooms={
            P1A: RoomInfo(P1A, "P1A", "Phòng 1A"),
            P6A: RoomInfo(P6A, "P6A", "Phòng 6A"),
            P6B: RoomInfo(P6B, "P6B", "Phòng 6B"),
            PTIN: RoomInfo(PTIN, "PTIN", "Phòng Tin", "computer"),
        },
        lessons=built,
        levels=frozenset({"primary", "secondary"}),
        names=Names(
            teachers={t.id: t.name for t in teachers.values()},
            classes={C1A: "1A", C6A: "6A", C6B: "6B"},
            subjects={TOAN: "Toán", TV: "Tiếng Việt", TA: "Tiếng Anh", CC: "Chào cờ", TIN: "Tin"},
            departments={DEPT_A: "Tổ A", DEPT_B: "Tổ B"},
        ),
    )
    for key, value in extra.items():
        setattr(problem, key, value)
    return problem


BASIC = (
    Spec("weekly_lessons"),
    Spec("no_overlap", params={"per": "teacher"}),
    Spec("no_overlap", params={"per": "class"}),
    Spec("forbid_slots", scope={"levels": ["primary"]}, time={"days": [6]}),
)


# ---------- Kiểm tra độc lập (không dùng mã plugin) ----------


def check_hard(problem: Problem, placements: list[Placed]) -> list[str]:
    """Tự soát các điều kiện bắt buộc cơ bản trên kết quả: đủ tiết, không trùng giờ GV (theo
    giờ đồng hồ), không trùng lớp, TH không học thứ Bảy."""
    errors = []
    active = [p for p in placements if not p.fixed]
    for lesson in problem.lessons:
        n = sum(1 for p in active if p.key == lesson.key)
        if n != lesson.count:
            errors.append(f"{lesson.key}: {n}/{lesson.count}")
    for i, a in enumerate(placements):
        sa = problem.slot[a.slot_id]
        for b in placements[i + 1 :]:
            sb = problem.slot[b.slot_id]
            same_time = sa.day == sb.day and sa.start < sb.end and sb.start < sa.end
            if not same_time:
                continue
            if a.teacher_id is not None and a.teacher_id == b.teacher_id:
                errors.append(f"GV {a.teacher_id} trùng giờ {sa} / {sb}")
            if a.class_id == b.class_id:
                errors.append(f"Lớp {a.class_id} trùng {sa} / {sb}")
    for p in active:
        s = problem.slot[p.slot_id]
        if s.level == "primary" and s.day == 6:
            errors.append(f"TH học thứ Bảy: {p}")
    return errors
