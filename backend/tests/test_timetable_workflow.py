"""Sửa bản nháp và quy trình duyệt TKB gốc: đổi ô kèm cảnh báo đỏ/vàng, khóa ô, chuyển trạng thái
Nháp → Chờ duyệt → Đã ban hành → Hết hiệu lực, chặn khi còn vi phạm bắt buộc, không sửa được bản
đã ban hành, góp ý của Tổ trưởng, thông báo trong app, phân quyền PHT / Tổ trưởng / HT."""

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.timetable import BaseTimetable
from tests.test_solver_runs import Setup, _add, _run, as_user, setup  # noqa: F401


@dataclass
class Draft:
    s: Setup
    group_id: int
    rules: dict[str, int]
    pht: TestClient


def _editor(client: TestClient, group_id: int) -> dict:
    response = client.get(f"/api/timetable-groups/{group_id}/editor")
    assert response.status_code == 200, response.text
    return response.json()


def _violated(check: dict, rule_id: int) -> int:
    return next(r for r in check["report"] if r["constraint_id"] == rule_id)["violated"]


def _thcs_periods(s: Setup) -> list[int]:
    return sorted(
        (pid for pid, p in s.periods.items() if p["level"] == "secondary"),
        key=lambda pid: s.periods[pid]["start"],
    )


def _free(s: Setup, editor: dict, class_id: int, day: int) -> int:
    used = {(e["day"], e["period_id"]) for e in editor["entries"] if e["class_id"] == class_id}
    return next(pid for pid in _thcs_periods(s) if (day, pid) not in used)


def _entry(editor: dict, class_id: int, subject_id: int) -> dict:
    return next(
        e
        for e in editor["entries"]
        if e["class_id"] == class_id and e["subject_id"] == subject_id and not e["is_locked"]
    )


def _move(client: TestClient, group_id: int, entry: dict, day: int, period_id: int):
    return client.post(
        f"/api/timetable-groups/{group_id}/moves",
        json={"entry_id": entry["id"], "day": day, "period_id": period_id},
    )


def _notes(client: TestClient) -> list[dict]:
    return client.get("/api/notifications").json()["items"]


@pytest.fixture
def draft(setup: Setup, as_user, db: Session) -> Draft:  # noqa: F811
    """Bản nháp THCS do PHT THCS tạo từ bộ xếp. Thêm: THCS không học thứ 7 (bắt buộc) và
    GV21 tránh thứ 6 (ưu tiên cao)."""
    m = setup.mini
    admin = as_user(m.admin)
    rules = {
        "thcs_t7": _add(
            admin,
            setup.set_id,
            {
                "type_code": "forbid_slots",
                "scope": {"levels": ["secondary"]},
                "time": {"days": [6]},
                "strength": "required",
            },
        ),
        "gv21_t6": _add(
            admin,
            setup.set_id,
            {
                "type_code": "forbid_slots",
                "scope": {"teacher_ids": [m.gv21.id]},
                "time": {"days": [5]},
                "strength": "high",
            },
        ),
    }
    pht = as_user(m.pht_thcs)
    run = _run(pht, db, setup, levels=["secondary"])
    assert run["status"] == "succeeded", run
    created = pht.post(f"/api/solver-runs/{run['id']}/variants/1/draft")
    assert created.status_code == 201, created.text
    return Draft(setup, created.json()["group_id"], rules, pht)


def _approve_body(editor: dict, code: str, day: str = "2026-09-14") -> dict:
    return {
        "items": [
            {"timetable_id": t["id"], "code": code, "effective_from": day}
            for t in editor["timetables"]
        ]
    }


# ---------- Sửa bản nháp ----------


def test_ban_nhap_duoc_cham_theo_bo_dieu_kien(draft: Draft) -> None:
    editor = _editor(draft.pht, draft.group_id)
    assert editor["status"] == "draft" and editor["status_label"] == "Nháp"
    assert editor["levels"] == ["secondary"]
    assert editor["constraint_set_id"] == draft.s.set_id
    check = editor["check"]
    assert check["hard_ok"] is True and check["hard_violations"] == 0
    assert _violated(check, draft.rules["gv21_t6"]) == 0
    assert editor["can"]["edit"] and editor["can"]["submit"] and not editor["can"]["approve"]
    assert [h["action"] for h in editor["history"]] == ["create"]


