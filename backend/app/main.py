"""Điểm vào ứng dụng FastAPI.

Chạy khi phát triển (từ thư mục backend):
    uv run uvicorn app.main:app --reload --port 8000
"""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import (
    audit_logs,
    auth,
    availability,
    catalog,
    class_links,
    constraints,
    export,
    imports,
    notifications,
    public,
    school_years,
    solver,
    swap_requests,
    timetable,
    timetable_workflow,
    users,
    weekly,
)
from app.api.health import router as health_router
from app.core.config import get_settings
from app.core.errors import install_error_handlers

# Mọi yêu cầu thay đổi dữ liệu phải gửi kèm header này. Trang web khác không gửi được header
# tùy ý sang đây (bị trình duyệt chặn do CORS), nên đây là lớp chống giả mạo yêu cầu (CSRF),
# bổ sung cho cookie SameSite=Strict.
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "tkb"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def build_api_router() -> APIRouter:
    api = APIRouter(prefix="/api")
    api.include_router(auth.router)
    api.include_router(users.router)
    api.include_router(school_years.router)
    api.include_router(catalog.router)
    api.include_router(imports.router)
    api.include_router(timetable.router)
    api.include_router(class_links.router)
    api.include_router(availability.router)
    api.include_router(constraints.router)
    api.include_router(solver.router)
    api.include_router(timetable_workflow.router)
    api.include_router(notifications.router)
    api.include_router(weekly.router)
    api.include_router(swap_requests.router)
    api.include_router(export.router)
    api.include_router(audit_logs.router)
    api.include_router(public.router)
    return api


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Hệ thống Thời khóa biểu – Trường TH&THCS Điềm He",
        version=__version__,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def csrf_guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if (
            request.method in UNSAFE_METHODS
            and request.url.path.startswith("/api/")
            and request.headers.get(CSRF_HEADER) != CSRF_VALUE
        ):
            return JSONResponse(
                status_code=403,
                content={"detail": "Yêu cầu không hợp lệ (thiếu header bảo mật).", "code": "csrf"},
            )
        return await call_next(request)

    install_error_handlers(app)
    # /health đặt ở gốc; các API nghiệp vụ dùng tiền tố /api
    app.include_router(health_router)
    app.include_router(build_api_router())
    return app


app = create_app()
