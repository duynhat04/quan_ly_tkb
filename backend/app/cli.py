"""Lệnh quản trị chạy trong PowerShell (từ thư mục backend).

Tạo tài khoản quản trị đầu tiên (hỏi mật khẩu, không hiện ra màn hình):
    uv run python -m app.cli create-admin --username admin --full-name "Quản trị hệ thống"

Quản trị quên mật khẩu hoặc bị khóa (đặt mật khẩu mới, mở khóa, đăng xuất mọi máy):
    uv run python -m app.cli reset-password --username admin
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.security import hash_password, password_problem
from app.db.session import get_session_factory
from app.models.role import Role
from app.models.user import User, UserRole
from app.services.accounts import username_problem
from app.services.auth import normalize_username, revoke_sessions, utcnow


class CliError(Exception):
    """Lỗi hiện cho người chạy lệnh (tiếng Việt)."""


def _read_password(username: str) -> str:
    # Cho phép truyền qua biến môi trường khi chạy tự động (không ghi vào lịch sử lệnh)
    from_env = os.environ.get("TKB_ADMIN_PASSWORD")
    if from_env:
        return from_env
    password = getpass.getpass("Mật khẩu: ")
    again = getpass.getpass("Nhập lại mật khẩu: ")
    if password != again:
        raise CliError("Hai lần nhập mật khẩu không khớp.")
    return password


def create_admin_user(db: Session, username: str, full_name: str, password: str) -> User:
    username = normalize_username(username)
    problem = username_problem(username) or password_problem(password, username)
    if problem:
        raise CliError(problem)
    if db.scalar(select(User).where(User.username == username)):
        raise CliError(f"Tên đăng nhập '{username}' đã tồn tại.")
    admin_role = db.scalar(select(Role).where(Role.code == "admin"))
    if admin_role is None:
        raise CliError("Chưa có vai trò admin trong CSDL. Chạy: uv run alembic upgrade head")
    user = User(
        username=username,
        full_name=full_name,
        password_hash=hash_password(password),
        must_change_password=False,
        password_changed_at=utcnow(),
    )
    user.role_links.append(UserRole(role_id=admin_role.id))
    db.add(user)
    db.flush()
    audit.record(
        db,
        actor_id=None,
        action="create",
        entity_type="user",
        entity_id=user.id,
        after=audit.snapshot(user),
        note="Tạo tài khoản quản trị bằng lệnh app.cli create-admin",
    )
    return user


def reset_user_password(db: Session, username: str, password: str) -> User:
    """Đặt mật khẩu mới, mở khóa (cả khóa tạm do nhập sai), đăng xuất mọi phiên."""
    username = normalize_username(username)
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        raise CliError(f"Không có tài khoản '{username}'.")
    problem = password_problem(password, username)
    if problem:
        raise CliError(problem)
    before = audit.snapshot(user)
    user.password_hash = hash_password(password)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    user.failed_login_count = 0
    user.locked_until = None
    user.is_active = True
    revoke_sessions(db, user.id)
    db.flush()
    audit.record(
        db,
        actor_id=None,
        action="reset_password",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after=audit.snapshot(user),
        note="Đặt lại mật khẩu bằng lệnh app.cli reset-password",
    )
    return user


def _run(command: str, username: str, full_name: str) -> str:
    with get_session_factory()() as db:
        if command == "create-admin":
            if db.scalar(select(User).where(User.username == normalize_username(username))):
                raise CliError(f"Tên đăng nhập '{normalize_username(username)}' đã tồn tại.")
            user = create_admin_user(db, username, full_name, _read_password(username))
            message = f"Đã tạo tài khoản quản trị '{user.username}'."
        else:
            if db.scalar(select(User).where(User.username == normalize_username(username))) is None:
                raise CliError(f"Không có tài khoản '{normalize_username(username)}'.")
            user = reset_user_password(db, username, _read_password(username))
            message = f"Đã đặt lại mật khẩu và mở khóa tài khoản '{user.username}'."
        db.commit()
    return message


def main() -> None:
    # PowerShell 5.1 có thể dùng bảng mã cũ; tránh lỗi khi in chữ có dấu
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Lệnh quản trị TKB")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Tạo tài khoản quản trị")
    admin.add_argument("--username", default="admin")
    admin.add_argument("--full-name", default="Quản trị hệ thống")
    reset = sub.add_parser(
        "reset-password", help="Đặt lại mật khẩu, mở khóa một tài khoản (dùng khi quản trị quên)"
    )
    reset.add_argument("--username", required=True)
    args = parser.parse_args()
    try:
        print(_run(args.command, args.username, getattr(args, "full_name", "")))
    except CliError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
