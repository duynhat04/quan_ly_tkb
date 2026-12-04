"""Đăng nhập, khóa tạm, bắt đổi mật khẩu, phiên cookie, đăng xuất."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.auth import utcnow
from tests.factories import PASSWORD, login, make_school_year, make_teacher, make_user

COOKIE = get_settings().session_cookie_name


def test_dang_nhap_dung_tao_cookie_httponly(client: TestClient, db: Session) -> None:
    make_user(db, "lannt")

    response = login(client, "lannt")

    assert response.status_code == 200
    assert response.json()["username"] == "lannt"
    set_cookie = response.headers["set-cookie"].lower()
    assert f"{COOKIE}=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie
    assert client.get("/api/auth/me").json()["username"] == "lannt"


def test_ten_dang_nhap_khong_phan_biet_hoa_thuong_va_khoang_trang(
    client: TestClient, db: Session
) -> None:
    make_user(db, "lannt")
    assert login(client, "  LanNT ").status_code == 200


def test_sai_mat_khau_va_sai_ten_bao_cung_mot_loi(client: TestClient, db: Session) -> None:
    make_user(db, "lannt")

    wrong_password = login(client, "lannt", "SaiMatKhau1")
    wrong_user = login(client, "khongco", "SaiMatKhau1")

    assert wrong_password.status_code == wrong_user.status_code == 401
    assert wrong_password.json()["detail"] == wrong_user.json()["detail"]
    assert COOKIE not in client.cookies


def test_khoa_tam_sau_5_lan_sai(client: TestClient, db: Session) -> None:
    user = make_user(db, "lannt")

    for _ in range(4):
        assert login(client, "lannt", "SaiMatKhau1").status_code == 401
    fifth = login(client, "lannt", "SaiMatKhau1")

    assert fifth.status_code == 423
    assert fifth.json()["code"] == "account_locked"
    # Đang khóa thì mật khẩu đúng cũng bị từ chối
    assert login(client, "lannt").status_code == 423

    # Hết thời gian khóa thì đăng nhập lại được
    db.refresh(user)
    user.locked_until = utcnow() - timedelta(seconds=1)
    db.flush()
    assert login(client, "lannt").status_code == 200


def test_tai_khoan_bi_khoa_khong_dang_nhap_duoc(client: TestClient, db: Session) -> None:
    user = make_user(db, "lannt")
    user.is_active = False
    db.flush()

    response = login(client, "lannt")

    assert response.status_code == 403
    assert response.json()["code"] == "account_inactive"


def test_bat_doi_mat_khau_lan_dau(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    user = make_user(db, "lannt", must_change=True)
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan", user=user)

    me = login(client, "lannt")
    assert me.status_code == 200
    assert me.json()["must_change_password"] is True

    # Chưa đổi mật khẩu thì mọi API nghiệp vụ bị chặn
    blocked = client.get("/api/school-years")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "password_change_required"

    weak = client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "12345678"},
    )
    assert weak.status_code == 400
    same = client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": PASSWORD},
    )
    assert same.status_code == 400

    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "MatKhauMoi9"},
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert client.get("/api/school-years").status_code == 200

    client.cookies.clear()
    assert login(client, "lannt", "MatKhauMoi9").status_code == 200


def test_doi_mat_khau_dang_xuat_cac_may_khac(client: TestClient, make_client, db: Session) -> None:
    make_user(db, "lannt")
    other_device = make_client()
    assert login(other_device, "lannt").status_code == 200
    assert login(client, "lannt").status_code == 200

    client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "MatKhauMoi9"},
    )

    assert client.get("/api/auth/me").status_code == 200
    assert other_device.get("/api/auth/me").status_code == 401


def test_dang_xuat_huy_phien(client: TestClient, db: Session) -> None:
    make_user(db, "lannt")
    login(client, "lannt")
    token = client.cookies.get(COOKIE)

    assert client.post("/api/auth/logout").status_code == 204

    # Dùng lại token cũ cũng không được
    client.cookies.set(COOKIE, token)
    assert client.get("/api/auth/me").status_code == 401


def test_chua_dang_nhap_bao_401(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_thieu_header_chong_csrf_bi_tu_choi(app, db: Session) -> None:
    make_user(db, "lannt")
    with TestClient(app) as bare:
        response = bare.post("/api/auth/login", json={"username": "lannt", "password": PASSWORD})
    assert response.status_code == 403
    assert response.json()["code"] == "csrf"


def test_nhat_ky_ghi_dang_nhap_khong_lo_mat_khau(client: TestClient, db: Session) -> None:
    user = make_user(db, "lannt")
    login(client, "lannt", "SaiMatKhau1")
    login(client, "lannt")

    entries = db.scalars(
        select(AuditLog).where(AuditLog.entity_type == "user", AuditLog.entity_id == str(user.id))
    ).all()
    actions = [entry.action for entry in entries]
    assert "login_failed" in actions
    assert "login" in actions
    for entry in entries:
        text = f"{entry.before_data}{entry.after_data}{entry.note}"
        assert "SaiMatKhau1" not in text
        assert PASSWORD not in text
        assert "password_hash" not in text


def test_mat_khau_luu_dang_bam(db: Session) -> None:
    user = make_user(db, "lannt")
    stored = db.scalar(select(User.password_hash).where(User.id == user.id))
    assert stored != PASSWORD
    assert stored.startswith("$2")
