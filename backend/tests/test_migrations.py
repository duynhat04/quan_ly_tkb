"""Kiểm tra migration Alembic: tạo đủ bảng, khớp với model, hạ cấp/nâng cấp được."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.db.base import Base
from app.models import Role  # noqa: F401  # nạp model vào Base.metadata

EXPECTED_TABLES = {
    "users",
    "roles",
    "user_roles",
    "user_sessions",
    "audit_log",
    "school_years",
    "periods",
    "departments",
    "teachers",
    "subjects",
    "rooms",
    "classes",
    "class_public_links",
    "curriculum_plans",
    "teaching_assignments",
    "base_timetables",
    "base_timetable_entries",
    "import_batches",
    "school_events",
    "teacher_availability",
    "constraint_types",
    "constraint_sets",
    "constraints",
    "solver_runs",
    "solver_run_variants",
}
EXPECTED_ROLES = {
    "admin",
    "principal",
    "vice_principal",
    "dept_head",
    "teacher",
    "homeroom_teacher",
}


def test_migration_tao_du_bang(test_engine: Engine) -> None:
    tables = set(inspect(test_engine).get_table_names())
    assert tables >= EXPECTED_TABLES


def test_migration_nap_san_vai_tro(test_engine: Engine) -> None:
    with test_engine.connect() as connection:
        codes = set(connection.execute(text("SELECT code FROM roles")).scalars())
    assert codes == EXPECTED_ROLES


def test_model_khop_voi_migration(test_engine: Engine) -> None:
    """Model SQLAlchemy và migration phải mô tả cùng một lược đồ CSDL."""
    with test_engine.connect() as connection:
        context = MigrationContext.configure(connection)
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_chi_mot_nam_hoc_hien_hanh(test_engine: Engine) -> None:
    insert = text(
        "INSERT INTO school_years (code, name, start_date, end_date, is_current) "
        "VALUES (:code, :name, :start, :end, true)"
    )
    with test_engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                insert,
                {
                    "code": "2026-2027",
                    "name": "Năm học 2026–2027",
                    "start": "2026-09-05",
                    "end": "2027-05-31",
                },
            )
            with pytest.raises(IntegrityError):
                connection.execute(
                    insert,
                    {
                        "code": "2027-2028",
                        "name": "Năm học 2027–2028",
                        "start": "2027-09-05",
                        "end": "2028-05-31",
                    },
                )
        finally:
            transaction.rollback()


def test_ha_cap_roi_nang_cap_lai(test_database_url: str, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    engine = create_engine(test_database_url)
    try:
        remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        engine.dispose()

    command.upgrade(alembic_config, "head")
    engine = create_engine(test_database_url)
    try:
        assert set(inspect(engine).get_table_names()) >= EXPECTED_TABLES
    finally:
        engine.dispose()
