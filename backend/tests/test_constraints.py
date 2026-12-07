"""Bộ điều kiện xếp TKB: loại điều kiện (plugin), câu mô tả, phân quyền theo cấp, điều kiện khóa,
Tổ trưởng đề xuất – PHT duyệt, hiệu lực theo học kỳ, Excel, sao chép bộ, bộ mẫu theo quy định."""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.constraints import Constraint, ConstraintType
from app.services.constraint_excel import CONSTRAINT_SHEET
from app.solver.constraints import REGISTRY
from tests.factories import make_school_year, make_teacher, make_user, sign_in
from tests.mini import Mini, make_mini
from tests.school import load_school, xlsx

ALL_TYPES = {
    "weekly_lessons",
    "period_length",
    "max_periods",
    "forbid_slots",
    "only_slots",
    "fixed_slot",
    "common_free",
    "subject_daily_limit",
    "double_period",
    "prefer_slots",
    "avoid_slots",
    "day_spacing",
    "concurrent_capacity",
    "teacher_max_gaps",
    "free_session",
    "homeroom_daily",
    "no_overlap",
}


@pytest.fixture
def mini(db: Session) -> Mini:
    return make_mini(db)


@pytest.fixture
def as_user(make_client, db: Session):
    def login_as(user) -> TestClient:
        return sign_in(make_client(), db, user)

    return login_as


