"""Thông báo trong ứng dụng (chuông): tạo, đọc, đánh dấu đã đọc.

Chỉ thông báo trong app (không gửi email/SMS). Người nhận là tài khoản đang hoạt động.
"""

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.catalog import Teacher
from app.models.role import Role as RoleRow
from app.models.school_year import SchoolYear
from app.models.user import User, UserRole
from app.models.workflow import Notification


def notify(
    db: Session,
    user_ids: Iterable[int | None],
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    exclude: Iterable[int | None] = (),
) -> int:
    """Gửi một thông báo tới từng người (bỏ trùng, bỏ người trong `exclude`, bỏ tài khoản khóa)."""
    skip = {u for u in exclude if u is not None}
    wanted = {u for u in user_ids if u is not None and u not in skip}
    if not wanted:
        return 0
    active = db.scalars(select(User.id).where(User.id.in_(wanted), User.is_active.is_(True))).all()
    for user_id in sorted(active):
        db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link))
    return len(active)


def users_with_role(db: Session, role_code: str, level: str | None = None) -> list[int]:
    """Tài khoản đang hoạt động có vai trò gán tay (HT, PHT…); `level` lọc PHT theo cấp
    (PHT không gắn cấp phụ trách cả hai cấp)."""
    query = (
        select(UserRole.user_id)
        .join(RoleRow, RoleRow.id == UserRole.role_id)
        .join(User, User.id == UserRole.user_id)
        .where(RoleRow.code == role_code, User.is_active.is_(True))
    )
    if level is not None:
        query = query.where((UserRole.school_level == level) | UserRole.school_level.is_(None))
    return sorted(set(db.scalars(query)))


def department_head_users(db: Session, year: SchoolYear, levels: Iterable[str]) -> list[int]:
    """Tài khoản của các Tổ trưởng dạy ở một trong các cấp."""
    levels = set(levels)
    heads = db.scalars(
        select(Teacher).where(
            Teacher.school_year_id == year.id,
            Teacher.is_department_head.is_(True),
            Teacher.user_id.is_not(None),
        )
    ).all()
    return sorted(
        t.user_id
        for t in heads
        if t.user_id is not None
        and (
            ("primary" in levels and t.teaches_primary)
            or ("secondary" in levels and t.teaches_secondary)
        )
    )


def teacher_users(db: Session, teacher_ids: Iterable[int | None]) -> list[int]:
    ids = {t for t in teacher_ids if t is not None}
    if not ids:
        return []
    return sorted(
        u for u in db.scalars(select(Teacher.user_id).where(Teacher.id.in_(ids))) if u is not None
    )


def list_for(db: Session, user_id: int, limit: int = 30) -> tuple[list[Notification], int]:
    items = db.scalars(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.id.desc())
        .limit(limit)
    ).all()
    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
    )
    return list(items), unread or 0


def mark_read(db: Session, user_id: int, ids: Iterable[int] | None = None) -> int:
    """Đánh dấu đã đọc (ids=None: tất cả). Chỉ đụng tới thông báo của chính người đó."""
    query = (
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    if ids is not None:
        query = query.where(Notification.id.in_(list(ids)))
    return db.execute(query).rowcount or 0
