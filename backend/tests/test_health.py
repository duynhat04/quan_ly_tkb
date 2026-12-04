"""Kiểm tra endpoint /health."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import __version__
from app.db.session import get_engine


def test_health_ok_khi_csdl_ket_noi_duoc(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert body["database"]["status"] == "ok"
    # Thời gian trả về theo múi giờ Việt Nam
    assert body["time"].endswith("+07:00")


def test_health_bao_loi_503_khi_csdl_hong(app: FastAPI) -> None:
    secret = "mat-khau-gia-khong-duoc-lo"
    broken_engine = create_engine(
        f"postgresql+psycopg://tkb:{secret}@127.0.0.1:1/khong_ton_tai",
        connect_args={"connect_timeout": 2},
    )
    app.dependency_overrides[get_engine] = lambda: broken_engine
    try:
        with TestClient(app) as client:
            response = client.get("/health")
    finally:
        broken_engine.dispose()

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "error"
    # Không lộ thông tin kết nối ra ngoài
    assert secret not in response.text
    assert "127.0.0.1" not in response.text
