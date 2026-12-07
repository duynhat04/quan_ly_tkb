"""GV đề nghị đổi giờ cho một tuần: chỉ chuyển tiết của mình, chặn khi sinh vi phạm bắt buộc,
gửi thẳng PHT (GV bị đổi tiết chỉ nhận chuông), PHT duyệt / trả lại kèm lý do; đã duyệt thì áp
vào TKB tuần (ngay nếu đã tạo, không thì khi tạo)."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.timetable import BaseTimetableEntry
from tests.test_solver_runs import _add, as_user, setup  # noqa: F401
from tests.test_weekly import WEEK, W, _cell, _generate, _notes, _week, w_fixture  # noqa: F401


def _create(client: TestClient, w: W, week: str = WEEK):
    return client.post(f"/api/school-years/{w.year_id}/swap-requests", json={"week_start": week})


def _op(client: TestClient, req_id: int, class_id: int, src: tuple, dst: tuple):
    return client.post(
        f"/api/swap-requests/{req_id}/ops",
        json={
            "class_id": class_id,
            "day": src[0],
            "period_id": src[1],
            "to_day": dst[0],
            "to_period_id": dst[1],
        },
    )


def _submitted(w: W, gv: TestClient) -> dict:
    """GV21 đổi tiết Toán thứ Hai tiết 1 với tiết Tin (GV22) thứ Hai tiết 2, rồi gửi."""
    m = w.s.mini
    req = _create(gv, w).json()
    moved = _op(gv, req["id"], m.class_6a.id, (1, w.sec[0]), (1, w.sec[1]))
    assert moved.status_code == 200, moved.text
    sent = gv.post(
        f"/api/swap-requests/{req['id']}/submit", json={"note": "Đã trao đổi với cô Mai"}
    )
    assert sent.status_code == 200, sent.text
    return sent.json()


def test_gv_tao_doi_tiet_cua_minh_va_hoan_tac(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    gv = as_user(m.u21)
    created = _create(gv, w)
    assert created.status_code == 201, created.text
    req = created.json()
    assert req["status"] == "draft" and req["school_level"] == "secondary"
    assert req["weekly_status_label"] == "Chưa tạo TKB tuần"
    assert req["can"] == {"edit": True, "submit": False, "delete": True, "review": False}
    assert len(req["entries"]) == 8

    # Mỗi GV một đề nghị mở cho một tuần
    dup = _create(gv, w)
    assert dup.status_code == 409 and dup.json()["code"] == f"exists:{req['id']}"

    # Không chuyển được tiết của GV khác
    other = _op(gv, req["id"], m.class_6a.id, (1, w.sec[1]), (1, w.sec[2]))
    assert other.status_code == 403

    # Kéo tiết Toán vào ô Tin của GV22: hai tiết đổi chỗ, GV22 là người liên quan
    moved = _op(gv, req["id"], m.class_6a.id, (1, w.sec[0]), (1, w.sec[1]))
    assert moved.status_code == 200, moved.text
    body = moved.json()["request"]
    assert body["ops"][0]["text"].startswith("6A Toán")
    assert body["partners"] == ["Trần Thị Mai"]
    assert body["can"]["submit"] is True and body["new_hard"] == []
    assert sum(1 for e in body["entries"] if e["by_request"]) == 2

    undo = gv.post(f"/api/swap-requests/{req['id']}/undo")
    assert undo.status_code == 200 and undo.json()["ops"] == []
    assert gv.post(f"/api/swap-requests/{req['id']}/submit", json={}).status_code == 400

    # Ngày đã qua (tuần này) thì không đổi được
    past = _create(gv, w, week="2026-10-05").json()
    late = _op(gv, past["id"], m.class_6a.id, (1, w.sec[0]), (5, w.sec[2]))
    assert late.status_code == 400 and "đã qua" in late.json()["detail"]


def test_khong_gui_duoc_khi_sinh_vi_pham_bat_buoc(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    _add(
        as_user(m.admin),
        w.s.set_id,
        {
            "type_code": "forbid_slots",
            "scope": {"levels": ["secondary"]},
            "time": {"days": [6]},
            "strength": "required",
        },
    )
    gv = as_user(m.u21)
    req = _create(gv, w).json()
    body = _op(gv, req["id"], m.class_6a.id, (1, w.sec[0]), (6, w.sec[0])).json()["request"]
    assert len(body["new_hard"]) == 1 and body["can"]["submit"] is False
    sent = gv.post(f"/api/swap-requests/{req['id']}/submit", json={})
    assert sent.status_code == 409 and sent.json()["code"] == "hard_violations"


def test_gui_pht_va_gv_lien_quan_nhan_chuong(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    gv = as_user(m.u21)
    req = _submitted(w, gv)
    assert req["status"] == "submitted" and req["status_label"] == "Chờ PHT duyệt"
    assert req["note"] == "Đã trao đổi với cô Mai"
    assert req["can"]["edit"] is False
    pht_note = next(n for n in _notes(w.pht) if n["kind"] == "swap_submitted")
    assert pht_note["title"].startswith("Lê Văn Nam đề nghị đổi giờ tuần 12/10 – 17/10/2026")
    assert pht_note["link"] == f"/doi-gio/{req['id']}"
    partner = as_user(m.u22)
    assert any(n["kind"] == "swap_partner" for n in _notes(partner))
    # GV liên quan xem được (chỉ đọc); GV khác thì không
    seen = partner.get(f"/api/swap-requests/{req['id']}").json()
    assert seen["can"] == {"edit": False, "submit": False, "delete": False, "review": False}
    assert as_user(m.u01).get(f"/api/swap-requests/{req['id']}").status_code == 403
    # Đã gửi thì không sửa, không xóa
    assert _op(gv, req["id"], m.class_6a.id, (2, w.sec[0]), (2, w.sec[2])).status_code == 409
    assert gv.delete(f"/api/swap-requests/{req['id']}").status_code == 409
    # PHT thấy trong danh sách chờ duyệt của tuần
    listing = w.pht.get(f"/api/school-years/{w.year_id}/swap-requests?scope=review").json()
    assert [r["id"] for r in listing] == [req["id"]]
    assert _week(w.pht, w)["swap_requests"][0]["id"] == req["id"]


def test_tra_lai_kem_ly_do_roi_gui_lai(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    gv = as_user(m.u21)
    req = _submitted(w, gv)
    url = f"/api/swap-requests/{req['id']}"
    assert as_user(m.pht_th).post(f"{url}/return", json={"reason": "Không"}).status_code == 403
    assert as_user(m.ht).post(f"{url}/approve").status_code == 403  # HT chỉ xem
    assert w.pht.post(f"{url}/return", json={"reason": "  "}).status_code == 400
    returned = w.pht.post(f"{url}/return", json={"reason": "Thứ Hai cô Mai đi họp"})
    assert returned.status_code == 200
    assert returned.json()["status_label"] == "Bị trả lại"
    note = next(n for n in _notes(gv) if n["kind"] == "swap_returned")
    assert note["body"] == "Lý do: Thứ Hai cô Mai đi họp"
    # Sửa lại (về nháp) rồi gửi lại
    body = _op(gv, req["id"], m.class_6a.id, (1, w.sec[1]), (1, w.sec[0])).json()["request"]
    assert body["status"] == "draft" and body["return_reason"] == "Thứ Hai cô Mai đi họp"
    assert gv.post(f"{url}/submit", json={}).status_code == 200


def test_duyet_truoc_khi_tao_thi_ap_khi_tao_tkb_tuan(w: W, as_user, db: Session) -> None:  # noqa: F811
    m = w.s.mini
    req = _submitted(w, as_user(m.u21))
    approved = w.pht.post(f"/api/swap-requests/{req['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["applied"] is False
    assert approved.json()["request"]["status_label"] == "Đã duyệt"

    body = _generate(w.pht, w).json()
    assert body["generation"]["swap_requests"] == [req["id"]]
    toan = _cell(body, m.class_6a.id, 1, w.sec[1])
    assert toan["subject_id"] == m.toan.id and toan["source"] == "swap_request"
    assert _cell(body, m.class_6a.id, 1, w.sec[0])["subject_id"] == m.tin.id
    # Tạo lại bản nháp vẫn giữ đề nghị đã duyệt
    again = _generate(w.pht, w).json()
    assert _cell(again, m.class_6a.id, 1, w.sec[1])["subject_id"] == m.toan.id
    # TKB gốc không đổi
    base = db.scalar(
        select(BaseTimetableEntry).where(
            BaseTimetableEntry.timetable_id == w.thcs_id,
            BaseTimetableEntry.day_of_week == 1,
            BaseTimetableEntry.period_id == w.sec[0],
        )
    )
    assert base is not None and base.subject_id == m.toan.id
    actions = {
        a.action
        for a in db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "swap_request", AuditLog.entity_id == str(req["id"])
            )
        )
    }
    assert {"create", "move", "submit", "approve"} <= actions


def test_duyet_khi_da_chot_thi_ap_ngay_va_bao_dung_nguoi(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    body = _generate(w.pht, w).json()
    w.pht.post(f"/api/weekly-timetables/{body['weekly_id']}/publish")
    gv21, gv22, gv01 = as_user(m.u21), as_user(m.u22), as_user(m.u01)
    req = _submitted(w, gv21)
    approved = w.pht.post(f"/api/swap-requests/{req['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["applied"] is True
    after = _week(w.pht, w)
    assert after["changed_after_publish_at"] is not None
    assert _cell(after, m.class_6a.id, 1, w.sec[1])["subject_id"] == m.toan.id
    assert any(n["kind"] == "weekly_changed" for n in _notes(gv22))
    assert any(n["kind"] == "swap_approved" for n in _notes(gv21))
    # GV01 (chỉ dạy 1A) không liên quan: không nhận chuông
    assert not [n for n in _notes(gv01) if n["kind"] in ("weekly_changed", "swap_approved")]
    # GV thấy ngay trên TKB của mình
    mine = gv21.get(f"/api/timetable/me?week={WEEK}").json()
    assert any(e["change"] == "moved" and e["day"] == 1 for e in mine["entries"])


def test_tai_khoan_khong_gan_gv_khong_tao_duoc(w: W, as_user) -> None:  # noqa: F811
    response = _create(as_user(w.s.mini.pht_thcs), w)
    assert response.status_code == 403  # PHT không có quyền đề nghị đổi giờ của GV