def test_doi_o_bao_do_vang_ngay_va_hoan_tac(draft: Draft) -> None:
    m = draft.s.mini
    editor = _editor(draft.pht, draft.group_id)
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    old = (toan["day"], toan["period_id"])

    # Kéo tiết Toán của GV21 sang thứ 6: vi phạm ưu tiên (vàng), không vi phạm bắt buộc
    friday = _free(draft.s, editor, m.class_6a.id, 5)
    moved = _move(draft.pht, draft.group_id, toan, 5, friday)
    assert moved.status_code == 200, moved.text
    body = moved.json()
    assert body["swapped"] is False
    assert body["moved_to"] == {"class_id": m.class_6a.id, "day": 5, "period_id": friday}
    assert body["check"]["hard_ok"] is True
    assert _violated(body["check"], draft.rules["gv21_t6"]) == 1
    soft = next(r for r in body["check"]["report"] if r["constraint_id"] == draft.rules["gv21_t6"])
    assert soft["strength"] == "high"
    assert soft["violations"][0]["cells"] == [
        {"class_id": m.class_6a.id, "day": 5, "period_id": friday}
    ]

    # Hoàn tác bằng lệnh `undo` trả về
    undo = body["undo"]
    back = draft.pht.post(f"/api/timetable-groups/{draft.group_id}/moves", json=undo)
    assert back.status_code == 200
    assert _violated(back.json()["check"], draft.rules["gv21_t6"]) == 0
    again = next(e for e in back.json()["entries"] if e["id"] == toan["id"])
    assert (again["day"], again["period_id"]) == old

    # Kéo sang thứ 7: vi phạm bắt buộc (đỏ)
    saturday = _free(draft.s, _editor(draft.pht, draft.group_id), m.class_6a.id, 6)
    red = _move(draft.pht, draft.group_id, toan, 6, saturday).json()["check"]
    assert red["hard_ok"] is False and red["hard_violations"] == 1
    assert _violated(red, draft.rules["thcs_t7"]) == 1


def test_tha_vao_o_co_tiet_thi_doi_cho(draft: Draft) -> None:
    m = draft.s.mini
    editor = _editor(draft.pht, draft.group_id)
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    tin = _entry(editor, m.class_6a.id, m.tin.id)
    body = _move(draft.pht, draft.group_id, toan, tin["day"], tin["period_id"]).json()
    assert body["swapped"] is True
    cells = {(e["day"], e["period_id"]): e for e in body["entries"]}
    assert cells[(tin["day"], tin["period_id"])]["subject_id"] == m.toan.id
    assert cells[(tin["day"], tin["period_id"])]["teacher_id"] == m.gv21.id
    assert cells[(toan["day"], toan["period_id"])]["subject_id"] == m.tin.id
    assert cells[(toan["day"], toan["period_id"])]["room_id"] == m.room_tin.id
    assert body["check"]["hard_ok"] is True  # số tiết không đổi, phòng đi theo môn

    back = draft.pht.post(f"/api/timetable-groups/{draft.group_id}/moves", json=body["undo"])
    cells = {(e["day"], e["period_id"]): e for e in back.json()["entries"]}
    assert cells[(toan["day"], toan["period_id"])]["subject_id"] == m.toan.id
    assert cells[(tin["day"], tin["period_id"])]["subject_id"] == m.tin.id


