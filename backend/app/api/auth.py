"""Đăng nhập, đăng xuất, đổi mật khẩu, thông tin người đang đăng nhập."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_principal_allow_password_change
from app.core import audit
from app.core.config import get_settings
from app.core.errors import AppError, bad_request
from app.core.permissions import ROLE_LABELS, Principal, Role
from app.core.security import hash_password, password_problem, verify_password
from app.models.enums import SCHOOL_LEVEL_LABELS, SchoolLevel
from app.models.user import UserSession
from app.services.auth import (
    authenticate,
    build_principal,
    create_session,
    revoke_sessions,
    utcnow,
)

router = APIRouter(prefix="/auth", tags=["Đăng nhập"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class RoleOut(BaseModel):
    code: str
    label: str
    school_level: str | None = None


class TeacherBrief(BaseModel):
    id: int
    code: str
    full_name: str


class SchoolYearBrief(BaseModel):
    id: int
    code: str
    name: str


class MeResponse(BaseModel):
    id: int
    username: str
    full_name: str
    must_change_password: bool
    roles: list[RoleOut]
    permissions: list[str]
    writable_levels: list[str]
    teacher: TeacherBrief | None
    school_year: SchoolYearBrief | None
    homeroom_class_ids: list[int]


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


ROLE_ORDER = list(Role)


def me_response(principal: Principal) -> MeResponse:
    roles: list[RoleOut] = []
    for role in sorted(principal.roles, key=ROLE_ORDER.index):
        if role == Role.VICE_PRINCIPAL and principal.vice_principal_levels:
            for level in sorted(principal.vice_principal_levels):
                label = f"{ROLE_LABELS[role]} {SCHOOL_LEVEL_LABELS[SchoolLevel(level)]}"
                roles.append(RoleOut(code=role, label=label, school_level=level))
        else:
            roles.append(RoleOut(code=role, label=ROLE_LABELS[role]))
    user = principal.user
    teacher = principal.teacher
    year = principal.school_year
    return MeResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        must_change_password=user.must_change_password,
        roles=roles,
        permissions=sorted(principal.permissions),
        writable_levels=sorted(principal.writable_levels),
        teacher=TeacherBrief(id=teacher.id, code=teacher.code, full_name=teacher.full_name)
        if teacher
        else None,
        school_year=SchoolYearBrief(id=year.id, code=year.code, name=year.name) if year else None,
        homeroom_class_ids=sorted(principal.homeroom_class_ids),
    )


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


@router.post("/login", response_model=MeResponse)
def login(
    body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> MeResponse:
    result = authenticate(db, body.username, body.password, request)
    if result.error == "locked":
        raise AppError(
            status.HTTP_423_LOCKED,
            f"Tài khoản tạm khóa do nhập sai mật khẩu nhiều lần. "
            f"Thử lại sau {result.locked_minutes} phút hoặc liên hệ quản trị.",
            "account_locked",
        )
    if result.error == "inactive":
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "Tài khoản đã bị khóa. Liên hệ quản trị để được mở.",
            "account_inactive",
        )
    if result.user is None:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "Sai tên đăng nhập hoặc mật khẩu.",
            "wrong_credentials",
        )

    user = result.user
    token = create_session(db, user, request)
    audit.record(
        db, actor_id=user.id, action="login", entity_type="user", entity_id=user.id, request=request
    )
    db.commit()
    _set_session_cookie(response, token)
    return me_response(build_principal(db, user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_principal_allow_password_change),
    db: Session = Depends(get_db),
) -> Response:
    session = db.get(UserSession, request.state.session_id)
    if session is not None:
        session.revoked_at = utcnow()
    audit.record(
        db,
        actor_id=principal.user.id,
        action="logout",
        entity_type="user",
        entity_id=principal.user.id,
        request=request,
    )
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookie(response)
    return response


@router.get("/me", response_model=MeResponse)
def me(principal: Principal = Depends(get_principal_allow_password_change)) -> MeResponse:
    return me_response(principal)


@router.post("/change-password", response_model=MeResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    principal: Principal = Depends(get_principal_allow_password_change),
    db: Session = Depends(get_db),
) -> MeResponse:
    user = principal.user
    if not verify_password(body.current_password, user.password_hash):
        raise bad_request("Mật khẩu hiện tại không đúng.", "wrong_current_password")
    problem = password_problem(body.new_password, user.username)
    if problem:
        raise bad_request(problem, "weak_password")
    if body.new_password == body.current_password:
        raise bad_request("Mật khẩu mới phải khác mật khẩu hiện tại.", "same_password")

    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    # Đăng xuất các máy khác, giữ phiên hiện tại
    revoke_sessions(db, user.id, except_session_id=request.state.session_id)
    audit.record(
        db,
        actor_id=user.id,
        action="change_password",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return me_response(principal)
