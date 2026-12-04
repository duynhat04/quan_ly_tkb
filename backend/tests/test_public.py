"""Link công khai cho HS/PH: xem không cần đăng nhập, không lộ số điện thoại, đổi link."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.school_year import SchoolYear
from app.models.user import User
from tests.factories import make_school_year, make_user, sign_in
from tests.school import load_school


def _setup(client: TestClient, db: Session) -> tuple[SchoolYear, TestClient]:
    year = make_school_year(db)
    admin = sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    load_school(admin, year)
    return year, admin


def test_quet_qr_lop_6a_ra_dung_tkb_khong_can_dang_nhap(
    client: TestClient, make_client, db: Session
) -> None:
    _, admin = _setup(client, db)
    links = {item["class_code"]: item for item in admin.get("/api/class-links").json()}
    path = links["6A"]["path"]
    assert path.startswith("/lop/6a-")
    assert len(path.split("-")[-1]) == 10

    parent = make_client()  # trình duyệt của phụ huynh, chưa đăng nhập
    response = parent.get(f"/api{path.replace('/lop/', '/public/lop/')}")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Lớp 6A"
    assert len(body["entries"]) == 29
    # Không lộ số điện thoại GV (dữ liệu mẫu có số đầu 0900)
    assert "0900" not in response.text
    assert "phone" not in response.text


def test_doi_link_thi_link_cu_het_hieu_luc(client: TestClient, make_client, db: Session) -> None:
    _, admin = _setup(client, db)
    old = {i["class_code"]: i for i in admin.get("/api/class-links").json()}["6A"]

    rotated = admin.post(f"/api/classes/{old['class_id']}/public-link/rotate")
    assert rotated.status_code == 200
    new_path = rotated.json()["path"]
    assert new_path != old["path"]

    parent = make_client()
    expired = parent.get(f"/api/public{old['path']}")
    assert expired.status_code == 410
    assert "không còn hiệu lực" in expired.json()["detail"]
    assert parent.get(f"/api/public{new_path}").status_code == 200


def test_link_sai_bao_khong_tim_thay(client: TestClient) -> None:
    response = client.get("/api/public/lop/6a-khongcoma1")
    assert response.status_code == 404


def test_gvcn_thay_link_lop_minh(client: TestClient, make_client, db: Session) -> None:
    year, admin = _setup(client, db)
    preview = admin.post("/api/users/bulk/preview", json={"mode": "code"}).json()
    gv21 = next(p for p in preview if p["teacher_code"] == "GV21")  # GVCN 6A
    admin.post(
        "/api/users/bulk", json={"items": [{"teacher_id": gv21["teacher_id"], "username": "gv21"}]}
    )
    classes = {c["code"]: c["id"] for c in admin.get(f"/api/school-years/{year.id}/classes").json()}

    user = db.scalar(select(User).where(User.username == "gv21"))
    user.must_change_password = False
    teacher_client = sign_in(make_client(), db, user)

    assert teacher_client.get(f"/api/timetable/classes/{classes['6A']}").json()["public_path"]
    assert (
        teacher_client.get(f"/api/timetable/classes/{classes['6B']}").json()["public_path"] is None
    )
    assert teacher_client.get("/api/class-links").status_code == 403


def test_nhat_ky_xem_duoc_va_loc(client: TestClient, make_client, db: Session) -> None:
    _setup(client, db)
    principal = sign_in(make_client(), db, make_user(db, "hieutruong", [("principal", None)]))

    page = principal.get("/api/audit-logs", params={"entity_type": "base_timetable"}).json()
    assert page["total"] == 2
    assert {item["action"] for item in page["items"]} == {"publish"}
    assert page["items"][0]["actor_username"] == "quantri"
    facets = principal.get("/api/audit-logs/facets").json()
    assert "import" in facets["actions"]
