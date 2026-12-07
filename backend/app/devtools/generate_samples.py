"""Sinh dữ liệu mẫu (tên giả) cho một trường TH&THCS và ghi ra data/samples/.

    uv run python -m app.devtools.generate_samples

Gồm:
  - danh-muc-mau.xlsx: khung tiết, tổ CM, 40 GV (7 GV dạy cả hai cấp), môn, phòng,
    23 lớp (TH 15 lớp khối 1–5, THCS 8 lớp khối 6–9), kế hoạch tiết theo CT GDPT 2018, phân công.
    KHTN và Lịch sử và Địa lí ở THCS do 2 GV cùng dạy một lớp (tách tiết theo phân môn).
  - danh-muc-loi-3-dong.xlsx: như trên nhưng cố ý sai đúng 3 dòng (để kiểm tra báo lỗi).
  - tkb-th-mau.xlsx, tkb-thcs-mau.xlsx: TKB đang dùng, không trùng GV/phòng/lớp.

TKB được xếp bằng thuật toán tham lam đơn giản (chọn môn khó xếp nhất trước, thử lại nếu bế tắc);
bộ xếp OR-Tools thật sẽ làm ở giai đoạn sau.
"""

import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import ROOT_DIR
from app.services.catalog_import import (
    ASSIGNMENTS,
    CATALOG_SHEETS,
    CLASSES,
)
from app.services.import_templates import build_template
from app.services.timetable_import import TIMETABLE_SHEET

OUTPUT_DIR = ROOT_DIR / "data" / "samples"
SEED = 2026

TH, THCS = "TH", "THCS"

# ---------- Khung tiết ----------

PERIODS = {
    TH: {
        "Sáng": [("07:00", "07:35"), ("07:40", "08:15"), ("08:35", "09:10"), ("09:15", "09:50")],
        "Chiều": [("14:00", "14:35"), ("14:40", "15:15"), ("15:20", "15:55")],
    },
    THCS: {
        "Sáng": [
            ("07:00", "07:45"),
            ("07:50", "08:35"),
            ("08:50", "09:35"),
            ("09:40", "10:25"),
            ("10:30", "11:15"),
        ],
    },
}
DAYS = {TH: [1, 2, 3, 4, 5], THCS: [1, 2, 3, 4, 5, 6]}  # 1 = Thứ 2

# ---------- Môn học: mã, tên, viết tắt, cấp, loại phòng cần, tiết cố định ----------

SUBJECTS = [
    ("CC", "Chào cờ", "Chào cờ", "", "", "x"),
    ("SHL", "Sinh hoạt lớp", "SHL", "", "", "x"),
    ("HDTN", "Hoạt động trải nghiệm", "HĐTN", "", "", ""),
    ("TV", "Tiếng Việt", "T.Việt", TH, "", ""),
    ("TOAN", "Toán", "Toán", "", "", ""),
    ("DD", "Đạo đức", "Đạo đức", TH, "", ""),
    ("TNXH", "Tự nhiên và Xã hội", "TNXH", TH, "", ""),
    ("KH", "Khoa học", "K.học", TH, "", ""),
    ("LSDL", "Lịch sử và Địa lí", "Sử-Địa", "", "", ""),
    ("TA", "Tiếng Anh", "T.Anh", "", "", ""),
    ("TIN", "Tin học", "Tin", "", "Tin học", ""),
    ("CN", "Công nghệ", "C.nghệ", "", "", ""),
    ("GDTC", "Giáo dục thể chất", "GDTC", "", "Thể chất", ""),
    ("AN", "Âm nhạc", "Â.nhạc", "", "", ""),
    ("MT", "Mĩ thuật", "M.thuật", "", "", ""),
    ("NV", "Ngữ văn", "N.văn", THCS, "", ""),
    ("GDCD", "Giáo dục công dân", "GDCD", THCS, "", ""),
    ("KHTN", "Khoa học tự nhiên", "KHTN", THCS, "", ""),
    ("GDDP", "Giáo dục địa phương", "GDĐP", THCS, "", ""),
]

# ---------- Kế hoạch tiết/tuần theo CT GDPT 2018 ----------