def _new_set(client: TestClient, mini: Mini, name: str = "Bộ HK1", **extra) -> dict:
    response = client.post(
        f"/api/school-years/{mini.year.id}/constraint-sets", json={"name": name, **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _forbid(teacher_id: int | None = None, class_id: int | None = None, **extra) -> dict:
    scope = {"teacher_ids": [teacher_id]} if teacher_id else {"class_ids": [class_id]}
    return {
        "type_code": "forbid_slots",
        "scope": scope,
        "time": {"days": [1], "sessions": ["morning"]},
        "strength": "required",
        **extra,
    }


def _add(client: TestClient, set_id: int, body: dict):
    return client.post(f"/api/constraint-sets/{set_id}/constraints", json=body)


# ---------- Loại điều kiện ----------


def test_du_17_loai_dieu_kien_co_json_schema(mini: Mini, as_user, db: Session) -> None:
    types = as_user(mini.pht_thcs).get("/api/constraint-types").json()

    assert {t["code"] for t in types} == ALL_TYPES == set(REGISTRY)
    for item in types:
        assert item["name"] and item["description"]
        assert item["params_schema"]["type"] == "object"
    max_periods = next(t for t in types if t["code"] == "max_periods")
    unit = max_periods["params_schema"]["properties"]["unit"]
    assert unit["x-labels"] == {"day": "ngày", "session": "buổi"}
    # Danh mục loại điều kiện được đồng bộ vào bảng constraint_types
    assert db.scalar(select(func.count()).select_from(ConstraintType)) == 17


# ---------- Câu mô tả ----------


def test_viet_dieu_kien_thanh_cau(mini: Mini, as_user) -> None:
    client = as_user(mini.pht_thcs)
    url = f"/api/school-years/{mini.year.id}/constraints/describe"

    result = client.post(url, json=_forbid(mini.gv21.id)).json()
    assert result["errors"] == []
    assert result["text"] == "GV Lê Văn Nam không xếp sáng thứ Hai – bắt buộc"
    assert result["levels"] == ["secondary"]

    sport = client.post(
        url,
        json={
            "type_code": "avoid_slots",
            "scope": {"subject_ids": [mini.gdtc.id], "levels": ["secondary"]},
            "time": {"sessions": ["morning"], "periods": [5]},
            "strength": "medium",
        },
    ).json()
    assert sport["text"] == (
        "Môn Giáo dục thể chất (cấp THCS) tránh xếp vào tiết 5 buổi sáng"
        " – ưu tiên trung bình (trọng số 30)"
    )


def test_bao_loi_bang_tieng_viet(mini: Mini, as_user) -> None:
    client = as_user(mini.pht_thcs)
    url = f"/api/school-years/{mini.year.id}/constraints/describe"

    no_time = client.post(url, json={**_forbid(mini.gv21.id), "time": {}}).json()
    assert no_time["text"] is None
    assert any("Chọn thời gian" in e for e in no_time["errors"])

    soft_only = client.post(url, json={**_forbid(mini.gv21.id), "type_code": "prefer_slots"}).json()
    assert any("chỉ dùng mức ưu tiên" in e for e in soft_only["errors"])

    bad_param = client.post(
        url,
        json={
            "type_code": "max_periods",
            "scope": {"levels": ["primary"]},
            "params": {"max": 50},
            "strength": "required",
        },
    ).json()
    assert any(e.startswith("Tham số – Tối đa (tiết): tối đa 12") for e in bad_param["errors"])

    empty_scope = client.post(
        url,
        json={
            **_forbid(class_id=mini.class_6a.id),
            "scope": {"grades": [1], "class_ids": [mini.class_6a.id]},
        },
    ).json()
    assert any("không có lớp, GV hay môn nào chung" in e for e in empty_scope["errors"])


# ---------- Phân quyền theo cấp ----------


def test_pht_chi_sua_dieu_kien_cap_minh(mini: Mini, as_user) -> None:
    cset = _new_set(as_user(mini.ht), mini)
    thcs, th = as_user(mini.pht_thcs), as_user(mini.pht_th)

    created = _add(thcs, cset["id"], _forbid(class_id=mini.class_6a.id))
    assert created.status_code == 201
    assert created.json()["can_edit"] is True
    assert _add(thcs, cset["id"], _forbid(class_id=mini.class_1a.id)).status_code == 403

    rule_id = created.json()["id"]
    body = _forbid(class_id=mini.class_6a.id, time={"days": [2]})
    assert th.put(f"/api/constraints/{rule_id}", json=body).status_code == 403
    assert th.delete(f"/api/constraints/{rule_id}").status_code == 403
    # PHT THCS không chuyển điều kiện sang lớp Tiểu học
    moved = _forbid(class_id=mini.class_1a.id)
    assert thcs.put(f"/api/constraints/{rule_id}", json=moved).status_code == 403
    assert thcs.put(f"/api/constraints/{rule_id}", json=body).status_code == 200

    # PHT không tạo bộ riêng cho cấp khác
    other = th.post(
        f"/api/school-years/{mini.year.id}/constraint-sets",
        json={"name": "Bộ THCS", "school_level": "secondary"},
    )
    assert other.status_code == 403


def test_bo_mot_cap_khong_nhan_dieu_kien_cap_khac(mini: Mini, as_user) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini, "Bộ THCS", school_level="secondary")
    response = _add(client, cset["id"], _forbid(mini.gv01.id))  # GV01 dạy Tiểu học
    assert response.status_code == 400
    assert "cấp khác" in response.json()["detail"]


def test_tat_dieu_kien_ghi_nhat_ky(mini: Mini, as_user, db: Session) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini)
    rule = _add(client, cset["id"], _forbid(mini.gv21.id)).json()

    off = client.patch(f"/api/constraints/{rule['id']}/enabled", json={"is_enabled": False})
    assert off.json()["is_enabled"] is False
    detail = client.get(f"/api/constraint-sets/{cset['id']}").json()
    assert detail["enabled_count"] == 0 and detail["constraint_count"] == 1
    log = db.scalars(
        select(AuditLog).where(AuditLog.entity_type == "constraint", AuditLog.action == "disable")
    ).one()
    assert log.entity_id == str(rule["id"])


# ---------- Điều kiện khóa (quy định Bộ) ----------


