"""Xuất TKB tuần ra Excel cho vnEdu theo cấu hình ánh xạ lưu trong CSDL (cột, thứ tự cột, định
dạng thứ/tiết/ngày, bảng đổi mã lớp/GV/môn), tải mẫu cấu hình / tải lên, thử xuất; dữ liệu in."""

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from tests.test_solver_runs import as_user, setup  # noqa: F401
from tests.test_weekly import WEEK, W, _generate, w_fixture  # noqa: F401

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _profiles(client: TestClient) -> list[dict]:
    response = client.get("/api/export-profiles")
    assert response.status_code == 200, response.text
    return response.json()


def _preview(client: TestClient, w: W, **body) -> dict:
    response = client.post(
        f"/api/school-years/{w.year_id}/export/preview", json={"week_start": WEEK, **body}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _sheet(content: bytes, name: str | None = None):
    wb = load_workbook(BytesIO(content))
    return wb[name] if name else wb.active


CUSTOM = {
    "name": "Mẫu vnEdu thử",
    "sheet_name": "ThoiKhoaBieu",
    "include_header": True,
    "columns": [
        {"field": "class_code", "header": "MaLop"},
        {"field": "day", "header": "Thu"},
        {"field": "period", "header": "Tiet"},
        {"field": "subject_code", "header": "MaMon"},
        {"field": "teacher_code", "header": "MaGV"},
        {"field": "date", "header": "Ngay"},
    ],
    "day_format": "short",
    "period_format": "day",
    "date_format": "yyyy-mm-dd",
    "class_codes": {"6A": "THCS-6A"},
    "teacher_codes": {"GV21": "vn0021"},
}


def test_cau_hinh_mac_dinh_va_thu_xuat(w: W) -> None:
    profiles = _profiles(w.pht)
    assert len(profiles) == 1 and profiles[0]["is_default"] is True
    preview = _preview(w.pht, w, level="secondary")
    assert preview["headers"][:4] == ["Mã lớp", "Thứ", "Buổi", "Tiết"]
    assert preview["total_rows"] == 8 and len(preview["rows"]) == 8
    assert preview["rows"][0][:4] == ["6A", 2, "Sáng", 1]
    assert preview["warnings"] == ["Chưa tạo TKB tuần THCS: đang xuất TKB gốc (01/TKB-THCS)."]
    assert preview["file_name"] == f"tkb-tuan-{WEEK}-thcs-vnedu.xlsx"

    # Đã tạo nhưng chưa chốt: cảnh báo đang xuất bản nháp; đã chốt thì hết cảnh báo
    body = _generate(w.pht, w).json()
    assert _preview(w.pht, w, level="secondary")["warnings"] == [
        "TKB tuần THCS chưa chốt: đang xuất bản nháp."
    ]
    w.pht.post(f"/api/weekly-timetables/{body['weekly_id']}/publish")
    assert _preview(w.pht, w, level="secondary")["warnings"] == []
    # Cả trường: thêm 3 tiết của 1A
    assert _preview(w.pht, w)["total_rows"] == 11


def test_cau_hinh_cot_dinh_dang_va_doi_ma(w: W, db: Session) -> None:
    _profiles(w.pht)  # mở trang lần đầu: có sẵn cấu hình mặc định
    created = w.pht.post("/api/export-profiles", json=CUSTOM)
    assert created.status_code == 201, created.text
    profile = created.json()
    assert profile["is_default"] is False  # đã có cấu hình mặc định
    dup = w.pht.post("/api/export-profiles", json={**CUSTOM, "name": "mẫu VNEDU thử"})
    assert dup.status_code == 409 and dup.json()["code"] == "name_taken"

    preview = _preview(w.pht, w, profile_id=profile["id"], level="all")
    assert preview["headers"] == ["MaLop", "Thu", "Tiet", "MaMon", "MaGV", "Ngay"]
    first_6a = next(r for r in preview["rows"] if r[0] == "THCS-6A")
    assert first_6a == ["THCS-6A", "T2", 1, "TOAN", "vn0021", "2026-10-12"]
    assert any("mã lớp chưa có trong bảng đổi mã" in x and "1A" in x for x in preview["warnings"])

    # Thử cấu hình chưa lưu: tiết dạng "Sáng 1", thứ dạng chữ
    trial = _preview(
        w.pht,
        w,
        level="secondary",
        profile={**CUSTOM, "day_format": "text", "period_format": "label"},
    )
    assert trial["rows"][0][1:3] == ["Thứ Hai", "Sáng 1"]

    response = w.pht.get(
        f"/api/school-years/{w.year_id}/export/vnedu.xlsx"
        f"?profile_id={profile['id']}&level=secondary&week={WEEK}"
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX
    ws = _sheet(response.content, "ThoiKhoaBieu")
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0] == ("MaLop", "Thu", "Tiet", "MaMon", "MaGV", "Ngay")
    assert len(rows) == 9
    assert rows[1] == ("THCS-6A", "T2", 1, "TOAN", "vn0021", "2026-10-12")

    # Sửa cấu hình: ghi nhật ký trước/sau
    updated = w.pht.put(
        f"/api/export-profiles/{profile['id']}", json={**CUSTOM, "include_header": False}
    )
    assert updated.status_code == 200
    log = db.scalar(
        select(AuditLog).where(
            AuditLog.entity_type == "export_profile",
            AuditLog.action == "update",
            AuditLog.entity_id == str(profile["id"]),
        )
    )
    assert log is not None
    assert log.before_data["include_header"] is True and log.after_data["include_header"] is False
    no_header = w.pht.get(
        f"/api/school-years/{w.year_id}/export/vnedu.xlsx?profile_id={profile['id']}&level=secondary"
        f"&week={WEEK}"
    )
    assert _sheet(no_header.content, "ThoiKhoaBieu").max_row == 8


def test_cau_hinh_sai_bao_loi_ro(w: W) -> None:
    bad = {**CUSTOM, "columns": [{"field": "khong_co", "header": "X"}]}
    response = w.pht.post("/api/export-profiles", json=bad)
    assert response.status_code == 422
    wrong_format = w.pht.post("/api/export-profiles", json={**CUSTOM, "day_format": "abc"})
    assert wrong_format.status_code == 422
    assert w.pht.post("/api/export-profiles", json={**CUSTOM, "columns": []}).status_code == 422


def test_tai_mau_cau_hinh_sua_roi_tai_len(w: W, db: Session) -> None:
    default = _profiles(w.pht)[0]
    response = w.pht.get(
        f"/api/school-years/{w.year_id}/export-profiles/{default['id']}/config.xlsx"
    )
    assert response.status_code == 200
    wb = load_workbook(BytesIO(response.content))
    assert wb.sheetnames == ["Cấu hình", "Cột", "Danh sách trường", "Mã lớp", "Mã GV", "Mã môn"]
    # Danh sách lớp, GV có sẵn để điền mã vnEdu
    classes = [r[0] for r in wb["Mã lớp"].iter_rows(min_row=2, values_only=True)]
    assert classes == ["1A", "6A"]

    # Sửa: thứ dạng "T2", đổi thứ tự cột (Thứ lên đầu), bỏ bớt cột, thêm mã lớp vnEdu
    settings = wb["Cấu hình"]
    for row in settings.iter_rows():
        if row[0].value == "Định dạng thứ":
            row[1].value = "short"
        if row[0].value == "Tên cấu hình":
            row[1].value = "Theo mẫu vnEdu 2026"
    cols = wb["Cột"]
    for row in cols.iter_rows(min_row=2):
        if row[1].value == "day":
            row[0].value = 0
            row[3].value = "Thứ trong tuần"
        if row[1].value in ("subject_name", "teacher_name", "date"):
            for cell in row:
                cell.value = None
    for row in wb["Mã lớp"].iter_rows(min_row=2):
        if row[0].value == "6A":
            row[2].value = "VN6A"
    buffer = BytesIO()
    wb.save(buffer)
    uploaded = w.pht.post(
        f"/api/export-profiles/{default['id']}/config",
        files={"file": ("cau-hinh.xlsx", buffer.getvalue(), XLSX)},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["name"] == "Theo mẫu vnEdu 2026" and body["day_format"] == "short"
    assert [c["field"] for c in body["columns"]] == [
        "day",
        "class_code",
        "session",
        "period",
        "subject_code",
        "teacher_code",
    ]
    assert body["columns"][0]["header"] == "Thứ trong tuần"
    assert body["class_codes"] == {"6A": "VN6A"}
    preview = _preview(w.pht, w, level="secondary")
    assert preview["rows"][0][:2] == ["T2", "VN6A"]
    log = db.scalar(
        select(AuditLog).where(
            AuditLog.entity_type == "export_profile", AuditLog.note.like("Tải cấu hình%")
        )
    )
    assert log is not None


def test_tai_len_file_sai_mau(w: W) -> None:
    default = _profiles(w.pht)[0]
    url = f"/api/export-profiles/{default['id']}/config"
    wb = Workbook()
    wb.active.title = "Sheet lạ"
    buffer = BytesIO()
    wb.save(buffer)
    missing = w.pht.post(url, files={"file": ("x.xlsx", buffer.getvalue(), XLSX)})
    assert missing.status_code == 400 and "thiếu sheet" in missing.json()["detail"]

    template = w.pht.get(
        f"/api/school-years/{w.year_id}/export-profiles/{default['id']}/config.xlsx"
    ).content
    wb = load_workbook(BytesIO(template))
    wb["Cột"].cell(row=2, column=2).value = "ma_sai"
    buffer = BytesIO()
    wb.save(buffer)
    wrong = w.pht.post(url, files={"file": ("x.xlsx", buffer.getvalue(), XLSX)})
    assert wrong.status_code == 400
    assert "Sheet «Cột», dòng 2: trường «ma_sai» không có" in wrong.json()["detail"]
    text = w.pht.post(url, files={"file": ("x.txt", b"abc", "text/plain")})
    assert text.status_code == 400


def test_mac_dinh_va_xoa_cau_hinh(w: W) -> None:
    default = _profiles(w.pht)[0]
    last = w.pht.delete(f"/api/export-profiles/{default['id']}")
    assert last.status_code == 409 and last.json()["code"] == "last_profile"
    other = w.pht.post("/api/export-profiles", json=CUSTOM).json()
    assert w.pht.post(f"/api/export-profiles/{other['id']}/default").json()["is_default"]
    assert [p["id"] for p in _profiles(w.pht) if p["is_default"]] == [other["id"]]
    # Không chọn cấu hình thì dùng cấu hình mặc định
    assert _preview(w.pht, w, level="secondary")["headers"][0] == "MaLop"
    assert w.pht.delete(f"/api/export-profiles/{other['id']}").status_code == 204
    assert [p["is_default"] for p in _profiles(w.pht)] == [True]


def test_quyen_xuat_va_in(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    gv = as_user(m.u21)
    assert gv.get("/api/export-profiles").status_code == 403
    assert gv.post(f"/api/school-years/{w.year_id}/export/preview", json={}).status_code == 403
    assert gv.get(f"/api/school-years/{w.year_id}/print-data").status_code == 403
    ht = as_user(m.ht)
    assert ht.get("/api/export-profiles").status_code == 200
    assert ht.get(f"/api/school-years/{w.year_id}/print-data").status_code == 200
    # Bản nháp TKB tuần chỉ người sửa được TKB tuần của cấp đó in thử
    assert ht.get(f"/api/school-years/{w.year_id}/print-data?draft=true").status_code == 403
    pht_th = as_user(m.pht_th)
    url = f"/api/school-years/{w.year_id}/print-data?level=secondary&draft=true"
    assert pht_th.get(url).status_code == 403
    assert w.pht.get(url).status_code == 200


def test_du_lieu_in_ca_truong_lop_gv(w: W) -> None:
    m = w.s.mini
    body = _generate(w.pht, w).json()
    w.pht.patch(
        f"/api/weekly-timetables/{body['weekly_id']}/entries/"
        f"{next(e['id'] for e in body['entries'] if e['subject_id'] == m.tin.id)}",
        json={"cancelled": True},
    )
    url = f"/api/school-years/{w.year_id}/print-data?week={WEEK}"
    # Chưa chốt: in TKB gốc; in thử bản nháp thì thấy tiết nghỉ
    data = w.pht.get(url).json()
    assert data["levels"] == ["primary", "secondary"] and data["draft"] is False
    assert len(data["entries"]) == 11
    assert all(e["change"] is None for e in data["entries"])
    assert [c["code"] for c in data["classes"]] == ["1A", "6A"]
    assert data["classes"][0]["homeroom_name"] == "Phạm Thị Hoa"
    assert data["week_dates"]["1"] == "2026-10-12" and data["week"]["label"] == "12/10 – 17/10/2026"
    draft = w.pht.get(f"{url}&level=secondary&draft=true").json()
    assert [e["change_label"] for e in draft["entries"] if e["change"]] == ["Nghỉ"]
    assert "bản nháp" in draft["week"]["sources"][0]["label"]
