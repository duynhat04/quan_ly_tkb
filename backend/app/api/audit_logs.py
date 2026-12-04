"""Xem nhật ký thay đổi (audit_log): Quản trị và Hiệu trưởng."""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require
from app.core.config import get_settings
from app.core.permissions import Perm, Principal
from app.models.audit_log import AuditLog
from app.models.user import User

router = APIRouter(prefix="/audit-logs", tags=["Nhật ký"])

CanView = Depends(require(Perm.AUDIT_VIEW))


class AuditItem(BaseModel):
    id: int
    occurred_at: datetime
    actor_id: int | None
    actor_name: str | None
    actor_username: str | None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    note: str | None
    ip_address: str | None


class AuditPage(BaseModel):
    items: list[AuditItem]
    total: int
    page: int
    page_size: int


class AuditFacets(BaseModel):
    actions: list[str]
    entity_types: list[str]


def _local_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(get_settings().app_tz))


@router.get("", response_model=AuditPage)
def list_audit_logs(
    _: Principal = CanView,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: str | None = None,
    entity_type: str | None = None,
    actor_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None, max_length=100),
) -> AuditPage:
    conditions = []
    if action:
        conditions.append(AuditLog.action == action)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if actor_id:
        conditions.append(AuditLog.actor_user_id == actor_id)
    if date_from:
        conditions.append(AuditLog.occurred_at >= _local_start(date_from))
    if date_to:
        conditions.append(AuditLog.occurred_at < _local_start(date_to + timedelta(days=1)))
    if q:
        pattern = f"%{q}%"
        conditions.append(
            AuditLog.note.ilike(pattern)
            | AuditLog.entity_id.ilike(pattern)
            | User.username.ilike(pattern)
            | User.full_name.ilike(pattern)
        )

    base = (
        select(AuditLog, User).outerjoin(User, User.id == AuditLog.actor_user_id).where(*conditions)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        AuditItem(
            id=log.id,
            occurred_at=log.occurred_at,
            actor_id=log.actor_user_id,
            actor_name=user.full_name if user else None,
            actor_username=user.username if user else None,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            before=log.before_data,
            after=log.after_data,
            note=log.note,
            ip_address=str(log.ip_address) if log.ip_address else None,
        )
        for log, user in rows
    ]
    return AuditPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/facets", response_model=AuditFacets)
def audit_facets(_: Principal = CanView, db: Session = Depends(get_db)) -> AuditFacets:
    return AuditFacets(
        actions=sorted(db.scalars(select(AuditLog.action).distinct())),
        entity_types=sorted(db.scalars(select(AuditLog.entity_type).distinct())),
    )
