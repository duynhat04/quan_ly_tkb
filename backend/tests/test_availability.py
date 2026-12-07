"""Lịch bận GV: GV tự đăng ký, PHT duyệt, lý do chỉ PHT/HT xem, tối đa 3 nguyện vọng,
mục đã duyệt tự vào bộ điều kiện; sự kiện của trường thành lịch bận của GV tham gia."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.constraints import Constraint, ConstraintSet
from tests.factories import sign_in
from tests.mini import Mini, make_mini

WEEKLY = {
    "source": "fixed_duty",
    "recurrence": "weekly",
    "time": {"days": [4], "sessions": ["afternoon"]},
    "reason": "Đưa con đi khám định kỳ",
}


@pytest.fixture
def mini(db: Session) -> Mini:
    return make_mini(db)


@pytest.fixture
def as_user(make_client, db: Session):
    def login_as(user) -> TestClient:
        return sign_in(make_client(), db, user)

    return login_as


def _url(mini: Mini) -> str:
    return f"/api/school-years/{mini.year.id}/availability"


def _set(db: Session, mini: Mini, name: str = "Bộ chính", level: str | None = None):
    cset = ConstraintSet(school_year_id=mini.year.id, name=name, school_level=level)
    db.add(cset)
    db.flush()
    return cset


def test_gv_dang_ky_cho_duyet_va_ly_do_chi_pht_ht_xem(mini: Mini, as_user) -> None:
    gv = as_user(mini.u21)
    created = gv.post(_url(mini), json=WEEKLY)
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["status"] == "pending"
    assert item["summary"] == "Bận chiều thứ Năm hằng tuần"
    assert item["reason"] == "Đưa con đi khám định kỳ"  # chính GV đó xem được

    # GV khác chỉ thấy lịch của mình
    assert as_user(mini.u01).get(_url(mini)).json() == []

    for manager, sees in ((mini.pht_thcs, True), (mini.ht, True), (mini.admin, False)):
        rows = as_user(manager).get(_url(mini)).json()
        assert len(rows) == 1
        if sees:
            assert rows[0]["reason"] == "Đưa con đi khám định kỳ"
        else:  # Quản trị (nhân viên IT) chỉ thấy "bận"
            assert rows[0]["reason"] is None and rows[0]["reason_hidden"] is True
            assert rows[0]["source_label"] == "bận"

    # Tổ trưởng xem được danh sách nhưng không thấy lý do
    rows = as_user(mini.u22).get(_url(mini)).json()
    assert [r["reason"] for r in rows] == [None]


def test_gv_chi_sua_lich_cua_minh(mini: Mini, as_user) -> None:
    item = as_user(mini.u21).post(_url(mini), json=WEEKLY).json()
    other = as_user(mini.u01)

    assert other.put(f"/api/availability/{item['id']}", json=WEEKLY).status_code == 403
    assert other.delete(f"/api/availability/{item['id']}").status_code == 403
    response = other.post(_url(mini), json={**WEEKLY, "teacher_id": mini.gv21.id})
    assert response.status_code == 403
    # GV không tự duyệt được
    review = as_user(mini.u21).post(
        f"/api/availability/{item['id']}/review", json={"decision": "approve"}
    )
    assert review.status_code == 403
    # GV không tạo được lịch bận dạng "sự kiện của trường"
    event_like = as_user(mini.u21).post(_url(mini), json={**WEEKLY, "source": "school_event"})
    assert event_like.status_code == 400


def test_toi_da_ba_nguyen_vong(mini: Mini, as_user) -> None:
    gv = as_user(mini.u21)
    for day in (1, 2, 3):
        wish = {"source": "preference", "time": {"days": [day], "sessions": ["morning"]}}
        assert gv.post(_url(mini), json=wish).status_code == 201
    fourth = gv.post(_url(mini), json={"source": "preference", "time": {"days": [5]}})
    assert fourth.status_code == 409
    assert "tối đa 3 nguyện vọng" in fourth.json()["detail"]
    # Việc cố định không tính vào giới hạn nguyện vọng
    assert gv.post(_url(mini), json=WEEKLY).status_code == 201


def test_duyet_thi_vao_bo_dieu_kien_sua_thi_cho_duyet_lai(mini: Mini, as_user, db: Session) -> None:
    cset = _set(db, mini)
    gv, pht = as_user(mini.u21), as_user(mini.pht_thcs)
    item = gv.post(_url(mini), json=WEEKLY).json()
    assert db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).all() == []

    approved = pht.post(f"/api/availability/{item['id']}/review", json={"decision": "approve"})
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    rule = db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).one()
    assert rule.type_code == "forbid_slots" and rule.strength == "required"
    assert rule.scope == {"teacher_ids": [mini.gv21.id]}
    assert rule.time == {"days": [4], "sessions": ["afternoon"]}
    assert rule.reason is None  # lý do không chép sang bộ điều kiện

    # Bộ tạo sau cũng tự lấy lịch bận đã duyệt
    later = as_user(mini.ht).post(
        f"/api/school-years/{mini.year.id}/constraint-sets", json={"name": "Bộ thử"}
    )
    assert later.status_code == 201
    assert [c["type_code"] for c in later.json()["constraints"]] == ["forbid_slots"]

    # GV sửa lịch đã duyệt thì phải duyệt lại, điều kiện được gỡ khỏi bộ
    edited = gv.put(f"/api/availability/{item['id']}", json={**WEEKLY, "time": {"days": [5]}})
    assert edited.json()["status"] == "pending"
    db.expire_all()
    assert db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).all() == []


def test_nguyen_vong_duoc_duyet_thanh_dieu_kien_uu_tien(mini: Mini, as_user, db: Session) -> None:
    cset = _set(db, mini)
    wish = {"source": "preference", "time": {"days": [1], "sessions": ["morning"]}}
    item = as_user(mini.u21).post(_url(mini), json=wish).json()
    assert item["summary"] == "Nguyện vọng: không dạy sáng thứ Hai hằng tuần"

    as_user(mini.pht_thcs).post(
        f"/api/availability/{item['id']}/review",
        json={"decision": "approve", "strength": "high", "weight": 80},
    )
    rule = db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).one()
    assert (rule.type_code, rule.strength, rule.weight) == ("avoid_slots", "high", 80)


def test_tu_choi_thi_khong_vao_bo(mini: Mini, as_user, db: Session) -> None:
    cset = _set(db, mini)
    item = as_user(mini.u21).post(_url(mini), json=WEEKLY).json()
    rejected = as_user(mini.pht_thcs).post(
        f"/api/availability/{item['id']}/review",
        json={"decision": "reject", "note": "Trùng lịch họp hội đồng"},
    )
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Trùng lịch họp hội đồng"
    assert db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).all() == []


def test_pht_chi_duyet_gv_cap_minh(mini: Mini, as_user) -> None:
    item = as_user(mini.u21).post(_url(mini), json=WEEKLY).json()  # GV THCS
    response = as_user(mini.pht_th).post(
        f"/api/availability/{item['id']}/review", json={"decision": "approve"}
    )
    assert response.status_code == 403
    # Quản trị không duyệt lịch bận (thông tin cá nhân)
    response = as_user(mini.admin).post(
        f"/api/availability/{item['id']}/review", json={"decision": "approve"}
    )
    assert response.status_code == 403


def test_bo_mot_cap_chi_lay_lich_ban_gv_cap_do(mini: Mini, as_user, db: Session) -> None:
    th_set = _set(db, mini, "Bộ TH", "primary")
    pht = as_user(mini.pht_thcs)
    created = pht.post(_url(mini), json={**WEEKLY, "teacher_id": mini.gv21.id})
    assert created.json()["status"] == "approved"  # PHT nhập hộ: duyệt luôn
    assert db.scalars(select(Constraint).where(Constraint.set_id == th_set.id)).all() == []


def test_nhat_ky_khong_ghi_ly_do_ca_nhan(mini: Mini, as_user, db: Session) -> None:
    item = as_user(mini.u21).post(_url(mini), json=WEEKLY).json()
    logs = db.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "teacher_availability", AuditLog.entity_id == str(item["id"])
        )
    ).all()
    assert logs
    assert all(
        "Đưa con đi khám" not in json.dumps(log.after_data or {}, ensure_ascii=False)
        for log in logs
    )


def test_lich_theo_ngay_can_ngay_trong_nam_hoc(mini: Mini, as_user) -> None:
    gv = as_user(mini.u21)
    trip = {"source": "official_trip", "recurrence": "dated", "time": {"sessions": ["morning"]}}
    assert gv.post(_url(mini), json=trip).status_code == 400
    outside = {**trip, "date_from": "2030-01-01", "date_to": "2030-01-02"}
    assert gv.post(_url(mini), json=outside).status_code == 400
    ok = gv.post(_url(mini), json={**trip, "date_from": "2026-12-10", "date_to": "2026-12-10"})
    assert ok.status_code == 201
    assert ok.json()["summary"] == "Bận sáng ngày 10/12/2026"


def test_su_kien_truong_thanh_lich_ban_cua_gv_tham_gia(mini: Mini, as_user, db: Session) -> None:
    cset = _set(db, mini)
    pht = as_user(mini.pht_thcs)
    url = f"/api/school-years/{mini.year.id}/events"
    body = {
        "title": "Hội khỏe Phù Đổng cấp trường",
        "date_from": "2026-11-20",
        "date_to": "2026-11-20",
        "time": {"sessions": ["morning"]},
        "scope": {"grades": [6]},
        "teacher_ids": [mini.gv21.id, mini.gv23.id],
    }
    event = pht.post(url, json=body)
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]
    assert event.json()["classes_text"] == "khối 6"

    items = pht.get(_url(mini)).json()
    assert {(i["teacher_code"], i["status"], i["source"]) for i in items} == {
        ("GV21", "approved", "school_event"),
        ("GV23", "approved", "school_event"),
    }
    rules = db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).all()
    assert len(rules) == 2 and all(r.valid_kind == "range" for r in rules)

    # GV không sửa trực tiếp lịch bận do sự kiện sinh ra
    own = next(i for i in items if i["teacher_code"] == "GV21")
    assert as_user(mini.u21).delete(f"/api/availability/{own['id']}").status_code == 400

    # Bớt GV khỏi sự kiện thì lịch bận của GV đó mất
    pht.put(f"/api/events/{event_id}", json={**body, "teacher_ids": [mini.gv21.id]})
    assert {i["teacher_code"] for i in pht.get(_url(mini)).json()} == {"GV21"}

    # Xóa sự kiện thì lịch bận và điều kiện sinh ra cũng mất
    assert pht.delete(f"/api/events/{event_id}").status_code == 204
    assert pht.get(_url(mini)).json() == []
    db.expire_all()
    assert db.scalars(select(Constraint).where(Constraint.set_id == cset.id)).all() == []


def test_pht_tieu_hoc_khong_tao_su_kien_cho_lop_thcs(mini: Mini, as_user) -> None:
    response = as_user(mini.pht_th).post(
        f"/api/school-years/{mini.year.id}/events",
        json={
            "title": "Tham quan bảo tàng",
            "date_from": "2026-11-20",
            "date_to": "2026-11-20",
            "scope": {"class_ids": [mini.class_6a.id]},
        },
    )
    assert response.status_code == 403
