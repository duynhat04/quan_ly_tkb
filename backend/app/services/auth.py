"""Đăng nhập, khóa tạm khi nhập sai nhiều lần, phiên đăng nhập, tính vai trò người dùng."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.config import get_settings
from app.core.permissions import Principal, Role
from app.core.security import (
    burn_password_check,
    generate_session_token,
    hash_token,
    verify_password,
)
from app.models.catalog import SchoolClass, Teacher
from app.models.school_year import SchoolYear
from app.models.user import User, UserRole, UserSession


def utcnow() -> datetime:
    return datetime.now(UTC)


def normalize_username(username: str) -> str:
    return username.strip().lower()


@dataclass
class LoginResult:
    user: User | None = None
    error: str | None = None  # wrong_credentials | locked | inactive
    locked_minutes: int = 0


def authenticate(
    db: Session, username: str, password: str, request: Request | None = None
) -> LoginResult:
    settings = get_settings()
    now = utcnow()
    user = db.scalar(select(User).where(User.username == normalize_username(username)))

    if user is None:
        burn_password_check(password)
        return LoginResult(error="wrong_credentials")

    if user.locked_until and user.locked_until > now:
        minutes = math.ceil((user.locked_until - now).total_seconds() / 60)
        audit.record(
            db,
            actor_id=user.id,
            action="login_blocked",
            entity_type="user",
            entity_id=user.id,
            request=request,
            note="Đăng nhập khi tài khoản đang bị khóa tạm",
        )
        db.commit()
        return LoginResult(error="locked", locked_minutes=minutes)

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        note = f"Sai mật khẩu lần {user.failed_login_count}"
        locked = user.failed_login_count >= settings.login_max_failed
        if locked:
            user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
            user.failed_login_count = 0
            note += f"; khóa tạm {settings.login_lock_minutes} phút"
        audit.record(
            db,
            actor_id=user.id,
            action="login_failed",
            entity_type="user",
            entity_id=user.id,
            request=request,
            note=note,
        )
        db.commit()
        if locked:
            return LoginResult(error="locked", locked_minutes=settings.login_lock_minutes)
        return LoginResult(error="wrong_credentials")

    if not user.is_active:
        return LoginResult(error="inactive")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    return LoginResult(user=user)


def create_session(db: Session, user: User, request: Request | None = None) -> str:
    """Tạo phiên mới, trả về token (chỉ đưa vào cookie; CSDL lưu bản băm)."""
    token = generate_session_token()
    ip, user_agent = audit.client_info(request)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(days=get_settings().session_days),
            ip_address=ip,
            user_agent=user_agent,
        )
    )
    return token


def revoke_sessions(db: Session, user_id: int, except_session_id: int | None = None) -> None:
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    if except_session_id is not None:
        stmt = stmt.where(UserSession.id != except_session_id)
    db.execute(stmt)


def find_session(db: Session, token: str | None) -> UserSession | None:
    if not token:
        return None
    session = db.scalar(
        select(UserSession)
        .options(selectinload(UserSession.user))
        .where(UserSession.token_hash == hash_token(token))
    )
    if session is None or session.revoked_at is not None or session.expires_at <= utcnow():
        return None
    if not session.user.is_active:
        return None
    return session


def touch_session(db: Session, session: UserSession) -> None:
    """Cập nhật lần dùng gần nhất, tối đa 5 phút một lần để đỡ ghi CSDL."""
    now = utcnow()
    if now - session.last_seen_at > timedelta(minutes=5):
        session.last_seen_at = now
        db.commit()


def current_school_year(db: Session) -> SchoolYear | None:
    return db.scalar(select(SchoolYear).where(SchoolYear.is_current.is_(True)))


def build_principal(db: Session, user: User) -> Principal:
    links = db.scalars(
        select(UserRole).options(selectinload(UserRole.role)).where(UserRole.user_id == user.id)
    ).all()
    roles: set[Role] = set()
    vp_levels: set[str] = set()
    for link in links:
        try:
            role = Role(link.role.code)
        except ValueError:
            continue
        roles.add(role)
        if role == Role.VICE_PRINCIPAL and link.school_level:
            vp_levels.add(link.school_level)

    year = current_school_year(db)
    teacher = None
    homeroom_ids: set[int] = set()
    if year is not None:
        teacher = db.scalar(
            select(Teacher).where(Teacher.school_year_id == year.id, Teacher.user_id == user.id)
        )
        if teacher is not None:
            roles.add(Role.TEACHER)
            if teacher.is_department_head:
                roles.add(Role.DEPT_HEAD)
            homeroom_ids = set(
                db.scalars(
                    select(SchoolClass.id).where(SchoolClass.homeroom_teacher_id == teacher.id)
                )
            )
            if homeroom_ids:
                roles.add(Role.HOMEROOM_TEACHER)

    return Principal(
        user=user,
        roles=roles,
        vice_principal_levels=vp_levels,
        school_year=year,
        teacher=teacher,
        homeroom_class_ids=homeroom_ids,
    )
