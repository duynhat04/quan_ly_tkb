"""Bộ xếp TKB (OR-Tools CP-SAT) và kiểm tra trước, chạy trên bài toán nhỏ không cần CSDL.

Kết quả luôn được soát lại bằng `check_hard` (viết riêng trong tests/solver_data.py, không dùng
mã plugin), kể cả trùng giờ đồng hồ của GV dạy hai cấp.
"""

from typing import Any

from app.solver.engine import SolveOptions, solve
from app.solver.precheck import run_precheck
from app.solver.problem import Locked, Placed
from tests.solver_data import (
    BASIC,
    C1A,
    C6A,
    C6B,
    P6A,
    PTIN,
    T2,
    T3,
    TA,
    TIN,
    TOAN,
    Spec,
    check_hard,
    school,
    specs,
)

FAST = {"workers": 4, "seed": 1}


def _solve(problem, rules, **options: Any):
    return solve(problem, rules, SolveOptions(**{"time_limit": 10, **FAST, **options}))


def _cells(placements: list[Placed]) -> set[tuple]:
    return {(p.key, p.slot_id) for p in placements if not p.fixed}


def _monday_morning(problem, placements: list[Placed], teacher_id: int) -> list[Placed]:
    return [
        p
        for p in placements
        if p.teacher_id == teacher_id
        and problem.slot[p.slot_id].day == 1
        and problem.slot[p.slot_id].session == "morning"
    ]


# ---------- Xếp cơ bản ----------


def test_xep_du_va_dung_moi_dieu_kien_bat_buoc() -> None:
    problem = school()
    rules = specs(*BASIC)
    result = _solve(problem, rules, variants=3)

    assert result.status == "ok", result.message
    assert len(result.variants) == 3
    for variant in result.variants:
        assert check_hard(problem, variant.placements) == []
        for rule, ev in zip(rules, variant.evaluations, strict=True):
            assert ev.violated == 0, (rule.type_code, [v.message for v in ev.violations])
    assert result.stats["lessons"] == 29


def test_cac_phuong_an_khac_nhau_it_nhat_10_phan_tram() -> None:
    problem = school()
    result = _solve(problem, specs(*BASIC), variants=3)
    cells = [_cells(v.placements) for v in result.variants]
    for i in range(len(cells)):
        for j in range(i + 1, len(cells)):
            changed = len(cells[i] - cells[j])
            assert changed >= 3, f"Phương án {i + 1} và {j + 1} chỉ khác {changed} tiết"


def test_gv_hai_cap_khong_trung_gio_dong_ho_du_khac_so_tiet() -> None:
    """T3 dạy 1A tiết 2 sáng thứ Hai (TH, 7:40–8:15). Tiết 1 (7:00–7:45) và tiết 2 (7:50–8:35)
    THCS đều chồng giờ với tiết đó, nên tiết của 6A phải vào tiết 3 (8:50)."""
    problem = school([(C1A, TA, T3, 1), (C6A, TA, T3, 1)])
    rules = specs(
        *BASIC,
        Spec(
            "only_slots",
            scope={"class_ids": [C1A], "subject_ids": [TA]},
            time={"days": [1], "sessions": ["morning"], "periods": [2]},
        ),
        Spec(
            "only_slots",
            scope={"class_ids": [C6A], "subject_ids": [TA]},
            time={"days": [1], "sessions": ["morning"], "periods": [1, 2, 3]},
        ),
    )
    result = _solve(problem, rules, variants=1)
    assert result.status == "ok", result.message
    placements = result.variants[0].placements
    assert check_hard(problem, placements) == []
    by_class = {p.class_id: problem.slot[p.slot_id] for p in placements}
    assert (by_class[C1A].level, by_class[C1A].number) == ("primary", 2)
    assert (by_class[C6A].level, by_class[C6A].number) == ("secondary", 3)


def test_gv_hai_cap_khong_con_gio_trong_thi_khong_xep_duoc() -> None:
    problem = school([(C1A, TA, T3, 1), (C6A, TA, T3, 1)])
    rules = specs(
        *BASIC,
        Spec(
            "only_slots",
            scope={"class_ids": [C1A], "subject_ids": [TA]},
            time={"days": [1], "sessions": ["morning"], "periods": [2]},
        ),
        Spec(
            "only_slots",
            scope={"class_ids": [C6A], "subject_ids": [TA]},
            time={"days": [1], "sessions": ["morning"], "periods": [1, 2]},
        ),
    )
    # Kiểm tra trước chỉ soát điều kiện cần (đếm ô); bộ xếp phát hiện và chỉ ra nguyên nhân
    result = _solve(problem, rules, variants=1, diagnosis_limit=10)
    assert result.status == "infeasible"
    assert result.diagnosis is not None
    causes = {rules[i].type_code for i, _ in result.diagnosis.items}
    assert causes & {"no_overlap", "only_slots", "weekly_lessons"}
    texts = [v.message for _, ev in result.diagnosis.items for v in ev.violations]
    assert any("Thử Ba" in t for t in texts), texts


