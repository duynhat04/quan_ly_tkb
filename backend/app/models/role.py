"""Vai trò người dùng. Danh sách vai trò cố định được nạp sẵn trong migration 0001."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)  # dùng trong mã nguồn
    name: Mapped[str] = mapped_column(String(100))  # tên hiển thị tiếng Việt
    description: Mapped[str | None] = mapped_column(Text)
