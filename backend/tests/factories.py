"""Hàm tạo nhanh dữ liệu cho test (tên giả)."""

from datetime import date, time

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.catalog import (
    Department,
    Period,
    Room,
    SchoolClass,
    Subject,
    Teacher,
)
from app.models.enums import level_of_grade
from app.models.role import Role
from app.models.school_year import SchoolYear
from app.models.user import User, UserRole
from app.services.auth import create_session

PASSWORD = "Matkhau123"


def make_school_year(db: Session, code: str = "2026-2027", current: bool = True) -> SchoolYear:
    start = int(code[:4])
    year = SchoolYear(
        code=code,
        name=f"Năm học {code}",
        start_date=date(start, 9, 5),
        end_date=date(start + 1, 5, 31),
        is_current=current,
    )
    db.add(year)
    db.flush()
    return year


def make_user(
    db: Session,
    username: str,
    roles: list[tuple[str, str | None]] | None = None,
    *,
    password: str = PASSWORD,
    must_change: bool = False,
    full_name: str | None = None,
) -> User:
    user = User(
        username=username,
        full_name=full_name or username.title(),
        password_hash=hash_password(password),
        must_change_password=must_change,
    )
    role_ids = {r.code: r.id for r in db.scalars(select(Role))}
    for code, level in roles or []:
        user.role_links.append(UserRole(role_id=role_ids[code], school_level=level))
    db.add(user)
    db.flush()
    return user


def make_teacher(
    db: Session,
    year: SchoolYear,
    code: str,
    full_name: str,
    *,
    user: User | None = None,
    quota: int = 19,
    primary: bool = False,
    secondary: bool = True,
    department: Department | None = None,
    head: bool = False,
    phone: str | None = None,
) -> Teacher:
    teacher = Teacher(
        school_year_id=year.id,
        code=code,
        full_name=full_name,
        weekly_quota=quota,
        teaches_primary=primary,
        teaches_secondary=secondary,
        user_id=user.id if user else None,
        department_id=department.id if department else None,
        is_department_head=head,
        phone=phone,
    )
    db.add(teacher)
    db.flush()
    return teacher


def make_class(
    db: Session, year: SchoolYear, code: str, grade: int, homeroom: Teacher | None = None
) -> SchoolClass:
    school_class = SchoolClass(
        school_year_id=year.id,
        code=code,
        name=f"Lớp {code}",
        grade=grade,
        school_level=level_of_grade(grade).value,
        homeroom_teacher_id=homeroom.id if homeroom else None,
    )
    db.add(school_class)
    db.flush()
    return school_class


def make_subject(
    db: Session, year: SchoolYear, code: str, name: str, level: str | None = None
) -> Subject:
    subject = Subject(
        school_year_id=year.id, code=code, name=name, short_name=name[:10], school_level=level
    )
    db.add(subject)
    db.flush()
    return subject


def make_room(db: Session, year: SchoolYear, code: str, room_type: str = "standard") -> Room:
    room = Room(school_year_id=year.id, code=code, name=f"Phòng {code}", room_type=room_type)
    db.add(room)
    db.flush()
    return room


def make_period(
    db: Session,
    year: SchoolYear,
    level: str,
    number: int,
    start: time,
    end: time,
    session: str = "morning",
) -> Period:
    period = Period(
        school_year_id=year.id,
        school_level=level,
        session=session,
        period_number=number,
        start_time=start,
        end_time=end,
    )
    db.add(period)
    db.flush()
    return period


def sign_in(client: TestClient, db: Session, user: User) -> TestClient:
    """Đăng nhập nhanh: tạo phiên trực tiếp và gắn cookie (không qua bcrypt)."""
    token = create_session(db, user)
    db.flush()
    client.cookies.set(get_settings().session_cookie_name, token)
    return client


def login(client: TestClient, username: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})
