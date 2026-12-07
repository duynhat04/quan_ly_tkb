"""Viết phạm vi, thời gian thành cụm từ tiếng Việt (dùng trong câu mô tả điều kiện)."""

from app.solver.spec import Scope, TimeSpec
from app.solver.text import Names, number_ranges, scope_text, time_text


def test_khoang_so_lien_tiep() -> None:
    assert number_ranges([5, 1, 2, 3]) == "1–3, 5"
    assert number_ranges([]) == ""


def test_ten_to_da_co_chu_to_thi_khong_lap() -> None:
    names = Names(departments={1: "Tổ khối 1", 2: "Khoa học tự nhiên"})
    assert scope_text(Scope(department_ids=[1]), names) == "Tổ khối 1"
    assert scope_text(Scope(department_ids=[2]), names) == "tổ Khoa học tự nhiên"


def test_thoi_gian() -> None:
    assert time_text(TimeSpec(days=[1], sessions=["morning"])) == "sáng thứ Hai"
    assert time_text(TimeSpec(sessions=["morning"], periods=[1, 2, 3])) == "tiết 1–3 buổi sáng"
    assert time_text(TimeSpec()) == "mọi tiết"
    clock = TimeSpec(days=[2], clock_from="07:00", clock_to="09:00")
    assert time_text(clock) == "thứ Ba từ 07:00 đến 09:00"
