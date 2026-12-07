"""Quy trình duyệt TKB gốc và thông báo trong ứng dụng.

- timetable_comments: góp ý trên bản nháp / bản chờ duyệt (có thể gắn vào một ô lớp–thứ–tiết)
- timetable_status_history: Nháp → Chờ duyệt → Đã ban hành, ai làm, lý do trả lại
- notifications: thông báo trong app (chuông), người nhận, nội dung, link, đã đọc
Nhóm TKB (group_id) = id TKB đầu tiên của nhóm, nên khóa ngoại trỏ vào base_timetables.id:
xóa bản nháp thì góp ý và lịch sử của nó cũng mất.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TimetableComment(Base):
    __tablename__ = "timetable_comments"
    __table_args__ = (
        CheckConstraint("day_of_week IS NULL OR day_of_week BETWEEN 1 AND 6", name="day_of_week"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("base_timetables.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    # Ô được góp ý (tùy chọn)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id", ondelete="SET NULL"))
    day_of_week: Mapped[int | None] = mapped_column(SmallInteger)
    period_id: Mapped[int | None] = mapped_column(ForeignKey("periods.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class TimetableStatusHistory(Base):
    __tablename__ = "timetable_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("base_timetables.id", ondelete="CASCADE"), index=True
    )
    # create | request_review | submit | return | approve
    action: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reason: Mapped[str | None] = mapped_column(Text)  # lý do trả lại, ghi chú
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(50))  # vd timetable_submitted, availability_approved
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))  # đường dẫn trong app, vd /ban-nhap/12
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
