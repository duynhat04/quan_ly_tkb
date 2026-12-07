"""Dependency dùng chung cho API: phiên CSDL, người đăng nhập, kiểm tra quyền, năm học."""

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session
from starlette import status

from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.db.session import get_db
from app.models.school_year import SchoolYear
from app.models.user import UserSession
from app.services.auth import build_principal, find_session, touch_session

__all__ = [
    "get_db",
    "get_principal",
    "get_principal_allow_password_change",
    "get_school_year",
    "require",
    "require_any",
]


def _session_from_request(request: Request, db: Session) -> UserSession:
    token = request.cookies.get(get_settings().session_cookie_name)
    session = find_session(db, token)
    if session is None:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "Bạn chưa đăng nhập hoặc phiên đăng nhập đã hết hạn.",
            "not_authenticated",
        )
    touch_session(db, session)
    request.state.session_id = session.id
    return session


def get_principal_allow_password_change(
    request: Request, db: Session = Depends(get_db)
) -> Principal:
    """Người đăng nhập, kể cả khi chưa đổi mật khẩu tạm (chỉ dùng cho /auth/*)."""
    session = _session_from_request(request, db)
    return build_principal(db, session.user)


def get_principal(
    principal: Principal = Depends(get_principal_allow_password_change),
) -> Principal:
    """Người đăng nhập đã đổi mật khẩu tạm. Chưa đổi thì chặn mọi API khác."""
    if principal.user.must_change_password:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "Bạn cần đổi mật khẩu tạm trước khi dùng hệ thống.",
            "password_change_required",
        )
    return principal


def require(*perms: Perm) -> Callable[..., Principal]:
    """Dependency: người đăng nhập phải có đủ các quyền."""

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        for perm in perms:
            if not principal.has(perm):
                raise forbidden()
        return principal

    return dependency


def require_any(*perms: Perm) -> Callable[..., Principal]:
    """Dependency: người đăng nhập phải có ít nhất một trong các quyền."""

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if not any(principal.has(perm) for perm in perms):
            raise forbidden()
        return principal

    return dependency


def get_school_year(school_year_id: int, db: Session = Depends(get_db)) -> SchoolYear:
    year = db.get(SchoolYear, school_year_id)
    if year is None:
        raise not_found("Không tìm thấy năm học.")
    return year
