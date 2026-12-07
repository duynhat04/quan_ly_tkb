"""Tra cứu TKB cho người đăng nhập: TKB của tôi, theo lớp, theo GV, theo phòng.

Xem theo tuần (?week=ngày bất kỳ trong tuần, mặc định tuần hiện tại): TKB tuần đã chốt nếu có,
không thì TKB gốc áp dụng cho từng ngày.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, get_school_year, require
from app.core.errors import AppError, bad_request, not_found
from app.core.permissions import Perm, Principal
from app.models.catalog import Room, SchoolClass, Teacher
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable
from app.services.catalog import active_link, public_slug
from app.services.timetable_view import TimetableView, class_view, room_view, teacher_view

router = APIRouter(tags=["Tra cứu TKB"])

CanView = Depends(require(Perm.TIMETABLE_VIEW))
Week = Query(None, description="Ngày bất kỳ trong tuần muốn xem (mặc định tuần hiện tại)")


def _year(principal: Principal, db: Session, school_year_id: int | None) -> SchoolYear:
    if school_year_id is not None:
        year = db.get(SchoolYear, school_year_id)
        if year is None:
            raise not_found("Không tìm thấy năm học.")
        return year
    if principal.school_year is None:
        raise bad_request("Chưa có năm học hiện hành.")
    return principal.school_year


@router.get("/timetable/me", response_model=TimetableView)
def my_timetable(
    week: date | None = Week, principal: Principal = CanView, db: Session = Depends(get_db)
) -> TimetableView:
    if principal.teacher is None or principal.school_year is None:
        raise AppError(
            404,
            "Tài khoản chưa gắn với giáo viên nào trong năm học hiện hành.",
            "no_teacher",
        )
    return teacher_view(db, principal.school_year, principal.teacher, week)


@router.get("/timetable/classes/{class_id}", response_model=TimetableView)
def class_timetable(
    class_id: int,
    week: date | None = Week,
    principal: Principal = CanView,
    db: Session = Depends(get_db),
) -> TimetableView:
    school_class = db.scalar(
        select(SchoolClass)
        .options(selectinload(SchoolClass.homeroom_teacher))
        .where(SchoolClass.id == class_id)
    )
    if school_class is None:
        raise not_found("Không tìm thấy lớp.")
    year = db.get(SchoolYear, school_class.school_year_id)
    assert year is not None
    view = class_view(db, year, school_class, week)
    # Link công khai: người quản lý link và GVCN của lớp (để gửi phụ huynh)
    if principal.has(Perm.CLASS_LINKS_VIEW) or class_id in principal.homeroom_class_ids:
        link = active_link(db, class_id)
        if link is not None:
            view.public_path = f"/lop/{public_slug(school_class, link.token)}"
    return view


@router.get("/timetable/teachers/{teacher_id}", response_model=TimetableView)
def teacher_timetable(
    teacher_id: int,
    week: date | None = Week,
    _: Principal = CanView,
    db: Session = Depends(get_db),
) -> TimetableView:
    teacher = db.get(Teacher, teacher_id)
    if teacher is None:
        raise not_found("Không tìm thấy giáo viên.")
    year = db.get(SchoolYear, teacher.school_year_id)
    assert year is not None
    return teacher_view(db, year, teacher, week)


@router.get("/timetable/rooms/{room_id}", response_model=TimetableView)
def room_timetable(
    room_id: int,
    week: date | None = Week,
    _: Principal = CanView,
    db: Session = Depends(get_db),
) -> TimetableView:
    room = db.get(Room, room_id)
    if room is None:
        raise not_found("Không tìm thấy phòng.")
    year = db.get(SchoolYear, room.school_year_id)
    assert year is not None
    return room_view(db, year, room, week)


class BaseTimetableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_level: str
    code: str
    effective_from: date
    status: str
    note: str | None
    published_at: datetime | None
    expired_at: datetime | None


@router.get("/school-years/{school_year_id}/timetables", response_model=list[BaseTimetableOut])
def list_timetables(
    _: Principal = CanView,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> list[BaseTimetable]:
    return list(
        db.scalars(
            select(BaseTimetable)
            .where(BaseTimetable.school_year_id == year.id)
            .order_by(BaseTimetable.created_at.desc())
        )
    )