def test_o_khoa_khong_doi_duoc_va_tiet_sai_cap(draft: Draft) -> None:
    m = draft.s.mini
    editor = _editor(draft.pht, draft.group_id)
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    tin = _entry(editor, m.class_6a.id, m.tin.id)
    locks = f"/api/timetable-groups/{draft.group_id}/locks"
    assert draft.pht.post(locks, json={"entry_ids": [tin["id"]], "locked": True}).status_code == 200

    moving_locked = _move(draft.pht, draft.group_id, tin, toan["day"], toan["period_id"])
    assert moving_locked.status_code == 409 and moving_locked.json()["code"] == "locked"
    onto_locked = _move(draft.pht, draft.group_id, toan, tin["day"], tin["period_id"])
    assert onto_locked.status_code == 409 and onto_locked.json()["code"] == "locked"

    th_period = next(pid for pid, p in draft.s.periods.items() if p["level"] == "primary")
    wrong = _move(draft.pht, draft.group_id, toan, 2, th_period)
    assert wrong.status_code == 400
    assert "khung tiết của lớp 6A" in wrong.json()["detail"]


def test_doi_o_ghi_nhat_ky(draft: Draft, db: Session) -> None:
    m = draft.s.mini
    editor = _editor(draft.pht, draft.group_id)
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    friday = _free(draft.s, editor, m.class_6a.id, 5)
    _move(draft.pht, draft.group_id, toan, 5, friday)
    log = db.scalar(
        select(AuditLog).where(AuditLog.action == "move", AuditLog.entity_id == str(draft.group_id))
    )
    assert log is not None and log.actor_user_id == m.pht_thcs.id
    assert log.before_data["cells"][0]["day"] == toan["day"]
    assert log.after_data["cells"][0] == {
        "class_id": m.class_6a.id,
        "day": 5,
        "period_id": friday,
        "subject_id": m.toan.id,
        "teacher_id": m.gv21.id,
        "room_id": toan["room_id"],
    }


# ---------- Quy trình duyệt: PHT → Tổ trưởng → HT ----------


