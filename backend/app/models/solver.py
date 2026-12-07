"""Các lượt xếp TKB tự động và phương án kết quả (mục 4 GĐ2).

Mỗi lượt lưu bản chụp bộ điều kiện đã dùng (constraints_snapshot), kết quả kiểm tra trước,
tiến độ, và 1–3 phương án. Mỗi phương án lưu các tiết đã xếp (entries) và báo cáo % đạt từng
điều kiện kèm vi phạm. Tạo bản nháp từ một phương án thì sinh TKB gốc trạng thái "Nháp".
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import SolverRunStatus, sql_in


class SolverRun(Base):
    __tablename__ = "solver_runs"
    __table_args__ = (
        CheckConstraint(f"status IN {sql_in(SolverRunStatus)}", name="status"),
        CheckConstraint("mode IN ('full', 'partial')", name="mode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    constraint_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("constraint_sets.id", ondelete="SET NULL")
    )
    constraint_set_name: Mapped[str] = mapped_column(String(150))
    levels: Mapped[list[str]] = mapped_column(JSONB)  # cấp được xếp
    apply_date: Mapped[date]  # ngày dự kiến áp dụng: chọn điều kiện còn hiệu lực
    # full: xếp toàn bộ; partial: giữ các ô đã khóa của bản nháp nguồn, xếp phần còn lại
    mode: Mapped[str] = mapped_column(String(20), default="full")
    source_group_id: Mapped[int | None] = mapped_column(Integer)
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default=SolverRunStatus.QUEUED, index=True)
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default=false())
    constraints_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    precheck: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    variants: Mapped[list["SolverRunVariant"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="SolverRunVariant.number"
    )


class SolverRunVariant(Base):
    __tablename__ = "solver_run_variants"
    __table_args__ = (UniqueConstraint("run_id", "number", name="uq_solver_run_variants_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("solver_runs.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(SmallInteger)
    score: Mapped[float] = mapped_column(Float)  # thang 100
    objective: Mapped[float] = mapped_column(Float, default=0)
    optimal: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Báo cáo từng điều kiện: % đạt, số mục, vi phạm (GV, lớp, ô)
    report: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Các tiết: {class_id, subject_id, teacher_id, room_id, day, period_id, locked}
    entries: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    draft_group_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped[SolverRun] = relationship(back_populates="variants")
