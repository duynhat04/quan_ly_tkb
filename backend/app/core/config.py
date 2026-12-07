"""Cấu hình ứng dụng, đọc từ biến môi trường và file .env ở thư mục gốc dự án."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# app/core/config.py -> core -> app -> backend -> thư mục gốc dự án
ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_tz: str = "Asia/Ho_Chi_Minh"
    database_url: str
    test_database_url: str | None = None
    cors_origins: str = "http://localhost:5173"

    # --- Đăng nhập, phiên ---
    session_cookie_name: str = "tkb_session"
    session_days: int = 30
    # Bật khi chạy qua HTTPS (máy chủ thật); tắt khi phát triển trên http://localhost
    cookie_secure: bool = False
    login_max_failed: int = 5
    login_lock_minutes: int = 15
    # Độ khó băm bcrypt; test đặt thấp để chạy nhanh
    bcrypt_rounds: int = 12

    # Bản xem trước khi nhập Excel được giữ bao lâu
    import_batch_minutes: int = 60

    # --- Bộ xếp TKB (worker) ---
    solver_time_limit: int = 180  # giây cho một lượt xếp (mặc định trên màn hình)
    solver_max_time_limit: int = 1800  # giới hạn trên người dùng được chọn
    solver_workers: int = 8  # số luồng CP-SAT dùng
    solver_poll_seconds: float = 2.0  # worker hỏi việc mới mỗi chừng này giây
    # TKB tuần: worker tự tạo TKB tuần sau vào thứ (0 = thứ Hai … 4 = thứ Sáu) và giờ này
    weekly_auto_enabled: bool = True
    weekly_auto_weekday: int = 4
    weekly_auto_time: str = "08:00"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # giá trị lấy từ môi trường
