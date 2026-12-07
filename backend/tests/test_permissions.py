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
# API ghi mà GV được gọi cho chính mình; quyền chi tiết (chỉ lịch bận của bản thân, Tổ trưởng
# chỉ đề xuất cho tổ mình...) có test riêng trong test_availability.py và test_constraints.py
TEACHER_SELF_SERVICE = {
    ("POST", "/api/school-years/{school_year_id}/availability"),
    ("POST", "/api/school-years/{school_year_id}/availability/describe"),
    ("PUT", "/api/availability/{item_id}"),
    ("DELETE", "/api/availability/{item_id}"),
    # Tổ trưởng (GV trong fixture là tổ trưởng) xem bộ điều kiện và đề xuất điều kiện
    ("POST", "/api/school-years/{school_year_id}/constraints/describe"),
    ("POST", "/api/constraint-sets/{set_id}/constraints"),
    ("PUT", "/api/constraints/{constraint_id}"),
    ("DELETE", "/api/constraints/{constraint_id}"),
    # Tổ trưởng góp ý trên bản nháp được mời góp ý (test_timetable_workflow.py)
    ("POST", "/api/timetable-groups/{group_id}/comments"),
    # Mỗi người đánh dấu đã đọc thông báo của chính mình
    ("POST", "/api/notifications/read"),
    # GV đề nghị đổi giờ cho chính mình (chỉ tiết của mình: test_swap_requests.py)
    ("POST", "/api/school-years/{school_year_id}/swap-requests"),
    ("POST", "/api/swap-requests/{request_id}/ops"),
    ("POST", "/api/swap-requests/{request_id}/undo"),
    ("PUT", "/api/swap-requests/{request_id}"),
    ("POST", "/api/swap-requests/{request_id}/submit"),
    ("DELETE", "/api/swap-requests/{request_id}"),
}
# API chỉ đọc nhưng dành riêng cho quản lý
MANAGER_ONLY_READS = {
    "/api/users",
    "/api/users/export.xlsx",
    "/api/audit-logs",
    "/api/audit-logs/facets",
    "/api/class-links",
    # Bộ xếp TKB, phương án và bản nháp (chỉ PHT/quản trị)
    "/api/solver/defaults",
    "/api/school-years/{school_year_id}/solver-runs",
    "/api/solver-runs/{run_id}",
    "/api/solver-runs/{run_id}/variants/{number}",
    "/api/school-years/{school_year_id}/timetable-groups",
    "/api/timetable-groups/{group_id}",
    # TKB tuần (bản nháp), cấu hình xuất vnEdu, dữ liệu in cả trường
    "/api/school-years/{school_year_id}/weekly",
    "/api/school-years/{school_year_id}/weekly/list",
    "/api/export-profiles",
    "/api/export-profiles/meta",
    "/api/school-years/{school_year_id}/export-profiles/{profile_id}/config.xlsx",
    "/api/school-years/{school_year_id}/export/vnedu.xlsx",
    "/api/school-years/{school_year_id}/print-data",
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
TEACHER_DENIED_ROUTES = [r for r in WRITE_ROUTES if r not in TEACHER_SELF_SERVICE]


def test_co_api_de_kiem_tra() -> None:
    assert len(WRITE_ROUTES) > 5


def test_danh_sach_ngoai_le_khop_api_that() -> None:
    """Gõ sai đường dẫn trong danh sách ngoại lệ thì API thật không được kiểm tra: báo lỗi."""
    assert set(WRITE_ROUTES) >= TEACHER_SELF_SERVICE
    assert {p for _, p in MANAGER_READ_ROUTES} == MANAGER_ONLY_READS


@pytest.fixture
def teacher_client(client: TestClient, db: Session) -> TestClient:
    """GV kiêm GVCN, kiêm tổ trưởng: vẫn không được sửa danh mục."""
    year = make_school_year(db)
    user = make_user(db, "lannt")
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan", user=user, head=True)
    return sign_in(client, db, user)


@pytest.mark.parametrize(("method", "path"), TEACHER_DENIED_ROUTES)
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
