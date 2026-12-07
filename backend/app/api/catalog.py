"""Danh mục theo năm học: xem (mọi người đăng nhập), thêm/sửa/xóa (Quản trị, PHT theo cấp).

Dùng chung một khuôn cho mọi loại danh mục; mỗi loại khai báo schema, cách xác định cấp,
các khóa ngoại phải cùng năm học và phần kiểm tra riêng.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import time
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_principal, get_school_year, require
from app.core import audit
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.db.base import Base
from app.models.catalog import (
    CurriculumPlan,
    Department,
    Period,
    Room,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.enums import DaySession, RoomType, SchoolLevel, level_of_grade
from app.models.school_year import SchoolYear
from app.services.catalog import (
    assignment_warnings,
    ensure_public_link,
    level_label,
    normalize_code,
    subject_fits_level,
)

router = APIRouter(prefix="/school-years/{school_year_id}", tags=["Danh mục"])

# Kiểm tra quyền trong dependency để chạy trước khi kiểm tra dữ liệu gửi lên
CanWrite = Depends(require(Perm.CATALOG_WRITE))

EXPECTED_MINUTES = {SchoolLevel.PRIMARY.value: 35, SchoolLevel.SECONDARY.value: 45}


# ---------- Schema ----------


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PeriodIn(BaseModel):
    school_level: SchoolLevel
    session: DaySession
    period_number: int = Field(ge=1, le=10)
    start_time: time
    end_time: time


class PeriodOut(Orm):
    id: int
    school_level: str
    session: str
    period_number: int
    start_time: time
    end_time: time
    duration_minutes: int = 0
    warning: str | None = None


class DepartmentIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)


class DepartmentOut(Orm):
    id: int
    code: str
    name: str


class TeacherIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=150)
    department_id: int | None = None
    is_department_head: bool = False
    weekly_quota: int = Field(ge=0, le=60)
    phone: str | None = Field(default=None, max_length=20, pattern=r"^[0-9 +.\-]*$")
    teaches_primary: bool = False
    teaches_secondary: bool = False


class TeacherOut(Orm):
    id: int
    code: str
    full_name: str
    department_id: int | None
    is_department_head: bool
    weekly_quota: int
    phone: str | None
    teaches_primary: bool
    teaches_secondary: bool
    has_account: bool = False


class SubjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    short_name: str | None = Field(default=None, max_length=30)
    school_level: SchoolLevel | None = None
    required_room_type: RoomType | None = None
    is_fixed_activity: bool = False


class SubjectOut(Orm):
    id: int
    code: str
    name: str
    short_name: str
    school_level: str | None
    required_room_type: str | None
    is_fixed_activity: bool


class RoomIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    room_type: RoomType = RoomType.STANDARD
    capacity: int | None = Field(default=None, ge=1, le=500)


class RoomOut(Orm):
    id: int
    code: str
    name: str
    room_type: str
    capacity: int | None


class ClassIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str | None = Field(default=None, max_length=100)
    grade: int = Field(ge=1, le=9)
    homeroom_teacher_id: int | None = None
    default_room_id: int | None = None
    student_count: int | None = Field(default=None, ge=1, le=100)


class ClassOut(Orm):
    id: int
    code: str
    name: str
    grade: int
    school_level: str
    homeroom_teacher_id: int | None
    default_room_id: int | None
    student_count: int | None


class CurriculumIn(BaseModel):
    grade: int = Field(ge=1, le=9)
    subject_id: int
    periods_per_week: int = Field(ge=0, le=20)
    double_periods: int = Field(default=0, ge=0, le=10)


class CurriculumOut(Orm):
    id: int
    grade: int
    subject_id: int
    periods_per_week: int
    double_periods: int


class AssignmentIn(BaseModel):
    teacher_id: int
    class_id: int
    subject_id: int
    periods_per_week: int = Field(ge=1, le=20)
    # Phân môn khi nhiều GV cùng dạy một môn (vd "Vật lí", "Lịch sử")
    part_name: str | None = Field(default=None, max_length=50)


class AssignmentOut(Orm):
    id: int
    teacher_id: int
    class_id: int
    subject_id: int
    periods_per_week: int
    part_name: str | None


# ---------- Khuôn chung ----------


@dataclass
class Spec:
    path: str
    label: str  # "giáo viên"
    model: type[Base]
    schema_in: type[BaseModel]
    schema_out: type[BaseModel]
    order_by: Callable[[], list[Any]]
    level_of: Callable[[Session, dict[str, Any]], str | None] = lambda _db, _data: None
    refs: dict[str, tuple[type[Base], str]] = field(default_factory=dict)
    prepare: Callable[[Session, dict[str, Any]], None] | None = None
    after_create: Callable[[Session, Any, Principal], None] | None = None
    serialize: Callable[[Principal, Any, BaseModel], BaseModel] | None = None
    duplicate: str = "Mã đã tồn tại trong năm học này."


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for key, value in data.items():
        if isinstance(value, str):
            value = value.strip() or None
        result[key] = value
    if result.get("code"):
        result["code"] = normalize_code(result["code"])
    return result


def _check_refs(db: Session, spec: Spec, year: SchoolYear, data: dict[str, Any]) -> None:
    for key, (model, label) in spec.refs.items():
        ref_id = data.get(key)
        if ref_id is None:
            continue
        obj = db.get(model, ref_id)
        if obj is None or obj.school_year_id != year.id:
            raise bad_request(f"Không tìm thấy {label} đã chọn trong năm học này.")


def _check_level(principal: Principal, spec: Spec, level: str | None) -> None:
    if not principal.has(Perm.CATALOG_WRITE):
        raise forbidden()
    if not principal.can_write_level(level):
        raise forbidden(f"Bạn chỉ được sửa danh mục của cấp mình phụ trách ({spec.label}).")


def _integrity_error(spec: Spec, exc: IntegrityError, deleting: bool = False) -> Exception:
    code = getattr(exc.orig, "sqlstate", None)
    if code == "23505":
        return conflict(spec.duplicate, "duplicate")
    if code == "23503" and deleting:
        return conflict(
            f"Không xóa được {spec.label} này vì đang được dùng (phân công, lớp, TKB…).",
            "in_use",
        )
    if code == "23514":
        return bad_request(f"Dữ liệu {spec.label} không hợp lệ.")
    return conflict(f"Không lưu được {spec.label}: dữ liệu bị xung đột.")


def _out(spec: Spec, principal: Principal, obj: Any) -> BaseModel:
    result = spec.schema_out.model_validate(obj)
    if spec.serialize:
        result = spec.serialize(principal, obj, result)
    return result


def _get(db: Session, spec: Spec, year: SchoolYear, item_id: int) -> Any:
    obj = db.get(spec.model, item_id)
    if obj is None or obj.school_year_id != year.id:
        raise not_found(f"Không tìm thấy {spec.label}.")
    return obj


def register(spec: Spec) -> None:
    schema_in = spec.schema_in
    schema_out = spec.schema_out
    entity = spec.model.__tablename__

    @router.get(f"/{spec.path}", response_model=list[schema_out], name=f"list_{spec.path}")
    def list_items(
        principal: Principal = Depends(get_principal),
        year: SchoolYear = Depends(get_school_year),
        db: Session = Depends(get_db),
    ) -> list[BaseModel]:
        items = db.scalars(
            select(spec.model)
            .where(spec.model.school_year_id == year.id)
            .order_by(*spec.order_by())
        )
        return [_out(spec, principal, obj) for obj in items]

    @router.post(
        f"/{spec.path}", response_model=schema_out, status_code=201, name=f"create_{spec.path}"
    )
    def create_item(
        body: schema_in,  # type: ignore[valid-type]
        request: Request,
        principal: Principal = CanWrite,
        year: SchoolYear = Depends(get_school_year),
        db: Session = Depends(get_db),
    ) -> BaseModel:
        data = _clean(body.model_dump())
        _check_refs(db, spec, year, data)
        if spec.prepare:
            spec.prepare(db, data)
        _check_level(principal, spec, spec.level_of(db, data))
        obj = spec.model(school_year_id=year.id, **data)
        db.add(obj)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise _integrity_error(spec, exc) from exc
        if spec.after_create:
            spec.after_create(db, obj, principal)
        audit.record(
            db,
            actor_id=principal.user.id,
            action="create",
            entity_type=entity,
            entity_id=obj.id,
            after=audit.snapshot(obj),
            request=request,
        )
        db.commit()
        return _out(spec, principal, obj)

    @router.put(f"/{spec.path}/{{item_id}}", response_model=schema_out, name=f"update_{spec.path}")
    def update_item(
        item_id: int,
        body: schema_in,  # type: ignore[valid-type]
        request: Request,
        principal: Principal = CanWrite,
        year: SchoolYear = Depends(get_school_year),
        db: Session = Depends(get_db),
    ) -> BaseModel:
        obj = _get(db, spec, year, item_id)
        before = audit.snapshot(obj)
        _check_level(principal, spec, spec.level_of(db, before))
        data = _clean(body.model_dump())
        _check_refs(db, spec, year, data)
        if spec.prepare:
            spec.prepare(db, data)
        _check_level(principal, spec, spec.level_of(db, data))
        for key, value in data.items():
            setattr(obj, key, value)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise _integrity_error(spec, exc) from exc
        old, new = audit.changed_only(before, audit.snapshot(obj))
        if new:
            audit.record(
                db,
                actor_id=principal.user.id,
                action="update",
                entity_type=entity,
                entity_id=obj.id,
                before=old,
                after=new,
                request=request,
            )
        db.commit()
        return _out(spec, principal, obj)

    @router.delete(f"/{spec.path}/{{item_id}}", status_code=204, name=f"delete_{spec.path}")
    def delete_item(
        item_id: int,
        request: Request,
        principal: Principal = CanWrite,
        year: SchoolYear = Depends(get_school_year),
        db: Session = Depends(get_db),
    ) -> Response:
        obj = _get(db, spec, year, item_id)
        before = audit.snapshot(obj)
        _check_level(principal, spec, spec.level_of(db, before))
        db.delete(obj)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise _integrity_error(spec, exc, deleting=True) from exc
        audit.record(
            db,
            actor_id=principal.user.id,
            action="delete",
            entity_type=entity,
            entity_id=item_id,
            before=before,
            request=request,
        )
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Kiểm tra riêng từng loại ----------


def _prepare_period(_: Session, data: dict[str, Any]) -> None:
    if data["end_time"] <= data["start_time"]:
        raise bad_request("Giờ kết thúc tiết phải sau giờ bắt đầu.")


def _serialize_period(_: Principal, obj: Period, out: BaseModel) -> BaseModel:
    assert isinstance(out, PeriodOut)
    minutes = (obj.end_time.hour * 60 + obj.end_time.minute) - (
        obj.start_time.hour * 60 + obj.start_time.minute
    )
    out.duration_minutes = minutes
    expected = EXPECTED_MINUTES.get(obj.school_level)
    if expected and minutes != expected:
        out.warning = f"Tiết {level_label(obj.school_level)} thường dài {expected} phút"
    return out


def _prepare_teacher(_: Session, data: dict[str, Any]) -> None:
    if data["is_department_head"] and not data.get("department_id"):
        raise bad_request("Tổ trưởng phải thuộc một tổ chuyên môn.")


def _serialize_teacher(principal: Principal, obj: Teacher, out: BaseModel) -> BaseModel:
    assert isinstance(out, TeacherOut)
    out.has_account = obj.user_id is not None
    # Số điện thoại chỉ Quản trị, HT, PHT xem
    if not principal.has(Perm.CONTACT_VIEW):
        out.phone = None
    return out


def _prepare_subject(_: Session, data: dict[str, Any]) -> None:
    if not data.get("short_name"):
        data["short_name"] = data["name"][:30]


def _prepare_class(_: Session, data: dict[str, Any]) -> None:
    data["school_level"] = level_of_grade(data["grade"]).value
    if not data.get("name"):
        data["name"] = f"Lớp {data['code']}"


def _prepare_curriculum(db: Session, data: dict[str, Any]) -> None:
    subject = db.get(Subject, data["subject_id"])
    level = level_of_grade(data["grade"]).value
    if subject is not None and not subject_fits_level(subject.school_level, level):
        raise bad_request(f"Môn {subject.name} không dùng cho khối {data['grade']}.")
    if data["double_periods"] * 2 > data["periods_per_week"]:
        raise bad_request("Số tiết đôi nhiều hơn số tiết trong tuần.")


def _class_level(db: Session, data: dict[str, Any]) -> str | None:
    school_class = db.get(SchoolClass, data.get("class_id"))
    return school_class.school_level if school_class else None


def _prepare_assignment(db: Session, data: dict[str, Any]) -> None:
    school_class = db.get(SchoolClass, data["class_id"])
    subject = db.get(Subject, data["subject_id"])
    if (
        school_class
        and subject
        and not subject_fits_level(subject.school_level, school_class.school_level)
    ):
        raise bad_request(f"Môn {subject.name} không dùng cho lớp {school_class.code}.")


def _after_class_created(db: Session, obj: SchoolClass, principal: Principal) -> None:
    ensure_public_link(db, obj, principal.user.id)


SPECS = [
    Spec(
        path="periods",
        label="tiết học",
        model=Period,
        schema_in=PeriodIn,
        schema_out=PeriodOut,
        order_by=lambda: [Period.school_level.desc(), Period.session.desc(), Period.period_number],
        level_of=lambda _db, data: data["school_level"],
        prepare=_prepare_period,
        serialize=_serialize_period,
        duplicate="Tiết này đã có trong khung tiết (trùng cấp, buổi, số tiết).",
    ),
    Spec(
        path="departments",
        label="tổ chuyên môn",
        model=Department,
        schema_in=DepartmentIn,
        schema_out=DepartmentOut,
        order_by=lambda: [Department.code],
        duplicate="Mã tổ đã tồn tại trong năm học này.",
    ),
    Spec(
        path="teachers",
        label="giáo viên",
        model=Teacher,
        schema_in=TeacherIn,
        schema_out=TeacherOut,
        order_by=lambda: [Teacher.code],
        refs={"department_id": (Department, "tổ chuyên môn")},
        prepare=_prepare_teacher,
        serialize=_serialize_teacher,
        duplicate="Mã giáo viên đã tồn tại trong năm học này.",
    ),
    Spec(
        path="subjects",
        label="môn học",
        model=Subject,
        schema_in=SubjectIn,
        schema_out=SubjectOut,
        order_by=lambda: [Subject.code],
        prepare=_prepare_subject,
        duplicate="Mã môn đã tồn tại trong năm học này.",
    ),
    Spec(
        path="rooms",
        label="phòng",
        model=Room,
        schema_in=RoomIn,
        schema_out=RoomOut,
        order_by=lambda: [Room.code],
        duplicate="Mã phòng đã tồn tại trong năm học này.",
    ),
    Spec(
        path="classes",
        label="lớp",
        model=SchoolClass,
        schema_in=ClassIn,
        schema_out=ClassOut,
        order_by=lambda: [SchoolClass.grade, SchoolClass.code],
        level_of=lambda _db, data: level_of_grade(data["grade"]).value,
        refs={
            "homeroom_teacher_id": (Teacher, "giáo viên chủ nhiệm"),
            "default_room_id": (Room, "phòng"),
        },
        prepare=_prepare_class,
        after_create=_after_class_created,
        duplicate="Mã lớp đã tồn tại trong năm học này.",
    ),
    Spec(
        path="curriculum-plans",
        label="kế hoạch tiết",
        model=CurriculumPlan,
        schema_in=CurriculumIn,
        schema_out=CurriculumOut,
        order_by=lambda: [CurriculumPlan.grade, CurriculumPlan.subject_id],
        level_of=lambda _db, data: level_of_grade(data["grade"]).value,
        refs={"subject_id": (Subject, "môn học")},
        prepare=_prepare_curriculum,
        duplicate="Môn này đã có trong kế hoạch của khối.",
    ),
    Spec(
        path="assignments",
        label="phân công",
        model=TeachingAssignment,
        schema_in=AssignmentIn,
        schema_out=AssignmentOut,
        order_by=lambda: [
            TeachingAssignment.class_id,
            TeachingAssignment.subject_id,
            TeachingAssignment.teacher_id,
        ],
        level_of=_class_level,
        refs={
            "teacher_id": (Teacher, "giáo viên"),
            "class_id": (SchoolClass, "lớp"),
            "subject_id": (Subject, "môn học"),
        },
        prepare=_prepare_assignment,
        duplicate="Giáo viên này đã được phân công môn này ở lớp này.",
    ),
]

for _spec in SPECS:
    register(_spec)


# ---------- Cảnh báo phân công ----------


class TeacherLoadOut(BaseModel):
    teacher_id: int
    code: str
    full_name: str
    quota: int
    assigned: int
    status: str
    message: str | None


class ClassIssueOut(BaseModel):
    class_id: int
    class_code: str
    subject_code: str
    message: str


class AssignmentWarnings(BaseModel):
    teachers: list[TeacherLoadOut]
    classes: list[ClassIssueOut]


@router.get("/assignment-warnings", response_model=AssignmentWarnings)
def get_assignment_warnings(
    _: Principal = Depends(get_principal),
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> AssignmentWarnings:
    loads, issues = assignment_warnings(db, year.id)
    return AssignmentWarnings(
        teachers=[TeacherLoadOut(**vars(item)) for item in loads],
        classes=[ClassIssueOut(**vars(item)) for item in issues],
    )
