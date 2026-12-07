"""Năm học: mọi danh mục và TKB gắn với một năm học. Chỉ một năm học "hiện hành"."""

from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_principal, require
from app.core import audit
from app.core.errors import bad_request, conflict, not_found
from app.core.permissions import Perm, Principal
from app.models.school_year import SchoolYear

router = APIRouter(prefix="/school-years", tags=["Năm học"])


class SchoolYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    start_date: date
    end_date: date
    semester2_start: date | None
    is_current: bool


class SchoolYearCreate(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    semester2_start: date | None = None  # ngày bắt đầu học kỳ II
    is_current: bool = False


class SchoolYearUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    semester2_start: date | None = None  # gửi null để bỏ


def _check_dates(start: date, end: date, semester2: date | None = None) -> None:
    if end <= start:
        raise bad_request("Ngày kết thúc năm học phải sau ngày bắt đầu.")
    if semester2 is not None and not start < semester2 <= end:
        raise bad_request("Ngày bắt đầu học kỳ II phải nằm trong năm học (sau ngày khai giảng).")


def _make_current(db: Session, year: SchoolYear) -> None:
    db.execute(
        update(SchoolYear)
        .where(SchoolYear.id != year.id, SchoolYear.is_current.is_(True))
        .values(is_current=False)
    )
    db.flush()
    year.is_current = True


@router.get("", response_model=list[SchoolYearOut])
def list_school_years(
    _: Principal = Depends(get_principal), db: Session = Depends(get_db)
) -> list[SchoolYear]:
    return list(db.scalars(select(SchoolYear).order_by(SchoolYear.start_date.desc())))


@router.post("", response_model=SchoolYearOut, status_code=201)
def create_school_year(
    body: SchoolYearCreate,
    request: Request,
    principal: Principal = Depends(require(Perm.SCHOOL_YEARS_MANAGE)),
    db: Session = Depends(get_db),
) -> SchoolYear:
    _check_dates(body.start_date, body.end_date, body.semester2_start)
    year = SchoolYear(
        code=body.code.strip(),
        name=body.name.strip(),
        start_date=body.start_date,
        end_date=body.end_date,
        semester2_start=body.semester2_start,
        is_current=False,
    )
    db.add(year)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(f"Năm học có mã '{body.code}' đã tồn tại.") from exc
    if body.is_current:
        _make_current(db, year)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="school_year",
        entity_id=year.id,
        after=audit.snapshot(year),
        request=request,
    )
    db.commit()
    return year


@router.patch("/{school_year_id}", response_model=SchoolYearOut)
def update_school_year(
    school_year_id: int,
    body: SchoolYearUpdate,
    request: Request,
    principal: Principal = Depends(require(Perm.SCHOOL_YEARS_MANAGE)),
    db: Session = Depends(get_db),
) -> SchoolYear:
    year = db.get(SchoolYear, school_year_id)
    if year is None:
        raise not_found("Không tìm thấy năm học.")
    before = audit.snapshot(year)
    changes = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in body.model_dump(exclude_unset=True).items()
        if value is not None or key == "semester2_start"  # gửi null để bỏ ngày HK II
    }
    # Kiểm tra trước khi gán để không để lại dữ liệu sai trong phiên làm việc
    _check_dates(
        changes.get("start_date", year.start_date),
        changes.get("end_date", year.end_date),
        changes.get("semester2_start", year.semester2_start),
    )
    for key, value in changes.items():
        setattr(year, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Mã năm học đã tồn tại.") from exc
    old, new = audit.changed_only(before, audit.snapshot(year))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="school_year",
            entity_id=year.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    return year


@router.post("/{school_year_id}/set-current", response_model=SchoolYearOut)
def set_current_school_year(
    school_year_id: int,
    request: Request,
    principal: Principal = Depends(require(Perm.SCHOOL_YEARS_MANAGE)),
    db: Session = Depends(get_db),
) -> SchoolYear:
    year = db.get(SchoolYear, school_year_id)
    if year is None:
        raise not_found("Không tìm thấy năm học.")
    previous = db.scalar(select(SchoolYear).where(SchoolYear.is_current.is_(True)))
    _make_current(db, year)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="set_current",
        entity_type="school_year",
        entity_id=year.id,
        before={"current_school_year_id": previous.id if previous else None},
        after={"current_school_year_id": year.id},
        request=request,
    )
    db.commit()
    return year
