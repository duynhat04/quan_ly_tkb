"""GĐ1: phiên đăng nhập, khóa tạm tài khoản, danh mục theo năm học, TKB gốc, nhập Excel

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "base_timetables",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("school_level", sa.String(length=20), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "school_level IN ('primary', 'secondary')", name=op.f("ck_base_timetables_school_level")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'pending', 'published', 'expired')",
            name=op.f("ck_base_timetables_status"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_base_timetables_approved_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_base_timetables_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_base_timetables_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_base_timetables")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_base_timetables_year_code"),
    )
    op.create_index(
        op.f("ix_base_timetables_school_year_id"),
        "base_timetables",
        ["school_year_id"],
        unique=False,
    )
    op.create_index(
        "uq_base_timetables_published",
        "base_timetables",
        ["school_year_id", "school_level"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_departments_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_departments")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_departments_year_code"),
    )
    op.create_index(
        op.f("ix_departments_school_year_id"), "departments", ["school_year_id"], unique=False
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_import_batches_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_import_batches_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
    )
    op.create_index(
        op.f("ix_import_batches_school_year_id"), "import_batches", ["school_year_id"], unique=False
    )
    op.create_table(
        "periods",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("school_level", sa.String(length=20), nullable=False),
        sa.Column("session", sa.String(length=20), nullable=False),
        sa.Column("period_number", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "school_level IN ('primary', 'secondary')", name=op.f("ck_periods_school_level")
        ),
        sa.CheckConstraint("session IN ('morning', 'afternoon')", name=op.f("ck_periods_session")),
        sa.CheckConstraint("end_time > start_time", name=op.f("ck_periods_time_range")),
        sa.CheckConstraint("period_number BETWEEN 1 AND 10", name=op.f("ck_periods_period_number")),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_periods_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_periods")),
        sa.UniqueConstraint(
            "school_year_id",
            "school_level",
            "session",
            "period_number",
            name="uq_periods_year_level_session_number",
        ),
    )
    op.create_index(op.f("ix_periods_school_year_id"), "periods", ["school_year_id"], unique=False)
    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("room_type", sa.String(length=30), nullable=False),
        sa.Column("capacity", sa.SmallInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "room_type IN ('standard', 'computer', 'science_lab', 'language', 'music', 'art', 'sport')",
            name=op.f("ck_rooms_room_type"),
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_rooms_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rooms")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_rooms_year_code"),
    )
    op.create_index(op.f("ix_rooms_school_year_id"), "rooms", ["school_year_id"], unique=False)
    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("short_name", sa.String(length=30), nullable=False),
        sa.Column("school_level", sa.String(length=20), nullable=True),
        sa.Column("required_room_type", sa.String(length=30), nullable=True),
        sa.Column(
            "is_fixed_activity", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "required_room_type IS NULL OR required_room_type IN ('standard', 'computer', 'science_lab', 'language', 'music', 'art', 'sport')",
            name=op.f("ck_subjects_required_room_type"),
        ),
        sa.CheckConstraint(
            "school_level IS NULL OR school_level IN ('primary', 'secondary')",
            name=op.f("ck_subjects_school_level"),
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_subjects_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subjects")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_subjects_year_code"),
    )
    op.create_index(
        op.f("ix_subjects_school_year_id"), "subjects", ["school_year_id"], unique=False
    )
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_user_sessions_token_hash")),
    )
    op.create_index(op.f("ix_user_sessions_user_id"), "user_sessions", ["user_id"], unique=False)
    op.create_table(
        "curriculum_plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("grade", sa.SmallInteger(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("periods_per_week", sa.SmallInteger(), nullable=False),
        sa.Column("double_periods", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "double_periods >= 0 AND double_periods * 2 <= periods_per_week",
            name=op.f("ck_curriculum_plans_double_periods"),
        ),
        sa.CheckConstraint("grade BETWEEN 1 AND 9", name=op.f("ck_curriculum_plans_grade")),
        sa.CheckConstraint(
            "periods_per_week BETWEEN 0 AND 20", name=op.f("ck_curriculum_plans_periods_per_week")
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_curriculum_plans_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_curriculum_plans_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_curriculum_plans")),
        sa.UniqueConstraint(
            "school_year_id", "grade", "subject_id", name="uq_curriculum_plans_year_grade_subject"
        ),
    )
    op.create_index(
        op.f("ix_curriculum_plans_school_year_id"),
        "curriculum_plans",
        ["school_year_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_curriculum_plans_subject_id"), "curriculum_plans", ["subject_id"], unique=False
    )
    op.create_table(
        "teachers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column(
            "is_department_head", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("weekly_quota", sa.SmallInteger(), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("teaches_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "teaches_secondary", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("weekly_quota BETWEEN 0 AND 60", name=op.f("ck_teachers_weekly_quota")),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_teachers_department_id_departments"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_teachers_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_teachers_user_id_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teachers")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_teachers_year_code"),
        sa.UniqueConstraint("school_year_id", "user_id", name="uq_teachers_year_user"),
    )
    op.create_index(op.f("ix_teachers_department_id"), "teachers", ["department_id"], unique=False)
    op.create_index(
        op.f("ix_teachers_school_year_id"), "teachers", ["school_year_id"], unique=False
    )
    op.create_index(op.f("ix_teachers_user_id"), "teachers", ["user_id"], unique=False)
    op.create_table(
        "classes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("grade", sa.SmallInteger(), nullable=False),
        sa.Column("school_level", sa.String(length=20), nullable=False),
        sa.Column("homeroom_teacher_id", sa.Integer(), nullable=True),
        sa.Column("default_room_id", sa.Integer(), nullable=True),
        sa.Column("student_count", sa.SmallInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(grade <= 5 AND school_level = 'primary') OR (grade >= 6 AND school_level = 'secondary')",
            name=op.f("ck_classes_grade_level"),
        ),
        sa.CheckConstraint("grade BETWEEN 1 AND 9", name=op.f("ck_classes_grade")),
        sa.ForeignKeyConstraint(
            ["default_room_id"],
            ["rooms.id"],
            name=op.f("fk_classes_default_room_id_rooms"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["homeroom_teacher_id"],
            ["teachers.id"],
            name=op.f("fk_classes_homeroom_teacher_id_teachers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_classes_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classes")),
        sa.UniqueConstraint("school_year_id", "code", name="uq_classes_year_code"),
    )
    op.create_index(
        op.f("ix_classes_homeroom_teacher_id"), "classes", ["homeroom_teacher_id"], unique=False
    )
    op.create_index(op.f("ix_classes_school_year_id"), "classes", ["school_year_id"], unique=False)
    op.create_table(
        "base_timetable_entries",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("timetable_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("period_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("teacher_id", sa.Integer(), nullable=True),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "day_of_week BETWEEN 1 AND 6", name=op.f("ck_base_timetable_entries_day_of_week")
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_base_timetable_entries_class_id_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["periods.id"],
            name=op.f("fk_base_timetable_entries_period_id_periods"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["rooms.id"],
            name=op.f("fk_base_timetable_entries_room_id_rooms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_base_timetable_entries_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"],
            ["teachers.id"],
            name=op.f("fk_base_timetable_entries_teacher_id_teachers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["timetable_id"],
            ["base_timetables.id"],
            name=op.f("fk_base_timetable_entries_timetable_id_base_timetables"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_base_timetable_entries")),
        sa.UniqueConstraint(
            "timetable_id",
            "class_id",
            "day_of_week",
            "period_id",
            name="uq_base_timetable_entries_slot",
        ),
    )
    op.create_index(
        op.f("ix_base_timetable_entries_class_id"),
        "base_timetable_entries",
        ["class_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_base_timetable_entries_room_id"),
        "base_timetable_entries",
        ["room_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_base_timetable_entries_teacher_id"),
        "base_timetable_entries",
        ["teacher_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_base_timetable_entries_timetable_id"),
        "base_timetable_entries",
        ["timetable_id"],
        unique=False,
    )
    op.create_table(
        "class_public_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_class_public_links_class_id_classes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_class_public_links_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name=op.f("fk_class_public_links_revoked_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_class_public_links")),
        sa.UniqueConstraint("token", name=op.f("uq_class_public_links_token")),
    )
    op.create_index(
        op.f("ix_class_public_links_class_id"), "class_public_links", ["class_id"], unique=False
    )
    op.create_index(
        "uq_class_public_links_active",
        "class_public_links",
        ["class_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "teaching_assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("school_year_id", sa.Integer(), nullable=False),
        sa.Column("teacher_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("periods_per_week", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "periods_per_week BETWEEN 1 AND 20",
            name=op.f("ck_teaching_assignments_periods_per_week"),
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_teaching_assignments_class_id_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_year_id"],
            ["school_years.id"],
            name=op.f("fk_teaching_assignments_school_year_id_school_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_teaching_assignments_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"],
            ["teachers.id"],
            name=op.f("fk_teaching_assignments_teacher_id_teachers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teaching_assignments")),
        sa.UniqueConstraint("class_id", "subject_id", name="uq_teaching_assignments_class_subject"),
    )
    op.create_index(
        op.f("ix_teaching_assignments_class_id"), "teaching_assignments", ["class_id"], unique=False
    )
    op.create_index(
        op.f("ix_teaching_assignments_school_year_id"),
        "teaching_assignments",
        ["school_year_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_teaching_assignments_subject_id"),
        "teaching_assignments",
        ["subject_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_teaching_assignments_teacher_id"),
        "teaching_assignments",
        ["teacher_id"],
        unique=False,
    )
    op.add_column(
        "users", sa.Column("failed_login_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "password_changed_at")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_count")
    op.drop_index(op.f("ix_teaching_assignments_teacher_id"), table_name="teaching_assignments")
    op.drop_index(op.f("ix_teaching_assignments_subject_id"), table_name="teaching_assignments")
    op.drop_index(op.f("ix_teaching_assignments_school_year_id"), table_name="teaching_assignments")
    op.drop_index(op.f("ix_teaching_assignments_class_id"), table_name="teaching_assignments")
    op.drop_table("teaching_assignments")
    op.drop_index(
        "uq_class_public_links_active",
        table_name="class_public_links",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index(op.f("ix_class_public_links_class_id"), table_name="class_public_links")
    op.drop_table("class_public_links")
    op.drop_index(
        op.f("ix_base_timetable_entries_timetable_id"), table_name="base_timetable_entries"
    )
    op.drop_index(op.f("ix_base_timetable_entries_teacher_id"), table_name="base_timetable_entries")
    op.drop_index(op.f("ix_base_timetable_entries_room_id"), table_name="base_timetable_entries")
    op.drop_index(op.f("ix_base_timetable_entries_class_id"), table_name="base_timetable_entries")
    op.drop_table("base_timetable_entries")
    op.drop_index(op.f("ix_classes_school_year_id"), table_name="classes")
    op.drop_index(op.f("ix_classes_homeroom_teacher_id"), table_name="classes")
    op.drop_table("classes")
    op.drop_index(op.f("ix_teachers_user_id"), table_name="teachers")
    op.drop_index(op.f("ix_teachers_school_year_id"), table_name="teachers")
    op.drop_index(op.f("ix_teachers_department_id"), table_name="teachers")
    op.drop_table("teachers")
    op.drop_index(op.f("ix_curriculum_plans_subject_id"), table_name="curriculum_plans")
    op.drop_index(op.f("ix_curriculum_plans_school_year_id"), table_name="curriculum_plans")
    op.drop_table("curriculum_plans")
    op.drop_index(op.f("ix_user_sessions_user_id"), table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_index(op.f("ix_subjects_school_year_id"), table_name="subjects")
    op.drop_table("subjects")
    op.drop_index(op.f("ix_rooms_school_year_id"), table_name="rooms")
    op.drop_table("rooms")
    op.drop_index(op.f("ix_periods_school_year_id"), table_name="periods")
    op.drop_table("periods")
    op.drop_index(op.f("ix_import_batches_school_year_id"), table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_index(op.f("ix_departments_school_year_id"), table_name="departments")
    op.drop_table("departments")
    op.drop_index(
        "uq_base_timetables_published",
        table_name="base_timetables",
        postgresql_where=sa.text("status = 'published'"),
    )
    op.drop_index(op.f("ix_base_timetables_school_year_id"), table_name="base_timetables")
    op.drop_table("base_timetables")
