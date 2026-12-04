"""Lệnh quản trị: tạo quản trị đầu tiên, đặt lại mật khẩu khi quản trị quên/bị khóa."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import CliError, create_admin_user, reset_user_password
from app.models.audit_log import AuditLog
from tests.factories import login


def test_tao_quan_tri_dang_nhap_duoc_ngay(client: TestClient, db: Session) -> None:
    create_admin_user(db, "Admin", "Quản trị hệ thống", "MatKhau2026")

    response = login(client, "admin", "MatKhau2026")
    assert response.status_code == 200
    body = response.json()
    assert body["must_change_password"] is False
    assert "users.manage" in body["permissions"]


def test_tao_quan_tri_tu_choi_mat_khau_yeu_va_ten_trung(db: Session) -> None:
    with pytest.raises(CliError, match="8 ký tự"):
        create_admin_user(db, "admin", "Quản trị", "abc1")
    create_admin_user(db, "admin", "Quản trị", "MatKhau2026")
    with pytest.raises(CliError, match="đã tồn tại"):
        create_admin_user(db, "admin", "Quản trị 2", "MatKhau2026")


def test_dat_lai_mat_khau_mo_khoa_va_dang_xuat_moi_may(
    client: TestClient, make_client, db: Session
) -> None:
    create_admin_user(db, "admin", "Quản trị hệ thống", "MatKhau2026")
    other_device = make_client()
    assert login(other_device, "admin", "MatKhau2026").status_code == 200
    for _ in range(5):
        login(client, "admin", "SaiMatKhau1")
    assert login(client, "admin", "MatKhau2026").status_code == 423  # đang bị khóa tạm

    reset_user_password(db, "admin", "MatKhauMoi99")

    assert other_device.get("/api/auth/me").status_code == 401  # phiên cũ bị thu hồi
    assert login(client, "admin", "MatKhau2026").status_code == 401
    assert login(client, "admin", "MatKhauMoi99").status_code == 200
    actions = db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "user")).all()
    assert "reset_password" in actions


def test_dat_lai_mat_khau_tai_khoan_khong_ton_tai(db: Session) -> None:
    with pytest.raises(CliError, match="Không có tài khoản"):
        reset_user_password(db, "khongco", "MatKhauMoi99")
