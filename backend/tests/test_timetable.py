"""Nhập TKB đang dùng, bắt trùng theo giờ thực tế, tra cứu TKB, TKB của GV đăng nhập."""

from datetime import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import TimetableStatus
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable
from tests.factories import (
    login,
    make_class,
    make_period,
    make_school_year,
    make_subject,
    make_teacher,
    make_user,
    sign_in,
)
from tests.school import commit, load_school, preview_timetable, sample, timetable_xlsx


@pytest.fixture
def year(db: Session) -> SchoolYear:
    return make_school_year(db)


@pytest.fixture
def admin(client: TestClient, db: Session, year: SchoolYear) -> TestClient:
    return sign_in(client, db, make_user(db, "quantri", [("admin", None)]))


def test_nhap_tkb_mau_o_trang_thai_da_ban_hanh(
    admin: TestClient, db: Session, year: SchoolYear
) -> None:
    load_school(admin, year)

    timetables = db.scalars(select(BaseTimetable)).all()
    assert {(t.school_level, t.status) for t in timetables} == {
        ("primary", TimetableStatus.PUBLISHED),
        ("secondary", TimetableStatus.PUBLISHED),
    }
    counts = {t.school_level: len(t.entries) for t in timetables}
    assert counts == {"primary": len(sample().timetable["TH"]), "secondary": 232}


def test_nhap_tkb_moi_thi_tkb_cu_het_hieu_luc(
    admin: TestClient, db: Session, year: SchoolYear
) -> None:
    load_school(admin, year)
    rows = sample().timetable["THCS"]

    body = preview_timetable(admin, year, timetable_xlsx(rows), "secondary", "02/TKB-THCS").json()
    message = commit(admin, body["batch_id"]).json()["message"]

    assert "01/TKB-THCS" in message
    statuses = {t.code: t.status for t in db.scalars(select(BaseTimetable))}
    assert statuses["01/TKB-THCS"] == TimetableStatus.EXPIRED
    assert statuses["02/TKB-THCS"] == TimetableStatus.PUBLISHED
    assert statuses["01/TKB-TH"] == TimetableStatus.PUBLISHED

    # Số hiệu đã dùng thì không dùng lại
    again = preview_timetable(admin, year, timetable_xlsx(rows), "secondary", "02/TKB-THCS")
    assert again.json()["can_commit"] is False


@pytest.fixture
def small_school(db: Session, year: SchoolYear):
    """Trường nhỏ: GV34 dạy cả TH và THCS; khung tiết TH 35 phút, THCS 45 phút."""
    make_period(db, year, "primary", 1, time(7, 0), time(7, 35))
    make_period(db, year, "primary", 2, time(7, 40), time(8, 15))
    make_period(db, year, "secondary", 1, time(7, 0), time(7, 45))
    make_period(db, year, "secondary", 2, time(7, 50), time(8, 35))
    make_period(db, year, "secondary", 3, time(8, 50), time(9, 35))
    make_teacher(db, year, "GV34", "Vũ Thị Hà", primary=True, secondary=True)
    make_teacher(db, year, "GV21", "Lê Văn Nam")
    for code, grade in (("1A", 1), ("6A", 6), ("6B", 6)):
        make_class(db, year, code, grade)
    make_subject(db, year, "TA", "Tiếng Anh")
    make_subject(db, year, "TOAN", "Toán")


