"""Danh mục: thêm/sửa/xóa, giới hạn theo cấp, ẩn số điện thoại, cảnh báo định mức."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.catalog import ClassPublicLink
from tests.factories import (
    make_class,
    make_school_year,
    make_subject,
    make_teacher,
    make_user,
    sign_in,
)


def test_them_sua_xoa_giao_vien_co_nhat_ky(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    base = f"/api/school-years/{year.id}/teachers"
    data = {"code": " gv01 ", "full_name": "Nguyễn Thị Lan", "weekly_quota": 19}

    created = client.post(base, json=data)
    assert created.status_code == 201
    teacher = created.json()
    assert teacher["code"] == "GV01"  # mã được chuẩn hóa

    assert client.post(base, json=data).status_code == 409  # trùng mã

    updated = client.put(f"{base}/{teacher['id']}", json={**data, "weekly_quota": 17})
    assert updated.json()["weekly_quota"] == 17

    assert client.delete(f"{base}/{teacher['id']}").status_code == 204
    assert client.get(base).json() == []

    log = db.scalars(
        select(AuditLog).where(AuditLog.entity_type == "teachers").order_by(AuditLog.id)
    ).all()
    assert [entry.action for entry in log] == ["create", "update", "delete"]
    assert log[1].before_data == {"weekly_quota": 19}
    assert log[1].after_data == {"weekly_quota": 17}


def test_pht_chi_sua_lop_cua_cap_minh(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "phtth", [("vice_principal", "primary")]))
    base = f"/api/school-years/{year.id}/classes"

    assert client.post(base, json={"code": "1A", "grade": 1}).status_code == 201
    denied = client.post(base, json={"code": "6A", "grade": 6})
    assert denied.status_code == 403

    # Lớp THCS có sẵn: PHT TH không sửa, không xóa được
    thcs = make_class(db, year, "7A", 7)
    assert client.put(f"{base}/{thcs.id}", json={"code": "7A", "grade": 7}).status_code == 403
    assert client.delete(f"{base}/{thcs.id}").status_code == 403
    # Không "chuyển" lớp TH thành THCS được
    th = client.get(base).json()[0]
    assert client.put(f"{base}/{th['id']}", json={"code": "1A", "grade": 6}).status_code == 403

    # Danh mục dùng chung (GV) thì PHT nào cũng sửa được
    teacher = {"code": "GV01", "full_name": "Lê Văn Nam", "weekly_quota": 23}
    assert client.post(f"/api/school-years/{year.id}/teachers", json=teacher).status_code == 201


def test_tao_lop_tu_sinh_link_cong_khai(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    created = client.post(f"/api/school-years/{year.id}/classes", json={"code": "6a", "grade": 6})
    body = created.json()
    assert body["name"] == "Lớp 6A"
    assert body["school_level"] == "secondary"
    assert db.scalar(select(ClassPublicLink).where(ClassPublicLink.class_id == body["id"]))


def test_so_dien_thoai_chi_quan_ly_xem(client: TestClient, make_client, db: Session) -> None:
    year = make_school_year(db)
    teacher_user = make_user(db, "lannt")
    make_teacher(db, year, "GV01", "Nguyễn Thị Lan", user=teacher_user, phone="0900000001")
    url = f"/api/school-years/{year.id}/teachers"

    sign_in(client, db, teacher_user)
    assert client.get(url).json()[0]["phone"] is None

    manager = sign_in(make_client(), db, make_user(db, "pht", [("vice_principal", None)]))
    assert manager.get(url).json()[0]["phone"] == "0900000001"


def test_khong_xoa_duoc_gv_dang_co_phan_cong(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    teacher = make_teacher(db, year, "GV01", "Lê Văn Nam")
    school_class = make_class(db, year, "6A", 6)
    subject = make_subject(db, year, "TOAN", "Toán")
    created = client.post(
        f"/api/school-years/{year.id}/assignments",
        json={
            "teacher_id": teacher.id,
            "class_id": school_class.id,
            "subject_id": subject.id,
            "periods_per_week": 4,
        },
    )
    assert created.status_code == 201

    response = client.delete(f"/api/school-years/{year.id}/teachers/{teacher.id}")
    assert response.status_code == 409
    assert "đang được dùng" in response.json()["detail"]


def test_mon_khong_hop_cap(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    nv = make_subject(db, year, "NV", "Ngữ văn", level="secondary")

    response = client.post(
        f"/api/school-years/{year.id}/curriculum-plans",
        json={"grade": 2, "subject_id": nv.id, "periods_per_week": 4},
    )
    assert response.status_code == 400


def test_khung_tiet_canh_bao_do_dai(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    url = f"/api/school-years/{year.id}/periods"
    ok = client.post(
        url,
        json={
            "school_level": "primary",
            "session": "morning",
            "period_number": 1,
            "start_time": "07:00",
            "end_time": "07:35",
        },
    ).json()
    odd = client.post(
        url,
        json={
            "school_level": "secondary",
            "session": "morning",
            "period_number": 1,
            "start_time": "07:00",
            "end_time": "07:40",
        },
    ).json()
    bad = client.post(
        url,
        json={
            "school_level": "secondary",
            "session": "morning",
            "period_number": 2,
            "start_time": "08:00",
            "end_time": "07:40",
        },
    )

    assert ok["duration_minutes"] == 35 and ok["warning"] is None
    assert odd["warning"] is not None
    assert bad.status_code == 400


def test_canh_bao_thieu_vuot_dinh_muc(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    under = make_teacher(db, year, "GV01", "Lê Văn Nam", quota=19)
    over = make_teacher(db, year, "GV02", "Phạm Thị Hoa", quota=4)
    class_6a = make_class(db, year, "6A", 6)
    toan = make_subject(db, year, "TOAN", "Toán")
    van = make_subject(db, year, "NV", "Ngữ văn")
    url = f"/api/school-years/{year.id}"
    client.post(
        f"{url}/curriculum-plans", json={"grade": 6, "subject_id": toan.id, "periods_per_week": 4}
    )
    client.post(
        f"{url}/curriculum-plans", json={"grade": 6, "subject_id": van.id, "periods_per_week": 4}
    )
    client.post(
        f"{url}/assignments",
        json={
            "teacher_id": under.id,
            "class_id": class_6a.id,
            "subject_id": toan.id,
            "periods_per_week": 4,
        },
    )
    client.post(
        f"{url}/assignments",
        json={
            "teacher_id": over.id,
            "class_id": class_6a.id,
            "subject_id": van.id,
            "periods_per_week": 5,
        },
    )

    warnings = client.get(f"{url}/assignment-warnings").json()
    loads = {t["code"]: t for t in warnings["teachers"]}
    assert loads["GV01"]["status"] == "under"
    assert "Thiếu 15 tiết" in loads["GV01"]["message"]
    assert loads["GV02"]["status"] == "over"
    assert any("phân công 5 tiết, kế hoạch 4" in c["message"] for c in warnings["classes"])


def test_khung_tiet_danh_muc_doc_duoc_voi_moi_nguoi(client: TestClient, db: Session) -> None:
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "lannt"))
    for path in ("periods", "teachers", "subjects", "rooms", "classes", "assignments"):
        assert client.get(f"/api/school-years/{year.id}/{path}").status_code == 200


def test_mot_mon_mot_lop_nhieu_gv_day_chung(client: TestClient, db: Session) -> None:
    """KHTN: GV A dạy phân môn Vật lí – Hóa học, GV B dạy Sinh học; tổng đủ kế hoạch."""
    year = make_school_year(db)
    sign_in(client, db, make_user(db, "quantri", [("admin", None)]))
    gv_a = make_teacher(db, year, "GV27", "Hoàng Văn Long")
    gv_b = make_teacher(db, year, "GV28", "Ngô Thị Thu")
    class_6a = make_class(db, year, "6A", 6)
    khtn = make_subject(db, year, "KHTN", "Khoa học tự nhiên", "secondary")
    url = f"/api/school-years/{year.id}"
    client.post(
        f"{url}/curriculum-plans", json={"grade": 6, "subject_id": khtn.id, "periods_per_week": 4}
    )

    def assign(teacher_id: int, periods: int, part: str):
        return client.post(
            f"{url}/assignments",
            json={
                "teacher_id": teacher_id,
                "class_id": class_6a.id,
                "subject_id": khtn.id,
                "periods_per_week": periods,
                "part_name": part,
            },
        )

    assert assign(gv_a.id, 3, "Vật lí – Hóa học").status_code == 201
    second = assign(gv_b.id, 2, "Sinh học")
    assert second.status_code == 201
    assert second.json()["part_name"] == "Sinh học"
    duplicate = assign(gv_a.id, 1, "Vật lí")
    assert duplicate.status_code == 409
    assert "đã được phân công môn này ở lớp này" in duplicate.json()["detail"]

    # Tổng 5 tiết, kế hoạch 4: cảnh báo ghi rõ từng GV
    issues = client.get(f"{url}/assignment-warnings").json()["classes"]
    assert [i["message"] for i in issues] == [
        "Môn Khoa học tự nhiên: phân công 5 tiết (GV27: 3, GV28: 2), kế hoạch 4 tiết/tuần"
    ]
    client.put(
        f"{url}/assignments/{second.json()['id']}",
        json={
            "teacher_id": gv_b.id,
            "class_id": class_6a.id,
            "subject_id": khtn.id,
            "periods_per_week": 1,
            "part_name": "Sinh học",
        },
    )
    assert client.get(f"{url}/assignment-warnings").json()["classes"] == []
