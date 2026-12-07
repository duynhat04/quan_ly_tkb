"""Nghiệp vụ danh mục dùng chung cho API và nhập Excel."""

import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import generate_public_token
from app.models.catalog import (
    ClassPublicLink,
    CurriculumPlan,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.enums import SCHOOL_LEVEL_LABELS, SchoolLevel


def normalize_code(value: str) -> str:
    return re.sub(r"\s+", "", value).upper()


def subject_fits_level(subject_level: str | None, level: str) -> bool:
    """Môn không ghi cấp thì dùng được cho cả hai cấp."""
    return subject_level is None or subject_level == level


def level_label(level: str) -> str:
    return SCHOOL_LEVEL_LABELS[SchoolLevel(level)]


def teacher_teaches_level(teacher: Teacher, level: str) -> bool:
    if level == SchoolLevel.PRIMARY:
        return teacher.teaches_primary
    return teacher.teaches_secondary


def public_slug(school_class: SchoolClass, token: str) -> str:
    """Đường dẫn công khai: /lop/6a-x7k2q9mz4p (phần trước dấu - chỉ để dễ đọc)."""
    readable = re.sub(r"[^a-z0-9]", "", school_class.code.lower()) or "lop"
    return f"{readable}-{token}"


def active_link(db: Session, class_id: int) -> ClassPublicLink | None:
    return db.scalar(
        select(ClassPublicLink).where(
            ClassPublicLink.class_id == class_id, ClassPublicLink.revoked_at.is_(None)
        )
    )


def ensure_public_link(
    db: Session, school_class: SchoolClass, actor_id: int | None
) -> ClassPublicLink:
    link = active_link(db, school_class.id)
    if link is None:
        link = ClassPublicLink(
            class_id=school_class.id, token=generate_public_token(), created_by=actor_id
        )
        db.add(link)
        db.flush()
    return link


# ---------- Cảnh báo phân công ----------


@dataclass
class TeacherLoad:
    teacher_id: int
    code: str
    full_name: str
    quota: int
    assigned: int
    status: str  # under | over | ok
    message: str | None


@dataclass
class ClassIssue:
    class_id: int
    class_code: str
    subject_code: str
    message: str


def assignment_warnings(
    db: Session, school_year_id: int
) -> tuple[list[TeacherLoad], list[ClassIssue]]:
    teachers = db.scalars(
        select(Teacher).where(Teacher.school_year_id == school_year_id).order_by(Teacher.code)
    ).all()
    classes = db.scalars(
        select(SchoolClass)
        .where(SchoolClass.school_year_id == school_year_id)
        .order_by(SchoolClass.grade, SchoolClass.code)
    ).all()
    subjects = {
        s.id: s for s in db.scalars(select(Subject).where(Subject.school_year_id == school_year_id))
    }
    plans = db.scalars(
        select(CurriculumPlan).where(CurriculumPlan.school_year_id == school_year_id)
    ).all()
    assignments = db.scalars(
        select(TeachingAssignment).where(TeachingAssignment.school_year_id == school_year_id)
    ).all()

    load: dict[int, int] = defaultdict(int)
    # Một môn của lớp có thể do nhiều GV cùng dạy: gom các dòng phân công lại
    by_class: dict[int, dict[int, list[TeachingAssignment]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for item in assignments:
        load[item.teacher_id] += item.periods_per_week
        by_class[item.class_id][item.subject_id].append(item)
    teacher_codes = {t.id: t.code for t in teachers}

    loads: list[TeacherLoad] = []
    for teacher in teachers:
        assigned = load.get(teacher.id, 0)
        if assigned < teacher.weekly_quota:
            status = "under"
            message = f"Thiếu {teacher.weekly_quota - assigned} tiết so với định mức"
        elif assigned > teacher.weekly_quota:
            status = "over"
            message = f"Vượt {assigned - teacher.weekly_quota} tiết so với định mức"
        else:
            status, message = "ok", None
        loads.append(
            TeacherLoad(
                teacher.id,
                teacher.code,
                teacher.full_name,
                teacher.weekly_quota,
                assigned,
                status,
                message,
            )
        )

    plan_by_grade: dict[int, dict[int, CurriculumPlan]] = defaultdict(dict)
    for plan in plans:
        plan_by_grade[plan.grade][plan.subject_id] = plan

    issues: list[ClassIssue] = []
    for school_class in classes:
        planned = plan_by_grade.get(school_class.grade, {})
        assigned_subjects = by_class.get(school_class.id, {})
        for subject_id, plan in planned.items():
            subject = subjects[subject_id]
            if plan.periods_per_week == 0:
                continue
            items = assigned_subjects.get(subject_id, [])
            total = sum(item.periods_per_week for item in items)
            if not items:
                issues.append(
                    ClassIssue(
                        school_class.id,
                        school_class.code,
                        subject.code,
                        f"Môn {subject.name} chưa được phân công "
                        f"({plan.periods_per_week} tiết/tuần)",
                    )
                )
            elif total != plan.periods_per_week:
                detail = ""
                if len(items) > 1:
                    detail = (
                        " ("
                        + ", ".join(
                            f"{teacher_codes.get(i.teacher_id, '?')}: {i.periods_per_week}"
                            for i in items
                        )
                        + ")"
                    )
                issues.append(
                    ClassIssue(
                        school_class.id,
                        school_class.code,
                        subject.code,
                        f"Môn {subject.name}: phân công {total} tiết{detail}, "
                        f"kế hoạch {plan.periods_per_week} tiết/tuần",
                    )
                )
        for subject_id in assigned_subjects:
            if subject_id not in planned:
                subject = subjects[subject_id]
                issues.append(
                    ClassIssue(
                        school_class.id,
                        school_class.code,
                        subject.code,
                        f"Môn {subject.name} có phân công nhưng không có trong kế hoạch khối "
                        f"{school_class.grade}",
                    )
                )
    return loads, issues
