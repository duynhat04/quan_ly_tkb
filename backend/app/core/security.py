"""Mật khẩu (bcrypt), token phiên, mật khẩu tạm."""

import hashlib
import secrets

import bcrypt

from app.core.config import get_settings

# Bỏ các ký tự dễ nhầm khi đọc trên giấy: 0/o, 1/l/i
TEMP_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
TEMP_PASSWORD_DIGITS = "23456789"
TEMP_PASSWORD_LENGTH = 8

# bcrypt chỉ dùng 72 byte đầu; dài hơn thì từ chối thay vì cắt ngầm
PASSWORD_MAX_BYTES = 72
PASSWORD_MIN_LENGTH = 8

# Băm sẵn một mật khẩu giả để so sánh khi tên đăng nhập không tồn tại,
# giúp thời gian phản hồi như nhau (không lộ tên đăng nhập nào có thật)
_DUMMY_HASH: bytes | None = None


def hash_password(password: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode("utf-8")
    if len(encoded) > PASSWORD_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("ascii"))
    except ValueError:
        return False


def burn_password_check(password: str) -> None:
    """Tốn thời gian như một lần kiểm tra mật khẩu thật."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("khong-ton-tai").encode("ascii")
    encoded = password.encode("utf-8")[:PASSWORD_MAX_BYTES]
    bcrypt.checkpw(encoded, _DUMMY_HASH)


def password_problem(password: str, username: str | None = None) -> str | None:
    """Trả về lý do mật khẩu mới không hợp lệ (tiếng Việt), hoặc None nếu dùng được."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Mật khẩu phải có ít nhất {PASSWORD_MIN_LENGTH} ký tự."
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        return "Mật khẩu quá dài (tối đa 72 ký tự không dấu)."
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return "Mật khẩu phải có cả chữ và số."
    if username and password.lower() == username.lower():
        return "Mật khẩu không được trùng tên đăng nhập."
    return None


def generate_temp_password() -> str:
    """Mật khẩu tạm 8 ký tự chữ thường + số, luôn có ít nhất một chữ số và một chữ cái."""
    while True:
        value = "".join(secrets.choice(TEMP_PASSWORD_ALPHABET) for _ in range(TEMP_PASSWORD_LENGTH))
        has_digit = any(ch in TEMP_PASSWORD_DIGITS for ch in value)
        has_alpha = any(ch.isalpha() for ch in value)
        if has_digit and has_alpha:
            return value


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# Mã trong link công khai của lớp: chữ thường + số, 10 ký tự (~51 bit), khó đoán
PUBLIC_TOKEN_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
PUBLIC_TOKEN_LENGTH = 10


def generate_public_token() -> str:
    return "".join(secrets.choice(PUBLIC_TOKEN_ALPHABET) for _ in range(PUBLIC_TOKEN_LENGTH))
