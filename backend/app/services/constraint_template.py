"""Bộ điều kiện "Mẫu theo quy định" (mục 7.2) dựng từ danh mục của năm học.

Đây chỉ là dữ liệu mẫu nạp sẵn để PHT xem, sửa, tắt; bộ xếp không biết gì về các điều kiện này.
Điều kiện theo quy định của Bộ (đủ số tiết, thời lượng tiết, số tiết tối đa) được khóa:
chỉ Hiệu trưởng hoặc Quản trị sửa.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import conflict
from app.models.constraints import Constraint, ConstraintSet
from app.models.enums import ConstraintSource, RoomType, Strength
from app.models.school_year import SchoolYear
from app.services.accounts import plain_key
from app.services.constraints import (
    ConstraintData,
    apply_data,
    check_constraint,
    pull_availability,
    sync_constraint_types,
)
from app.services.year_index import YearIndex

TEMPLATE_NAME = "Mẫu theo quy định"

SPECIAL_ROOMS = (
    RoomType.COMPUTER,
    RoomType.SCIENCE_LAB,
    RoomType.LANGUAGE,
    RoomType.MUSIC,
    RoomType.ART,
)


def _subjects(index: YearIndex, *codes: str) -> list[int]:
    wanted = set(codes)
    return sorted(i for i, s in index.subjects.items() if s.code in wanted)


def _subject_by_name(index: YearIndex, text: str) -> int | None:
    for i, subject in index.subjects.items():
        if subject.is_fixed_activity and text in plain_key(subject.name):
            return i
    return None


def _last_slot(index: YearIndex, level: str) -> tuple[str, int] | None:
    """Buổi và tiết cuối cùng trong ngày của một cấp theo khung tiết."""
    periods = [p for p in index.periods if p.school_level == level]
    if not periods:
        return None
    last = max(periods, key=lambda p: (p.session == "afternoon", p.period_number))
    return last.session, last.period_number


def template_rows(index: YearIndex) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(type_code: str, strength: Strength, reason: str, **kwargs: Any) -> None:
        rows.append({"type_code": type_code, "strength": strength, "reason": reason, **kwargs})

    req, high, med, low = Strength.REQUIRED, Strength.HIGH, Strength.MEDIUM, Strength.LOW
    locked = {"is_locked": True}

    # Quy định của Bộ (khóa)
    add("weekly_lessons", req, "Đủ số tiết/tuần theo Chương trình GDPT 2018", **locked)
    add(
        "period_length",
        req,
        "Tiết học Tiểu học 35 phút",
        scope={"levels": ["primary"]},
        params={"minutes": 35},
        **locked,
    )
    add(
        "period_length",
        req,
        "Tiết học THCS 45 phút",
        scope={"levels": ["secondary"]},
        params={"minutes": 45},
        **locked,
    )
    add(
        "max_periods",
        req,
        "Tiểu học dạy 2 buổi/ngày: tối đa 7 tiết/ngày",
        scope={"levels": ["primary"]},
        params={"max": 7, "unit": "day", "per": "class"},
        **locked,
    )
    add(
        "max_periods",
        req,
        "THCS học 1 buổi/ngày: tối đa 5 tiết/buổi",
        scope={"levels": ["secondary"]},
        params={"max": 5, "unit": "session", "per": "class"},
        **locked,
    )

    # Bắt buộc (PHT sửa được)
    add("no_overlap", req, "Một GV không dạy hai lớp cùng lúc", params={"per": "teacher"})
    add("no_overlap", req, "Một lớp không học hai môn cùng tiết", params={"per": "class"})
    special = sorted(i for i, r in index.rooms.items() if r.room_type in SPECIAL_ROOMS)
    if special:
        add(
            "concurrent_capacity",
            req,
            "Phòng chuyên chỉ một lớp mỗi lúc",
            scope={"room_ids": special},
            params={"max": 1, "per": "room"},
        )
    sport = sorted(i for i, r in index.rooms.items() if r.room_type == RoomType.SPORT)
    if sport:
        add(
            "concurrent_capacity",
            req,
            "Sân thể dục chứa tối đa 3 lớp cùng lúc",
            scope={"room_ids": sport},
            params={"max": 3, "per": "room"},
        )
    flag = _subject_by_name(index, "chao co")
    if flag is not None:
        add(
            "fixed_slot",
            req,
            "Chào cờ đầu tuần",
            scope={"subject_ids": [flag]},
            time={"days": [1], "sessions": ["morning"], "periods": [1]},
        )
    meeting = _subject_by_name(index, "sinh hoat lop")
    if meeting is not None:
        for level, day in (("primary", 5), ("secondary", 6)):
            last = _last_slot(index, level)
            if last is not None:
                add(
                    "fixed_slot",
                    req,
                    "Sinh hoạt lớp tiết cuối của tuần",
                    scope={"subject_ids": [meeting], "levels": [level]},
                    time={"days": [day], "sessions": [last[0]], "periods": [last[1]]},
                )
    add(
        "forbid_slots",
        req,
        "Tiểu học học 5 ngày/tuần",
        scope={"levels": ["primary"]},
        time={"days": [6]},
    )

    # Ưu tiên (hệ thống cố gắng đáp ứng)
    add(
        "subject_daily_limit",
        high,
        "Một môn không quá 2 tiết/ngày với một lớp",
        scope={"levels": ["secondary"]},
        params={"max": 2},
    )
    add(
        "subject_daily_limit",
        med,
        "Tiểu học: môn nhiều tiết (Tiếng Việt) tối đa 3 tiết/ngày",
        scope={"levels": ["primary"]},
        params={"max": 3},
    )
    add("double_period", high, "Tiết đôi xếp liền nhau", params={"source": "plan"})
    focus = _subjects(index, "TOAN", "TV", "NV")
    if focus:
        add(
            "prefer_slots",
            med,
            "Môn cần tập trung ưu tiên tiết đầu",
            scope={"subject_ids": focus},
            time={"sessions": ["morning"], "periods": [1, 2, 3]},
        )
    sport_subjects = _subjects(index, "GDTC")
    if sport_subjects:
        add(
            "avoid_slots",
            med,
            "GDTC tránh tiết cuối buổi sáng (nắng gắt)",
            scope={"subject_ids": sport_subjects},
            time={"sessions": ["morning"], "periods": [5]},
        )
    spread = _subjects(index, "GDTC", "TA")
    if spread:
        add(
            "day_spacing",
            low,
            "Các môn trải đều trong tuần",
            scope={"subject_ids": spread},
            params={"min_gap": 1},
        )
    add("teacher_max_gaps", med, "Hạn chế tiết trống xen giữa của GV", params={"max": 2})
    add("free_session", low, "Dồn lịch để GV có buổi nghỉ", params={"min_sessions": 1})
    add(
        "homeroom_daily",
        high,
        "GVCN tiểu học gặp lớp mỗi ngày",
        scope={"levels": ["primary"]},
        params={"min": 1},
    )

    # Ví dụ (đang tắt) để PHT xem cách dùng
    computing = _subjects(index, "TIN")
    if computing:
        add(
            "only_slots",
            req,
            "Ví dụ: Tin học chỉ học buổi sáng",
            scope={"subject_ids": computing},
            time={"sessions": ["morning"]},
            is_enabled=False,
        )
    if index.departments:
        first = min(index.departments)
        add(
            "common_free",
            high,
            "Ví dụ: sinh hoạt tổ chuyên môn",
            scope={"department_ids": [first]},
            time={"days": [1, 2, 3, 4, 5], "sessions": ["afternoon"]},
            params={"mode": "any_session"},
            is_enabled=False,
        )
    return rows


def create_template_set(
    db: Session, year: SchoolYear, actor_id: int, name: str = TEMPLATE_NAME
) -> ConstraintSet:
    sync_constraint_types(db)
    exists = db.scalar(
        select(ConstraintSet).where(
            ConstraintSet.school_year_id == year.id, ConstraintSet.name == name
        )
    )
    if exists is not None:
        raise conflict(f'Năm học đã có bộ điều kiện tên "{name}".', "duplicate")
    index = YearIndex.load(db, year)
    cset = ConstraintSet(
        school_year_id=year.id,
        name=name,
        school_level=None,
        description="Bộ mẫu nạp sẵn theo quy định của Bộ và mục 7.2 kế hoạch; sửa được.",
        is_template=True,
        include_availability=True,
        created_by=actor_id,
    )
    db.add(cset)
    db.flush()
    order = 10
    for row in template_rows(index):
        is_locked = row.pop("is_locked", False)
        data = ConstraintData(**row)
        checked = check_constraint(index, data)
        if checked.spec is None:  # pragma: no cover - mẫu luôn hợp lệ, có test kiểm tra
            raise RuntimeError(f"Mẫu không hợp lệ: {row} {checked.errors}")
        c = Constraint(
            set_id=cset.id,
            is_locked=is_locked,
            source=ConstraintSource.TEMPLATE.value,
            sort_order=order,
            created_by=actor_id,
        )
        apply_data(c, data, checked.spec)
        db.add(c)
        order += 10
    db.flush()
    pulled = pull_availability(db, year, cset)
    audit.record(
        db,
        actor_id=actor_id,
        action="create_template",
        entity_type="constraint_set",
        entity_id=cset.id,
        after={"name": name, "constraints": order // 10 - 1, "availability": pulled},
    )
    return cset
