"""Năm học: mọi dữ liệu nghiệp vụ sau này gắn với một năm học."""

from datetime import date

from sqlalchemy import CheckConstraint, Index, String, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class SchoolYear(TimestampMixin, Base):
    __tablename__ = "school_years"
    __table_args__ = (
        CheckConstraint("end_date > start_date", name="date_range"),
        CheckConstraint(
            "semester2_start IS NULL OR "
            "(semester2_start > start_date AND semester2_start <= end_date)",
            name="semester2_start",
        ),
        # Chỉ một năm học được đánh dấu "hiện hành"
        Index(
            "uq_school_years_current",
            "is_current",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # vd "2026-2027"
    name: Mapped[str] = mapped_column(String(100))  # vd "Năm học 2026–2027"
    start_date: Mapped[date]
    end_date: Mapped[date]
    # Ngày bắt đầu học kỳ II; học kỳ I từ start_date đến ngày trước đó
    semester2_start: Mapped[date | None]
    is_current: Mapped[bool] = mapped_column(default=False, server_default=false())