def test_dieu_kien_khoa_chi_ht_va_quan_tri_sua(mini: Mini, as_user, db: Session) -> None:
    template = as_user(mini.ht).post(f"/api/school-years/{mini.year.id}/constraint-sets/template")
    assert template.status_code == 201, template.text
    locked = [c for c in template.json()["constraints"] if c["is_locked"]]
    assert {c["type_code"] for c in locked} == {"weekly_lessons", "period_length", "max_periods"}
    th_length = next(
        c
        for c in locked
        if c["type_code"] == "period_length" and c["scope"]["levels"] == ["primary"]
    )
    assert th_length["text"] == "Mỗi tiết của cấp Tiểu học dài 35 phút – bắt buộc"

    pht = as_user(mini.pht_th)
    body = {**th_length, "params": {"minutes": 40}}
    assert th_length["can_edit"] is True  # HT xem
    assert pht.put(f"/api/constraints/{th_length['id']}", json=body).status_code == 403
    toggle = pht.patch(f"/api/constraints/{th_length['id']}/enabled", json={"is_enabled": False})
    assert toggle.status_code == 403
    assert pht.delete(f"/api/constraints/{th_length['id']}").status_code == 403
    pht_view = pht.get(f"/api/constraint-sets/{template.json()['id']}").json()
    assert all(not c["can_edit"] for c in pht_view["constraints"] if c["is_locked"])

    for user in (mini.ht, mini.admin):
        response = as_user(user).put(f"/api/constraints/{th_length['id']}", json=body)
        assert response.status_code == 200, response.text
        body = {**body, "params": {"minutes": 35}}
    updates = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "constraint",
            AuditLog.entity_id == str(th_length["id"]),
            AuditLog.action == "update",
        )
        .order_by(AuditLog.id)
    ).all()
    assert [log.after_data["params"]["minutes"] for log in updates] == [40, 35]
    assert [log.actor_user_id for log in updates] == [mini.ht.id, mini.admin.id]


def test_pht_khong_dat_duoc_dieu_kien_khoa(mini: Mini, as_user) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini)
    response = _add(client, cset["id"], {**_forbid(mini.gv21.id), "is_locked": True})
    assert response.status_code == 403


# ---------- Tổ trưởng đề xuất ----------


def test_to_truong_de_xuat_pht_duyet(mini: Mini, as_user) -> None:
    cset = _new_set(as_user(mini.ht), mini)
    head, pht = as_user(mini.u22), as_user(mini.pht_thcs)
    meeting = {
        "type_code": "common_free",
        "scope": {"department_ids": [mini.tn.id]},
        "time": {"days": [3], "sessions": ["afternoon"]},
        "params": {"mode": "exact"},
        "strength": "high",
        "reason": "Sinh hoạt chuyên môn tổ Tự nhiên",
    }

    proposed = _add(head, cset["id"], meeting)
    assert proposed.status_code == 201, proposed.text
    assert proposed.json()["approval_status"] == "pending"
    assert proposed.json()["can_edit"] is True  # còn chờ duyệt thì người đề xuất sửa được

    other_dept = _add(head, cset["id"], {**meeting, "scope": {"department_ids": [mini.xh.id]}})
    assert other_dept.status_code == 400
    assert "tổ mình" in other_dept.json()["detail"]
    # GV thường không đề xuất được
    assert _add(as_user(mini.u21), cset["id"], meeting).status_code == 403

    detail = pht.get(f"/api/constraint-sets/{cset['id']}").json()
    assert detail["pending_count"] == 1 and detail["constraint_count"] == 0
    rule = detail["constraints"][0]
    assert rule["can_review"] is True and rule["proposed_by_name"] == "Trần Thị Mai"

    approved = pht.post(f"/api/constraints/{rule['id']}/review", json={"decision": "approve"})
    assert approved.json()["approval_status"] == "approved"
    assert pht.get(f"/api/constraint-sets/{cset['id']}").json()["constraint_count"] == 1
    # Đã duyệt thì Tổ trưởng không sửa nữa
    assert head.put(f"/api/constraints/{rule['id']}", json=meeting).status_code == 403


def test_pht_tu_choi_de_xuat(mini: Mini, as_user) -> None:
    cset = _new_set(as_user(mini.ht), mini)
    head, pht = as_user(mini.u22), as_user(mini.pht_thcs)
    rule = _add(head, cset["id"], _forbid(mini.gv22.id)).json()
    rejected = pht.post(
        f"/api/constraints/{rule['id']}/review",
        json={"decision": "reject", "note": "Trùng tiết Chào cờ"},
    ).json()
    assert rejected["approval_status"] == "rejected"
    assert rejected["review_note"] == "Trùng tiết Chào cờ"


# ---------- Lý do chỉ PHT, HT xem ----------