def test_quy_trinh_day_du_pht_to_truong_ht(draft: Draft, as_user, db: Session) -> None:  # noqa: F811
    m = draft.s.mini
    gid = draft.group_id
    pht, to_truong, ht = draft.pht, as_user(m.u22), as_user(m.ht)

    # Chưa mời góp ý: Tổ trưởng và HT chưa thấy bản nháp
    assert to_truong.get(f"/api/timetable-groups/{gid}/editor").status_code == 404
    assert ht.get(f"/api/timetable-groups/{gid}/editor").status_code == 404
    reviews = f"/api/school-years/{m.year.id}/timetable-reviews"
    assert to_truong.get(reviews).json() == []

    # PHT mời Tổ trưởng góp ý -> Tổ trưởng (dạy THCS) nhận thông báo
    invited = pht.post(f"/api/timetable-groups/{gid}/request-review", json={"note": "Xem giúp"})
    assert invited.status_code == 200 and invited.json()["notified"] == 1
    note = _notes(to_truong)[0]
    assert note["title"] == "Mời góp ý bản nháp TKB THCS"
    assert note["link"] == f"/ban-nhap/{gid}" and note["read"] is False

    # Tổ trưởng xem, chỉ đọc, góp ý vào một ô
    view = _editor(to_truong, gid)
    assert view["can"] == {
        "edit": False,
        "submit": False,
        "request_review": False,
        "approve": False,
        "comment": True,
        "resolve": False,
        "copy_to_draft": False,
    }
    assert [g["group_id"] for g in to_truong.get(reviews).json()] == [gid]
    toan = _entry(view, m.class_6a.id, m.toan.id)
    assert _move(to_truong, gid, toan, 5, _free(draft.s, view, m.class_6a.id, 5)).status_code == 403
    assert to_truong.post(f"/api/timetable-groups/{gid}/submit", json={}).status_code == 403
    comment = to_truong.post(
        f"/api/timetable-groups/{gid}/comments",
        json={
            "body": "Toán 6A nên để tiết đầu",
            "class_id": m.class_6a.id,
            "day": toan["day"],
            "period_id": toan["period_id"],
        },
    )
    assert comment.status_code == 201, comment.text
    assert comment.json()["author_name"] == "Trần Thị Mai"
    assert _notes(pht)[0]["title"].startswith("Góp ý mới về TKB")

    # PHT đánh dấu đã xử lý; Tổ trưởng thì không được
    cid = comment.json()["id"]
    assert (
        to_truong.post(
            f"/api/timetable-comments/{cid}/resolve", json={"resolved": True}
        ).status_code
        == 403
    )
    resolved = pht.post(f"/api/timetable-comments/{cid}/resolve", json={"resolved": True})
    assert resolved.json()["resolved_by_name"] is not None

    # PHT trình duyệt -> Chờ duyệt; HT nhận thông báo; PHT không sửa được nữa
    submitted = pht.post(f"/api/timetable-groups/{gid}/submit", json={"note": "Kính trình"})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending"
    assert submitted.json()["can"]["edit"] is False
    assert _notes(ht)[0]["title"] == "TKB THCS chờ duyệt"
    blocked = _move(pht, gid, toan, 5, _free(draft.s, view, m.class_6a.id, 5))
    assert blocked.status_code == 409 and "chờ duyệt" in blocked.json()["detail"]

    # HT trả lại kèm lý do -> Nháp, PHT nhận thông báo kèm lý do
    assert ht.post(f"/api/timetable-groups/{gid}/return", json={"reason": " "}).status_code == 400
    returned = ht.post(
        f"/api/timetable-groups/{gid}/return", json={"reason": "GV21 xin tránh chiều thứ 2"}
    )
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == "draft"
    assert returned.json()["return_reason"] == "GV21 xin tránh chiều thứ 2"
    assert "GV21 xin tránh chiều thứ 2" in _notes(pht)[0]["body"]

    # Trình lại, HT duyệt và ban hành với số hiệu, ngày áp dụng
    pht.post(f"/api/timetable-groups/{gid}/submit", json={})
    pending = _editor(ht, gid)
    assert pending["can"]["approve"] is True
    assert pending["timetables"][0]["suggested_code"] == "01/TKB-THCS"
    approved = ht.post(
        f"/api/timetable-groups/{gid}/approve", json=_approve_body(pending, "01/TKB-THCS")
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "published" and body["status_label"] == "Đã ban hành"
    t = body["timetables"][0]
    assert t["code"] == "01/TKB-THCS" and t["effective_from"] == "2026-09-14"
    assert t["approved_by_name"] == m.ht.full_name and t["published_at"]
    assert [h["action"] for h in body["history"]] == [
        "create",
        "request_review",
        "submit",
        "return",
        "submit",
        "approve",
    ]
    assert body["history"][3]["reason"] == "GV21 xin tránh chiều thứ 2"

    # Người tạo nhận thông báo ban hành; GV có tiết (GV21) nhận thông báo TKB mới
    assert _notes(pht)[0]["title"] == "TKB THCS đã được ban hành"
    gv = _notes(as_user(m.u21))[0]
    assert gv["title"] == "Có TKB gốc mới (THCS)" and gv["link"] == "/tkb/cua-toi"

    # Nhật ký: trình, trả lại, ban hành
    actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.entity_type == "base_timetable",
                AuditLog.entity_id.in_([str(gid), str(t["id"])]),
            )
        )
    )
    assert {"request_review", "comment", "submit", "return", "publish"} <= actions


