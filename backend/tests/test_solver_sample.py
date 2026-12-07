"""Tiêu chí nghiệm thu bước B: bộ xếp chạy trên dữ liệu mẫu của trường (2 cấp, bộ điều kiện mẫu
theo quy định) trong vòng 5 phút và đạt 100% điều kiện bắt buộc.

Kết quả được soát lại bằng bộ kiểm tra viết riêng ở đây (không dùng mã của plugin/bộ xếp): đọc
từng điều kiện bắt buộc trong bản chụp của lượt xếp và kiểm tra trực tiếp trên các tiết đã xếp,
so trùng giờ theo giờ đồng hồ (GV dạy cả TH và THCS có giờ chuông khác nhau).
"""

import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Period, SchoolClass, Teacher, TeachingAssignment
from app.models.school_year import SchoolYear
from app.models.solver import SolverRun
from app.services.solver_runs import execute_run
from tests.factories import make_school_year, make_user, sign_in
from tests.school import load_school

LIMIT_SECONDS = 300


@dataclass
class Data:
    periods: dict[int, Period]
    classes: dict[int, SchoolClass]
    teachers: dict[int, Teacher]
    assignments: list[TeachingAssignment]


def _minutes(value: Any) -> int:
    return value.hour * 60 + value.minute


def _start(d: Data, e: dict) -> int:
    return _minutes(d.periods[e["period_id"]].start_time)


def _end(d: Data, e: dict) -> int:
    return _minutes(d.periods[e["period_id"]].end_time)


def _in_scope(d: Data, scope: dict, e: dict) -> bool:
    c = d.classes[e["class_id"]]
    teacher = d.teachers.get(e["teacher_id"]) if e["teacher_id"] else None
    checks = {
        "levels": c.school_level,
        "grades": c.grade,
        "class_ids": c.id,
        "subject_ids": e["subject_id"],
        "teacher_ids": e["teacher_id"],
        "department_ids": teacher.department_id if teacher else None,
        "room_ids": e["room_id"],
    }
    return all(not scope.get(k) or v in scope[k] for k, v in checks.items())


def _in_time(d: Data, time_spec: dict, day: int, period: Period) -> bool:
    if time_spec.get("days") and day not in time_spec["days"]:
        return False
    if time_spec.get("sessions") and period.session not in time_spec["sessions"]:
        return False
    if time_spec.get("periods") and period.period_number not in time_spec["periods"]:
        return False
    start, end = _minutes(period.start_time), _minutes(period.end_time)
    if time_spec.get("clock_from"):
        h, m = map(int, time_spec["clock_from"].split(":"))
        if end <= h * 60 + m:
            return False
    if time_spec.get("clock_to"):
        h, m = map(int, time_spec["clock_to"].split(":"))
        if start >= h * 60 + m:
            return False
    return True


def _overlaps(d: Data, a: dict, b: dict) -> bool:
    return a["day"] == b["day"] and _start(d, a) < _end(d, b) and _start(d, b) < _end(d, a)


# ---------- Bộ soát từng loại điều kiện bắt buộc ----------


