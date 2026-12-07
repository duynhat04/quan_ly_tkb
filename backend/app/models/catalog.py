"""Danh mục theo năm học: khung tiết, tổ CM, giáo viên, môn, phòng, lớp, kế hoạch tiết, phân công.

Mã (code) là duy nhất trong một năm học. Mọi bảng gắn với school_years.
"""

from datetime import datetime, time

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import DaySession, RoomType, SchoolLevel, sql_in

LEVEL_CHECK = f"school_level IN {sql_in(SchoolLevel)}"


def _year_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("school_years.id", ondelete="CASCADE"), index=True)


class Period(TimestampMixin, Base):
    """Khung tiết: mỗi cấp có khung riêng (TH 35 phút, THCS 45 phút)."""

    __tablename__ = "periods"
    __table_args__ = (
        UniqueConstraint(
            "school_year_id",
            "school_level",
            "session",
            "period_number",
            name="uq_periods_year_level_session_number",
        ),
        CheckConstraint(LEVEL_CHECK, name="school_level"),
        CheckConstraint(f"session IN {sql_in(DaySession)}", name="session"),
        CheckConstraint("period_number BETWEEN 1 AND 10", name="period_number"),
        CheckConstraint("end_time > start_time", name="time_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    school_level: Mapped[str] = mapped_column(String(20))
    session: Mapped[str] = mapped_column(String(20))
    period_number: Mapped[int] = mapped_column(SmallInteger)  # tiết thứ mấy trong buổi
    start_time: Mapped[time]
    end_time: Mapped[time]


class Department(TimestampMixin, Base):
    """Tổ chuyên môn. Tổ trưởng là GV có is_department_head = true trong tổ."""

    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("school_year_id", "code", name="uq_departments_year_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))


class Teacher(TimestampMixin, Base):
    __tablename__ = "teachers"
    __table_args__ = (
        UniqueConstraint("school_year_id", "code", name="uq_teachers_year_code"),
        # Một tài khoản gắn với tối đa một GV trong một năm học
        UniqueConstraint("school_year_id", "user_id", name="uq_teachers_year_user"),
        CheckConstraint("weekly_quota BETWEEN 0 AND 60", name="weekly_quota"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    code: Mapped[str] = mapped_column(String(30))
    full_name: Mapped[str] = mapped_column(String(150))
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), index=True
    )
    is_department_head: Mapped[bool] = mapped_column(default=False, server_default=false())
    weekly_quota: Mapped[int] = mapped_column(SmallInteger)  # định mức tiết/tuần
    phone: Mapped[str | None] = mapped_column(String(20))  # tùy chọn; chỉ QT/HT/PHT xem
    teaches_primary: Mapped[bool] = mapped_column(default=False, server_default=false())
    teaches_secondary: Mapped[bool] = mapped_column(default=False, server_default=false())
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    department: Mapped[Department | None] = relationship()


class Subject(TimestampMixin, Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("school_year_id", "code", name="uq_subjects_year_code"),
        # Trống = môn dùng chung cả hai cấp
        CheckConstraint(f"school_level IS NULL OR {LEVEL_CHECK}", name="school_level"),
        CheckConstraint(
            f"required_room_type IS NULL OR required_room_type IN {sql_in(RoomType)}",
            name="required_room_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    short_name: Mapped[str] = mapped_column(String(30))  # hiện trong ô TKB trên điện thoại
    school_level: Mapped[str | None] = mapped_column(String(20))
    required_room_type: Mapped[str | None] = mapped_column(String(30))
    # Tiết cố định: Chào cờ, Sinh hoạt lớp
    is_fixed_activity: Mapped[bool] = mapped_column(default=False, server_default=false())


class Room(TimestampMixin, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("school_year_id", "code", name="uq_rooms_year_code"),
        CheckConstraint(f"room_type IN {sql_in(RoomType)}", name="room_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    room_type: Mapped[str] = mapped_column(String(30), default=RoomType.STANDARD)
    capacity: Mapped[int | None] = mapped_column(SmallInteger)


class SchoolClass(TimestampMixin, Base):
    __tablename__ = "classes"
    __table_args__ = (
        UniqueConstraint("school_year_id", "code", name="uq_classes_year_code"),
        CheckConstraint("grade BETWEEN 1 AND 9", name="grade"),
        CheckConstraint(
            "(grade <= 5 AND school_level = 'primary') "
            "OR (grade >= 6 AND school_level = 'secondary')",
            name="grade_level",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(100))
    grade: Mapped[int] = mapped_column(SmallInteger)
    school_level: Mapped[str] = mapped_column(String(20))  # suy ra từ khối
    homeroom_teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id", ondelete="SET NULL"), index=True
    )
    default_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"))
    student_count: Mapped[int | None] = mapped_column(SmallInteger)

    homeroom_teacher: Mapped[Teacher | None] = relationship()
    default_room: Mapped[Room | None] = relationship()


class ClassPublicLink(Base):
    """Link công khai xem TKB lớp (cho HS/PH). Đổi link = thu hồi bản cũ, tạo bản mới."""

    __tablename__ = "class_public_links"
    __table_args__ = (
        # Mỗi lớp chỉ có một link đang hiệu lực
        Index(
            "uq_class_public_links_active",
            "class_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    school_class: Mapped[SchoolClass] = relationship()


class CurriculumPlan(TimestampMixin, Base):
    """Kế hoạch số tiết/tuần của một môn theo khối (CT GDPT 2018 + kế hoạch nhà trường)."""

    __tablename__ = "curriculum_plans"
    __table_args__ = (
        UniqueConstraint(
            "school_year_id", "grade", "subject_id", name="uq_curriculum_plans_year_grade_subject"
        ),
        CheckConstraint("grade BETWEEN 1 AND 9", name="grade"),
        CheckConstraint("periods_per_week BETWEEN 0 AND 20", name="periods_per_week"),
        CheckConstraint(
            "double_periods >= 0 AND double_periods * 2 <= periods_per_week",
            name="double_periods",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    grade: Mapped[int] = mapped_column(SmallInteger)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    periods_per_week: Mapped[int] = mapped_column(SmallInteger)
    double_periods: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    subject: Mapped[Subject] = relationship()


class TeachingAssignment(TimestampMixin, Base):
    """Phân công chuyên môn: GV dạy môn gì ở lớp nào, bao nhiêu tiết/tuần.

    Một môn của một lớp có thể do nhiều GV cùng dạy (KHTN, Lịch sử và Địa lí…): mỗi GV một dòng,
    số tiết tách theo GV, tổng các dòng bằng kế hoạch tiết của khối.
    """

    __tablename__ = "teaching_assignments"
    __table_args__ = (
        UniqueConstraint(
            "class_id",
            "subject_id",
            "teacher_id",
            name="uq_teaching_assignments_class_subject_teacher",
        ),
        CheckConstraint("periods_per_week BETWEEN 1 AND 20", name="periods_per_week"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    school_year_id: Mapped[int] = _year_fk()
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), index=True
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="RESTRICT"), index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    periods_per_week: Mapped[int] = mapped_column(SmallInteger)
    # Phân môn khi nhiều GV cùng dạy một môn, vd "Vật lí", "Lịch sử" (tùy chọn)
    part_name: Mapped[str | None] = mapped_column(String(50))

    teacher: Mapped[Teacher] = relationship()
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()
