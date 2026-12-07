"""Thông báo trong ứng dụng (chuông). Mỗi người chỉ xem và đánh dấu thông báo của mình."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_principal
from app.core.permissions import Principal
from app.services import notifications as svc

router = APIRouter(tags=["Thông báo"])


class NotificationOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str | None
    link: str | None
    created_at: datetime
    read: bool


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationOut]


@router.get("/notifications", response_model=NotificationList)
def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> NotificationList:
    items, unread = svc.list_for(db, principal.user.id, limit)
    return NotificationList(
        unread=unread,
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body=n.body,
                link=n.link,
                created_at=n.created_at,
                read=n.read_at is not None,
            )
            for n in items
        ],
    )


class ReadIn(BaseModel):
    ids: list[int] | None = Field(None, max_length=500)  # bỏ trống: đánh dấu tất cả


class ReadOut(BaseModel):
    changed: int
    unread: int


@router.post("/notifications/read", response_model=ReadOut)
def mark_read(
    body: ReadIn,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> ReadOut:
    changed = svc.mark_read(db, principal.user.id, body.ids)
    db.commit()
    _, unread = svc.list_for(db, principal.user.id, 1)
    return ReadOut(changed=changed, unread=unread)