def test_xep_chung_hai_cap_trong_mot_lan() -> None:
    problem = school()
    placements = _solve(problem, specs(*BASIC), variants=1).variants[0].placements
    levels = {problem.slot[p.slot_id].level for p in placements}
    assert levels == {"primary", "secondary"}
    t3_levels = {problem.slot[p.slot_id].level for p in placements if p.teacher_id == T3}
    assert t3_levels == {"primary", "secondary"}


def test_mon_nhieu_gv_cung_day_tach_tiet_theo_gv() -> None:
    """Toán 6A do T2 (3 tiết) và T4 (2 tiết) cùng dạy: mỗi GV đủ phần của mình."""
    problem = school([(C6A, TOAN, T2, 3), (C6A, TOAN, 104, 2), (C6B, TOAN, T2, 2)])
    result = _solve(problem, specs(*BASIC), variants=1)
    placements = result.variants[0].placements
    assert check_hard(problem, placements) == []

    def count(class_id: int, teacher_id: int) -> int:
        return sum(1 for p in placements if p.class_id == class_id and p.teacher_id == teacher_id)

    assert (count(C6A, T2), count(C6A, 104), count(C6B, T2)) == (3, 2, 2)


def test_phong_tin_khong_qua_tai() -> None:
    problem = school([(C6A, TIN, T2, 2), (C6B, TIN, 104, 2), (C6A, TOAN, 104, 4)])
    rules = specs(*BASIC, Spec("no_overlap", params={"per": "room"}))
    placements = _solve(problem, rules, variants=1).variants[0].placements
    tin = [p for p in placements if p.subject_id == TIN]
    assert {p.room_id for p in tin} == {PTIN}
    assert len({p.slot_id for p in tin}) == 4
    assert {p.room_id for p in placements if p.subject_id == TOAN} == {P6A}


# ---------- Điều kiện người dùng thêm/tắt ----------


def test_them_dieu_kien_khong_day_sang_thu_hai_thi_ket_qua_tuan_theo() -> None:
    problem = school()
    prefer = Spec(
        "prefer_slots",
        scope={"teacher_ids": [T2]},
        time={"days": [1], "sessions": ["morning"]},
        strength="high",
        weight=100,
    )
    forbid = Spec(
        "forbid_slots", scope={"teacher_ids": [T2]}, time={"days": [1], "sessions": ["morning"]}
    )

    without = _solve(problem, specs(*BASIC, prefer), variants=1).variants[0].placements
    assert len(_monday_morning(problem, without, T2)) == 4  # chưa cấm: dồn vào sáng thứ Hai

    with_forbid = _solve(problem, specs(*BASIC, prefer, forbid), variants=1).variants[0].placements
    assert _monday_morning(problem, with_forbid, T2) == []
    assert check_hard(problem, with_forbid) == []


# ---------- Kiểm tra trước ----------


def test_hai_dieu_kien_bat_buoc_mau_thuan_bao_loi_kem_goi_y() -> None:
    problem = school()
    rules = specs(
        *BASIC,
        Spec("only_slots", scope={"teacher_ids": [T2]}, time={"days": [2]}, id=91),
        Spec("forbid_slots", scope={"teacher_ids": [T2]}, time={"days": [2]}, id=92),
    )
    errors = [i for i in run_precheck(problem, rules) if i.severity == "error"]
    assert len(errors) == 1
    issue = errors[0]
    assert "mâu thuẫn" in issue.message
    assert "GV Thử Hai chỉ xếp vào thứ Ba" in issue.message
    assert "GV Thử Hai không xếp thứ Ba" in issue.message
    assert set(issue.constraint_ids) == {91, 92}
    assert issue.suggestion


