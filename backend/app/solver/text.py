"""Viết điều kiện thành câu tiếng Việt để người dùng kiểm tra lại (vd "GV Nguyễn Văn A không xếp
sáng thứ Hai – bắt buộc"). Không đoán giới tính từ tên nên dùng "GV" thay cho "Thầy/Cô"."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.solver.spec import Scope, TimeSpec

DAY_NAMES = {1: "thứ Hai", 2: "thứ Ba", 3: "thứ Tư", 4: "thứ Năm", 5: "thứ Sáu", 6: "thứ Bảy"}
SESSION_NAMES = {"morning": "sáng", "afternoon": "chiều"}
LEVEL_NAMES = {"primary": "Tiểu học", "secondary": "THCS"}
STRENGTH_TEXT = {
    "required": "bắt buộc",
    "high": "ưu tiên cao",
    "medium": "ưu tiên trung bình",
    "low": "ưu tiên thấp",
}


@dataclass
class Names:
    """Tra tên theo mã số để viết câu. Thiếu tên thì ghi "(đã xóa)"."""

    teachers: dict[int, str] = field(default_factory=dict)
    classes: dict[int, str] = field(default_factory=dict)
    subjects: dict[int, str] = field(default_factory=dict)
    departments: dict[int, str] = field(default_factory=dict)
    rooms: dict[int, str] = field(default_factory=dict)

    @staticmethod
    def _get(book: dict[int, str], key: int) -> str:
        return book.get(key, f"(đã xóa #{key})")

    def teacher(self, key: int) -> str:
        return self._get(self.teachers, key)

    def school_class(self, key: int) -> str:
        return self._get(self.classes, key)

    def subject(self, key: int) -> str:
        return self._get(self.subjects, key)

    def department(self, key: int) -> str:
        return self._get(self.departments, key)

    def room(self, key: int) -> str:
        return self._get(self.rooms, key)


def join(items: Iterable[str]) -> str:
    values = list(items)
    if len(values) <= 1:
        return "".join(values)
    return ", ".join(values[:-1]) + " và " + values[-1]


def number_ranges(values: Iterable[int]) -> str:
    """[1, 2, 3, 5] -> "1–3, 5"."""
    numbers = sorted(set(values))
    parts: list[str] = []
    start = prev = None
    for number in numbers + [None]:
        if start is None:
            start = prev = number
            continue
        if number is not None and prev is not None and number == prev + 1:
            prev = number
            continue
        parts.append(str(start) if start == prev else f"{start}–{prev}")
        start = prev = number
    return ", ".join(parts)


def scope_parts(scope: Scope, names: Names) -> list[str]:
    """Các cụm danh từ mô tả phạm vi, cụm chính đứng đầu."""
    parts: list[str] = []
    if scope.teacher_ids:
        parts.append(join(f"GV {names.teacher(i)}" for i in scope.teacher_ids))
    if scope.department_ids:
        # Tên tổ thường đã có chữ "Tổ" ("Tổ khối 1"): không thêm lần nữa
        depts = [names.department(i) for i in scope.department_ids]
        if all(d.lower().startswith("tổ ") for d in depts):
            parts.append(join(depts))
        else:
            parts.append("tổ " + join(depts))
    if scope.subject_ids:
        parts.append("môn " + join(names.subject(i) for i in scope.subject_ids))
    if scope.room_ids:
        parts.append(join(names.room(i) for i in scope.room_ids))
    if scope.class_ids:
        parts.append("lớp " + join(names.school_class(i) for i in scope.class_ids))
    if scope.grades:
        parts.append("khối " + join(str(g) for g in scope.grades))
    if scope.levels:
        if len(scope.levels) == 2:
            parts.append("cả hai cấp")
        else:
            parts.append("cấp " + LEVEL_NAMES[scope.levels[0]])
    return parts


def capitalize(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def scope_text(scope: Scope, names: Names, empty: str = "toàn trường") -> str:
    """ "Môn GDTC (cấp THCS)"; rỗng -> "toàn trường"."""
    parts = scope_parts(scope, names)
    if not parts:
        return empty
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} ({', '.join(parts[1:])})"


def scope_suffix(scope: Scope, names: Names) -> str:
    """Phần thêm sau "Mỗi lớp", "Mỗi GV": " (cấp Tiểu học)" hoặc ""."""
    parts = scope_parts(scope, names)
    return f" ({', '.join(parts)})" if parts else ""


def time_text(time: TimeSpec, empty: str = "mọi tiết") -> str:
    """ "sáng thứ Hai", "tiết 1–3 buổi sáng", "từ 07:00 đến 09:00 thứ Ba"."""
    if time.is_empty():
        return empty
    pieces: list[str] = []
    session = ""
    if len(time.sessions) == 1:
        session = SESSION_NAMES[time.sessions[0]]
    if time.periods:
        pieces.append("tiết " + number_ranges(time.periods))
        if session:
            pieces.append("buổi " + session)
    elif session:
        pieces.append(session)
    if time.days:
        pieces.append(", ".join(DAY_NAMES[d] for d in time.days))
    if time.clock_from and time.clock_to:
        pieces.append(f"từ {time.clock_from} đến {time.clock_to}")
    return " ".join(pieces)


def strength_text(strength: str, weight: int) -> str:
    text = STRENGTH_TEXT.get(strength, strength)
    if strength != "required" and weight:
        text += f" (trọng số {weight})"
    return text