COMMON_TH = {"CC": 1, "SHL": 1, "HDTN": 1, "GDTC": 2, "AN": 1, "MT": 1, "DD": 1, "TOAN": 5}
PLAN = {
    1: {**COMMON_TH, "TV": 12, "TOAN": 3, "TNXH": 2, "TA": 2},
    2: {**COMMON_TH, "TV": 10, "TNXH": 2, "TA": 2},
    3: {**COMMON_TH, "TV": 7, "TNXH": 2, "TA": 4, "TIN": 1, "CN": 1},
    4: {**COMMON_TH, "TV": 7, "LSDL": 2, "KH": 2, "TA": 4, "TIN": 1, "CN": 1},
    5: {**COMMON_TH, "TV": 7, "LSDL": 2, "KH": 2, "TA": 4, "TIN": 1, "CN": 1},
}
THCS_PLAN = {
    "NV": 4,
    "TOAN": 4,
    "TA": 3,
    "GDCD": 1,
    "LSDL": 3,
    "KHTN": 4,
    "CN": 1,
    "TIN": 1,
    "GDTC": 2,
    "AN": 1,
    "MT": 1,
    "CC": 1,
    "SHL": 1,
    "HDTN": 1,
    "GDDP": 1,
}
for _grade in (6, 7, 8, 9):
    PLAN[_grade] = dict(THCS_PLAN)
# Số tiết đôi/tuần (cột "Số tiết đôi" của kế hoạch tiết): Ngữ văn 8, 9 mỗi tuần 1 lần 2 tiết liền
DOUBLE_PERIODS = {(8, "NV"): 1, (9, "NV"): 1}

TH_CLASSES = [f"{g}{c}" for g in range(1, 6) for c in "ABC"]
THCS_CLASSES = [f"{g}{c}" for g in range(6, 10) for c in "AB"]

DEPARTMENTS = [
    ("TO1", "Tổ khối 1"),
    ("TO23", "Tổ khối 2–3"),
    ("TO45", "Tổ khối 4–5"),
    ("KHXH", "Tổ Khoa học xã hội"),
    ("KHTN", "Tổ Khoa học tự nhiên"),
    ("NNNK", "Tổ Ngoại ngữ – Năng khiếu"),
]

# ---------- Tên giả ----------

FAMILY = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ"]
FAMILY += ["Ngô", "Dương", "Lý", "Đinh", "Trịnh", "Mai"]
MIDDLE_F = ["Thị", "Ngọc", "Thu", "Thanh", "Hồng", "Kim", "Minh", "Phương"]
MIDDLE_M = ["Văn", "Đức", "Quang", "Minh", "Hữu", "Công", "Xuân", "Thành"]
GIVEN_F = ["Lan", "Hoa", "Hương", "Mai", "Linh", "Trang", "Thảo", "Hà", "Nga", "Yến", "Phương"]
GIVEN_F += ["Hằng", "Nhung", "Vân", "Hạnh", "Thúy", "Loan", "Dung", "Huyền", "Ngân", "Oanh"]
GIVEN_M = ["Hùng", "Dũng", "Nam", "Tuấn", "Bình", "Sơn", "Long", "Phong", "Thắng", "Quân"]
GIVEN_M += ["Khoa", "Trung", "Đức", "Hải", "Toàn", "Việt"]


def fake_names(rng: random.Random, count: int) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    while len(names) < count:
        female = rng.random() < 0.7  # đa số GV là nữ
        name = " ".join(
            [
                rng.choice(FAMILY),
                rng.choice(MIDDLE_F if female else MIDDLE_M),
                rng.choice(GIVEN_F if female else GIVEN_M),
            ]
        )
        if name not in seen:
            seen.add(name)
            names.append(name)
    # Hai GV trùng tên gọi để minh họa tên đăng nhập bị trùng (lannt, lannt2)
    names[4] = "Nguyễn Thị Lan"
    names[22] = "Ngô Thanh Lan"
    return names


# ---------- Giáo viên và phân công ----------


@dataclass
class TeacherDef:
    code: str
    department: str
    quota: int
    primary: bool
    secondary: bool
    head: bool = False
    name: str = ""
    phone: str = ""


@dataclass(frozen=True)
class Share:
    """Phần dạy của một GV trong một môn của một lớp."""

    teacher: str
    periods: int
    part: str | None = None


# (lớp, môn) -> các GV cùng dạy; đa số môn chỉ một GV
Assignments = dict[tuple[str, str], list[Share]]


@dataclass
class SampleData:
    sheets: dict[str, list[list[object]]]
    timetable: dict[str, list[list[object]]]  # TH / THCS -> dòng TKB
    homeroom: dict[str, str] = field(default_factory=dict)
    assignments: Assignments = field(default_factory=dict)


