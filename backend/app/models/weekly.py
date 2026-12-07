"""TKB tuần (weekly_timetable) và các bảng đi kèm của GĐ2 bước D.

- weekly_timetables: TKB một tuần (thứ Hai → thứ Bảy) của một cấp = TKB gốc áp dụng từng ngày
  + lịch bận đã duyệt + sự kiện + tiết dạy bù. Nháp → Đã chốt (công bố, GV nhận chuông).
- weekly_timetable_entries: từng ô của tuần. Ô giữ liên hệ với ô TKB gốc (base_entry_id) để
  biết đã đổi gì: dời ô (from_day/from_period_id), đổi GV (original_teacher_id), nghỉ
  (is_cancelled), tiết thêm / dạy bù (không có base_entry_id).
- swap_requests: GV đề nghị đổi giờ cho một tuần (đã tự trao đổi với GV khác), PHT duyệt.
- export_profiles: cấu hình ánh xạ cột khi xuất Excel cho vnEdu.

TKB gốc không bao giờ bị sửa ở đây: mọi biến động nằm trong các bảng này.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.catalog import LEVEL_CHECK
from app.models.enums import SwapRequestStatus, WeeklySource, WeeklyStatus, sql_in


class WeeklyTimetable(TimestampMixin, Base):
    __tablename__ = "weekly_timetables"
    __table_args__ = (
        UniqueConstraint(
            "school_year_id", "school_level", "week_start", name="uq_weekly_timetables_week"
        ),
        CheckConstraint(LEVEL_CHECK, name="school_level"),
        CheckConstraint(f"status IN {sql_in(WeeklyStatus)}", name="status"),
        CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="week_start_monday"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    school_level: Mapped[str] = mapped_column(String(20))
    week_start: Mapped[date]  # thứ Hai của tuần
    status: Mapped[str] = mapped_column(String(20), default=WeeklyStatus.DRAFT)
    # TKB gốc áp dụng cho từng thứ: {"1": id, …, "6": id} (TKB mới có thể áp dụng giữa tuần)
    base_by_day: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Bộ điều kiện để chấm (đỏ/vàng) và tự đổi tiết khi GV bận
    constraint_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("constraint_sets.id", ondelete="SET NULL")
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    generated_by: Mapped[int | None] = mapped_column(  # NULL: hệ thống tự tạo (8h thứ Sáu)
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Kết quả lần tạo: số tiết tự đổi, số tiết cần dạy thay, số tiết nghỉ, ghi chú
    generation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_after_publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    entries: Mapped[list["WeeklyTimetableEntry"]] = relationship(
        back_populates="weekly", cascade="all, delete-orphan"
    )


class WeeklyTimetableEntry(Base):
    __tablename__ = "weekly_timetable_entries"
    __table_args__ = (
        # Một lớp chỉ có một tiết đang học ở mỗi ô; tiết nghỉ vẫn giữ lại để hiện "Nghỉ"
        Index(
            "uq_weekly_entries_active_slot",
            "weekly_id",
            "class_id",
            "day_of_week",
            "period_id",
            unique=True,
            postgresql_where=text("NOT is_cancelled"),
        ),
        CheckConstraint("day_of_week BETWEEN 1 AND 6", name="day_of_week"),
        CheckConstraint("from_day IS NULL OR from_day BETWEEN 1 AND 6", name="from_day"),
        CheckConstraint(f"source IN {sql_in(WeeklySource)}", name="source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    weekly_id: Mapped[int] = mapped_column(
        ForeignKey("weekly_timetables.id", ondelete="CASCADE"), index=True
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="RESTRICT"), index=True)
    day_of_week: Mapped[int] = mapped_column(SmallInteger)
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id", ondelete="RESTRICT"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), index=True
    )
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="RESTRICT"))
    # Liên hệ với TKB gốc: NULL = tiết thêm (dạy bù) do PHT thêm
    base_entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("base_timetable_entries.id", ondelete="SET NULL")
    )
    # Ô trong TKB gốc khi tiết đã dời sang ô khác (đổi tiết)
    from_day: Mapped[int | None] = mapped_column(SmallInteger)
    from_period_id: Mapped[int | None] = mapped_column(
        ForeignKey("periods.id", ondelete="RESTRICT")
    )
    # GV theo TKB gốc khi đổi người dạy (dạy thay) hoặc GV vắng chưa có người thay (teacher NULL)
    original_teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), index=True
    )
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    source: Mapped[str] = mapped_column(String(20), default=WeeklySource.BASE)
    # Ghi chú công khai (vd "Sự kiện: Hội diễn 22/12"); KHÔNG ghi lý do vắng cá nhân
    note: Mapped[str | None] = mapped_column(String(300))
    swap_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("swap_requests.id", ondelete="SET NULL")
    )

    weekly: Mapped[WeeklyTimetable] = relationship(back_populates="entries")


class SwapRequest(TimestampMixin, Base):
    __tablename__ = "swap_requests"
    __table_args__ = (
        CheckConstraint(LEVEL_CHECK, name="school_level"),
        CheckConstraint(f"status IN {sql_in(SwapRequestStatus)}", name="status"),
        CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="week_start_monday"),
        Index("ix_swap_requests_week", "school_year_id", "school_level", "week_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    school_level: Mapped[str] = mapped_column(String(20))
    week_start: Mapped[date]
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default=SwapRequestStatus.DRAFT)
    # GV ghi đã trao đổi với ai, vì sao đổi (GV tự viết, PHT xem)
    note: Mapped[str | None] = mapped_column(Text)
    # Các lần đổi theo thứ tự: tiết (lớp, thứ, tiết, môn, GV) chuyển tới (to_day, to_period_id);
    # ô đích có tiết thì hai tiết đổi chỗ
    ops: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    return_reason: Mapped[str | None] = mapped_column(Text)
    # Đã áp vào TKB tuần (duyệt khi tuần đã có TKB tuần, hoặc lúc tạo TKB tuần sau đó)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExportProfile(TimestampMixin, Base):
    """Cấu hình xuất Excel cho vnEdu: cột, thứ tự cột, định dạng thứ/tiết/ngày, bảng đổi mã.
    Dùng chung mọi năm học (mã lớp, mã GV vnEdu thường giữ nguyên)."""

    __tablename__ = "export_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_default: Mapped[bool] = mapped_column(default=False, server_default=false())
    sheet_name: Mapped[str] = mapped_column(String(31), default="TKB")
    include_header: Mapped[bool] = mapped_column(default=True)
    columns: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    day_format: Mapped[str] = mapped_column(String(20), default="number")
    period_format: Mapped[str] = mapped_column(String(20), default="session")
    date_format: Mapped[str] = mapped_column(String(20), default="dd/mm/yyyy")
    include_cancelled: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Mã trong hệ thống -> mã vnEdu; mã nào không có trong bảng thì xuất mã hệ thống
    class_codes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    teacher_codes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    subject_codes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