def test_bat_trung_gv_theo_gio_thuc_te_giua_hai_cap(
    admin: TestClient, year: SchoolYear, small_school
) -> None:
    # TKB TH: GV34 dạy 1A Thứ 2 tiết 2 (07:40–08:15)
    th = preview_timetable(
        admin,
        year,
        timetable_xlsx([["1A", "Thứ 2", "Sáng", 2, "TA", "GV34", None]]),
        "primary",
        "TH1",
    ).json()
    assert th["can_commit"], th["errors"]
    commit(admin, th["batch_id"])

    rows = [
        ["6A", "Thứ 2", "Sáng", 2, "TA", "GV34", None],  # 07:50–08:35 trùng 07:40–08:15 bên TH
        ["6A", "Thứ 2", "Sáng", 3, "TA", "GV34", None],  # 08:50 không trùng
        ["6B", "Thứ 2", "Sáng", 3, "TA", "GV34", None],  # trùng dòng trên (cùng GV)
        ["6B", "Thứ 2", "Sáng", 3, "TOAN", "GV21", None],  # 6B đã có tiết này
        ["6B", "Thứ 2", "Sáng", 1, "TOAN", "GV99", None],  # GV không tồn tại
        ["1A", "Thứ 3", "Sáng", 1, "TOAN", "GV21", None],  # lớp TH trong TKB THCS
    ]
    body = preview_timetable(admin, year, timetable_xlsx(rows), "secondary", "THCS1").json()

    errors = {e["row"]: e["message"] for e in body["errors"]}
    assert set(errors) == {2, 4, 5, 6, 7}
    assert "TKB Tiểu học đang ban hành" in errors[2]
    assert "dòng 3" in errors[4]
    assert "6B đã có tiết" in errors[5]
    assert "GV99" in errors[6]
    assert "thuộc Tiểu học" in errors[7]
    assert body["can_commit"] is False


def test_gv_dang_nhap_doi_mat_khau_roi_thay_dung_tkb_cua_minh(
    admin: TestClient, make_client, db: Session, year: SchoolYear
) -> None:
    load_school(admin, year)
    preview = admin.post("/api/users/bulk/preview", json={"mode": "code"}).json()
    items = [{"teacher_id": p["teacher_id"], "username": p["username"]} for p in preview]
    credentials = {
        c["teacher_code"]: c for c in admin.post("/api/users/bulk", json={"items": items}).json()
    }
    gv34 = credentials["GV34"]  # GV dạy cả hai cấp

    phone = make_client()
    first = login(phone, gv34["username"], gv34["temp_password"])
    assert first.json()["must_change_password"] is True
    assert phone.get("/api/timetable/me").json()["code"] == "password_change_required"
    phone.post(
        "/api/auth/change-password",
        json={"current_password": gv34["temp_password"], "new_password": "MatKhauRieng9"},
    )

    view = phone.get("/api/timetable/me").json()
    expected = [r for level in ("TH", "THCS") for r in sample().timetable[level] if r[5] == "GV34"]
    assert view["kind"] == "teacher"
    assert len(view["entries"]) == len(expected)
    assert {t["school_level"] for t in view["timetables"]} == {"primary", "secondary"}
    assert {e["class_code"] for e in view["entries"]} == {r[0] for r in expected}


def test_tra_cuu_theo_lop_gv_phong(
    admin: TestClient, make_client, db: Session, year: SchoolYear
) -> None:
    load_school(admin, year)
    classes = {c["code"]: c for c in admin.get(f"/api/school-years/{year.id}/classes").json()}
    rooms = {r["code"]: r for r in admin.get(f"/api/school-years/{year.id}/rooms").json()}
    teachers = {t["code"]: t for t in admin.get(f"/api/school-years/{year.id}/teachers").json()}

    viewer = sign_in(make_client(), db, make_user(db, "xem"))
    class_view = viewer.get(f"/api/timetable/classes/{classes['6A']['id']}").json()
    assert class_view["title"] == "Lớp 6A"
    assert len(class_view["entries"]) == 29
    assert all(e["teacher_name"] for e in class_view["entries"] if e["subject_code"] != "CC")
    assert class_view["public_path"] is None  # GV thường không thấy link công khai

    room = viewer.get(f"/api/timetable/rooms/{rooms['PTIN']['id']}").json()
    assert {e["subject_code"] for e in room["entries"]} == {"TIN"}
    teacher = viewer.get(f"/api/timetable/teachers/{teachers['GV21']['id']}").json()
    assert len(teacher["entries"]) == sum(1 for r in sample().timetable["THCS"] if r[5] == "GV21")

    # Người quản lý thấy link công khai để in QR
    assert admin.get(f"/api/timetable/classes/{classes['6A']['id']}").json()["public_path"]


def test_tai_khoan_chua_gan_gv(client: TestClient, db: Session, year: SchoolYear) -> None:
    sign_in(client, db, make_user(db, "hieutruong", [("principal", None)]))
    response = client.get("/api/timetable/me")
    assert response.status_code == 404
    assert response.json()["code"] == "no_teacher"
