"""Các giá trị cố định dùng chung. Lưu trong CSDL dạng chuỗi tiếng Anh, hiển thị tiếng Việt."""

from enum import StrEnum


class SchoolLevel(StrEnum):
    PRIMARY = "primary"  # Tiểu học
    SECONDARY = "secondary"  # THCS


SCHOOL_LEVEL_LABELS = {SchoolLevel.PRIMARY: "Tiểu học", SchoolLevel.SECONDARY: "THCS"}


def level_of_grade(grade: int) -> SchoolLevel:
    """Khối 1–5 là Tiểu học, 6–9 là THCS."""
    return SchoolLevel.PRIMARY if grade <= 5 else SchoolLevel.SECONDARY


class DaySession(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"


DAY_SESSION_LABELS = {DaySession.MORNING: "Sáng", DaySession.AFTERNOON: "Chiều"}


class RoomType(StrEnum):
    STANDARD = "standard"
    COMPUTER = "computer"
    SCIENCE_LAB = "science_lab"
    LANGUAGE = "language"
    MUSIC = "music"
    ART = "art"
    SPORT = "sport"


ROOM_TYPE_LABELS = {
    RoomType.STANDARD: "Phòng học thường",
    RoomType.COMPUTER: "Tin học",
    RoomType.SCIENCE_LAB: "Thí nghiệm",
    RoomType.LANGUAGE: "Ngoại ngữ",
    RoomType.MUSIC: "Âm nhạc",
    RoomType.ART: "Mĩ thuật",
    RoomType.SPORT: "Thể chất",
}


class TimetableStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    PUBLISHED = "published"
    EXPIRED = "expired"


TIMETABLE_STATUS_LABELS = {
    TimetableStatus.DRAFT: "Nháp",
    TimetableStatus.PENDING: "Chờ duyệt",
    TimetableStatus.PUBLISHED: "Đã ban hành",
    TimetableStatus.EXPIRED: "Hết hiệu lực",
}

# Thứ trong tuần: 1 = Thứ Hai ... 6 = Thứ Bảy (tuần bắt đầu thứ Hai)
DAY_LABELS = {1: "Thứ 2", 2: "Thứ 3", 3: "Thứ 4", 4: "Thứ 5", 5: "Thứ 6", 6: "Thứ 7"}


def sql_in(values: type[StrEnum]) -> str:
    """Chuỗi "('a', 'b')" để dùng trong CHECK constraint."""
    return "(" + ", ".join(f"'{v.value}'" for v in values) + ")"
