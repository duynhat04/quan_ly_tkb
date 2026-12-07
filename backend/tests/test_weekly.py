"""TKB tuần (bước D): tạo từ TKB gốc + lịch bận đã duyệt + sự kiện, chỉ đổi tiết bị ảnh hưởng;
PHT sửa (đổi tiết, dạy thay, cho nghỉ, dạy bù), chốt và công bố (GV nhận chuông); trang xem TKB
lớp / GV hiện TKB tuần đã chốt; tự tạo lúc 8h sáng thứ Sáu."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.timetable import BaseTimetable, BaseTimetableEntry
from app.models.weekly import WeeklyTimetable
from app.models.workflow import Notification
from app.services import weekly as wk
from tests.test_solver_runs import Setup, as_user, setup  # noqa: F401

TODAY = date(2026, 10, 8)  # thứ Năm
WEEK = "2026-10-12"  # tuần sau: 12/10 – 17/10/2026
TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@dataclass
class W:
    s: Setup
    sec: list[int]  # tiết THCS theo giờ
    pri: list[int]  # tiết TH theo giờ
    thcs_id: int
    th_id: int
    pht: TestClient

    @property
    def year_id(self) -> int:
        return self.s.mini.year.id


def _base(db: Session, s: Setup, level: str, code: str, rows: list[tuple]) -> int:
    base = BaseTimetable(
        school_year_id=s.mini.year.id,
        school_level=level,
        code=code,
        effective_from=date(2026, 9, 7),
        status="published",
        published_at=datetime(2026, 9, 1, tzinfo=UTC),
        constraint_set_id=s.set_id,
    )
    db.add(base)
    db.flush()
    for class_id, day, period_id, subject_id, teacher_id, room_id in rows:
        db.add(
            BaseTimetableEntry(
                timetable_id=base.id,
                class_id=class_id,
                day_of_week=day,
                period_id=period_id,
                subject_id=subject_id,
                teacher_id=teacher_id,
                room_id=room_id,
            )
        )
    db.flush()
    return base.id


@pytest.fixture(name="w")
def w_fixture(setup: Setup, as_user, db: Session, monkeypatch) -> W:  # noqa: F811
    """TKB gốc đã ban hành từ 07/09: 6A học Toán (GV21) tiết 1 thứ 2–5, Tin (GV22) tiết 2 thứ 2–3,
    GDTC (GV34) tiết 2 thứ 4–5; 1A học TV, Toán (GV01) sáng thứ 2, GDTC (GV34) tiết 1 thứ 3.
    "Hôm nay" là thứ Năm 08/10/2026."""
    monkeypatch.setattr(wk, "today_local", lambda: TODAY)
    m = setup.mini
    by_start = sorted(setup.periods, key=lambda pid: setup.periods[pid]["start"])
    sec = [pid for pid in by_start if setup.periods[pid]["level"] == "secondary"]
    pri = [pid for pid in by_start if setup.periods[pid]["level"] == "primary"]
    room6, room1 = m.class_6a.default_room_id, m.class_1a.default_room_id
    c6 = m.class_6a.id
    thcs = _base(
        db,
        setup,
        "secondary",
        "01/TKB-THCS",
        [
            *[(c6, d, sec[0], m.toan.id, m.gv21.id, room6) for d in (1, 2, 3, 4)],
            (c6, 1, sec[1], m.tin.id, m.gv22.id, m.room_tin.id),
            (c6, 2, sec[1], m.tin.id, m.gv22.id, m.room_tin.id),
            (c6, 3, sec[1], m.gdtc.id, m.gv34.id, m.san.id),
            (c6, 4, sec[1], m.gdtc.id, m.gv34.id, m.san.id),
        ],
    )
    c1 = m.class_1a.id
    th = _base(
        db,
        setup,
        "primary",
        "01/TKB-TH",
        [
            (c1, 1, pri[0], m.tv.id, m.gv01.id, room1),
            (c1, 1, pri[1], m.toan.id, m.gv01.id, room1),
            (c1, 2, pri[0], m.gdtc.id, m.gv34.id, m.san.id),
        ],
    )
    return W(setup, sec, pri, thcs, th, as_user(m.pht_thcs))


def _absent(w: W, teacher_id: int, date_from: str, date_to: str, time: dict | None = None):
    response = w.pht.post(
        f"/api/school-years/{w.year_id}/availability",
        json={
            "teacher_id": teacher_id,
            "source": "official_trip",
            "recurrence": "dated",
            "date_from": date_from,
            "date_to": date_to,
            "time": time or {},
            "reason": "Đi tập huấn chuyên môn",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "approved"


def _generate(client: TestClient, w: W, level: str = "secondary", week: str = WEEK):
    return client.post(
        f"/api/school-years/{w.year_id}/weekly/generate",
        json={"school_level": level, "week_start": week},
    )


def _week(client: TestClient, w: W, level: str = "secondary", week: str = WEEK) -> dict:
    response = client.get(f"/api/school-years/{w.year_id}/weekly?level={level}&week={week}")
    assert response.status_code == 200, response.text
    return response.json()


def _cell(body: dict, class_id: int, day: int, period_id: int) -> dict | None:
    return next(
        (
            e
            for e in body["entries"]
            if (e["class_id"], e["day"], e["period_id"]) == (class_id, day, period_id)
            and not e["cancelled"]
        ),
        None,
    )


def _notes(client: TestClient) -> list[dict]:
    return client.get("/api/notifications").json()["items"]


# ---------- Tạo TKB tuần ----------


def test_chua_tao_thi_xem_truoc_tkb_goc(w: W) -> None:
    body = _week(w.pht, w)
    assert body["status"] == "none" and body["status_label"] == "Chưa tạo"
    assert body["week_label"] == "12/10 – 17/10/2026"
    assert body["bases"] == {str(d): "01/TKB-THCS" for d in range(1, 7)}
    assert len(body["entries"]) == 8 and all(e["id"] < 0 for e in body["entries"])
    assert body["can"] == {"generate": True, "edit": False, "publish": False}


def test_khong_ai_bao_ban_thi_giu_nguyen_tkb_goc(w: W, db: Session) -> None:
    created = _generate(w.pht, w)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "draft" and body["status_label"] == "Nháp"
    assert body["generation"]["moved"] == 0 and body["generation"]["needs_substitute"] == 0
    assert body["changes"] == []
    assert {e["change"] for e in body["entries"]} == {"none"}
    assert body["check"]["hard_ok"] is True
    assert body["can"] == {"generate": True, "edit": True, "publish": True}
    log = db.scalar(
        select(AuditLog).where(
            AuditLog.entity_type == "weekly_timetable", AuditLog.action == "generate"
        )
    )
    assert log is not None and log.after_data["week_start"] == WEEK


def test_gv_ban_mot_buoi_chi_doi_tiet_bi_anh_huong(w: W) -> None:
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-13", "2026-10-13", {"sessions": ["morning"]})
    body = _generate(w.pht, w).json()
    assert body["generation"]["moved"] == 1 and body["generation"]["needs_substitute"] == 0
    # GV21 không còn tiết nào sáng thứ Ba
    assert not [e for e in body["entries"] if e["teacher_id"] == m.gv21.id and e["day"] == 2]
    changed = [e for e in body["entries"] if e["change"] != "none"]
    assert len(changed) == 2  # tiết Toán và tiết bị đổi chỗ với nó, các tiết khác giữ nguyên
    assert {e["change"] for e in changed} == {"moved"}
    toan = next(e for e in changed if e["subject_id"] == m.toan.id)
    assert (toan["from_day"], toan["from_period_id"]) == (2, w.sec[0])
    assert body["check"]["hard_ok"] is True
    assert len(body["changes"]) == 2
    assert all(c["label"] == "Đổi tiết" for c in body["changes"])


def test_gv_ban_ca_tuan_thi_can_day_thay(w: W) -> None:
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-12", "2026-10-17")
    body = _generate(w.pht, w).json()
    assert body["generation"]["needs_substitute"] == 4
    toan = [e for e in body["entries"] if e["subject_id"] == m.toan.id]
    assert len(toan) == 4
    assert all(e["teacher_id"] is None and e["original_teacher_id"] == m.gv21.id for e in toan)
    assert {e["change_label"] for e in toan} == {"Cần dạy thay"}


def test_su_kien_cho_lop_nghi_trong_gio_su_kien(w: W) -> None:
    m = w.s.mini
    event = w.pht.post(
        f"/api/school-years/{w.year_id}/events",
        json={
            "title": "Hội khỏe Phù Đổng",
            "date_from": "2026-10-14",
            "date_to": "2026-10-14",
            "time": {"sessions": ["morning"]},
            "scope": {"grades": [6]},
        },
    )
    assert event.status_code == 201, event.text
    body = _generate(w.pht, w).json()
    assert body["generation"]["cancelled"] == 2
    cancelled = [e for e in body["entries"] if e["cancelled"]]
    assert {(e["day"], e["subject_id"]) for e in cancelled} == {(3, m.toan.id), (3, m.gdtc.id)}
    assert all(e["note"] == "Sự kiện: Hội khỏe Phù Đổng" for e in cancelled)


def test_tuan_da_qua_va_quyen_tao(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    past = _generate(w.pht, w, week="2026-09-28")
    assert past.status_code == 400 and "đã qua" in past.json()["detail"]
    assert _generate(as_user(m.pht_th), w).status_code == 403  # PHT cấp khác
    ht = as_user(m.ht)
    assert _generate(ht, w).status_code == 403  # HT chỉ xem
    assert _week(ht, w)["can"]["generate"] is False
    gv = as_user(m.u21)
    assert gv.get(f"/api/school-years/{w.year_id}/weekly?level=secondary").status_code == 403


# ---------- PHT sửa, chốt ----------


def test_pht_doi_tiet_day_thay_cho_nghi_va_day_bu(w: W, db: Session) -> None:
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-12", "2026-10-17")
    body = _generate(w.pht, w).json()
    weekly_id = body["weekly_id"]
    url = f"/api/weekly-timetables/{weekly_id}"
    toan = _cell(body, m.class_6a.id, 1, w.sec[0])
    assert toan["change"] == "needs_substitute"

    # Dạy thay: phân công GV23
    sub = w.pht.patch(f"{url}/entries/{toan['id']}", json={"teacher_id": m.gv23.id})
    assert sub.status_code == 200, sub.text
    after = _cell(sub.json(), m.class_6a.id, 1, w.sec[0])
    assert after["change"] == "substitute" and after["teacher_id"] == m.gv23.id
    assert after["original_teacher_id"] == m.gv21.id

    # Cho nghỉ rồi bỏ nghỉ
    tin = _cell(body, m.class_6a.id, 1, w.sec[1])
    off = w.pht.patch(f"{url}/entries/{tin['id']}", json={"cancelled": True, "note": "Họp"})
    cancelled = next(e for e in off.json()["entries"] if e["id"] == tin["id"])
    assert cancelled["cancelled"] and cancelled["change"] == "cancelled"
    on = w.pht.patch(f"{url}/entries/{tin['id']}", json={"cancelled": False})
    assert next(e for e in on.json()["entries"] if e["id"] == tin["id"])["change"] == "none"

    # Dạy bù vào ô trống thứ Sáu tiết 3; ô đã có tiết thì không thêm được
    makeup = {
        "class_id": m.class_6a.id,
        "day": 5,
        "period_id": w.sec[2],
        "subject_id": m.tin.id,
        "teacher_id": m.gv22.id,
        "room_id": m.room_tin.id,
    }
    added = w.pht.post(f"{url}/entries", json=makeup)
    assert added.status_code == 201, added.text
    extra = _cell(added.json(), m.class_6a.id, 5, w.sec[2])
    assert extra["change"] == "makeup" and extra["note"] == "Dạy bù"
    again = w.pht.post(f"{url}/entries", json=makeup)
    assert again.status_code == 409 and again.json()["code"] == "occupied"

    # Chỉ xóa được tiết dạy bù; tiết của TKB gốc thì dùng "Cho nghỉ"
    assert w.pht.delete(f"{url}/entries/{tin['id']}").status_code == 409
    assert w.pht.delete(f"{url}/entries/{extra['id']}").status_code == 200

    # Kéo tiết sang ô có tiết: hai tiết đổi chỗ
    gdtc = _cell(body, m.class_6a.id, 3, w.sec[1])
    moved = w.pht.post(
        f"{url}/moves", json={"entry_id": gdtc["id"], "day": 1, "period_id": w.sec[1]}
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["swapped"] is True
    week = moved.json()["weekly"]
    assert _cell(week, m.class_6a.id, 1, w.sec[1])["subject_id"] == m.gdtc.id
    assert _cell(week, m.class_6a.id, 3, w.sec[1])["subject_id"] == m.tin.id

    actions = {
        a.action
        for a in db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "weekly_timetable", AuditLog.entity_id == str(weekly_id)
            )
        )
    }
    assert {"generate", "update", "create", "delete", "move"} <= actions

    # TKB gốc không bị đụng tới
    base_rows = db.scalars(
        select(BaseTimetableEntry).where(BaseTimetableEntry.timetable_id == w.thcs_id)
    ).all()
    assert all(r.teacher_id != m.gv23.id for r in base_rows)
    assert len(base_rows) == 8


def test_chot_thi_gv_nhan_chuong_va_xem_duoc_tkb_tuan(w: W, as_user, db: Session) -> None:  # noqa: F811
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-13", "2026-10-13", {"sessions": ["morning"]})
    body = _generate(w.pht, w).json()
    gv21 = as_user(m.u21)

    # Chưa chốt: GV vẫn thấy TKB gốc
    mine = gv21.get(f"/api/timetable/me?week={WEEK}").json()
    assert {e["day"] for e in mine["entries"]} == {1, 2, 3, 4}
    assert "TKB gốc" in mine["week"]["sources"][0]["label"]

    published = w.pht.post(f"/api/weekly-timetables/{body['weekly_id']}/publish")
    assert published.status_code == 200, published.text
    assert published.json()["notified"] == 2  # GV21, GV22 có tài khoản
    assert published.json()["weekly"]["status_label"] == "Đã chốt"
    note = next(n for n in _notes(gv21) if n["kind"] == "weekly_published")
    assert note["title"] == "TKB tuần 12/10 – 17/10/2026 (THCS) đã chốt"
    assert "1 tiết thay đổi" in note["body"]
    assert note["link"] == f"/tkb/cua-toi?tuan={WEEK}"

    # Đã chốt: GV và trang lớp thấy TKB tuần, có nhãn thay đổi
    mine = gv21.get(f"/api/timetable/me?week={WEEK}").json()
    assert 2 not in {e["day"] for e in mine["entries"]}
    assert "đã chốt" in mine["week"]["sources"][0]["label"]
    moved = next(e for e in mine["entries"] if e["change"] == "moved")
    assert moved["change_label"] == "Đổi tiết"
    assert moved["change_note"] == "Đổi từ thứ Ba tiết 1 sáng"
    view = w.pht.get(f"/api/timetable/classes/{m.class_6a.id}?week={WEEK}").json()
    assert len([e for e in view["entries"] if e["change"] == "moved"]) == 2
    # Tuần khác vẫn là TKB gốc
    other = w.pht.get(f"/api/timetable/classes/{m.class_6a.id}?week=2026-10-19").json()
    assert all(e["change"] is None for e in other["entries"])

    # Đã chốt thì không tạo lại được; sửa thì GV liên quan nhận chuông "có thay đổi"
    again = _generate(w.pht, w)
    assert again.status_code == 409 and again.json()["code"] == "weekly_published"
    gdtc = _cell(published.json()["weekly"], m.class_6a.id, 3, w.sec[1])
    off = w.pht.patch(
        f"/api/weekly-timetables/{body['weekly_id']}/entries/{gdtc['id']}", json={"cancelled": True}
    )
    assert off.status_code == 200
    assert off.json()["changed_after_publish_at"] is not None
    assert not [n for n in _notes(gv21) if n["kind"] == "weekly_changed"]  # GV21 không liên quan
    weekly = db.get(WeeklyTimetable, body["weekly_id"])
    assert weekly is not None and weekly.status == "published"


def test_tkb_tuan_cua_gv_ghi_vang_khi_co_nguoi_day_thay(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-12", "2026-10-17")
    body = _generate(w.pht, w).json()
    toan = _cell(body, m.class_6a.id, 1, w.sec[0])
    w.pht.patch(
        f"/api/weekly-timetables/{body['weekly_id']}/entries/{toan['id']}",
        json={"teacher_id": m.gv23.id},
    )
    w.pht.post(f"/api/weekly-timetables/{body['weekly_id']}/publish")
    mine = as_user(m.u21).get(f"/api/timetable/me?week={WEEK}").json()
    assert len(mine["entries"]) == 4 and {e["change"] for e in mine["entries"]} == {"away"}
    monday = next(e for e in mine["entries"] if e["day"] == 1)
    assert monday["change_label"] == "Vắng" and monday["change_note"] == "Đỗ Văn Hùng dạy thay"
    others = [e["change_note"] for e in mine["entries"] if e["day"] != 1]
    assert set(others) == {"Đang phân công dạy thay"}


def test_ly_do_vang_khong_lo_tren_tkb_tuan(w: W, as_user) -> None:  # noqa: F811
    m = w.s.mini
    _absent(w, m.gv21.id, "2026-10-12", "2026-10-17")
    body = _generate(w.pht, w).json()
    w.pht.post(f"/api/weekly-timetables/{body['weekly_id']}/publish")
    for client in (as_user(m.u22), w.pht):
        text = client.get(f"/api/timetable/classes/{m.class_6a.id}?week={WEEK}").text
        assert "tập huấn" not in text
    assert "tập huấn" not in _week(w.pht, w).__repr__()


# ---------- Tự tạo 8h sáng thứ Sáu ----------


def test_tu_tao_luc_8h_sang_thu_sau(w: W, db: Session, as_user) -> None:  # noqa: F811
    early = datetime(2026, 10, 9, 7, 59, tzinfo=TZ)
    assert wk.auto_generate_due(db, early) == []
    due = datetime(2026, 10, 9, 8, 0, tzinfo=TZ)
    created = wk.auto_generate_due(db, due)
    assert sorted(x.school_level for x in created) == ["primary", "secondary"]
    assert all(x.week_start == date(2026, 10, 12) and x.generated_by is None for x in created)
    assert wk.auto_generate_due(db, due) == []  # đã có thì không tạo lại
    note = next(n for n in _notes(w.pht) if n["kind"] == "weekly_generated")
    assert note["title"] == "TKB tuần 12/10 – 17/10/2026 (THCS) đã được tạo tự động"
    assert note["link"] == f"/tkb-tuan?cap=secondary&tuan={WEEK}"
    body = _week(w.pht, w)
    assert body["generated_by_name"] == "Hệ thống tự tạo"
    # PHT TH chỉ nhận thông báo của cấp TH
    th_notes = [n for n in _notes(as_user(w.s.mini.pht_th)) if n["kind"] == "weekly_generated"]
    assert [n["title"] for n in th_notes] == [
        "TKB tuần 12/10 – 17/10/2026 (TH) đã được tạo tự động"
    ]


def test_tu_tao_tat_duoc_bang_cau_hinh(w: W, db: Session, monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "weekly_auto_enabled", False)
    assert wk.auto_generate_due(db, datetime(2026, 10, 10, 9, 0, tzinfo=TZ)) == []
    assert db.scalar(select(Notification).where(Notification.kind == "weekly_generated")) is None
