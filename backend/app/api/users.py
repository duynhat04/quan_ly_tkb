"""Quản lý tài khoản (chỉ Quản trị): tạo lẻ/hàng loạt, khóa/mở, đặt lại mật khẩu, xuất danh sách."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require
from app.core import audit
from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.permissions import ASSIGNABLE_ROLES, ROLE_LABELS, Perm, Principal, Role
from app.core.security import generate_temp_password, hash_password
from app.models.catalog import Teacher
from app.models.enums import SCHOOL_LEVEL_LABELS, SchoolLevel
from app.models.role import Role as RoleModel
from app.models.user import User, UserRole
from app.services.accounts import (
    make_unique,
    username_from_code,
    username_from_name,
    username_problem,
)
from app.services.auth import normalize_username, revoke_sessions, utcnow
from app.services.excel import (
    format_datetime,
    local_now,
    workbook_response,
    write_table,
    write_title,
)

router = APIRouter(prefix="/users", tags=["Tài khoản"])

AdminOnly = Depends(require(Perm.USERS_MANAGE))


# ---------- Schema ----------


class RoleAssign(BaseModel):
    code: Role
    school_level: SchoolLevel | None = None


class TeacherLink(BaseModel):
    id: int
    code: str
    full_name: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    is_active: bool
    must_change_password: bool
    is_locked: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    roles: list[RoleAssign]
    teacher: TeacherLink | None
    created_at: datetime


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=1, max_length=150)
    roles: list[RoleAssign] = []
    teacher_id: int | None = None


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=50)
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    is_active: bool | None = None
    roles: list[RoleAssign] | None = None


class Credential(BaseModel):
    user_id: int
    username: str
    full_name: str
    teacher_code: str | None = None
    temp_password: str


class BulkPreviewRequest(BaseModel):
    mode: Literal["code", "name"] = "name"
    teacher_ids: list[int] | None = None  # trống = mọi GV năm học hiện hành chưa có tài khoản


class BulkItem(BaseModel):
    teacher_id: int
    teacher_code: str
    full_name: str
    username: str
    problem: str | None = None


class BulkCreateItem(BaseModel):
    teacher_id: int
    username: str = Field(min_length=1, max_length=50)


class BulkCreateRequest(BaseModel):
    items: list[BulkCreateItem] = Field(min_length=1)


class CredentialsFileRequest(BaseModel):
    items: list[Credential] = Field(min_length=1)
    login_url: str | None = Field(default=None, max_length=300)


# ---------- Hàm phụ ----------


def _user_out(user: User, teacher: Teacher | None) -> UserOut:
    now = utcnow()
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        is_locked=bool(user.locked_until and user.locked_until > now),
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        roles=[
            RoleAssign(code=Role(link.role.code), school_level=link.school_level)
            for link in user.role_links
            if link.role.code in {r.value for r in ASSIGNABLE_ROLES}
        ],
        teacher=TeacherLink(id=teacher.id, code=teacher.code, full_name=teacher.full_name)
        if teacher
        else None,
        created_at=user.created_at,
    )


def _teachers_by_user(db: Session, principal: Principal) -> dict[int, Teacher]:
    if principal.school_year is None:
        return {}
    teachers = db.scalars(
        select(Teacher).where(
            Teacher.school_year_id == principal.school_year.id, Teacher.user_id.is_not(None)
        )
    )
    return {t.user_id: t for t in teachers if t.user_id is not None}


def _get_user(db: Session, user_id: int) -> User:
    user = db.scalar(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .where(User.id == user_id)
    )
    if user is None:
        raise not_found("Không tìm thấy tài khoản.")
    return user


def _user_audit(user: User) -> dict:
    data = audit.snapshot(user)
    data["roles"] = sorted(
        f"{link.role.code}:{link.school_level or ''}" for link in user.role_links
    )
    return data


def _check_username(db: Session, username: str, exclude_user_id: int | None = None) -> str:
    username = normalize_username(username)
    problem = username_problem(username)
    if problem:
        raise bad_request(problem, "invalid_username")
    existing = db.scalar(select(User).where(User.username == username))
    if existing is not None and existing.id != exclude_user_id:
        raise conflict(f"Tên đăng nhập '{username}' đã có người dùng.", "username_taken")
    return username


def _apply_roles(db: Session, user: User, roles: list[RoleAssign]) -> None:
    wanted: set[tuple[str, str | None]] = set()
    for item in roles:
        if item.code not in ASSIGNABLE_ROLES:
            raise bad_request(
                f"Vai trò {ROLE_LABELS[item.code]} được tự xác định từ danh mục "
                "(GV, tổ trưởng, GVCN), không gán tay.",
                "role_not_assignable",
            )
        level = item.school_level.value if item.school_level else None
        if item.code != Role.VICE_PRINCIPAL:
            level = None
        wanted.add((item.code.value, level))

    role_ids = {r.code: r.id for r in db.scalars(select(RoleModel))}
    for link in list(user.role_links):
        if (link.role.code, link.school_level) not in wanted:
            user.role_links.remove(link)
    existing = {(link.role.code, link.school_level) for link in user.role_links}
    for code, level in wanted - existing:
        user.role_links.append(UserRole(role_id=role_ids[code], school_level=level))
    db.flush()
    db.expire(user, ["role_links"])


def _teacher_for_link(db: Session, principal: Principal, teacher_id: int) -> Teacher:
    teacher = db.get(Teacher, teacher_id)
    if teacher is None or principal.school_year is None:
        raise not_found("Không tìm thấy giáo viên.")
    if teacher.school_year_id != principal.school_year.id:
        raise bad_request("Giáo viên không thuộc năm học hiện hành.")
    if teacher.user_id is not None:
        raise conflict(f"Giáo viên {teacher.full_name} đã có tài khoản.", "teacher_has_account")
    return teacher


# ---------- API ----------


@router.get("", response_model=list[UserOut])
def list_users(principal: Principal = AdminOnly, db: Session = Depends(get_db)) -> list[UserOut]:
    users = db.scalars(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .order_by(User.full_name, User.username)
    ).all()
    teachers = _teachers_by_user(db, principal)
    return [_user_out(user, teachers.get(user.id)) for user in users]


@router.post("", response_model=Credential, status_code=201)
def create_user(
    body: UserCreate,
    request: Request,
    principal: Principal = AdminOnly,
    db: Session = Depends(get_db),
) -> Credential:
    username = _check_username(db, body.username)
    teacher = _teacher_for_link(db, principal, body.teacher_id) if body.teacher_id else None
    temp_password = generate_temp_password()
    user = User(
        username=username,
        full_name=body.full_name.strip(),
        password_hash=hash_password(temp_password),
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    _apply_roles(db, user, body.roles)
    if teacher is not None:
        teacher.user_id = user.id
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="user",
        entity_id=user.id,
        after=_user_audit(user),
        request=request,
        note=f"Gắn GV {teacher.code}" if teacher else None,
    )
    db.commit()
    return Credential(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        teacher_code=teacher.code if teacher else None,
        temp_password=temp_password,
    )


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    request: Request,
    principal: Principal = AdminOnly,
    db: Session = Depends(get_db),
) -> UserOut:
    user = _get_user(db, user_id)
    before = _user_audit(user)
    is_self = user.id == principal.user.id

    if body.username is not None:
        user.username = _check_username(db, body.username, exclude_user_id=user.id)
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.is_active is not None and body.is_active != user.is_active:
        if is_self and not body.is_active:
            raise bad_request("Không thể tự khóa tài khoản của chính mình.")
        user.is_active = body.is_active
        if not body.is_active:
            revoke_sessions(db, user.id)
    if body.roles is not None:
        if is_self and not any(r.code == Role.ADMIN for r in body.roles):
            raise bad_request("Không thể tự bỏ vai trò Quản trị của chính mình.")
        _apply_roles(db, user, body.roles)

    old, new = audit.changed_only(before, _user_audit(user))
    if new:
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="user",
            entity_id=user.id,
            before=old,
            after=new,
            request=request,
        )
    db.commit()
    teacher = _teachers_by_user(db, principal).get(user.id)
    return _user_out(_get_user(db, user.id), teacher)


@router.post("/{user_id}/reset-password", response_model=Credential)
def reset_password(
    user_id: int,
    request: Request,
    principal: Principal = AdminOnly,
    db: Session = Depends(get_db),
) -> Credential:
    user = _get_user(db, user_id)
    temp_password = generate_temp_password()
    user.password_hash = hash_password(temp_password)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    revoke_sessions(db, user.id)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="reset_password",
        entity_type="user",
        entity_id=user.id,
        request=request,
        note="Đặt lại mật khẩu tạm, bắt đổi ở lần đăng nhập tới",
    )
    db.commit()
    teacher = _teachers_by_user(db, principal).get(user.id)
    return Credential(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        teacher_code=teacher.code if teacher else None,
        temp_password=temp_password,
    )


@router.post("/{user_id}/unlock", response_model=UserOut)
def unlock_user(
    user_id: int,
    request: Request,
    principal: Principal = AdminOnly,
    db: Session = Depends(get_db),
) -> UserOut:
    user = _get_user(db, user_id)
    before = {"locked_until": audit.snapshot(user).get("locked_until")}
    user.failed_login_count = 0
    user.locked_until = None
    audit.record(
        db,
        actor_id=principal.user.id,
        action="unlock",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"locked_until": None},
        request=request,
    )
    db.commit()
    teacher = _teachers_by_user(db, principal).get(user.id)
    return _user_out(user, teacher)


@router.post("/bulk/preview", response_model=list[BulkItem])
def bulk_preview(
    body: BulkPreviewRequest, principal: Principal = AdminOnly, db: Session = Depends(get_db)
) -> list[BulkItem]:
    if principal.school_year is None:
        raise bad_request("Chưa có năm học hiện hành. Hãy tạo năm học trước.")
    stmt = select(Teacher).where(
        Teacher.school_year_id == principal.school_year.id, Teacher.user_id.is_(None)
    )
    if body.teacher_ids is not None:
        stmt = stmt.where(Teacher.id.in_(body.teacher_ids))
    teachers = db.scalars(stmt.order_by(Teacher.code)).all()

    taken = set(db.scalars(select(User.username)))
    items: list[BulkItem] = []
    for teacher in teachers:
        base = (
            username_from_code(teacher.code)
            if body.mode == "code"
            else username_from_name(teacher.full_name)
        )
        username = make_unique(base, taken)
        items.append(
            BulkItem(
                teacher_id=teacher.id,
                teacher_code=teacher.code,
                full_name=teacher.full_name,
                username=username,
                problem=username_problem(username),
            )
        )
    return items


@router.post("/bulk", response_model=list[Credential], status_code=201)
def bulk_create(
    body: BulkCreateRequest,
    request: Request,
    principal: Principal = AdminOnly,
    db: Session = Depends(get_db),
) -> list[Credential]:
    if principal.school_year is None:
        raise bad_request("Chưa có năm học hiện hành. Hãy tạo năm học trước.")

    taken = set(db.scalars(select(User.username)))
    seen: set[str] = set()
    errors: list[dict] = []
    planned: list[tuple[Teacher, str]] = []
    for index, item in enumerate(body.items):
        username = normalize_username(item.username)
        teacher = db.get(Teacher, item.teacher_id)
        problem = username_problem(username)
        if teacher is None or teacher.school_year_id != principal.school_year.id:
            problem = "Không tìm thấy giáo viên trong năm học hiện hành."
        elif teacher.user_id is not None:
            problem = f"GV {teacher.code} đã có tài khoản."
        elif problem is None and username in taken:
            problem = f"Tên đăng nhập '{username}' đã có người dùng."
        elif problem is None and username in seen:
            problem = f"Tên đăng nhập '{username}' bị trùng trong danh sách."
        seen.add(username)
        if problem:
            errors.append({"index": index, "teacher_id": item.teacher_id, "message": problem})
        elif teacher is not None:
            planned.append((teacher, username))

    if errors:
        raise AppError(
            400,
            f"Có {len(errors)} dòng chưa hợp lệ, chưa tạo tài khoản nào.",
            "bulk_invalid",
            {"errors": errors},
        )

    credentials: list[Credential] = []
    for teacher, username in planned:
        temp_password = generate_temp_password()
        user = User(
            username=username,
            full_name=teacher.full_name,
            phone=teacher.phone,
            password_hash=hash_password(temp_password),
            must_change_password=True,
        )
        db.add(user)
        db.flush()
        teacher.user_id = user.id
        audit.record(
            db,
            actor_id=principal.user.id,
            action="create",
            entity_type="user",
            entity_id=user.id,
            after=audit.snapshot(user),
            request=request,
            note=f"Tạo hàng loạt, gắn GV {teacher.code}",
        )
        credentials.append(
            Credential(
                user_id=user.id,
                username=username,
                full_name=user.full_name,
                teacher_code=teacher.code,
                temp_password=temp_password,
            )
        )
    db.commit()
    return credentials


@router.post("/credentials.xlsx")
def credentials_file(body: CredentialsFileRequest, _: Principal = AdminOnly) -> Response:
    """Định dạng file phát tài khoản.

    Máy chủ không lưu mật khẩu tạm, chỉ định dạng dữ liệu gửi lên.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Tai khoan"
    subtitle = f"In lúc {local_now().strftime('%d/%m/%Y %H:%M')}. Đổi mật khẩu ở lần đăng nhập đầu."
    if body.login_url:
        subtitle += f" Địa chỉ đăng nhập: {body.login_url}"
    start = write_title(ws, "DANH SÁCH TÀI KHOẢN GIÁO VIÊN", subtitle)
    write_table(
        ws,
        ["STT", "Mã GV", "Họ và tên", "Tên đăng nhập", "Mật khẩu tạm", "Chữ ký nhận"],
        (
            [i, item.teacher_code or "", item.full_name, item.username, item.temp_password, ""]
            for i, item in enumerate(body.items, start=1)
        ),
        start_row=start,
        widths=[6, 10, 30, 18, 16, 18],
    )
    return workbook_response(wb, f"tai-khoan-{local_now().strftime('%Y%m%d-%H%M')}.xlsx")


