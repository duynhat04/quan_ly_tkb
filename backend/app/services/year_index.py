"""Bảng tra danh mục của một năm học: tên để viết câu, cấp học để phân quyền theo cấp."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import ALL_LEVELS
from app.models.catalog import Department, Period, Room, SchoolClass, Subject, Teacher
from app.models.enums import SchoolLevel, level_of_grade
from app.models.school_year import SchoolYear
from app.solver.spec import Scope
from app.solver.text import Names


@dataclass
class YearIndex:
    year: SchoolYear
    teachers: dict[int, Teacher]
    classes: dict[int, SchoolClass]
    subjects: dict[int, Subject]
    departments: dict[int, Department]
    rooms: dict[int, Room]
    periods: list[Period]

    @classmethod
    def load(cls, db: Session, year: SchoolYear) -> "YearIndex":
        def by_id(model: type) -> dict:
            return {
                obj.id: obj
                for obj in db.scalars(select(model).where(model.school_year_id == year.id))
            }

        periods = list(
            db.scalars(
                select(Period)
                .where(Period.school_year_id == year.id)
                .order_by(Period.school_level, Period.session, Period.period_number)
            )
        )
        return cls(
            year=year,
            teachers=by_id(Teacher),
            classes=by_id(SchoolClass),
            subjects=by_id(Subject),
            departments=by_id(Department),
            rooms=by_id(Room),
            periods=periods,
        )

    def names(self) -> Names:
        return Names(
            teachers={i: t.full_name for i, t in self.teachers.items()},
            classes={i: c.code for i, c in self.classes.items()},
            subjects={i: s.name for i, s in self.subjects.items()},
            departments={i: d.name for i, d in self.departments.items()},
            rooms={i: r.name for i, r in self.rooms.items()},
        )

    @staticmethod
    def teacher_levels(teacher: Teacher) -> set[str]:
        levels = set()
        if teacher.teaches_primary:
            levels.add(SchoolLevel.PRIMARY.value)
        if teacher.teaches_secondary:
            levels.add(SchoolLevel.SECONDARY.value)
        return levels or set(ALL_LEVELS)

    def missing(self, scope: Scope) -> list[str]:
        """Các mã trong phạm vi không thuộc năm học này."""
        books = (
            ("class_ids", self.classes, "lớp"),
            ("subject_ids", self.subjects, "môn"),
            ("teacher_ids", self.teachers, "giáo viên"),
            ("department_ids", self.departments, "tổ chuyên môn"),
            ("room_ids", self.rooms, "phòng"),
        )
        errors = []
        for kind, book, label in books:
            if any(i not in book for i in getattr(scope, kind)):
                errors.append(f"Có {label} đã chọn không thuộc năm học này.")
        return errors

    def touched_levels(self, scope: Scope) -> set[str]:
        """Các cấp mà điều kiện có thể ảnh hưởng (khác kiểu phạm vi thì lấy giao)."""
        levels = set(ALL_LEVELS)
        if scope.levels:
            levels &= set(scope.levels)
        if scope.grades:
            levels &= {level_of_grade(g).value for g in scope.grades}
        if scope.class_ids:
            levels &= {self.classes[i].school_level for i in scope.class_ids if i in self.classes}
        if scope.teacher_ids:
            found: set[str] = set()
            for i in scope.teacher_ids:
                if i in self.teachers:
                    found |= self.teacher_levels(self.teachers[i])
            levels &= found
        if scope.department_ids:
            found = set()
            for teacher in self.teachers.values():
                if teacher.department_id in scope.department_ids:
                    found |= self.teacher_levels(teacher)
            levels &= found or set(ALL_LEVELS)
        if scope.subject_ids:
            found = set()
            for i in scope.subject_ids:
                subject = self.subjects.get(i)
                if subject is not None:
                    found |= {subject.school_level} if subject.school_level else set(ALL_LEVELS)
            levels &= found
        return levels

    def department_teacher_ids(self, department_id: int) -> set[int]:
        return {t.id for t in self.teachers.values() if t.department_id == department_id}
