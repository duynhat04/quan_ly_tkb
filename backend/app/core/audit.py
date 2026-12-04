"""Ghi nhật ký thay đổi (audit_log): ai, lúc nào, làm gì, dữ liệu trước/sau."""

import enum
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from fastapi import Request
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

# Không bao giờ ghi các cột này vào nhật ký
SENSITIVE_COLUMNS = {"password_hash", "token_hash", "token"}


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, enum.Enum):
        return value.value
    return value


def snapshot(obj: Any, exclude: set[str] | None = None) -> dict[str, Any]:
    """Chụp giá trị các cột của một bản ghi để lưu vào before_data/after_data."""
    skip = SENSITIVE_COLUMNS | (exclude or set())
    mapper = inspect(obj).mapper
    return {
        column.key: _jsonable(getattr(obj, column.key))
        for column in mapper.column_attrs
        if column.key not in skip
    }


def changed_only(
    before: dict[str, Any], after: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Giữ lại các cột có thay đổi (bỏ updated_at) để nhật ký gọn."""
    keys = {k for k in after if before.get(k) != after.get(k) and k != "updated_at"}
    return {k: before.get(k) for k in keys}, {k: after.get(k) for k in keys}


def client_info(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ip = request.client.host if request.client else None
    # TestClient dùng "testclient", không phải địa chỉ IP hợp lệ cho cột INET
    if ip and not any(ch.isdigit() for ch in ip):
        ip = None
    return ip, request.headers.get("user-agent")


def record(
    db: Session,
    *,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request: Request | None = None,
    note: str | None = None,
) -> AuditLog:
    ip, user_agent = client_info(request)
    entry = AuditLog(
        actor_user_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        before_data=before,
        after_data=after,
        ip_address=ip,
        user_agent=user_agent,
        note=note,
    )
    db.add(entry)
    return entry
