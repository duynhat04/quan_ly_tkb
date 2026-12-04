"""Môi trường chạy migration Alembic."""

from logging.config import fileConfig

from sqlalchemy import create_engine, pool

import app.models  # noqa: F401  # nạp mọi model vào Base.metadata
from alembic import context
from app.core.config import get_settings
from app.db.base import Base

config = context.config

# Test có thể truyền URL riêng qua config; mặc định lấy DATABASE_URL trong .env
database_url = config.get_main_option("sqlalchemy.url") or get_settings().database_url

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Sinh câu lệnh SQL ra màn hình, không kết nối CSDL (alembic upgrade head --sql)."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(database_url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