def test_ban_hanh_thi_tkb_cu_het_hieu_luc(draft: Draft, as_user, db: Session) -> None:  # noqa: F811
    m = draft.s.mini
    ht = as_user(m.ht)
    draft.pht.post(f"/api/timetable-groups/{draft.group_id}/submit", json={})
    first = _editor(ht, draft.group_id)
    ht.post(
        f"/api/timetable-groups/{draft.group_id}/approve", json=_approve_body(first, "01/TKB-THCS")
    )
    old_id = first["timetables"][0]["id"]

    # Tạo bản nháp sửa từ TKB đã ban hành; bản gốc giữ nguyên
    copied = draft.pht.post(
        f"/api/timetables/{old_id}/copy-to-draft",
        json={"constraint_set_id": draft.s.set_id, "effective_from": "2026-10-05"},
    )
    assert copied.status_code == 201, copied.text
    new_gid = copied.json()["group_id"]
    new = _editor(draft.pht, new_gid)
    assert new["status"] == "draft" and new["timetables"][0]["code"].startswith("NHAP-SUA-")
    assert len(new["entries"]) == len(first["entries"])
    assert not any(e["is_locked"] for e in new["entries"])
    assert new["history"][0]["reason"] == "Sửa từ TKB 01/TKB-THCS"

    draft.pht.post(f"/api/timetable-groups/{new_gid}/submit", json={})
    pending = _editor(ht, new_gid)
    assert pending["timetables"][0]["suggested_code"] == "02/TKB-THCS"
    taken = ht.post(
        f"/api/timetable-groups/{new_gid}/approve", json=_approve_body(pending, "01/TKB-THCS")
    )
    assert taken.status_code == 409 and taken.json()["code"] == "code_taken"
    outside = ht.post(
        f"/api/timetable-groups/{new_gid}/approve",
        json=_approve_body(pending, "02/TKB-THCS", "2030-01-01"),
    )
    assert outside.status_code == 400
    ok = ht.post(
        f"/api/timetable-groups/{new_gid}/approve",
        json=_approve_body(pending, "02/TKB-THCS", "2026-10-05"),
    )
    assert ok.status_code == 200, ok.text

    db.expire_all()
    old = db.get(BaseTimetable, old_id)
    assert old is not None and old.status == "expired" and old.expired_at is not None
    old_view = _editor(ht, draft.group_id)
    assert old_view["status_label"] == "Hết hiệu lực"
    assert old_view["history"][-1]["action"] == "expire"
    assert old_view["history"][-1]["reason"] == "Thay bằng TKB 02/TKB-THCS"
    published = db.scalars(
        select(BaseTimetable).where(
            BaseTimetable.school_year_id == m.year.id,
            BaseTimetable.school_level == "secondary",
            BaseTimetable.status == "published",
        )
    ).all()
    assert [t.code for t in published] == ["02/TKB-THCS"]


def test_khong_sua_duoc_tkb_da_ban_hanh(draft: Draft, as_user) -> None:  # noqa: F811
    m = draft.s.mini
    gid = draft.group_id
    ht = as_user(m.ht)
    draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={})
    ht.post(
        f"/api/timetable-groups/{gid}/approve", json=_approve_body(_editor(ht, gid), "01/TKB-THCS")
    )

    editor = _editor(draft.pht, gid)
    assert editor["can"]["edit"] is False and editor["can"]["copy_to_draft"] is True
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    moved = _move(draft.pht, gid, toan, 5, _free(draft.s, editor, m.class_6a.id, 5))
    assert moved.status_code == 409 and "bản nháp mới" in moved.json()["detail"]
    assert (
        draft.pht.post(
            f"/api/timetable-groups/{gid}/locks", json={"entry_ids": [toan["id"]], "locked": True}
        ).status_code
        == 409
    )
    assert draft.pht.delete(f"/api/timetable-groups/{gid}").status_code == 409
    assert (
        draft.pht.put(
            f"/api/timetable-groups/{gid}/constraint-set", json={"set_id": draft.s.set_id}
        ).status_code
        == 409
    )
    assert (
        draft.pht.post(f"/api/timetable-groups/{gid}/comments", json={"body": "Sửa"}).status_code
        == 409
    )
    assert draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={}).status_code == 409
    assert (
        ht.post(f"/api/timetable-groups/{gid}/return", json={"reason": "Sửa lại"}).status_code
        == 409
    )
    assert (
        ht.post(
            f"/api/timetable-groups/{gid}/approve", json=_approve_body(editor, "09/X")
        ).status_code
        == 409
    )
    # Các ô không đổi
    assert _editor(draft.pht, gid)["entries"] == editor["entries"]


