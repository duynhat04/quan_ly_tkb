"""Phân quyền: GV và người chưa đăng nhập không gọi được API thay đổi dữ liệu.

Test quét toàn bộ API trong ứng dụng, nên API thêm sau này cũng tự được kiểm tra.
"""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import create_app
from tests.factories import make_school_year, make_teacher, make_user, sign_in

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# API mọi người dùng đăng nhập (hoặc khách) được gọi
OPEN_FOR_EVERYONE = {
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/change-password"),
}
# API chỉ đọc nhưng dành riêng cho quản lý
MANAGER_ONLY_READS = {
    "/api/users",
    "/api/users/export.xlsx",
    "/api/audit-logs",
    "/api/audit-logs/facets",
    "/api/class-links",
}


def _routes() -> list[tuple[str, str]]:
    """Mọi API /api/... lấy từ tài liệu OpenAPI của ứng dụng."""
    paths = create_app().openapi()["paths"]
    return sorted(
        (method.upper(), path)
        for path, operations in paths.items()
        if path.startswith("/api/")
        for method in operations
    )


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


WRITE_ROUTES = [
    (m, p)
    for m, p in _routes()
    if m in UNSAFE and (m, p) not in OPEN_FOR_EVERYONE and not p.startswith("/api/public/")
]
MANAGER_READ_ROUTES = [(m, p) for m, p in _routes() if m == "GET" and p in MANAGER_ONLY_READS]


def test_co_api_de_kiem_tra() -> None:
    assert len(WRITE_ROUTES) > 5


@pytest.fixture
def teacher_client(client: TestClient, db: Session) -> TestClient:
    """GV kiêm GVCN, kiêm tổ trưởng: vẫn không được sửa danh mục."""
    year = make_school_year(db)
    user = make_user(db, "lannt")
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan", user=user, head=True)
    return sign_in(client, db, user)


@pytest.mark.parametrize(("method", "path"), WRITE_ROUTES)
def test_giao_vien_bi_tu_choi_moi_api_ghi(
    teacher_client: TestClient, method: str, path: str
) -> None:
    response = teacher_client.request(method, _fill(path), json={})
    assert response.status_code == 403, response.text


@pytest.mark.parametrize(("method", "path"), MANAGER_READ_ROUTES)
def test_giao_vien_khong_xem_duoc_trang_quan_ly(
    teacher_client: TestClient, method: str, path: str
) -> None:
    assert teacher_client.request(method, _fill(path)).status_code == 403


@pytest.mark.parametrize(("method", "path"), WRITE_ROUTES + MANAGER_READ_ROUTES)
def test_chua_dang_nhap_bi_tu_choi(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, _fill(path), json={}).status_code == 401


def test_hieu_truong_xem_duoc_nhung_khong_quan_ly_tai_khoan(
    client: TestClient, db: Session
) -> None:
    make_school_year(db)
    principal = make_user(db, "hieutruong", [("principal", None)])
    sign_in(client, db, principal)

    assert client.get("/api/school-years").status_code == 200
    assert client.get("/api/users").status_code == 403
    assert client.post("/api/users/bulk/preview", json={}).status_code == 403