def test_mau_thuan_voi_dieu_kien_uu_tien_chi_canh_bao() -> None:
    problem = school()
    rules = specs(
        *BASIC,
        Spec(
            "only_slots",
            scope={"teacher_ids": [T2]},
            time={"days": [2]},
            strength="high",
            weight=100,
        ),
        Spec("forbid_slots", scope={"teacher_ids": [T2]}, time={"days": [2]}),
    )
    issues = run_precheck(problem, rules)
    assert [i.severity for i in issues] == ["warning"]
    assert "không thể cùng đạt" in issues[0].message
    # Vẫn xếp được, điều kiện bắt buộc thắng
    result = _solve(problem, rules, variants=1)
    assert result.status == "ok"
    assert all(
        problem.slot[p.slot_id].day != 2
        for p in result.variants[0].placements
        if p.teacher_id == T2
    )


def test_gv_khong_du_o_ranh_cho_so_tiet() -> None:
    """T3 có 6 tiết THCS nhưng chỉ còn 5 ô rảnh (sáng thứ Bảy)."""
    problem = school([(C6A, TA, T3, 3), (C6B, TA, T3, 3)])
    rules = specs(
        *BASIC,
        Spec("forbid_slots", scope={"teacher_ids": [T3]}, time={"days": [1, 2, 3, 4, 5]}, id=50),
    )
    errors = [i for i in run_precheck(problem, rules) if i.severity == "error"]
    assert len(errors) == 1, errors
    message = errors[0].message
    assert "GV Thử Ba" in message and "6 tiết" in message and "5" in message
    assert 50 in errors[0].constraint_ids
    assert "Nới" in errors[0].suggestion or "nới" in errors[0].suggestion


def test_phong_tin_khong_du_o_cho_so_tiet_tin() -> None:
    problem = school([(C6A, TIN, T2, 2), (C6B, TIN, 104, 2)])
    rules = specs(
        *BASIC,
        Spec("no_overlap", params={"per": "room"}),
        Spec(
            "only_slots",
            scope={"room_ids": [PTIN]},
            time={"days": [1], "sessions": ["morning"], "periods": [1, 2, 3]},
            id=60,
        ),
    )
    errors = [i for i in run_precheck(problem, rules) if i.severity == "error"]
    assert errors, "phải báo phòng Tin không đủ ô"
    assert any("Phòng Tin" in i.message for i in errors), [i.message for i in errors]
    assert any(60 in i.constraint_ids for i in errors)


def test_khong_xep_duoc_thi_chan_doan_dieu_kien_gay_xung_dot() -> None:
    """Bỏ qua kiểm tra trước, chạy thẳng: bộ xếp phải chỉ ra điều kiện nào gây không xếp được."""
    problem = school([(C6A, TA, T3, 3), (C6B, TA, T3, 3)])
    rules = specs(
        *BASIC,
        Spec("forbid_slots", scope={"teacher_ids": [T3]}, time={"days": [1, 2, 3, 4, 5]}),
    )
    result = _solve(problem, rules, variants=2, diagnosis_limit=10)
    assert result.status == "infeasible"
    assert result.variants == []
    assert "Không thể xếp" in result.message
    assert result.diagnosis is not None and result.diagnosis.found
    culprits = {rules[i].type_code for i, _ in result.diagnosis.items}
    assert culprits & {"forbid_slots", "weekly_lessons", "no_overlap"}
    assert all(rules[i].is_required for i, _ in result.diagnosis.items)


# ---------- Khóa ô, xếp lại một phần ----------


def test_khoa_10_o_xep_lai_giu_nguyen() -> None:
    problem = school()
    rules = specs(*BASIC)
    first = _solve(problem, rules, variants=1).variants[0].placements
    kept = [p for p in first if not p.fixed][::2][:10]
    assert len(kept) == 10
    locks = [Locked(problem.lessons_by_key[p.key].id, p.slot_id, p.room_id) for p in kept]

    again = school(locked=locks)
    result = _solve(again, rules, variants=3)
    assert result.status == "ok"
    for variant in result.variants:
        cells = _cells(variant.placements)
        assert all((p.key, p.slot_id) in cells for p in kept)
        assert check_hard(again, variant.placements) == []


def test_o_khoa_trai_dieu_kien_bat_buoc_bao_loi_truoc() -> None:
    problem = school()
    monday_secondary = next(s for s in problem.slots if s.level == "secondary" and s.day == 1)
    lesson = next(x for x in problem.lessons if x.teacher_id == T2)
    problem.locked = [Locked(lesson.id, monday_secondary.id, None)]
    rules = specs(*BASIC, Spec("forbid_slots", scope={"teacher_ids": [T2]}, time={"days": [1]}))
    errors = [i for i in run_precheck(problem, rules) if i.severity == "error"]
    assert errors and "khóa" in errors[0].message