def test_khong_trinh_duoc_khi_con_vi_pham_bat_buoc(draft: Draft) -> None:
    m = draft.s.mini
    editor = _editor(draft.pht, draft.group_id)
    toan = _entry(editor, m.class_6a.id, m.toan.id)
    saturday = _free(draft.s, editor, m.class_6a.id, 6)
    _move(draft.pht, draft.group_id, toan, 6, saturday)
    refused = draft.pht.post(f"/api/timetable-groups/{draft.group_id}/submit", json={})
    assert refused.status_code == 409 and refused.json()["code"] == "hard_violations"
    assert "1 vi phạm điều kiện bắt buộc" in refused.json()["detail"]
    assert _editor(draft.pht, draft.group_id)["status"] == "draft"


def test_khong_ban_hanh_duoc_khi_con_vi_pham_bat_buoc(draft: Draft, as_user) -> None:  # noqa: F811
    """Bản đã trình sạch, nhưng trong lúc chờ duyệt HT thêm điều kiện bắt buộc mà bản này vi
    phạm: không ban hành được, chỉ trả lại."""
    m = draft.s.mini
    gid = draft.group_id
    ht = as_user(m.ht)
    assert draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={}).status_code == 200
    _add(
        as_user(m.admin),
        draft.s.set_id,
        {
            "type_code": "forbid_slots",
            "scope": {"class_ids": [m.class_6a.id]},
            "time": {"days": [1, 2, 3, 4, 5]},
            "strength": "required",
        },
    )
    pending = _editor(ht, gid)
    assert pending["check"]["hard_ok"] is False
    refused = ht.post(
        f"/api/timetable-groups/{gid}/approve", json=_approve_body(pending, "01/TKB-THCS")
    )
    assert refused.status_code == 409 and refused.json()["code"] == "hard_violations"
    assert _editor(ht, gid)["status"] == "pending"


def test_chuyen_trang_thai_khong_hop_le(draft: Draft, as_user) -> None:  # noqa: F811
    m = draft.s.mini
    gid = draft.group_id
    ht = as_user(m.ht)
    editor = _editor(draft.pht, gid)
    # HT chưa thấy bản nháp chưa chia sẻ
    assert (
        ht.post(
            f"/api/timetable-groups/{gid}/approve", json=_approve_body(editor, "01/A")
        ).status_code
        == 404
    )
    draft.pht.post(f"/api/timetable-groups/{gid}/request-review", json={})
    # Bản nháp: chưa duyệt, chưa trả lại được
    assert (
        ht.post(
            f"/api/timetable-groups/{gid}/approve", json=_approve_body(editor, "01/A")
        ).status_code
        == 409
    )
    assert (
        ht.post(f"/api/timetable-groups/{gid}/return", json={"reason": "Chưa"}).status_code == 409
    )
    draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={})
    # Đang chờ duyệt: không trình lại, không mời góp ý
    assert draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={}).status_code == 409
    assert draft.pht.post(f"/api/timetable-groups/{gid}/request-review", json={}).status_code == 409
    # Thiếu cấp / trùng số hiệu
    assert ht.post(f"/api/timetable-groups/{gid}/approve", json={"items": []}).status_code == 422
    wrong = {"items": [{"timetable_id": 999999, "code": "01/A", "effective_from": "2026-09-14"}]}
    assert ht.post(f"/api/timetable-groups/{gid}/approve", json=wrong).status_code == 400


def test_phan_quyen_duyet(draft: Draft, as_user) -> None:  # noqa: F811
    m = draft.s.mini
    gid = draft.group_id
    draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={})
    editor = _editor(draft.pht, gid)

    # GV thường: không có quyền
    gv = as_user(m.u21)
    assert gv.get(f"/api/timetable-groups/{gid}/editor").status_code == 403
    assert gv.get(f"/api/school-years/{m.year.id}/timetable-reviews").status_code == 403
    # PHT cấp khác: không thấy
    assert as_user(m.pht_th).get(f"/api/timetable-groups/{gid}/editor").status_code == 404
    # PHT không duyệt; Quản trị (nhân viên IT) không duyệt
    for client in (draft.pht, as_user(m.admin)):
        assert (
            client.post(
                f"/api/timetable-groups/{gid}/approve", json=_approve_body(editor, "01/TKB-THCS")
            ).status_code
            == 403
        )
        assert (
            client.post(f"/api/timetable-groups/{gid}/return", json={"reason": "Không"}).status_code
            == 403
        )
    # Tổ trưởng dạy THCS thấy bản chờ duyệt (chỉ đọc); HT duyệt được
    assert _editor(as_user(m.u22), gid)["can"]["approve"] is False
    assert _editor(as_user(m.ht), gid)["can"]["approve"] is True


