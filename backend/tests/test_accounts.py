"""Tạo tài khoản hàng loạt, sinh tên đăng nhập, đặt lại mật khẩu, xuất danh sách."""

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Teacher
from app.models.user import User
from app.services.accounts import make_unique, username_from_code, username_from_name
from tests.factories import login, make_school_year, make_teacher, make_user, sign_in


def test_sinh_ten_dang_nhap_tu_ten_khong_dau() -> None:
    assert username_from_name("Nguyễn Thị Lan") == "lannt"
    assert username_from_name("Đặng Văn Đức") == "ducdv"
    assert username_from_name("  Trần   Hoàng  Anh ") == "anhth"
    assert username_from_code("GV-012") == "gv-012"


def test_ten_trung_duoc_them_so() -> None:
    taken = {"lannt"}
    assert make_unique("lannt", taken) == "lannt2"
    assert make_unique("lannt", taken) == "lannt3"
    assert make_unique("hoatt", taken) == "hoatt"


def _admin(client: TestClient, db: Session):
    admin = make_user(db, "quantri", [("admin", None)])
    sign_in(client, db, admin)
    return admin


def test_tao_hang_loat_cho_moi_giao_vien(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    make_user(db, "lannt")  # đã có người dùng tên này
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan")
    make_teacher(db, year, "GV02", "Nguyễn Thanh Lan")
    make_teacher(db, year, "GV03", "Phạm Văn Bình")
    _admin(client, db)

    preview = client.post("/api/users/bulk/preview", json={"mode": "name"})
    assert preview.status_code == 200
    usernames = {item["teacher_code"]: item["username"] for item in preview.json()}
    assert usernames == {"GV01": "lannt2", "GV02": "lannt3", "GV03": "binhpv"}

    items = [{"teacher_id": i["teacher_id"], "username": i["username"]} for i in preview.json()]
    items[2]["username"] = "binh.pham"  # quản trị sửa tên trước khi tạo
    created = client.post("/api/users/bulk", json={"items": items})

    assert created.status_code == 201
    credentials = created.json()
    assert len(credentials) == 3
    assert {c["username"] for c in credentials} == {"lannt2", "lannt3", "binh.pham"}
    for credential in credentials:
        assert len(credential["temp_password"]) == 8
    teachers = db.scalars(select(Teacher).where(Teacher.school_year_id == year.id)).all()
    assert all(t.user_id is not None for t in teachers)
    users = db.scalars(select(User).where(User.username.in_(["lannt2", "binh.pham"]))).all()
    assert all(u.must_change_password for u in users)

    # Mật khẩu tạm đăng nhập được
    client.cookies.clear()
    first = credentials[0]
    assert login(client, first["username"], first["temp_password"]).status_code == 200

    # Không còn GV nào chưa có tài khoản
    sign_in(client, db, db.scalar(select(User).where(User.username == "quantri")))
    assert client.post("/api/users/bulk/preview", json={"mode": "code"}).json() == []


def test_tao_hang_loat_loi_thi_khong_tao_gi(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    t1 = make_teacher(db, year, "GV01", "Nguyễn Thị Lan")
    t2 = make_teacher(db, year, "GV02", "Phạm Văn Bình")
    _admin(client, db)

    response = client.post(
        "/api/users/bulk",
        json={
            "items": [
                {"teacher_id": t1.id, "username": "trung"},
                {"teacher_id": t2.id, "username": "trung"},
            ]
        },
    )

    assert response.status_code == 400
    assert response.json()["errors"][0]["index"] == 1
    assert db.scalar(select(User).where(User.username == "trung")) is None


def test_file_phat_tai_khoan_va_danh_sach_xuat(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan")
    _admin(client, db)
    preview = client.post("/api/users/bulk/preview", json={"mode": "code"}).json()
    items = [{"teacher_id": p["teacher_id"], "username": p["username"]} for p in preview]
    credentials = client.post("/api/users/bulk", json={"items": items}).json()

    handout = client.post("/api/users/credentials.xlsx", json={"items": credentials})
    assert handout.status_code == 200
    assert handout.headers["content-type"].startswith("application/vnd.openxmlformats")
    sheet = load_workbook(BytesIO(handout.content)).active
    values = [cell for row in sheet.iter_rows(values_only=True) for cell in row]
    assert "gv01" in values
    assert credentials[0]["temp_password"] in values

    exported = client.get("/api/users/export.xlsx")
    assert exported.status_code == 200
    sheet = load_workbook(BytesIO(exported.content)).active
    values = [cell for row in sheet.iter_rows(values_only=True) for cell in row]
    assert "gv01" in values
    assert "Chưa đổi mật khẩu tạm" in values
    # Danh sách xuất không có mật khẩu
    assert credentials[0]["temp_password"] not in values


def test_dat_lai_mat_khau_va_mo_khoa(client: TestClient, make_client, db: Session) -> None:
    teacher_user = make_user(db, "lannt")
    teacher_device = make_client()
    assert login(teacher_device, "lannt").status_code == 200
    _admin(client, db)

    reset = client.post(f"/api/users/{teacher_user.id}/reset-password")
    assert reset.status_code == 200
    temp = reset.json()["temp_password"]

    # Phiên cũ của GV bị hủy, mật khẩu cũ hết dùng
    assert teacher_device.get("/api/auth/me").status_code == 401
    assert login(teacher_device, "lannt").status_code == 401
    relogin = login(teacher_device, "lannt", temp)
    assert relogin.status_code == 200
    assert relogin.json()["must_change_password"] is True

    for _ in range(5):
        login(teacher_device, "lannt", "SaiMatKhau1")
    assert login(teacher_device, "lannt", temp).status_code == 423
    unlocked = client.post(f"/api/users/{teacher_user.id}/unlock")
    assert unlocked.json()["is_locked"] is False
    assert login(teacher_device, "lannt", temp).status_code == 200


def test_khoa_tai_khoan_va_gan_vai_tro(client: TestClient, make_client, db: Session) -> None:
    user = make_user(db, "lannt")
    device = make_client()
    login(device, "lannt")
    admin = _admin(client, db)

    locked = client.patch(f"/api/users/{user.id}", json={"is_active": False})
    assert locked.status_code == 200
    assert device.get("/api/auth/me").status_code == 401

    roles = client.patch(
        f"/api/users/{user.id}",
        json={"is_active": True, "roles": [{"code": "vice_principal", "school_level": "primary"}]},
    )
    assert roles.json()["roles"] == [{"code": "vice_principal", "school_level": "primary"}]

    # Vai trò GV/GVCN/Tổ trưởng suy ra từ danh mục, không gán tay
    manual = client.patch(f"/api/users/{user.id}", json={"roles": [{"code": "teacher"}]})
    assert manual.status_code == 400

    # Không tự khóa hay tự bỏ quyền quản trị
    assert client.patch(f"/api/users/{admin.id}", json={"is_active": False}).status_code == 400
    assert client.patch(f"/api/users/{admin.id}", json={"roles": []}).status_code == 400


def test_doi_ten_dang_nhap_khong_duoc_trung(client: TestClient, db: Session) -> None:
    make_user(db, "lannt")
    other = make_user(db, "binhpv")
    _admin(client, db)

    assert client.patch(f"/api/users/{other.id}", json={"username": "lannt"}).status_code == 409
    assert client.patch(f"/api/users/{other.id}", json={"username": "Bình"}).status_code == 400
    renamed = client.patch(f"/api/users/{other.id}", json={"username": "binh.pv"})
    assert renamed.json()["username"] == "binh.pv"