# ---------- Báo cáo điều kiện ưu tiên ----------


def test_bao_cao_phan_tram_va_vi_tri_vi_pham() -> None:
    """Muốn mọi tiết Toán 6A vào tiết 1 thứ Hai: chỉ 1/4 tiết đạt -> 25%, chỉ rõ lớp, GV, ô."""
    problem = school()
    rules = specs(
        *BASIC,
        Spec(
            "prefer_slots",
            scope={"class_ids": [C6A], "subject_ids": [TOAN]},
            time={"days": [1], "sessions": ["morning"], "periods": [1]},
            strength="medium",
            weight=30,
        ),
    )
    variant = _solve(problem, rules, variants=1).variants[0]
    ev = variant.evaluations[-1]
    assert (ev.total, ev.violated, ev.percent) == (4, 3, 25.0)
    assert variant.score == 25.0
    violation = ev.violations[0]
    data = violation.to_dict(problem)
    assert "6A" in data["message"] and "Thử Hai" in data["message"]
    assert data["class_id"] == C6A and data["teacher_id"] == T2
    assert data["cells"] and {"class_id", "day", "period_id"} <= set(data["cells"][0])


def test_diem_la_trung_binh_co_trong_so() -> None:
    problem = school()
    rules = specs(
        *BASIC,
        Spec(
            "prefer_slots",
            scope={"class_ids": [C6A], "subject_ids": [TOAN]},
            time={"days": [1], "sessions": ["morning"], "periods": [1]},
            strength="medium",
            weight=30,
        ),
        Spec(
            "avoid_slots",
            scope={"class_ids": [C6B]},
            time={"days": [6]},
            strength="high",
            weight=100,
        ),
    )
    variant = _solve(problem, rules, variants=1).variants[0]
    assert variant.evaluations[-1].percent == 100.0
    assert variant.score == round((25.0 * 30 + 100.0 * 100) / 130, 1)


# ---------- Dừng ----------


class _StopAfterFirst:
    def __init__(self) -> None:
        self.found = 0
        self.reports: list[tuple[float, str]] = []

    def report(self, fraction: float, message: str, data: dict[str, Any]) -> None:
        self.reports.append((fraction, message))
        self.found = max(self.found, data.get("solutions") or 0)

    def should_stop(self) -> bool:
        return self.found >= 1


def test_dung_giu_phuong_an_da_tim_duoc() -> None:
    progress = _StopAfterFirst()
    result = solve(
        school(), specs(*BASIC), SolveOptions(time_limit=30, variants=3, **FAST), progress
    )
    assert result.status == "ok"
    assert result.stopped
    assert len(result.variants) == 1
    assert "Đã dừng" in result.message
    assert progress.reports and all(0 <= f <= 1 for f, _ in progress.reports)


class _StopNow:
    def report(self, fraction: float, message: str, data: dict[str, Any]) -> None:
        pass

    def should_stop(self) -> bool:
        return True


def test_dung_ngay_tu_dau() -> None:
    result = solve(school(), specs(*BASIC), SolveOptions(time_limit=30, **FAST), _StopNow())
    assert result.status == "stopped"
    assert result.variants == []


# ---------- Không hard-code điều kiện ----------


def test_khong_hard_code_dieu_kien() -> None:
    """Bộ xếp không tự thêm ràng buộc: thiếu điều kiện "GV không dạy trùng giờ" thì hai tiết
    của T3 được phép trùng ô; thêm điều kiện đó vào bộ thì không xếp được nữa."""
    problem = school([(C6A, TA, T3, 1), (C6B, TA, T3, 1)])
    one_slot = Spec(
        "only_slots",
        scope={"teacher_ids": [T3]},
        time={"days": [1], "sessions": ["morning"], "periods": [1]},
    )
    result = _solve(problem, specs(Spec("weekly_lessons"), one_slot), variants=1)
    assert result.status == "ok"
    assert len({p.slot_id for p in result.variants[0].placements}) == 1

    rules = specs(Spec("weekly_lessons"), one_slot, Spec("no_overlap", params={"per": "teacher"}))
    assert any(i.severity == "error" for i in run_precheck(problem, rules))
    assert _solve(problem, rules, variants=1).status == "infeasible"
