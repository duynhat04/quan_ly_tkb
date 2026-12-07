"""Lịch bận GV, sự kiện trường và bộ điều kiện xếp TKB (mục 5.1, 5.5).

Thời gian (cột time, JSON): {"days": [1, 2], "sessions": ["morning"], "periods": [1, 2],
"clock_from": "07:00", "clock_to": "09:00"}; danh sách rỗng = không giới hạn.
Phạm vi (cột scope, JSON): {"levels": [...], "grades": [...], "class_ids": [...], ...};
khác kiểu thì "và", cùng kiểu thì "hoặc"; rỗng = toàn trường.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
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
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.catalog import LEVEL_CHECK, Teacher
from app.models.enums import (
    ApprovalStatus,
    AvailabilitySource,
    ConstraintSource,
    ReasonVisibility,
    Recurrence,
    Strength,
    ValidityKind,
    sql_in,
)

STRENGTH_CHECK = f"strength IN {sql_in(Strength)}"
WEIGHT_CHECK = "weight BETWEEN 0 AND 1000"


class SchoolEvent(TimestampMixin, Base):
    """Sự kiện của trường (hội diễn, ngoại khóa…): GV tham gia được tính là bận."""

    __tablename__ = "school_events"
    __table_args__ = (CheckConstraint("date_to >= date_from", name="date_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    date_from: Mapped[date]
    date_to: Mapped[date]
    time: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Lớp tham gia (cấp / khối / lớp) – dùng khi lập TKB tuần
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    teacher_ids: Mapped[list[int]] = mapped_column(JSONB, default=list)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class TeacherAvailability(TimestampMixin, Base):
    """Một mục lịch bận / nguyện vọng của GV. Lý do chỉ PHT, HT và chính GV đó xem được."""

    __tablename__ = "teacher_availability"
    __table_args__ = (
        CheckConstraint(f"source IN {sql_in(AvailabilitySource)}", name="source"),
        CheckConstraint(f"recurrence IN {sql_in(Recurrence)}", name="recurrence"),
        CheckConstraint(STRENGTH_CHECK, name="strength"),
        CheckConstraint(WEIGHT_CHECK, name="weight"),
        CheckConstraint(f"status IN {sql_in(ApprovalStatus)}", name="status"),
        CheckConstraint(
            "date_from IS NULL OR date_to IS NULL OR date_to >= date_from", name="date_range"
        ),
        CheckConstraint(
            "recurrence = 'weekly' OR (date_from IS NOT NULL AND date_to IS NOT NULL)",
            name="dated_needs_dates",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(30))
    recurrence: Mapped[str] = mapped_column(String(20), default=Recurrence.WEEKLY)
    time: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Hằng tuần: khoảng hiệu lực (trống = cả năm học). Theo ngày: các ngày bận.
    date_from: Mapped[date | None]
    date_to: Mapped[date | None]
    strength: Mapped[str] = mapped_column(String(20))
    weight: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.PENDING)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("school_events.id", ondelete="CASCADE"), index=True
    )

    teacher: Mapped[Teacher] = relationship()


class ConstraintType(Base):
    """Danh mục loại điều kiện. Đồng bộ từ các plugin trong app/solver/constraints."""

    __tablename__ = "constraint_types"

    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    example: Mapped[str] = mapped_column(Text, default="")
    params_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    scope_kinds: Mapped[list[str]] = mapped_column(JSONB, default=list)
    time_mode: Mapped[str] = mapped_column(String(20))  # required | optional | none
    strengths: Mapped[list[str]] = mapped_column(JSONB, default=list)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    # False khi mã nguồn không còn plugin này (điều kiện cũ vẫn giữ nhưng không chạy được)
    is_available: Mapped[bool] = mapped_column(default=True, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConstraintSet(TimestampMixin, Base):
    """Bộ điều kiện: PHT chọn một bộ mỗi lần xếp TKB."""

    __tablename__ = "constraint_sets"
    __table_args__ = (
        UniqueConstraint("school_year_id", "name", name="uq_constraint_sets_year_name"),
        CheckConstraint(f"school_level IS NULL OR {LEVEL_CHECK}", name="school_level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    # Trống = cả trường (xếp chung TH và THCS)
    school_level: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    is_template: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Tự đưa lịch bận GV đã duyệt vào bộ
    include_availability: Mapped[bool] = mapped_column(default=True, server_default=true())
    copied_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("constraint_sets.id", ondelete="SET NULL")
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    constraints: Mapped[list["Constraint"]] = relationship(
        back_populates="constraint_set",
        cascade="all, delete-orphan",
        order_by="Constraint.sort_order, Constraint.id",
    )


class Constraint(TimestampMixin, Base):
    """Một điều kiện trong bộ: loại, phạm vi, thời gian, tham số, mức, hiệu lực, lý do."""

    __tablename__ = "constraints"
    __table_args__ = (
        CheckConstraint(STRENGTH_CHECK, name="strength"),
        CheckConstraint(WEIGHT_CHECK, name="weight"),
        CheckConstraint(f"valid_kind IN {sql_in(ValidityKind)}", name="valid_kind"),
        CheckConstraint(
            "valid_kind <> 'range' OR (valid_from IS NOT NULL AND valid_to IS NOT NULL "
            "AND valid_to >= valid_from)",
            name="valid_range",
        ),
        CheckConstraint(
            f"reason_visibility IN {sql_in(ReasonVisibility)}", name="reason_visibility"
        ),
        CheckConstraint(f"approval_status IN {sql_in(ApprovalStatus)}", name="approval_status"),
        CheckConstraint(f"source IN {sql_in(ConstraintSource)}", name="source"),
        # Mỗi mục lịch bận chỉ sinh một điều kiện trong một bộ
        Index(
            "uq_constraints_set_availability",
            "set_id",
            "availability_id",
            unique=True,
            postgresql_where=text("availability_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(
        ForeignKey("constraint_sets.id", ondelete="CASCADE"), index=True
    )
    type_code: Mapped[str] = mapped_column(
        ForeignKey("constraint_types.code", ondelete="RESTRICT"), index=True
    )
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    time: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    strength: Mapped[str] = mapped_column(String(20))
    weight: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    valid_kind: Mapped[str] = mapped_column(String(20), default=ValidityKind.YEAR)
    valid_from: Mapped[date | None]
    valid_to: Mapped[date | None]
    reason: Mapped[str | None] = mapped_column(Text)
    reason_visibility: Mapped[str] = mapped_column(String(20), default=ReasonVisibility.ALL)
    is_enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Điều kiện theo quy định của Bộ: chỉ Hiệu trưởng / Quản trị sửa
    is_locked: Mapped[bool] = mapped_column(default=False, server_default=false())
    approval_status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.APPROVED)
    proposed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default=ConstraintSource.MANUAL)
    availability_id: Mapped[int | None] = mapped_column(
        ForeignKey("teacher_availability.id", ondelete="CASCADE"), index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    constraint_set: Mapped[ConstraintSet] = relationship(back_populates="constraints")
    availability: Mapped[TeacherAvailability | None] = relationship()
