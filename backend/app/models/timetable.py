"""TKB gốc (base_timetable): khung tuần chuẩn, có số hiệu, do HT ban hành.

Trạng thái: Nháp → Chờ duyệt → Đã ban hành → Hết hiệu lực.
Mỗi cấp chỉ có một TKB "Đã ban hành" trong một năm học.
Không bao giờ sửa TKB gốc đã ban hành do biến động (biến động đi vào TKB tuần / lịch ngày).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.catalog import LEVEL_CHECK, Period, Room, SchoolClass, Subject, Teacher
from app.models.enums import TimetableStatus, sql_in


class BaseTimetable(TimestampMixin, Base):
    __tablename__ = "base_timetables"
    __table_args__ = (
        UniqueConstraint("school_year_id", "code", name="uq_base_timetables_year_code"),
        CheckConstraint(LEVEL_CHECK, name="school_level"),
        CheckConstraint(f"status IN {sql_in(TimetableStatus)}", name="status"),
        Index(
            "uq_base_timetables_published",
            "school_year_id",
            "school_level",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    school_level: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(String(50))  # số hiệu, vd "01/TKB-THCS"
    effective_from: Mapped[date]  # ngày áp dụng
    status: Mapped[str] = mapped_column(String(20), default=TimetableStatus.DRAFT)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # TH và THCS xếp cùng một lần thì thuộc một nhóm (duyệt cùng nhau); số nhóm = id TKB đầu tiên
    group_id: Mapped[int | None] = mapped_column(Integer, index=True)
    source_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("solver_runs.id", ondelete="SET NULL")
    )
    # Bộ điều kiện dùng để chấm bản nháp (đỏ/vàng) và chặn trình/ban hành khi còn vi phạm bắt buộc
    constraint_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("constraint_sets.id", ondelete="SET NULL")
    )
    # Quy trình duyệt: PHT mời Tổ trưởng góp ý, trình HT; HT trả lại kèm lý do hoặc ban hành
    review_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    return_reason: Mapped[str | None] = mapped_column(Text)

    entries: Mapped[list["BaseTimetableEntry"]] = relationship(
        back_populates="timetable", cascade="all, delete-orphan"
    )


class BaseTimetableEntry(Base):
    """Một ô TKB: lớp, thứ, tiết, môn, GV, phòng."""

    __tablename__ = "base_timetable_entries"
    __table_args__ = (
        UniqueConstraint(
            "timetable_id",
            "class_id",
            "day_of_week",
            "period_id",
            name="uq_base_timetable_entries_slot",
        ),
        CheckConstraint("day_of_week BETWEEN 1 AND 6", name="day_of_week"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timetable_id: Mapped[int] = mapped_column(
        ForeignKey("base_timetables.id", ondelete="CASCADE"), index=True
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="RESTRICT"), index=True)
    day_of_week: Mapped[int] = mapped_column(SmallInteger)  # 1 = Thứ 2 ... 6 = Thứ 7
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id", ondelete="RESTRICT"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    # Trống được với tiết cố định không cần GV (vd Chào cờ toàn trường)
    teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), index=True
    )
    room_id: Mapped[int | None] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"), index=True
    )
    # Ô đã khóa: xếp lại một phần thì giữ nguyên
    is_locked: Mapped[bool] = mapped_column(default=False, server_default=false())

    timetable: Mapped[BaseTimetable] = relationship(back_populates="entries")
    school_class: Mapped[SchoolClass] = relationship()
    period: Mapped[Period] = relationship()
    subject: Mapped[Subject] = relationship()
    teacher: Mapped[Teacher | None] = relationship()
    room: Mapped[Room | None] = relationship()


class ImportBatch(Base):
    """Bản xem trước khi nhập Excel. Lưu dữ liệu đã đọc để bấm "Ghi vào CSDL" không phải tải lại."""

    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))  # catalog | timetable
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="previewed")  # previewed | committed
    file_name: Mapped[str | None] = mapped_column(String(255))
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