def build_teachers(rng: random.Random) -> list[TeacherDef]:
    teachers: list[TeacherDef] = []

    def add(dept: str, quota: int, primary: bool, secondary: bool, head: bool = False) -> None:
        code = f"GV{len(teachers) + 1:02d}"
        teachers.append(TeacherDef(code, dept, quota, primary, secondary, head))

    for i in range(15):  # GV01–GV15: GVCN Tiểu học
        grade = i // 3 + 1
        dept = "TO1" if grade == 1 else "TO23" if grade <= 3 else "TO45"
        add(dept, 23, True, False, head=i in (0, 3, 9))
    add("TO45", 23, True, False)  # GV16 Đạo đức TH
    add("TO23", 23, True, False)  # GV17 Khoa học, TNXH lớp 3
    add("NNNK", 23, True, False)  # GV18 Tiếng Anh TH
    add("NNNK", 23, True, False)  # GV19 Tiếng Anh TH
    add("NNNK", 23, True, False)  # GV20 GDTC TH
    for dept in ["KHXH"] * 3 + ["KHTN"] * 6 + ["KHXH"] * 3 + ["NNNK"]:  # GV21–GV33 THCS
        add(dept, 19, False, True)
    teachers[20].head = True  # GV21 tổ trưởng KHXH
    teachers[23].head = True  # GV24 tổ trưởng KHTN
    for dept in ["NNNK", "KHTN", "NNNK", "NNNK", "NNNK", "NNNK", "KHTN"]:  # GV34–GV40 hai cấp
        add(dept, 19, True, True)
    teachers[33].head = True  # GV34 tổ trưởng NNNK

    names = fake_names(rng, len(teachers))
    for index, teacher in enumerate(teachers):
        teacher.name = names[index]
        # Số điện thoại giả, đầu 0900 (không phải số thật)
        teacher.phone = f"0900{index + 1:06d}" if index % 4 != 3 else ""
    return teachers


def build_assignments() -> tuple[Assignments, dict[str, str]]:
    """(lớp, môn) -> các GV cùng dạy; và lớp -> GVCN."""
    assign: Assignments = {}
    homeroom: dict[str, str] = {}

    def give(teacher: str, classes: list[str], subjects: list[str]) -> None:
        for school_class in classes:
            grade = int(school_class[0])
            for subject in subjects:
                if subject in PLAN[grade]:
                    assign[(school_class, subject)] = [Share(teacher, PLAN[grade][subject])]

    def split(classes: list[str], subject: str, shares: list[Share]) -> None:
        """Môn do nhiều GV cùng dạy: tổng số tiết các phần bằng kế hoạch."""
        for school_class in classes:
            assert sum(s.periods for s in shares) == PLAN[int(school_class[0])][subject]
            assign[(school_class, subject)] = list(shares)

    for i, school_class in enumerate(TH_CLASSES):
        teacher = f"GV{i + 1:02d}"
        homeroom[school_class] = teacher
        grade = int(school_class[0])
        subjects = ["TV", "TOAN", "CC", "SHL", "HDTN"]
        subjects += ["TNXH"] if grade <= 2 else ["LSDL"] if grade >= 4 else []
        give(teacher, [school_class], subjects)
    give("GV16", TH_CLASSES, ["DD"])
    give("GV17", [c for c in TH_CLASSES if c[0] in "45"], ["KH"])
    give("GV17", [c for c in TH_CLASSES if c[0] == "3"], ["TNXH"])
    give("GV34", ["1A", "1B", "1C"], ["TA"])
    give("GV18", ["2A", "2B", "2C", "3A", "3B", "3C", "4A"], ["TA"])
    give("GV19", ["4B", "4C", "5A", "5B", "5C"], ["TA"])
    give("GV20", TH_CLASSES[:7], ["GDTC"])
    give("GV38", TH_CLASSES[7:], ["GDTC"])
    give("GV35", TH_CLASSES, ["TIN"])
    give("GV40", TH_CLASSES, ["CN"])
    give("GV36", TH_CLASSES, ["AN"])
    give("GV37", TH_CLASSES, ["MT"])

    groups = [["6A", "6B", "7A"], ["7B", "8A", "8B"], ["9A", "9B"]]
    for offset, subject in ((21, "NV"), (24, "TOAN")):
        for i, classes in enumerate(groups):
            give(f"GV{offset + i}", classes, [subject])
    # KHTN: GV chính dạy Vật lí – Hóa học (3 tiết), GV khác trong tổ dạy Sinh học (1 tiết)
    for i, classes in enumerate(groups):
        main, biology = f"GV{27 + i}", f"GV{27 + (i + 1) % 3}"
        split(
            classes,
            "KHTN",
            [Share(main, 3, "Vật lí – Hóa học"), Share(biology, 1, "Sinh học")],
        )
    # Lịch sử và Địa lí: phân môn Lịch sử 2 tiết, Địa lí 1 tiết, do 2 GV
    split(
        ["6A", "6B", "7A", "7B"],
        "LSDL",
        [Share("GV30", 2, "Lịch sử"), Share("GV31", 1, "Địa lí")],
    )
    split(
        ["8A", "8B", "9A", "9B"],
        "LSDL",
        [Share("GV31", 2, "Lịch sử"), Share("GV30", 1, "Địa lí")],
    )
    give("GV32", THCS_CLASSES, ["GDCD", "GDDP"])
    give("GV34", ["6A", "6B", "7A"], ["TA"])
    give("GV33", ["7B", "8A", "8B", "9A", "9B"], ["TA"])
    give("GV35", THCS_CLASSES, ["TIN"])
    give("GV40", THCS_CLASSES, ["CN"])
    give("GV36", THCS_CLASSES, ["AN"])
    give("GV37", THCS_CLASSES, ["MT"])
    give("GV39", THCS_CLASSES, ["GDTC"])
    thcs_homeroom = ["GV21", "GV24", "GV27", "GV22", "GV25", "GV28", "GV23", "GV26"]
    for school_class, teacher in zip(THCS_CLASSES, thcs_homeroom, strict=True):
        homeroom[school_class] = teacher
        give(teacher, [school_class], ["CC", "SHL", "HDTN"])

    for school_class in TH_CLASSES + THCS_CLASSES:
        for subject in PLAN[int(school_class[0])]:
            if (school_class, subject) not in assign:  # pragma: no cover - kiểm tra dữ liệu mẫu
                raise RuntimeError(f"Chưa phân công {school_class} {subject}")
    return assign, homeroom