def _weekly_lessons(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    got = Counter((e["class_id"], e["subject_id"], e["teacher_id"]) for e in entries)
    errors = []
    for a in d.assignments:
        e = {"class_id": a.class_id, "subject_id": a.subject_id, "teacher_id": a.teacher_id}
        if not _in_scope(d, rule["scope"], {**e, "room_id": None}):
            continue
        n = got[(a.class_id, a.subject_id, a.teacher_id)]
        if n != a.periods_per_week:
            errors.append(f"lớp {a.class_id} môn {a.subject_id}: {n}/{a.periods_per_week}")
    return errors


def _period_length(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    levels = rule["scope"].get("levels") or ["primary", "secondary"]
    return [
        f"tiết {p.id} dài {_minutes(p.end_time) - _minutes(p.start_time)} phút"
        for p in d.periods.values()
        if p.school_level in levels
        and _minutes(p.end_time) - _minutes(p.start_time) != rule["params"]["minutes"]
    ]


def _max_periods(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    p = rule["params"]
    owner = "class_id" if p["per"] == "class" else "teacher_id"
    count: Counter = Counter()
    for e in entries:
        if not _in_scope(d, rule["scope"], e) or e[owner] is None:
            continue
        session = d.periods[e["period_id"]].session if p["unit"] == "session" else ""
        count[(e[owner], e["day"], session)] += 1
    return [f"{k}: {n} tiết" for k, n in count.items() if n > p["max"]]


def _no_overlap(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    key = {"teacher": "teacher_id", "class": "class_id", "room": "room_id"}[rule["params"]["per"]]
    items = [e for e in entries if e[key] is not None and _in_scope(d, rule["scope"], e)]
    errors = []
    by_owner = defaultdict(list)
    for e in items:
        by_owner[(e[key], e["day"])].append(e)
    for group in by_owner.values():
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                if _overlaps(d, a, b):
                    errors.append(f"trùng giờ: {a} / {b}")
    return errors


def _concurrent_capacity(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    assert rule["params"]["per"] == "room", "bộ soát chỉ hỗ trợ sức chứa theo từng phòng"
    limit = rule["params"]["max"]
    errors = []
    by_room = defaultdict(list)
    for e in entries:
        if e["room_id"] is not None and _in_scope(d, rule["scope"], e):
            by_room[(e["room_id"], e["day"])].append(e)
    for (room, day), group in by_room.items():
        for e in group:
            moment = _start(d, e)
            n = sum(1 for x in group if _start(d, x) <= moment < _end(d, x))
            if n > limit:
                errors.append(f"phòng {room} thứ {day + 1} lúc {moment}: {n} lớp")
    return errors


def _fixed_slot(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    cells = {(e["class_id"], e["day"], e["period_id"]): e for e in entries}
    errors = []
    taught = {(a.class_id, a.subject_id) for a in d.assignments}
    for class_id, c in d.classes.items():
        subjects = [s for (cid, s) in taught if cid == class_id]
        relevant = [
            s
            for s in subjects
            if _in_scope(
                d,
                rule["scope"],
                {"class_id": class_id, "subject_id": s, "teacher_id": None, "room_id": None},
            )
        ]
        if not relevant:
            continue
        for p in d.periods.values():
            if p.school_level != c.school_level:
                continue
            for day in range(1, 7):
                if not _in_time(d, rule["time"], day, p):
                    continue
                e = cells.get((class_id, day, p.id))
                if e is None or e["subject_id"] not in relevant:
                    errors.append(f"lớp {c.code} thứ {day + 1} tiết {p.id}: {e}")
    return errors


def _forbid_slots(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    return [
        f"xếp vào ô cấm: {e}"
        for e in entries
        if _in_scope(d, rule["scope"], e)
        and _in_time(d, rule["time"], e["day"], d.periods[e["period_id"]])
    ]


def _only_slots(d: Data, rule: dict, entries: list[dict]) -> list[str]:
    return [
        f"xếp ngoài ô cho phép: {e}"
        for e in entries
        if _in_scope(d, rule["scope"], e)
        and not _in_time(d, rule["time"], e["day"], d.periods[e["period_id"]])
    ]


CHECKERS: dict[str, Callable[[Data, dict, list[dict]], list[str]]] = {
    "weekly_lessons": _weekly_lessons,
    "period_length": _period_length,
    "max_periods": _max_periods,
    "no_overlap": _no_overlap,
    "concurrent_capacity": _concurrent_capacity,
    "fixed_slot": _fixed_slot,
    "forbid_slots": _forbid_slots,
    "only_slots": _only_slots,
}


def _load(db: Session, year: SchoolYear) -> Data:
    def by_id(model) -> dict:
        return {x.id: x for x in db.scalars(select(model).where(model.school_year_id == year.id))}

    return Data(
        periods=by_id(Period),
        classes=by_id(SchoolClass),
        teachers=by_id(Teacher),
        assignments=list(
            db.scalars(
                select(TeachingAssignment).where(TeachingAssignment.school_year_id == year.id)
            )
        ),
    )


def test_xep_du_lieu_mau_dat_moi_dieu_kien_bat_buoc(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    load_school(client, year, with_timetable=False)
    template = client.post(f"/api/school-years/{year.id}/constraint-sets/template")
    assert template.status_code == 201, template.text

    body = {
        "set_id": template.json()["id"],
        "levels": ["primary", "secondary"],
        "apply_date": "2026-09-14",
        "time_limit": 120,
        "variants": 1,
    }
    check = client.post(f"/api/school-years/{year.id}/solver/precheck", json=body).json()
    assert check["can_run"], check["issues"]
    created = client.post(f"/api/school-years/{year.id}/solver-runs", json=body)
    assert created.status_code == 201, created.text

    started = time.monotonic()
    execute_run(db, created.json()["id"])
    elapsed = time.monotonic() - started
    assert elapsed <= LIMIT_SECONDS, f"Chạy {elapsed:.0f} giây"

    run = client.get(f"/api/solver-runs/{created.json()['id']}").json()
    assert run["status"] == "succeeded", run["result"]
    variant = client.get(f"/api/solver-runs/{run['id']}/variants/1").json()
    entries = variant["entries"]
    data = _load(db, year)
    assert len(entries) == sum(a.periods_per_week for a in data.assignments)

    # Bộ xếp tự báo 100% điều kiện bắt buộc...
    required = [r for r in variant["report"] if r["strength"] == "required"]
    assert required and all(r["percent"] == 100.0 for r in required), [
        (r["text"], r["violations"][:2]) for r in required if r["violated"]
    ]
    # ...và bộ soát độc lập cũng xác nhận từng điều kiện
    snapshot = db.get_one(SolverRun, run["id"]).constraints_snapshot
    checked = 0
    for rule in snapshot:
        if rule["strength"] != "required":
            continue
        checker = CHECKERS.get(rule["type_code"])
        assert checker is not None, f"Chưa có bộ soát cho loại {rule['type_code']}"
        errors = checker(data, rule, entries)
        assert errors == [], (rule["text"], errors[:3])
        checked += 1
    assert checked == len(required)

    # Có GV dạy cả hai cấp và các tiết của họ ở hai cấp không trùng giờ đồng hồ
    dual = {t.id for t in data.teachers.values() if t.teaches_primary and t.teaches_secondary}
    dual_entries = [e for e in entries if e["teacher_id"] in dual]
    levels = {data.periods[e["period_id"]].school_level for e in dual_entries}
    assert levels == {"primary", "secondary"}
    assert _no_overlap(data, {"scope": {}, "params": {"per": "teacher"}}, dual_entries) == []

    # Tự kiểm tra bộ soát: hai tiết khác số tiết nhưng chồng giờ đồng hồ phải bị bắt
    th, thcs = next(
        (a, b)
        for a in data.periods.values()
        for b in data.periods.values()
        if a.school_level == "primary"
        and b.school_level == "secondary"
        and a.period_number != b.period_number
        and _minutes(a.start_time) < _minutes(b.end_time)
        and _minutes(b.start_time) < _minutes(a.end_time)
    )
    teacher = next(iter(dual))
    class_th = next(c.id for c in data.classes.values() if c.school_level == "primary")
    class_thcs = next(c.id for c in data.classes.values() if c.school_level == "secondary")
    fake = [
        {
            "class_id": class_th,
            "subject_id": 0,
            "teacher_id": teacher,
            "room_id": None,
            "day": 2,
            "period_id": th.id,
        },
        {
            "class_id": class_thcs,
            "subject_id": 0,
            "teacher_id": teacher,
            "room_id": None,
            "day": 2,
            "period_id": thcs.id,
        },
    ]
    assert len(_no_overlap(data, {"scope": {}, "params": {"per": "teacher"}}, fake)) == 1

    # Báo cáo có % từng điều kiện ưu tiên
    soft = run["variants"][0]["soft"]
    assert soft and all(0 <= s["percent"] <= 100 for s in soft)
