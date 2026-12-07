"""Thời gian và phạm vi áp dụng của một điều kiện (dùng chung cho điều kiện, lịch bận, sự kiện)."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SessionName = Literal["morning", "afternoon"]
LevelName = Literal["primary", "secondary"]

_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def clock_minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def _sorted_unique(values: list) -> list:
    return sorted(set(values))


class TimeSpec(BaseModel):
    """Thứ, buổi, tiết hoặc khoảng giờ đồng hồ. Danh sách rỗng nghĩa là không giới hạn.

    Một ô (thứ, buổi, tiết, giờ bắt đầu–kết thúc) khớp khi thỏa mọi phần đã chọn;
    khoảng giờ đồng hồ khớp khi tiết có phần giao với khoảng đó.
    """

    model_config = ConfigDict(extra="forbid")

    days: list[int] = Field(default_factory=list, description="1 = thứ Hai … 6 = thứ Bảy")
    sessions: list[SessionName] = Field(default_factory=list)
    periods: list[int] = Field(default_factory=list, description="Tiết thứ mấy trong buổi")
    clock_from: str | None = None
    clock_to: str | None = None

    @field_validator("days")
    @classmethod
    def _days(cls, value: list[int]) -> list[int]:
        if any(day < 1 or day > 6 for day in value):
            raise ValueError("Thứ phải từ thứ Hai đến thứ Bảy")
        return _sorted_unique(value)

    @field_validator("periods")
    @classmethod
    def _periods(cls, value: list[int]) -> list[int]:
        if any(number < 1 or number > 10 for number in value):
            raise ValueError("Tiết phải từ 1 đến 10")
        return _sorted_unique(value)

    @field_validator("sessions")
    @classmethod
    def _sessions(cls, value: list[str]) -> list[str]:
        order = {"morning": 0, "afternoon": 1}
        return sorted(set(value), key=order.__getitem__)

    @field_validator("clock_from", "clock_to")
    @classmethod
    def _clock(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not _CLOCK.match(value):
            raise ValueError("Giờ phải có dạng HH:MM, ví dụ 07:00")
        return value

    @model_validator(mode="after")
    def _clock_range(self) -> "TimeSpec":
        if (self.clock_from is None) != (self.clock_to is None):
            raise ValueError("Khoảng giờ cần cả giờ bắt đầu và giờ kết thúc")
        if self.clock_from and self.clock_to and self.clock_from >= self.clock_to:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        return self

    def is_empty(self) -> bool:
        return not (self.days or self.sessions or self.periods or self.clock_from)

    def matches(self, day: int, session: str, number: int, start: int, end: int) -> bool:
        """start, end: phút tính từ 0h."""
        if self.days and day not in self.days:
            return False
        if self.sessions and session not in self.sessions:
            return False
        if self.periods and number not in self.periods:
            return False
        if self.clock_from and self.clock_to:
            low, high = clock_minutes(self.clock_from), clock_minutes(self.clock_to)
            if not (start < high and low < end):
                return False
        return True


SCOPE_KINDS = (
    "levels",
    "grades",
    "class_ids",
    "subject_ids",
    "teacher_ids",
    "department_ids",
    "room_ids",
)
SCOPE_KIND_LABELS = {
    "levels": "Cấp",
    "grades": "Khối",
    "class_ids": "Lớp",
    "subject_ids": "Môn",
    "teacher_ids": "Giáo viên",
    "department_ids": "Tổ chuyên môn",
    "room_ids": "Phòng",
}


class Scope(BaseModel):
    """Phạm vi áp dụng. Khác kiểu thì "và", cùng kiểu thì "hoặc"; rỗng = toàn trường.

    Ví dụ {"subject_ids": [GDTC], "levels": ["secondary"]} = môn GDTC của cấp THCS.
    """

    model_config = ConfigDict(extra="forbid")

    levels: list[LevelName] = Field(default_factory=list)
    grades: list[int] = Field(default_factory=list)
    class_ids: list[int] = Field(default_factory=list)
    subject_ids: list[int] = Field(default_factory=list)
    teacher_ids: list[int] = Field(default_factory=list)
    department_ids: list[int] = Field(default_factory=list)
    room_ids: list[int] = Field(default_factory=list)

    @field_validator("grades")
    @classmethod
    def _grades(cls, value: list[int]) -> list[int]:
        if any(grade < 1 or grade > 9 for grade in value):
            raise ValueError("Khối phải từ 1 đến 9")
        return _sorted_unique(value)

    @field_validator(
        "levels", "class_ids", "subject_ids", "teacher_ids", "department_ids", "room_ids"
    )
    @classmethod
    def _unique(cls, value: list) -> list:
        return _sorted_unique(value)

    def kinds(self) -> set[str]:
        return {kind for kind in SCOPE_KINDS if getattr(self, kind)}

    def is_school(self) -> bool:
        return not self.kinds()
