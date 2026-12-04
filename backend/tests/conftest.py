"""Cấu hình chung cho test.

Test chạy trên một CSDL PostgreSQL riêng (TEST_DATABASE_URL, mặc định tkb_test),
KHÔNG BAO GIỜ chạy trên CSDL phát triển: dữ liệu CSDL test bị xóa mỗi lần chạy.
Mỗi test chạy trong một giao dịch và được hoàn tác khi xong, nên các test không ảnh hưởng nhau.
"""

import os

# Băm mật khẩu nhanh cho test (phải đặt trước khi nạp cấu hình ứng dụng)
os.environ.setdefault("BCRYPT_ROUNDS", "4")

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import BACKEND_DIR, get_settings  # noqa: E402
from app.db.session import get_db, get_engine  # noqa: E402
from app.main import create_app  # noqa: E402


def _test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or get_settings().test_database_url
    if not url:
        pytest.exit("Thiếu TEST_DATABASE_URL trong file .env – xem .env.example", returncode=2)
    test_db = make_url(url).database
    main_db = make_url(get_settings().database_url).database
    if not test_db or test_db == main_db:
        pytest.exit(
            "TEST_DATABASE_URL phải trỏ tới CSDL riêng (khác DATABASE_URL), "
            "vì test sẽ xóa toàn bộ dữ liệu trong đó.",
            returncode=2,
        )
    return url


def _ensure_database_exists(url: str) -> None:
    """Tạo CSDL test nếu chưa có (kết nối vào CSDL hệ thống 'postgres')."""
    target = make_url(url)
    admin_engine = create_engine(
        target.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    try:
        with admin_engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": target.database},
            ).scalar()
            if not exists:
                quoted = connection.dialect.identifier_preparer.quote(target.database)
                connection.execute(text(f"CREATE DATABASE {quoted}"))
    except Exception as exc:  # pragma: no cover - chỉ chạy khi môi trường hỏng
        pytest.exit(
            "Không kết nối được PostgreSQL để chạy test. "
            "Hãy bật CSDL bằng: docker compose up -d db\n"
            f"Chi tiết: {type(exc).__name__}",
            returncode=2,
        )
    finally:
        admin_engine.dispose()


def make_alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    # ConfigParser coi % là ký tự đặc biệt
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = _test_database_url()
    _ensure_database_exists(url)
    return url


@pytest.fixture(scope="session")
def alembic_config(test_database_url: str) -> Config:
    return make_alembic_config(test_database_url)


@pytest.fixture(scope="session")
def test_engine(test_database_url: str, alembic_config: Config) -> Iterator[Engine]:
    """Engine tới CSDL test, đã được đưa về trạng thái sạch và chạy migration mới nhất."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    engine = create_engine(test_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine: Engine) -> Iterator[Session]:
    """Phiên CSDL trong một giao dịch bị hoàn tác sau test (commit trong mã chỉ là SAVEPOINT)."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def app(test_engine: Engine, db: Session) -> FastAPI:
    application = create_app()
    application.dependency_overrides[get_engine] = lambda: test_engine
    application.dependency_overrides[get_db] = lambda: db
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Trình duyệt giả: tự gửi header chống CSRF như frontend."""
    with TestClient(app, headers={"X-Requested-With": "tkb"}) as test_client:
        yield test_client


@pytest.fixture
def make_client(app: FastAPI) -> Iterator:
    """Tạo thêm trình duyệt giả (mỗi cái giữ cookie riêng), dùng khi cần nhiều người cùng lúc."""
    clients: list[TestClient] = []

    def factory() -> TestClient:
        test_client = TestClient(app, headers={"X-Requested-With": "tkb"})
        test_client.__enter__()
        clients.append(test_client)
        return test_client

    yield factory
    for test_client in clients:
        test_client.__exit__(None, None, None)
