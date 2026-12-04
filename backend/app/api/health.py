"""Kiểm tra tình trạng hệ thống: phiên bản và kết nối CSDL."""

import logging
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine, text

from app import __version__
from app.core.config import get_settings
from app.db.session import get_engine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Hệ thống"])


class DatabaseStatus(BaseModel):
    status: Literal["ok", "error"]
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: DatabaseStatus
    time: datetime


@router.get("/health", response_model=HealthResponse)
def health(response: Response, engine: Engine = Depends(get_engine)) -> HealthResponse:
    """Trả về phiên bản backend và trạng thái kết nối CSDL.

    CSDL không kết nối được thì trả HTTP 503. Chi tiết lỗi chỉ ghi vào log máy chủ,
    không trả ra ngoài (tránh lộ địa chỉ, tài khoản CSDL).
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = DatabaseStatus(status="ok")
    except Exception:
        logger.exception("Không kết nối được cơ sở dữ liệu")
        database = DatabaseStatus(status="error", detail="Không kết nối được cơ sở dữ liệu")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if database.status == "ok" else "degraded",
        version=__version__,
        database=database,
        time=datetime.now(ZoneInfo(get_settings().app_tz)),
    )
