"""Sinh tên đăng nhập, tạo tài khoản cho giáo viên."""

import re
import unicodedata

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")
USERNAME_RULE = (
    "Tên đăng nhập dài 3–50 ký tự, chỉ gồm chữ thường không dấu, số và các dấu . _ - "
    "(bắt đầu bằng chữ hoặc số)."
)


def strip_diacritics(value: str) -> str:
    """Bỏ dấu tiếng Việt: "Nguyễn Thị Đào" -> "Nguyen Thi Dao"."""
    value = value.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def plain_key(value: str) -> str:
    """Chuỗi để so khớp không phân biệt dấu, hoa/thường, khoảng trắng: " Sáng " -> "sang"."""
    return re.sub(r"\s+", " ", strip_diacritics(value).strip().lower())


def username_from_name(full_name: str) -> str:
    """Tên + chữ cái đầu của họ và tên đệm: "Nguyễn Thị Lan" -> "lannt"."""
    words = re.findall(r"[a-z0-9]+", strip_diacritics(full_name).lower())
    if not words:
        return "gv"
    return words[-1] + "".join(word[0] for word in words[:-1])


def username_from_code(code: str) -> str:
    """Mã GV làm tên đăng nhập: "GV012" -> "gv012"."""
    value = re.sub(r"[^a-z0-9._-]", "", strip_diacritics(code).lower())
    return value or "gv"


def make_unique(base: str, taken: set[str]) -> str:
    """Thêm số vào cuối nếu trùng: lannt, lannt2, lannt3..."""
    base = base[:45]
    if len(base) < 3:
        base = (base + "gv")[:3] if base else "gv1"
    candidate = base
    number = 2
    while candidate in taken:
        candidate = f"{base}{number}"
        number += 1
    taken.add(candidate)
    return candidate


def username_problem(username: str) -> str | None:
    if not USERNAME_PATTERN.match(username):
        return USERNAME_RULE
    return None
