"""Trang công khai cho học sinh/phụ huynh (không đăng nhập): xem TKB lớp qua link có mã khó đoán.

Chỉ trả TKB đã ban hành / TKB tuần đã chốt: môn, tên GV, phòng, nhãn thay đổi (đổi tiết, dạy
thay, nghỉ…). Không có số điện thoại, không có lý do vắng.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db
from app.core.errors import AppError, not_found
from app.models.catalog import ClassPublicLink, SchoolClass
from app.models.school_year import SchoolYear
from app.services.catalog import public_slug
from app.services.timetable_view import TimetableView, class_view

router = APIRouter(prefix="/public", tags=["Công khai"])


@router.get("/lop/{slug}", response_model=TimetableView)
def public_class_timetable(
    slug: str,
    response: Response,
    week: date | None = Query(None),
    db: Session = Depends(get_db),
) -> TimetableView:
    token = slug.rsplit("-", 1)[-1].lower()
    link = db.scalar(
        select(ClassPublicLink)
        .options(
            selectinload(ClassPublicLink.school_class).selectinload(SchoolClass.homeroom_teacher)
        )
        .where(ClassPublicLink.token == token)
    )
    if link is None:
        raise not_found("Không tìm thấy TKB. Hãy kiểm tra lại đường link hoặc mã QR.")
    if link.revoked_at is not None:
        raise AppError(
            410,
            "Link này không còn hiệu lực. Hãy hỏi giáo viên chủ nhiệm để lấy link mới.",
            "link_revoked",
        )
    school_class = link.school_class
    year = db.get(SchoolYear, school_class.school_year_id)
    assert year is not None
    view = class_view(db, year, school_class, week)
    view.public_path = f"/lop/{public_slug(school_class, link.token)}"
    # Trình duyệt luôn hỏi lại máy chủ để thấy TKB mới nhất (PWA vẫn giữ bản cũ khi mất mạng)
    response.headers["Cache-Control"] = "no-cache"
    return view
