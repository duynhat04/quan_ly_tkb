"""Lỗi nghiệp vụ trả về cho giao diện: luôn có "detail" là câu tiếng Việt, kèm "code" để máy đọc."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        message: str,
        code: str = "error",
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code
        self.extra = extra or {}


def not_found(message: str = "Không tìm thấy dữ liệu.") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, message, "not_found")


def forbidden(message: str = "Bạn không có quyền thực hiện thao tác này.") -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, message, "forbidden")


def conflict(message: str, code: str = "conflict") -> AppError:
    return AppError(status.HTTP_409_CONFLICT, message, code)


def bad_request(message: str, code: str = "bad_request") -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, message, code)


_FIELD_LABELS = {
    "username": "Tên đăng nhập",
    "password": "Mật khẩu",
    "full_name": "Họ và tên",
    "code": "Mã",
    "name": "Tên",
}


def _validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "Dữ liệu gửi lên không hợp lệ."
    first = errors[0]
    field = str(first.get("loc", ["", ""])[-1])
    label = _FIELD_LABELS.get(field, field)
    if first.get("type") == "missing":
        return f"Thiếu thông tin: {label}."
    return f"Giá trị không hợp lệ ở trường {label}: {first.get('msg', '')}."


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code, **exc.extra},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": _validation_message(exc),
                "code": "validation_error",
                "errors": jsonable_errors(exc),
            },
        )


def jsonable_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    return [
        {"loc": [str(part) for part in err.get("loc", [])], "msg": str(err.get("msg", ""))}
        for err in exc.errors()
    ]