@router.get("/export.xlsx")
def export_users(principal: Principal = AdminOnly, db: Session = Depends(get_db)) -> Response:
    users = db.scalars(
        select(User)
        .options(selectinload(User.role_links).selectinload(UserRole.role))
        .order_by(User.full_name)
    ).all()
    teachers = _teachers_by_user(db, principal)

    def role_text(user: User, teacher: Teacher | None) -> str:
        parts = []
        for link in user.role_links:
            label = ROLE_LABELS.get(Role(link.role.code), link.role.name)
            if link.school_level:
                label += f" {SCHOOL_LEVEL_LABELS[SchoolLevel(link.school_level)]}"
            parts.append(label)
        if teacher:
            parts.append("Giáo viên")
        return ", ".join(parts)

    def status_text(user: User) -> str:
        if not user.is_active:
            return "Đã khóa"
        if user.locked_until and user.locked_until > utcnow():
            return "Khóa tạm (nhập sai mật khẩu)"
        if user.must_change_password:
            return "Chưa đổi mật khẩu tạm"
        return "Đang dùng"

    wb = Workbook()
    ws = wb.active
    ws.title = "Tai khoan"
    start = write_title(
        ws,
        "DANH SÁCH TÀI KHOẢN",
        f"Xuất lúc {local_now().strftime('%d/%m/%Y %H:%M')} (không gồm mật khẩu)",
    )
    write_table(
        ws,
        [
            "STT",
            "Tên đăng nhập",
            "Họ và tên",
            "Mã GV",
            "Vai trò",
            "Trạng thái",
            "Đăng nhập gần nhất",
        ],
        (
            [
                i,
                user.username,
                user.full_name,
                teachers[user.id].code if user.id in teachers else "",
                role_text(user, teachers.get(user.id)),
                status_text(user),
                format_datetime(user.last_login_at),
            ]
            for i, user in enumerate(users, start=1)
        ),
        start_row=start,
        widths=[6, 18, 30, 10, 30, 26, 20],
    )
    return workbook_response(wb, f"danh-sach-tai-khoan-{local_now().strftime('%Y%m%d')}.xlsx")