def test_tao_ban_nhap_sua_can_bo_dieu_kien_moi_trinh_duoc(draft: Draft, as_user) -> None:  # noqa: F811
    m = draft.s.mini
    ht = as_user(m.ht)
    draft.pht.post(f"/api/timetable-groups/{draft.group_id}/submit", json={})
    ht.post(
        f"/api/timetable-groups/{draft.group_id}/approve",
        json=_approve_body(_editor(ht, draft.group_id), "01/TKB-THCS"),
    )
    tid = _editor(ht, draft.group_id)["timetables"][0]["id"]
    # PHT cấp khác không tạo được bản nháp sửa
    assert (
        as_user(m.pht_th).post(f"/api/timetables/{tid}/copy-to-draft", json={}).status_code == 404
    )
    copied = draft.pht.post(f"/api/timetables/{tid}/copy-to-draft", json={})
    gid = copied.json()["group_id"]
    editor = _editor(draft.pht, gid)
    assert editor["check"] is None
    refused = draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={})
    assert refused.status_code == 409 and refused.json()["code"] == "no_constraint_set"
    chosen = draft.pht.put(
        f"/api/timetable-groups/{gid}/constraint-set", json={"set_id": draft.s.set_id}
    )
    assert chosen.status_code == 200 and chosen.json()["check"]["hard_ok"] is True
    assert draft.pht.post(f"/api/timetable-groups/{gid}/submit", json={}).status_code == 200


# ---------- Thông báo ----------


def test_thong_bao_doc_va_danh_dau(draft: Draft, as_user) -> None:  # noqa: F811
    m = draft.s.mini
    draft.pht.post(f"/api/timetable-groups/{draft.group_id}/request-review", json={})
    draft.pht.post(f"/api/timetable-groups/{draft.group_id}/submit", json={})
    ht = as_user(m.ht)
    listed = ht.get("/api/notifications").json()
    assert listed["unread"] == 1
    nid = listed["items"][0]["id"]
    # Người khác không đánh dấu được thông báo của HT
    other = as_user(m.u22)
    assert other.post("/api/notifications/read", json={"ids": [nid]}).json()["changed"] == 0
    assert ht.get("/api/notifications").json()["unread"] == 1
    done = ht.post("/api/notifications/read", json={"ids": [nid]}).json()
    assert done == {"changed": 1, "unread": 0}
    assert ht.get("/api/notifications").json()["items"][0]["read"] is True
    # Đánh dấu tất cả
    assert other.get("/api/notifications").json()["unread"] >= 1
    assert other.post("/api/notifications/read", json={}).json()["unread"] == 0


def test_duyet_lich_ban_bao_cho_gv(setup: Setup, as_user) -> None:  # noqa: F811
    m = setup.mini
    gv = as_user(m.u21)
    created = gv.post(
        f"/api/school-years/{m.year.id}/availability",
        json={
            "source": "fixed_duty",
            "recurrence": "weekly",
            "time": {"days": [4], "sessions": ["afternoon"]},
            "reason": "Việc riêng",
        },
    )
    assert created.status_code == 201, created.text
    pht = as_user(m.pht_thcs)
    pht.post(
        f"/api/availability/{created.json()['id']}/review",
        json={"decision": "reject", "note": "Trùng họp tổ"},
    )
    note = _notes(gv)[0]
    assert note["title"] == "Lịch bận của bạn bị từ chối"
    assert "Trùng họp tổ" in note["body"] and "Việc riêng" not in note["body"]
    assert note["link"] == "/lich-ban"
