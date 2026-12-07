"""Nhập danh mục từ Excel: xem trước, báo lỗi đúng dòng, chỉ ghi khi không còn lỗi."""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR
from app.devtools.generate_samples import build_sample_data, with_three_errors
from app.models.catalog import (
    ClassPublicLink,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.school_year import SchoolYear
from app.services.catalog_import import CATALOG_SHEETS
from app.services.import_templates import build_template
from tests.factories import make_school_year, make_user, sign_in

SAMPLES = ROOT_DIR / "data" / "samples"


def workbook_bytes(sheets: dict[str, list[list[object]]], specs=CATALOG_SHEETS) -> bytes:
    buffer = BytesIO()
    build_template(specs, "test", [], sheets).save(buffer)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def sample_sheets() -> dict[str, list[list[object]]]:
    return build_sample_data().sheets


@pytest.fixture
def year(db: Session) -> SchoolYear:
    return make_school_year(db)


@pytest.fixture
def admin_client(client: TestClient, db: Session, year: SchoolYear) -> TestClient:
    return sign_in(client, db, make_user(db, "quantri", [("admin", None)]))


def preview(client: TestClient, year: SchoolYear, content: bytes, name: str = "danh-muc.xlsx"):
    return client.post(
        f"/api/school-years/{year.id}/imports/catalog/preview",
        files={"file": (name, content, "application/octet-stream")},
    )


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_file_mau_khong_loi_va_ghi_du_du_lieu(
    admin_client: TestClient, db: Session, year: SchoolYear
) -> None:
    content = (SAMPLES / "danh-muc-mau.xlsx").read_bytes()

    result = preview(admin_client, year, content)

    assert result.status_code == 200, result.text
    body = result.json()
    assert body["errors"] == []
    assert body["can_commit"] is True
    # Chưa bấm ghi thì CSDL chưa có gì
    assert count(db, Teacher) == 0

    committed = admin_client.post(f"/api/imports/{body['batch_id']}/commit")
    assert committed.status_code == 200, committed.text
    counts = committed.json()["counts"]
    assert counts["Giáo viên"]["created"] == 40
    assert counts["Lớp"]["created"] == 23
    assert count(db, Teacher) == 40
    assert count(db, SchoolClass) == 23
    assert count(db, TeachingAssignment) == 325
    # Mỗi lớp có sẵn link công khai
    assert count(db, ClassPublicLink) == 23
    # Có GV dạy cả hai cấp
    both = db.scalars(
        select(Teacher).where(Teacher.teaches_primary, Teacher.teaches_secondary)
    ).all()
    assert len(both) >= 3

    # Không ghi lại lần hai cùng một bản xem trước
    again = admin_client.post(f"/api/imports/{body['batch_id']}/commit")
    assert again.status_code == 409


def test_file_sai_3_dong_bao_dung_3_dong(
    admin_client: TestClient, db: Session, year: SchoolYear, sample_sheets
) -> None:
    content = (SAMPLES / "danh-muc-loi-3-dong.xlsx").read_bytes()

    body = preview(admin_client, year, content).json()

    error_rows = {(e["sheet"], e["row"]) for e in body["errors"]}
    assert body["error_row_count"] == 3
    assert error_rows == {
        ("Giáo viên", len(sample_sheets["Giáo viên"]) + 2),
        ("Lớp", [r[0] for r in sample_sheets["Lớp"]].index("3B") + 2),
        ("Phân công", 2),
    }
    messages = " | ".join(e["message"] for e in body["errors"])
    assert "Trùng mã GV" in messages
    assert "Khối" in messages
    assert "GV999" in messages
    assert body["can_commit"] is False

    # Cố ghi vẫn bị từ chối, CSDL không có gì
    committed = admin_client.post(f"/api/imports/{body['batch_id']}/commit")
    assert committed.status_code == 409
    assert count(db, Teacher) == 0


def test_file_loi_sinh_tu_du_lieu_mau_cung_dung_3_dong(
    admin_client: TestClient, year: SchoolYear, sample_sheets
) -> None:
    body = preview(admin_client, year, workbook_bytes(with_three_errors(sample_sheets))).json()
    assert body["error_row_count"] == 3


def test_thieu_cot_bat_buoc(admin_client: TestClient, year: SchoolYear) -> None:
    buffer = BytesIO()
    wb = build_template(CATALOG_SHEETS[2:3], "test", [])  # chỉ sheet Giáo viên
    ws = wb["Giáo viên"]
    ws.delete_cols(2)  # xóa cột Họ và tên
    ws.append(["GV01", "TO1", None, 19])
    wb.save(buffer)

    body = preview(admin_client, year, buffer.getvalue()).json()

    assert body["can_commit"] is False
    assert any("Thiếu cột bắt buộc 'Họ và tên'" in e["message"] for e in body["errors"])


def test_nhap_lai_thi_cap_nhat_khong_nhan_doi(
    admin_client: TestClient, db: Session, year: SchoolYear, sample_sheets
) -> None:
    first = preview(admin_client, year, workbook_bytes(sample_sheets)).json()
    admin_client.post(f"/api/imports/{first['batch_id']}/commit")

    changed = {name: [list(r) for r in rows] for name, rows in sample_sheets.items()}
    changed["Giáo viên"][0][1] = "Tên Đã Đổi"
    second = preview(admin_client, year, workbook_bytes(changed)).json()
    assert all(r["action"] == "update" for s in second["sheets"] for r in s["rows"])
    counts = admin_client.post(f"/api/imports/{second['batch_id']}/commit").json()["counts"]

    assert counts["Giáo viên"] == {"created": 0, "updated": 1, "unchanged": 39}
    assert count(db, Teacher) == 40
    assert db.scalar(select(Teacher.full_name).where(Teacher.code == "GV01")) == "Tên Đã Đổi"


def test_pht_tieu_hoc_khong_nhap_duoc_lop_thcs(
    client: TestClient, db: Session, year: SchoolYear
) -> None:
    sign_in(client, db, make_user(db, "phtth", [("vice_principal", "primary")]))
    content = workbook_bytes(
        {"Lớp": [["1A", None, 1, None, None, 30], ["6A", None, 6, None, None, 30]]}
    )

    body = preview(client, year, content).json()

    assert [(e["sheet"], e["row"]) for e in body["errors"]] == [("Lớp", 3)]
    assert "THCS" in body["errors"][0]["message"]


def test_file_khong_phai_excel(admin_client: TestClient, year: SchoolYear) -> None:
    response = preview(admin_client, year, b"khong phai excel", "danh-sach.csv")
    assert response.status_code == 400


def test_tai_file_mau_trong(admin_client: TestClient) -> None:
    response = admin_client.get("/api/imports/catalog-template.xlsx")
    assert response.status_code == 200
    names = load_workbook(BytesIO(response.content)).sheetnames
    assert names[0] == "Hướng dẫn"
    assert {spec.name for spec in CATALOG_SHEETS} <= set(names)


def test_ban_xem_truoc_cua_nguoi_khac(
    admin_client: TestClient, make_client, db: Session, year: SchoolYear, sample_sheets
) -> None:
    batch_id = preview(admin_client, year, workbook_bytes(sample_sheets)).json()["batch_id"]
    other = sign_in(make_client(), db, make_user(db, "pht", [("vice_principal", None)]))

    assert other.post(f"/api/imports/{batch_id}/commit").status_code == 403


def test_nhap_phan_cong_day_chung_va_thay_dung_dong_trong_file(
    admin_client: TestClient, db: Session, year: SchoolYear, sample_sheets
) -> None:
    first = preview(admin_client, year, workbook_bytes(sample_sheets)).json()
    admin_client.post(f"/api/imports/{first['batch_id']}/commit")
    # Dữ liệu mẫu có KHTN lớp 6A do hai GV dạy chung, tổng đúng kế hoạch (4 tiết)
    khtn_6a = [r for r in sample_sheets["Phân công"] if r[1] == "6A" and r[2] == "KHTN"]
    assert len(khtn_6a) == 2
    assert sum(r[3] for r in khtn_6a) == 4

    # File mới: KHTN 6A chỉ còn một GV dạy cả 4 tiết, nhưng ghi nhầm 3 tiết -> cảnh báo
    main_teacher = khtn_6a[0][0]
    rows = [[main_teacher, "6A", "KHTN", 3, None]]
    body = preview(admin_client, year, workbook_bytes({"Phân công": rows})).json()
    assert body["can_commit"] is True
    assert any("kế hoạch" in w["message"] for w in body["warnings"])

    rows = [[main_teacher, "6A", "KHTN", 4, None]]
    body = preview(admin_client, year, workbook_bytes({"Phân công": rows})).json()
    counts = admin_client.post(f"/api/imports/{body['batch_id']}/commit").json()["counts"]
    assert counts["Phân công"]["deleted"] == 1

    khtn = db.scalars(
        select(TeachingAssignment)
        .join(SchoolClass, SchoolClass.id == TeachingAssignment.class_id)
        .join(Subject, Subject.id == TeachingAssignment.subject_id)
        .where(SchoolClass.code == "6A", Subject.code == "KHTN")
    ).all()
    assert [(a.periods_per_week, a.part_name) for a in khtn] == [(4, None)]
    # Lớp, môn khác không có trong file thì giữ nguyên
    assert count(db, TeachingAssignment) == 324
