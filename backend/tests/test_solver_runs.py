"""Lượt xếp TKB qua API: phân quyền theo cấp, kiểm tra trước, chạy (gọi thẳng hàm của worker),
bản chụp điều kiện, phương án, bản nháp, khóa ô và xếp lại một phần, dừng, nhật ký."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.catalog import TeachingAssignment
from app.models.enums import SolverRunStatus
from app.models.solver import SolverRun
from app.models.timetable import BaseTimetable
from app.services.solver_runs import execute_run
from app.worker import claim_next, recover_stale
from tests.factories import make_room, sign_in
from tests.mini import Mini, make_mini

APPLY = "2026-09-07"


@dataclass
class Setup:
    mini: Mini
    set_id: int
    rules: dict[str, int]  # tên gọi -> mã điều kiện
    periods: dict[int, dict[str, Any]]  # period_id -> {level, start, end}


@pytest.fixture
def as_user(make_client, db: Session):
    def login_as(user) -> TestClient:
        return sign_in(make_client(), db, user)

    return login_as


def _assign(db: Session, mini: Mini, school_class, subject, teacher, periods: int) -> None:
    db.add(
        TeachingAssignment(
            school_year_id=mini.year.id,
            class_id=school_class.id,
            subject_id=subject.id,
            teacher_id=teacher.id,
            periods_per_week=periods,
        )
    )


def _add(client: TestClient, set_id: int, body: dict) -> int:
    response = client.post(f"/api/constraint-sets/{set_id}/constraints", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["approval_status"] == "approved"
    return response.json()["id"]


@pytest.fixture
def setup(db: Session, as_user) -> Setup:
    """Trường nhỏ: 1A (TH) và 6A (THCS); GV34 dạy GDTC cả hai cấp; Tin cần phòng máy."""
    mini = make_mini(db)
    p1a, p6a = make_room(db, mini.year, "P1A"), make_room(db, mini.year, "P6A")
    mini.class_1a.default_room_id = p1a.id
    mini.class_6a.default_room_id = p6a.id
    mini.tin.required_room_type = "computer"
    _assign(db, mini, mini.class_1a, mini.tv, mini.gv01, 6)
    _assign(db, mini, mini.class_1a, mini.toan, mini.gv01, 4)
    _assign(db, mini, mini.class_1a, mini.gdtc, mini.gv34, 2)
    _assign(db, mini, mini.class_6a, mini.toan, mini.gv21, 4)
    _assign(db, mini, mini.class_6a, mini.tin, mini.gv22, 2)
    _assign(db, mini, mini.class_6a, mini.gdtc, mini.gv34, 2)
    db.flush()

    admin = as_user(mini.admin)
    created = admin.post(
        f"/api/school-years/{mini.year.id}/constraint-sets", json={"name": "Bộ thử xếp"}
    )
    assert created.status_code == 201, created.text
    set_id = created.json()["id"]
    rules = {
        "du_tiet": _add(admin, set_id, {"type_code": "weekly_lessons", "strength": "required"}),
        "gv": _add(
            admin,
            set_id,
            {"type_code": "no_overlap", "params": {"per": "teacher"}, "strength": "required"},
        ),
        "lop": _add(
            admin,
            set_id,
            {"type_code": "no_overlap", "params": {"per": "class"}, "strength": "required"},
        ),
        "phong": _add(
            admin,
            set_id,
            {"type_code": "no_overlap", "params": {"per": "room"}, "strength": "required"},
        ),
        "th_t7": _add(
            admin,
            set_id,
            {
                "type_code": "forbid_slots",
                "scope": {"levels": ["primary"]},
                "time": {"days": [6]},
                "strength": "required",
            },
        ),
    }
    periods = {}
    for p in admin.get(f"/api/school-years/{mini.year.id}/periods").json():
        start = int(p["start_time"][:2]) * 60 + int(p["start_time"][3:5])
        end = int(p["end_time"][:2]) * 60 + int(p["end_time"][3:5])
        periods[p["id"]] = {"level": p["school_level"], "start": start, "end": end, **p}
    return Setup(mini, set_id, rules, periods)


def _body(s: Setup, levels=("primary", "secondary"), **extra) -> dict:
    return {
        "set_id": s.set_id,
        "levels": list(levels),
        "apply_date": APPLY,
        "time_limit": 10,
        "variants": 2,
        **extra,
    }


def _run(client: TestClient, db: Session, s: Setup, **extra) -> dict:
    """Tạo lượt xếp qua API rồi chạy ngay trong tiến trình test (như worker)."""
    created = client.post(f"/api/school-years/{s.mini.year.id}/solver-runs", json=_body(s, **extra))
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "queued"
    execute_run(db, created.json()["id"])
    return client.get(f"/api/solver-runs/{created.json()['id']}").json()


def _entries(client: TestClient, run: dict, number: int = 1) -> list[dict]:
    variant = client.get(f"/api/solver-runs/{run['id']}/variants/{number}")
    assert variant.status_code == 200, variant.text
    return variant.json()["entries"]


def _verify(s: Setup, entries: list[dict]) -> None:
    """Soát độc lập: đủ tiết theo phân công, không trùng giờ đồng hồ cho GV/lớp/phòng."""
    m = s.mini
    expected = {
        (m.class_1a.id, m.tv.id, m.gv01.id): 6,
        (m.class_1a.id, m.toan.id, m.gv01.id): 4,
        (m.class_1a.id, m.gdtc.id, m.gv34.id): 2,
        (m.class_6a.id, m.toan.id, m.gv21.id): 4,
        (m.class_6a.id, m.tin.id, m.gv22.id): 2,
        (m.class_6a.id, m.gdtc.id, m.gv34.id): 2,
    }
    got: dict[tuple, int] = {}
    for e in entries:
        key = (e["class_id"], e["subject_id"], e["teacher_id"])
        got[key] = got.get(key, 0) + 1
    assert got == expected
    for i, a in enumerate(entries):
        pa = s.periods[a["period_id"]]
        for b in entries[i + 1 :]:
            pb = s.periods[b["period_id"]]
            if a["day"] != b["day"] or not (pa["start"] < pb["end"] and pb["start"] < pa["end"]):
                continue
            assert a["teacher_id"] != b["teacher_id"], (a, b)
            assert a["class_id"] != b["class_id"], (a, b)
            assert a["room_id"] is None or a["room_id"] != b["room_id"], (a, b)
    for e in entries:
        if s.periods[e["period_id"]]["level"] == "primary":
            assert e["day"] != 6
        if e["subject_id"] == m.tin.id:
            assert e["room_id"] == m.room_tin.id


# ---------- Phân quyền ----------


def test_quyen_chay_bo_xep_theo_cap(setup: Setup, as_user) -> None:
    m = setup.mini
    url = f"/api/school-years/{m.year.id}/solver/precheck"
    teacher = as_user(m.u21)
    assert teacher.post(url, json=_body(setup)).status_code == 403
    assert teacher.get("/api/solver/defaults").status_code == 403
    assert teacher.get(f"/api/school-years/{m.year.id}/solver-runs").status_code == 403

    pht_th = as_user(m.pht_th)
    assert pht_th.post(url, json=_body(setup)).status_code == 403
    assert pht_th.post(url, json=_body(setup, levels=["secondary"])).status_code == 403
    assert pht_th.post(url, json=_body(setup, levels=["primary"])).status_code == 200
    assert pht_th.get("/api/solver/defaults").json()["levels"] == ["primary"]

    assert as_user(m.pht_thcs).post(url, json=_body(setup, levels=["secondary"])).status_code == 200
    assert as_user(m.admin).post(url, json=_body(setup)).status_code == 200


def test_pht_khong_xem_luot_xep_cap_khac(setup: Setup, as_user, db: Session) -> None:
    run = _run(as_user(setup.mini.pht_thcs), db, setup, levels=["secondary"])
    other = as_user(setup.mini.pht_th)
    assert other.get(f"/api/solver-runs/{run['id']}").status_code == 404
    assert other.get(f"/api/school-years/{setup.mini.year.id}/solver-runs").json() == []
    assert other.post(f"/api/solver-runs/{run['id']}/variants/1/draft").status_code == 404


# ---------- Kiểm tra trước ----------


def test_kiem_tra_truoc_khong_loi(setup: Setup, as_user) -> None:
    body = (
        as_user(setup.mini.admin)
        .post(f"/api/school-years/{setup.mini.year.id}/solver/precheck", json=_body(setup))
        .json()
    )
    assert body["can_run"] is True
    assert [i for i in body["issues"] if i["severity"] == "error"] == []
    assert body["summary"]["lessons"] == 20
    assert body["summary"]["constraints"] == 5


def test_hai_dieu_kien_mau_thuan_bao_truoc_khi_chay(setup: Setup, as_user) -> None:
    m = setup.mini
    admin = as_user(m.admin)
    only = _add(
        admin,
        setup.set_id,
        {
            "type_code": "only_slots",
            "scope": {"teacher_ids": [m.gv21.id]},
            "time": {"days": [2]},
            "strength": "required",
        },
    )
    never = _add(
        admin,
        setup.set_id,
        {
            "type_code": "forbid_slots",
            "scope": {"teacher_ids": [m.gv21.id]},
            "time": {"days": [2]},
            "strength": "required",
        },
    )
    check = admin.post(f"/api/school-years/{m.year.id}/solver/precheck", json=_body(setup)).json()
    assert check["can_run"] is False
    error = next(i for i in check["issues"] if i["severity"] == "error")
    assert "mâu thuẫn" in error["message"] and "Lê Văn Nam" in error["message"]
    assert set(error["constraint_ids"]) == {only, never}
    assert error["suggestion"]

    started = admin.post(f"/api/school-years/{m.year.id}/solver-runs", json=_body(setup))
    assert started.status_code == 409
    assert started.json()["code"] == "precheck_failed"
    assert started.json()["issues"][0]["constraint_ids"]


def test_gv_khong_du_o_ranh_bao_ro_va_goi_y(setup: Setup, as_user) -> None:
    """GV34 có 4 tiết nhưng chỉ còn sáng thứ Bảy: 1A không học thứ Bảy nên không xếp được."""
    m = setup.mini
    admin = as_user(m.admin)
    _add(
        admin,
        setup.set_id,
        {
            "type_code": "forbid_slots",
            "scope": {"teacher_ids": [m.gv34.id]},
            "time": {"days": [1, 2, 3, 4, 5]},
            "strength": "required",
        },
    )
    check = admin.post(f"/api/school-years/{m.year.id}/solver/precheck", json=_body(setup)).json()
    assert check["can_run"] is False
    messages = " ".join(i["message"] for i in check["issues"] if i["severity"] == "error")
    assert "Vũ Thị Hà" in messages and "1A" in messages
    assert all(i["suggestion"] for i in check["issues"] if i["severity"] == "error")


# ---------- Chạy, bản chụp, phương án ----------


def test_chay_luu_ban_chup_va_phuong_an(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    run = _run(admin, db, setup)

    assert run["status"] == "succeeded", run
    assert run["finished"] is True
    assert run["mode"] == "full"
    assert run["progress"]["fraction"] == 1
    assert 1 <= len(run["variants"]) <= 2
    assert all(v["hard_ok"] for v in run["variants"])

    stored = db.get(SolverRun, run["id"])
    assert stored is not None
    assert [c["id"] for c in stored.constraints_snapshot] == list(setup.rules.values())
    assert all(c["text"] for c in stored.constraints_snapshot)

    for variant in run["variants"]:
        _verify(setup, _entries(admin, run, variant["number"]))
    detail = admin.get(f"/api/solver-runs/{run['id']}/variants/1").json()
    assert {r["constraint_id"] for r in detail["report"]} == set(setup.rules.values())
    assert all(r["percent"] == 100.0 for r in detail["report"])
    assert {c["code"] for c in detail["lookup"]["classes"]} == {"1A", "6A"}

    action = db.scalar(
        select(AuditLog.action).where(
            AuditLog.entity_type == "solver_run", AuditLog.entity_id == str(run["id"])
        )
    )
    assert action == "create"


def test_ban_chup_khong_doi_khi_sua_bo_dieu_kien(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    run = _run(admin, db, setup)
    toggled = admin.patch(
        f"/api/constraints/{setup.rules['th_t7']}/enabled", json={"is_enabled": False}
    )
    assert toggled.status_code == 200
    stored = db.get(SolverRun, run["id"])
    assert stored is not None
    assert setup.rules["th_t7"] in [c["id"] for c in stored.constraints_snapshot]


def test_them_va_tat_khong_day_sang_thu_hai(setup: Setup, as_user, db: Session) -> None:
    """Tiêu chí: thêm "Thầy Nam không dạy sáng thứ Hai" thì kết quả tuân theo; tắt đi thì kết quả
    thay đổi (có điều kiện ưu tiên kéo tiết của thầy về sáng thứ Hai)."""
    m = setup.mini
    admin = as_user(m.admin)
    monday_morning = {"days": [1], "sessions": ["morning"]}
    _add(
        admin,
        setup.set_id,
        {
            "type_code": "prefer_slots",
            "scope": {"teacher_ids": [m.gv21.id]},
            "time": monday_morning,
            "strength": "high",
            "weight": 100,
        },
    )
    forbid = _add(
        admin,
        setup.set_id,
        {
            "type_code": "forbid_slots",
            "scope": {"teacher_ids": [m.gv21.id]},
            "time": monday_morning,
            "strength": "required",
        },
    )

    def nam_monday(run: dict) -> int:
        return sum(
            1
            for e in _entries(admin, run)
            if e["teacher_id"] == m.gv21.id
            and e["day"] == 1
            and setup.periods[e["period_id"]]["session"] == "morning"
        )

    with_rule = _run(admin, db, setup, variants=1)
    assert with_rule["status"] == "succeeded"
    assert nam_monday(with_rule) == 0
    _verify(setup, _entries(admin, with_rule))

    assert (
        admin.patch(f"/api/constraints/{forbid}/enabled", json={"is_enabled": False}).status_code
        == 200
    )
    without = _run(admin, db, setup, variants=1)
    assert nam_monday(without) == 4
    stored = db.get(SolverRun, without["id"])
    assert stored is not None
    assert forbid not in [c["id"] for c in stored.constraints_snapshot]


def test_bao_cao_phan_tram_dieu_kien_uu_tien(setup: Setup, as_user, db: Session) -> None:
    m = setup.mini
    admin = as_user(m.admin)
    soft = _add(
        admin,
        setup.set_id,
        {
            "type_code": "prefer_slots",
            "scope": {"class_ids": [m.class_6a.id], "subject_ids": [m.toan.id]},
            "time": {"days": [1], "sessions": ["morning"], "periods": [1]},
            "strength": "medium",
            "weight": 30,
        },
    )
    run = _run(admin, db, setup, variants=1)
    brief = run["variants"][0]
    assert brief["hard_ok"] is True
    item = next(x for x in brief["soft"] if x["constraint_id"] == soft)
    assert (item["total"], item["violated"], item["percent"]) == (4, 3, 25.0)
    assert brief["score"] == 25.0

    detail = admin.get(f"/api/solver-runs/{run['id']}/variants/1").json()
    report = next(r for r in detail["report"] if r["constraint_id"] == soft)
    assert len(report["violations"]) == 3
    violation = report["violations"][0]
    assert "6A" in violation["message"] and "Lê Văn Nam" in violation["message"]
    assert violation["class_id"] == m.class_6a.id and violation["teacher_id"] == m.gv21.id
    assert violation["cells"][0]["class_id"] == m.class_6a.id


def test_khong_chay_hai_luot_cung_luc(setup: Setup, as_user) -> None:
    admin = as_user(setup.mini.admin)
    url = f"/api/school-years/{setup.mini.year.id}/solver-runs"
    assert admin.post(url, json=_body(setup)).status_code == 201
    second = admin.post(url, json=_body(setup))
    assert second.status_code == 409
    assert "chưa xong" in second.json()["detail"]


def test_gioi_han_thoi_gian_toi_da(setup: Setup, as_user) -> None:
    admin = as_user(setup.mini.admin)
    url = f"/api/school-years/{setup.mini.year.id}/solver-runs"
    assert admin.post(url, json=_body(setup, time_limit=100000)).status_code == 400
    assert admin.post(url, json=_body(setup, time_limit=5)).status_code == 422
    defaults = admin.get("/api/solver/defaults").json()
    assert defaults["time_limit"] == 180


# ---------- Dừng, worker ----------


def test_dung_luot_dang_cho(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    created = admin.post(f"/api/school-years/{setup.mini.year.id}/solver-runs", json=_body(setup))
    run_id = created.json()["id"]
    cancelled = admin.post(f"/api/solver-runs/{run_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "stopped"
    assert cancelled.json()["cancel_requested"] is True
    # Worker nhận lượt đã dừng thì bỏ qua
    assert claim_next(db) is None
    assert admin.post(f"/api/solver-runs/{run_id}/cancel").status_code == 409
    actions = db.scalars(
        select(AuditLog.action).where(
            AuditLog.entity_type == "solver_run", AuditLog.entity_id == str(run_id)
        )
    ).all()
    assert set(actions) == {"create", "cancel"}


def test_dung_luot_dang_chay(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    created = admin.post(f"/api/school-years/{setup.mini.year.id}/solver-runs", json=_body(setup))
    run_id = created.json()["id"]
    assert claim_next(db) == run_id
    assert admin.get(f"/api/solver-runs/{run_id}").json()["status"] == "running"
    cancelled = admin.post(f"/api/solver-runs/{run_id}/cancel").json()
    assert cancelled["cancel_requested"] is True and cancelled["status"] == "running"
    run = execute_run(db, run_id)
    assert run.status == SolverRunStatus.STOPPED


def test_worker_danh_dau_luot_bi_bo_do(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    created = admin.post(f"/api/school-years/{setup.mini.year.id}/solver-runs", json=_body(setup))
    run_id = created.json()["id"]
    assert claim_next(db) == run_id
    run = db.get(SolverRun, run_id)
    assert run is not None
    run.heartbeat_at = datetime.now(UTC) - timedelta(minutes=10)
    db.commit()
    assert recover_stale(db) == 1
    db.refresh(run)
    assert run.status == SolverRunStatus.FAILED
    assert "chạy lại" in (run.error or "")


# ---------- Bản nháp, khóa ô, xếp lại một phần ----------


def _draft(client: TestClient, run: dict, number: int = 1) -> dict:
    created = client.post(f"/api/solver-runs/{run['id']}/variants/{number}/draft")
    assert created.status_code == 201, created.text
    group = client.get(f"/api/timetable-groups/{created.json()['group_id']}")
    assert group.status_code == 200
    return group.json()


def test_tao_ban_nhap_tu_phuong_an(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    run = _run(admin, db, setup, variants=1)
    group = _draft(admin, run)
    assert {t["school_level"] for t in group["timetables"]} == {"primary", "secondary"}
    assert all(t["status"] == "draft" for t in group["timetables"])
    assert group["entries"] == 20 and group["locked"] == 0
    assert group["can_edit"] is True
    assert (
        admin.get(f"/api/solver-runs/{run['id']}").json()["variants"][0]["draft_group_id"]
        == (group["group_id"])
    )
    listed = admin.get(f"/api/school-years/{setup.mini.year.id}/timetable-groups").json()
    assert [g["group_id"] for g in listed] == [group["group_id"]]
    # Bản nháp không phải TKB đã ban hành
    published = db.scalars(select(BaseTimetable).where(BaseTimetable.status != "draft")).all()
    assert published == []


def test_khoa_10_o_xep_lai_giu_nguyen(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    run = _run(admin, db, setup, variants=1)
    group = _draft(admin, run)
    chosen = group["entries_list"][::2][:10]
    assert len(chosen) == 10
    locked = admin.post(
        f"/api/timetable-groups/{group['group_id']}/locks",
        json={"entry_ids": [e["id"] for e in chosen], "locked": True},
    )
    assert locked.json() == {"changed": 10, "locked": 10}

    again = _run(admin, db, setup, source_group_id=group["group_id"])
    assert again["mode"] == "partial"
    assert again["status"] == "succeeded", again
    cells = {
        (e["class_id"], e["subject_id"], e["teacher_id"], e["day"], e["period_id"]) for e in chosen
    }
    for variant in again["variants"]:
        entries = _entries(admin, again, variant["number"])
        _verify(setup, entries)
        got = {
            (e["class_id"], e["subject_id"], e["teacher_id"], e["day"], e["period_id"])
            for e in entries
        }
        assert cells <= got
        assert sum(e["locked"] for e in entries) == 10

    log = db.scalar(
        select(AuditLog).where(AuditLog.entity_type == "base_timetable", AuditLog.action == "lock")
    )
    assert log is not None and log.after_data["count"] == 10


def test_khoa_qua_so_tiet_bao_loi(setup: Setup, as_user, db: Session) -> None:
    """Đổi phân công ít tiết hơn số ô đã khóa: kiểm tra trước báo lỗi."""
    m = setup.mini
    admin = as_user(m.admin)
    run = _run(admin, db, setup, variants=1)
    group = _draft(admin, run)
    toan_6a = [
        e
        for e in group["entries_list"]
        if e["subject_id"] == m.toan.id and e["class_id"] == m.class_6a.id
    ]
    admin.post(
        f"/api/timetable-groups/{group['group_id']}/locks",
        json={"entry_ids": [e["id"] for e in toan_6a], "locked": True},
    )
    assignment = db.scalar(
        select(TeachingAssignment).where(
            TeachingAssignment.class_id == m.class_6a.id,
            TeachingAssignment.subject_id == m.toan.id,
        )
    )
    assert assignment is not None
    assignment.periods_per_week = 3
    db.flush()
    check = admin.post(
        f"/api/school-years/{m.year.id}/solver/precheck",
        json=_body(setup, source_group_id=group["group_id"]),
    ).json()
    assert check["can_run"] is False
    assert any("khóa 4 ô" in i["message"] for i in check["issues"])


def test_pht_khong_khoa_ban_nhap_cap_khac(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    group = _draft(admin, _run(admin, db, setup, variants=1))
    pht = as_user(setup.mini.pht_th)
    response = pht.post(
        f"/api/timetable-groups/{group['group_id']}/locks",
        json={"entry_ids": [group["entries_list"][0]["id"]], "locked": True},
    )
    assert response.status_code in (403, 404)
    assert pht.delete(f"/api/timetable-groups/{group['group_id']}").status_code in (403, 404)


def test_xoa_ban_nhap(setup: Setup, as_user, db: Session) -> None:
    admin = as_user(setup.mini.admin)
    run = _run(admin, db, setup, variants=1)
    group = _draft(admin, run)
    assert admin.delete(f"/api/timetable-groups/{group['group_id']}").status_code == 204
    assert admin.get(f"/api/timetable-groups/{group['group_id']}").status_code == 404
    assert (
        admin.get(f"/api/solver-runs/{run['id']}").json()["variants"][0]["draft_group_id"] is None
    )