# ---------- Xếp TKB mẫu ----------


def _minutes(text: str) -> int:
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


@dataclass(frozen=True)
class Slot:
    level: str
    day: int
    session: str
    number: int
    start: int
    end: int


def build_slots(level: str) -> list[Slot]:
    slots = []
    for day in DAYS[level]:
        for session, periods in PERIODS[level].items():
            for number, (start, end) in enumerate(periods, start=1):
                slots.append(Slot(level, day, session, number, _minutes(start), _minutes(end)))
    return slots


def schedule(
    assign: Assignments, rng: random.Random, attempts: int = 200
) -> dict[tuple[str, Slot], tuple[str, str]]:
    """Xếp mọi tiết: (lớp, ô) -> (môn, GV). Không trùng GV theo giờ thực tế, mỗi môn ≤ 2 tiết/ngày
    (trừ môn nhiều tiết như Tiếng Việt lớp 1)."""
    slots = {TH: build_slots(TH), THCS: build_slots(THCS)}
    for _ in range(attempts):
        result = _try_schedule(assign, slots, rng)
        if result is not None:
            return result
    raise RuntimeError("Không xếp được TKB mẫu")  # pragma: no cover


def _try_schedule(
    assign: Assignments, slots: dict[str, list[Slot]], rng: random.Random
) -> dict[tuple[str, Slot], tuple[str, str]] | None:
    placed: dict[tuple[str, Slot], tuple[str, str]] = {}
    class_used: dict[str, set[Slot]] = defaultdict(set)
    teacher_busy: dict[str, list[Slot]] = defaultdict(list)
    per_day: dict[tuple[str, str, int], int] = defaultdict(int)

    def level_of(school_class: str) -> str:
        return TH if int(school_class[0]) <= 5 else THCS

    def teacher_free(teacher: str, slot: Slot) -> bool:
        return not any(
            b.day == slot.day and b.start < slot.end and slot.start < b.end
            for b in teacher_busy[teacher]
        )

    def put(school_class: str, slot: Slot, subject: str, teacher: str) -> None:
        placed[(school_class, slot)] = (subject, teacher)
        class_used[school_class].add(slot)
        teacher_busy[teacher].append(slot)
        per_day[(school_class, subject, slot.day)] += 1

    # Tiết cố định: Chào cờ đầu tuần, Sinh hoạt lớp cuối tuần
    remaining: dict[tuple[str, str, str], int] = {}
    for (school_class, subject), shares in assign.items():
        level = level_of(school_class)
        level_slots = slots[level]
        for share in shares:
            count = share.periods
            if subject == "CC":
                put(school_class, level_slots[0], subject, share.teacher)
                count -= 1
            elif subject == "SHL":
                last_day = [s for s in level_slots if s.day == DAYS[level][-1]]
                put(school_class, last_day[-1], subject, share.teacher)
                count -= 1
            if count:
                remaining[(school_class, subject, share.teacher)] = count

    def cap(school_class: str, subject: str) -> int:
        total = PLAN[int(school_class[0])][subject]
        days = len(DAYS[level_of(school_class)])
        return max(2, -(-total // days))

    def options(school_class: str, subject: str, teacher: str) -> list[Slot]:
        limit = cap(school_class, subject)
        return [
            slot
            for slot in slots[level_of(school_class)]
            if slot not in class_used[school_class]
            and per_day[(school_class, subject, slot.day)] < limit
            and teacher_free(teacher, slot)
        ]

    while remaining:
        # Chọn môn có ít lựa chọn nhất (khó xếp nhất) để xếp trước
        best_key, best_options = None, None
        for key in remaining:
            found = options(*key)
            if best_options is None or len(found) < len(best_options):
                best_key, best_options = key, found
                if not found:
                    break
        assert best_key is not None and best_options is not None
        if not best_options:
            return None
        school_class, subject, teacher = best_key
        # Ưu tiên ngày môn này còn ít tiết, rồi chọn ngẫu nhiên
        best_options.sort(key=lambda s: (per_day[(school_class, subject, s.day)], rng.random()))
        put(school_class, best_options[0], subject, teacher)
        remaining[best_key] -= 1
        if remaining[best_key] == 0:
            del remaining[best_key]
    return placed


# ---------- Ghép thành các sheet ----------


def build_sample_data(seed: int = SEED) -> SampleData:
    rng = random.Random(seed)
    teachers = build_teachers(rng)
    assign, homeroom = build_assignments()

    periods = [
        [level, session, number, start, end]
        for level, sessions in PERIODS.items()
        for session, items in sessions.items()
        for number, (start, end) in enumerate(items, start=1)
    ]
    teacher_rows = [
        [
            t.code,
            t.name,
            t.department,
            "x" if t.head else None,
            t.quota,
            "x" if t.primary else None,
            "x" if t.secondary else None,
            t.phone or None,
        ]
        for t in teachers
    ]
    subject_rows = [
        [c, n, s, lv or None, rt or None, fx or None] for c, n, s, lv, rt, fx in SUBJECTS
    ]
    room_rows = [[f"P{100 + i + 1}", f"Phòng {100 + i + 1}", "Thường", 35] for i in range(15)]
    room_rows += [[f"P{200 + i + 1}", f"Phòng {200 + i + 1}", "Thường", 45] for i in range(8)]
    room_rows += [
        ["PTIN", "Phòng Tin học", "Tin học", 40],
        ["PAN", "Phòng Âm nhạc", "Âm nhạc", 40],
        ["PTN", "Phòng thí nghiệm", "Thí nghiệm", 40],
        ["SAN", "Sân thể dục", "Thể chất", None],
    ]
    rng_size = random.Random(seed + 1)
    class_rooms = {c: f"P{101 + i}" for i, c in enumerate(TH_CLASSES)}
    class_rooms |= {c: f"P{201 + i}" for i, c in enumerate(THCS_CLASSES)}
    class_rows = [
        [c, f"Lớp {c}", int(c[0]), homeroom[c], class_rooms[c], rng_size.randint(28, 38)]
        for c in TH_CLASSES + THCS_CLASSES
    ]
    plan_rows = [
        [grade, subject, count, DOUBLE_PERIODS.get((grade, subject), 0)]
        for grade, items in PLAN.items()
        for subject, count in items.items()
    ]
    assignment_rows = [
        [share.teacher, school_class, subject, share.periods, share.part]
        for (school_class, subject), shares in sorted(assign.items())
        for share in shares
    ]

    placed = schedule(assign, rng)
    timetable: dict[str, list[list[object]]] = {TH: [], THCS: []}
    for (school_class, slot), (subject, teacher) in sorted(
        placed.items(),
        key=lambda item: (item[0][0][0], item[0][0], item[0][1].day, item[0][1].start),
    ):
        room = (
            "PTIN"
            if subject == "TIN"
            else "SAN"
            if subject == "GDTC"
            else class_rooms[school_class]
        )
        timetable[slot.level].append(
            [school_class, f"Thứ {slot.day + 1}", slot.session, slot.number, subject, teacher, room]
        )

    sheets = {
        "Khung tiết": periods,
        "Tổ chuyên môn": [list(d) for d in DEPARTMENTS],
        "Giáo viên": teacher_rows,
        "Môn học": subject_rows,
        "Phòng": room_rows,
        "Lớp": class_rows,
        "Kế hoạch tiết": plan_rows,
        "Phân công": assignment_rows,
    }
    return SampleData(sheets=sheets, timetable=timetable, homeroom=homeroom, assignments=assign)


def with_three_errors(sheets: dict[str, list[list[object]]]) -> dict[str, list[list[object]]]:
    """Bản sao có đúng 3 dòng sai, không kéo theo lỗi ở dòng khác.

    1. Sheet Giáo viên, dòng cuối: thêm GV trùng mã GV05.
    2. Sheet Lớp, lớp 3B: bỏ trống cột Khối (bắt buộc).
    3. Sheet Phân công, dòng đầu: Mã GV là GV999 (không tồn tại).
    """
    broken = {name: [list(row) for row in rows] for name, rows in sheets.items()}
    duplicate = list(broken["Giáo viên"][4])
    duplicate[1] = "Trần Văn Trùng"
    broken["Giáo viên"].append(duplicate)
    grade_index = [c.key for c in CLASSES.columns].index("grade")
    for row in broken["Lớp"]:
        if row[0] == "3B":
            row[grade_index] = None
    teacher_index = [c.key for c in ASSIGNMENTS.columns].index("teacher_code")
    broken["Phân công"][0][teacher_index] = "GV999"
    return broken


def error_rows_description() -> list[str]:
    teacher_count = len(build_teachers(random.Random(SEED)))
    th_3b = TH_CLASSES.index("3B")
    return [
        f"Giáo viên – dòng {teacher_count + 2}: trùng mã GV05",
        f"Lớp – dòng {th_3b + 2}: thiếu Khối",
        "Phân công – dòng 2: Mã GV999 không tồn tại",
    ]


def write_files(output_dir: Path = OUTPUT_DIR) -> list[Path]:
    data = build_sample_data()
    output_dir.mkdir(parents=True, exist_ok=True)
    intro = [
        "Dữ liệu mẫu, tên giả, số điện thoại giả (đầu 0900).",
        "Trường TH&THCS mẫu: TH 15 lớp (khối 1–5), THCS 8 lớp (khối 6–9), 40 giáo viên.",
        "Số tiết/tuần theo Chương trình GDPT 2018.",
    ]
    files = []
    targets = [
        ("danh-muc-mau.xlsx", data.sheets, intro),
        (
            "danh-muc-loi-3-dong.xlsx",
            with_three_errors(data.sheets),
            [
                *intro,
                "File này CỐ Ý SAI 3 DÒNG để thử chức năng báo lỗi:",
                *error_rows_description(),
            ],
        ),
    ]
    for name, sheets, lines in targets:
        wb = build_template(CATALOG_SHEETS, "DỮ LIỆU MẪU – DANH MỤC", lines, sheets)
        path = output_dir / name
        wb.save(path)
        files.append(path)
    for level, name in ((TH, "tkb-th-mau.xlsx"), (THCS, "tkb-thcs-mau.xlsx")):
        wb = build_template(
            [TIMETABLE_SHEET],
            f"DỮ LIỆU MẪU – TKB {'TIỂU HỌC' if level == TH else 'THCS'} ĐANG DÙNG",
            ["Dữ liệu mẫu. Nhập sau khi đã nhập file danh-muc-mau.xlsx."],
            {TIMETABLE_SHEET.name: data.timetable[level]},
        )
        path = output_dir / name
        wb.save(path)
        files.append(path)
    return files


def main() -> None:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for path in write_files():
        print(f"Đã tạo {path}")


if __name__ == "__main__":
    main()