def test_ly_do_chi_pht_ht_xem(mini: Mini, as_user, db: Session) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini)
    _add(
        client,
        cset["id"],
        {**_forbid(mini.gv21.id), "reason": "Điều trị bệnh", "reason_visibility": "managers"},
    )
    for user, visible in ((mini.ht, True), (mini.admin, False), (mini.u22, False)):
        rule = as_user(user).get(f"/api/constraint-sets/{cset['id']}").json()["constraints"][0]
        assert (rule["reason"] == "Điều trị bệnh") is visible
        assert rule["reason_hidden"] is not visible
    log = db.scalars(select(AuditLog).where(AuditLog.entity_type == "constraint")).one()
    assert "Điều trị bệnh" not in str(log.after_data)


# ---------- Hiệu lực theo học kỳ ----------


def test_hieu_luc_hoc_ky_can_ngay_bat_dau_hk2(mini: Mini, as_user) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini)
    rule = {**_forbid(mini.gv21.id), "valid_kind": "semester2"}
    response = _add(client, cset["id"], rule)
    assert response.status_code == 400
    assert "học kỳ II" in response.json()["detail"]

    admin = as_user(mini.admin)
    year_url = f"/api/school-years/{mini.year.id}"
    assert admin.patch(year_url, json={"semester2_start": "2030-01-01"}).status_code == 400
    updated = admin.patch(year_url, json={"semester2_start": "2027-01-18"})
    assert updated.json()["semester2_start"] == "2027-01-18"

    created = _add(client, cset["id"], rule)
    assert created.status_code == 201
    assert created.json()["valid_label"] == "Học kỳ II"


# ---------- Sao chép bộ ----------


def test_sao_chep_bo_cung_nam_va_sang_nam_moi(mini: Mini, as_user, db: Session) -> None:
    client = as_user(mini.ht)
    cset = _new_set(client, mini)
    _add(client, cset["id"], _forbid(mini.gv21.id))
    _add(client, cset["id"], _forbid(class_id=mini.class_6a.id))

    same = client.post(f"/api/constraint-sets/{cset['id']}/copy", json={"name": "Bản sao"})
    assert same.status_code == 201
    assert len(same.json()["constraints"]) == 2
    assert same.json()["copied_from_id"] == cset["id"]
    assert (
        client.post(f"/api/constraint-sets/{cset['id']}/copy", json={"name": "Bản sao"}).status_code
        == 409
    )

    # Năm học mới có GV21 (khác mã số trong CSDL) nhưng chưa có lớp 6A
    new_year = make_school_year(db, "2027-2028", current=False)
    new_gv21 = make_teacher(db, new_year, "GV21", "Lê Văn Nam")
    copied = client.post(
        f"/api/constraint-sets/{cset['id']}/copy",
        json={"name": "Bộ năm sau", "school_year_id": new_year.id},
    ).json()
    rules = {tuple(c["scope"]): c for c in copied["constraints"]}
    assert rules[("teacher_ids",)]["scope"] == {"teacher_ids": [new_gv21.id]}
    assert rules[("teacher_ids",)]["is_enabled"] is True
    dropped = next(c for c in copied["constraints"] if "teacher_ids" not in c["scope"])
    assert dropped["is_enabled"] is False  # đối tượng không còn: tắt để PHT xem lại
    assert "không còn trong năm học mới" in copied["description"]


# ---------- Excel ----------


def _preview(client: TestClient, set_id: int, content: bytes):
    return client.post(
        f"/api/constraint-sets/{set_id}/import/preview",
        files={"file": ("dk.xlsx", content, "application/octet-stream")},
    )


def test_xuat_roi_nhap_lai_khong_doi(mini: Mini, as_user) -> None:
    ht = as_user(mini.ht)
    template = ht.post(f"/api/school-years/{mini.year.id}/constraint-sets/template").json()

    exported = ht.get(f"/api/constraint-sets/{template['id']}/export.xlsx")
    assert exported.status_code == 200
    ws = load_workbook(BytesIO(exported.content))[CONSTRAINT_SHEET.name]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(rows) == len(template["constraints"])
    texts = {r[1]: r for r in rows}
    assert texts["Không xếp vào"][2] == "Cấp: TH" and texts["Không xếp vào"][3] == "Thứ: 7"

    # PHT nhập lại đúng file đó: không đổi gì (kể cả dòng khóa) nên không báo lỗi quyền
    pht = as_user(mini.pht_thcs)
    body = _preview(pht, template["id"], exported.content).json()
    assert body["errors"] == [], body["errors"][:3]
    assert {r["action"] for r in body["sheets"][0]["rows"]} == {"unchanged"}
    committed = pht.post(f"/api/constraint-sets/{template['id']}/import/{body['batch_id']}/commit")
    assert committed.status_code == 200
    assert committed.json()["counts"]["Điều kiện"]["unchanged"] == len(rows)


