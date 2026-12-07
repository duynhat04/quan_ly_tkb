"""Trường nhỏ dựng thẳng trong CSDL (tên giả) cho test lịch bận và bộ điều kiện."""

from dataclasses import dataclass
from datetime import time

from sqlalchemy.orm import Session

from app.models.catalog import Department, Room, SchoolClass, Subject, Teacher
from app.models.school_year import SchoolYear
from app.models.user import User
from tests.factories import (
    make_class,
    make_period,
    make_room,
    make_school_year,
    make_subject,
    make_teacher,
    make_user,
)


@dataclass
class Mini:
    year: SchoolYear
    tn: Department
    xh: Department
    gv21: Teacher  # THCS, tổ Tự nhiên, có tài khoản
    gv22: Teacher  # THCS, tổ trưởng tổ Tự nhiên, có tài khoản
    gv23: Teacher  # THCS, tổ Xã hội
    gv01: Teacher  # Tiểu học, có tài khoản
    gv34: Teacher  # dạy cả hai cấp
    class_1a: SchoolClass
    class_6a: SchoolClass
    toan: Subject
    tv: Subject
    gdtc: Subject
    tin: Subject
    chao_co: Subject
    shl: Subject
    room_tin: Room
    san: Room
    admin: User
    ht: User
    pht_th: User
    pht_thcs: User
    u21: User
    u22: User
    u01: User


def make_mini(db: Session) -> Mini:
    year = make_school_year(db)
    for number, start, end in ((1, (7, 0), (7, 35)), (2, (7, 40), (8, 15)), (3, (8, 30), (9, 5))):
        make_period(db, year, "primary", number, time(*start), time(*end))
    make_period(db, year, "primary", 1, time(14, 0), time(14, 35), session="afternoon")
    make_period(db, year, "primary", 2, time(14, 40), time(15, 15), session="afternoon")
    for number, start, end in (
        (1, (7, 0), (7, 45)),
        (2, (7, 50), (8, 35)),
        (3, (8, 50), (9, 35)),
        (4, (9, 40), (10, 25)),
        (5, (10, 30), (11, 15)),
    ):
        make_period(db, year, "secondary", number, time(*start), time(*end))

    tn = Department(school_year_id=year.id, code="TO-TN", name="Khoa học tự nhiên")
    xh = Department(school_year_id=year.id, code="TO-XH", name="Khoa học xã hội")
    db.add_all([tn, xh])
    db.flush()

    u21 = make_user(db, "namlv", full_name="Lê Văn Nam")
    u22 = make_user(db, "maitt", full_name="Trần Thị Mai")
    u01 = make_user(db, "hoapt", full_name="Phạm Thị Hoa")
    gv21 = make_teacher(db, year, "GV21", "Lê Văn Nam", user=u21, department=tn)
    gv22 = make_teacher(db, year, "GV22", "Trần Thị Mai", user=u22, department=tn, head=True)
    gv23 = make_teacher(db, year, "GV23", "Đỗ Văn Hùng", department=xh)
    gv01 = make_teacher(db, year, "GV01", "Phạm Thị Hoa", user=u01, primary=True, secondary=False)
    gv34 = make_teacher(db, year, "GV34", "Vũ Thị Hà", primary=True, secondary=True)

    class_1a = make_class(db, year, "1A", 1, homeroom=gv01)
    class_6a = make_class(db, year, "6A", 6)
    toan = make_subject(db, year, "TOAN", "Toán")
    tv = make_subject(db, year, "TV", "Tiếng Việt", "primary")
    gdtc = make_subject(db, year, "GDTC", "Giáo dục thể chất")
    tin = make_subject(db, year, "TIN", "Tin học", "secondary")
    chao_co = make_subject(db, year, "CC", "Chào cờ")
    shl = make_subject(db, year, "SHL", "Sinh hoạt lớp")
    chao_co.is_fixed_activity = shl.is_fixed_activity = True
    room_tin = make_room(db, year, "P-TIN", "computer")
    san = make_room(db, year, "SAN", "sport")
    db.flush()

    return Mini(
        year=year,
        tn=tn,
        xh=xh,
        gv21=gv21,
        gv22=gv22,
        gv23=gv23,
        gv01=gv01,
        gv34=gv34,
        class_1a=class_1a,
        class_6a=class_6a,
        toan=toan,
        tv=tv,
        gdtc=gdtc,
        tin=tin,
        chao_co=chao_co,
        shl=shl,
        room_tin=room_tin,
        san=san,
        admin=make_user(db, "quantri", [("admin", None)]),
        ht=make_user(db, "hieutruong", [("principal", None)]),
        pht_th=make_user(db, "phtth", [("vice_principal", "primary")]),
        pht_thcs=make_user(db, "phtthcs", [("vice_principal", "secondary")]),
        u21=u21,
        u22=u22,
        u01=u01,
    )