def test_nhap_excel_bao_loi_tung_dong_va_them_moi(mini: Mini, as_user, db: Session) -> None:
    client = as_user(mini.pht_thcs)
    cset = _new_set(client, mini)
    good = [None, "Không xếp vào", "GV: GV21", "Thứ: 2; Buổi: Sáng", None, "Bắt buộc"]
    rows = [
        good,
        [None, "Loại không có", None, None, None, "Bắt buộc"],
        [None, "Không xếp vào", "GV: GV99", "Thứ: 2", None, "Bắt buộc"],
        [None, "Không xếp vào", "Lớp: 6A", None, None, "Bắt buộc"],
        [
            None,
            "Số tiết tối đa mỗi ngày / buổi",
            "Lớp: 6A",
            None,
            "Tối đa=9; Tính theo=tuần",
            "Bắt buộc",
        ],
        [None, "Tránh vị trí", "Môn: GDTC", "Tiết: 4-5", "", "Ưu tiên thấp", 15],
    ]
    body = _preview(client, cset["id"], xlsx([CONSTRAINT_SHEET], {"Điều kiện": rows})).json()
    errors = {e["row"]: e["message"] for e in body["errors"]}
    assert set(errors) == {3, 4, 5, 6}
    assert "Loại không có" in errors[3]
    assert "GV99" in errors[4]
    assert "Chọn thời gian" in errors[5]
    assert "Tính theo" in errors[6]
    assert body["can_commit"] is False
    commit_url = f"/api/constraint-sets/{cset['id']}/import/{body['batch_id']}/commit"
    assert client.post(commit_url).status_code == 409

    ok = _preview(client, cset["id"], xlsx([CONSTRAINT_SHEET], {"Điều kiện": [good, rows[-1]]}))
    batch = ok.json()["batch_id"]
    assert ok.json()["can_commit"] is True
    result = client.post(f"/api/constraint-sets/{cset['id']}/import/{batch}/commit")
    assert result.json()["counts"]["Điều kiện"]["created"] == 2
    rules = db.scalars(select(Constraint).where(Constraint.set_id == cset["id"])).all()
    by_type = {r.type_code: r for r in rules}
    assert by_type["forbid_slots"].scope == {"teacher_ids": [mini.gv21.id]}
    assert by_type["forbid_slots"].time == {"days": [1], "sessions": ["morning"]}
    assert by_type["avoid_slots"].time == {"periods": [4, 5]}
    assert (by_type["avoid_slots"].strength, by_type["avoid_slots"].weight) == ("low", 15)


def test_tai_file_mau_bo_dieu_kien(mini: Mini, as_user) -> None:
    response = as_user(mini.pht_thcs).get("/api/constraint-types/template.xlsx")
    names = load_workbook(BytesIO(response.content)).sheetnames
    assert names == ["Hướng dẫn", "Điều kiện", "Loại điều kiện"]


# ---------- Bộ mẫu trên dữ liệu mẫu của trường ----------


def test_bo_mau_theo_quy_dinh_tren_du_lieu_mau(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    load_school(client, year, with_timetable=False)

    response = client.post(f"/api/school-years/{year.id}/constraint-sets/template")
    assert response.status_code == 201, response.text
    rules = response.json()["constraints"]
    assert {r["type_code"] for r in rules} == ALL_TYPES
    assert all("không đọc được" not in r["text"] for r in rules)
    assert sum(r["is_locked"] for r in rules) == 5
    fixed = [r["text"] for r in rules if r["type_code"] == "fixed_slot"]
    assert any(
        text.startswith("Môn Chào cờ") and "tiết 1 buổi sáng thứ Hai" in text for text in fixed
    )
    # Tạo lần hai cùng tên thì báo trùng
    again = client.post(f"/api/school-years/{year.id}/constraint-sets/template")
    assert again.status_code == 409
